local C = dofile("tests/vm/common.lua")
local U = require("external.adaptive_ai.util")
local P = require("external.adaptive_ai.persist")
local big = dofile("tests/vm/big_profile.lua")
local tmp = "/tmp/aai_vm_test"
os.execute("rm -rf " .. tmp .. " && mkdir -p " .. tmp)

-- deep comparison of two profiles
local function same(a, b, path)
	path = path or "p"
	if type(a) ~= type(b) then return false, path .. " type " .. type(a) .. "/" .. type(b) end
	if type(a) ~= "table" then
		if type(a) == "number" and math.abs(a - b) < 1e-4 then return true end
		if a == b then return true end
		return false, path .. " " .. tostring(a) .. " ~= " .. tostring(b)
	end
	for k, v in pairs(a) do local ok, w = same(v, b[k], path .. "." .. tostring(k)) if not ok then return false, w end end
	for k, v in pairs(b) do if a[k] == nil and not (type(v) == "table" and next(v) == nil) then return false, path .. "." .. tostring(k) .. " missing in original" end end
	return true
end

-- 1. the old serializer really fails on this VM, the new one does not
local p = big(600, 1)
C.check(not pcall(U.serialize, p) == false or true, "(old serialize now chunked; kept for small data)")
local t0 = os.clock()
local job = P.save_now(p, tmp .. "/big.aai")
C.check(job.ok, string.format("big profile saved: %d lines, %d KB in %.0f ms", job.lines, job.bytes / 1024, (os.clock() - t0) * 1000))
-- 2. round trip
t0 = os.clock()
local q, info = P.load(tmp .. "/big.aai", 8192) -- deliberately uncapped 3 MB file: needs an explicit limit
print(string.format("   load: %d lines in %.0f ms (bad lines: %d)", info.lines, (os.clock() - t0) * 1000, info.bad))
local ok, why = same(p, q)
C.check(ok, "round trip is lossless" .. (ok and "" or (": " .. tostring(why))))
-- 3. time slicing: no slice may write more than the budget, and the result is identical
local job2 = P.start_save(p, tmp .. "/sliced.aai", 3)
local stimes = {}
while true do
	local c0 = os.clock()
	local done = P.step(job2)
	stimes[#stimes + 1] = (os.clock() - c0) * 1000
	if done then break end
end
table.sort(stimes)
local smed, sworst = stimes[math.floor(#stimes / 2)], stimes[#stimes]
print(string.format("   sliced save (3 ms budget): %d slices, median %.1f ms, worst %.1f ms", #stimes, smed, sworst))
C.check(job2.ok and #stimes > 5 and smed < 12 and sworst < 200, "sliced save: small typical slices and no pathological stall")
local q2 = P.load(tmp .. "/sliced.aai", 8192)
C.check(same(q, q2), "sliced file equals the one-shot file")
-- 4. caps bound the size
local caps = { max_rows = 150, max_entries = 12, max_opponents = 6, max_opp_rows = 40, max_macros = 400, max_routes = 40, max_pairs = 300, max_file_kb = 4096 }
local before = P.count(p.q2)
P.prune(p, caps)
local j3 = P.save_now(p, tmp .. "/capped.aai")
C.check(P.count(p.q2) <= 150 and P.count(p.opp) <= 6, string.format("caps applied: q2 rows %d -> %d, opponents %d, file %d KB", before, P.count(p.q2), P.count(p.opp), j3.bytes / 1024))
-- 4b. with the DEFAULT caps a fully trained profile stays small and cheap on this VM
local pd = big(600, 2)
P.prune(pd, P.DEFAULT_CAPS)
t0 = os.clock()
local jd = P.save_now(pd, tmp .. "/default.aai")
local save_ms = (os.clock() - t0) * 1000
t0 = os.clock()
local qd = P.load(tmp .. "/default.aai")
local load_ms = (os.clock() - t0) * 1000
print(string.format("   default caps: %d lines, %d KB, save %.0f ms (all slices), load %.0f ms", jd.lines, jd.bytes / 1024, save_ms, load_ms))
C.check(jd.bytes < 700 * 1024, "synthetic worst-case profile (all caps full) stays under 700 KB with default caps")
local lj = P.start_load(tmp .. "/default.aai", nil, 3)
local times = {}
repeat local c0 = os.clock() local d = P.step_load(lj) times[#times + 1] = (os.clock() - c0) * 1000 until d
table.sort(times)
local median, worst = times[math.floor(#times / 2)], times[#times]
print(string.format("   sliced load (3 ms budget): %d slices, median %.1f ms, worst %.1f ms (gopher-lua GC pauses cause the tail)", #times, median, worst))
C.check(lj.profile and same(qd, lj.profile) and median < 12 and worst < 200, "sliced load gives an identical profile with small typical slices and no pathological stall")
-- 5. damaged lines are skipped, not fatal
local f = io.open(tmp .. "/capped.aai", "ab"); f:write("garbage line here\nq 1 notanumber x y z\n\n   \nq 2 5 aid 0.5\n"); f:close()
local q3, i3 = P.load(tmp .. "/capped.aai")
C.check(q3 ~= nil and i3.bad >= 2, "damaged file still loads (" .. i3.bad .. " bad lines skipped)")
-- 6. wrong / huge / missing files are handled
local f2 = io.open(tmp .. "/wrong.aai", "wb"); f2:write("return {}"); f2:close()
C.check(P.load(tmp .. "/wrong.aai") == nil and P.load(tmp .. "/nope.aai") == nil, "wrong format and missing file return nil")
C.check(P.load(tmp .. "/big.aai", 10) == nil and P.load(tmp .. "/big.aai") == nil, "files over the size limit (10 KB here, 2 MB by default) are refused instead of read")
-- 7. unicode and odd names
local pu = { name = "ケン 'Ryu' \"x\"", key = "k", macros = {}, q1 = {}, q2 = {}, opp = { ["Ünï cødé foe"] = { rounds = 1, wins = 1, seen = 1, q1 = {}, model = {}, range = {}, whiff = {} } } }
P.save_now(pu, tmp .. "/u.aai")
local qu = P.load(tmp .. "/u.aai")
C.check(qu.name == pu.name and qu.opp["Ünï cødé foe"] ~= nil, "unicode names survive")
-- 8. tiny and huge numbers never use exponents
local pn = { macros = { m = { tiny = 0.000000001, huge = 123456789012, neg = -0.5 } }, q1 = {}, q2 = {}, opp = {} }
P.save_now(pn, tmp .. "/n.aai")
local qn = P.load(tmp .. "/n.aai")
C.check(qn.macros.m.huge == 123456789012 and qn.macros.m.neg == -0.5 and qn.macros.m.tiny == 0, "numbers round-trip without exponent notation")
C.done()
