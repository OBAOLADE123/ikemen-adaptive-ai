-- Adaptive AI :: brain.lua
-- Engine-independent decision + learning core (pure Lua 5.1).
--
-- The brain never needs to know a character's move list. It presses generic
-- input macros (buttons, motions, double motions, throws) and watches what the
-- engine does. A macro that never changes the character's state is marked
-- "dead", one that lands in the same state as a plain button is an alias, and
-- everything else becomes a move whose range, startup, cost and success rate
-- are measured. A contextual value table (distance x opponent behaviour x own
-- stance x corner x meter) is trained from the outcome of every action.
local U = require("external.adaptive_ai.util")
local ML = require("external.adaptive_ai.movelist")
local PR = require("external.adaptive_ai.persist")
local SC = require("external.adaptive_ai.scan")
local TEACH = require("external.adaptive_ai.teach")

local B = {}
B.__index = B

local BIT = U.BIT
B.BIT = BIT
B.RECOVER = 2048

local MOTIONS = {
	qcf = { "D", "D+F", "F" }, qcb = { "D", "D+B", "B" },
	dp = { "F", "D", "D+F" },
	hcf = { "B", "D+B", "D", "D+F", "F" }, hcb = { "F", "D+F", "D", "D+B", "B" },
}
local ATTACK = { normal = true, special = true, super = true, throw = true, air = true }
local STANCE_NO = { S = 1, C = 2, A = 3 }

local function bits_of(str)
	local b = 0
	for tok in tostring(str):gmatch("[^%+%s]+") do
		local v = BIT[tok]
		if not v then return nil end
		b = b + (b % (v * 2) >= v and 0 or v) -- add each key once
	end
	return b
end

-- ------------------------------------------------------------ action table
local function build_actions(c)
	local list, byid = {}, {}
	local mh, bh = c.timing.motion_hold, c.timing.button_hold
	local function add(a)
		if byid[a.id] then return end
		list[#list + 1] = a
		byid[a.id] = a
	end
	-- Motion steps. The final direction is held on its own for motion_hold frames and
	-- the button is added afterwards, matching commands like  ~D, DF, F, x
	local function dirsteps(name, btnbit)
		local steps, seq = {}, MOTIONS[name]
		if not seq then return nil end
		for _, d in ipairs(seq) do steps[#steps + 1] = { bits_of(d), mh } end
		if btnbit then steps[#steps + 1] = { bits_of(seq[#seq]) + btnbit, bh } end
		return steps
	end
	local function cat(t, ...) for _, s in ipairs({ ... }) do for _, x in ipairs(s) do t[#t + 1] = x end end return t end
	local function stances(...) local s = {} for _, v in ipairs({ ... }) do s[v] = true end return s end

	local buttons = {}
	for _, bn in ipairs(U.list(c.moves.buttons)) do if BIT[bn] then buttons[#buttons + 1] = bn end end

	for _, bn in ipairs(buttons) do
		local bb = BIT[bn]
		add({ id = "st_" .. bn, cat = "normal", steps = { { bb, bh } }, stance = stances(1), btn = bn })
		add({ id = "cr_" .. bn, cat = "normal", steps = { { BIT.D + bb, bh } }, stance = stances(1, 2), btn = bn })
		add({ id = "fw_" .. bn, cat = "normal", steps = { { BIT.F + bb, bh } }, stance = stances(1), btn = bn, base = "st_" .. bn })
		if c.moves.use_air_normals == 1 then
			add({ id = "air_" .. bn, cat = "air", steps = { { bb, bh } }, stance = stances(3), btn = bn })
		end
		for _, mn in ipairs(U.list(c.moves.motions)) do
			local st = dirsteps(mn, bb)
			if st then add({ id = mn .. "_" .. bn, cat = "special", steps = st, stance = stances(1), btn = bn, base = "st_" .. bn }) end
		end
		for _, sn in ipairs(U.list(c.moves.supers)) do
			local m1, m2 = sn:match("^(%w+)_(%w+)$")
			if m1 and m1 == m2 and MOTIONS[m1] then
				local st = cat({}, dirsteps(m1), dirsteps(m1, bb))
				add({ id = sn .. "_" .. bn, cat = "super", steps = st, stance = stances(1), btn = bn, base = "st_" .. bn })
			end
		end
		-- charge motions
		local cf = c.timing.charge_frames
		local ch = { { BIT.B, cf }, { BIT.F, mh }, { BIT.F + bb, bh } }
		if (" " .. tostring(c.moves.motions) .. ","):find("charge_bf", 1, true) then
			add({ id = "charge_bf_" .. bn, cat = "special", steps = ch, stance = stances(1), btn = bn, base = "st_" .. bn })
		end
		if (" " .. tostring(c.moves.motions) .. ","):find("charge_du", 1, true) then
			add({ id = "charge_du_" .. bn, cat = "special", steps = { { BIT.D, cf }, { BIT.U, mh }, { BIT.U + bb, bh } }, stance = stances(1), btn = bn, base = "st_" .. bn })
		end
	end
	if c.moves.use_throws == 1 then
		for _, tc in ipairs(U.list(c.moves.throw_combos)) do
			local b = bits_of(tc)
			if b then
				local last = tc:match("([abcxyz])%s*$")
				add({ id = "throw_" .. tc:gsub("%+", ""), cat = "throw", steps = { { b, bh } }, stance = stances(1), btn = last, base = last and ("st_" .. last) or nil })
			end
		end
	end
	-- user macros from [Macros]
	for name, def in pairs(c.macros or {}) do
		local body, category = tostring(def):match("^(.-)%s*|%s*(%w+)%s*$")
		body = body or tostring(def)
		category = category or "special"
		local steps, ok = {}, true
		for part in body:gmatch("[^,]+") do
			local b = bits_of(U.trim(part))
			if b then steps[#steps + 1] = { b, mh } else ok = false end
		end
		if ok and #steps > 0 then
			steps[#steps][2] = bh
			add({ id = "u_" .. name, cat = category, steps = steps, stance = stances(1), user = true })
		end
	end
	-- movement / utility
	local mv = c.timing.move_hold
	add({ id = "walk_f", cat = "move", dir = 1, steps = { { BIT.F, mv } }, stance = stances(1, 2) })
	add({ id = "walk_b", cat = "move", dir = -1, steps = { { BIT.B, mv } }, stance = stances(1, 2) })
	add({ id = "dash_f", cat = "move", dir = 1, steps = { { BIT.F, 2 }, { 0, 2 }, { BIT.F, mv } }, stance = stances(1) })
	add({ id = "dash_b", cat = "move", dir = -1, steps = { { BIT.B, 2 }, { 0, 2 }, { BIT.B, mv } }, stance = stances(1) })
	add({ id = "jump_n", cat = "jump", dir = 0, steps = { { BIT.U, 3 } }, stance = stances(1) })
	add({ id = "jump_f", cat = "jump", dir = 1, steps = { { BIT.U + BIT.F, 3 } }, stance = stances(1) })
	add({ id = "jump_b", cat = "jump", dir = -1, steps = { { BIT.U + BIT.B, 3 } }, stance = stances(1) })
	add({ id = "air_f", cat = "move", dir = 1, steps = { { BIT.F, mv } }, stance = stances(3) })
	add({ id = "air_b", cat = "move", dir = -1, steps = { { BIT.B, mv } }, stance = stances(3) })
	add({ id = "wait", cat = "wait", dir = 0, steps = { { 0, math.max(2, c.timing.decision_interval * 2) } }, stance = stances(1, 2, 3) })
	return list, byid
end

-- ---------------------------------------------------------------- construct
function B.new(cfg, profile, name, rng, key)
	local self = setmetatable({}, B)
	self.c, self.name, self.rng = cfg, name, rng or math.random
	self.p = profile
	self.p.v = 1
	self.p.name = name
	self.p.key = key or self.p.key
	self.dirty, self.frozen = false, false
	self.side, self.observer = nil, false
	self.p.routes = self.p.routes or {}
	self.p.pairs = self.p.pairs or {}
	self.p.obs = self.p.obs or {}
	-- taught examples: one store per profile, shared by every brain of this character (human slot and AI slot)
	if not self.p._ts then self.p._ts = TEACH.new_store(self.p.teach or {}) end
	self.p.teach = self.p._ts.list
	self.hints = cfg.hints or {}
	self.stall_level = 0
	self.ml_info = { listed = 0, matched = 0, added = 0, unusable = 0, pruned = 0 }
	self.scan_info = { listed = 0, matched = 0, added = 0, pruned = 0, edges = 0, strict = false }
	self.scan_edges = nil
	self.p.macros = self.p.macros or {}
	self.p.q1 = self.p.q1 or {}
	self.p.q2 = self.p.q2 or {}
	self.p.opp = self.p.opp or {}
	self.p.matches = self.p.matches or 0
	self.p.rounds = self.p.rounds or 0
	self.p.wins = self.p.wins or 0
	self.p.explore = self.p.explore or cfg.learning.exploration
	self.actions, self.byid = build_actions(cfg)
	local bl = {}
	for _, id in ipairs(U.list(cfg.moves.blacklist)) do bl[id] = true end
	for _, id in ipairs(U.list(cfg.char.blacklist)) do bl[id] = true end
	self.blacklist = bl
	self.whitelist = {}
	local has_wl = false
	for _, id in ipairs(U.list(cfg.char.whitelist)) do self.whitelist[id] = true has_wl = true end
	self.has_whitelist = has_wl
	self.force_super = {}
	for _, id in ipairs(U.list(cfg.char.force_super)) do self.force_super[id] = true end
	self:set_skill(8)
	self:reset_round()
	self.opp_p = nil
	self.hist, self.last_use, self.last_whiff, self.last_blocked = {}, {}, {}, {}
	self.trail = {}
	self.guardlog = {}
	self.native_n, self.own_n = 0, 0
	self.logf = nil
	self:compute_handicap()
	return self
end

function B:set_skill(ai_level)
	local d = self.c.difficulty
	local s = 1
	if (d.fixed_skill or 0) > 0 then
		s = d.fixed_skill
	elseif d.scale_with_ai_level == 1 then
		s = U.lerp(d.min_skill, d.max_skill, U.clamp(((ai_level or 8) - 1) / 7, 0, 1))
	end
	-- balance: a held-back character reacts, blocks and decides slower; a helped one faster
	local h = self.hc or 0
	self.skill_base = math.max(0.1, s) * (h > 0 and (1 - 0.4 * h) or (1 - 0.3 * h))
	self.skill = self.skill_base
end

-- ------------------------------------------------------------------ balance (Balance.*)
-- Rating: Elo-style, 1500 = an average character. A handicap of 1 is modelled as about 400 rating points, so results are
-- judged against the handicap that was in force (a held-back character that still wins keeps its high rating).
local RATING0, HC_ELO = 1500, 400
B.RATING0 = RATING0

-- The config reader turns on/off/yes/no into 1/0; choice settings that use those words are read back through this.
local function onoff(v)
	if v == 1 or v == true then return "on" end
	if v == 0 or v == false then return "off" end
	return v
end
B.onoff = onoff

-- Sparring (v4.1): against a human player the handicap is the character's own handicap against people, kept so it
-- wins about Sparring.target of those rounds (Balance measures characters against each other, CPU vs CPU only).
function B:sparring_on()
	local SP, BL = self.c.sparring, self.c.balance
	-- a handicap set by hand for the character (Balance.handicap, Roster tab) stays in force against people too
	if BL and onoff(BL.mode) ~= "off" and tonumber(BL.handicap) then return false end
	return self.vs_human and SP ~= nil and onoff(SP.mode) == "on"
end

function B:set_vs_human(v)
	v = v and true or false
	if v ~= (self.vs_human or false) then
		self.vs_human = v
		self:compute_handicap()
	end
end

function B:compute_handicap()
	local BL = self.c.balance
	local h = 0
	if self:sparring_on() then
		local SP = self.c.sparring
		local mx = U.clamp(tonumber(SP.max_handicap) or 0.8, 0, 1)
		self.hc = U.clamp(tonumber(self.p.spar_h) or 0, -mx, mx)
		return self.hc
	end
	if BL and onoff(BL.mode) ~= "off" then
		local fixed = tonumber(BL.handicap)
		if fixed then
			h = U.clamp(fixed, -1, 1)
		elseif BL.mode == "auto" then
			local p = self.p
			local w = math.min(1, (p.elo_n or 0) / math.max(1, BL.min_rounds))
			local rated = ((p.elo or RATING0) - RATING0) / HC_ELO * BL.strength
			h = U.clamp(w * rated + (1 - w) * (tonumber(BL.prior) or 0), -BL.max_handicap, BL.max_handicap)
		end
	end
	self.hc = h
	return h
end

-- Damage multiplier for Balance.damage (published to the character as map aai_atk at the start of every round).
function B:damage_mult()
	if self:sparring_on() then
		local d = tonumber(self.c.sparring.damage) or 0
		if d <= 0 then return 1 end
		return U.clamp(1 - d * (self.hc or 0), 0.3, 2)
	end
	local BL = self.c.balance
	if not BL or onoff(BL.mode) == "off" or (BL.damage or 0) <= 0 then return 1 end
	return U.clamp(1 - BL.damage * (self.hc or 0), 0.3, 2)
end

-- Rate one round. sa, sb = lists of brains on each side; result = 1 (side a won), 0 (lost) or 0.5 (draw).
function B.rate_round(sa, sb, result)
	if #sa == 0 or #sb == 0 then return end
	local function eff(side)
		local t = 0
		for _, b in ipairs(side) do t = t + (b.p.elo or RATING0) - HC_ELO * (b.hc or 0) end
		return t / #side
	end
	local ea = 1 / (1 + 10 ^ ((eff(sb) - eff(sa)) / 400))
	local done = {}
	for _, pr in ipairs({ { sa, result - ea }, { sb, ea - result } }) do
		for _, b in ipairs(pr[1]) do
			local p = b.p
			if not done[p] then -- two slots can share one profile (same character twice in a team)
				done[p] = true
				local n = p.elo_n or 0
				local K = (n < 10 and 40) or (n < 40 and 24) or 16
				p.elo = (p.elo or RATING0) + K * pr[2]
				p.elo_n = math.min(100000, n + 1)
				b.dirty = true
			end
			b:compute_handicap()
		end
	end
end

function B:reset_round()
	self.exec, self.open = nil, {}
	self.util_wait, self.util_next = nil, 0
	self.prev = nil
	self.next_t = 0
	self.threat, self.block_until, self.block_ok = false, 0, false
	self.whiff_until = 0
	self.opp_atk = nil
	self.recover_roll = nil
	self.model_t = 0
	self.combo, self.stall, self.stall_level, self.stall_sig = nil, 0, 0, nil
	self.prog, self.urgency, self.escape, self.turtle = nil, 0, false, 0
	self.threat_contact, self.op_guard_end, self.prev_mt, self.last_begin_t = false, nil, nil, nil
	self.last_dec, self.same_streak, self.throw_streak, self.obs_prev = nil, 0, 0, nil
	self.chg_b, self.chg_d, self.sd_life = 0, 0, nil
	for _, m in pairs(self.p.macros) do if m.sdl then m.sdl = m.sdl * 0.8 if m.sdl < 0.01 then m.sdl = nil end end end
	self.t_prevf, self.t_pend, self.t_last, self.t_idle, self.teach_case, self.t_lastpx = nil, nil, nil, 0, nil, nil
	self.passive = {}
	self.rstat = { atk = 0, hit = 0, blk = 0, whf = 0, thr = 0 }
end

function B:learning_on()
	return self.c.learning.enabled == 1 and not self.frozen
end

-- an observer brain that learns moves (not only taught examples): watching the built-in AI, or humans with observe_humans
function B:obs_learns()
	local L = self.c.learning
	if L.algorithm == "reinforcement" then return false end
	return self.native_mode or L.observe_humans == 1
end

-- Switch the opponent knowledge in use (tag/turns/simul change opponents mid-match).
function B:set_opponent(name)
	name = U.safe_name(name)
	if name == self.opp_name and self.opp_p then return end
	local p = self.p
	local o = p.opp[name]
	if not o then
		o = { rounds = 0, wins = 0, q1 = {}, model = {}, range = {}, whiff = {} }
		if self:learning_on() then p.opp[name] = o self.dirty = true end -- frozen: temporary, never stored
	end
	if p.opp[name] == o then o.seen = p.matches end
	self.opp_p, self.opp_name = o, name
	self.guardlog = {}
	local n, oldest, oname = 0, nil, nil
	for k, v in pairs(p.opp) do
		n = n + 1
		if k ~= name and (not oldest or (v.seen or 0) < oldest) then oldest, oname = v.seen or 0, k end
	end
	if n > 24 and oname then p.opp[oname] = nil end
end

function B:match_start(oppname)
	local p, L = self.p, self.c.learning
	self.tag_empty = 0
	self.tag_dead, self.tag_fail, self.tag_ok, self.tag_want, self.tag_pend = {}, {}, {}, nil, {}
	self:compute_handicap()
	self.hist, self.last_use, self.last_whiff, self.last_blocked, self.trail = {}, {}, {}, {}, {}
	if self:learning_on() then
		p.matches = p.matches + 1
		p.explore = math.max(L.min_exploration, p.explore * L.exploration_decay)
		self.dirty = true
		-- dead flags may be false positives: give each a couple of second chances over time
		for _, m in pairs(p.macros) do
			if m.dead and (m.revived or 0) < 2 and self.rng() < L.revive_chance then
				m.dead, m.tries, m.alias_n, m.revived = nil, 0, 0, (m.revived or 0) + 1
			end
		end
		-- gentle forgetting so the AI can re-adapt, plus pruning of noise
		local f = L.forget_rate
		if f > 0 then
			for _, tbl in ipairs({ p.q1, p.q2 }) do
				for ck, row in pairs(tbl) do
					local empty = true
					for aid, e in pairs(row) do
						e.q = e.q * (1 - f)
						if e.n < 2 and math.abs(e.q) < 0.02 then row[aid] = nil else empty = false end
					end
					if empty then tbl[ck] = nil end
				end
			end
		end
	end
	if self:learning_on() then PR.prune(self.p, self.c.storage) end
	self.sti = nil
	self.opp_name = nil
	self:set_opponent(oppname)
	self:reset_round()
end

-- ---------------------------------------------------------------- context
-- 9 = a long attack state that has not touched anything: a shield, counter stance, taunt or charge-up
local function oppclass(op, stance_frames)
	local sn = op.stateNo
	if op.stateType == "L" then return 8 end
	if op.moveType == "A" and stance_frames and (op.time or 0) >= stance_frames and (op.moveContact or 0) == 0 then return 9 end
	if sn >= 120 and sn <= 159 then return 6 end
	if op.moveType == "H" then return 3 end
	if op.moveType == "A" then return (op.stateType == "A") and 5 or 2 end
	if op.stateType == "A" then return 4 end
	if op.stateType == "C" then return 7 end
	return 1
end

function B:context(o)
	local c = self.c.positioning
	local d = math.abs(o.dist)
	local db = d < c.close_dist and 1 or d < c.mid_dist and 2 or d < c.far_dist and 3 or 4
	local oc = oppclass(o.opp, self.c.guard.stance_frames)
	local st = STANCE_NO[o.me.stateType] or 0
	local corner = 0
	if o.me.backEdge < c.corner_margin then corner = 1 elseif o.opp.backEdge < c.corner_margin then corner = 2 end
	local pb = math.min(3, math.floor(o.me.power / self.c.resources.bar_size))
	local c1 = db * 100 + oc * 10 + st
	return { c1 = c1, c2 = c1 * 100 + corner * 10 + pb, db = db, oc = oc, st = st, corner = corner, pb = pb, d = d }
end

local function row(tbl, key)
	local r = tbl[key]
	if not r then r = {} tbl[key] = r end
	return r
end

function B:qvalue(id, k)
	local e2 = self.p.q2[k.c2] and self.p.q2[k.c2][id]
	local e1 = self.p.q1[k.c1] and self.p.q1[k.c1][id]
	local q, n = 0, 0
	if e2 and e1 then
		q = (e2.n * e2.q + 4 * e1.q) / (e2.n + 4)
		n = e2.n
	elseif e2 then q, n = e2.q, e2.n
	elseif e1 then q, n = e1.q * 0.8, e1.n * 0.5 end
	local op = self.opp_p
	if op and op.q1[k.c1] then
		local eo = op.q1[k.c1][id]
		if eo and eo.n >= 2 then
			local w = self.c.learning.opponent_blend * math.min(1, eo.n / 6)
			q = (1 - w) * q + w * eo.q
			n = n + eo.n * 0.5
		end
	end
	return q, n
end

function B:update(k, id, r, scale, source, connected)
	local L = self.c.learning
	if not self:learning_on() then return end
	local alg = L.algorithm
	if source == "human" or source == "native" then
		-- the character's own built-in AI (NativeAI.mode = native) is learned from even when humans are not watched
		if alg == "reinforcement" or (source == "human" and L.observe_humans ~= 1) then return end
		scale = (scale or 1) * L.imitation_weight
	elseif alg == "imitation" then return end
	if alg == "combo" and not connected then return end
	self.dirty = true
	scale = scale or 1
	local function upd(tbl, key, lr)
		local e = row(tbl, key)[id]
		if not e then e = { q = 0, n = 0 } tbl[key][id] = e end
		local a = math.max(lr * 0.3, lr / math.sqrt(1 + e.n * 0.25)) * scale
		e.q = e.q + a * (r - e.q)
		e.n = e.n + 1
	end
	upd(self.p.q1, k.c1, L.learning_rate)
	upd(self.p.q2, k.c2, L.learning_rate)
	if self.opp_p then upd(self.opp_p.q1, k.c1, L.opponent_learning_rate) end
end

-- ----------------------------------------------------- opponent model
function B:predict(db)
	local m = self.opp_p and self.opp_p.model[db]
	local t = m and (m.atk + m.blk + m.jmp + m.idle) or 0
	if t < 20 then return 0.3, 0.15, 0.1 end
	return m.atk / t, m.blk / t, m.jmp / t
end

function B:model_sample(o, k)
	if self.c.learning.model_opponent ~= 1 or not self.opp_p then return end
	if o.t - self.model_t < 8 then return end
	self.model_t = o.t
	local m = self.opp_p.model[k.db]
	if not m then m = { atk = 0, blk = 0, jmp = 0, idle = 0 } self.opp_p.model[k.db] = m end
	local oc = k.oc
	local key = (oc == 2 or oc == 5) and "atk" or oc == 6 and "blk" or oc == 4 and "jmp" or "idle"
	m[key] = m[key] + 1
end

-- ----------------------------------------------------------- validity
local function gap_for(self, cat)
	local a = self.c.antispam
	if cat == "super" then return a.gap_super elseif cat == "special" then return a.gap_special end
	if cat == "move" or cat == "jump" or cat == "wait" then return 0 end
	return a.gap_normal
end

function B:super_ok(a, o, k, m)
	local R = self.c.resources
	local cost = (m and m.cost and m.cost > 50) and m.cost or R.unknown_super_min_power
	local strat = R.strategy
	if o.me.power < cost + R.power_reserve * R.bar_size then return false end
	local pol = R.super_policy
	if pol == "never" then return false end
	if pol == "always" then return true end
	local oplife = o.opp.life / math.max(1, o.opp.lifeMax)
	local mylife = o.me.life / math.max(1, o.me.lifeMax)
	if oplife <= R.super_enemy_low_life and k.oc ~= 6 then return true end
	if pol == "finisher" then return false end
	if mylife <= R.super_self_low_life and k.oc ~= 6 then return true end
	-- "save": hold the meter for finishers unless a full extra bar is available
	if strat == "save" and o.me.power < cost + R.bar_size then return false end
	if R.super_hitstun == 1 and (k.oc == 3 or k.oc == 8) and k.d < self.c.positioning.mid_dist then return true end
	if R.super_corner == 1 and k.corner == 2 and k.oc ~= 6 then return true end
	local chance = R.super_random_chance
	if strat == "spend" then chance = math.max(0.3, chance * 4)
	elseif strat == "save" then chance = 0
	elseif mylife < oplife - 0.2 then chance = chance * 2       -- adaptive: behind -> take more risks
	elseif mylife > oplife + 0.25 then chance = chance * 0.3 end -- adaptive: comfortably ahead -> keep meter
	if m and m.su and m.su >= 14 then chance = 0 end -- a slow super is only safe as a combo ender, never thrown out raw
	return self.rng() < chance and k.oc ~= 6 and k.db <= 2
end

-- an attack that cannot hit this opponent lying on the ground (not yet getting up): no hitflag D in the scan, not seen
-- hitting a downed opponent, not a projectile (v3.25.4)
function B:passes_over(a, op)
	if not ATTACK[a.cat] or not op or op.stateType ~= "L" or op.stateNo == 5120 then return false end
	local m = self.p.macros[a.id]
	return not (m and (m.dn == 1 or (m.dnh or 0) > 0 or m.proj == 1))
end

function B:valid(a, o, k, mode)
	local m = self.p.macros[a.id]
	if m and (m.dead or m.trap) then return false end
	-- the opponent lying on the ground (not yet getting up): MUGEN / Ikemen only let attacks with hitflag D hit it, so the
	-- rest pass over it (v3.25.4). Those, projectiles and moves seen hitting a downed opponent stay; others wait for
	-- the opponent to start getting up (an attack begun then can still meet it as it stands).
	if self:passes_over(a, o.opp) then return false end
	-- moves that cost their user life (found by the scan, or noticed in play): only when it can afford them, and not
	-- again and again (a life-draining mode used over and over killed Kirbey's Manda)
	local sd = math.max(a.sd or 0, m and m.sdl or 0)
	if sd > 0.02 then
		local lf = o.me.life / math.max(1, o.me.lifeMax)
		if lf - sd < (self.c.combos.self_damage_floor or 0.3) then return false end
		local lu = self.last_use[a.id]
		if lu and o.t - lu < 900 then return false end
	end
	if (a.cat == "evade") ~= (mode == "evade") then return false end
	-- moves read in a hub state (a mode such as Ms. Marvel's Binary flight, or a state a character idles in) work only
	-- there, or as a cancel the scan found from one of them; in a hub without control nothing else works
	local sn = o.me.stateNo
	if a.hub then
		if sn ~= a.hub then
			if mode ~= "cancel" then return false end
			local row = self.scan_edges and self.scan_edges[sn]
			if not (row and m and m.state and row[m.state]) then return false end
		end
	else
		if self.hubs and self.hubs[sn] and not o.me.ctrl then return false end
		if not a.stance[k.st] then return false end
	end
	-- what the move needs from the character's own variables (ammo, notes, which stand is out): from the scan
	if a.rq and not self:gates_ok(a.rq, o) then return false end
	-- a move that spends an empty resource the character can refill (a Desert Eagle with no bullets only clicks):
	-- mostly skipped, so the AI reloads first
	if a.uz and self.refill_of and self.refill_of[a.uz] then
		local v = self:var(o, a.uz)
		if v and v <= 0 and self.rng() > 0.25 then return false end
	end
	if a.cancel_only and mode ~= "cancel" then return false end
	if mode == "cancel" and self.scan_edges and self.c.scan.restrict_cancels == 1 then
		local row, any = self.scan_edges[o.me.stateNo], self.scan_edges[-1]
		if (row or any) and m and m.state and not ((row and row[m.state]) or (any and any[m.state])) then return false end
	end
	if self.blacklist[a.id] then return false end
	if self.has_whitelist and ATTACK[a.cat] and not self.whitelist[a.id] and not a.user then return false end
	local now = o.t
	local sup = a.cat == "super" or self.force_super[a.id] or (m and m.super) or false
	local lu = self.last_use[a.id]
	if lu and now >= lu and now - lu < gap_for(self, sup and "super" or a.cat) then return false end
	-- a mode that runs out (Binary meter) with every one of its few attacks held back by the anti-spam rules: any of
	-- them is better than hovering until it ends
	if self.hub_relax and a.hub then return true end
	local lw = self.last_whiff[a.id]
	if lw and ATTACK[a.cat] and now >= lw and now - lw < self.c.antispam.whiff_lockout then return false end
	if mode == "cancel" and not ATTACK[a.cat] then return false end
	-- consecutive limit (a few extra repeats are allowed while the move keeps connecting)
	local AS, h = self.c.antispam, self.hist
	local run = 0
	for i = #h, 1, -1 do if h[i] == a.id then run = run + 1 else break end end
	local limit = AS.max_consecutive + (self.last_hit and AS.allow_repeat_on_hit or 0)
	if run >= limit then return false end
	-- hard cap on the share of recent decisions one attack may take
	if ATTACK[a.cat] and #h >= 6 then
		local cnt = 0
		for i = 1, #h do if h[i] == a.id then cnt = cnt + 1 end end
		if (cnt + 1) / (#h + 1) > AS.hard_share_cap then return false end
	end
	if a.cat == "throw" and k.d > self.c.positioning.close_dist * 1.3 then return false end
	local dir = self.dir
	if dir and dir.ko_guard and ATTACK[a.cat] then
		local est = (m and m.dmg or 0.05) * (a.cat == "super" and 2.2 or 1.5)
		if est >= dir.pref_frac or dir.pref_frac < dir.floor then return false end
	end
	local SC = self.c.stalemate
	if SC.enabled == 1 and self.escape and k.oc ~= 2 and (a.cat == "wait" or (a.dir == -1 and a.cat ~= "jump")) then return false end
	if sup then
		if not self:super_ok(a, o, k, m) then return false end
	elseif m and m.cost and m.cost > 50 and o.me.power < m.cost + self.c.resources.power_reserve * self.c.resources.bar_size then
		return false
	end
	return true
end

-- ---------------------------------------------------------- scoring
local STRENGTH = { subtle = 1, strong = 2, determined = 3 }
local STEER = { 1.0, 2.0, 2.5 } -- how hard each strength nudges (measured: the effect saturates near 2.0)
B.STEER = STEER

-- Fight director: nudges skill/aggression so a preferred side tends to win (AI vs AI, CPU fights).
function B:director(o)
	local D = self.c.director
	local pref = D.preferred
	if (pref ~= "p1" and pref ~= "p2") or (self.side ~= "p1" and self.side ~= "p2") then return nil end
	local sidx = STRENGTH[D.strength] or 1
	local f = STEER[sidx]
	local me, op = o.me, o.opp
	local mr, orr = me.life / math.max(1, me.lifeMax), op.life / math.max(1, op.lifeMax)
	local is_pref = self.side == pref
	local pr, xr = is_pref and mr or orr, is_pref and orr or mr -- life of the preferred / other side
	local phase = U.clamp(1 - math.min(mr, orr), 0, 1)
	local inf = 0.35 + 0.65 * phase
	if D.pacing == "competitive" then
		inf = inf * (pr < xr and 1.25 or 0.7)   -- help the preferred side when it trails, ease off when it leads
	elseif D.pacing == "cinematic" then
		inf = 0.2 + 1.0 * phase                 -- light touch early, decisive late
	end
	local d = { pref = is_pref, skill_mult = 1, aggr = 0, atk = 0, ko_guard = false, pref_frac = pr, floor = 0 }
	if is_pref then
		d.skill_mult = 1 + 0.3 * f * inf
		d.aggr = 0.15 * f * inf
		d.atk = 0.2 * f * inf
	else
		d.skill_mult = math.max(0.35, 1 - 0.25 * f * inf)
		d.aggr = -0.08 * f * inf
		d.atk = -0.2 * f * inf
		if sidx >= 2 then d.ko_guard = true end
		if sidx >= 3 then d.floor = 0.5 end -- determined: never press an attack once the preferred side is below half life
	end
	return d
end

-- Behavior for this decision: classic / aggressive / defensive, or "neutral" when dynamic has no strong read.
function B:behavior_now(o)
	local BH = self.c.behavior
	local mode = BH.mode
	if mode ~= "dynamic" then return mode end
	local me, op = o.me, o.opp
	local mr, orr = me.life / math.max(1, me.lifeMax), op.life / math.max(1, op.lifeMax)
	if me.moveType == "H" or mr < orr * BH.dynamic_defend_ratio then return "defensive" end
	if (me.moveType == "A" and me.moveContact > 0) or orr < mr * BH.dynamic_attack_ratio then return "aggressive" end
	return "neutral"
end

local function spacing(self, d)
	local pref = self.p.pref_dist or self.c.positioning.mid_dist * 0.45
	return -U.clamp(math.abs(d - pref) / self.c.positioning.mid_dist, 0, 2)
end

function B:score(a, o, k)
	local C, P, T, AS, R = self.c, self.c.positioning, self.c.timing, self.c.antispam, self.c.resources
	local m = self.p.macros[a.id]
	local q, n = self:qvalue(a.id, k)
	local s = q + self.p.explore * 1.5 / math.sqrt(n + 1)
	-- head start: a scanned attack that has hardly been tried yet is judged by what the scan says (damage, reach)
	-- instead of being one blind guess among many; fades out as real results come in
	if a.scan and m and ATTACK[a.cat] and n < 4 and (m.uses or 0) < 8 and C.scan.prior_weight > 0 then
		local fitp = m.range and math.exp(-((k.d - m.range) / math.max(25, m.rsd or 40)) ^ 2) or 0.5
		s = s + C.scan.prior_weight * math.min(1, (m.dmg or 0.04) * 12) * fitp * (1 - n / 4)
	end
	local now = o.t
	local d = k.d
	local cat = a.cat
	local patk, pblk, pjmp = self:predict(k.db)
	local mylife = o.me.life / math.max(1, o.me.lifeMax)
	local oplife = o.opp.life / math.max(1, o.opp.lifeMax)
	local hc = self.hc or 0
	local aggr = P.aggression + (self.dir and self.dir.aggr or 0) + self:push_now() - 0.25 * math.max(0, hc)
	local tl = self.turtle or 0
	if oplife < R.enemy_low_pressure then aggr = math.min(1, aggr + 0.25) end
	if mylife < R.life_caution then aggr = math.max(0, aggr - 0.25) end

	if ATTACK[cat] then
		if m and m.rn and m.rn >= 2 then
			local sd = math.max(25, m.rsd or 40)
			local fit = math.exp(-((d - m.range) / sd) ^ 2)
			s = s + P.spacing_strength * (fit - 0.35) * 1.2
		elseif cat == "normal" or cat == "throw" or cat == "air" then
			if d > P.mid_dist then s = s - 0.5 elseif d > P.close_dist * 1.6 then s = s - 0.15 end
		end
		s = s + (aggr - 0.5) * 0.4
		if a.ml then s = s + C.movelist.prior_bonus end
		if a.scan then s = s + C.scan.prior_bonus end
		if m and m.proj == 1 and k.db >= 3 and k.oc ~= 4 then s = s + 0.15 end
		if k.corner == 2 then s = s + P.corner_pressure * 0.4 end
		if now < self.whiff_until then
			local speed = (m and m.su) and U.clamp(1 - m.su / 30, 0.2, 1) or 0.5
			s = s + T.whiff_punish_bonus * speed
		end
		if k.oc == 4 and m and ((m.air_hits or 0) > 0 or m.aa == 1) then
			s = s + T.anti_air_bonus * (((m.air_hits or 0) > 0) and math.min(1, (m.air_hits / math.max(1, m.hits or 1)) * 2) or 0.6)
		end
		if pblk > 0.45 then
			if cat == "throw" then s = s + 0.5 * pblk else s = s - 0.2 * pblk * (1 - tl) end
		end
		if k.oc == 6 and cat ~= "throw" then s = s - 0.35 end
		-- the opponent lying down: most attacks pass over it (v3.25.4 - they used to get a bonus here, so characters
		-- swung at downed opponents). Only those that hit a lying opponent (hitflag D, or seen hitting one) are worth it;
		-- the rest wait for the opponent to get up (closing in scores higher in the meantime).
		if k.oc == 8 then
			if m and (m.dn == 1 or (m.dnh or 0) > 0) then s = s + 0.2
			elseif o.opp.stateNo ~= 5120 then s = s - (C.positioning.downed_penalty or 0.6) end
		end
		if o.me.power < R.meter_low_fraction * o.me.powerMax and m and (m.pg or 0) > 0 then
			s = s + R.meter_building_bonus * math.min(1, m.pg / R.bar_size * 3)
		end
		if m and (m.blocks or 0) > 2 * (m.hits or 0) + 2 and k.oc ~= 3 then s = s - 0.4 * (1 - tl) end
		if mylife < R.life_caution then s = s - 0.2 end
		-- guard breaking: against an opponent that blocks everything, throws and chip damage are what still work
		if tl > 0 then
			local G = C.guard
			if cat == "throw" then
				-- only from inside throw range: out of range the input is just a (blocked) normal
				local reach = self.throw_reach or P.close_dist * 0.6
				local inr = U.clamp(1 - (d - reach) / (self.throw_reach and 15 or 30), 0, 1)
				s = s + G.turtle_throw_bonus * tl * (2 * inr - 0.5)
				if self.op_guard_end and now - self.op_guard_end <= 12 then s = s + 0.4 * tl * inr end -- just out of blockstun
			end
			if m and (m.chip or 0) > 0 then s = s + G.chip_bonus * tl * math.min(1, m.chip * 25) end
		end
		if k.oc == 9 then -- shield / counter stance: grabbing it is usually safer than hitting it
			if cat == "throw" then s = s + 0.4 else s = s - 0.15 end
		end
	else
		local pref = self.p.pref_dist or P.mid_dist * 0.45
		local want = (d - pref) / P.mid_dist
		if cat == "wait" then
			s = s - 0.05 + P.patience * 0.3 * patk + ((k.oc == 2) and P.patience * 0.4 or 0)
		else
			local fwd = a.dir or 0
			if fwd == 1 then
				s = s + P.spacing_strength * U.clamp(want, -0.5, 0.8) + (aggr - 0.5) * 0.5
				if k.corner == 2 then s = s + P.corner_pressure * 0.4 end
			elseif fwd == -1 then
				s = s + P.spacing_strength * U.clamp(-want, -0.5, 0.8) + (0.5 - aggr) * 0.4
				if mylife < R.life_caution then s = s + 0.4 end
				if k.db <= 2 then s = s + 0.3 * patk end
				if k.corner == 1 then s = s - P.corner_escape * 0.5 end
			end
			if cat == "jump" then
				s = s + (P.jump_rate - 0.5) * 0.5
				if k.corner == 1 then s = s + P.corner_escape end
				if k.oc == 4 or k.oc == 5 then s = s - 0.3 end -- do not jump into a jumper
				s = s - 0.1 + 0.2 * pjmp * 0
			end
			if cat == "move" and k.corner == 1 and fwd == 1 then s = s + P.corner_escape * 0.4 end
			-- close in on an opponent that only blocks (or sits in a shield), so throws come into range
			if (tl > 0 or k.oc == 9) and k.oc ~= 2 then
				local w = math.max(tl * C.guard.turtle_approach, k.oc == 9 and 0.25 or 0)
				if fwd == 1 then s = s + w * U.clamp((d - (self.throw_reach or P.close_dist * 0.6)) / P.close_dist, 0, 1.5) * (cat == "jump" and 0.3 or 1)
				elseif fwd == -1 then s = s - 0.3 * w end
			end
		end
		if k.oc == 8 and cat == "move" and fwd == 1 then s = s + 0.2 end
	end

	if self.dir and ATTACK[cat] then s = s + self.dir.atk end

	-- behavior (aggressive / defensive / dynamic)
	local BH, bm = C.behavior, self.bmode
	if bm == "aggressive" then
		if ATTACK[cat] then s = s + BH.aggressive_attack + BH.aggressive_damage * math.min(1, (m and m.dmg or 0) * 10)
		elseif a.dir == 1 then s = s + BH.aggressive_forward end
	elseif bm == "defensive" then
		if cat == "wait" or a.dir == -1 then s = s + BH.defensive_guard * 0.6 end
		if a.dir == -1 or cat == "move" then s = s + BH.defensive_spacing * 0.5 end
		if ATTACK[cat] and m and (m.uses or 0) > 3 then s = s - BH.defensive_whiff * ((m.whiffs or 0) / m.uses) end
	elseif bm == "neutral" then
		if self.last_dec == a.id then s = s - BH.dynamic_variety end
	end

	-- action discipline
	local DS = C.discipline
	if cat == "throw" and self.throw_streak > 0 then s = s - DS.throw_repeat * self.throw_streak end
	if self.last_dec == a.id and not self.last_hit and self.same_streak >= 2 then s = s - DS.repeat_streak * math.min(4, self.same_streak) end
	if k.oc == 1 and k.db >= 2 and (cat == "wait" or a.dir == -1) then s = s - DS.idle_penalty end
	if (cat == "super" or (m and m.super)) and m and (m.hits or 0) > 0 then s = s + DS.super_contact end
	if hc ~= 0 and (cat == "super" or (m and m.super)) then s = s - (hc > 0 and 0.6 or 0.2) * hc end -- balance: fewer supers when held back
	if k.oc == 3 then
		local drive = DS.combo_drive * U.clamp((self.skill - 0.3) / 0.7, 0.2, 1) * (1 - 0.8 * math.max(0, hc))
		if ATTACK[cat] then s = s + drive elseif cat == "wait" or cat == "move" or cat == "jump" then s = s - drive * 0.6 end
	end

	-- resource strategy tilts the meter-building preference
	if R.strategy == "save" and ATTACK[cat] and m and (m.pg or 0) > 0 then s = s + 0.15
	elseif R.strategy == "spend" and ATTACK[cat] and m and (m.pg or 0) > 0 then s = s - 0.1 end

	-- standoff breaker: punish repeating and idling, reward committing
	local SC = C.stalemate
	if SC.enabled == 1 and self.stall_level > 0 then
		local lv = self.stall_level
		if cat == "wait" or a.dir == -1 then s = s - SC.penalty * lv
		elseif ATTACK[cat] then
			-- commit, but with something that can reach: throwing attacks at thin air is not progress
			local rf
			if m and m.rn and m.rn >= 2 then rf = math.exp(-((d - m.range) / math.max(25, m.rsd or 40)) ^ 2)
			elseif cat == "throw" then rf = (d <= (self.throw_reach or P.close_dist)) and 1 or 0.2
			else rf = (d <= P.close_dist * 1.6) and 1 or 0.35 end
			-- moves that rarely touch anything get little of this push (they are not progress either)
			local cf = m and math.min(1, 3 * ((m.hits or 0) + (m.blocks or 0) + 1) / ((m.uses or 0) + 2)) or 0.5
			local tw = (cat == "throw") and 1 or (1 - 0.6 * tl) -- against a turtle, pressure means throws
			s = s + 0.9 * SC.penalty * lv * (0.3 + 0.7 * rf) * cf * tw
		elseif a.dir == 1 then
			local target = (tl > 0.3) and (self.throw_reach or P.close_dist * 0.6) or math.min(self.p.pref_dist or P.mid_dist * 0.45, P.mid_dist * 0.6)
			s = s + SC.penalty * lv * (0.5 + U.clamp((d - target) / P.close_dist, 0, 1.5))
		end
		local hh = self.hist
		if #hh > 3 then
			local c2 = 0
			for i = 1, #hh do if hh[i] == a.id then c2 = c2 + 1 end end
			s = s - SC.penalty * lv * (c2 / #hh)
		end
	end

	-- combo book: learned follow-ups and stored routes
	local CB = C.combos
	if CB.enabled == 1 and ATTACK[cat] and self.last_dec then
		local pr = self.p.pairs[self.last_dec]
		local e = pr and pr[a.id]
		if e and e.n >= 2 then s = s + CB.pair_weight * e.q * math.min(1, e.n / 5) end
		local rb = self.route_next and self.route_next[a.id]
		if rb then s = s + CB.route_bonus * rb * (1 - 0.8 * math.max(0, hc)) end
	end

	-- anti-spam: share of recent decisions
	local h = self.hist
	if #h > 3 then
		local cnt = 0
		for i = 1, #h do if h[i] == a.id then cnt = cnt + 1 end end
		local freq = cnt / #h
		if freq > AS.spam_threshold then
			s = s - AS.spam_penalty * (1 + math.max(0, hc)) * (freq - AS.spam_threshold) / (1 - AS.spam_threshold)
		end
	end
	local lb = self.last_blocked[a.id]
	if lb and now >= lb and now - lb < 90 then s = s - AS.blocked_penalty * (1 - 0.5 * tl) * (1 - (now - lb) / 90) end
	return s
end

-- Learned extra aggression: grows when rounds run out the clock, shrinks after KOs (per character and per opponent).
function B:push_now()
	local a = self.p.push or 0
	local b = self.opp_p and self.opp_p.push or 0
	return a > b and a or b
end

function B:choose(o, k, mode)
	self.dir = self:director(o)
	self.bmode = self:behavior_now(o)
	self.route_next = nil
	if self.c.combos.enabled == 1 and self.combo and #self.combo.seq > 0 then
		local seq, nxt = self.combo.seq, {}
		for key, r in pairs(self.p.routes) do
			local ids, i, ok = {}, 0, true
			for id in key:gmatch("[^>]+") do i = i + 1 ids[i] = id end
			if i > #seq then
				for j = 1, #seq do if ids[j] ~= seq[j] then ok = false break end end
				if ok then nxt[ids[#seq + 1]] = math.max(nxt[ids[#seq + 1]] or 0, math.min(1, (r.seen or 1) / 4)) end
			end
		end
		self.route_next = nxt
	end
	local cands, scores = {}, {}
	for _, a in ipairs(self.actions) do
		if self:valid(a, o, k, mode) then
			cands[#cands + 1] = a
			scores[#scores + 1] = self:score(a, o, k)
		end
	end
	if #cands == 0 then return self.byid["wait"] end
	local taught = self:teach_pick(o, k, mode, cands)
	if taught then
		if self.study then self.study(string.format("t=%d taught %s", o.t, taught.id)) end
		return taught
	end
	if self.study then
		local idx = {}
		for i = 1, #cands do idx[i] = i end
		table.sort(idx, function(x, y) return scores[x] > scores[y] end)
		local top = {}
		for i = 1, math.min(4, #idx) do top[i] = string.format("%s=%.2f", cands[idx[i]].id, scores[idx[i]]) end
		self.study(string.format("t=%d ctx=%d d=%d beh=%s dir=%s skill=%.2f | %s", o.t, k.c1, k.d, tostring(self.bmode),
			self.dir and (self.dir.pref and "pref" or "other") or "-", self.skill, U.concat(top, " ")))
	end
	local rng = self.rng
	if rng() < self.p.explore * (0.5 + 0.5 * (2 - self.skill)) * (1 - 0.7 * self:teach_ramp()) then
		local tot, w = 0, {}
		for i, a in ipairs(cands) do
			w[i] = (ATTACK[a.cat] and 1 or 0.5) * (a.cat == "super" and 0.3 or 1)
			tot = tot + w[i]
		end
		local r = rng() * tot
		for i = 1, #cands do r = r - w[i] if r <= 0 then return cands[i] end end
		return cands[#cands]
	end
	local T = math.max(0.05, self.c.learning.temperature / self.skill)
	local mx = -1e9
	for i = 1, #scores do if scores[i] > mx then mx = scores[i] end end
	local tot = 0
	for i = 1, #scores do scores[i] = math.exp((scores[i] - mx) / T) tot = tot + scores[i] end
	local r = rng() * tot
	for i = 1, #cands do r = r - scores[i] if r <= 0 then return cands[i] end end
	return cands[#cands]
end

-- ---------------------------------------------------------- execution
function B:begin(a, o, k)
	local me = o.me
	self.exec = { a = a, i = 1, left = a.steps[1][2] }
	-- a charge move whose charge is already held (sitting down-back, blocking): skip straight to the release
	local s1 = a.steps[1]
	if s1 and #a.steps >= 2 and s1[2] >= 10 and s1[1] < 16 then
		local need = s1[2] - 3
		local okb = (s1[1] % 8 < 4) or (self.chg_b or 0) >= need
		local okd = (s1[1] % 4 < 2) or (self.chg_d or 0) >= need
		if okb and okd then self.exec = { a = a, i = 2, left = a.steps[2][2] } end
	end
	-- balance: a held-back character drops some combos (each cancel link only happens with probability 1 - 0.6 * handicap)
	local hc = self.hc or 0
	self.cancel_ok = hc <= 0 or self.rng() >= 0.6 * hc
	self.last_use[a.id] = o.t
	local h = self.hist
	h[#h + 1] = a.id
	while #h > self.c.antispam.history_window do table.remove(h, 1) end
	self.same_streak = (self.last_dec == a.id) and (self.same_streak + 1) or 1
	local lastcat = self.last_dec and self.byid[self.last_dec] and self.byid[self.last_dec].cat
	self.throw_streak = (a.cat == "throw") and ((lastcat == "throw") and self.throw_streak + 1 or 1) or 0
	self.last_dec = a.id
	self.last_hit = false
	self.tpv = { id = a.id, t = o.t }
	local tcase = self.teach_case
	self.teach_case = nil
	if a.cat == "wait" or a.dir == -1 then -- remembered in case the round times out
		local ps = self.passive
		local e = { k = k, id = a.id }
		if #ps < 60 then ps[#ps + 1] = e else ps[1 + math.floor(self.rng() * 60)] = e end
	end
	self.last_begun, self.last_begun_t = a, o.t
	if ATTACK[a.cat] then
		self.last_begin_t = o.t
		self.rstat.atk = self.rstat.atk + 1
		if a.cat == "throw" then self.rstat.thr = self.rstat.thr + 1 end
	end
	local total = 0
	for _, st in ipairs(a.steps) do total = total + st[2] end
	local rec = {
		a = a, id = a.id, k = k, t0 = o.t, state0 = me.stateNo, ctrl0 = me.ctrl,
		life0 = me.life, power0 = me.power, minpow = me.power,
		sp0 = spacing(self, k.d), oback0 = o.opp.backEdge, mback0 = me.backEdge,
		attack = ATTACK[a.cat] or false, started = false, hit = 0, guard = 0, dealt = 0, taken = 0,
		expires = o.t + total + self.c.timing.eval_window, opp_air = false,
		hv0 = self:hint_vals(me), case = tcase, op_down = (o.opp.stateType == "L"),
	}
	self.open[#self.open + 1] = rec
	if self.logf then self.logf(string.format("t=%d %s ctx=%d d=%d", o.t, a.id, k.c1, k.d)) end
end

function B:run_exec()
	local e = self.exec
	-- an attack still being entered when the opponent hits the floor (chosen while it was falling): dropped before its
	-- button, unless it can hit a lying opponent (v3.25.4)
	if self.op_down and e.i == #e.a.steps and self:passes_over(e.a, self.op_down) then
		self.exec = nil
		return 0
	end
	local bits = e.a.steps[e.i][1]
	e.left = e.left - 1
	if e.left <= 0 then
		e.i = e.i + 1
		if e.i > #e.a.steps then
			self.exec = nil
			-- leftover directions in the command buffer would merge into the next input
			local c = e.a.cat
			if c == "special" or c == "super" or c == "throw" or e.a.id:find("dash", 1, true) then
				self.next_t = math.max(self.next_t, self.now + self.c.timing.input_flush)
			end
		else e.left = e.a.steps[e.i][2] end
	end
	return bits
end

-- ---------------------------------------------------------- learning
local function ema(old, new, a) if old == nil then return new end return old + a * (new - old) end

function B:macro(id)
	local m = self.p.macros[id]
	if not m then m = { uses = 0, hits = 0, blocks = 0, whiffs = 0, tries = 0 } self.p.macros[id] = m end
	return m
end

function B:finalize(rec, o)
	local L, Rw = self.c.learning, self.c.rewards
	local a, me = rec.a, o.me
	local learn = self:learning_on()
	local obs = rec.observed
	local m = (learn and not obs) and self:macro(rec.id) or { uses = 0, hits = 0, blocks = 0, whiffs = 0, tries = 0 } -- frozen/observed: scratch copy
	if learn then self.dirty = true end
	if learn and not obs and a.cat ~= "wait" then m.uses = m.uses + 1 end
	-- dead / alias detection (movelist-confirmed moves get three times the patience)
	local lim = (a.ml or a.scan) and L.dead_move_tries * 3 or L.dead_move_tries
	if rec.attack and rec.ctrl0 and learn and not obs then
		-- A move that has EVER produced a state of its own can never be marked dead; aliases and
		-- failures need repeated, uncontradicted evidence (one mistimed input proves nothing).
		if rec.started then
			local bm = a.base and self.p.macros[a.base]
			if bm and bm.state and bm.state == rec.new_state and not a.user then
				m.alias_n = (m.alias_n or 0) + 1
				m.alias = a.base
				if (m.ok or 0) == 0 and m.alias_n >= L.alias_tries then m.dead = true end
			else
				m.ok = (m.ok or 0) + 1
				m.state = m.state or rec.new_state
				m.tries, m.alias_n, m.dead = 0, 0, nil
			end
		elseif rec.taken == 0 then
			m.tries = (m.tries or 0) + 1
			if (m.ok or 0) == 0 and m.tries >= lim then m.dead = true end
		end
	end
	local R = Rw.damage_dealt * rec.dealt - Rw.damage_taken * rec.taken
	if rec.attack and rec.started and not obs then
		local out = (rec.hit > 0) and "h" or (rec.guard > 0) and "b" or "w"
		self:note_guard(out)
		-- started against a lying opponent and hit: a move that hits downed opponents (not in its hitflag, or a
		-- projectile / helper that does)
		if rec.op_down and out == "h" and learn then m.dnh = (m.dnh or 0) + 1 end
		local rs = self.rstat
		if out == "h" then rs.hit = rs.hit + 1 elseif out == "b" then rs.blk = rs.blk + 1 else rs.whf = rs.whf + 1 end
		if out == "b" then m.chip = ema(m.chip, rec.dealt, 0.3) elseif out == "h" and m.chip then m.chip = m.chip * 0.97 end
	end
	if rec.attack and rec.started then
		if rec.hit == 0 and rec.guard > 0 then R = R - Rw.blocked m.blocks = m.blocks + 1
		elseif rec.hit == 0 then
			R = R - Rw.whiff
			m.whiffs = m.whiffs + 1
			self.last_whiff[rec.id] = o.t
			if a.cat == "super" then R = R - Rw.super_waste * ((m.cost or 1000) / self.c.resources.bar_size) end
		end
		if rec.hit > 0 then
			m.hits = m.hits + 1
			m.dmg = ema(m.dmg, rec.dealt, 0.2)
			if rec.opp_air then m.air_hits = (m.air_hits or 0) + 1 end
			if rec.hit_dist then
				m.range = ema(m.range, rec.hit_dist, 0.25)
				m.rsd = ema(m.rsd, math.abs(rec.hit_dist - m.range) + 15, 0.2)
				m.rn = (m.rn or 0) + 1
				if a.cat ~= "throw" then self.p.pref_dist = ema(self.p.pref_dist, rec.hit_dist, 0.05) end
			end
			if rec.hit_t then m.su = ema(m.su, rec.hit_t, 0.25) end
			-- real throw reach: only when the throw itself came out (out of range, F+button is usually just a normal)
			if a.cat == "throw" and rec.hit_dist and rec.new_state then
				local bm = a.base and self.p.macros[a.base]
				if not (bm and bm.state == rec.new_state) then
					m.tr = ema(m.tr, rec.hit_dist, 0.3)
					m.trn = math.min(99, (m.trn or 0) + 1)
				end
			end
		end
		if rec.hit > 1 then R = R + Rw.combo_bonus * (rec.hit - 1) end
		if rec.ctrl_back_t and rec.hit == 0 then m.dur = ema(m.dur, rec.ctrl_back_t - rec.t0, 0.25) end
		local cost = rec.power0 - rec.minpow
		if cost > 50 then
			m.cost = ema(m.cost, cost, 0.3)
			if m.cost >= 0.9 * self.c.resources.bar_size then m.super = true end
		end
		local gain = me.power - rec.minpow
		if gain > 0 and rec.hit > 0 then m.pg = ema(m.pg, gain, 0.2) end
	elseif rec.attack and not rec.started and rec.ctrl0 then
		R = R - 0.2
	end
	if rec.punished then R = R - Rw.punished end
	R = R + Rw.position * (spacing(self, math.abs(o.dist)) - rec.sp0)
	local push = (rec.oback0 - o.opp.backEdge) - (rec.mback0 - me.backEdge)
	R = R + Rw.corner_push * U.clamp(push / 100, -1, 1)
	local dp = (me.power - rec.power0) / math.max(1, me.powerMax)
	if dp > 0 and a.cat ~= "super" then R = R + Rw.power_gain * math.min(1, dp * 3) end
	R = R + Rw.hint * self:hint_delta(rec.hv0, self:hint_vals(me))
	R = U.clamp(R, -3, 3)
	rec.R = R
	local connected = rec.hit > 0 or rec.taken > 0
	if obs then
		if rec.known then
			self:update(rec.k, rec.id, R, 1, self.native_mode and "native" or "human", connected)
			if rec.combo_prev and self:obs_learns() then self:update_pair(rec.combo_prev, rec.id, R, rec.dealt) end
			if self.native_mode and learn then self.p.nat_seen = (self.p.nat_seen or 0) + 1 self.nat_learned = (self.nat_learned or 0) + 1 end
		elseif learn then -- a move we have not discovered ourselves: keep statistics only
			local e = self.p.obs[rec.new_state]
			if not e then e = { n = 0, hits = 0, dmg = 0, range = 0 } self.p.obs[rec.new_state] = e end
			e.n, e.hits = e.n + 1, e.hits + (rec.hit > 0 and 1 or 0)
			if rec.hit > 0 then e.dmg = ema(e.dmg, rec.dealt, 0.2) e.range = ema(e.range, rec.hit_dist or 0, 0.25) end
			self.dirty = true
		end
		return
	end
	self:update(rec.k, rec.id, R, 1, "self", connected)
	if rec.case and learn then TEACH.credit(rec.case, R) end
	if rec.combo_prev then self:update_pair(rec.combo_prev, rec.id, R, rec.dealt) end
	local tr = self.trail
	tr[#tr + 1] = { k = rec.k, id = rec.id }
	while #tr > L.credit_window do table.remove(tr, 1) end
end

-- cause: "ko", "timeout" or nil (unknown)
function B:round_end(result, cause)
	local L = self.c.learning
	local p = self.p
	self:combo_commit()
	local rs = self.rstat or {}
	self.last_round = { result = result, cause = cause or "?", atk = rs.atk or 0, hit = rs.hit or 0, blk = rs.blk or 0, whf = rs.whf or 0,
		thr = rs.thr or 0, native = self.native_n, own = self.own_n, push = self:push_now() }
	if self.observer then
		if self.native_mode and self:learning_on() then p.nat_rounds = (p.nat_rounds or 0) + 1 self.dirty = true end
		return
	end
	-- Sparring: a round against a person moves this character's handicap against people (won: hold back a little more)
	if self:sparring_on() and not self.frozen and (result == "win" or result == "loss" or result == "draw") then
		local SP = self.c.sparring
		local r = (result == "win" and 1) or (result == "loss" and 0) or 0.5
		local mx = U.clamp(tonumber(SP.max_handicap) or 0.8, 0, 1)
		p.spar_h = U.clamp((tonumber(p.spar_h) or 0) + (tonumber(SP.speed) or 0.12) * (r - (tonumber(SP.target) or 0.6)), -mx, mx)
		p.spar_n = math.min(100000, (tonumber(p.spar_n) or 0) + 1)
		p.spar_w = math.min(100000, (tonumber(p.spar_w) or 0) + r)
		self.dirty = true
		self:compute_handicap()
	end
	if not self:learning_on() then self.trail = {} self.passive = {} return end
	self.dirty = true
	-- the option picked in the intro (Reiko's style): a win counts for it, a loss against it
	if self.pk_pressed ~= nil then
		local k = self.pk_pressed
		local r = (result == "win" and 1) or (result == "draw" and 0.5) or 0
		local n = (p["pk_n" .. k] or 0) + 1
		p["pk_n" .. k] = n
		p["pk_q" .. k] = (p["pk_q" .. k] or 0.5) + (r - (p["pk_q" .. k] or 0.5)) / math.min(n, 12)
	end
	p.rounds = p.rounds + 1
	if result == "win" then p.wins = p.wins + 1 end
	if self.opp_p then
		self.opp_p.rounds = self.opp_p.rounds + 1
		if result == "win" then self.opp_p.wins = self.opp_p.wins + 1 end
	end
	local op = self.opp_p
	if cause == "timeout" then
		-- the clock ran out: lean harder into attacking from now on, and devalue the waiting/backing off of this round
		p.timeouts = (p.timeouts or 0) + 1
		local ad = L.timeout_adapt
		p.push = math.min(0.5, (p.push or 0) + ad)
		if op then op.push, op.to = math.min(0.5, (op.push or 0) + ad), (op.to or 0) + 1 end
		if L.timeout_penalty > 0 then
			for _, t in ipairs(self.passive) do self:update(t.k, t.id, -L.timeout_penalty, 0.5) end
		end
	elseif cause == "ko" then
		p.kos = (p.kos or 0) + 1
		local ad = L.timeout_adapt * 0.25
		p.push = math.max(0, (p.push or 0) - ad)
		if op then op.push = math.max(0, (op.push or 0) - ad) end
	end
	self.passive = {}
	local bonus = (result == "win") and L.round_win_bonus or (result == "loss") and -L.round_loss_penalty or 0
	if cause == "timeout" and bonus > 0 then bonus = bonus * 0.5 end -- a win on time is only half a success
	if bonus ~= 0 then
		local n = #self.trail
		for i = n, 1, -1 do
			local t = self.trail[i]
			self:update(t.k, t.id, bonus, 0.8 ^ (n - i) * 0.5)
		end
	end
	self.trail = {}
end

-- ---------------------------------------------------------- observation
function B:observe(o, k)
	local me, op = o.me, o.opp
	local prev = self.prev
	local now = o.t
	local L = self.c.learning
	local newest_atk, newest_any
	for i = #self.open, 1, -1 do
		local r = self.open[i]
		newest_any = newest_any or r
		if r.attack and not newest_atk and now - r.t0 <= self.c.timing.eval_window + 20 then newest_atk = r end
	end
	-- movement of pending records
	for _, r in ipairs(self.open) do
		if me.power < r.minpow and now - r.t0 <= 20 then r.minpow = me.power end
		if r.attack and not r.started and now - r.t0 <= self.c.timing.exec_timeout + #r.a.steps * 6 then
			if me.stateNo ~= r.state0 and (me.moveType == "A" or math.abs(me.power - r.power0) > 20
				or (me.stateNo >= 200 and me.stateNo < 5000)) then
				r.started, r.new_state, r.start_t = true, me.stateNo, now
			end
		end
		if r.started and not r.ctrl_back_t and me.ctrl and now > r.start_t + 2 then r.ctrl_back_t = now end
	end
	if prev then
		local dealt = math.max(0, prev.oplife - op.life)
		local taken = math.max(0, prev.mylife - me.life)
		if me.moveHit > 0 and (prev.moveHit == 0 or me.moveHit < prev.moveHit) and newest_atk then
			local r = newest_atk
			r.hit = r.hit + 1
			r.hit_t = r.hit_t or (now - (r.start_t or r.t0))
			r.hit_dist = r.hit_dist or k.d
			r.opp_air = r.opp_air or op.stateType == "A"
			r.expires = now + self.c.timing.eval_window
			self.last_hit = true
			self:combo_hit(r, now)
		elseif me.moveGuarded > 0 and (prev.moveGuarded == 0 or me.moveGuarded < prev.moveGuarded) and newest_atk then
			newest_atk.guard = newest_atk.guard + 1
			newest_atk.expires = now + self.c.timing.eval_window
			self.last_blocked[newest_atk.id] = now
		end
		if dealt > 0 and newest_atk and me.moveContact > 0 then
			newest_atk.dealt = newest_atk.dealt + dealt / math.max(1, op.lifeMax)
			if self.combo then self.combo.dmg = (self.combo.dmg or 0) + dealt / math.max(1, op.lifeMax) end
		end
		if taken > 0 and newest_any then
			newest_any.taken = newest_any.taken + taken / math.max(1, me.lifeMax)
			if newest_any.attack and newest_any.hit == 0 then newest_any.punished = true end
			if self.opp_p and op.moveType == "A" then
				local rg = self.opp_p.range
				rg[op.stateNo] = ema(rg[op.stateNo], k.d, 0.3)
			end
		end
		-- opponent whiff tracking
		if op.moveType == "A" and prev.opmove ~= "A" then self.opp_atk = { sn = op.stateNo, contact = false, t = now } end
		if self.opp_atk then
			if op.moveContact > 0 or taken > 0 then self.opp_atk.contact = true end
			if op.moveType ~= "A" then
				if not self.opp_atk.contact then
					self.whiff_until = now + self.c.timing.whiff_punish_window
					if self.opp_p then
						local w = self.opp_p.whiff[self.opp_atk.sn] or 0
						self.opp_p.whiff[self.opp_atk.sn] = w + 1
					end
				end
				self.opp_atk = nil
			elseif not self.opp_atk.contact and self.opp_p then
				local rg = self.opp_p.range[self.opp_atk.sn]
				if rg and k.d > rg + 20 then self.whiff_until = now + self.c.timing.whiff_punish_window end
			end
		end
	end
	self.prev = { oplife = op.life, mylife = me.life, moveHit = me.moveHit, moveGuarded = me.moveGuarded, opmove = op.moveType }
	-- finalize expired records
	local keep = {}
	for _, r in ipairs(self.open) do
		if now >= r.expires then
			self:finalize(r, o)
		else keep[#keep + 1] = r end
	end
	self.open = keep
	self:combo_tick(now, op)
end

-- ---------------------------------------------------------- combo book / hints / standoff / imitation
function B:combo_hit(r, now)
	if self.c.combos.enabled ~= 1 or (r.observed and not (r.known and self:obs_learns())) then return end
	local cb = self.combo
	if not cb or now - cb.last_t > 50 then cb = { seq = {}, hits = 0, last_t = now, dmg = 0 } self.combo = cb end
	cb.hits, cb.last_t = cb.hits + 1, now
	if not r.in_combo then
		r.in_combo = true
		if #cb.seq >= 1 then r.combo_prev = cb.seq[#cb.seq] end
		if #cb.seq < self.c.combos.max_seq then cb.seq[#cb.seq + 1] = r.id end
	end
end

function B:combo_tick(now, op)
	local cb = self.combo
	if cb and (now - cb.last_t > 50 or (op.moveType ~= "H" and now - cb.last_t > 20)) then self:combo_commit() end
end

function B:combo_commit()
	local cb = self.combo
	self.combo = nil
	if not cb or not self:learning_on() or (self.observer and not self:obs_learns()) then return end
	local CB = self.c.combos
	if cb.hits >= CB.min_hits and #cb.seq >= 2 then
		local key = U.concat(cb.seq, ">")
		local r = self.p.routes[key]
		if not r then r = { hits = 0, seen = 0, dmg = 0 } self.p.routes[key] = r end
		r.hits, r.seen, r.dmg = math.max(r.hits, cb.hits), r.seen + 1, ema(r.dmg, cb.dmg or 0, 0.3)
		self.dirty = true
	end
end

function B:update_pair(prev, id, r, dmg)
	if not self:learning_on() or self.c.combos.enabled ~= 1 then return end
	local row = self.p.pairs[prev]
	if not row then row = {} self.p.pairs[prev] = row end
	local e = row[id]
	if not e then e = { q = 0, n = 0, dmg = 0 } row[id] = e end
	e.q = e.q + math.max(0.06, self.c.learning.learning_rate / math.sqrt(1 + e.n * 0.25)) * (r - e.q)
	e.n, e.dmg = e.n + 1, ema(e.dmg, dmg or 0, 0.2)
	self.dirty = true
end

local function hint_shape(h, v)
	v = math.max(0, v or 0)
	local cap = h.cap
	local x = cap and math.min(v, cap) or v
	if cap and cap > 0 then
		if h.curve == "diminish" then x = cap * (1 - (1 - x / cap) ^ 2)
		elseif h.curve == "accelerate" then x = cap * (x / cap) ^ 2 end
	end
	return (h.weight or 1) * x
end

function B:hint_vals(me)
	if #self.hints == 0 or not me.vars then return nil end
	local t = {}
	for i, h in ipairs(self.hints) do t[i] = me.vars[h.kind .. h.idx] or 0 end
	return t
end

function B:hint_delta(v0, v1)
	if not v0 or not v1 then return 0 end
	local d = 0
	for i, h in ipairs(self.hints) do
		local a, b = v0[i] or 0, v1[i] or 0
		d = d + hint_shape(h, b) - hint_shape(h, a)
		if h.threshold and a < h.threshold and b >= h.threshold then d = d + (h.bonus or 0) end
	end
	return d
end

-- A standoff = no real damage for a while. Blocked attacks, whiffs and small chip do not count as progress
-- (a fight where everything is blocked is still a standoff). Start pushing, then forbid waiting.
-- The round timer adds urgency of its own, so rounds end in KOs rather than time-outs.
function B:track_stalemate(o)
	local SC = self.c.stalemate
	self.urgency = 0
	if SC.enabled ~= 1 then self.stall, self.stall_level, self.escape = 0, 0, false return end
	local me, op = o.me, o.opp
	local lm, lo = me.life / math.max(1, me.lifeMax), op.life / math.max(1, op.lifeMax)
	local pr = self.prog
	if not pr or lm > pr.me + 0.02 or lo > pr.op + 0.02 then -- first tick, new round, or life regained
		pr = { me = lm, op = lo }
		self.prog, self.stall = pr, 0
	end
	if (pr.me - lm) + (pr.op - lo) >= SC.progress_damage then
		pr.me, pr.op, self.stall = lm, lo, 0
	else
		self.stall = self.stall + 1
	end
	local push = self:push_now()
	local start = SC.seconds * 60 * (1 - 0.5 * push)
	local esc = SC.escape_seconds * 60 * (1 - 0.5 * push)
	local lv = (self.stall > start) and U.clamp((self.stall - start) / math.max(1, esc - start), 0.15, 1) or 0
	local u = 0
	local tl = o.timeLeft
	if type(tl) == "number" and tl >= 0 and SC.timer_urgency_seconds > 0 then
		u = U.clamp(1 - tl / (SC.timer_urgency_seconds * 60), 0, 1) * SC.timer_urgency_strength
		if SC.leader_plays_safe == 1 and lm > lo + 0.1 then u = 0 end
	end
	self.urgency = u
	self.stall_level = math.max(lv, math.min(1, u))
	self.escape = self.stall >= esc or u >= 0.6
end

-- Outcome of each of our attacks ("h" hit, "b" blocked, "w" whiff): recent ones decide whether the opponent is a turtle.
function B:note_guard(out)
	local g = self.guardlog
	g[#g + 1] = out
	while #g > self.c.guard.turtle_window do table.remove(g, 1) end
	local o = self.opp_p
	if o and out ~= "w" and self:learning_on() then
		o.gb = ema(o.gb, out == "b" and 1 or 0, 0.1)
		o.gn = math.min(999, (o.gn or 0) + 1)
	end
end

-- 0..1: how much the opponent is just blocking everything (behaviour, earlier matches, or Ikemen's Auto Guard).
function B:track_turtle(o, k)
	local G = self.c.guard
	local h, b = 0, 0
	for _, x in ipairs(self.guardlog) do if x == "h" then h = h + 1 elseif x == "b" then b = b + 1 end end
	local tl = 0
	if h + b >= 3 then
		local r = b / (h + b)
		if r >= G.turtle_block_ratio then tl = U.clamp(0.5 + 0.5 * (r - G.turtle_block_ratio) / math.max(0.05, 1 - G.turtle_block_ratio), 0, 1) end
	end
	local op = self.opp_p
	if op and (op.gn or 0) >= 8 and (op.gb or 0) >= G.turtle_block_ratio then tl = math.max(tl, 0.5) end
	local ag = onoff(G.autoguard)
	if ag == "on" or (ag == "auto" and (o.opp.autoguard == true or o.autoguard == true)) then tl = math.max(tl, 0.6) end
	if self.stall_level > 0.5 and b > h then tl = math.max(tl, 0.4) end
	self.turtle = tl
	if tl > 0 and (not self.reach_t or o.t - self.reach_t > 120) then
		self.reach_t = o.t
		local best
		for _, a in ipairs(self.actions) do
			local m = a.cat == "throw" and self.p.macros[a.id]
			if m and not m.dead and m.tr and (m.trn or 0) >= 2 then
				local r = m.tr + 6
				if not best or r > best then best = r end
			end
		end
		self.throw_reach = best and U.clamp(best, 8, self.c.positioning.close_dist) or nil
	end
	if self.prev_oc == 6 and k.oc ~= 6 then self.op_guard_end = o.t end
	self.prev_oc = k.oc
end

-- Reverse map  stateNo -> macro id  from what this character has already shown us (used by the observer).
-- Every state the scan found for a move counts too: one input can lead to several states (Giant Chicken's x is a
-- punch from afar and a throw up close; a version per stance or per var), and the built-in AI uses all of them.
function B:state_map()
	if self.sti then return self.sti end
	local t = {}
	for id, m in pairs(self.p.macros) do
		if m.state and not m.dead and not id:find("^air_") then
			local cur = t[m.state]
			if not cur or #id < #cur then t[m.state] = id end
		end
	end
	for st, id in pairs(self.scan_states or {}) do
		local m = self.p.macros[id]
		if not t[st] and self.byid[id] and not (m and m.dead) then t[st] = id end
	end
	self.sti = t
	return t
end

-- ---------------------------------------------------------- inputs a move waits for (scan "f" lines)
-- Some moves stop and wait for another button (a follow-up hit, a "press now" prompt, a rekka's next part). Once the
-- character is in such a state, the AI gives that input straight away and keeps tapping a lone button for up to a second,
-- because the moment the move starts reading it is not known.
function B:followup(o, k)
	local me = o.me
	local row = self.followups and self.followups[me.stateNo]
	-- (a prompt state need not be an attack state: Retro Suika's card choice is movetype I with no control)
	if not row or (me.ctrl and me.moveType ~= "A") or me.moveType == "H" then
		self.fu = nil
		return nil
	end
	local fu = self.fu
	if not fu or fu.sno ~= me.stateNo then
		if self.rng() >= (self.c.combos.followup_chance or 0.85) then
			self.fu = { sno = me.stateNo, skip = true }
			return nil
		end
		local first = 1 + math.floor(self.rng() * #row)
		local pick = row[first]
		fu = { sno = me.stateNo, t0 = o.t, raw = pick.raw, i = 1, left = 0, row = row, k = first }
		fu.tap = (#pick.raw == 1)
		self.fu = fu
	end
	if fu.skip then return nil end
	local t = o.t - fu.t0
	if fu.tap then
		if t > 70 then return nil end
		-- the chosen button may not be allowed right now (not enough power, wrong moment): every 12 frames without
		-- leaving the state, try the next option
		local k = fu.k + math.floor(t / 12)
		local opt = fu.row[(k - 1) % #fu.row + 1]
		if #opt.raw ~= 1 then opt = fu.row[fu.k] end
		return (t % 4 < 2) and opt.raw[1][1] or 0
	end
	-- a motion: play it once, step by step (each step held 2 frames, buttons 3)
	local st = fu.raw[fu.i]
	if not st then return nil end
	fu.left = fu.left + 1
	local bits = st[1]
	local hold = (st[2] == "b") and 3 or 2
	if fu.left >= hold then fu.i, fu.left = fu.i + 1, 0 end
	return bits
end

-- ---------------------------------------------------------- hub states (modes that read their own inputs)
-- A hub is a state that reads the character's inputs itself (the scan marks the moves read there). Ms. Marvel's
-- Binary mode is one: she flies in state 3310 without control, steered by the held directions, and x/y/z/a/b/c start
-- her Binary attacks, which come back to 3310. Without control the AI used to wait for control that never came (and
-- the prompt answers threw an attack now and then) until the mode ran out. In a hub without control the AI now picks
-- among the hub's moves like it does in neutral, and between them flies/steps toward the opponent.
function B:hub_step(o, k)
	local me = o.me
	if not self.hubs or not self.hubs[me.stateNo] or me.ctrl or me.moveType == "H" then
		self.hub_in = nil
		return nil
	end
	if not self.hub_in then
		self.hub_in = o.t
		self.exec = nil
	end
	if self.exec then
		local b = self:run_exec()
		if self.exec or b ~= 0 then return b end
	end
	local d, dy = o.dist or k.d or 0, o.disty or 0
	local reach = tonumber(self.hubs[me.stateNo]) or 80
	if o.t >= self.next_t and k.st > 0 and d <= reach + 25 and dy > -60 and dy < 90 then
		local a = self:choose(o, k, "hub")
		if not (a and a.hub) then
			self.hub_relax = true
			a = self:choose(o, k, "hub")
			self.hub_relax = nil
		end
		if a and a.hub then
			self:begin(a, o, k)
			self.next_t = o.t + math.max(1, math.floor(self.c.timing.decision_interval / self.skill))
			local b = self:run_exec()
			if b ~= 0 then return b end
		end
	end
	-- steer: close in, keep the opponent a little below (the reach of most flying attacks); the bits mean nothing to a
	-- hub that does not read held directions
	local bits = 0
	if d > 45 then bits = BIT.F elseif d < 0 then bits = BIT.B end
	if dy < 0 then bits = bits + BIT.U elseif dy > 35 then bits = bits + BIT.D end
	return bits   -- 0 too: nothing else (prompt answers, blocking) runs in a hub
end

-- ---------------------------------------------------------- combo breakers / bursts while being hit
-- Systems such as VPFG's Combo Breaker or OHMSBY-style bursts let a character escape a combo by pressing or holding a
-- button while being hit. The AI tries it once a combo has gone on for Breaker.min_hits hits, and learns per character
-- whether it ever works (a jump straight from being hit into an attack state counts as a break).
-- Button mashing (v4.1.3/v4.1.4). The AI presses a, b, c, x, y, z one at a time, releasing between presses,
-- Prompts.mash presses a second, when:
--  * held in someone else's grab: getting hit, but not in a common get-hit or guard state (the grabber's own states).
--    Kirbey's Godzilla and his other kaiju hold their opponent until it has pressed 30 buttons;
--  * dizzy (Ikemen's dizzy and VPFG's: each press shortens it);
--  * in a VPFG 3.0 clash (map _vnix_clash: the first attack button after it starts wins) or its Fury Rush mini-game
--    (state 3021500: the side that pressed more wins).
-- VPFG reads these as a person's buttons: the Adaptive AI's characters read as human players there (AILevel 0), so
-- VPFG's own CPU presses never happen for them. VPFG's Safe Fall (y + b while falling, 5050) is pressed the same way.
function B:mash(o)
	local rate = tonumber(self.c.prompts and self.c.prompts.mash) or 0
	local me = o.me
	if rate <= 0 then self.mash_n = nil return nil end
	local vx = self.vpx or {}
	local sn = me.stateNo or 0
	if (vx.safefall or 0) ~= 0 and sn == 5050 and me.moveType == "H" then
		self.mash_n = nil
		return (o.t % 2 == 0) and (BIT.y + BIT.b) or 0
	end
	local game = sn == 3021500 or (vx.clash or 0) ~= 0
	if me.ctrl and not game then self.mash_n = nil return nil end
	local held = me.moveType == "H" and me.stateType ~= "L" and not (sn >= 5000 and sn <= 5999)
		and not (sn >= 120 and sn <= 159)
	if not (held or game or me.dizzy) then self.mash_n = nil return nil end
	-- each spell of mashing at its own pace (85-115% of Prompts.mash, a little faster with more skill): two AIs in a
	-- Fury Rush no longer press exactly as often as each other (both reached 57 presses, a draw every time)
	if not self.mash_n then
		self.mash_rate = rate * (0.85 + 0.3 * self.rng()) * (0.9 + 0.1 * math.min(2, self.skill or 1))
	end
	self.mash_t0 = self.mash_n and self.mash_t0 or o.t
	self.mash_n = self.mash_n or 0
	-- press number k is due at frame k * 60 / rate (never two frames running: each press needs a release)
	local due = math.floor((o.t - self.mash_t0) * math.min(30, self.mash_rate or rate) / 60) + 1
	if due <= self.mash_n or self.mash_last == o.t - 1 then return 0 end
	self.mash_last = o.t
	self.mash_n = self.mash_n + 1
	local order = "abcxyz"
	local i = (self.mash_n - 1) % #order + 1
	return BIT[order:sub(i, i)]
end

function B:breaker(o)
	local BC = self.c.breaker
	local me = o.me
	if not BC or tostring(BC.mode) == "off" or tostring(BC.mode) == "0" then return 0 end -- the cfg reader turns "off" into 0
	local hp = me.life
	local h = self.brk_h
	if not h or o.t - h.t > 40 then h = { n = 0, t = o.t, life = hp } self.brk_h = h end
	if hp < h.life then h.n, h.life = h.n + 1, hp end
	h.t = o.t
	local b = self.brk
	if b then
		-- hold while the combo goes on (VPFG reads a held button), up to hold_frames (0 = as long as it lasts)
		local hf = BC.hold_frames or 0
		if hf <= 0 or o.t - b.t0 < hf then return b.bits end
		return 0
	end
	if h.n < (BC.min_hits or 3) or h.tried then return 0 end
	h.tried = true
	local n, ok = self.p.brk_n or 0, self.p.brk_ok or 0
	local chance = BC.chance or 0.8
	if n >= 10 and ok == 0 then chance = 0.1                    -- never worked for this character: rarely retry
	elseif ok > 0 then chance = math.max(chance, 0.95) end      -- it works: use it nearly every time
	if self.rng() >= chance then return 0 end
	local bits = 0
	for ch in tostring(BC.buttons or "x"):gmatch("[abcxyzs]") do bits = U.bor(bits, BIT[ch]) end
	self.brk = { t0 = o.t, bits = bits }
	self.p.brk_n = n + 1
	self.dirty = true
	return bits
end

function B:breaker_done(o)
	local b = self.brk
	self.brk = nil
	if not b then return end
	-- out of the hit state straight into an attack (or a custom state) right after pressing = the break worked
	local me = o.me
	if (me.moveType == "A" or (me.stateNo >= 1000 and (me.stateNo < 5000 or me.stateNo > 5300))) then
		self.p.brk_ok = (self.p.brk_ok or 0) + 1
	end
end

-- ---------------------------------------------------------- teaching by example (teach.lua)
local function teach_mode(self)
	local m = tostring(self.c.teach and self.c.teach.mode or "off")
	return (m == "auto" or m == "record"), (m == "auto" or m == "use")
end

function B:teach_count() return #self.p._ts.list end

-- 0..1: how much taught material there is (full at twice Teach.min_cases demonstrations); 0 when not in use
function B:teach_ramp()
	local _, use = teach_mode(self)
	local need = self.c.teach.min_cases or 30
	local n = self.p._ts.total or 0
	if not use or n < need then return 0 end
	return math.min(1, n / (2 * need))
end

function B:teach_store(f, id, t)
	if not self.byid[id] then return end
	local c = TEACH.add(self.p._ts, f, id, self.c.teach.max_cases or 1000, self.rng)
	self.teach_new = (self.teach_new or 0) + 1
	self.p.teach = self.p._ts.list
	self.t_last = { id = id, t = t }
	self.dirty = true
	-- what came of it: damage dealt minus damage taken over the next second
	self.t_out = { c = c, t = t, ol = self.t_ol, ml = self.t_ml }
	return c
end

-- called every frame while a human plays this character
function B:teach_record(o)
	local me, op, now = o.me, o.opp, o.t
	local sn, pv = me.stateNo, self.obs_prev
	local f0 = self.t_prevf
	self.t_prevf = TEACH.features(o, self.t_last, now)
	-- outcome of the last stored case (one second window)
	local to = self.t_out
	if to and now - to.t >= 60 then
		if to.ol and to.ml then
			local r = 8 * (to.ol - op.life / math.max(1, op.lifeMax)) - 6 * (to.ml - me.life / math.max(1, me.lifeMax))
			to.c.v = (to.c.v or 0) + 0.3 * (math.max(-1, math.min(1, r / 3)) - (to.c.v or 0))
		end
		self.t_out = nil
	end
	self.t_ol, self.t_ml = op.life / math.max(1, op.lifeMax), me.life / math.max(1, me.lifeMax)
	-- a movement whose direction is known only a few frames in (walk, jump)
	local pd = self.t_pend
	if pd and now - pd.t >= pd.wait then
		local dx = ((me.posX or 0) - pd.x) * (me.facing or 1)
		local id = pd.kind == "jump" and (dx > 3 and "jump_f" or dx < -3 and "jump_b" or "jump_n")
			or (dx > 1 and "walk_f" or dx < -1 and "walk_b" or nil)
		if id then self:teach_store(pd.f, id, pd.t) end
		self.t_pend = nil
	end
	if not (pv and f0) then return end
	local id
	if sn ~= pv.sn then
		self.t_idle = 0
		if me.moveType == "A" and me.stateType ~= "L" then
			id = self:state_map()[sn]
			if not id and pv.mt ~= "A" then self.t_last = { id = "obs_" .. sn, t = now } end -- an attack we cannot reproduce
		elseif sn == 20 then self.t_pend = { kind = "walk", f = f0, t = now, wait = 4, x = me.posX or 0 }
		elseif sn == 40 then self.t_pend = { kind = "jump", f = f0, t = now, wait = 8, x = me.posX or 0 }
		elseif sn == 100 then id = "dash_f"
		elseif sn == 105 then id = "dash_b" end
	elseif me.ctrl and sn == 0 and op.moveType ~= "H" then
		-- standing still on purpose (a third of a second with control and nothing pressed) is a choice too
		self.t_idle = (self.t_idle or 0) + 1
		if self.t_idle == 20 then id = "wait" f0 = self.t_idlef or f0 end
		if self.t_idle == 1 then self.t_idlef = f0 end
	else self.t_idle = 0 end
	if id then self:teach_store(f0, id, now) end
end

-- AI side: the closest stored example, if one fits well enough and is a legal action now
function B:teach_pick(o, k, mode, cands)
	local TC = self.c.teach
	local ramp = self:teach_ramp()
	-- not scaled by skill or balance handicap: copying the player is what was asked for
	if ramp <= 0 or self.rng() >= (TC.weight or 0.75) * ramp then return nil end
	local allowed = {}
	for _, a in ipairs(cands) do allowed[a.id] = a end
	local f = TEACH.features(o, self.tpv, o.t)
	local c = TEACH.pick(self.p._ts, f, allowed, TC.min_similarity or 0.78, o.t, self.rng)
	if not c then return nil end
	if (c.v or 0) < 0 and self.rng() < -c.v then return nil end -- this example keeps failing for the AI: think for itself
	c.lt = o.t
	self.teach_case = c
	self.teach_n = (self.teach_n or 0) + 1
	return allowed[c.id]
end

-- Human-controlled character: watch its moves and learn from them (imitation).
function B:tick_observer(o)
	if o.roundState ~= 2 then
		if #self.open > 0 or self.prev then self:reset_round() end
		return
	end
	local me = o.me
	self.now = o.t
	local k = self:context(o)
	self:observe(o, k)
	if teach_mode(self) and self:learning_on() then self:teach_record(o) end
	local pv = self.obs_prev
	-- a new attack: from a neutral state, or cancelled into from another attack (built-in AIs combo almost everything;
	-- a cancel counts only into a state that starts a known move, so the later parts of one move are not new attacks)
	local chain = pv and pv.mt == "A" and me.stateNo ~= pv.sn and self:state_map()[me.stateNo] ~= nil
		and self:state_map()[me.stateNo] ~= self:state_map()[pv.sn]
	if pv and me.stateNo ~= pv.sn and me.moveType == "A" and (pv.mt ~= "A" or chain) and me.stateType ~= "L" then
		local id = self:state_map()[me.stateNo]
		local a = id and self.byid[id]
		local known = a ~= nil
		if not a then a = { id = "obs_" .. me.stateNo, cat = "normal", steps = {}, stance = {} } end
		self.open[#self.open + 1] = {
			a = a, id = a.id, k = k, t0 = o.t, state0 = pv.sn, ctrl0 = true, life0 = me.life, power0 = me.power, minpow = me.power,
			sp0 = spacing(self, k.d), oback0 = o.opp.backEdge, mback0 = me.backEdge, attack = true, started = true,
			new_state = me.stateNo, start_t = o.t, hit = 0, guard = 0, dealt = 0, taken = 0, observed = true, known = known,
			expires = o.t + self.c.timing.eval_window + 6, opp_air = false, hv0 = self:hint_vals(me),
		}
	end
	self.obs_prev = { sn = me.stateNo, mt = me.moveType }
end

-- ---------------------------------------------------------- defense
function B:defend(o, k)
	local me, op, D = o.me, o.opp, self.c.defense
	local now = o.t
	local threat = op.moveType == "A" and (me.inGuardDist or k.d < self.c.positioning.close_dist * 1.2)
	if threat and not self.threat then
		self.threat_t0 = now
		self.threat_contact = false
		self.block_ok = self.rng() < D.block_skill * self.skill
		self.evade_try = self.evades and #self.evades > 0 and self.rng() < (D.evade_chance or 0) * math.min(1, self.skill)
	end
	if threat and (me.moveType == "H" or (me.stateNo >= 120 and me.stateNo <= 159)) then self.threat_contact = true end
	if threat and self.block_ok and not self.threat_contact and now - (self.threat_t0 or now) > self.c.guard.max_block_frames then
		self.block_ok = false -- a shield, stance or long taunt that never reaches us: stop turtling and act
	end
	self.threat = threat
	if threat then self.block_until = now + D.block_hold_extra end
	local grounded = me.stateType == "S" or me.stateType == "C"
	if self.block_ok and grounded and me.moveType ~= "H" and (me.ctrl or not self.exec)
		and now >= (self.threat_t0 or 0) + math.floor(self.c.timing.reaction_frames / self.skill)
		and now <= self.block_until and me.moveType ~= "A" then
		local bits = BIT.B
		local gf = op.guardflag or ""
		local low = gf:find("L", 1, true) and not (gf:find("H", 1, true) or gf:find("M", 1, true))
		if D.crouch_block_logic == 1 then
			if low then bits = bits + BIT.D
			elseif not gf:find("L", 1, true) and not gf:find("M", 1, true) and gf ~= "" then -- high only: stand
			elseif gf == "" and op.stateType == "C" then bits = bits + BIT.D end
		end
		return bits
	end
	return nil
end

-- ---------------------------------------------------------- main tick
-- o = { t, roundState, dist, me = {...}, opp = {...} }  ->  bits, recover
-- every frame: the decision (tick_core), then charge bookkeeping and the self-damage watch
-- ---------------------------------------------------------- utility moves (reload, recharge, transform)
function B:var(o, n)
	local vs = o.me.vars
	return vs and vs["var" .. n] or nil
end

function B:gates_ok(rq, o)
	for _, g in ipairs(rq) do
		local v = self:var(o, g[1])
		if v ~= nil and not SC.gate_ok(g, v) then return false end
	end
	return true
end

-- A reload / recharge when the resource runs low, a transformation when the meter is there; only when it is safe:
-- the opponent far enough away, knocked down or unable to act. Not part of the attack learning (they never hit).
function B:pick_util(o, k)
	local UC = self.c.utility
	if not self.utils or #self.utils == 0 or not UC then return nil end
	if UC.mode == "off" or UC.mode == 0 then return nil end
	if o.t < (self.util_next or 0) then return nil end
	self.util_next = o.t + 20
	local op = o.opp
	local safe = op.moveType ~= "A" and (math.abs(o.dist) >= (UC.safe_distance or 130) or op.stateType == "L"
		or (op.moveType == "H" and not op.ctrl))
	if not safe then return nil end
	local best, bp = nil, 0
	for _, a in ipairs(self.utils) do
		local lu = self.last_use[a.id]
		local gap = a.ut == "mode" and 600 or 90
		if a.stance[k.st] and not (lu and o.t - lu < gap) and o.me.power >= (a.cost or 0) and not self.util_dead[a.id]
				and (not a.rq or self:gates_ok(a.rq, o)) then
			local p = 0
			if a.ut == "refill" then
				local v = self:var(o, a.uv)
				local full = math.max(1, a.ux or 1)
				if v ~= nil and v < full then
					if v <= 0 then p = 3 elseif v < full * (UC.refill_below or 0.4) then p = 2 end
				end
			elseif a.ut == "mode" then
				local v = a.uv and a.uv >= 0 and self:var(o, a.uv) or nil
				if not (v ~= nil and v == a.ux) and self.rng() < (UC.mode_chance or 0.5) then p = 1 end
			end
			if p > bp then best, bp = a, p end
		end
	end
	return best
end

-- a utility move that never comes out (wrong guess, the character refuses it) is given up after a few tries
function B:util_check(o)
	local u = self.util_wait
	if not u then return end
	local me = o.me
	if me.stateNo ~= u.state0 or math.abs(me.power - u.power0) > 50 then
		self.util_wait, self.util_fail[u.id] = nil, 0
	elseif o.t - u.t0 > 30 + 6 * u.n then
		self.util_wait = nil
		self.util_fail[u.id] = (self.util_fail[u.id] or 0) + 1
		if self.util_fail[u.id] >= 4 then self.util_dead[u.id] = true end
	end
end

-- ---------------------------------------------------------- tag teams
-- Situations where bringing in a benched partner may pay off. Each has two choices, act or hold, whose value is learned
-- per character from what followed (damage dealt minus damage taken over the next seconds, KOs counted).
--   low / hurt / open   switch out (Ikemen GO's tag.zss, buttons w / d)
--   cancel              switch in the middle of a combo that hits; the partner comes in attacking (1/2 bar)
--   dhc                 hyper cancel: switch out of a super that hits; the partner comes in with a super (1 bar)
-- Tag cancels and hyper cancels are the adaptive AI's own (data/adaptive_ai_tag.zss), on top of Ikemen's tag mode; the
-- ideas come from tag systems such as BurningSoul's addtag. (Assists were tried in v3.19.3 - bringing a partner in
-- with TagIn for one attack - and removed in v3.19.4: Ikemen's tag.zss took the called partner for the new leader and
-- could leave both sides with nobody on the field.)
-- A tag cancel starts neutral (a tie stays), so only exploration and what it learns make it switch out of combos.
local TAG_PRIOR = { low = 0.2, hurt = 0.08, open = 0.05, cancel = 0, dhc = 0.1, counter = 0.1, assist = 0.05 }

local function tag_off(c)
	return not c or c.mode == "off" or c.mode == 0
end

local function on(v) return not (v == "off" or v == 0 or v == false) end

-- the partner that is out next by each button. Ikemen's tag.zss: w (TagShiftFwd) = next member, d = previous.
local function tag_bit(order, me_pn, to_pn)
	local n, mi, ti = #order, nil, nil
	for i, q in ipairs(order) do
		if q == me_pn then mi = i end
		if q == to_pn then ti = i end
	end
	if not mi or not ti or n < 3 then return BIT.w end
	local fwd, back = (ti - mi) % n, (mi - ti) % n
	return fwd <= back and BIT.w or BIT.d
end

function B:tag_best_mate(o, any)
	local best, br = nil, -1
	for _, m in ipairs(o.team.mates) do
		if (m.standby or any) and m.alive and m.life > 0 then
			local pr = m.life / math.max(1, m.lifeMax)
			if pr > br then best, br = m, pr end
		end
	end
	return best, br
end

function B:gates_ok_or_nil(a, o)
	return not a.rq or self:gates_ok(a.rq, o)
end

-- neutral situations (control, on the ground): switch out
function B:tag_situation(o)
	local T, TC = o.team, self.c.tag
	-- no partner on Ikemen's tag bench: a character with a tag system of its own (Simul) calls its partner in with it
	local own = T and T.waiting == 0 and self.pt_tag and self:gates_ok_or_nil(self.pt_tag, o)
	if not T or (T.waiting == 0 and not own) or tag_off(TC) then return nil end
	local me = o.me
	local r = me.life / math.max(1, me.lifeMax)
	local best, br = self:tag_best_mate(o, own)
	if not best then return nil end
	local red = type(me.redLife) == "number" and math.max(0, me.redLife - me.life) / math.max(1, me.lifeMax) or 0
	local op = o.opp
	if r < (TC.low_life or 0.3) and br >= r + 0.15 then return "low", best end
	if r < (TC.hurt_life or 0.6) and red >= 0.15 and br >= r + 0.1 then return "hurt", best end
	-- an opening is only worth a switch when the partner is fresher (switching at full life helps nobody)
	if on(TC.openings) and (op.dizzy or (op.stateType == "L" and op.moveType == "H")) and r < 0.9 and br >= r + 0.05 then
		return "open", best
	end
	return nil
end

-- during our own attack that hits: tag-cancel into the partner, or hyper-cancel a super
function B:tag_combo_situation(o)
	local T, TC = o.team, self.c.tag
	if not T or T.waiting == 0 or tag_off(TC) then return nil end   -- (not with a character's own tag system)
	local me, op = o.me, o.opp
	if me.moveType ~= "A" or me.moveHit <= 0 or op.moveType ~= "H" then return nil end
	-- Ikemen's tag.zss only lets a switch through on the ground (seen failing in the air in real matches)
	-- (by its height too: some characters stay stateType S during a jumping special). VPFG's tag switches anywhere.
	if not T.vp and (me.stateType == "A" or (me.posY or 0) < -1) then return nil end
	local best, br = self:tag_best_mate(o)
	if not best then return nil end
	local super = self.exec and self.exec.a and self.exec.a.cat == "super" or (me.stateNo >= 3000 and me.stateNo <= 3999)
	if super and (T.a4 or T.uno) then return nil end   -- add004 / Uno Tag switch-cancel normal moves and specials only
	if super then
		local r = me.life / math.max(1, me.lifeMax)
		if on(TC.hyper_cancels) and me.power >= 1000 and r <= (TC.cancel_life or 0.75) and br >= r + 0.1 then return "dhc", best end
		return nil
	end
	local r = me.life / math.max(1, me.lifeMax)
	-- worth it only for someone hurt, handing over to a fresher partner: tag cancels at full life were most of the
	-- switching seen in real tag matches, and what they gained was too small to tell from chance
	if r > (TC.cancel_life or 0.75) or br < r + 0.1 then return nil end
	if T.uno and not (self.uno_btn and self.uno_btn.tag ~= 0) then return nil end
	-- VPFG: an active switch out of a move is free (only its own short switch cooldown)
	if on(TC.tag_cancels) and (me.power >= 500 or T.vp) then return "cancel", best end
	return nil
end

-- VPFG and PotS's Active Tag only: being hit, a counter tag gets the partner in to break the combo. VPFG: its gauge
-- and a bar of power; PotS's Active Tag (v3.25.2): the team's tag gauge full, no power.
function B:tag_hit_situation(o)
	local T, TC = o.team, self.c.tag
	if not T or not T.vp or T.waiting == 0 or tag_off(TC) or not on(TC.vp_counter or 1) then return nil end
	local me = o.me
	if me.moveType ~= "H" then return nil end
	if T.vpa then
		if me.power < 1000 then return nil end
		if T.vp_gauge and T.vp_cost and T.vp_gauge < T.vp_cost then return nil end
	elseif not T.pots_ready then
		return nil
	end
	local r = me.life / math.max(1, me.lifeMax)
	local best, br = self:tag_best_mate(o)
	if not best or r > (TC.cancel_life or 0.75) or br < r + 0.1 then return nil end
	return "counter", best
end

-- VPFG and add004 only: call a partner in for one move (VPFG: forward + the tag button; add004: y + a, a "striker").
-- The partner goes back out by itself. Worth it or not is learned like the switches.
function B:tag_assist_situation(o)
	local T, TC = o.team, self.c.tag
	local uno = T and T.uno and self.uno_btn and self.uno_btn.assist ~= 0
	if not T or not ((T.vp and T.vpa) or T.a4 or uno) or T.waiting == 0 or tag_off(TC) or not on(TC.team_assists or 1) then return nil end
	local me, op = o.me, o.opp
	if uno and not T.a4 and not T.vp and me.power < 500 then return nil end   -- Uno Tag's assist takes half a bar
	if not me.ctrl or me.stateType == "A" or self.exec then return nil end
	local d = math.abs(o.dist or 0)
	-- the opponent reeling close by (the assist adds to the combo), or keeping away at mid range (it covers the approach)
	local s = (op.moveType == "H" and d < 160) or (op.moveType ~= "A" and d >= 110 and d <= 260)
	if not s then return nil end
	local best = self:tag_best_mate(o)
	if not best then return nil end
	return "assist", best
end

function B:tag_q(s)
	local p = self.p
	local qt = p["tg_" .. s .. "_t"] or TAG_PRIOR[s] or 0
	local qs = p["tg_" .. s .. "_s"] or 0
	return qt, qs, p["tg_" .. s .. "_tn"] or 0, p["tg_" .. s .. "_sn"] or 0
end

-- the buttons for a decision: the tag button toward the partner; a tag / hyper cancel adds a one-frame pulse that
-- makes adaptive_ai_tag.zss take the meter and give control for the switch
function B:tag_buttons(s, o, mate)
	local T = o.team
	local bit = tag_bit(T.order, o.me.pn, mate.pn)
	-- VPFG: its tag takes its own gauge / power; no pulse (adaptive_ai_tag.zss leaves VPFG teams alone too).
	-- Its tag buttons must be pressed without a direction held (forward + w / d is an assist call there).
	if T.vp then
		if s == "assist" then return bit, BIT.F, 0 end
		return bit, 0, 0
	end
	-- Uno Tag System (Simul): the character's own tag / assist commands
	if T.uno and self.uno_btn then
		if s == "assist" then return self.uno_btn.assist, 0, 0 end
		return self.uno_btn.tag, 0, 0
	end
	-- add004 (Simul): y + a with forward held switches (out of a move too, for half a bar: its "switch-cancel");
	-- y + a alone calls the partner in for a strike
	if T.a4 then
		if s == "assist" then return BIT.y + BIT.a, 0, 0 end
		return BIT.y + BIT.a, BIT.F, 0
	end
	if s == "cancel" then return bit, 0, BIT.tc end
	if s == "dhc" then return bit, 0, BIT.hc end
	return bit, 0, 0
end

-- decide; returns the bits to press this frame, or nil (the normal decision making goes on)
function B:tag_step(o, k)
	if not self.tag_pend then self.tag_dead, self.tag_fail, self.tag_ok, self.tag_pend = {}, {}, {}, {} end
	local me = o.me
	self.round_t0 = self.round_t0 or o.t
	local w = self.tag_want
	if w then
		if o.t > w.till or w.seen_out then
			self.tag_want = nil
			return nil
		end
		if me.moveType == "H" and w.s ~= "counter" then
			if w.kind ~= "switch" then self.tag_want = nil end
			return nil
		end
		-- something happened (the tag-out animation began, the move went on): stop - pressing again would ask the system
		-- for a second switch (out, and straight back in or on to the third member)
		-- (an assist call walks a step while forward is held before its press)
		if me.stateNo ~= w.state0 and not (w.assist and o.t - w.t0 < 4 and me.moveType ~= "A") then
			self.tag_want = nil
			return nil
		end
		if w.need_ctrl and not (me.ctrl and me.stateType ~= "A") then return 0 end
		-- one tap (2 frames), and one more 20 frames later in case the system was not ready yet (a tag / hyper cancel
		-- gets no second try: its meter is already spent)
		local dt = o.t - w.t0
		if w.pulse ~= 0 then return dt < 2 and w.bit or nil end
		-- an assist call: forward held first, the tag button once while it is held (VPFG's "/$F,w": a press of w
		-- with forward already down; w alone would be a switch). Once: a second press would call another partner.
		if w.route then self.route_t = o.t end
		if w.s == "assist" then
			if dt < 5 then return w.hold + ((dt >= 2 and dt < 4) and w.bit or 0) end
			return nil
		end
		return w.hold + ((dt < 2 or (dt >= 20 and dt < 22)) and w.bit or 0)
	end
	for _, r in ipairs(self.tag_pend) do
		if r.own and not r.tagged and me.stateNo == r.own then
			r.tagged = true
			self.tag_ok[r.s] = (self.tag_ok[r.s] or 0) + 1
			self.tag_fail[r.s] = 0
		end
	end
	if me.stateType == "L" or o.t < (self.tag_next or 0) then return nil end
	local s, mate
	if me.moveType == "H" then
		s, mate = self:tag_hit_situation(o)
	elseif me.moveType == "A" then
		s, mate = self:tag_combo_situation(o)
	elseif me.ctrl and me.stateType ~= "A" and not self.exec then
		s, mate = self:tag_situation(o)
		if not s and o.t >= (self.assist_next or 0) then
			s, mate = self:tag_assist_situation(o)
			if s then self.assist_next = o.t + 60 * (self.c.tag.assist_every or 4) end
		end
	end
	if not s or self.tag_dead[s] then return nil end
	if s == "assist" then return self:tag_assist_step(o, s, mate) end
	-- the whole team waits after any switch (the partner that just came in does not switch straight back out)
	local since = o.team.since_switch or 1e9
	local cool = 60 * (self.c.tag.cooldown or 12)
	-- low life may leave sooner (half the wait): better out than KO'd
	if since < ((s == "low" or s == "counter") and cool / 2 or cool) then return nil end
	if o.t - (self.round_t0 or o.t) < 300 then return nil end -- not in a round's first 5 s
	-- never right after the other side switched: two switches at once can leave both incoming partners waiting off
	-- screen for each other
	if (o.team.opp_since_switch or 1e9) < 120 then return nil end
	-- a combo situation comes up on every hit: once decided (either way), the next such decision waits 4 s
	self.tag_next = o.t + ((s == "cancel" or s == "dhc") and 240 or 90)
	local qt, qs = self:tag_q(s)
	local arm
	if self.rng() < (self.c.tag.explore or 0.08) then arm = self.rng() < 0.5 and "tag" or "stay"
	-- a tie stays, and so does a lead within the noise of a few rounds: switching has to have shown it pays
	else arm = qt > qs + 0.03 and "tag" or "stay" end
	local T = o.team
	if #self.tag_pend < 8 then
		self.tag_pend[#self.tag_pend + 1] = { s = s, arm = arm, t0 = o.t, life = T.life, opp_life = T.opp_life, ko = T.ko,
			opp_ko = T.opp_ko }
	end
	self.tag_last = { s = s, arm = arm, t = o.t }
	if arm ~= "tag" then return nil end
	if self.pt_tag and (T.waiting == 0 or (T.uno and not (self.uno_btn and self.uno_btn.tag ~= 0))) then
		-- the character's own tag move (Simul): done like a move; it worked when the character enters its state
		local r = self.tag_pend[#self.tag_pend]
		if r and r.t0 == o.t then r.own = self.pt_tag.state end
		self.tag_next = o.t + cool
		self:begin(self.pt_tag, o, k)
		return self:run_exec()
	end
	local bit, hold, pulse = self:tag_buttons(s, o, mate)
	self.exec = nil
	self.tag_next = o.t + cool
	-- after a tag / hyper cancel the partner comes in attacking / with a super (the engine passes this on)
	if s == "cancel" or s == "dhc" then self.tag_entry_req = s == "dhc" and "super" or "attack" end
	local route = T.a4 and T.a4_root and T.a4_root ~= o.me.pn or nil
	self.tag_want = { t0 = o.t, state0 = o.me.stateNo, till = o.t + 24, bit = bit, pulse = pulse,
		hold = hold, s = s, kind = "switch", need_ctrl = (s == "low" or s == "hurt" or s == "open"), route = route }
	if route then self.route_t = o.t end
	return hold + bit + pulse
end

-- an assist call (VPFG): learned like a switch (call / don't call), judged by what happens to both teams' life
function B:tag_assist_step(o, s, mate)
	if o.t - (self.round_t0 or o.t) < 300 then return nil end -- not in a round's first 5 s
	local qt, qs = self:tag_q(s)
	local arm
	if self.rng() < (self.c.tag.explore or 0.08) then arm = self.rng() < 0.5 and "tag" or "stay"
	else arm = qt > qs + 0.03 and "tag" or "stay" end
	local T = o.team
	if #self.tag_pend < 8 then
		self.tag_pend[#self.tag_pend + 1] = { s = s, arm = arm, t0 = o.t, life = T.life, opp_life = T.opp_life, ko = T.ko,
			opp_ko = T.opp_ko, assist = mate.pn }
	end
	self.tag_last = { s = s, arm = arm, t = o.t }
	if arm ~= "tag" then return nil end
	local bit, hold = self:tag_buttons(s, o, mate)
	self.exec = nil
	local route = T.a4 and T.a4_root and T.a4_root ~= o.me.pn or nil
	self.tag_want = { t0 = o.t, state0 = o.me.stateNo, till = o.t + 6, bit = bit, pulse = 0, hold = hold, s = s,
		kind = "assist", assist = true, route = route }
	if route then self.route_t = o.t end
	return hold
end

-- ---------------------------------------------------------- a choice in the intro (v3.25.3)
-- Characters such as Reiko Hikari let the player pick a style before the fight: up / down through the options, Start
-- to lock it in (scan meta pk=1). Ikemen's CPU gets a random one from its random buttons; the Adaptive AI pressed
-- nothing and always kept the first. Now each round it moves down 0-4 times and presses Start, and learns which
-- choice wins most (per character, all opponents together). Called by the engine while the intro runs (dt = frames
-- since it began).
local PICK_ARMS = 5
function B:picker_bits(dt, rno)
	if not self.picker or not dt then return nil end
	-- once per match, in its first round: the choice stays for the match (Reiko keeps her style, Link his objects),
	-- and every round of the match counts for it
	if (rno or 1) > 1 then return nil end
	local PC = self.c.prompts or {}
	if PC.intro_choice == "off" or PC.intro_choice == 0 then return nil end
	local p = self.p
	if dt == 0 or not self.pk_arm or (self.pk_t and dt < self.pk_t) then
		local best, bv = 0, -1
		local untried = {}
		for k = 0, PICK_ARMS - 1 do
			if (p["pk_n" .. k] or 0) == 0 then untried[#untried + 1] = k end
			local v = p["pk_q" .. k] or 0.5
			if v > bv then best, bv = k, v end
		end
		if #untried > 0 then best = untried[1]
		elseif self.rng() < (tonumber(PC.explore) or 0.2) then best = math.floor(self.rng() * PICK_ARMS) % PICK_ARMS end
		self.pk_arm, self.pk_pressed = best, nil
	end
	self.pk_t = dt
	local k, t0 = self.pk_arm, 20
	for i = 0, k - 1 do
		local at = t0 + i * 16
		if dt >= at and dt < at + 2 then return BIT.D end
	end
	local ts = t0 + k * 16 + 8
	if dt >= ts and dt < ts + 2 then
		self.pk_pressed = k
		return BIT.s
	end
	return nil
end

-- the partner that just came in through a tag cancel / hyper cancel opens with an attack / a super
function B:entry_step(o, k)
	local e = o.entry
	if not e or self.entry_used or not o.me.ctrl or self.exec then return nil end
	self.entry_used = true
	local best, bs = nil, -1e9
	for _, a in ipairs(self.actions) do
		local ok = (e == "super" and a.cat == "super") or (e == "attack" and ATTACK[a.cat])
		if ok and self:valid(a, o, k) then
			local m = self:macro(a.id)
			local sc = (m and m.dmg or 0) + (a.cat == "super" and 0.05 or 0) + 0.02 * self.rng()
			if sc > bs then best, bs = a, sc end
		end
	end
	if best then
		self:begin(best, o, k)
		return self:run_exec()
	end
	return nil
end

-- judge earlier decisions (called by the engine every frame while some wait, benched or not)
function B:tag_settle(t, v, rs)
	local keep = {}
	self.tag_fail, self.tag_ok, self.tag_dead = self.tag_fail or {}, self.tag_ok or {}, self.tag_dead or {}
	local judge = 60 * (self.c.tag and self.c.tag.judge_seconds or 5)
	local w = self.tag_want
	for _, r in ipairs(self.tag_pend or {}) do
		if r.arm == "tag" and not r.tagged then
			local happened = v.self_standby
			if r.assist then
				happened = false
				for _, m in ipairs(v.mates or {}) do
					if m.pn == r.assist and not m.benched then happened = true end
				end
			end
			if happened then
				r.tagged = true
				self.tag_ok[r.s] = (self.tag_ok[r.s] or 0) + 1
				self.tag_fail[r.s] = 0
				if w and w.t0 == r.t0 and not r.assist then w.seen_out = true end
			end
		end
		-- a switch after which nobody of the team is on the field: the tag system and the AI disagree about something
		if r.tagged and rs == 2 and (v.out or 1) == 0 then r.empty = (r.empty or 0) + 1 end
		if rs >= 3 or t - r.t0 >= judge then
			if r.empty and r.empty > 120 then
				self.tag_empty = (self.tag_empty or 0) + 1
				r.bad = true
				if self.tag_empty >= 2 then
					for _, k in ipairs({ "low", "hurt", "open", "cancel", "dhc", "counter" }) do self.tag_dead[k] = true end
				end
			end
			if r.arm == "tag" and not r.tagged then
				-- pressed, nothing came of it: no such thing here (not tag mode, no meter, the system said no)
				local f = self.tag_fail
				f[r.s] = (f[r.s] or 0) + 1
				if f[r.s] >= 4 and (self.tag_ok[r.s] or 0) == 0 then self.tag_dead[r.s] = true end
			end
			if (r.arm == "stay" or r.tagged) and self:learning_on() then
				local reward = ((r.opp_life - v.opp_life) - (r.life - v.life)) / 1000
					+ 0.3 * ((v.opp_ko - r.opp_ko) - (v.ko - r.ko))
				reward = math.max(-1, math.min(1, reward))
				if r.bad then reward = -1 end
				local key = "tg_" .. r.s .. "_" .. (r.arm == "tag" and "t" or "s")
				local n = self.p[key .. "n"] or 0
				local q = self.p[key] or (r.arm == "tag" and TAG_PRIOR[r.s] or 0)
				local a = math.max(0.15, 1 / (n + 1))
				self.p[key] = q + a * (reward - q)
				self.p[key .. "n"] = n + 1
				self.dirty = true
			end
		else
			keep[#keep + 1] = r
		end
	end
	self.tag_pend = keep
end

-- ---------------------------------------------------------- prompts (Riddler's riddles and the like)
-- Some characters put their opponent into a state of their own and wait for it to answer with buttons: Riddler's riddle
-- hyper cages the opponent and shows two answers, up / down moves the cursor and any attack button answers. A CPU that
-- just waits never answers, and the round runs out. So: no control, not being hit, not lying down, and the same state
-- for a while -> answer. Which way of answering works is learned per character from what follows (freed unharmed:
-- good; dizzied or hit: bad).
local PROMPT_OPTS = { "confirm", "up_confirm", "down_confirm", "mash" }
local PROMPT_INPUT = {
	confirm = function(dt) return dt < 2 and BIT.a or 0 end,
	up_confirm = function(dt) return (dt < 2 and BIT.U) or ((dt >= 8 and dt < 10) and BIT.a) or 0 end,
	down_confirm = function(dt) return (dt < 2 and BIT.D) or ((dt >= 8 and dt < 10) and BIT.a) or 0 end,
	mash = function(dt)                -- struggle-type prompts: alternate directions and buttons
		local ph = dt % 12
		return (ph < 2 and (BIT.B + BIT.a)) or ((ph >= 6 and ph < 8) and (BIT.F + BIT.x)) or 0
	end,
}

local function prompt_off(c)
	return not c or c.mode == "off" or c.mode == 0
end

function B:prompt_judge(o)
	local j = self.pr_judge
	if not j then return end
	local me = o.me
	if me.dizzy or me.stateNo == 5300 or me.moveType == "H" or me.life < j.life then j.bad = true end
	if o.t - j.t >= 45 or o.roundState ~= 2 then
		self.pr_judge = nil
		if self:learning_on() then
			local key = "pr_" .. j.opt
			local n = self.p[key .. "n"] or 0
			local q = self.p[key] or 0
			local a = math.max(0.2, 1 / (n + 1))
			self.p[key] = q + a * ((j.bad and -1 or 1) - q)
			self.p[key .. "n"] = n + 1
			self.dirty = true
		end
	end
end

function B:prompt_step(o)
	local PC, me = self.c.prompts, o.me
	self:prompt_judge(o)
	if prompt_off(PC) or o.roundState ~= 2 then self.pr_st, self.pr_try = nil, nil return nil end
	local stuck = not me.ctrl and me.moveType ~= "H" and me.stateType ~= "L" and me.moveType ~= "A"
	if not stuck or me.stateNo ~= self.pr_st then
		if self.pr_try then                       -- left the prompt state: judge what follows
			self.pr_judge = { opt = self.pr_try.opt, t = o.t, life = me.life }
		end
		self.pr_try, self.pr_last_try = nil, nil
		self.pr_st, self.pr_t0 = stuck and me.stateNo or nil, o.t
		return nil
	end
	if o.t - (self.pr_t0 or o.t) < (PC.wait_frames or 75) then return nil end
	local tr = self.pr_try
	if tr and o.t - tr.t > 45 then                -- no change: try another way
		tr = nil
	end
	if not tr then
		local best, bq = nil, -1e9
		if self.rng() < (PC.explore or 0.2) then
			best = PROMPT_OPTS[1 + math.floor(self.rng() * #PROMPT_OPTS) % #PROMPT_OPTS]
		else
			for i, opt in ipairs(PROMPT_OPTS) do
				local q = (self.p["pr_" .. opt] or 0) - 0.01 * i      -- unknown: the plain answer first
				if self.pr_last_try == opt then q = q - 0.5 end       -- just tried that and nothing happened
				if q > bq then best, bq = opt, q end
			end
		end
		tr = { opt = best, t = o.t }
		self.pr_try, self.pr_last_try = tr, best
		self.exec = nil
	end
	return PROMPT_INPUT[tr.opt](o.t - tr.t)
end

function B:tick(o)
	local bits, rec = self:tick_core(o)
	local me = o.me
	local b = bits or 0
	-- charge characters sit down-back when they would otherwise stand still, so their charge moves are ready
	if self.has_charge and b == 0 and me.ctrl and me.stateType ~= "A" and me.moveType == "I" and not self.exec
			and tostring(self.c.combos.charge_posture or "on") ~= "off" and tostring(self.c.combos.charge_posture) ~= "0" then
		b = 6
	end
	self.chg_b = (b % 8 >= 4) and (self.chg_b or 0) + 1 or 0
	self.chg_d = (b % 4 >= 2) and (self.chg_d or 0) + 1 or 0
	-- life lost in its own (non-common) state while the opponent is not attacking, shortly after starting a move:
	-- the move hurts its user (Rage Rock's self-damaging supers); remembered per move, fading with time
	local pl = self.sd_life
	self.sd_life = me.life
	if pl and me.life < pl and self.last_dec and self.last_use[self.last_dec] and o.t - self.last_use[self.last_dec] < 180
			and o.opp.moveType ~= "A" and (me.stateNo < 5000 or me.stateNo > 5999) and me.stateNo >= 200 then
		local m = self:macro(self.last_dec)
		m.sdl = math.min(1, (m.sdl or 0) + (pl - me.life) / math.max(1, me.lifeMax))
	end
	return b, rec
end

function B:tick_core(o)
	if o.roundState ~= 2 then
		self.round_t0 = nil
		if self.exec or #self.open > 0 or self.prev then self:reset_round() end
		return 0, false
	end
	local me = o.me
	self.now = o.t
	if self.tag_seen and o.t - self.tag_seen > 5 then self.tag_want = nil end   -- was on the bench since: the tag worked
	self.tag_seen = o.t
	local k = self:context(o)
	self:observe(o, k)
	self:model_sample(o, k)
	self:track_stalemate(o)
	self:track_turtle(o, k)
	-- attacks that start without being asked for = the character's own built-in AI at work (see NativeAI.mode)
	-- (with the character's AI level at 0 - NativeAI.silence, checked in Ikemen GO 1.0 - an attack the AI did not ask
	-- for is a buffered button from a combo breaker or a prompt, not the built-in AI)
	if me.moveType == "A" and self.prev_mt and self.prev_mt ~= "A" and me.stateType ~= "L" and (me.ailv == nil or me.ailv > 0) then
		if self.exec or (self.last_begin_t and o.t - self.last_begin_t <= 25) then self.own_n = self.own_n + 1 else
			self.native_n = self.native_n + 1
			self.native_st = self.native_st or {}
			self.native_st[me.stateNo] = (self.native_st[me.stateNo] or 0) + 1
		end
	end
	self.prev_mt = me.moveType
	self.op_down = (o.opp.stateType == "L" and o.opp.stateNo ~= 5120) and o.opp or nil
	-- a move that left the character in its win pose while the fight goes on: Game.com Chameleon's Babality and
	-- Friendship go to the win pose (state 180: untouchable, no control until the round is over) whether they killed or
	-- not - with an opponent that survived them, the round stood still (v3.25.4; adaptive_ai.zss lets the character
	-- out after a second). That move is never used again.
	if me.stateNo >= 180 and me.stateNo <= 189 and not me.ctrl then
		if not self.stuck_seen and self.last_begun and o.t - (self.last_begun_t or -1e9) <= 300 and self:learning_on() then
			local m = self:macro(self.last_begun.id)
			m.trap = 1
			self.dirty = true
		end
		self.stuck_seen = true
	else
		self.stuck_seen = nil
	end
	local dd = self:director(o)
	self.skill = self.skill_base * (dd and dd.skill_mult or 1)

	local recover = false
	if self.c.defense.auto_recovery == 1 and me.canRecover and me.moveType == "H" then
		if self.recover_roll == nil then self.recover_roll = self.rng() < self.c.defense.recovery_skill * self.skill end
		recover = self.recover_roll
	else self.recover_roll = nil end

	-- mashing first: a mini-game or a grab is no menu to answer (Prompts) nor a moment to tag out
	local mb = self:mash(o)
	if mb then
		if me.dizzy then self:prompt_step(o) end   -- a riddle answered wrong dizzies: Prompts still learns from it
		return mb, recover
	end
	if o.team then
		local tb = self:tag_step(o, k)
		if tb then return tb, recover end
	end
	local hb = self:hub_step(o, k)
	if hb then return hb, recover end
	local pb = self:prompt_step(o)
	if pb then return pb, recover end
	if me.moveType == "H" or me.stateType == "L" then
		self.exec = nil
		return self:breaker(o), recover
	end
	if self.brk then self:breaker_done(o) end

	local fb = self:followup(o, k)
	if fb then return fb, recover end
	local blk = self:defend(o, k)
	if blk and self.evade_try and me.ctrl and not self.exec then
		-- dodge / roll through the attack instead of blocking it (the learned value of each evasion decides which)
		self.evade_try = false
		local best, bs = nil, -1e9
		for _, a in ipairs(self.evades) do
			if self:valid(a, o, k, "evade") then
				local sc = (self:qvalue(a.id, k) or 0) + 0.3 * self.rng()
				if a.dir == 1 and k.d > 90 then sc = sc - 1 end      -- rolling forward from far away lands short
				if a.dir == -1 and k.corner == 1 then sc = sc - 1 end -- no room to roll back
				if sc > bs then best, bs = a, sc end
			end
		end
		if best then
			self:begin(best, o, k)
			return self:run_exec(), recover
		end
	end
	if blk then
		if self.exec and (self.exec.a.cat == "move" or self.exec.a.cat == "wait" or self.exec.a.cat == "jump") then self.exec = nil end
		if not self.exec then return blk, recover end
	end

	if self.exec then return self:run_exec(), recover end
	if o.entry then
		local eb = self:entry_step(o, k)
		if eb then return eb, recover end
	end
	self:util_check(o)
	if me.ctrl and o.t >= self.next_t and k.st > 0 and not self.util_wait then
		local u = self:pick_util(o, k)
		if u then
			self.util_wait = { id = u.id, t0 = o.t, state0 = me.stateNo, power0 = me.power, n = #u.steps }
			self:begin(u, o, k)
			self.next_t = o.t + math.max(1, math.floor(self.c.timing.decision_interval / self.skill))
			return self:run_exec(), recover
		end
	end

	local cancel = self.c.timing.combo_cancel == 1 and me.moveType == "A" and (me.moveHit > 0 or me.moveGuarded > 0) and self.cancel_ok ~= false
	if (me.ctrl or cancel) and o.t >= self.next_t and k.st > 0 then
		local a = self:choose(o, k, (not me.ctrl) and "cancel" or nil)
		if a then
			self:begin(a, o, k)
			self.next_t = o.t + math.max(1, math.floor(self.c.timing.decision_interval / self.skill))
			return self:run_exec(), recover
		end
	end
	return 0, recover
end

-- ---------------------------------------------------------- character scan
-- scan = result of scan.load(): the character's real commands, costs, reach and cancel routes (tools/aai_scan.py).
-- Moves that match a built-in input are confirmed (and get priors); unknown ones are added. With enough
-- information the blind input guesses are dropped, so nothing is wasted trying moves the character does not have.
local function common_gates(a, b)
	if not a or not b then return nil end
	local out = {}
	for _, g in ipairs(a) do
		for _, h in ipairs(b) do
			if g[1] == h[1] and g[2] == h[2] and g[3] == h[3] then out[#out + 1] = g break end
		end
	end
	return #out > 0 and out or nil
end

function B:set_scan(scan)
	local cfg = self.c.scan
	local info = { listed = 0, matched = 0, added = 0, pruned = 0, edges = 0, strict = false }
	self.scan_info, self.scan_edges = info, nil
	if not scan or cfg.use_scan ~= 1 or #scan.moves == 0 then return end
	local T, bar = self.c.timing, self.c.resources.bar_size
	local front = (scan.meta and scan.meta.front) or 16
	local sigs = {}
	for _, a in ipairs(self.actions) do
		if ATTACK[a.cat] then sigs[ML.signature(a.steps) .. ((a.stance[3] and not a.stance[1] and not a.stance[2]) and "A" or "G")] = a end
	end
	local nattack, nspecial = 0, 0
	self.followups = scan.followups
	-- system moves: dodges/rolls become defensive options; dashes/runs are already covered by dash_f / dash_b
	local moves = {}
	self.evades = {}
	self.utils, self.refill_of, self.util_fail, self.util_dead = {}, {}, {}, {}
	self.pt_tag = nil
	-- Uno Tag System: its tag and assist commands, when they are buttons pressed together (scan meta utt / uta)
	local mt = scan.meta or {}
	self.uno_btn = mt.ut == 1 and { tag = tonumber(mt.utt) or 0, assist = tonumber(mt.uta) or 0 } or nil
	self.picker = mt.pk == 1
	local watch = {}
	for _, mv in ipairs(scan.moves) do
		for _, g in ipairs(mv.rq or {}) do watch[g[1]] = true end
		if mv.uz then watch[mv.uz] = true end
		if mv.cat == "util" then
			local a = { id = mv.id, cat = "util", ut = mv.ut, uv = mv.uv, ux = mv.ux, cost = mv.cost or 0, rq = mv.rq,
				steps = SC.steps(mv.raw, T.motion_hold, T.button_hold), stance = {}, name = mv.cmd, scan = true }
			for k in pairs(mv.stanceset) do a.stance[k] = true end
			if a.uv and a.uv >= 0 then watch[a.uv] = true end
			if a.ut == "refill" and a.uv then self.refill_of[a.uv] = a end
			self.utils[#self.utils + 1] = a
			self.byid[a.id] = self.byid[a.id] or a
			info.listed = info.listed + 1
		elseif mv.cat == "partner" then
			-- the character's own tag system (Simul teams): its tag move is used only by the tag decisions; assists
			-- are left alone
			-- (the plainest one: no meter, usable standing - Uno Tag also has a delayed hyper and a desperation mode
			-- marked as team moves, v3.25.1)
			local function rank(m) return (m.cost or 0) * 10 + ((m.stanceset and m.stanceset[1]) and 0 or 5) end
			if mv.ptr == "tag" and (not self.pt_tag or rank(mv) < self.pt_tag.rank) then
				local a = { id = mv.id, cat = "partner", steps = SC.steps(mv.raw, T.motion_hold, T.button_hold), stance = {},
					name = mv.cmd, rq = mv.rq, state = mv.state, scan = true, rank = rank(mv) }
				for k2 in pairs(mv.stanceset) do a.stance[k2] = true end
				self.pt_tag = a
				self.byid[a.id] = a
			end
			info.listed = info.listed + 1
		elseif mv.cat == "evade" then
			if not self.byid[mv.id] then
				local a = { id = mv.id, cat = "evade", steps = SC.steps(mv.raw, T.motion_hold, T.button_hold), stance = {},
					name = mv.cmd, dir = tonumber(mv.dir) or 0, scan = true }
				for k in pairs(mv.stanceset) do a.stance[k] = true end
				a.rq = mv.rq
				self.actions[#self.actions + 1] = a
				self.byid[a.id] = a
				local m = self:macro(a.id)
				m.state = m.state or mv.state
				if mv.total and mv.total > 0 then m.dur = m.dur or mv.total end
			end
			self.evades[#self.evades + 1] = self.byid[mv.id]
			info.listed = info.listed + 1
		elseif mv.cat ~= "move" then
			moves[#moves + 1] = mv
		end
	end
	self.scan_states = {}
	self.hubs = nil
	self.watch_vars = {}
	for n in pairs(watch) do self.watch_vars[#self.watch_vars + 1] = n end
	table.sort(self.watch_vars)
	for _, mv in ipairs(moves) do
		local steps = SC.steps(mv.raw, T.motion_hold, T.button_hold)
		local key = ML.signature(steps) .. ((mv.stanceset[3] and not mv.stanceset[1] and not mv.stanceset[2]) and "A" or "G")
		if mv.hub then key = key .. "H" .. mv.hub end   -- a hub move is its own action, never merged with a normal one
		local a = sigs[key]
		if a then
			info.matched = info.matched + 1
		elseif not self.byid[mv.id] then
			a = { id = mv.id, cat = mv.cat, steps = steps, stance = {}, name = mv.cmd }
			self.actions[#self.actions + 1] = a
			self.byid[a.id] = a
			sigs[key] = a
			info.added = info.added + 1
		end
		if a then
			if mv.hub then
				a.hub = mv.hub
				self.hubs = self.hubs or {}
				self.hubs[mv.hub] = math.max(self.hubs[mv.hub] == true and 0 or (self.hubs[mv.hub] or 0),
					(mv.proj == 1 and 400) or (mv.rf or 80))   -- the longest reach of its moves
			end
			if mv.state then self.scan_states[mv.state] = self.scan_states[mv.state] or a.id end
			-- one input listed for several states (one per stand): it needs only what every version needs
			if a.scan_rq_set then a.rq = common_gates(a.rq, mv.rq) else a.rq, a.scan_rq_set = mv.rq, true end
			if mv.uz then a.uz = mv.uz end
			a.scan = true
			if tonumber(mv.sd) and tonumber(mv.sd) > 0 then a.sd = math.max(a.sd or 0, tonumber(mv.sd)) end
			if steps[1] and steps[1][2] >= 10 and steps[1][1] < 16 and #steps >= 2 then self.has_charge = true end
			if mv.cat == "super" or mv.cat == "throw" then a.cat = mv.cat end
			for k in pairs(mv.stanceset) do a.stance[k] = true end
			if mv.co == 0 then a.cancel_only, a.scan_neutral = nil, true
			elseif not a.scan_neutral then a.cancel_only = true end
			info.listed = info.listed + 1
			nattack = nattack + 1
			if mv.cat == "special" or mv.cat == "super" then nspecial = nspecial + 1 end
			-- priors (only where nothing has been measured yet)
			local m = self:macro(a.id)
			m.state = m.state or mv.state
			if mv.cost > 0 then m.cost = m.cost or mv.cost end
			if mv.cat == "super" or mv.cost >= 0.9 * bar then m.super = true end
			if mv.dmg and mv.dmg > 0 then m.dmg = m.dmg or mv.dmg end
			if mv.su then m.su = m.su or mv.su end
			if mv.total and mv.total > 0 then m.dur = m.dur or mv.total end
			if mv.gain and mv.gain > 0 then m.pg = m.pg or mv.gain end
			if mv.aa == 1 then m.aa = 1 end
			if mv.dn == 1 then m.dn = 1 end
			if mv.proj == 1 then m.proj = 1 end
			if not m.rn then
				if mv.proj == 1 then m.range, m.rsd, m.rn = 200, 140, 2
				elseif mv.rf then
					local gap = math.max(15, mv.rf - front + 12)
					m.range, m.rsd, m.rn = 0.6 * gap, 0.35 * gap + 10, 2
				end
			end
		end
	end
	local mode = cfg.mode
	local strict = (mode == "strict") or (mode == "auto" and nattack >= 6 and nspecial >= 1)
	if strict then
		local keep = {}
		for _, a in ipairs(self.actions) do
			if ATTACK[a.cat] and not a.scan and not a.ml and not a.user then
				info.pruned = info.pruned + 1
				self.byid[a.id] = nil
			else keep[#keep + 1] = a end
		end
		self.actions, info.strict = keep, true
	end
	self.sti = nil
	if cfg.restrict_cancels == 1 and next(scan.edges) then self.scan_edges = scan.edges end
	-- cancel routes become starting values for the follow-up table
	if self.c.combos.enabled == 1 and self:learning_on() then
		local sid = {}
		for _, a in ipairs(self.actions) do
			local m = self.p.macros[a.id]
			if a.scan and m and m.state and not sid[m.state] then sid[m.state] = a.id end
		end
		for st, id in pairs(self.scan_states) do sid[st] = sid[st] or id end
		for fr, row in pairs(scan.edges) do
			if fr ~= -1 then
				for to in pairs(row) do
					local fid, tid = sid[fr], sid[to]
					if fid and tid and fid ~= tid then
						local pr = self.p.pairs[fid]
						if not pr then pr = {} self.p.pairs[fid] = pr end
						if not pr[tid] then pr[tid] = { q = 0.5, n = 3, dmg = 0 } info.edges = info.edges + 1 end
					end
				end
			end
		end
	end
end

-- ---------------------------------------------------------- movelist
-- parsed = result of movelist.parse(). Moves it lists that match a built-in macro
-- confirm that macro; unknown ones are added. mode "strict" drops the blind guesses.
function B:set_movelist(parsed)
	local cfg = self.c.movelist
	local info = { listed = 0, matched = 0, added = 0, unusable = 0, pruned = 0 }
	self.ml_info = info
	if not parsed or cfg.use_movelist ~= 1 then return end
	info.unusable = #parsed.unsupported
	info.listed = #parsed.moves
	if info.listed == 0 then return end
	local sigs = {}
	for _, a in ipairs(self.actions) do
		if ATTACK[a.cat] then sigs[ML.signature(a.steps) .. (a.stance[3] and "A" or "G")] = a end
	end
	for _, mv in ipairs(parsed.moves) do
		local key = ML.signature(mv.steps) .. (mv.air and "A" or "G")
		local ex = sigs[key]
		if ex then
			ex.ml = true
			if mv.cat == "super" then ex.cat = "super" end
			info.matched = info.matched + 1
		elseif not self.byid[mv.id] then
			local a = { id = mv.id, cat = mv.cat, steps = mv.steps, ml = true, name = mv.name,
				stance = mv.air and { [3] = true } or { [1] = true } }
			self.actions[#self.actions + 1] = a
			self.byid[a.id] = a
			sigs[key] = a
			info.added = info.added + 1
		end
	end
	if cfg.mode == "strict" then
		local keep = {}
		for _, a in ipairs(self.actions) do
			local blind = (a.cat == "special" or a.cat == "super" or a.cat == "throw") and not a.ml and not a.user
			if blind then info.pruned = info.pruned + 1 self.byid[a.id] = nil else keep[#keep + 1] = a end
		end
		self.actions = keep
	end
end

function B:native_states_str()
	local t = {}
	for st, n in pairs(self.native_st or {}) do t[#t + 1] = { st, n } end
	table.sort(t, function(a, b) return a[2] > b[2] end)
	local out = {}
	for i = 1, math.min(4, #t) do out[#out + 1] = t[i][1] .. "x" .. t[i][2] end
	return #out > 0 and (" (states " .. table.concat(out, " ") .. ")") or ""
end

function B:status_line()
	local tot = self.native_n + self.own_n
	return string.format("skill=%s(%.2f) behavior=%s algorithm=%s matches=%d rounds=%d timeouts=%d push=%.2f rating=%d/%d handicap=%+.2f dirty=%s frozen=%s scan=%s%s%s",
		tostring(self.c.skill_name), self.skill_base, tostring(self.c.behavior.mode), tostring(self.c.learning.algorithm),
		self.p.matches or 0, self.p.rounds or 0, self.p.timeouts or 0, self:push_now(), math.floor((self.p.elo or RATING0) + 0.5), self.p.elo_n or 0,
		self.hc or 0, tostring(self.dirty), tostring(self.frozen),
		(self.scan_info and self.scan_info.listed > 0) and (self.scan_info.listed .. " moves") or "none (run the character scan)",
		(not self.observer and tot >= 5 and self.native_n > 0) and string.format(" built-in-AI-attacks=%d/%d%s", self.native_n, tot, self:native_states_str()) or "",
		self.observer and (self.native_mode and string.format(" NATIVE AI (watching: %d of its attacks learned this match, %d in all, %d rounds)",
			self.nat_learned or 0, self.p.nat_seen or 0, self.p.nat_rounds or 0) or " OBSERVER") or "")
		.. string.format(" taught=%d%s", #self.p._ts.list, (self.teach_n or 0) > 0 and (" used=" .. self.teach_n) or "")
		.. (self.tag_last and string.format(" last-tag=%s/%s@%d", self.tag_last.s, self.tag_last.arm, self.tag_last.t) or "")
		.. ((self.tag_empty or 0) > 0 and string.format(" empty-field-switches=%d", self.tag_empty) or "")
		.. (((self.p.spar_n or 0) > 0 or self.vs_human) and string.format(" vs-people=%s handicap %+.2f after %d round(s), won %d%%",
			self.vs_human and "now" or "no", tonumber(self.p.spar_h) or 0, self.p.spar_n or 0,
			math.floor(100 * (self.p.spar_w or 0) / math.max(1, self.p.spar_n or 0) + 0.5)) or "")
end

-- ---------------------------------------------------------- reporting
function B:report()
	local lines = {}
	local p = self.p
	lines[#lines + 1] = string.format("Adaptive AI profile: %s [%s]", tostring(p.name), tostring(p.key or "?"))
	if self.scan_info and self.scan_info.listed > 0 then
		local i = self.scan_info
		lines[#lines + 1] = string.format("character scan: %d moves (%d matched built-in inputs, %d added), %s, %d cancel routes seeded",
			i.listed, i.matched, i.added, i.strict and (i.pruned .. " blind guesses dropped") or "blind guesses kept", i.edges)
	end
	if self.ml_info and self.ml_info.listed > 0 then
		local i = self.ml_info
		lines[#lines + 1] = string.format("movelist: %d moves listed, %d matched built-in inputs, %d added, %d unusable, %d blind guesses dropped",
			i.listed, i.matched, i.added, i.unusable, i.pruned)
	end
	lines[#lines + 1] = string.format("matches=%d rounds=%d wins=%d exploration=%.3f preferred_range=%s",
		p.matches, p.rounds, p.wins, p.explore, p.pref_dist and string.format("%.0f", p.pref_dist) or "?")
	lines[#lines + 1] = string.format("rounds ended by KO=%d  by time-out=%d  learned extra aggression=%.2f", p.kos or 0, p.timeouts or 0, p.push or 0)
	lines[#lines + 1] = string.format("balance: rating %d after %d rated round(s) (1500 = average)  handicap %+.2f  damage x%.2f",
		math.floor((p.elo or RATING0) + 0.5), p.elo_n or 0, self.hc or 0, self:damage_mult())
	if (p.spar_n or 0) > 0 then
		lines[#lines + 1] = string.format("against people (Sparring): handicap %+.2f after %d round(s), won %d%% of them",
			tonumber(p.spar_h) or 0, p.spar_n, math.floor(100 * (p.spar_w or 0) / math.max(1, p.spar_n) + 0.5))
	end
	local ids = {}
	for id, m in pairs(p.macros) do ids[#ids + 1] = id end
	table.sort(ids)
	lines[#lines + 1] = "-- discovered moves (id uses hit/block/whiff range startup cost state)"
	for _, id in ipairs(ids) do
		local m = p.macros[id]
		if m.dead then
			lines[#lines + 1] = string.format("%-14s DEAD%s", id, m.alias and (" (same as " .. m.alias .. ")") or "")
		elseif m.uses > 0 or self.byid[id] and self.byid[id].ml then
			lines[#lines + 1] = string.format("%-14s uses=%d h/b/w=%d/%d/%d range=%s su=%s cost=%s state=%s", id, m.uses, m.hits, m.blocks, m.whiffs,
				m.range and string.format("%.0f", m.range) or "-", m.su and string.format("%.0f", m.su) or "-",
				m.cost and string.format("%.0f", m.cost) or "-", tostring(m.state or "-"))
		end
	end
	if next(p.routes) then
		local arr = {}
		for key, r in pairs(p.routes) do arr[#arr + 1] = { key, r } end
		table.sort(arr, function(x, y) return (x[2].seen * x[2].hits) > (y[2].seen * y[2].hits) end)
		lines[#lines + 1] = "-- combo routes (best first)  hits / times seen / avg damage"
		for i = 1, math.min(8, #arr) do
			lines[#lines + 1] = string.format("%-44s %d / %d / %.0f%%", arr[i][1]:gsub(">", " > "), arr[i][2].hits, arr[i][2].seen, arr[i][2].dmg * 100)
		end
	end
	if #self.hints > 0 then
		local hs = {}
		for i, h in ipairs(self.hints) do hs[i] = string.format("%s(%d) weight=%s", h.kind, h.idx, tostring(h.weight)) end
		lines[#lines + 1] = "-- resource hints: " .. U.concat(hs, ", ")
	end
	if next(p.obs) then
		local arr = {}
		for sn, e in pairs(p.obs) do arr[#arr + 1] = { sn, e } end
		table.sort(arr, function(x, y) return x[2].n > y[2].n end)
		lines[#lines + 1] = "-- moves seen from human-controlled play that are not discovered yet (state n hits)"
		for i = 1, math.min(8, #arr) do lines[#lines + 1] = string.format("state %-6s %d / %d", tostring(arr[i][1]), arr[i][2].n, arr[i][2].hits) end
	end
	lines[#lines + 1] = "-- opponents (rounds / wins)"
	for name, o in pairs(p.opp) do
		lines[#lines + 1] = string.format("%-20s %d / %d%s%s", name, o.rounds, o.wins,
			(o.to or 0) > 0 and string.format("   time-outs %d", o.to) or "",
			((o.gn or 0) >= 8) and string.format("   blocks %d%% of attacks", math.floor((o.gb or 0) * 100 + 0.5)) or "")
	end
	return U.concat(lines, "\n") .. "\n"
end

return B
