-- The scenarios behind the user's reports, on the REAL gopher-lua VM:
-- several characters with large profiles saved in one match, damaged files, one failing save, legacy imports.
local C = dofile("tests/vm/common.lua")
dofile("tests/ikemen_stub.lua")
local U = require("external.adaptive_ai.util")
local P = require("external.adaptive_ai.persist")
local big = dofile("tests/vm/big_profile.lua")
local tmp = "/tmp/aai_engine_vm"
os.execute("rm -rf " .. tmp .. " && mkdir -p " .. tmp)

-- point the engine at our temp folder through the cfg it reads
local real_read = U.read_file
local cfg_text = real_read("adaptive_ai.cfg"):gsub("data_prefix = [^\n]*", "data_prefix = " .. tmp .. "/adaptive_ai_")
U.read_file = function(p) if p == "adaptive_ai.cfg" then return cfg_text end return real_read(p) end
dofile("external/mods/adaptive_ai.lua")
local E = require("external.adaptive_ai.engine")

local function exists(f) local h = io.open(f, "rb") if h then h:close() return true end return false end
local function slot(pn, nm, def, extra) local t = { pn = pn, name = nm, def = def, posX = 300 + (pn % 2) * 200 } for k, v in pairs(extra or {}) do t[k] = v end return t end

-- 1) four characters, each with a large learned profile already on disk (what a long session produces)
local chars = { { "ryu", "Ryu" }, { "ken", "Ken" }, { "chun", "Chun" }, { "guile", "Guile" } }
local t0 = os.clock()
for i, c in ipairs(chars) do
	local p = big(300, i)
	P.prune(p, P.DEFAULT_CAPS)
	P.save_now(p, string.format("%s/adaptive_ai_%s_%s.aai", tmp, c[1], c[1]))
end
local before = {}
for _, c in ipairs(chars) do local f = io.open(string.format("%s/adaptive_ai_%s_%s.aai", tmp, c[1], c[1]), "rb") before[c[1]] = #f:read("*a") f:close() end
STUB.set_slots({ slot(1, "Ryu", "chars/ryu/ryu.def"), slot(2, "Ken", "chars/ken/ken.def"), slot(3, "Chun", "chars/chun/chun.def"), slot(4, "Guile", "chars/guile/guile.def") })
MODE = "randomtest"
local ft = {}
for i = 1, 900 do -- load phase + fight
	local c0 = os.clock()
	STUB.step(1)
	ft[#ft + 1] = (os.clock() - c0) * 1000
end
table.sort(ft)
local p95, worst = ft[math.floor(#ft * 0.95)], ft[#ft]
print(string.format("   loading 4 large profiles in the background: median %.1f ms, 95th percentile %.1f ms, worst %.1f ms over %d frames", ft[math.floor(#ft / 2)], p95, worst, #ft))
C.check(p95 < 25 and worst < 400, "4 large profiles load in the background: 95% of frames under 25 ms and no stall (gopher-lua GC causes the rare long frame)")
C.check(MAPS[1] and MAPS[1].aai_on == 1 and MAPS[4] and MAPS[4].aai_on == 1, "all four characters are playing once their profiles are loaded")
STUB.round_end(true, 20)
E.drain()
local ok_all = true
for _, c in ipairs(chars) do
	local path = string.format("%s/adaptive_ai_%s_%s.aai", tmp, c[1], c[1])
	local p, info = P.load(path)
	if not p or info.bad > 0 then ok_all = false print("   bad:", c[1], info and info.reason) end
end
C.check(ok_all, "all four large profiles were saved in the same match and read back cleanly")
C.check(E.fault_count == 0, "no faults were logged (" .. E.fault_count .. ")")
local st = U.read_file(tmp .. "/adaptive_ai_status.txt")
C.check(st and st:find("key=ryu_ryu", 1, true) and st:find("key=guile_guile", 1, true), "status file lists every slot and its key")

-- 2) a damaged profile is kept as .bad, replaced by a fresh one, and does not disturb the others
local bad = tmp .. "/adaptive_ai_bad_char.aai"
local f = io.open(bad, "wb") f:write("this is not a profile\n\0\0\0") f:close()
MATCHNO = 2
STUB.set_slots({ slot(1, "Bad", "chars/bad/char.def"), slot(2, "Ken", "chars/ken/ken.def") })
STUB.step(300)
STUB.round_end(false, 10)
E.drain()
C.check(exists(bad .. ".bad") and P.load(bad) ~= nil, "damaged profile moved to .bad and replaced by a valid one")
C.check(P.load(tmp .. "/adaptive_ai_ken_ken.aai") ~= nil, "the other character in that match was unaffected")

-- 3) a save that fails for one character never blocks another (the 'only one character is stored' bug)
MATCHNO = 3
os.execute("mkdir -p " .. tmp .. "/adaptive_ai_blocked_one.aai.tmp") -- a directory where the temp file must go
STUB.set_slots({ slot(1, "Blocked", "chars/blocked/one.def"), slot(2, "Fine", "chars/fine/two.def") })
STUB.step(300)
local faults_before = E.fault_count
STUB.round_end(true, 10)
E.drain()
C.check(P.load(tmp .. "/adaptive_ai_fine_two.aai") ~= nil, "character B was saved although character A's save failed")
C.check(E.fault_count > faults_before and not exists(tmp .. "/adaptive_ai_blocked_one.aai"), "character A's failure was logged, not thrown")
local log = U.read_file(tmp .. "/adaptive_ai_faults.log")
C.check(log and log:find("blocked_one", 1, true), "fault log names the failing character")

-- 4) legacy v1/v2 profile (Lua table literal) is imported once and converted
MATCHNO = 4
local lf = io.open(tmp .. "/adaptive_ai_old_char.dat", "wb")
lf:write(U.serialize({ name = "Old", matches = 7, rounds = 20, wins = 11, explore = 0.1, macros = { st_a = { uses = 5, hits = 3, state = 200 } }, q1 = { [311] = { st_a = { q = 0.4, n = 5 } } }, q2 = {}, opp = {} }))
lf:close()
STUB.set_slots({ slot(1, "Old", "chars/old/char.def"), slot(2, "Ken", "chars/ken/ken.def") })
STUB.step(300)
STUB.round_end(true, 10)
E.drain()
local po = P.load(tmp .. "/adaptive_ai_old_char.aai")
C.check(po and po.macros.st_a and po.macros.st_a.state == 200 and po.matches >= 7, "legacy .dat profile imported and saved in the new format")

-- 5) demo mode learns nothing and writes nothing
MATCHNO = 5
MODE = "demo"
local nfiles = 0
for _ in io.popen("ls " .. tmp):lines() do nfiles = nfiles + 1 end
STUB.set_slots({ slot(1, "Demo", "chars/demo/char.def"), slot(2, "Demo2", "chars/demo2/char.def") })
STUB.step(300) STUB.round_end(true, 10) E.drain()
local nfiles2 = 0
for _ in io.popen("ls " .. tmp):lines() do nfiles2 = nfiles2 + 1 end
C.check(nfiles == nfiles2, "demo mode creates no files")
-- 6) look-alike characters get separate files; old-key learning data is still found; a scan is never borrowed
MODE = "versus"
MATCHNO = 6
local PR = P
local k_new, k_old = U.char_key("Tiga IG", "Tiga IG")
local k_plain = U.char_key("tiga_ig", "tiga_ig")
C.check(k_new ~= k_plain and k_old == k_plain, "'Tiga IG' and 'tiga_ig' have different keys (" .. k_new .. " / " .. k_plain .. ")")
local fixture = U.read_file("tests/fixtures/adaptive_ai_minichar_mini.scan")
do
	local prof = { name = "Tiga IG", key = k_old, matches = 9, rounds = 20, wins = 12, explore = 0.1, macros = { st_a = { uses = 5, hits = 3, state = 200, ok = 3 } }, q1 = {}, q2 = {}, opp = {} }
	PR.save_now(prof, tmp .. "/adaptive_ai_" .. k_old .. ".aai")                    -- saved by an earlier version under the old key
	U.write_file(tmp .. "/adaptive_ai_" .. k_old .. ".scan", fixture)               -- a scan that belongs to some OTHER character
	-- a correct scan for the spaced character, under its new key
	U.write_file(tmp .. "/adaptive_ai_" .. k_new .. ".scan", (fixture:gsub("def=%S+", function() return "def=tiga%20ig%2ftiga%20ig" end)))
end
STUB.set_slots({ slot(1, "Tiga IG", "chars/Tiga IG/Tiga IG.def"), slot(2, "tiga_ig", "chars/tiga_ig/tiga_ig.def") })
STUB.step(300)
local b1, b2 = E.slots[1].brain, E.slots[2].brain
C.check(b1 and b1.p.matches >= 9, "the spaced name picks up its learning data from the old key")
C.check(b1 and b1.scan_info.listed == 10, "...and uses the scan made for it")
C.check(b2 and b2.scan_info.listed == 0, "the look-alike is NOT given a scan that was made for another character")
local flog = U.read_file(tmp .. "/adaptive_ai_faults.log")
C.check(flog and flog:find("it was made for", 1, true), "the refused scan is reported in the fault log")
STUB.round_end(true, 10)
E.drain()
C.check(P.load(tmp .. "/adaptive_ai_" .. k_new .. ".aai") ~= nil and P.load(tmp .. "/adaptive_ai_" .. k_plain .. ".aai") ~= nil, "each look-alike is saved under its own key")
C.done()
