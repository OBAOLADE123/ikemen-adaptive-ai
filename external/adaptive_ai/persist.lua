-- Adaptive AI :: persist.lua
-- Saving/loading learned profiles, designed around the limits of the Lua VM inside Ikemen GO
-- (gopher-lua): table.concat/unpack push every element onto a small fixed register stack, so
-- anything that builds one giant string or table constructor eventually dies with
-- "registry overflow". This module therefore
--   * streams a line-based text format straight to a file (never one big string),
--   * writes in small time slices (a coroutine, a few hundred lines per frame),
--   * replaces the old file atomically (write .tmp, then rename),
--   * bounds the profile with caps, evicting the least-experienced knowledge first,
--   * loads line by line and ignores damaged lines instead of failing.
local U = require("external.adaptive_ai.util")
local TEACH = require("external.adaptive_ai.teach")
local P = {}

P.FORMAT = "AAI3"
P.DEFAULT_CAPS = { max_rows = 400, max_entries = 24, max_opponents = 8, max_opp_rows = 120, max_macros = 300,
	max_routes = 40, max_pairs = 200, max_file_kb = 2048 }

-- ------------------------------------------------------------------ encoding
local function enc(s)
	return (tostring(s):gsub("[^%w_%-]", function(c) return string.format("%%%02x", c:byte()) end))
end
local function dec(s)
	return (s:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end))
end
P.enc, P.dec = enc, dec

-- numbers without exponents (gopher-lua's tonumber cannot read "1e-05")
local function num(v)
	if v ~= v or v == math.huge or v == -math.huge then return "0" end
	if v == math.floor(v) and math.abs(v) < 1e15 then return string.format("%d", v) end
	local s = string.format("%.5f", v)
	s = s:gsub("0+$", ""):gsub("%.$", "")
	if s == "-0" or s == "" then s = "0" end
	return s
end

local function val(v)
	local t = type(v)
	if t == "number" then return num(v) end
	if t == "boolean" then return v and "true" or "false" end
	return enc(v)
end

local function parse_val(s)
	local n = tonumber(s)
	if n then return n end
	if s == "true" then return true elseif s == "false" then return false end
	return dec(s)
end

local function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
P.count = count

-- ------------------------------------------------------------------ caps / pruning
-- How much a learned value is worth keeping: visits x strength. A strongly learned "avoid" or "prefer" matters far
-- more than a frequently seen neutral value, and a neutral one is cheap to relearn.
local function info(e) return (e.n or 0) * (math.abs(e.q or 0) + 0.05) end

-- Entries for moves flagged dead can never be chosen again, so they are evicted before anything else.
local function row_total(row, dead)
	local s = 0
	for aid, e in pairs(row) do if not (dead and dead[aid]) then s = s + info(e) end end
	return s
end

-- Keep the `max_rows` most informative rows and the `max_entries` most informative entries of each row.
local function trim_rows(tbl, max_rows, max_entries, dead)
	for _, row in pairs(tbl) do
		if dead then for aid in pairs(row) do if dead[aid] then row[aid] = nil end end end
		if count(row) > max_entries then
			local arr = {}
			for aid, e in pairs(row) do arr[#arr + 1] = { aid, info(e) } end
			table.sort(arr, function(a, b) return a[2] > b[2] end)
			for i = max_entries + 1, #arr do row[arr[i][1]] = nil end
		end
		if next(row) == nil then -- keep tbl valid: empty rows are removed below
		end
	end
	if dead then for ck, row in pairs(tbl) do if next(row) == nil then tbl[ck] = nil end end end
	local nrows = count(tbl)
	if nrows > max_rows then
		local arr = {}
		for ck, row in pairs(tbl) do arr[#arr + 1] = { ck, row_total(row, dead) } end
		table.sort(arr, function(a, b) return a[2] < b[2] end)
		for i = 1, nrows - max_rows do tbl[arr[i][1]] = nil end
	end
end

function P.prune(p, caps)
	caps = caps or P.DEFAULT_CAPS
	local dead = {}
	for id, m in pairs(p.macros or {}) do if m.dead then dead[id] = true end end
	trim_rows(p.q1 or {}, caps.max_rows, caps.max_entries, dead)
	trim_rows(p.q2 or {}, caps.max_rows, caps.max_entries, dead)
	if p.opp and count(p.opp) > caps.max_opponents then
		local arr = {}
		for name, o in pairs(p.opp) do arr[#arr + 1] = { name, o.seen or 0 } end
		table.sort(arr, function(a, b) return a[2] < b[2] end)
		for i = 1, #arr - caps.max_opponents do p.opp[arr[i][1]] = nil end
	end
	for _, o in pairs(p.opp or {}) do trim_rows(o.q1 or {}, caps.max_opp_rows, math.max(4, math.floor(caps.max_entries / 2)), dead) end
	if p.macros and count(p.macros) > caps.max_macros then
		local arr = {}
		for id, m in pairs(p.macros) do arr[#arr + 1] = { id, (m.dead and 0 or 1) * 1000000 + (m.uses or 0) } end
		table.sort(arr, function(a, b) return a[2] < b[2] end)
		for i = 1, #arr - caps.max_macros do p.macros[arr[i][1]] = nil end
	end
	if p.routes and count(p.routes) > caps.max_routes then
		local arr = {}
		for k, r in pairs(p.routes) do arr[#arr + 1] = { k, (r.seen or 0) * (r.hits or 1) } end
		table.sort(arr, function(a, b) return a[2] < b[2] end)
		for i = 1, #arr - caps.max_routes do p.routes[arr[i][1]] = nil end
	end
	if p.pairs and count(p.pairs) > 0 then trim_rows(p.pairs, caps.max_pairs, caps.max_entries) end
end

-- ------------------------------------------------------------------ saving
local function keys_of(t)
	local arr = {}
	for k in pairs(t) do arr[#arr + 1] = k end
	return arr
end

local function sorted_keys(t)
	local arr = keys_of(t)
	table.sort(arr, function(a, b)
		local ta, tb = type(a), type(b)
		if ta ~= tb then return ta < tb end
		return a < b
	end)
	return arr
end

-- Starts a time-sliced save. Call P.step(job) once per frame until it returns true.
-- slice_ms = CPU time one P.step may use (nil = unlimited). job.ok / err / lines / bytes describe the result.
function P.start_save(p, path, slice_ms)
	local job = { path = path, tmp = path .. ".tmp", lines = 0, bytes = 0, done = false, ok = false,
		slice_s = slice_ms and slice_ms / 1000 or nil, t0 = os.clock() }
	local f, err = io.open(job.tmp, "wb")
	if not f then
		job.done, job.err = true, "cannot open " .. job.tmp .. ": " .. tostring(err)
		return job
	end
	job.file = f
	local buf, nb = {}, 0
	local function flush()
		if nb > 0 then
			local s = table.concat(buf, "\n", 1, nb) .. "\n" -- nb <= 100: far below the register limit
			f:write(s)
			job.bytes = job.bytes + #s
			nb = 0
		end
	end
	local function emit(line)
		nb = nb + 1
		buf[nb] = line
		job.lines = job.lines + 1
		if nb >= 100 then flush() end
		if job.slice_s and job.lines % 50 == 0 and os.clock() - job.t0 >= job.slice_s then coroutine.yield() end
	end
	job.co = coroutine.create(function()
		emit(P.FORMAT)
		for _, k in ipairs(sorted_keys(p)) do
			local v = p[k]
			if type(v) == "number" then emit("n " .. enc(k) .. " " .. num(v))
			elseif type(v) == "string" then emit("s " .. enc(k) .. " " .. enc(v)) end
		end
		for _, id in ipairs(sorted_keys(p.macros or {})) do
			local m = p.macros[id]
			if m then
				local parts = { "m", enc(id) }
				for _, k in ipairs(sorted_keys(m)) do
					local v = m[k]
					if v ~= nil and type(v) ~= "table" then parts[#parts + 1] = enc(k) .. "=" .. val(v) end
				end
				emit(table.concat(parts, " "))
			end
		end
		for _, ck in ipairs(sorted_keys(p.q1 or {})) do
			local row = p.q1[ck]
			if row then for _, aid in ipairs(keys_of(row)) do local e = row[aid]
				if e then emit(string.format("q 1 %s %s %s %d", ck, aid, num(e.q or 0), e.n or 0)) end end end
		end
		for _, ck in ipairs(sorted_keys(p.q2 or {})) do
			local row = p.q2[ck]
			if row then for _, aid in ipairs(keys_of(row)) do local e = row[aid]
				if e then emit(string.format("q 2 %s %s %s %d", ck, aid, num(e.q or 0), e.n or 0)) end end end
		end
		for _, name in ipairs(sorted_keys(p.opp or {})) do
			local o = p.opp[name]
			if o then
				local en = enc(name)
				emit(string.format("o %s %d %d %d", en, o.rounds or 0, o.wins or 0, o.seen or 0))
				-- extras (learned aggression, time-outs, how much this opponent blocks); older versions skip this line
				if o.push or o.to or o.gb then
					emit(string.format("ox %s push=%s to=%d gb=%s gn=%d", en, num(o.push or 0), o.to or 0, num(o.gb or 0), o.gn or 0))
				end
				for _, ck in ipairs(sorted_keys(o.q1 or {})) do
					local row = o.q1[ck]
					if row then for _, aid in ipairs(keys_of(row)) do local e = row[aid]
						if e then emit(string.format("oq %s %s %s %s %d", en, ck, aid, num(e.q or 0), e.n or 0)) end end end
				end
				for _, db in ipairs(sorted_keys(o.model or {})) do
					local m = o.model[db]
					if m then emit(string.format("om %s %s %d %d %d %d", en, db, m.atk or 0, m.blk or 0, m.jmp or 0, m.idle or 0)) end
				end
				for _, sn in ipairs(sorted_keys(o.range or {})) do emit(string.format("or %s %s %s", en, sn, num(o.range[sn]))) end
				for _, sn in ipairs(sorted_keys(o.whiff or {})) do emit(string.format("ow %s %s %s", en, sn, num(o.whiff[sn]))) end
			end
		end
		for _, k in ipairs(sorted_keys(p.routes or {})) do
			local r = p.routes[k]
			if r then emit(string.format("cr %d %d %s %s", r.hits or 0, r.seen or 0, num(r.dmg or 0), enc(k))) end
		end
		for _, pv in ipairs(sorted_keys(p.pairs or {})) do
			local row = p.pairs[pv]
			if row then for _, nx in ipairs(keys_of(row)) do local e = row[nx]
				if e then emit(string.format("cp %s %s %s %d %s", enc(pv), enc(nx), num(e.q or 0), e.n or 0, num(e.dmg or 0))) end end end
		end
		for _, sn in ipairs(sorted_keys(p.obs or {})) do
			local e = p.obs[sn]
			if e then emit(string.format("ob %s %d %d %s %s", sn, e.n or 0, e.hits or 0, num(e.dmg or 0), num(e.range or 0))) end
		end
		-- taught cases (teach.lua), oldest first
		local tl = p._ts and p._ts.list or p.teach
		if tl then for i = 1, #tl do emit(TEACH.line(tl[i], enc, num)) end end
		flush()
	end)
	return job
end

local function close_quiet(job)
	if job.file then pcall(job.file.close, job.file) job.file = nil end
end

-- Advance a save job by one slice. Returns true when finished (check job.ok).
function P.step(job)
	if job.done then return true end
	job.t0 = os.clock()
	local ok, err = coroutine.resume(job.co)
	if not ok then
		job.done, job.err = true, tostring(err)
		close_quiet(job)
		pcall(os.remove, job.tmp)
		return true
	end
	if coroutine.status(job.co) == "dead" then
		close_quiet(job)
		pcall(os.remove, job.path) -- rename does not replace on every platform
		local rok, rerr = pcall(os.rename, job.tmp, job.path)
		if rok and rerr ~= nil and rerr ~= false then
			job.ok = true
		else
			job.err = "rename failed: " .. tostring(rerr)
		end
		job.done = true
	end
	return job.done
end

-- Convenience for tests/shutdown paths: run a whole save immediately.
function P.save_now(p, path)
	local job = P.start_save(p, path, nil)
	while not P.step(job) do end
	return job
end

-- ------------------------------------------------------------------ loading
local function ensure(t, k) local v = t[k] if not v then v = {} t[k] = v end return v end

local function new_opp(p, name)
	local o = p.opp[name]
	if not o then o = { q1 = {}, model = {}, range = {}, whiff = {}, rounds = 0, wins = 0, seen = 0 } p.opp[name] = o end
	return o
end

-- Parse one line into profile p. Returns false for damaged/unknown lines (they are skipped).
local function parse_line(p, line)
	local tag = line:match("^(%a+) ")
	if tag == "q" then
		local lv, c, aid, q, n = line:match("^q ([12]) (%-?%d+) (%S+) (%-?[%d%.]+) (%d+)$")
		if not lv then return false end
		local tbl = (lv == "1") and p.q1 or p.q2
		c = tonumber(c)
		local row = tbl[c]
		if not row then row = {} tbl[c] = row end
		row[aid] = { q = tonumber(q), n = tonumber(n) }
		return true
	elseif tag == "oq" then
		local name, c, aid, q, n = line:match("^oq (%S+) (%-?%d+) (%S+) (%-?[%d%.]+) (%d+)$")
		if not name then return false end
		local o = new_opp(p, dec(name))
		c = tonumber(c)
		local row = o.q1[c]
		if not row then row = {} o.q1[c] = row end
		row[aid] = { q = tonumber(q), n = tonumber(n) }
		return true
	end
	local t, nt = {}, 0
	for w in line:gmatch("%S+") do nt = nt + 1 t[nt] = w end
	if tag == "n" and nt >= 3 then
		local v = tonumber(t[3])
		if not v then return false end
		p[dec(t[2])] = v
	elseif tag == "s" and nt >= 2 then p[dec(t[2])] = dec(t[3] or "")
	elseif tag == "m" and nt >= 2 then
		local rec = {}
		for i = 3, nt do
			local k, v = t[i]:match("^([^=]+)=(.*)$")
			if k then rec[dec(k)] = parse_val(v) end
		end
		p.macros[dec(t[2])] = rec
	elseif tag == "o" and nt >= 5 then
		local o = new_opp(p, dec(t[2]))
		o.rounds, o.wins, o.seen = tonumber(t[3]) or 0, tonumber(t[4]) or 0, tonumber(t[5]) or 0
	elseif tag == "ox" and nt >= 2 then
		local o = new_opp(p, dec(t[2]))
		for i = 3, nt do
			local k, v = t[i]:match("^(%a+)=(%-?[%d%.]+)$")
			if k == "push" or k == "to" or k == "gb" or k == "gn" then o[k] = tonumber(v) end
		end
	elseif tag == "om" and nt >= 7 then
		local db = tonumber(t[3])
		if not db then return false end
		new_opp(p, dec(t[2])).model[db] = { atk = tonumber(t[4]) or 0, blk = tonumber(t[5]) or 0, jmp = tonumber(t[6]) or 0, idle = tonumber(t[7]) or 0 }
	elseif (tag == "or" or tag == "ow") and nt >= 4 then
		local sn, v = tonumber(t[3]), tonumber(t[4])
		if not (sn and v) then return false end
		local o = new_opp(p, dec(t[2]))
		if tag == "or" then o.range[sn] = v else o.whiff[sn] = v end
	elseif tag == "cr" and nt >= 5 then
		p.routes[dec(t[5])] = { hits = tonumber(t[2]) or 0, seen = tonumber(t[3]) or 0, dmg = tonumber(t[4]) or 0 }
	elseif tag == "cp" and nt >= 6 then
		local q, n = tonumber(t[4]), tonumber(t[5])
		if not (q and n) then return false end
		local pv = dec(t[2])
		local row = p.pairs[pv]
		if not row then row = {} p.pairs[pv] = row end
		row[dec(t[3])] = { q = q, n = n, dmg = tonumber(t[6]) or 0 }
	elseif tag == "tc" then
		local c = TEACH.parse(t, nt, dec)
		if not c then return false end
		p.teach = p.teach or {}
		p.teach[#p.teach + 1] = c
	elseif tag == "ob" and nt >= 6 then
		local sn = tonumber(t[2])
		if not sn then return false end
		p.obs[sn] = { n = tonumber(t[3]) or 0, hits = tonumber(t[4]) or 0, dmg = tonumber(t[5]) or 0, range = tonumber(t[6]) or 0 }
	else return false end
	return true
end

-- Time-sliced loader. job.profile / job.info are ready when P.step_load(job) returns true.
function P.start_load(path, max_kb, slice_ms)
	local job = { done = false, info = { lines = 0, bad = 0 }, slice_s = slice_ms and slice_ms / 1000 or nil, t0 = os.clock() }
	local f = io.open(path, "rb")
	if not f then job.done, job.info.reason = true, "missing" return job end
	local size = f:seek("end") or 0
	f:seek("set", 0)
	job.info.size = size
	if size > (max_kb or P.DEFAULT_CAPS.max_file_kb) * 1024 then
		f:close()
		job.done, job.info.reason = true, "file too large (" .. math.floor(size / 1024) .. " KB)"
		return job
	end
	local first = f:read("*l")
	if first == nil or first:gsub("%s+$", "") ~= P.FORMAT then
		f:close()
		job.done, job.info.reason = true, "not an " .. P.FORMAT .. " file"
		return job
	end
	local p = { macros = {}, q1 = {}, q2 = {}, opp = {}, routes = {}, pairs = {}, obs = {} }
	job.co = coroutine.create(function()
		local info = job.info
		for line in f:lines() do
			info.lines = info.lines + 1
			if not parse_line(p, line) then info.bad = info.bad + 1 end
			if job.slice_s and info.lines % 50 == 0 and os.clock() - job.t0 >= job.slice_s then coroutine.yield() end
		end
		f:close()
		job.profile = p
	end)
	return job
end

function P.step_load(job)
	if job.done then return true end
	job.t0 = os.clock()
	local ok, err = coroutine.resume(job.co)
	if not ok then job.done, job.info.reason, job.profile = true, tostring(err), nil return true end
	if coroutine.status(job.co) == "dead" then job.done = true end
	return job.done
end

-- Returns profile, info   (profile is nil when the file is missing or unusable)
function P.load(path, max_kb)
	local job = P.start_load(path, max_kb, nil)
	while not P.step_load(job) do end
	return job.profile, job.info
end

-- Old v1/v2 files were a Lua table literal. Import them when small enough to compile safely.
function P.load_legacy(path, max_kb)
	local f = io.open(path, "rb")
	if not f then return nil, "missing" end
	local size = f:seek("end") or 0
	f:close()
	if size > (max_kb or 1024) * 1024 then return nil, "legacy file too large (" .. math.floor(size / 1024) .. " KB)" end
	local ok, p = pcall(function() return U.deserialize(U.read_file(path)) end)
	if ok and type(p) == "table" then return p end
	return nil, "legacy file unreadable"
end

return P
