-- Character keys must be identical in Python (scanner) and on the real Lua VM (engine), and must not collide.
local C = dofile("tests/vm/common.lua")
local U = require("external.adaptive_ai.util")
local n, bad, keys, dup = 0, 0, {}, 0
for line in io.open("tests/fixtures/keys.txt", "rb"):lines() do
	local dir, file, want = line:match("^([^|]*)|([^|]*)|(.*)$")
	local got = U.char_key(dir, file)
	n = n + 1
	if got ~= want then bad = bad + 1 print("   MISMATCH", dir, file, "python=" .. want, "lua=" .. got) end
	if keys[got] then dup = dup + 1 print("   COLLISION", dir, file, got) end
	keys[got] = true
end
C.check(n >= 12 and bad == 0, string.format("%d awkward character names give identical keys in Python and on the real VM", n))
C.check(dup == 0, "no two different characters in that list share a key")
local k1 = U.char_key("Alternative Tiga IG", "Alternative Tiga IG")
local k2 = U.char_key("alternative_tiga_ig", "alternative_tiga_ig")
C.check(k1 ~= k2 and k2 == "alternative_tiga_ig_alternative_tiga_ig", "the pair from the crash report: distinct keys, and the plain name keeps its old key")
C.check(U.char_key("KFM", "kfm") == "kfm_kfm", "plain names are unchanged, so existing profiles keep working")
local _, legacy = U.char_key("Alternative Tiga IG", "Alternative Tiga IG")
C.check(legacy == "alternative_tiga_ig_alternative_tiga_ig", "the old key is still computed, for finding earlier data")
-- a quirk of this VM that crashed an earlier draft of safe_name: a function PARAMETER reassigned from a parenthesised call
local ok = pcall(function(s) s = (s:gsub("%u", function(c) return c:lower() end)) return s:upper() end, "Abc")
C.check(not ok, "documented VM bug still present: `param = (call)` crashes gopher-lua (the pack avoids it)")
C.done()
