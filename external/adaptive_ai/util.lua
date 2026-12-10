-- Adaptive AI :: util.lua
-- Engine-independent helpers. Pure Lua 5.1 (Ikemen GO uses gopher-lua).
local U = {}

-- input bit layout shared by the brain, the parser and engine.lua
U.BIT = { U = 1, D = 2, B = 4, F = 8, a = 16, b = 32, c = 64, x = 128, y = 256, z = 512, s = 1024,
	w = 32768, d = 65536,
	tc = 131072, hc = 262144 }  -- one-frame pulses: tag cancel (half a bar) / hyper cancel (a bar), adaptive_ai_tag.zss  -- w / d: Ikemen GO's tag buttons (TagShiftFwd / TagShiftBack in data/common.cmd)

-- Lua 5.1 has no bitwise operators
function U.bor(a, b)
	local r, bit = 0, 1
	while a > 0 or b > 0 do
		local x, y = a % 2, b % 2
		if x + y > 0 then r = r + bit end
		a, b, bit = (a - x) / 2, (b - y) / 2, bit * 2
	end
	return r
end

function U.clamp(v, lo, hi) if v < lo then return lo elseif v > hi then return hi end return v end
function U.lerp(a, b, t) return a + (b - a) * t end
function U.trim(s) return (tostring(s):gsub("^%s+", ""):gsub("%s+$", "")) end

-- ---------------------------------------------------------------- files
function U.read_file(path)
	local ok, f = pcall(io.open, path, "rb")
	if not ok or not f then return nil end
	local s = f:read("*a")
	f:close()
	return s
end

function U.write_file(path, data)
	local ok, f = pcall(io.open, path, "wb")
	if not ok or not f then return false end
	f:write(data)
	f:close()
	return true
end

-- ---------------------------------------------------------------- INI
-- Returns { sectionlower = { keylower = "raw string" } }.
-- ';' and '#' start comments (full line, or after whitespace at line end).
function U.parse_ini(text)
	local out, sec = { [""] = {} }, ""
	for line in (text or ""):gmatch("[^\r\n]+") do
		line = U.trim(line)
		if line ~= "" and not line:match("^[;#]") then
			local s = line:match("^%[(.-)%]$")
			if s then
				sec = U.trim(s):lower()
				out[sec] = out[sec] or {}
			else
				local k, v = line:match("^([^=]-)%s*=%s*(.*)$")
				if k then
					v = v:gsub("%s+[;#].*$", "")
					out[sec][U.trim(k):lower()] = U.trim(v)
				end
			end
		end
	end
	return out
end

local function conv(v)
	if v == nil then return nil end
	local n = tonumber(v)
	if n ~= nil then return n end
	local l = tostring(v):lower()
	if l == "true" or l == "yes" or l == "on" then return 1 end
	if l == "false" or l == "no" or l == "off" then return 0 end
	return v
end

-- Config object -------------------------------------------------------
-- raw: parsed ini. defaults: same shape, already-typed fallback values.
local Cfg = {}
Cfg.__index = Cfg

function U.new_cfg(raw, defaults)
	return setmetatable({ raw = raw or {}, defaults = defaults or {} }, Cfg)
end

-- Resolve to nested table t[section][key]. Precedence (lowest -> highest):
--   built-in default < file < [skill:x] < [behavior:x] < [profile:x] < [side:p1|p2] < [char:*] < [char:name] < [char:key]
-- skill / behavior / profile come from the side section if it names one, else from [General].
-- Override keys look like  "AntiSpam.max_consecutive = 3"; keys without a dot (blacklist, whitelist,
-- force_super) land in res.char and are MERGED across layers. [hints:*] sections feed res.hints.
local PREFIXES = { "char:", "side:", "profile:", "opponent:", "skill:", "behavior:", "hints:" }
local LISTKEYS = { blacklist = true, whitelist = true, force_super = true }
local PICKERS = { skill = true, behavior = true, profile = true }
local function is_special(sec)
	for _, p in ipairs(PREFIXES) do if sec:sub(1, #p) == p then return true end end
	return false
end

function Cfg:resolve(charname, side, charkey, skill_override)
	local res = {}
	for sec, kv in pairs(self.defaults) do
		res[sec] = {}
		for k, v in pairs(kv) do res[sec][k] = v end
	end
	for sec, kv in pairs(self.raw) do
		if sec ~= "" and not is_special(sec) then
			res[sec] = res[sec] or {}
			for k, v in pairs(kv) do res[sec][k] = conv(v) end
		end
	end
	res.char = {}
	local function apply(osec)
		local o = self.raw[osec]
		if not o then return end
		for k, v in pairs(o) do
			local s, key = k:match("^([^%.]+)%.(.+)$")
			if s then
				res[s] = res[s] or {}
				res[s][key] = conv(v)
			elseif LISTKEYS[k] then
				local old = res.char[k]
				res.char[k] = (old and old ~= "") and (old .. "," .. v) or v
			elseif not PICKERS[k] then
				res.char[k] = conv(v)
			end
		end
	end
	local sidesec = side and ("side:" .. side) or nil
	local function pick(field)
		local v = sidesec and self.raw[sidesec] and self.raw[sidesec][field]
		if v == nil then v = res.general and res.general[field] end
		return tostring(v == nil and "default" or v):lower()
	end
	local skill = skill_override and tostring(skill_override):lower() or pick("skill")
	local behavior, profile = pick("behavior"), pick("profile")
	if skill ~= "default" and skill ~= "" and skill ~= "none" then apply("skill:" .. skill) end
	if behavior ~= "" and behavior ~= "none" then apply("behavior:" .. behavior) end
	if profile ~= "default" and profile ~= "" and profile ~= "none" then apply("profile:" .. profile) end
	if sidesec then apply(sidesec) end
	if charname then
		apply("char:*")
		apply("char:" .. tostring(charname):lower())
	end
	if charkey then apply("char:" .. tostring(charkey):lower()) end
	res.skill_name, res.behavior_name, res.profile_name = skill, behavior, profile

	-- resource hints:  var.12 = weight=0.5 cap=3 curve=diminish threshold=3 bonus=0.4
	local found = {}
	for _, nm in ipairs({ "*", charname and tostring(charname):lower() or "", charkey and tostring(charkey):lower() or "" }) do
		local sec = nm ~= "" and self.raw["hints:" .. nm]
		if sec then
			for k, v in pairs(sec) do
				local kind, idx = k:match("^(f?var)%.(%d+)$")
				if kind then
					local h = { kind = kind, idx = tonumber(idx), weight = 1 }
					for tk, tv in tostring(v):gmatch("(%w+)=([%w%.%-]+)") do h[tk] = tonumber(tv) or tv end
					found[kind .. idx] = h
				end
			end
		end
	end
	res.hints = {}
	for _, h in pairs(found) do res.hints[#res.hints + 1] = h end
	table.sort(res.hints, function(a, b) return (a.kind .. a.idx) < (b.kind .. b.idx) end)
	return res
end

function U.list(v)
	local t = {}
	if v == nil then return t end
	for item in tostring(v):gmatch("[^,]+") do
		item = U.trim(item)
		if item ~= "" then t[#t + 1] = item end
	end
	return t
end

-- ---------------------------------------------------------------- serializer
local function ser(v, out, depth)
	local tv = type(v)
	if tv == "number" then
		if v ~= v or v == math.huge or v == -math.huge then out[#out + 1] = "0"
		elseif v == math.floor(v) and math.abs(v) < 1e15 then out[#out + 1] = string.format("%d", v)
		else out[#out + 1] = string.format("%.5g", v) end
	elseif tv == "boolean" then out[#out + 1] = v and "true" or "false"
	elseif tv == "string" then out[#out + 1] = string.format("%q", v)
	elseif tv == "table" then
		if depth > 12 then out[#out + 1] = "nil" return end
		out[#out + 1] = "{"
		for k, x in pairs(v) do
			if type(k) == "string" then out[#out + 1] = "[" .. string.format("%q", k) .. "]="
			else out[#out + 1] = "[" .. tostring(k) .. "]=" end
			ser(x, out, depth + 1)
			out[#out + 1] = ","
		end
		out[#out + 1] = "}"
	else out[#out + 1] = "nil" end
end

-- table.concat is NOT safe in Ikemen GO's Lua VM (gopher-lua): it pushes every element on a
-- fixed-size register stack and raises "registry overflow" beyond ~2500 pieces. This joins in blocks.
function U.concat(t, sep)
	sep = sep or ""
	local n = #t
	if n <= 200 then return table.concat(t, sep) end
	local parts = {}
	for i = 1, n, 200 do parts[#parts + 1] = table.concat(t, sep, i, math.min(i + 199, n)) end
	return U.concat(parts, sep)
end

-- Only used for small data now (tests, legacy tools). Profiles are written by persist.lua.
function U.serialize(v)
	local out = {}
	ser(v, out, 0)
	return "return " .. U.concat(out)
end

function U.deserialize(s)
	if not s or s == "" then return nil end
	local loader = loadstring or load
	local f = loader(s, "profile")
	if not f then return nil end
	if setfenv then setfenv(f, {}) end -- data only, no access to globals
	local ok, t = pcall(f)
	if ok and type(t) == "table" then return t end
	return nil
end

-- ---------------------------------------------------------------- RNG
-- Small deterministic generator (so tests are reproducible, and the engine's
-- own RNG state is never touched, which keeps netplay/replays unaffected).
function U.new_rng(seed)
	local state = (seed and seed ~= 0) and seed or (os.time and os.time() or 12345)
	state = state % 2147483647
	if state <= 0 then state = state + 2147483646 end
	return function()
		state = (state * 48271) % 2147483647
		return state / 2147483647
	end
end

-- File-system safe key. Lowercases ASCII letters only (the VM's string.lower is Unicode aware, Python's is too,
-- but they do not always agree), keeps [a-z0-9_-], turns other ASCII into "_" and hex-encodes every byte above 127.
function U.safe_name(s)
	s = tostring(s or "unknown")
	s = s:gsub("%u", function(c) return c:lower() end)
	s = s:gsub("[^a-z0-9_%-]", function(ch)
		local b = ch:byte()
		if b >= 128 then return string.format("%02x", b) end
		return "_"
	end)
	return s:sub(1, 80)
end

-- The pre-3.2 key (Unicode-aware lower). Only used to find data saved under the old name.
function U.legacy_safe_name(s)
	s = tostring(s or "unknown"):lower():gsub("[^%w_%-]", function(ch)
		local b = ch:byte()
		if b >= 128 then return string.format("%02x", b) end
		return "_"
	end)
	return s:sub(1, 80)
end

-- 24-bit hash of a name (exact in double precision, identical in Python: see tools/aai_scan.py)
function U.name_hash(s)
	local h = 5381
	for i = 1, #s do h = (h * 33 + s:byte(i)) % 4294967296 end
	return string.format("%06x", h % 16777216)
end

-- Profile key of a character from its folder and its .def file name (without ".def").
-- Names made only of [A-Za-z0-9_-] keep the plain key ("kfm_kfm"). Names with spaces, dots, accents...
-- get "-<hash of the exact name>" appended, because flattening them would otherwise make different characters
-- ("Tiga IG" / "tiga_ig") share one profile and one scan. Returns key, legacy_key.
function U.char_key(dir, file)
	local plain = U.safe_name(dir .. "_" .. file)
	local legacy = U.legacy_safe_name(dir:lower() .. "_" .. file:lower())
	if not (dir .. file):find("[^A-Za-z0-9_%-]") and #dir + #file < 79 then return plain, legacy end
	local low = (dir .. "/" .. file):gsub("%u", function(c) return c:lower() end)
	return plain:sub(1, 70) .. "-" .. U.name_hash(low), legacy
end

return U
