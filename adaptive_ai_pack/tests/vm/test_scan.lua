-- The character scan, on the REAL gopher-lua VM: loading, merging into the brain, cost gating, cancel routes,
-- strict pruning, observer, damaged files, and the engine picking the file up.
local C = dofile("tests/vm/common.lua")
dofile("tests/ikemen_stub.lua")
local U = require("external.adaptive_ai.util")
local Brain = require("external.adaptive_ai.brain")
local SC = require("external.adaptive_ai.scan")
local FIX = "tests/fixtures/adaptive_ai_minichar_mini.scan"

local scan, info = SC.load(FIX)
C.check(scan and #scan.moves == 10 and info.bad == 0 and scan.edges[200][210] and scan.edges[1000][3000], "scan file loads: 10 moves and the cancel routes, no damaged lines")

local function new_brain(extra, sc)
	local cfg = C.new_cfg(extra):resolve("mini", "p1", "minichar_mini")
	local b = Brain.new(cfg, {}, "Mini", U.new_rng(4), "minichar_mini")
	b:match_start("foe")
	if sc ~= false then b:set_scan(sc or scan) end
	return b
end
local function count(b, f) local n = 0 for _, a in ipairs(b.actions) do if f(a) then n = n + 1 end end return n end
local plain = new_brain("", false)
local b = new_brain("")
local i = b.scan_info
print(string.format("   actions: %d without the scan -> %d with it (%d matched, %d added, %d blind guesses dropped, %d routes seeded)", #plain.actions, #b.actions, i.matched, i.added, i.pruned, i.edges))
C.check(i.listed == 10 and i.strict and i.pruned >= 40 and #b.actions < #plain.actions / 2, "auto mode drops the blind input guesses once the scan found a usable move set")
C.check(count(b, function(a) return a.cat == "special" and not a.scan end) == 0 and b.byid["walk_f"] and b.byid["jump_f"] and b.byid["wait"], "only scanned attacks remain; movement options are kept")
local hint = new_brain("[Scan]\nmode = hint\n")
C.check(not hint.scan_info.strict and #hint.actions == #plain.actions + hint.scan_info.added, "hint mode keeps the guesses (and still adds the scanned moves)")
local off = new_brain("[Scan]\nuse_scan = 0\n")
C.check(#off.actions == #plain.actions and off.scan_info.listed == 0, "use_scan = 0 changes nothing")

-- moves are found by their state number (the scan may have merged them into a built-in input)
local function act(br, state)
	for _, a in ipairs(br.actions) do
		local m = br.p.macros[a.id]
		if a.scan and m and m.state == state then return a end
	end
end
local function mac(br, state) local a = act(br, state) return a and br.p.macros[a.id] end
-- priors
local sup, fire, dp = mac(b, 3000), mac(b, 1000), mac(b, 1100)
C.check(sup and sup.cost == 1000 and sup.super and sup.state == 3000 and sup.dmg > 0.15, "super: meter cost, super flag, state and damage known before the first use")
C.check(fire and fire.proj == 1 and fire.range == 200, "fireball: projectile with a long-range prior")
C.check(dp and dp.aa == 1 and dp.state == 1100, "dragon punch: anti-air flag and state")
local a200 = act(b, 200)
local m200 = b.p.macros[a200.id]
C.check(m200.su == 6 and m200.rn == 2 and m200.range > 15 and m200.range < 60, "normal: startup known and a range prior from the hitbox (" .. string.format("%.0f", m200.range) .. ")")
C.check(b.p.pairs[a200.id] and next(b.p.pairs[a200.id]), "cancel routes seed the follow-up table")

-- observations for validity checks
local d = C.make_obs_driver(2)
local function obs(power, oplife, stateNo, stype)
	local o = d.next(0)
	o.me.power, o.me.stateType, o.me.stateNo = power, stype or "S", stateNo or 0
	o.opp.life = oplife or 1000
	o.t = o.t + 1000
	return o, b:context(o)
end
local o, k = obs(500, 1000)
C.check(not b:valid(act(b, 3000), o, k), "super is never tried without the meter (500 < 1000)")
o, k = obs(1500, 150)
C.check(b:valid(act(b, 3000), o, k), "super becomes available with meter and an opponent worth finishing")
-- cancel routes
b.last_use = {}
o, k = obs(1500, 150, 200)
o.me.moveType, o.me.moveHit = "A", 1
local function ok(state, mode) return b:valid(act(b, state), o, k, mode) end
C.check(ok(210, "cancel") and ok(1100, "cancel") and ok(3000, "cancel"), "from the standing A the scan allows B, the dragon punch and the super as cancels")
C.check(not ok(1200, "cancel") and not ok(230, "cancel"), "...and rules out moves the scan says cannot cancel from there")
-- cancel-only moves
local sc2 = SC.load(FIX)
for _, m in ipairs(sc2.moves) do if m.state == 1200 then m.co = 1 end end
local bc = new_brain("", sc2)
local oc, kc = d.next(0), nil
oc.t = 5000
kc = bc:context(oc)
C.check(not bc:valid(act(bc, 1200), oc, kc), "a cancel-only move is not tried from neutral")

-- observer: a human-controlled character uses moves the scan already named
local po = {}
local cfg = C.new_cfg(""):resolve("mini", "p1", "minichar_mini")
local ob = Brain.new(cfg, po, "Mini", U.new_rng(8), "minichar_mini")
ob.observer = true
ob:match_start("foe")
ob:set_scan(scan)
local dd = C.make_obs_driver(5)
for t = 1, 120 do
	local o2 = dd.next(0)
	o2.me.stateNo, o2.me.moveType = (t >= 10 and t < 60) and 210 or 0, (t >= 10 and t < 60) and "A" or "I"
	o2.me.ctrl = not (t >= 10 and t < 60)
	if t == 30 then o2.me.moveHit = 1 o2.opp.life = 940 end
	ob:tick_observer(o2)
end
local learned = {}
for _, row in pairs(po.q1) do for id in pairs(row) do learned[id] = true end end
C.check(learned["st_b"] or learned["sc_b"], "observer credits a move it only knows from the scan (state 210)")

-- damaged / wrong / oversized files
local tmp = "/tmp/aai_scan_vm"
os.execute("rm -rf " .. tmp .. " && mkdir -p " .. tmp)
local good = U.read_file(FIX)
U.write_file(tmp .. "/dmg.scan", good .. "s broken line without fields\nx unknown tag\ne notanumber 5\n\n")
local sd, idmg = SC.load(tmp .. "/dmg.scan")
C.check(sd and #sd.moves == 10 and idmg.bad >= 3, "damaged lines are skipped, the rest still loads (" .. idmg.bad .. " skipped)")
U.write_file(tmp .. "/wrong.scan", "return {}")
C.check(SC.load(tmp .. "/wrong.scan") == nil and SC.load(tmp .. "/none.scan") == nil and SC.load(FIX, 0) == nil, "wrong header, missing file and over-size files are refused")

-- engine: the file next to the profile is picked up and shown in the status file
local real_read = U.read_file
local cfg_text = real_read("adaptive_ai.cfg"):gsub("data_prefix = [^\n]*", "data_prefix = " .. tmp .. "/adaptive_ai_")
U.read_file = function(p) if p == "adaptive_ai.cfg" then return cfg_text end return real_read(p) end
U.write_file(tmp .. "/adaptive_ai_minichar_mini.scan", good)
dofile("external/mods/adaptive_ai.lua")
local E = require("external.adaptive_ai.engine")
STUB.set_slots({ { pn = 1, name = "Mini Fighter", def = "chars/minichar/mini.def", posX = 300 }, { pn = 2, name = "Other", def = "chars/other/other.def", posX = 500 } })
STUB.step(400)
local br = E.slots[1] and E.slots[1].brain
C.check(br and br.scan_info.listed == 10 and E.slots[2].brain.scan_info.listed == 0, "engine loads the scan for the matching character only")
E.write_status()
local st = real_read(tmp .. "/adaptive_ai_status.txt") or U.read_file(tmp .. "/adaptive_ai_status.txt")
C.check(st and st:find("scan=10 moves", 1, true) and st:find("none (run the character scan)", 1, true), "status file says which characters have a scan and which still need one")
-- slow supers are never thrown out raw (meter-reliability idea from the generator), fast ones may be
local function raw_super_rate(su)
	local sc3 = SC.load(FIX)
	for _, m in ipairs(sc3.moves) do if m.state == 3000 then m.su = su end end
	local cfg3 = C.new_cfg("[Resources]\nsuper_random_chance = 1\n[Scan]\nmode = hint\n"):resolve("mini", "p1", "minichar_mini")
	local b3 = Brain.new(cfg3, {}, "Mini", U.new_rng(3), "minichar_mini")
	b3:match_start("foe")
	b3:set_scan(sc3)
	local oo = C.make_obs_driver(1).next(0)
	oo.me.power, oo.me.life, oo.opp.life = 3000, 900, 900
	oo.t = 9999
	oo.dist, oo.opp.moveType, oo.opp.stateNo, oo.opp.stateType = 40, "I", 0, "S"   -- close and neutral
	local kk = b3:context(oo)
	local n = 0
	for _ = 1, 50 do if b3:super_ok(act(b3, 3000), oo, kk, b3.p.macros[act(b3, 3000).id]) then n = n + 1 end end
	return n
end
C.check(raw_super_rate(9) > 40 and raw_super_rate(20) == 0, "fast super (startup 9) may be used in neutral; slow super (startup 20) never is")
C.done()
