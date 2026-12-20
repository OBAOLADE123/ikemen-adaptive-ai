-- Adaptive AI :: movelist.lua
-- Turns the text of a character's movelist.dat (Ikemen GO hands it to Lua through
-- getMovelist()) into input macros. The text uses the glyph tokens defined in the
-- motif's [Glyphs] section: _QCF ^X ~B _+ _AIR ...
-- Best effort: free-form text is ignored, unsupported motions are reported, and the
-- brain still verifies every move by watching what the engine really does.
local U = require("external.adaptive_ai.util")
local BIT, bor = U.BIT, U.bor
local M = {}

local DIR = { DB = BIT.D + BIT.B, DF = BIT.D + BIT.F, UB = BIT.U + BIT.B, UF = BIT.U + BIT.F,
	D = BIT.D, B = BIT.B, F = BIT.F, U = BIT.U }
local MOTION = {
	QCF = { "D", "DF", "F" }, QDF = { "D", "DF", "F" }, QCB = { "D", "DB", "B" }, QDB = { "D", "DB", "B" },
	HCF = { "B", "DB", "D", "DF", "F" }, HCB = { "F", "DF", "D", "DB", "B" },
}
local BUTTON = { A = BIT.a, B = BIT.b, C = BIT.c, X = BIT.x, Y = BIT.y, Z = BIT.z,
	LP = BIT.x, MP = BIT.y, HP = BIT.z, LK = BIT.a, MK = BIT.b, HK = BIT.c, P = BIT.x, K = BIT.a,
	["3P"] = BIT.x + BIT.y + BIT.z, ["3K"] = BIT.a + BIT.b + BIT.c,
	["2P"] = BIT.x + BIT.y, ["2K"] = BIT.a + BIT.b }
local UNSUPPORTED = { "_QFD", "_QBU", "_QUF", "_QBD", "_QFU", "_QUB", "_HUF", "_HUB", "_FDF", "_FUB", "_FUF", "_FDB",
	"_DSF", "_DSB", "_TAP" }
local SUPER_WORDS = { "super", "hyper", "desperation", "ultimate", "fatal", "critical", "supreme", "overdrive", "climax", "dream", "max" }

-- token list, longest first. kind: dir|hold|motion|button|simul|air|crouch|ignore|flag|bad
local TOKENS = {}
local function tok(t, kind, val) TOKENS[#TOKENS + 1] = { t = t, kind = kind, val = val } end
for k in pairs(DIR) do tok("_" .. k, "dir", k) tok("~" .. k, "hold", k) end
for k in pairs(MOTION) do tok("_" .. k, "motion", k) end
for k in pairs(BUTTON) do tok("^" .. k, "button", BUTTON[k]) end
tok("_+", "simul") tok("_.", "ignore") tok("_-", "ignore") tok("_!", "ignore")
tok("_AIR", "air") tok("_^", "air") tok("_=", "crouch") tok("_MAX", "flag", "super") tok("_EX", "flag", "ex")
tok("_XFF", "bad", "dash") tok("_XBB", "bad", "dash") tok("^S", "bad", "start") tok("^M", "bad", "menu") tok("^W", "bad", "w")
for _, u in ipairs(UNSUPPORTED) do tok(u, "bad", u:sub(2)) end
table.sort(TOKENS, function(a, b) return #a.t > #b.t end)

-- Input steps as the engine needs them ({bits, frames} lists from the scan, the movelist or the built-in motions):
--  * a button that follows a motion is pressed on its own: holding the motion's last direction with it (what older scans
--    and this reader did) can change the move, e.g. D, D, D+x makes the character crouch before the button;
--  * a direction that repeats (D, D or F, F+x) is released for 2 frames in between, or the engine sees one long press.
function M.normalize(steps)
	local out, ndir = {}, 0
	for _, st in ipairs(steps) do
		local bits, hold = st[1], st[2]
		local dir = bits % 16
		local btn = bits - dir
		local prev = out[#out]
		if btn > 0 and dir > 0 and ndir >= 2 and prev and prev[1] == dir then bits, dir = btn, 0 end
		if prev and dir > 0 and prev[1] % 16 == dir then out[#out + 1] = { 0, 2 } end
		out[#out + 1] = { bits, hold }
		if btn > 0 then ndir = 0 elseif dir > 0 then ndir = ndir + 1 end
	end
	return out
end

-- What the inputs ARE, independent of hold lengths and of how they were written down, so the same move found in the
-- scan, the movelist and the built-in motions is recognised as one move. A long-held direction counts as a charge.
function M.signature(steps)
	local t = {}
	for _, st in ipairs(M.normalize(steps)) do
		if st[1] ~= 0 then t[#t + 1] = st[1] .. ((st[1] < 16 and st[2] >= 10) and "c" or "") end
	end
	return U.concat(t, ";")
end

local function slug(s)
	s = tostring(s):lower():gsub("[^%w]+", "_"):gsub("^_+", ""):gsub("_+$", "")
	if s == "" then s = "move" end
	return s:sub(1, 24)
end

-- Find the token at position i, or nil. A token followed by a lowercase letter is
-- part of a word (e.g. "_Dash"), not a glyph.
local function token_at(line, i)
	for _, t in ipairs(TOKENS) do
		if line:sub(i, i + #t.t - 1) == t.t then
			local nxt = line:sub(i + #t.t, i + #t.t)
			if not nxt:match("%l") then return t end
		end
	end
	return nil
end

-- Parse one command string (everything from the first glyph on) into a move.
local function parse_command(cmd, o)
	local steps, simul, air, crouch, flag, bad = {}, false, false, false, nil, nil
	local nmotion, nbutton, ndir, last = 0, 0, 0, nil
	local i = 1
	while i <= #cmd do
		local t = token_at(cmd, i)
		if not t then
			i = i + 1
		else
			i = i + #t.t
			local k = t.kind
			if k == "dir" then
				local b = DIR[t.val]
				if simul and #steps > 0 then
					steps[#steps][1] = bor(steps[#steps][1], b)
				else
					steps[#steps + 1] = { b, o.mh }
					ndir = ndir + 1
				end
				simul = false
			elseif k == "motion" then
				for _, d in ipairs(MOTION[t.val]) do steps[#steps + 1] = { DIR[d], o.mh } end
				ndir, nmotion, simul = ndir + #MOTION[t.val], nmotion + 1, false
			elseif k == "hold" then
				steps[#steps + 1] = { DIR[t.val], o.cf }
				ndir, nmotion, simul = ndir + 1, nmotion + 1, false
			elseif k == "button" then
				local bb = t.val
				if simul and #steps > 0 then
					steps[#steps] = { bor(steps[#steps][1], bb), o.bh }
				elseif ndir == 1 and #steps > 0 then -- single direction + button = held together
					steps[#steps] = { bor(steps[#steps][1], bb), o.bh }
				elseif ndir >= 2 and #steps > 0 then -- motion: last direction stays held while the button is hit
					steps[#steps + 1] = { bor(steps[#steps][1], bb), o.bh }
				else
					steps[#steps + 1] = { bb, o.bh }
				end
				nbutton, ndir, simul = nbutton + 1, 0, false
			elseif k == "simul" then simul = true
			elseif k == "air" then air = true
			elseif k == "crouch" then crouch = true
			elseif k == "flag" then flag = t.val
			elseif k == "bad" then bad = bad or t.val end
		end
	end
	if crouch and #steps > 0 then steps[#steps][1] = bor(steps[#steps][1], BIT.D) end
	steps = M.normalize(steps)
	return { steps = steps, air = air, crouch = crouch, flag = flag, bad = bad, nmotion = nmotion, nbutton = nbutton }
end

-- opts: { mh, bh, cf } (motion hold, button hold, charge frames)
function M.parse(text, opts)
	local o = { mh = opts and opts.mh or 2, bh = opts and opts.bh or 3, cf = opts and opts.cf or 40 }
	local out = { moves = {}, unsupported = {}, lines = 0 }
	local seen, last_heading = {}, nil
	for raw in (text or ""):gmatch("[^\r\n]+") do
		out.lines = out.lines + 1
		local line = raw:gsub("(%s)#%x%x%x%x%x%x", "%1"):gsub("^#%x%x%x%x%x%x", ""):gsub("%s/%s", " ")
		-- first glyph token position
		local first
		for i = 1, #line do
			local c = line:sub(i, i)
			if (c == "_" or c == "^" or c == "~") and token_at(line, i) and (i == 1 or line:sub(i - 1, i - 1):match("[%s%p]")) then
				first = i
				break
			end
		end
		if not first then
			local t = U.trim(line)
			if t ~= "" then last_heading = t end
		else
			local name = U.trim(line:sub(1, first - 1):gsub("\t", " "))
			local cmdtxt = line:sub(first)
			if name == "" then name = last_heading or "move" end
			local mv = parse_command(cmdtxt, o)
			local lname = (name .. " " .. cmdtxt:gsub("[_%^~%u%d%+%.%-!=]", "")):lower()
			if mv.nbutton == 0 then
				-- directions only (dashes, taunts): nothing to attack with
			elseif mv.bad then
				out.unsupported[#out.unsupported + 1] = { name = name, why = mv.bad }
			else
				local cat = "normal"
				if mv.nmotion >= 1 or #mv.steps >= 3 then cat = "special" end
				if lname:find("throw", 1, true) or lname:find("grab", 1, true) then cat = "throw" end
				if mv.flag == "super" or mv.nmotion >= 2 then cat = "super" end
				for _, w in ipairs(SUPER_WORDS) do if lname:find(w, 1, true) then cat = "super" end end
				local id = "ml_" .. slug(name)
				seen[id] = (seen[id] or 0) + 1
				if seen[id] > 1 then id = id .. seen[id] end
				out.moves[#out.moves + 1] = { id = id, name = name, steps = mv.steps, cat = cat, air = mv.air, ex = mv.flag == "ex" }
			end
		end
	end
	return out
end

return M
