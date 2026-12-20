-- Adaptive AI :: scan.lua
-- Loads the move database written by tools/aai_scan.py (save/adaptive_ai_<key>.scan): the character's real
-- commands, stance, meter cost, state numbers, startup/reach/damage and cancel routes, read from its own files.
-- The format is line based and small; damaged lines are skipped.
local U = require("external.adaptive_ai.util")
local P = require("external.adaptive_ai.persist")
local S = {}

S.FORMAT = "AAIS1"

-- "2d,10d,8d,136b,4c33"  ->  { {bits, kind, n}, ... }   kind: d = direction held, b = button, c = charge n frames
function S.parse_steps(str)
	local out = {}
	for tok in tostring(str):gmatch("[^,]+") do
		local bits, kind, n = tok:match("^(%d+)([dbc])(%d*)$")
		if not bits then return nil end
		out[#out + 1] = { tonumber(bits), kind, tonumber(n) or 0 }
	end
	if #out == 0 then return nil end
	return out
end

-- "48g3.3e0" -> { {48, "g", 3}, {3, "e", 0} }: conditions on the character's own variables a move needs
-- (e =, n !=, g >=, G >, l <=, L <; "m" marks a negative value)
function S.parse_gates(str)
	local out = {}
	for n, op, neg, v in tostring(str):gmatch("(%d+)([enGgLlbBz])(m?)(%d+)") do
		out[#out + 1] = { tonumber(n), op, (neg == "m" and -1 or 1) * tonumber(v) }
	end
	return #out > 0 and out or nil
end

-- a AND b for whole numbers (Lua 5.1 / gopher-lua have no bit operators); negative values as 32-bit two's complement
local function band(a, b)
	a, b = math.floor(a) % 4294967296, math.floor(b) % 4294967296
	local r, bit = 0, 1
	while a > 0 and b > 0 do
		local x, y = a % 2, b % 2
		if x == 1 and y == 1 then r = r + bit end
		a, b, bit = (a - x) / 2, (b - y) / 2, bit * 2
	end
	return r
end
S.band = band

function S.gate_ok(g, v)
	local op, w = g[2], g[3]
	-- bit flags (v3.25.2): b = any of the mask's bits set, B = all of them, z = none
	if op == "b" then return band(v, w) ~= 0 elseif op == "B" then return band(v, w) == w
	elseif op == "z" then return band(v, w) == 0 end
	if op == "e" then return v == w elseif op == "n" then return v ~= w elseif op == "g" then return v >= w
	elseif op == "G" then return v > w elseif op == "l" then return v <= w else return v < w end
end

-- apply the configured hold times: {bits, hold}; then the same clean-up as movelist moves (older scans pressed the
-- button together with the motion's last direction, and repeated directions need a release in between)
function S.steps(raw, mh, bh)
	local steps = {}
	for i, st in ipairs(raw) do
		local hold = (st[2] == "d") and mh or (st[2] == "b") and bh or st[3]
		steps[i] = { st[1], hold }
	end
	return require("external.adaptive_ai.movelist").normalize(steps)
end

-- returns scan table or nil, info
function S.load(path, max_kb)
	local f = io.open(path, "rb")
	if not f then return nil, { reason = "missing" } end
	local size = f:seek("end") or 0
	f:seek("set", 0)
	if size > (max_kb or 512) * 1024 then f:close() return nil, { reason = "file too large" } end
	local first = f:read("*l")
	if first == nil or first:gsub("%s+$", "") ~= S.FORMAT then f:close() return nil, { reason = "not a scan file" } end
	local scan = { meta = {}, moves = {}, edges = {} }
	local info = { lines = 0, bad = 0 }
	for line in f:lines() do
		info.lines = info.lines + 1
		local tag = line:match("^(%a+) ")
		local ok = false
		if tag == "v" then
			for k, v in line:gmatch("(%w+)=(%S+)") do scan.meta[k] = tonumber(v) or P.dec(v) end
			ok = true
		elseif tag == "s" then
			local id = line:match("^s (%S+)")
			local m = { id = id }
			for k, v in line:gmatch("(%w+)=(%S+)") do m[k] = v end
			m.raw = m.steps and S.parse_steps(m.steps)
			if id and m.raw and m.state and m.cat then
				m.state, m.cost, m.co = tonumber(m.state), tonumber(m.cost) or 0, tonumber(m.co) or 0
				for _, k in ipairs({ "su", "act", "total", "rf", "rb", "y1", "y2", "hits", "proj", "aa", "gain", "dmg", "anim",
						"uv", "ux", "uz", "hub" }) do
					if m[k] then m[k] = tonumber(m[k]) end
				end
				m.rq = m.rq and S.parse_gates(m.rq) or nil
				-- older scans could hold absurd damage (instant-kill moves): more than one life bar counts as one
				if m.dmg and (m.dmg ~= m.dmg or m.dmg < 0) then m.dmg = 0 end
				if m.dmg and m.dmg > 1 then m.dmg = 1 end
				local st = {}
				for ch in tostring(m.stance or "S"):gmatch(".") do st[ch == "S" and 1 or ch == "C" and 2 or 3] = true end
				m.stanceset = st
				m.cmd = m.cmd and P.dec(m.cmd) or id
				scan.moves[#scan.moves + 1] = m
				ok = true
			end
		elseif tag == "f" then
			-- an input a move waits for once started: f <state it is read in> <target> <steps>
			local sno, to, steps = line:match("^f (%d+) (%d+) (%S+)$")
			local raw = steps and S.parse_steps(steps)
			if sno and raw then
				scan.followups = scan.followups or {}
				local row = scan.followups[tonumber(sno)]
				if not row then row = {} scan.followups[tonumber(sno)] = row end
				row[#row + 1] = { to = tonumber(to), raw = raw }
				ok = true
			end
		elseif tag == "e" then
			local fr, to = line:match("^e (%S+) (%d+)$")
			if fr and to then
				fr = (fr == "*") and -1 or tonumber(fr)
				to = tonumber(to)
				if fr and to and info.lines < 20000 then
					local row = scan.edges[fr]
					if not row then row = {} scan.edges[fr] = row end
					row[to] = true
					ok = true
				end
			end
		end
		if not ok then info.bad = info.bad + 1 end
	end
	f:close()
	return scan, info
end

return S
