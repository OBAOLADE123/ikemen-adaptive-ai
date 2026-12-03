-- Every new feature path, run for thousands of ticks on the REAL gopher-lua VM (the engine's interpreter).
local C = dofile("tests/vm/common.lua")
dofile("tests/ikemen_stub.lua")
local U = require("external.adaptive_ai.util")
local Brain = require("external.adaptive_ai.brain")
local ML = require("external.adaptive_ai.movelist")
local P = require("external.adaptive_ai.persist")

local variants = {
	{ "dynamic behavior + champion", "[General]\nbehavior = dynamic\nskill = champion\n" },
	{ "aggressive + director determined/cinematic", "[General]\nbehavior = aggressive\n[Director]\npreferred = p1\nstrength = determined\npacing = cinematic\n" },
	{ "director competitive (as the other side)", "[Director]\npreferred = p2\nstrength = strong\npacing = competitive\n" },
	{ "defensive + strategy save + stalemate", "[General]\nbehavior = defensive\n[Resources]\nstrategy = save\n[Stalemate]\nseconds = 1\nescape_seconds = 2\n" },
	{ "spend strategy + combos + study-less", "[Resources]\nstrategy = spend\n[Combos]\nmin_hits = 2\n" },
	{ "resource hints", "[hints:hero]\nvar.12 = weight=2 cap=6 curve=diminish threshold=3 bonus=0.5\nfvar.2 = weight=0.01 curve=accelerate cap=10\n" },
	{ "strict movelist", "[Movelist]\nmode = strict\n" },
	{ "algorithm combo", "[Learning]\nalgorithm = combo\n" },
}
local sample = [[
Fireball		_QCF^X
Dragon Punch	_F_D_DF^Y
Super Fireball	_QCF_QCF^X
Spin Throw	_F_+^Y
Air Kick	_AIR _D^B
]]

for _, v in ipairs(variants) do
	local cfg = C.new_cfg(v[2]):resolve("hero", "p1", "hero_hero")
	local b = Brain.new(cfg, {}, "Hero", U.new_rng(5), "hero_hero")
	b.side = "p1"
	local ok_setup, err = pcall(function() b:set_movelist(ML.parse(sample, { mh = 2, bh = 3, cf = 40 })) end)
	b.study = function() end
	b:match_start("foe")
	local d = C.make_obs_driver(3)
	local bits, ok, msg = 0, true, nil
	for i = 1, 6000 do
		local o = d.next(bits)
		o.me.vars = { var12 = math.floor(i / 7) % 9, fvar2 = (i % 20) / 2 }
		if i % 1500 == 0 then b:round_end(i % 3000 == 0 and "win" or "loss") b:reset_round() end
		local good, r = pcall(b.tick, b, o)
		if not good then ok, msg = false, r break end
		bits = r
	end
	C.check(ok_setup and ok, v[1] .. (msg and (": " .. tostring(msg)) or ""))
	local rep_ok = pcall(b.report, b)
	C.check(rep_ok, "   report + status for that run")
	local saved = P.save_now(b.p, "/tmp/aai_paths.aai")
	C.check(saved.ok and P.load("/tmp/aai_paths.aai") ~= nil, "   profile from that run saves and reloads (" .. saved.lines .. " lines)")
end

-- observer (human-controlled character) + imitation
local cfg = C.new_cfg("[Learning]\nalgorithm = adaptive\n"):resolve("hero", "p1", "hero_hero")
local prof = { macros = { st_a = { state = 200, ok = 5, uses = 9 }, st_b = { state = 210, ok = 5, uses = 9 } } }
local obsb = Brain.new(cfg, prof, "Hero", U.new_rng(2), "hero_hero")
obsb.observer = true
obsb:match_start("foe")
local d = C.make_obs_driver(9)
local worst_err
for i = 1, 6000 do
	local o = d.next((i % 40 < 8) and 16 or 0)   -- a scripted 'human' pressing buttons
	local good, e = pcall(obsb.tick_observer, obsb, o)
	if not good then worst_err = e break end
end
local n = 0
for _ in pairs(prof.q1) do n = n + 1 end
C.check(worst_err == nil, "observer runs 6000 ticks without errors" .. (worst_err and (": " .. tostring(worst_err)) or ""))

C.done()
