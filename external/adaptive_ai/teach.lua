-- Adaptive AI :: teach.lua
-- Teaching by example (case-based): while a human plays a character, each thing they do is stored as a "case" -
-- the situation (distance, height, both stances, what the opponent is doing, corners, life lead, what came just
-- before) plus the action they took. When the AI plays that character later, it looks for the stored situation
-- closest to the current one and, if it is close enough, does what the human did there. Cases that work out keep
-- their weight; cases that keep failing for the AI fade. Same idea as CBR AI, written from scratch for this mod.
local T = {}

-- situation of a decision (o = observation, prev = { id, t } of the previous action)
function T.features(o, prev, now)
	local me, op = o.me, o.opp
	local function st(x) return x == "S" and 1 or x == "C" and 2 or x == "A" and 3 or 4 end
	local la = me.life / math.max(1, me.lifeMax) - op.life / math.max(1, op.lifeMax)
	return {
		d = math.floor(math.max(-60, math.min(400, o.dist or 0)) + 0.5),
		dy = math.floor(math.max(-200, math.min(200, o.disty or 0)) + 0.5),
		ms = st(me.stateType), os = st(op.stateType),
		om = op.moveType == "A" and 1 or op.moveType == "H" and 2 or 0,
		mc = (me.backEdge or 999) < 50 and 1 or 0, oc = (op.backEdge or 999) < 50 and 1 or 0,
		ld = la > 0.1 and 1 or la < -0.1 and -1 or 0,
		cm = me.moveType == "A" and 1 or 0, -- 1 = a follow-up out of one's own attack (cancel / link)
		pw = math.floor((me.power or 0) / 1000),
		pv = (prev and prev.id and now - (prev.t or -999) <= 60) and prev.id or "-",
	}
end

local W = { d = 3.0, dy = 0.6, os = 1.0, om = 1.5, mc = 0.4, oc = 0.4, ld = 0.3, pv = 0.8, pw = 0.3 }
local WSUM = 0
for _, w in pairs(W) do WSUM = WSUM + w end

-- similarity in [0, 1]; stance and follow-up must match exactly (they are the bucket)
function T.similarity(f, c)
	local x = W.d * math.min(1, math.abs(f.d - c.d) / 120) + W.dy * math.min(1, math.abs(f.dy - c.dy) / 100)
		+ (f.os ~= c.os and W.os or 0) + (f.om ~= c.om and W.om or 0)
		+ (f.mc ~= c.mc and W.mc or 0) + (f.oc ~= c.oc and W.oc or 0)
		+ (f.ld ~= c.ld and W.ld * 0.5 * math.abs(f.ld - c.ld) or 0)
		+ (f.pv ~= c.pv and W.pv or 0) + (f.pw ~= c.pw and W.pw * math.min(1, math.abs(f.pw - c.pw) / 2) or 0)
	return 1 - x / WSUM
end

-- index: stance/follow-up (must match) -> 40-pixel distance bin. A lookup only reads the bins within 80 pixels:
-- further away the distance term alone keeps the similarity below any useful Teach.min_similarity, and the Lua VM
-- inside Ikemen is slow, so a full store must not be read on every decision.
local BIN = 40
local function bucket(f) return f.ms * 2 + f.cm end
local function bin(d) return math.floor((d + 60) / BIN) end

local function index(s, c)
	local b, n = bucket(c), bin(c.d)
	local tb = s.by[b]
	if not tb then tb = {} s.by[b] = tb end
	local arr = tb[n]
	if not arr then arr = {} tb[n] = arr end
	arr[#arr + 1] = c
end

local function rebuild(s)
	s.by, s.total = {}, 0
	for _, c in ipairs(s.list) do
		index(s, c)
		s.total = s.total + (c.w or 1)
	end
end

-- s.total = demonstrations seen (a repeated habit counts every time), s.list = distinct cases
function T.new_store(list)
	local s = { list = list or {} }
	rebuild(s)
	return s
end

-- store one demonstrated decision; a near-identical case of the same action is reinforced instead of duplicated
function T.add(s, f, id, max_cases, rng)
	local tb = s.by[bucket(f)]
	local arr = tb and tb[bin(f.d)]
	if arr then
		for _, c in ipairs(arr) do
			if c.id == id and T.similarity(f, c) >= 0.97 then
				if (c.w or 1) < 50 then c.w = (c.w or 1) + 1 s.total = s.total + 1 end
				return c
			end
		end
	end
	local c = { id = id, d = f.d, dy = f.dy, ms = f.ms, os = f.os, om = f.om, mc = f.mc, oc = f.oc, ld = f.ld, cm = f.cm,
		pw = f.pw, pv = f.pv, v = 0, w = 1, u = 0 }
	s.list[#s.list + 1] = c
	index(s, c)
	s.total = s.total + 1
	if #s.list > max_cases then -- drop the weakest of a few random picks
		local worst, wi = nil, nil
		for _ = 1, 8 do
			local i = 1 + math.floor((rng or math.random)() * #s.list)
			local x = s.list[i]
			local sc = (x.w or 1) + 2 * (x.v or 0)
			if x ~= c and (not worst or sc < worst) then worst, wi = sc, i end
		end
		if wi then
			local x = table.remove(s.list, wi)
			local tb = s.by[bucket(x)]
			local arr = tb and tb[bin(x.d)]
			if arr then for j = #arr, 1, -1 do if arr[j] == x then table.remove(arr, j) break end end end
			s.total = s.total - (x.w or 1)
		end
	end
	return c
end

-- best case for situation f among allowed action ids (allowed[id] = true); nil if nothing is close enough
function T.pick(s, f, allowed, min_sim, now, rng)
	local tb = s.by[bucket(f)]
	if not tb then return nil end
	local best, bs, near = nil, -1, {}
	local b0 = bin(f.d)
	for n = b0 - 2, b0 + 2 do
		local arr = tb[n]
		if arr then
			for _, c in ipairs(arr) do
				if allowed[c.id] then
					local sim = T.similarity(f, c)
					if sim >= min_sim then
						local sc = sim + 0.15 * (c.v or 0) + 0.02 * math.min(5, c.w or 1)
						if c.lt and now - c.lt < 90 then sc = sc - 0.06 end -- vary a little instead of looping one case
						near[#near + 1] = { c, sc, sim }
						if sc > bs then best, bs = c, sc end
					end
				end
			end
		end
	end
	if not best then return nil end
	-- choose among the cases within 0.03 of the best, like a human would not always do exactly the same thing
	local top = {}
	for _, e in ipairs(near) do if e[2] >= bs - 0.03 then top[#top + 1] = e end end
	local e = top[1 + math.floor((rng or math.random)() * #top)]
	return e[1], e[3]
end

-- the AI used case c and got reward r (about -3..3): weight how well the case works for this character
function T.credit(c, r)
	c.u = math.min(999, (c.u or 0) + 1)
	local x = math.max(-1, math.min(1, r / 3))
	c.v = (c.v or 0) + 0.2 * (x - (c.v or 0))
end

-- one text line per case: tc id d dy ms os om mc oc ld cm pw pv v w u
function T.line(c, enc, num)
	return string.format("tc %s %d %d %d %d %d %d %d %d %d %d %s %s %d %d", enc(c.id), c.d, c.dy, c.ms, c.os, c.om,
		c.mc, c.oc, c.ld, c.cm, c.pw or 0, enc(c.pv or "-"), num(c.v or 0), c.w or 1, c.u or 0)
end

function T.parse(t, nt, dec)
	if nt < 16 then return nil end
	local n = {}
	for i = 3, 12 do
		n[i] = tonumber(t[i])
		if not n[i] then return nil end
	end
	return { id = dec(t[2]), d = n[3], dy = n[4], ms = n[5], os = n[6], om = n[7], mc = n[8], oc = n[9], ld = n[10],
		cm = n[11], pw = n[12], pv = dec(t[13]), v = tonumber(t[14]) or 0, w = tonumber(t[15]) or 1, u = tonumber(t[16]) or 0 }
end

return T
