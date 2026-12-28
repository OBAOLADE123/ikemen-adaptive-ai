-- Adaptive AI :: engine.lua
-- The only file that talks to Ikemen GO. Each frame (hook "loop"):
--   1. pump the background load/save queue (a few milliseconds at most)
--   2. for every player slot that exists: read triggers through player()/enemyNear() redirects
--   3. run that slot's brain  ->  input bitmask  -> publish it in the character's Maps;
--      data/adaptive_ai.zss turns them into AssertInput so the character's OWN command system works.
--      Human-controlled characters get an observer brain instead (it only watches and learns).
--
-- Slots are Ikemen "player indexes": P1 side = 1,3,5,7.. and P2 side = 2,4,6,8..
-- Everything that can fail (disk, parsing, drawing) is isolated so one problem never stops the others.
-- first: other Ikemen GO builds name their Lua triggers differently (compat.lua)
local okc, COMPAT = pcall(require, "external.adaptive_ai.compat")
if not okc then COMPAT = { aliased = {}, error = tostring(COMPAT) } end
local U = require("external.adaptive_ai.util")
local Brain = require("external.adaptive_ai.brain")
local ML = require("external.adaptive_ai.movelist")
local PR = require("external.adaptive_ai.persist")
local SCAN = require("external.adaptive_ai.scan")
local DEFAULTS = require("external.adaptive_ai.defaults")

local MAX_SLOTS = 12
local E = { slots = {}, profiles = {}, scans = {}, legacy_of = {}, defname = {}, loads = {}, queue = {}, queued = {}, again = {}, fail = {}, saved = {}, tick = 0,
	warned = {}, cfg = nil, job = nil, load_job = nil, fault_count = 0, status_t = 0 }
local CFG_PATH = "adaptive_ai.cfg"
local BIT = U.BIT

local MAPS = {
	{ "aai_u", BIT.U }, { "aai_d", BIT.D }, { "aai_bk", BIT.B }, { "aai_fw", BIT.F },
	{ "aai_a", BIT.a }, { "aai_b", BIT.b }, { "aai_c", BIT.c }, { "aai_x", BIT.x },
	{ "aai_y", BIT.y }, { "aai_z", BIT.z }, { "aai_s", BIT.s },
	{ "aai_tw", BIT.w }, { "aai_td", BIT.d },  -- tag: data/adaptive_ai_tag.zss turns these into the w / d buttons
	{ "aai_tc", BIT.tc }, { "aai_hc", BIT.hc }, -- tag cancel / hyper cancel pulses (meter and control for the switch)
}
E.compat = COMPAT

local function truthy(v) return v == true or v == 1 or v == "1" or v == "true" end

local function safe(f, ...)
	local ok, v = pcall(f, ...)
	if ok then return v end
	return nil
end

local function in_list(list_str, item)
	for _, x in ipairs(U.list(list_str)) do if x:lower() == item then return true end end
	return false
end

-- ------------------------------------------------------------------ logging
local function dir_prefix()
	return (E.cfg and E.cfg.general.data_prefix or "save/adaptive_ai_")
end

local function log_path(name)
	local pre = dir_prefix()
	local dir = pre:match("^(.*[/\\])") or ""
	return dir .. "adaptive_ai_" .. name
end

-- Fault log: capped at ~400 lines (the file is restarted when it grows beyond that).
function E.fault(msg)
	msg = tostring(msg)
	E.fault_count = E.fault_count + 1
	print("[AdaptiveAI] " .. msg)
	if E.cfg and E.cfg.general.fault_log ~= 1 then return end
	pcall(function()
		E.fault_lines = (E.fault_lines or 0) + 1
		local mode = "ab"
		if E.fault_lines > 400 then mode, E.fault_lines = "wb", 1 end
		local f = io.open(log_path("faults.log"), mode)
		if f then
			if not E.fault_header or mode == "wb" then
				-- once a session: which pack and which build the lines below come from (v4.0.2)
				E.fault_header = true
				local v = "?"
				pcall(function()
					local vf = io.open("adaptive_ai.version", "rb")
					if vf then v = (vf:read("*l") or "?"):gsub("%s+$", "") vf:close() end
				end)
				local note = E.compat and E.compat.note and select(2, pcall(E.compat.note)) or nil
				f:write(string.format("== Adaptive AI %s, session started %s%s\n", v,
					os.date and os.date("%Y-%m-%d %H:%M:%S") or "?", note and (" (" .. tostring(note) .. ")") or ""))
			end
			f:write(string.format("[tick %d | %s] %s\n", E.tick, os.date and os.date("%Y-%m-%d %H:%M:%S") or "?", msg))
			f:close()
		end
	end)
end

local function say(msg)
	if E.cfg and E.cfg.general and E.cfg.general.console_log == 1 then print("[AdaptiveAI] " .. msg) end
end

local function warn_once(key, msg)
	if not E.warned[key] then E.warned[key] = true E.fault(msg) end
end

-- Study log: every decision with its top candidates (opt-in, restarted when it passes ~3000 lines)
local study_buf, study_lines = {}, 0
local function study_write(line)
	study_buf[#study_buf + 1] = line
	if #study_buf >= 40 then E.flush_study() end
end
function E.flush_study()
	if #study_buf == 0 then return end
	pcall(function()
		local mode = "ab"
		study_lines = study_lines + #study_buf
		if study_lines > 3000 then mode, study_lines = "wb", #study_buf end
		local f = io.open(log_path("study.log"), mode)
		if f then f:write(U.concat(study_buf, "\n"), "\n") f:close() end
	end)
	study_buf = {}
end

-- ------------------------------------------------------------------ config
function E.load_config()
	local text = U.read_file(CFG_PATH)
	if not text then warn_once("nocfg", CFG_PATH .. " not found, using built-in defaults") end
	E.raw_cfg = U.new_cfg(U.parse_ini(text or ""), DEFAULTS)
	E.cfg = E.raw_cfg:resolve(nil)
	if not E.rng then E.rng = U.new_rng(E.cfg.general.seed or 0) end
	E.ag_opt = truthy(safe(gameOption, "Options.AutoGuard"))
end

-- ------------------------------------------------------------------ identity
-- A character is identified by its .def path (folder_file), so two different
-- characters with the same display name never share a profile.
function E.identity_raw(pn, fallback_name)
	-- the names the character in this slot goes by now (the select screen knows a character by its displayname)
	local now = {}
	local here = safe(playerNo)
	for _, f in ipairs((here == nil or here == pn) and { displayName, name } or {}) do
		local v = safe(f)
		if v ~= nil and tostring(v) ~= "" then now[string.lower(tostring(v))] = true end
	end
	if fallback_name then now[string.lower(tostring(fallback_name))] = true end
	local function is_now(e)
		local n = safe(getCharName, e.ref)
		return n ~= nil and now[string.lower(tostring(n))] == true
	end
	local def = safe(function()
		local mine = (pn % 2 == 1) and 1 or 2
		local by_pn
		for _, side in ipairs({ mine, 3 - mine }) do
			local sel = start and start.p and start.p[side] and start.p[side].t_selected
			if sel then
				for _, e in ipairs(sel) do
					if e.pn == pn and e.ref ~= nil then
						if is_now(e) then return getCharFileName(e.ref) end
						by_pn = by_pn or e
					end
				end
			end
		end
		-- Turns (and Ikemen's Survival-style modes): every member of a team plays as the team's first player, one after
		-- another, but the select screen gave each its own player number (1, 3, 5... / 2, 4, 6...). The member out now
		-- is the one whose name it has (v4.1: every member used to get the first member's profile).
		for _, side in ipairs({ mine, 3 - mine }) do
			local sel = start and start.p and start.p[side] and start.p[side].t_selected
			if sel then
				for _, e in ipairs(sel) do
					if e.ref ~= nil and is_now(e) then return getCharFileName(e.ref) end
				end
			end
		end
		if by_pn then return getCharFileName(by_pn.ref) end
		-- some modes do not fill in `pn`: fall back to the slot's position (odd = P1 side, even = P2 side)
		local sel = start.p[mine].t_selected
		local e = sel and sel[math.ceil(pn / 2)]
		if e and e.ref ~= nil and e.pn == nil then return getCharFileName(e.ref) end
	end)
	if type(def) == "string" and def ~= "" then
		local p = def:gsub("\\", "/")
		local dir, file = p:match("([^/]+)/([^/]+)$")
		if file then
			file = file:gsub("%.[dD][eE][fF]$", "")
			local key, legacy = U.char_key(dir, file)
			E.defname[key] = (dir .. "/" .. file):gsub("%u", function(c) return c:lower() end)
			return key, legacy
		end
		return U.safe_name(p), U.legacy_safe_name(p)
	end
	return U.safe_name(fallback_name), U.legacy_safe_name(fallback_name)
end

local function identity(pn, fallback_name)
	E.idc = E.idc or {}
	local ck = pn .. "|" .. tostring(fallback_name)
	if E.idc[ck] then return E.idc[ck] end
	local r, legacy = E.identity_raw(pn, fallback_name)
	E.idc[ck] = r
	E.legacy_of[r] = legacy
	return r
end

-- ------------------------------------------------------------------ snapshots
local function snap()
	local gf = safe(hitDefVar, "guardflag")
	return {
		name = name(), stateNo = stateNo(), stateType = stateType(), moveType = moveType(),
		ctrl = ctrl(), time = time(), life = life(), lifeMax = math.max(1, lifeMax()),
		power = power(), powerMax = math.max(1, powerMax()), facing = facing(),
		moveHit = moveHit(), moveGuarded = moveGuarded(), moveContact = moveContact(),
		inGuardDist = inGuardDist(), backEdge = backEdgeDist(), frontEdge = frontEdgeDist(),
		canRecover = safe(canRecover) or false, guardflag = type(gf) == "string" and gf or "",
		posX = safe(posX) or 0, posY = safe(posY) or 0, pn = safe(playerNo) or 0, ailv = safe(aiLevel),
		autoguard = truthy(safe(isAsserted, "autoguard")),
		dizzy = truthy(safe(dizzy)), redLife = safe(redLife),
	}
end

-- ------------------------------------------------------------------ profile files
local function profile_path(key) return dir_prefix() .. key .. ".aai" end
local function legacy_path(key) return dir_prefix() .. key .. ".dat" end
local function scan_path(key) return dir_prefix() .. key .. ".scan" end

local function write_atomic(path, data)
	local tmp = path .. ".tmp"
	if not U.write_file(tmp, data) then return false end
	pcall(os.remove, path)
	if pcall(os.rename, tmp, path) then return true end
	return U.write_file(path, data)
end

local function caps() return E.cfg.storage end

local function exists(path)
	local f = io.open(path, "rb")
	if f then f:close() return true end
	return false
end

-- Data saved before v3.2 lives under the old key (which flattened "Tiga IG" and "tiga_ig" into one name).
-- Use it until the character has been saved under its new, collision-free key.
local function with_legacy(key, make_path)
	local path = make_path(key)
	local lk = E.legacy_of[key]
	if lk and lk ~= key and not exists(path) and exists(make_path(lk)) then return make_path(lk) end
	return path
end

-- Profiles load in the background (a few ms per frame). Returns the profile table, or nil while loading.
local function get_profile(key)
	local p = E.profiles[key]
	if p then return p end
	if not E.loads[key] then
		local path = with_legacy(key, profile_path)
		local job = PR.start_load(path, caps().max_file_kb, E.cfg.storage.load_slice_ms)
		E.loads[key] = job
		job.key, job.path = key, path
	end
	return nil
end

local function finish_load(job)
	local key = job.key
	E.loads[key] = nil
	local p = job.profile
	if not p then
		local why = job.info and job.info.reason
		if why and why ~= "missing" then
			E.fault(string.format("profile %s could not be read (%s); keeping the file as .bad and starting fresh", key, tostring(why)))
			pcall(os.remove, job.path .. ".bad")
			pcall(os.rename, job.path, job.path .. ".bad")
		end
		-- import a v1/v2 profile (.dat) once, if it is small enough to be safe
		local old, oldwhy = PR.load_legacy(with_legacy(key, legacy_path), 512)
		if old then
			p = old
			say("imported legacy profile " .. key)
		elseif oldwhy and oldwhy ~= "missing" then
			E.fault("legacy profile " .. key .. " skipped: " .. tostring(oldwhy))
		end
	elseif job.info and job.info.bad > 0 then
		E.fault(string.format("profile %s: %d damaged line(s) skipped while loading", key, job.info.bad))
	end
	E.profiles[key] = p or {}
	-- the character scan (optional): real moves, costs, reach and cancel routes read from the character's files
	local sc, sinfo = SCAN.load(scan_path(key), 512)   -- no old-key fallback: a scan from a look-alike character would give wrong moves
	if sc and sc.meta.def and E.defname[key] and sc.meta.def ~= E.defname[key] then
		E.fault(string.format("scan %s ignored: it was made for '%s', this character is '%s' (rescan it)", key, tostring(sc.meta.def), E.defname[key]))
		sc = nil
	elseif sinfo and sinfo.reason ~= "missing" and not sc then
		E.fault(string.format("scan %s ignored (%s)", key, tostring(sinfo.reason)))
	end
	if sc then
		E.scans[key] = sc
		if sinfo and sinfo.bad > 0 then E.fault(string.format("scan %s: %d damaged line(s) skipped", key, sinfo.bad)) end
	end
end

-- ------------------------------------------------------------------ saving
local function keys_brains(key)
	local t = {}
	for _, sl in pairs(E.slots) do
		if sl.brain and sl.brain.p.key == key and not sl.brain.frozen then t[#t + 1] = sl.brain end
	end
	return t
end

local function request_save(key)
	if E.cfg.learning.save_profiles ~= 1 then return end
	if E.queued[key] or (E.job and E.job.key == key) then E.again[key] = true return end
	for _, b in ipairs(keys_brains(key)) do
		if b.dirty then E.queue[#E.queue + 1] = key E.queued[key] = true return end
	end
end

local function start_next_save()
	local i = 1
	while i <= #E.queue do
		local key = E.queue[i]
		local f = E.fail[key]
		if f and f.retry_at > E.tick then
			i = i + 1 -- failed recently: leave it queued, try the others
		else
			table.remove(E.queue, i)
			E.queued[key] = nil
			local bs = keys_brains(key)
			local rb, dirty = bs[1], false
			for _, b in ipairs(bs) do if b.dirty then dirty = true end end
			if rb and dirty then
				PR.prune(rb.p, caps())
				for _, b in ipairs(bs) do b.dirty = false end
				E.job = { key = key, brain = rb, job = PR.start_save(rb.p, profile_path(key), E.cfg.storage.save_slice_ms) }
				return
			end
		end
	end
end

local function finish_save()
	local j = E.job
	E.job = nil
	local key = j.key
	if j.job.ok then
		E.fail[key] = nil
		E.saved[key] = { tick = E.tick, lines = j.job.lines, bytes = j.job.bytes }
		local ok, rep = pcall(j.brain.report, j.brain)
		if ok then write_atomic(dir_prefix() .. key .. ".txt", rep) end
	else
		for _, b in ipairs(keys_brains(key)) do b.dirty = true end
		local f = E.fail[key] or { n = 0 }
		f.n, f.err = f.n + 1, tostring(j.job.err)
		f.retry_at = E.tick + math.min(300, E.cfg.storage.retry_seconds * 2 ^ (f.n - 1)) * 60
		E.fail[key] = f
		E.fault(string.format("saving %s failed (attempt %d): %s", key, f.n, f.err))
	end
	if E.again[key] then E.again[key] = nil request_save(key) end
	E.write_status()
end

-- One unit of background IO per call: loads first, then saves.
local function pump_io_once()
	if E.load_job == nil then
		for _, job in pairs(E.loads) do E.load_job = job break end
	end
	if E.load_job then
		local job = E.load_job
		if PR.step_load(job) then E.load_job = nil finish_load(job) end
		return true
	end
	if not E.job then start_next_save() end
	if E.job then
		if PR.step(E.job.job) then finish_save() end
		return true
	end
	return false
end

function E.pump_io(times)
	for _ = 1, times or 1 do
		local ok, busy = pcall(pump_io_once)
		if not ok then
			E.fault("background save/load error: " .. tostring(busy))
			if E.load_job then E.loads[E.load_job.key] = nil E.profiles[E.load_job.key] = {} E.load_job = nil end
			if E.job then
				for _, b in ipairs(keys_brains(E.job.key)) do b.dirty = true end
				E.fail[E.job.key] = { n = 1, err = tostring(busy), retry_at = E.tick + E.cfg.storage.retry_seconds * 60 }
				E.job = nil
			end
			return
		end
		if not busy then return end
	end
end

-- Finish everything now (match boundaries, shutdown paths). Bounded so it can never hang.
function E.drain()
	local n = 0
	while (E.job or E.load_job or #E.queue > 0 or next(E.loads)) and n < 200000 do
		n = n + 1
		local before = #E.queue
		E.pump_io(1)
		if not E.job and not E.load_job and not next(E.loads) and #E.queue == before and before > 0 then break end -- only backed-off keys left
	end
end

local function save_all()
	local seen = {}
	for _, sl in pairs(E.slots) do
		local b = sl.brain
		if b and not seen[b.p.key] then seen[b.p.key] = true request_save(b.p.key) end
	end
end

-- ------------------------------------------------------------------ status file
function E.write_status()
	if not E.cfg or E.cfg.general.status_file ~= 1 then return end
	pcall(function()
		local L = { string.format("Adaptive AI status  (tick %d, mode %s, round %s, faults logged this session: %d)", E.tick,
			tostring(E.last_mode), tostring(E.last_rno), E.fault_count) }
		L[#L + 1] = string.format("General: skill=%s behavior=%s algorithm=%s apply_to=%s random_skill_aivai=%s",
			tostring(E.cfg.general.skill), tostring(E.cfg.general.behavior), tostring(E.cfg.learning.algorithm), tostring(E.cfg.general.apply_to), tostring(E.cfg.general.random_skill_aivai))
		L[#L + 1] = "Director: " .. tostring(E.cfg.director.preferred) .. " / " .. tostring(E.cfg.director.strength) .. " / " .. tostring(E.cfg.director.pacing)
		L[#L + 1] = string.format("Built-in character AI: %s   Ikemen Auto Guard option: %s   round log: %s", tostring(E.cfg.nativeai.mode),
			E.ag_opt and "on" or "off/unknown", log_path("rounds.csv"))
		L[#L + 1] = ""
		L[#L + 1] = "-- slots"
		for pn = 1, MAX_SLOTS do
			local sl = E.slots[pn]
			if sl then
				L[#L + 1] = string.format("slot %-2d %s %-18s key=%-22s AI level=%s built-in AI=%s  %s", pn, sl.side or "?", tostring(sl.name), tostring(sl.idkey),
					tostring(sl.ai_seen or 0), tostring(sl.native_eff or sl.native or "?"), sl.why or (sl.brain and sl.brain:status_line() or "no brain yet"))
			end
		end
		L[#L + 1] = ""
		L[#L + 1] = "-- profiles (saved to " .. dir_prefix() .. "<key>.aai)"
		local keys = {}
		for k in pairs(E.profiles) do keys[#keys + 1] = k end
		table.sort(keys)
		for _, k in ipairs(keys) do
			local sv, f = E.saved[k], E.fail[k]
			L[#L + 1] = string.format("%-24s %s%s", k, sv and string.format("last saved at tick %d (%d lines, %d KB)", sv.tick, sv.lines, math.floor(sv.bytes / 1024)) or "not saved yet",
				f and string.format("   FAILING x%d: %s", f.n, tostring(f.err)) or "")
		end
		L[#L + 1] = string.format("queue: %d waiting, %s", #E.queue, E.job and ("saving " .. E.job.key) or "idle")
		if #E.releases > 0 then
			L[#L + 1] = ""
			L[#L + 1] = "-- let out of stuck states (adaptive_ai.zss; Prompts.stuck_release)"
			for _, r in ipairs(E.releases) do L[#L + 1] = r end
		end
		write_atomic(log_path("status.txt"), U.concat(L, "\n") .. "\n")
	end)
	E.status_t = E.tick
end

-- ------------------------------------------------------------------ brains
-- NativeAI.mode = auto: how much of the character only its own AI can use decides (scan meta ao = attack states
-- reachable only through AILevel triggers, nm = moves reachable by input). nil = not known yet (still loading).
function E.auto_native(key)
	local sc = key and E.scans[key]
	if not sc then
		E.auto_why = "no scan"
		if key and E.profiles[key] then return "suppress" end
		return nil
	end
	local m = sc.meta or {}
	local ao, nm, am = tonumber(m.ao) or 0, tonumber(m.nm) or 0, tonumber(m.am) or 0
	if m.nm ~= nil and nm == 0 and #(sc.moves or {}) == 0 then
		-- nothing found to press (Tsukuyomi Kei's AI-only .cmd, Grenade's ship that fires from helpers): left to it, the
		-- adaptive AI could only walk. Its own AI plays; the adaptive AI watches (v4.2.4)
		E.auto_why = "the scan found no moves it can do by input: its own AI plays"
		return "native"
	end
	if ao >= 3 and ao >= nm then
		E.auto_why = string.format("%d move(s) only its own AI can do, %d by input: an AI-only character", ao, nm)
		return "native"
	end
	if am >= 3 and am * 2 >= nm then
		-- its own AI starts many things no input was found for (shots fired by helpers, AI-only modes...)
		E.auto_why = string.format("its own AI uses %d state(s) the scan found no input for, against %d move(s) by input", am, nm)
		return "native"
	end
	if ao >= 3 and (tonumber(m.ag) or 0) == 0 then
		E.auto_why = string.format("%d move(s) only its own AI can do: both AIs play", ao)
		return "keep"
	end
	E.auto_why = "the adaptive AI can reach its moves"
	return "suppress"
end

local function slot_ai(pn, sl)
	if sl and sl.lvl_forced then return sl.ai_seen or 8 end -- we set its AI level to 0 ourselves (NativeAI.silence)
	local ai = aiLevel()
	if ai > 0 then
		if sl then sl.ai_seen = ai end
		return ai
	end
	-- NoAILevel (asserted by us to silence the built-in AI) makes aiLevel() return 0: use the level seen before
	if sl and sl.ai_seen and (sl.noai_on or (sl.noai_until or 0) >= E.tick) then return sl.ai_seen end
	return 0
end

local function all_ai()
	for pn = 1, MAX_SLOTS do
		if player(pn) and not isHelper() and slot_ai(pn, E.slots[pn]) == 0 then return false end
	end
	return true
end

local SKILLS = { "novice", "adept", "brawler", "champion", "master" }

local function make_brain(sl, pn, nme, key, sidename, kind, prof)
	local g = E.cfg.general
	if E.rand_skill == nil then
		E.rand_skill = false
		if g.random_skill_aivai == 1 and all_ai() then
			E.rand_skill = { p1 = SKILLS[1 + math.floor(E.rng() * #SKILLS)], p2 = SKILLS[1 + math.floor(E.rng() * #SKILLS)] }
			say("random skills: P1=" .. E.rand_skill.p1 .. " P2=" .. E.rand_skill.p2)
		end
		player(pn)
	end
	local cfg = E.raw_cfg:resolve(nme, sidename, key, E.rand_skill and E.rand_skill[sidename] or nil)
	local b = Brain.new(cfg, prof, nme, E.rng, key)
	b.side, b.observer = sidename, (kind ~= "ai")
	b.native_mode = (kind == "native")
	if g.study_log == 1 then b.study = study_write end
	if cfg.general.console_log == 1 then b.logf = say end
	local ml_text = (cfg.movelist.use_movelist == 1) and safe(getMovelist) or nil
	if type(ml_text) == "string" and ml_text ~= "" then
		b:set_movelist(ML.parse(ml_text, { mh = cfg.timing.motion_hold, bh = cfg.timing.button_hold, cf = cfg.timing.charge_frames }))
	end
	if E.scans[key] then b:set_scan(E.scans[key]) end
	b.next_t = E.tick + pn * 2 -- spread decisions over frames
	sl.brain, sl.matched, sl.fought, sl.round_done, sl.kind = b, false, false, false, kind
	say(string.format("slot %d: %s [%s] %s skill=%s behavior=%s side=%s matches=%d", pn, nme, key, kind, cfg.skill_name, cfg.behavior_name, sidename, prof.matches or 0))
end

-- General.only_chars / skip_chars (v4.2): which characters the Adaptive AI takes at all. A character left out is not
-- touched in any way - its own AI (or Ikemen's) plays, nothing is learned or saved, no balancing. An entry matches the
-- character's folder (chars/kfm -> kfm), its .def file, folder/def, its name or displayname, or its profile key;
-- case does not matter. Per character the same is `NativeAI.mode = off` in a [char:name] section.
local function cfg_list(v)
	local t = {}
	for item in tostring(v or ""):gmatch("[^,;]+") do
		item = item:match("^%s*(.-)%s*$"):lower():gsub("\\", "/")
		item = item:gsub("^%./", ""):gsub("^chars/", ""):gsub("%.def$", "")
		if item ~= "" then t[#t + 1] = item end
	end
	return t
end
function E.char_names(sl, nme)
	local t = {}
	local function add(v) if v ~= nil and tostring(v) ~= "" then t[tostring(v):lower()] = true end end
	add(nme)
	add(safe(displayName))
	if sl and sl.idkey then
		add(sl.idkey)
		local d = E.defname and E.defname[sl.idkey]
		if d then
			add(d)
			local dir, file = d:match("([^/]+)/([^/]+)$")
			add(dir) add(file)
		end
	end
	return t
end
function E.char_allowed(sl, nme)
	local g = E.cfg.general
	local only, skip = cfg_list(g.only_chars), cfg_list(g.skip_chars)
	if #only == 0 and #skip == 0 then return true end
	local names = E.char_names(sl, nme)
	for _, it in ipairs(skip) do if names[it] then return false, "left out by General.skip_chars" end end
	if #only == 0 then return true end
	for _, it in ipairs(only) do if names[it] then return true end end
	return false, "not in General.only_chars"
end

local function slot_kind(sidenum, ai, native)
	if native == "off" then return nil end -- NativeAI.mode = off / General.only_chars, skip_chars: left alone
	local g = E.cfg.general
	local mode = tostring(g.apply_to)
	local ai_on
	if mode == "all" then ai_on = true
	elseif mode == "p1" then ai_on = sidenum == 1
	elseif mode == "p2" then ai_on = sidenum == 2
	else ai_on = ai > 0 and ai >= g.min_ai_level end
	if ai_on and native == "native" and ai > 0 then return "native" end -- the character's own AI plays, we watch and learn
	if ai_on then return "ai" end
	if ai == 0 and E.cfg.learning.observe_humans == 1 and E.cfg.learning.algorithm ~= "reinforcement" then return "human" end
	local tm = E.cfg.teach and tostring(E.cfg.teach.mode) or "off"
	if ai == 0 and (tm == "auto" or tm == "record") then return "human" end -- watched only to record taught examples
	return nil
end

-- ------------------------------------------------------------------ input publishing
-- NativeAI.silence: the NoAILevel flag is asserted from the common state file, whose State -4 runs after the
-- character's own -4. A character that reads its inputs in its own -4 only while AILevel is 0 (POTS-style input readers)
-- would never see the adaptive AI's inputs. For those, the slot's AI level itself is set to 0 while the round is being
-- fought, and put back afterwards. (With AI level 0 Ikemen also reads that player's keys/pad: leave them alone.)
local function want_level_off(sl)
	local mode = tostring(E.cfg.nativeai.silence or "auto")
	if mode == "flag" or type(setAILevel) ~= "function" then return false end
	if mode == "level" then return true end
	local sc = sl.idkey and E.scans[sl.idkey]
	-- (kh: buttons read in a keyctrl helper - such a helper only gets the mod's inputs with the AI level itself at 0;
	-- with the NoAILevel flag alone it got the engine's AI inputs: LB Chizuru, checked in Ikemen GO, v3.24)
	return (sc and sc.meta and (sc.meta.a4 == 1 or sc.meta.kh == 1)) or false
end

local function level_off(sl, off)
	if off and not sl.lvl_forced then
		if pcall(setAILevel, 0) then
			sl.lvl_forced = true
			if not sl.lvl_said then sl.lvl_said = true say(string.format("slot %s: AI level set to 0 while the adaptive AI plays (NativeAI.silence)", tostring(sl.pn))) end
		end
	elseif not off and sl.lvl_forced then
		pcall(setAILevel, sl.ai_seen or 8)
		sl.lvl_forced = false
	end
end

-- adaptive_ai.zss let this character out of a state it was stuck in (map aai_rls = that state + 1): console + status
E.releases = {}
function E.note_release(sl, st)
	local line = string.format("tick %d: %s let out of state %d", E.tick, tostring(sl.name), st)
	print("[AdaptiveAI] " .. line)
	E.releases[#E.releases + 1] = line
	if #E.releases > 12 then table.remove(E.releases, 1) end
end

local function publish(sl, bits, recover, on)
	local rl = E.cmap and E.cmap("aai_rls")
	if rl and rl > 0 then
		mapSet("aai_rls", 0)
		E.note_release(sl, rl - 1)
	end
	-- "keep" leaves the built-in AI running, but some characters (input-buffer systems such as Vans' KOF characters)
	-- refuse all commands while AILevel > 0: their scan says so (ag=1) and the built-in AI is silenced for them anyway
	local sc = sl.native == "keep" and sl.idkey and E.scans[sl.idkey]
	local noai = on and (sl.native == "suppress" or (sc and sc.meta and sc.meta.ag == 1) or false)
	level_off(sl, noai and E.rs == 2 and want_level_off(sl))
	local sig = bits + (recover and 4096 or 0) + (on and 8192 or 0) + (noai and 16384 or 0)
	if sl.sig == sig and E.tick % 20 ~= 0 then return end
	sl.sig = sig
	if sl.noai_on and not noai then sl.noai_until = E.tick + 3 end -- the flag may still be active for a frame or two
	sl.noai_on = noai
	mapSet("aai_on", on and 1 or 0)
	mapSet("aai_nojam", (on and E.cfg.general.replace_builtin_ai == 1) and 1 or 0)
	mapSet("aai_noai", noai and 1 or 0)
	-- the variable the character keeps its built-in AI on in (scan: aiv): adaptive_ai.zss sets it back to 0 while
	-- suppressed - some switch it on in the first frames, before this flag exists, and never off again (v4.1.2)
	local scm = sl.idkey and E.scans[sl.idkey]
	local aiv = scm and scm.meta and tonumber(scm.meta.aiv)
	mapSet("aai_aiv", (noai and aiv and aiv >= 0) and (aiv + 1) or 0)
	-- seconds in one state, no control, before adaptive_ai.zss lets the character out (Prompts.stuck_release)
	local stk = on and (tonumber(E.cfg.prompts and E.cfg.prompts.stuck_release) or 20) or 0
	if sl.stk_pub ~= stk or E.tick % 60 == 0 then sl.stk_pub = stk mapSet("aai_stk", stk) end
	if not on and (sl.atk_pub or 0) ~= 0 and sl.kind ~= "native" then sl.atk_pub = 0 mapSet("aai_atk", 0) end
	for _, m in ipairs(MAPS) do
		mapSet(m[1], (on and bits % (m[2] * 2) >= m[2]) and 1 or 0)
	end
	mapSet("aai_rec", (on and recover) and 1 or 0)
end

function E.release_all()
	for pn, sl in pairs(E.slots) do
		if ((sl.sig and sl.sig ~= 0) or sl.lvl_forced) and player(pn) then publish(sl, 0, false, false) end
	end
end

-- ------------------------------------------------------------------ tag teams
-- Who is off the field: Ikemen GO's tag mode benches the partners with TagOut (standby).
-- add004 (common states of that name, Simul teams): the members not fighting stand by in its states 190190-190199;
-- 190191 / 190192 = waiting, ready to switch in (190192: ready to strike too). Only for characters whose scan says at=1.
-- Uno Tag System (patched into the characters, Simul teams, v3.25.1): stand-by in 1251109-1251115, ready to be called
-- in 1251112-1251114.
local A4_LO, A4_HI = 190190, 190199
local UNO_LO, UNO_HI = 1251109, 1251115
local function meta_of(pn)
	local sl = E.slots and E.slots[pn]
	local sc = sl and sl.idkey and E.scans[sl.idkey]
	return sc and sc.meta
end
local function a4t_of(pn)
	local m = meta_of(pn)
	return (m and m.at == 1) or false
end
E.a4t_of = a4t_of
local function uno_of(pn)
	local m = meta_of(pn)
	return (m and m.ut == 1) or false
end
E.uno_of = uno_of
-- a tag system that keeps its benched members in states of its own (add004, Uno Tag)
local function team_sys_of(pn) return a4t_of(pn) or uno_of(pn) end
E.team_sys_of = team_sys_of
-- (the redirect has to be on the player; pn tells whose scan to look at, for add004 / Uno Tag)
local function bench_state(pn)
	if standby() then return true, true end
	if pn and a4t_of(pn) then
		local st = safe(stateNo)
		if st and st >= A4_LO and st <= A4_HI then return true, (st == 190191 or st == 190192) end
	elseif pn and uno_of(pn) then
		local st = safe(stateNo)
		if st and st >= UNO_LO and st <= UNO_HI then return true, (st >= 1251112 and st <= 1251114) end
	end
	return false, false
end
E.bench_state = bench_state
-- Ikemen's tag states (data/common.const; the same in 1.0 and nightly builds). A partner still leaving the screen is
-- benched already but cannot be called back yet: only one waiting outside can.
local TAG_ST_LO, TAG_ST_HI, TAG_ST_WAIT = 6565600, 6565621, 6565611
E.TAG_ST_WAIT = TAG_ST_WAIT
-- a character map (Lua map() - checked in 1.0 and a nightly build; nil where a build has none)
local function cmap(name)
	if type(map) ~= "function" then return nil end
	return safe(map, name)
end
E.cmap = cmap
-- Everyone on each side: who is out, who waits on the bench, how much life each has. Read at most once a frame.
-- Leaves the redirect on player(pn) for the caller.
function E.teams(pn)
	if E.teams_t ~= E.tick then
		local sides = { {}, {} }
		for q = 1, MAX_SLOTS do
			if player(q) and not isHelper() then
				local sd = safe(teamSide) or ((q % 2 == 1) and 1 or 2)
				if sides[sd] then
					local lm = math.max(1, safe(lifeMax) or 1)
					local benched, ready = bench_state(q)
					local st = safe(stateNo)
					if ready and st and st >= TAG_ST_LO and st <= TAG_ST_HI and st ~= TAG_ST_WAIT then ready = false end
					-- VPFG's universal tag (VP_Tag.zss, built on PotS's tag code) sets this map on every tag member
					local vp = (cmap("_potstag_facing") or 0) ~= 0
					-- VPFG's additions to it (assists, forward + tag button); PotS's own Active Tag has none: there that
					-- press would be a plain switch
					local vpa = vp and ((cmap("_vnix_tag_delay") or 0) ~= 0 or (cmap("_vnix_stunned_cfg") or 0) ~= 0
						or (cmap("_vnix_tag_effect_cfg") or 0) ~= 0)
					-- standby = waiting on the bench, ready to be brought in; out = not the one fighting
					sides[sd][#sides[sd] + 1] = { pn = q, life = safe(life) or 0, lifeMax = lm, standby = ready, benched = benched,
						alive = alive() ~= false, red = safe(redLife), st = st, vp = vp, vpa = vpa, a4 = a4t_of(q), uno = uno_of(q),
						tm = string.lower(tostring(safe(teamMode) or "")),
						vp_gauge = vp and cmap("_pots_dash_gauge") or nil, vp_cost = vp and cmap("_potstag_cfg_cost_counter") or nil,
						-- PotS's Active Tag: the team's tag gauge, kept on its first player (full = a counter tag)
						pots_gauge = vp and cmap("_potstag_taggauge") or nil, pots_max = vp and cmap("_potstag_taggaugemax") or nil,
						pots_cost = vp and cmap("_potstag_cfg_gauge_cost") or nil,
						power = vp and safe(power) or nil }
				end
			end
		end
		E.teams_t, E.teams_v = E.tick, sides
		-- when the member out on the field changes, the side has just switched (Tag.cooldown counts from here)
		E.side_out, E.side_switch_t = E.side_out or {}, E.side_switch_t or {}
		for sd = 1, 2 do
			local out = {}
			for _, m in ipairs(sides[sd]) do if not m.benched and m.alive then out[#out + 1] = m.pn end end
			local sig = table.concat(out, ",")
			if E.side_out[sd] ~= nil and E.side_out[sd] ~= sig then E.side_switch_t[sd] = E.tick end
			E.side_out[sd] = sig
		end
	end
	player(pn)
	return E.teams_v
end

-- ------------------------------------------------------------------ a round that never starts
-- Some characters put up a menu during their intro and wait for a button: Link (Mike Werewolf's edit) with its option
-- "choose your objects" waits for Start. Ikemen's own CPU gets there by pressing buttons at random; the Adaptive AI
-- switches that off, so the round stayed in its intro forever (v3.25.2). After Prompts.intro_wait seconds of intro,
-- Start is tapped every 2 s, and from 10 s later a now and then too.
function E.intro_bits()
	local w = tonumber(E.cfg.prompts and E.cfg.prompts.intro_wait) or 15
	if w <= 0 or E.rs ~= 1 or not E.rs1_t0 then return nil end
	local dt = E.tick - E.rs1_t0 - w * 60
	if dt < 0 then return nil end
	local ph = dt % 120
	if ph < 2 then return BIT.s end
	if dt >= 600 and ph >= 60 and ph < 62 then return BIT.a end
	return nil
end

-- ------------------------------------------------------------------ add004: buttons pressed for a teammate
E.side_cmd = {}
function E.routed_cmd(pn, sidenum)
	local c = E.side_cmd[sidenum]
	if c and c.to == pn and E.tick - c.t <= 1 then return c.bits end
	return nil
end

-- ------------------------------------------------------------------ the adaptive AI's own tag moves
-- Tag / hyper cancels: the partner coming in is told to open with an attack / a super.
E.side_entry = {}

function E.tag_requests(br, pn, sidenum)
	if br.tag_entry_req then
		E.side_entry[sidenum] = { kind = br.tag_entry_req, t = E.tick, from = pn }
		br.tag_entry_req = nil
	end
	if br.entry_used then
		br.entry_used = false
		E.side_entry[sidenum] = nil
	end
end

-- what a leader's brain needs to decide a tag: its partners on the bench and both teams' life
function E.team_view(pn, sidenum)
	local sides = E.teams(pn)
	local mine, theirs = sides[sidenum] or {}, sides[3 - sidenum] or {}
	local v = { mates = {}, waiting = 0, life = 0, opp_life = 0, ko = 0, opp_ko = 0, order = {}, self_standby = false,
		since_switch = E.tick - ((E.side_switch_t or {})[sidenum] or -100000),
		opp_since_switch = E.tick - ((E.side_switch_t or {})[3 - sidenum] or -100000) }
	v.out = 0
	for _, m in ipairs(mine) do
		if m.vp then v.vp = true end
		if m.vpa then v.vpa = true end
		if m.uno and m.tm ~= "tag" then v.uno = true end
		-- add004: its system reads the buttons of the team's first player (lowest player number) for everyone
		if m.a4 and m.tm ~= "tag" then
			v.a4 = true
			if not v.a4_root or m.pn < v.a4_root then v.a4_root = m.pn end
		end
		if m.pn == pn then
			v.self_standby = m.benched
			v.vp_gauge, v.vp_cost = m.vp_gauge, m.vp_cost
		end
		if m.pots_max and m.pots_max > 0 and (not v.pots_root or m.pn < v.pots_root) then
			v.pots_root = m.pn
			v.pots_ready = (m.pots_gauge or 0) >= m.pots_max * (m.pots_cost or 100) / 100
		end
		if not m.benched and m.alive and m.life > 0 then v.out = v.out + 1 end
		v.life = v.life + math.max(0, m.life)
		if not m.alive or m.life <= 0 then v.ko = v.ko + 1 end
		v.order[#v.order + 1] = m.pn
		if m.pn ~= pn then
			v.mates[#v.mates + 1] = m
			if m.standby and m.alive and m.life > 0 then v.waiting = v.waiting + 1 end
		end
	end
	for _, m in ipairs(theirs) do
		v.opp_life = v.opp_life + math.max(0, m.life)
		if not m.alive or m.life <= 0 then v.opp_ko = v.opp_ko + 1 end
	end
	return v
end

-- nearest enemy that is actually fighting (skips benched tag partners / turns reserves / the KO'd)
local function find_enemy(pn)
	for i = 0, 3 do
		player(pn)
		if enemyNear(i) then
			if not bench_state(safe(playerNo)) and alive() then return i end
		else
			break
		end
	end
	player(pn)
	return nil
end

-- ------------------------------------------------------------------ match boundaries
-- Called when a new match starts: queue everything, finish saving, then forget in-memory state so the next
-- match re-reads the config, the characters' files (a GUI "reset" takes effect) and identities.
function E.finish_match()
	pcall(E.release_all)
	E.settle_until = E.tick + 3
	for _, sl in pairs(E.slots) do               -- what teaching did this match (Teach section), for the console / log
		local b = sl.brain
		if b and ((b.teach_new or 0) > 0 or (b.teach_n or 0) > 0) then
			say(string.format("teach: %s stored %d example(s) this match (%d kept), copied them %d time(s)", tostring(b.name),
				b.teach_new or 0, b:teach_count(), b.teach_n or 0))
			b.teach_new, b.teach_n = 0, 0
		end
	end
	save_all()
	E.drain()
	E.profiles, E.scans, E.loads, E.load_job, E.idc, E.legacy_of, E.defname, E.rand_skill = {}, {}, {}, nil, {}, {}, {}, nil
	E.side_entry = {}
	for _, sl in pairs(E.slots) do
		sl.brain, sl.matched, sl.round_done, sl.fought, sl.idkey, sl.sig, sl.why, sl.native = nil, false, false, false, nil, nil, nil, nil
	end
	E.load_config()
	E.write_status()
end

-- ------------------------------------------------------------------ round timer / round log
-- timeRemaining() units differ between builds and game speeds, so measure how fast it counts down and convert to frames.
local function update_timer(rs, rno)
	local tr = safe(timeRemaining)
	if type(tr) ~= "number" then E.time_left = nil return nil end
	if rs ~= 2 then
		if rs < 2 then E.tr0 = nil end
		return tr
	end
	if not E.tr0 or E.tr_round ~= rno or tr > E.tr0v then E.tr0, E.tr0v, E.tr_round = E.tick, tr, rno end
	if tr < 0 then E.time_left = -1
	elseif E.tick - E.tr0 >= 90 and E.tr0v > tr then E.time_left = tr / ((E.tr0v - tr) / (E.tick - E.tr0))
	else E.time_left = nil end
	return tr
end

local RL_HEAD = "date,mode,match,round,p1,p2,winner,cause,seconds,p1_life,p2_life,p1_attacks,p1_hits,p1_blocked,p1_throws,p2_attacks,p2_hits,p2_blocked,p2_throws,p1_builtin_ai,p2_builtin_ai,p1_push,p2_push"
E.RL_HEAD = RL_HEAD

-- One line per round in save/adaptive_ai_rounds.csv (KO or time-out, how long, who blocked what). tools/simulate.py reads it.
function E.log_round(entries, cause, mode, mno, rno)
	if E.cfg.general.round_log ~= 1 then return end
	local ok, err = pcall(function()
		local path = log_path("rounds.csv")
		local f = io.open(path, "rb")
		local size = 0
		if f then size = f:seek("end") or 0 f:close() end
		if size > 1024 * 1024 then pcall(os.remove, path .. ".old") pcall(os.rename, path, path .. ".old") size = 0 end
		local function blank() return { keys = {}, life = 0, n = 0, atk = 0, hit = 0, blk = 0, thr = 0, nat = 0, push = 0, won = false, lost = false } end
		local side = { p1 = blank(), p2 = blank() }
		for _, e in ipairs(entries) do
			local t = side[e.side]
			if t then
				t.keys[#t.keys + 1] = e.key
				t.life, t.n = t.life + e.life, t.n + 1
				local r = e.stats
				if r then
					t.atk, t.hit, t.blk, t.thr, t.nat = t.atk + r.atk, t.hit + r.hit, t.blk + r.blk, t.thr + r.thr, t.nat + (r.native or 0)
					if (r.push or 0) > t.push then t.push = r.push end
				end
				if e.result == "win" then t.won = true elseif e.result == "loss" then t.lost = true end
			end
		end
		local winner = (side.p1.won or side.p2.lost) and "p1" or ((side.p2.won or side.p1.lost) and "p2" or "draw")
		local function pct(t) return t.n > 0 and math.floor(t.life / t.n + 0.5) or 0 end
		local secs = E.fight_t0 and (E.tick - E.fight_t0) / 60 or 0
		local m = tostring(mode):gsub(",", " ")
		local line = string.format("%s,%s,%d,%d,%s,%s,%s,%s,%.1f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.2f,%.2f",
			os.date and os.date("%Y-%m-%d %H:%M:%S") or "?", m, mno or 0, rno or 0,
			U.concat(side.p1.keys, "+"), U.concat(side.p2.keys, "+"), winner, tostring(cause), secs, pct(side.p1), pct(side.p2),
			side.p1.atk, side.p1.hit, side.p1.blk, side.p1.thr, side.p2.atk, side.p2.hit, side.p2.blk, side.p2.thr, side.p1.nat, side.p2.nat,
			side.p1.push, side.p2.push)
		local out = io.open(path, "ab")
		if out then
			if size == 0 then out:write(RL_HEAD, "\n") end
			out:write(line, "\n")
			out:close()
		end
	end)
	if not ok then warn_once("roundlog", "round log could not be written: " .. tostring(err)) end
end

-- Balance ratings: only rounds where every fighter was CPU-controlled, and no character stood on both sides.
function E.rate_round(entries)
	if not E.cfg.balance or E.cfg.balance.mode ~= "auto" then return end
	local sides, keys = { p1 = {}, p2 = {} }, { p1 = {}, p2 = {} }
	local res
	for _, e in ipairs(entries) do
		if e.kind ~= "ai" and e.kind ~= "native" then return end -- a human took part: not a fair measure of the character
		local t = sides[e.side]
		if t and e.brain then
			t[#t + 1] = e.brain
			keys[e.side][e.key] = true
			if e.side == "p1" then res = (e.result == "win" and 1) or (e.result == "loss" and 0) or 0.5 end
		end
	end
	for k in pairs(keys.p1) do if keys.p2[k] then return end end
	if res == nil or #sides.p1 == 0 or #sides.p2 == 0 then return end
	local ok, err = pcall(Brain.rate_round, sides.p1, sides.p2, res)
	if not ok then warn_once("rate", "balance rating failed: " .. tostring(err)) end
end

-- ------------------------------------------------------------------ main loop
function E.step()
	if not E.cfg then E.load_config() end
	E.tick = E.tick + 1
	local mode = tostring(safe(gameMode) or "")
	local rs, rno = roundState(), roundNo()
	E.rs = rs
	if rs == 1 then E.rs1_t0 = E.rs1_t0 or E.tick else E.rs1_t0 = nil end
	local over = safe(matchOver) or false
	local mno = safe(matchNo) or 0

	-- match boundary: match number changed, round counter restarted, a finished match was replaced, or mode changed
	local nm = E.last_match ~= nil and (mno ~= E.last_match or rno < (E.last_rno or 1) or (E.last_over and not over) or mode ~= E.last_mode)
	E.last_match, E.last_rno, E.last_over, E.last_mode = mno, rno, over, mode
	if nm then E.finish_match() end
	local tr = update_timer(rs, rno)
	if rs == 2 and not E.in_fight then E.in_fight, E.fight_t0 = true, E.tick end
	if rs < 2 then E.in_fight = false end
	-- how this round ended (decided once, on the first frame after the fight stops)
	if rs >= 3 and not E.round_cause then
		if type(tr) == "number" and tr >= 0 then E.round_cause = (tr == 0) and "timeout" or "ko"
		else E.round_cause = "unknown" end
		E.round_entries, E.round_logged = {}, false
	elseif rs <= 2 then E.round_cause, E.round_entries, E.round_logged = nil, nil, false end

	if E.cfg.general.enabled ~= 1 or in_list(E.cfg.general.disabled_modes, mode) then
		if E.active then save_all() E.drain() E.release_all() E.active = false E.write_status() end
		return
	end
	E.active = true
	local frozen = in_list(E.cfg.general.frozen_modes, mode)

	-- background IO first; faster once the match is over (win-pose frames are free time)
	E.pump_io((rs >= 3 and over) and 4 or 1)

	local settling = E.tick <= (E.settle_until or 0) -- just after a match change: let our old flags expire first
	-- which sides have a person playing (Sparring: the AI keeps its own handicap against people)
	E.human_side = { false, false }
	if not settling then
		for q = 1, MAX_SLOTS do
			if player(q) and not isHelper() and slot_ai(q, E.slots[q]) == 0 then
				local sd = safe(teamSide) or ((q % 2 == 1) and 1 or 2)
				if sd == 1 or sd == 2 then E.human_side[sd] = true end
			end
		end
	end
	for pn = 1, MAX_SLOTS do
		local sl = E.slots[pn]
		if settling then
			-- nothing yet: kinds are decided once the previous match's NoAILevel flags have worn off
		elseif not player(pn) then
			if sl then
				if sl.brain then request_save(sl.brain.p.key) end
				E.slots[pn] = nil
			end
		elseif not isHelper() then
			if not sl then sl = { pn = pn } E.slots[pn] = sl end
			local sidenum = safe(teamSide) or ((pn % 2 == 1) and 1 or 2)
			local sidename = sidenum == 1 and "p1" or "p2"
			sl.side, sl.member = sidename, math.ceil(pn / 2)
			local ai = slot_ai(pn, sl)
			local nme = name()
			if not sl.idkey or sl.name ~= nme then
				sl.idkey, sl.name, sl.native = identity(pn, nme), nme, nil
			end
			if not sl.native or sl.native_auto or sl.native_study then -- what to do with its built-in AI (NativeAI.mode, per character too)
				local m = (sl.native_auto and "auto") or (sl.native_study and "study")
				if not m then
					local ok, c = pcall(E.raw_cfg.resolve, E.raw_cfg, nme, sidename, sl.idkey)
					m = ok and type(c) == "table" and c.nativeai and tostring(c.nativeai.mode) or "suppress"
					if m == "0" or m == "false" then m = "off" end -- the cfg reader turns "off" into 0
					sl.study_need = ok and type(c) == "table" and c.nativeai and tonumber(c.nativeai.study_rounds) or 6
					player(pn)
				end
				if m == "study" then
					-- its own AI plays (and is learned from) until study_rounds rounds have been watched, then Adaptive AI
					-- takes over with what it learned. Decided before the first round of a match only, never mid-match:
					-- an AI patch switched on at round start would stay on.
					local pr = E.profiles[sl.idkey]
					if pr then
						local seen = tonumber(pr.nat_rounds) or 0
						sl.native = seen >= (sl.study_need or 6) and "suppress" or "native"
						sl.native_study = nil
						say(string.format("%s: NativeAI.mode study -> %s (%d of %d rounds watched)", tostring(nme), sl.native, seen, sl.study_need or 6))
					elseif rs >= 2 then
						sl.native, sl.native_study = "native", nil  -- profile still loading when the fight began: keep watching
					else
						sl.native, sl.native_study = "native", true
						get_profile(sl.idkey)
					end
				elseif m == "auto" then
					local am = E.auto_native(sl.idkey)
					sl.native_auto = not am                -- not known until the scan / profile has loaded
					sl.native = am or "suppress"
					if am and am ~= "suppress" then
						say(string.format("%s: NativeAI.mode auto -> %s (%s)", tostring(nme), am, E.auto_why or ""))
					end
				else
					sl.native = (m == "keep" or m == "native" or m == "off") and m or "suppress"
				end
			end
			-- General.only_chars / skip_chars: checked every frame (cheap) so a cfg reload takes effect at once
			local allowed, why_out = E.char_allowed(sl, nme)
			player(pn)
			if not allowed then sl.native_eff, sl.why_out = "off", why_out
			elseif sl.native == "off" then sl.native_eff, sl.why_out = "off", "NativeAI.mode = off for this character"
			else sl.native_eff, sl.why_out = sl.native, nil end
			if sl.brain and sl.brain.p.key ~= sl.idkey then
				request_save(sl.brain.p.key) -- a different character moved into this slot
				sl.brain = nil
			end

			local kind = slot_kind(sidenum, ai, sl.native_eff)
			if sl.brain and sl.kind ~= kind then request_save(sl.brain.p.key) sl.brain = nil end
			if not kind then
				sl.why = sl.why_out or ai == 0 and "human-controlled (not watched: Learning.observe_humans=0 or algorithm=reinforcement)" or ("CPU below Ikemen AI level " .. tostring(E.cfg.general.min_ai_level))
				if sl.sig and sl.sig ~= 0 then publish(sl, 0, false, false) end
			else
				local active = (not bench_state(pn)) and alive()
				-- round bookkeeping applies to everyone who fought, benched or not
				if rs <= 2 then sl.round_done = false end
				if rs >= 3 and sl.brain and sl.fought and not sl.round_done then
					sl.round_done = true
					sl.brain.frozen = frozen
					local res = (win() and "win") or (lose() and "loss") or "draw"
					local cause = E.round_cause
					if cause == "unknown" then cause = nil end
					sl.brain:round_end(res, cause)
					request_save(sl.idkey)
					say(nme .. " round " .. res .. " (" .. tostring(E.round_cause) .. ")")
					if E.round_entries then
						E.round_entries[#E.round_entries + 1] = { side = sidename, key = sl.idkey, result = res,
							life = 100 * (safe(life) or 0) / math.max(1, safe(lifeMax) or 1), stats = sl.brain.last_round,
							brain = sl.brain, kind = kind }
					end
				end
				if rs < 2 then sl.fought, sl.said_open = false, false end

				-- a tag decision is judged a few seconds later, also while its maker sits on the bench
				if sl.brain and sl.brain.tag_pend and #sl.brain.tag_pend > 0 then
					sl.brain:tag_settle(E.tick, E.team_view(pn, sidenum), rs)
				end
				local eidx = active and find_enemy(pn) or nil
				if not active or eidx == nil then
					player(pn)
					if not sl.brain and alive() then get_profile(sl.idkey) player(pn) end -- ready before it is tagged in
					sl.why = active and "no enemy to fight" or "benched / KO'd"
					local rc = E.routed_cmd(pn, sidenum)
					-- add004 / Uno Tag stand-by: stays under the Adaptive AI (its own AI silenced, no buttons). add004's team's first
					-- player's buttons drive add004's switches and strikes: the engine's random CPU buttons must not.
					if kind == "ai" and (rc or (team_sys_of(pn) and alive())) then publish(sl, rc or 0, false, true)
					elseif sl.sig and sl.sig ~= 0 then publish(sl, 0, false, false) end
				else
					player(pn)
					local prof = sl.brain and sl.brain.p or get_profile(sl.idkey)
					if not prof then
						sl.why = "loading profile..." -- the engine's own AI plays until it is ready
						if sl.sig and sl.sig ~= 0 then publish(sl, 0, false, false) end
					else
						if not sl.brain then make_brain(sl, pn, nme, sl.idkey, sidename, kind, prof) end
						sl.why = nil
						local br = sl.brain
						br.frozen = frozen
						br:set_vs_human(kind == "ai" and E.human_side[3 - sidenum])
						br:set_skill(ai > 0 and ai or 8)
						-- Balance.damage: damage multiplier, handed to the character only around the start of each round
						-- (Ikemen resets the multiplier every round; applying it once leaves characters' own mid-round changes alone)
						local dm = 0
						if kind ~= "human" and (rs < 2 or (rs == 2 and E.tick - (E.fight_t0 or E.tick) < 10)) then
							local m = br:damage_mult()
							if m ~= 1 then dm = math.floor(m * 100 + 0.5) end
						end
						if (sl.atk_pub or 0) ~= dm then sl.atk_pub = dm mapSet("aai_atk", dm) end
						local me = snap()
						if #br.hints > 0 or (br.watch_vars and #br.watch_vars > 0) then
							me.vars = {}
							for _, h in ipairs(br.hints) do
								me.vars[h.kind .. h.idx] = safe(h.kind == "var" and var or fvar, h.idx) or 0
							end
							-- variables the scan says moves depend on (ammo, notes, the stand that is out)
							if var then
								for _, n in ipairs(br.watch_vars or {}) do me.vars["var" .. n] = safe(var, n) end
							end
						end
						local dist = p2BodyDistX()
						local disty = p2BodyDistY()
						enemyNear(eidx)
						local opp = snap()
						opp.key = identity(opp.pn, opp.name)
						-- Sparring.own_profile: what works against a person playing this character is learned apart
						if br.vs_human and br.c.sparring and Brain.onoff(br.c.sparring.own_profile) == "on" and opp.pn
							and slot_ai(opp.pn, E.slots[opp.pn]) == 0 then
							opp.key = "you_" .. opp.key
						end
						if eidx ~= 0 then dist = (opp.posX - me.posX) * me.facing - 30 end
						player(pn)
						if rs == 2 then
							if not sl.matched then
								br:match_start(opp.key)
								sl.matched, sl.last_save = true, E.tick
							elseif br.opp_name ~= U.safe_name(opp.key) then
								br:set_opponent(opp.key)
							end
							sl.fought = true
						end
						local obs = { t = E.tick, roundState = rs, dist = dist, disty = disty, me = me, opp = opp,
							timeLeft = E.time_left, autoguard = E.ag_opt }
						if br.c.tag and br.c.tag.mode ~= "off" and br.c.tag.mode ~= 0 then
							obs.team = E.team_view(pn, sidenum)
							-- just came in through a tag / hyper cancel: open with an attack / a super
							local en = E.side_entry[sidenum]
							if en and en.from ~= pn and E.tick - en.t < 150 then obs.entry = en.kind end
						end
						if kind ~= "ai" then
							if sl.sig and sl.sig ~= 0 then publish(sl, 0, false, false) end -- was AI-controlled until now
							br:tick_observer(obs)
						else
							-- VPFG 3.0: clash, Safe Fall (what the AI mashes or presses for; brain B:mash)
							player(pn)
							local cm = E.cmap
							br.vpx = cm and { clash = cm("_vnix_clash") or 0, safefall = cm("_vnix_safefall_cfg_enable") or 0 } or nil
							local bits, rec = br:tick(obs)
							local ib = E.intro_bits()
							if ib then bits = ib end
							-- a choice the character offers in its intro (Reiko's style): picked and learned by the brain
							if rs == 1 and E.rs1_t0 and not ib then
								local pb = br:picker_bits(E.tick - E.rs1_t0, rno)
								if pb then bits = pb end
							end
							-- add004: a team button press goes out through the team's first player (next frame)
							if br.route_t == obs.t and obs.team and obs.team.a4_root and obs.team.a4_root ~= pn then
								E.side_cmd[sidenum] = { bits = bits, t = E.tick, to = obs.team.a4_root }
								bits = 0
							end
							local rc = E.routed_cmd(pn, sidenum)
							if rc then bits = rc end
							-- VPFG 3.0: Start in the intro is "Declaration of Victory" (round 1: lose that round and the
							-- next one starts KO'd) or "Duel" (deciding round). Our brain only ever taps Start in an intro
							-- to pick an intro option or to get out of an intro stuck on a menu, so it is held back there
							-- for Prompts.intro_wait + 45 s (a really stuck intro still gets its Start after that).
							if rs == 1 and cm and type(bits) == "number" and bits % (2 * BIT.s) >= BIT.s
								and ((cm("_vnix_declaration_cfg_enable") or 0) ~= 0 or (cm("_vnix_duel_cfg_enable") or 0) ~= 0)
								and E.rs1_t0 and E.tick - E.rs1_t0 < ((tonumber(E.cfg.prompts and E.cfg.prompts.intro_wait) or 15) + 45) * 60 then
								bits = bits - BIT.s
							end
							publish(sl, bits, rec, true)
							E.tag_requests(br, pn, sidenum)
						end
						if sl.matched and E.tick - (sl.last_save or 0) > E.cfg.general.autosave_seconds * 60 then
							sl.last_save = E.tick
							request_save(sl.idkey)
						end
					end
				end
			end
		end
	end
	player(1) -- leave the redirect on a sane default
	if E.round_entries and not E.round_logged and #E.round_entries > 0 then
		E.round_logged = true
		E.log_round(E.round_entries, E.round_cause, mode, mno, rno)
		if not frozen then E.rate_round(E.round_entries) end
	end
	if E.tick - E.status_t > 900 then E.write_status() end
	if E.tick % 600 == 0 then
		E.flush_study()
		for key in pairs(E.fail) do request_save(key) end -- retry failed saves once their back-off expires
	end
end

return E
