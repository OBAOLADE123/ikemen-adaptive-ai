-- Shared helpers for tests that run on the REAL gopher-lua VM (the one Ikemen GO embeds).
-- Run from the pack root:  glua tests/vm/test_xxx.lua
package.path = "./?.lua;" .. package.path
local C = {}
local fails, passes = 0, 0
function C.check(cond, msg)
	if cond then passes = passes + 1 print("PASS  " .. msg) else fails = fails + 1 print("FAIL  " .. msg) end
end
function C.done() print(string.format("%d passed, %d failed", passes, fails)) if fails > 0 then error("FAILED", 0) end end
function C.read_cfg()
	local U = require("external.adaptive_ai.util")
	return U.read_file("adaptive_ai.cfg")
end
function C.new_cfg(extra)
	local U = require("external.adaptive_ai.util")
	local D = require("external.adaptive_ai.defaults")
	return U.new_cfg(U.parse_ini(C.read_cfg() .. "\n" .. (extra or "")), D)
end

-- A tiny synthetic fighter observation generator (not a real fight: it just exercises every code path).
function C.make_obs_driver(seed)
	local U = require("external.adaptive_ai.util")
	local rng = U.new_rng(seed or 7)
	local s = { t = 0, dist = 150, me = { st = 0, sn = 0, timer = 0, life = 1000, power = 0 }, op = { sn = 0, timer = 0, life = 1000 } }
	local function view(a, b, mine)
		return {
			name = mine and "Hero" or "Foe", stateNo = a.sn, stateType = (a.air and "A") or "S", moveType = a.mt or "I",
			ctrl = a.timer <= 0, time = 0, life = a.life, lifeMax = 1000, power = a.power or 0, powerMax = 3000, facing = mine and 1 or -1,
			moveHit = a.hit or 0, moveGuarded = a.guard or 0, moveContact = (a.hit or 0) + (a.guard or 0),
			inGuardDist = b.mt == "A", backEdge = 200 + (mine and 1 or -1) * s.dist * 0.3, frontEdge = 300,
			canRecover = false, guardflag = "HA", posX = mine and 300 or 300 + s.dist, pn = mine and 1 or 2,
		}
	end
	function s.next(bits)
		s.t = s.t + 1
		local me, op = s.me, s.op
		me.hit, me.guard, op.hit, op.guard = 0, 0, 0, 0
		if me.timer > 0 then me.timer = me.timer - 1 else me.mt = "I" end
		if op.timer > 0 then op.timer = op.timer - 1 else op.mt = "I" end
		if bits ~= 0 and me.timer <= 0 then
			if bits % 32 >= 16 or bits >= 32 then -- a button: start an attack
				me.sn, me.timer, me.mt = 200 + (bits % 997) % 12, 14 + (bits % 7), "A"
				if rng() < 0.5 and s.dist < 120 then me.hit = 1 op.life = op.life - 30 op.mt = "H" op.timer = 12 me.power = (me.power or 0) + 100
				elseif rng() < 0.3 then me.guard = 1 end
			else s.dist = s.dist + ((bits % 16 >= 8) and -6 or (bits % 8 >= 4) and 6 or 0) end
		end
		if op.timer <= 0 and rng() < 0.04 then op.sn, op.timer, op.mt = 230, 18, "A" if s.dist < 90 and rng() < 0.4 then me.life = me.life - 40 me.mt = "H" me.timer = 14 end end
		if s.dist < 40 then s.dist = 40 elseif s.dist > 320 then s.dist = 320 end
		if me.life <= 0 or op.life <= 0 then me.life, op.life = 1000, 1000 end
		return { t = s.t, roundState = 2, dist = s.dist, disty = 0, me = view(me, op, true), opp = view(op, me, false) }
	end
	return s
end
return C
