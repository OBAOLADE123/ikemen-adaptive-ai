"""Character scanner tests.  Run: python tests/test_scan.py"""
import os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import aai_scan as S

OK = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    OK.append(bool(c))

DEF = os.path.join(HERE, "fixtures", "minichar", "mini.def")
sc = S.scan_character(DEF)
mv = {m["id"]: m for m in sc["moves"]}
by_state = {m["state"]: m for m in sc["moves"]}

print("== reading a character's files ==")
check(len(sc["moves"]) == 10, "10 attacks found; the taunt (no hit) and the run (no button) are ignored")
check(sc["meta"]["life"] == 1200 and sc["meta"]["name"] == "Mini Fighter", "life and name come from the character files")
f = by_state[1000]
check(f["steps"] == [(2, "d", 0), (10, "d", 0), (8, "d", 0), (128, "b", 0)] and f["cat"] == "special", "fireball: exact ~D, DF, F, x motion (x on its own, nothing added)")
check(f["proj"] == 1 and abs(f["dmg"] - 55 / 1200) < 1e-3, "fireball is a projectile (helper) and takes its damage from the helper's hit")
s = by_state[3000]
check(s["cat"] == "super" and s["cost"] == 1000 and s["stance"] == "S", "super: 1000 power cost, standing only (cancel trigger does not widen it)")
check(abs(s["dmg"] - 220 / 1200) < 1e-3 and s["rf"] == 150 and s["su"] == 9, "super: damage, reach and startup from the animation")
d = by_state[1100]
check(d["stance"] == "CS" and d["aa"] == 1 and d["steps"][0] == (8, "d", 0), "dragon punch: standing or crouching, anti-air flagged from its high hitbox")
c = by_state[1200]
check(c["steps"][0] == (4, "c", 33), "charge move: ~30B becomes a 33-frame hold")
check(by_state[800]["cat"] == "throw", "grab recognised from the hit definition")
check(by_state[400]["steps"] == [(18, "b", 0)] and by_state[400]["stance"] == "C", "holddown + a becomes a crouching D+a")
check(by_state[230]["steps"] == [(136, "b", 0)], "holdfwd + x becomes F+x")
check(by_state[600]["stance"] == "A", "air normal is air only")
check(by_state[200]["su"] == 6 and by_state[200]["rf"] == 52 and by_state[200]["total"] == 14, "normal: startup, reach and total frames from AIR boxes")
check(len({m["id"] for m in sc["moves"]}) == 10 and "sc_a_200" in mv and "sc_a_400" in mv and "sc_a_600" in mv, "duplicate command names get distinct ids")
check(set(sc["edges"]) == {(200, 210), (200, 1100), (200, 3000), (210, 1100), (210, 3000), (230, 3000), (1000, 3000)}, "cancel routes found, including a state range and a cancel inside a move")
check(by_state[210]["co"] == 0 and by_state[3000]["co"] == 0, "moves with a neutral start are not marked cancel-only")

print("\n== naming parity with the engine ==")
check(S.char_key("chars/KFM/kfm.def") == "kfm_kfm" and S.char_key("chars\\Ryu_Evil\\Ryu.def") == "ryu_evil_ryu", "folder_file key (lowercase, path separators handled, plain names unchanged)")
a, b = S.char_key("chars/Alternative Tiga IG/Alternative Tiga IG.def"), S.char_key("chars/alternative_tiga_ig/alternative_tiga_ig.def")
check(a != b and b == "alternative_tiga_ig_alternative_tiga_ig" and a.startswith(b + "-"), "look-alike characters (the crash report) get different keys")
keys = [l.split("|") for l in open(os.path.join(HERE, "fixtures", "keys.txt"), encoding="utf-8").read().split("\n") if l]
check(all(S.char_key("chars/%s/%s.def" % (d, f)) == k for d, f, k in keys) and len({k for _, _, k in keys}) == len(keys), "key fixture is reproducible and collision free (%d names)" % len(keys))
check(S.safe_name("ケン") == "e382b1e383b3", "non-Latin names are hex encoded like the Lua side")

print("\n== file format round trip with the Lua loader ==")
tmp = tempfile.mkdtemp()
out = os.path.join(tmp, "x.scan")
S.write_scan(sc, out)
from lupa.lua51 import LuaRuntime
L = LuaRuntime(unpack_returned_tuples=True)
L.execute("package.path = '%s/?.lua;' .. package.path" % os.path.dirname(HERE))
loaded, info = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(out), None
scan_lua = L.eval("function(p) local s, i = require('external.adaptive_ai.scan').load(p) return s, i end")(out)[0]
check(len(scan_lua.moves) == 10 and sum(1 for _ in scan_lua.edges.items()) == 4, "Lua loads all 10 moves and the cancel table")
m3000 = [m for m in scan_lua.moves.values() if m.state == 3000][0]
check(m3000.cost == 1000 and m3000.cat == "super" and abs(m3000.dmg - 220 / 1200) < 1e-3 and len(m3000.raw) == 7, "fields survive the round trip")

txt = open(out, encoding="utf-8").read().split("\n")[1]
check("def=minichar%2fmini" in txt, "the scan records which character it belongs to (%s)" % txt.split("def=")[1])
print("\n== robustness ==")
bad = os.path.join(tmp, "bad"); os.makedirs(bad)
open(os.path.join(bad, "bad.def"), "w").write("[Files]\ncmd = missing.cmd\ncns = missing.cns\n")
r = S.scan_character(os.path.join(bad, "bad.def"))
check(r["moves"] == [] and any("no .cmd" in n for n in r["notes"]), "missing files give an empty scan with a note, not a crash")
# CRLF, shift-jis and a comment-heavy file
crlf = os.path.join(tmp, "crlf"); shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), crlf)
for fn in os.listdir(crlf):
    data = open(os.path.join(crlf, fn), "rb").read().replace(b"\n", b"\r\n")
    open(os.path.join(crlf, fn), "wb").write(data)
r2 = S.scan_character(os.path.join(crlf, "mini.def"))
check(len(r2["moves"]) == 10, "Windows line endings scan identically")
sj = os.path.join(tmp, "sj"); shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), sj)
txt = open(os.path.join(sj, "mini.cmd"), encoding="utf-8").read().replace('name = "QCF_x"', 'name = "QCF_x"') + "\n; \u30b3\u30de\u30f3\u30c9 comment\n"
open(os.path.join(sj, "mini.cmd"), "wb").write(txt.encode("cp932"))
check(len(S.scan_character(os.path.join(sj, "mini.def"))["moves"]) == 10, "Shift-JIS files are decoded")
# a character folder with one broken def must not stop the batch
root = os.path.join(tmp, "ik"); os.makedirs(os.path.join(root, "chars"))
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), os.path.join(root, "chars", "mini"))
os.makedirs(os.path.join(root, "chars", "broken"))
open(os.path.join(root, "chars", "broken", "broken.def"), "wb").write(b"[Files]\ncmd = x.cmd\n\xff\xfe\x00garbage")
logs = []
res = S.scan_all(root, os.path.join(root, "save"), log=logs.append)
check(len(res) == 2 and sum(1 for x in res if x["scan"]) >= 1 and os.path.exists(os.path.join(root, "save", "adaptive_ai_mini_mini.scan")), "batch scan writes <key>.scan per character and survives a broken one")

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
