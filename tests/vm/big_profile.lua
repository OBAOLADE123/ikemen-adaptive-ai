-- Builds a realistically large learned profile (what a character looks like after many matches).
local U = require("external.adaptive_ai.util")
return function(nrows, seed)
	local rng = U.new_rng(seed or 5)
	local ids = {}
	for _, b in ipairs({ "a", "b", "c", "x", "y", "z" }) do
		for _, pre in ipairs({ "st_", "cr_", "fw_", "air_", "qcf_", "qcb_", "dp_", "hcf_", "hcb_", "qcf_qcf_", "qcb_qcb_" }) do ids[#ids + 1] = pre .. b end
	end
	local p = { v = 2, name = "Big Test Char", key = "big_test", matches = 180, rounds = 400, wins = 210, explore = 0.05, pref_dist = 64.25,
		macros = {}, q1 = {}, q2 = {}, opp = {} }
	for _, id in ipairs(ids) do
		p.macros[id] = { uses = 300, hits = 90, blocks = 40, whiffs = 120, tries = 0, dmg = 0.043, range = 61.5, rsd = 18.2, rn = 80, su = 7.5,
			dur = 24.1, cost = 0, pg = 80.5, air_hits = 3, state = 200 + #id, ok = 40 }
	end
	local function rows(t, n)
		for r = 1, n do
			local c = (1 + r % 4) * 100 + (1 + r % 8) * 10 + (1 + r % 3) + math.floor(r / 96) * 100000
			t[c] = t[c] or {}
			for _ = 1, 14 do t[c][ids[1 + math.floor(rng() * #ids)]] = { q = rng() * 2 - 1, n = 1 + math.floor(rng() * 30) } end
		end
	end
	rows(p.q1, nrows) rows(p.q2, nrows * 2)
	for o = 1, 24 do
		local op = { rounds = 12, wins = 6, seen = o, q1 = {}, model = {}, range = {}, whiff = {} }
		rows(op.q1, math.floor(nrows / 2))
		for db = 1, 4 do op.model[db] = { atk = 40, blk = 12, jmp = 9, idle = 80 } end
		for sn = 200, 230, 5 do op.range[sn] = 55.5 op.whiff[sn] = 3 end
		p.opp["opponent_" .. o] = op
	end
	return p
end
