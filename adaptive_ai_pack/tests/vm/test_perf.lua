local C = dofile("tests/vm/common.lua")
local U = require("external.adaptive_ai.util")
local Brain = require("external.adaptive_ai.brain")
local cfg = C.new_cfg():resolve("hero", "p1", "hero_hero")
local b = Brain.new(cfg, {}, "Hero", U.new_rng(3), "hero_hero")
b:match_start("foe")
local d = C.make_obs_driver(11)
local bits, worst, total, n, slow = 0, 0, 0, 40000, 0
for i = 1, n do
	local o = d.next(bits)
	local t0 = os.clock()
	bits = b:tick(o)
	local dt = os.clock() - t0
	total = total + dt
	if dt > worst then worst = dt end
	if dt > 0.004 then slow = slow + 1 end
end
print(string.format("ticks=%d  avg=%.3f ms  worst=%.2f ms  ticks over 4 ms: %d", n, total / n * 1000, worst * 1000, slow))
local cnt = 0 for _ in pairs(b.p.macros) do cnt = cnt + 1 end
print("macros tracked:", cnt)
C.check(total / n < 0.0005, "average brain cost under 0.5 ms per tick on gopher-lua")
C.check(worst < 0.020, "worst single tick under 20 ms")

-- the same brain with a full store of taught examples (Teach.max_cases) consults it on every free decision
local TEACH = require("external.adaptive_ai.teach")
local ids = {}
for _, a in ipairs(b.actions) do ids[#ids + 1] = a.id end
local rng = U.new_rng(5)
for i = 1, 2 * (cfg.teach.max_cases or 1000) do
	TEACH.add(b.p._ts, { d = math.floor(rng() * 300), dy = 0, ms = 1 + math.floor(rng() * 2), os = 1 + math.floor(rng() * 3),
		om = math.floor(rng() * 3), mc = 0, oc = 0, ld = 0, cm = 0, pw = 0, pv = ids[1 + math.floor(rng() * #ids)] },
		ids[1 + math.floor(rng() * #ids)], cfg.teach.max_cases or 1000, rng)
end
b:reset_round()
local tworst, ttotal, tn = 0, 0, 20000
for i = 1, tn do
	local o = d.next(bits)
	local t0 = os.clock()
	bits = b:tick(o)
	local dt = os.clock() - t0
	ttotal = ttotal + dt
	if dt > tworst then tworst = dt end
end
print(string.format("with %d taught examples: avg=%.3f ms  worst=%.2f ms  copied %d times", #b.p._ts.list, ttotal / tn * 1000, tworst * 1000, b.teach_n or 0))
C.check((b.teach_n or 0) > 0 and ttotal / tn < 0.0008, "a full teaching store keeps the average under 0.8 ms per tick")
C.check(tworst < 0.020, "and the worst tick under 20 ms")
C.done()
