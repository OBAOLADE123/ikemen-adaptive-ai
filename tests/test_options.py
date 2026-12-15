"""Characters with adjustable options (v3.25.2): Link (RMX, Silencer, Eikichi & Mike Werewolf), whose Custom.txt picks
the items he starts with (a bit per item in var(57)), and can put up a menu in his intro to choose them.
Run: python tests/test_options.py

Found in Ikemen GO 1.0: with no items the AI kept trying the item moves (2 in 3 of its specials) - the scan did not
read `(var(57) & 8) != 0`, and the input then came out as some other move, so it even looked as if they worked; and
with the menu option the round never left its intro (Ikemen's CPU gets out by pressing buttons at random, which the
Adaptive AI switches off).
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


print("== scanner: bit flags ==")
g = aai_scan.var_gates
check(g(["(var(57) & 8) != 0"]) == {(57, "b", 8)}, "(var(57) & 8) != 0: bit 8 needed")
check(g(["var(57) & 65536"]) == {(57, "b", 65536)}, "var(57) & 65536 alone: the same")
check(g(["(var(57) & 8) = 0"]) == {(57, "z", 8)} and g(["(var(57) & 6) = 6"]) == {(57, "B", 6)},
      "= 0: the bit must be clear; = mask: all its bits")
check(g(["(var(57) & 8) != 0 || var(3) = 1"]) == set(), "an alternative with ||: not required, no gate")
check(g(["(var(57) & 8) != 0 && var(3) = 1"]) == {(57, "b", 8), (3, "e", 1)}, "together with an ordinary gate")
check(aai_scan.gate_ok((57, "b", 8), 131071) and not aai_scan.gate_ok((57, "b", 8), 0)
      and aai_scan.gate_ok((57, "z", 8), 7) and aai_scan.gate_ok((57, "B", 6), 14) and not aai_scan.gate_ok((57, "B", 6), 4),
      "the scanner's own check of them")
check(aai_scan.gates_str({(57, "b", 8), (40, "e", 0)}) == "40e0.57b8", "written as rq=40e0.57b8")

tmp = tempfile.mkdtemp()
d = os.path.join(tmp, "chars", "lk")
os.makedirs(d)
open(os.path.join(d, "lk.def"), "w").write("[Info]\nname=lk\n[Files]\ncmd=lk.cmd\ncns=lk.cns\nst=lk.cns\n")
open(os.path.join(d, "lk.cmd"), "w").write(
    '[Command]\nname = "QCF_x"\ncommand = ~D, DF, F, x\n[Command]\nname = "x"\ncommand = x\n[Statedef -1]\n'
    '[State -1, bow]\ntype = ChangeState\nvalue = 1000\ntriggerall = command = "QCF_x"\ntriggerall = (var(57) & 8) != 0\n'
    'trigger1 = ctrl\n'
    '[State -1, x]\ntype = ChangeState\nvalue = 200\ntrigger1 = command = "x" && ctrl\n')
body = ("[Statedef %d]\ntype = S\nmovetype = A\nanim = %d\n[State %d, h]\ntype = HitDef\ntrigger1 = !time\ndamage = 40\n"
        "[State %d, e]\ntype = ChangeState\ntrigger1 = time > 20\nvalue = 0\nctrl = 1\n")
open(os.path.join(d, "lk.cns"), "w").write("[Data]\nlife = 1000\n[Size]\nground.front = 16\n" + body % (1000, 1000, 1000, 1000)
                                           + body % (200, 200, 200, 200))
sc = aai_scan.scan_character(os.path.join(d, "lk.def"))
bow = [m for m in sc["moves"] if m["state"] == 1000]
check(bow and (57, "b", 8) in bow[0].get("gates", set()), "the item move keeps its bit gate in the scan")
out = os.path.join(tmp, "lk.scan")
aai_scan.write_scan(sc, out)
txt = open(out).read()
check("rq=57b8" in txt and "sv=13" in txt, "and in the scan file (scan version 13)")

print("== brain / Lua ==")
L = sim.make_lua()
SC = L.eval("require('external.adaptive_ai.scan')")
pg = L.eval("function(s) local S = require('external.adaptive_ai.scan') local g = S.parse_gates(s) "
            "return g and #g or 0, g and g[1][2] or '', g and g[1][3] or 0 end")
n, op, v = pg("57b8")
check(n == 1 and op == "b" and v == 8, "rq=57b8 read back as a bit gate")
ok = L.eval("function(op, m, v) local S = require('external.adaptive_ai.scan') return S.gate_ok({57, op, m}, v) end")
check(ok("b", 8, 131071) and not ok("b", 8, 0) and ok("b", 8, 8) and not ok("b", 8, 7) and ok("z", 8, 7)
      and not ok("z", 8, 15) and ok("B", 6, 14) and not ok("B", 6, 2) and ok("b", 65536, 131071) and not ok("b", 65536, 65535),
      "bit tests without bit operators (gopher-lua): any / all / none")
band = L.eval("function(a, b) return require('external.adaptive_ai.scan').band(a, b) end")
check(band(-1, 255) == 255 and band(12, 10) == 8 and band(0, 8) == 0, "negative values as 32-bit (-1 & 255 = 255)")
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
b = L.eval("new_brain")(CFG, 3, "")
valid = L.eval("""function(b, v57)
  b:set_scan({ meta = { front = 16 }, moves = {
    { id = 'sc_qcf_x_1000', cat = 'special', raw = '~D, DF, F, x', cmd = 'QCF_x', cost = 0, stanceset = { [1] = true },
      state = 1000, rq = require('external.adaptive_ai.scan').parse_gates('57b8'), dmg = 0.1, hits = 1 } }, edges = {} })
  local a = b.byid['sc_qcf_x_1000']
  if not a then return 'none' end
  local o = { me = { vars = { var57 = v57 } } }
  return b:gates_ok(a.rq, o) and 'yes' or 'no' end""")
check(valid(b, 0) == "no" and valid(b, 131071) == "yes", "the brain leaves an item move alone without the item, uses it with it")
w = L.eval("function(b) local t = {} for _, n in ipairs(b.watch_vars or {}) do t[#t + 1] = n end return table.concat(t, ',') end")(b)
check("57" in w.split(","), "and has the engine read var(57) (%s)" % w)

print("== engine: an intro that never ends ==")
from ikemen_stub import Env
e = Env()
e.set_slots([dict(pn=1, name="Link", **{"def": "chars/link/link.def"}, ai=6, posX=100),
             dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=6, posX=600)])
e.G.RS = 1
s_at = []
for i in range(60 * 30):
    e.step(1)
    if e.maps(1).get("aai_s"):
        s_at.append(i)
check(s_at and min(s_at) >= 14 * 60 and min(s_at) <= 16 * 60,
      "stuck in the intro: Start is tapped after 15 s (first at frame %s)" % (min(s_at) if s_at else None))
check(len(s_at) >= 6 and e.maps(2).get("aai_on") is not None, "and again every 2 s, by both AI players (%d frames)" % len(s_at))
e2 = Env("[Prompts]\nintro_wait = 0\n")
e2.set_slots([dict(pn=1, name="Link", **{"def": "chars/link/link.def"}, ai=6, posX=100),
              dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=6, posX=600)])
e2.G.RS = 1
n = 0
for i in range(60 * 30):
    e2.step(1)
    n += 1 if e2.maps(1).get("aai_s") else 0
check(n == 0, "Prompts.intro_wait = 0: never")
e3 = Env()
e3.set_slots([dict(pn=1, name="Link", **{"def": "chars/link/link.def"}, ai=6, posX=100),
              dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=6, posX=600)])
e3.G.RS = 1
for i in range(600):
    e3.step(1)
e3.G.RS = 2
for i in range(60 * 20):
    e3.step(1)
e3.G.RS = 1
n = 0
for i in range(600):
    e3.step(1)
    n += 1 if e3.maps(1).get("aai_s") else 0
check(n == 0, "an ordinary 10 s intro: nothing pressed (the 15 s count starts again each round)")

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
