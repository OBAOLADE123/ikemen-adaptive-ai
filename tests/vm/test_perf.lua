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
C.done()
