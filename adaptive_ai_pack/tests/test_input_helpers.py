"""Characters that read their buttons in a helper (input buffers), v3.24.
Run: python tests/test_input_helpers.py

Found in Ikemen GO itself (1.0 and a nightly build) with LB Chizuru, whose moves are all decided from an input-buffer
helper (buffering.kofy, a keyctrl helper reading `command`): with the mod's inputs asserted only on the character
itself, 0 of 49 presses reached the buffer; the AI attacked about a third as often as with them forwarded, and lost
10 rounds of 10 to Retro Suika. Two things were needed: the inputs forwarded to the helpers, and the player's AI level
itself at 0 (with the NoAILevel flag alone the helper got the engine's own AI inputs: 10 of 49 presses, wrong moves).
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan as S
from ikemen_stub import Env

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


print("== adaptive_ai.zss forwards the inputs to helpers ==")
z = open(os.path.join(sim.ROOT, "data", "adaptive_ai.zss"), encoding="utf-8").read()
blk = z[z.index("ignoreHitPause if isHelper && root,map(aai_on) = 1 {"):]
blk = blk[:blk.index("\n}\n")]
for m, f in (("u", "U"), ("d", "D"), ("bk", "B"), ("fw", "F"), ("a", "a"), ("b", "b"), ("c", "c"), ("x", "x"),
             ("y", "y"), ("z", "z"), ("s", "s")):
    if not ("root,map(aai_%s) = 1" % m in blk and "assertInput{flag: %s}" % f in blk):
        check(False, "helper block is missing %s" % m)
        break
else:
    check(True, "every direction and button the character gets is given to its helpers too")
check("aai_rec" not in blk and "aai_tw" not in blk, "but not fall recovery or the tag buttons (the character's own business)")
check("ignoreHitPause if !isHelper && map(aai_on) = 1" in z, "the character itself still gets them as before")

print("== the scan finds input-buffer helpers ==")
BUF = """
[Statedef 10371]
type = S
movetype = I
anim = 0
ctrl = 0
[State 10371, LP]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command = "x"
var(0) = 3
[Statedef 10500]
type = S
movetype = I
anim = 0
ctrl = 0
[State 10500, fx]
type = VarSet
trigger1 = command = "y"
var(1) = 1
"""


def char_with(make_kc, make_plain):
    d = tempfile.mkdtemp()
    h = os.path.join(d, "c")
    shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), h)
    open(os.path.join(h, "mini.st"), "a", encoding="utf-8").write(BUF)
    extra = ""
    if make_kc:
        extra += "[State -2, buf]\ntype = Helper\ntrigger1 = !numhelper(10371)\nstateno = 10371\nid = 10371\nkeyctrl = 1\n"
    if make_plain:
        extra += "[State -2, fx]\ntype = Helper\ntrigger1 = !numhelper(10500)\nstateno = 10500\nid = 10500\n"
    st = open(os.path.join(h, "mini.st"), encoding="utf-8").read()
    if extra:
        st += "\n[Statedef -2]\n" + extra
    open(os.path.join(h, "mini.st"), "w", encoding="utf-8").write(st)
    return S.scan_character(os.path.join(h, "mini.def"))


sc = char_with(True, False)
check(sc["meta"].get("kh") == 1 and any("helper" in n for n in sc["notes"]),
      "a keyctrl helper reading commands (LB Chizuru's buffering.kofy): kh=1, and the notes say so")
check(char_with(False, True)["meta"].get("kh") == 0, "a helper without keyctrl reading a command: not one (it never gets inputs)")
check(char_with(False, False)["meta"].get("kh") == 0, "no helper at all: not one")
out = tempfile.mkdtemp()
S.write_scan(sc, os.path.join(out, "k.scan"))
check(" kh=1" in open(os.path.join(out, "k.scan"), encoding="utf-8").read().splitlines()[1], "and the scan file carries it")

print("== the engine sets the AI level to 0 for them ==")
FMT = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"',
                open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua"), encoding="utf-8").read()).group(1)


def env_with(flags, extra=""):
    e = Env(extra)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(
        FMT + "\nv name=Hero life=1000 front=16%s\n" % flags +
        "s sc_x state=200 cat=normal stance=SC cost=0 co=0 steps=128b cmd=x su=4 rf=60 dmg=0.03\n")
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=300),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=420)])
    e.G.RS = 2
    e.step(30)
    c = e.G.AILEVEL_CALLS
    return [(c[i][1], c[i][2]) for i in range(1, len(c) + 1)]


check(env_with(" kh=1")[:1] == [(2, 0)], "kh=1: AI level 0 while the adaptive AI plays it")
check(env_with("") == [], "an ordinary character: the NoAILevel flag only, as before (a player's own keys stay out)")
check(env_with(" kh=1", "[NativeAI]\nsilence = flag") == [], "NativeAI.silence = flag still keeps the level alone")

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
