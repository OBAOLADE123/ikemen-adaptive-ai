"""Characters with adjustable options (v3.25.2 - v3.25.3): Reiko Hikari (Kamek), whose style is picked in her intro, and Link (RMX, Silencer, Eikichi & Mike Werewolf), whose Custom.txt picks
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
check("rq=57b8" in txt and "sv=%d" % aai_scan.SCAN_VERSION in txt, "and in the scan file")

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

print("== a choice in the intro (Reiko Hikari's style) ==")
check(g(["!(var(25) & 128) ; No EX moves in K-Style"]) == {(25, "z", 128)}, "!(var(25) & 128): the bit must be clear")
check(g(["var(25) & 1024 ;only if allowed by style"]) == {(25, "b", 1024)}, "a comment after the condition is ignored")
pick_st = {13000: {"ctrls": [
    [("type", "AssertSpecial"), ("trigger1", "Time < 300"), ("flag", "intro")],
    [("type", "VarAdd"), ("trigger1", 'Parent, command = "up"'), ("v", "25"), ("value", "-1")],
    [("type", "VarAdd"), ("trigger1", 'Parent, command = "down"'), ("v", "25"), ("value", "1")],
    [("type", "ParentVarSet"), ("trigger1", "RoundState = 2"), ("trigger2", 'Parent, command = "start" || Parent, command = "a"'),
     ("var(59)", "var(25)")]]}, 200: {"ctrls": [[("type", "ChangeState"), ("trigger1", 'command = "up"'), ("value", "0")]]}}
check(aai_scan.intro_pickers(pick_st) == [13000], "up / down and Start read from the player in one state: a picker")
check(aai_scan.intro_pickers({200: pick_st[200]}) == [], "a move on up: not a picker")
watch = {9741: {"ctrls": [c for c in pick_st[13000]["ctrls"] if dict(c).get("type") != "AssertSpecial"]}}
check(aai_scan.intro_pickers(watch) == [], "reading up / down / Start without holding the intro (Game.com Chameleon's "
      "human-or-CPU watcher): not a picker")
hold = {19995: {"ctrls": [[("type", "AssertSpecial"), ("trigger1", "1"), ("flag", "intro")], [("type", "VarSet"), ("trigger1", 'root, command = "holdup"'), ("trigger2", 'root, command = "holddown"'), ("var(1)", "1")],
                          [("type", "ParentVarSet"), ("trigger1", 'root, command = "start"'), ("var(17)", "0")]]}}
check(aai_scan.intro_pickers(hold) == [19995], "holdup / holddown + Start (Link's object menu) too")

pb = L.eval("function(b, dt, rno) return b:picker_bits(dt, rno) or 0 end")
setpk = L.eval("function(b, on) b.picker = on end")
endr = L.eval("function(b, res) b:round_end(res, 'ko') end")
getp = L.eval("function(b, k) return b.p[k] or -1 end")
b = brain_cfg = L.eval("new_brain")(CFG, 5, "")
b.match_start(b, "foe")
setpk(b, True)
seq = [pb(b, t, 1) for t in range(0, 140)]
downs = [t for t, x in enumerate(seq) if x == 2]
starts = [t for t, x in enumerate(seq) if x == 1024]
check(not downs and starts and min(starts) >= 20, "first match: the first option as it is (no down), then Start")
for _ in range(2):
    endr(b, "loss")
check(getp(b, "pk_n0") == 2 and getp(b, "pk_q0") < 0.5, "both rounds of that match count for it (2 losses)")
seq = [pb(b, t, 1) for t in range(0, 140)]
check(sum(1 for x in seq if x == 2) == 2 and sum(1 for x in seq if x == 1024) == 2,
      "next match: the next untried option (one down = 2 frames, then Start)")
check(all(pb(b, t, 2) == 0 for t in range(0, 140)), "not again in round 2 (the choice stays for the match)")
endr(b, "win")
for k in range(2, 5):
    seq = [pb(b, t, 1) for t in range(0, 200)]
    check(sum(1 for x in seq if x == 2) == 2 * k, "option %d: %d downs" % (k, k))
    endr(b, "loss")
wins = 0
for _ in range(20):
    seq = [pb(b, t, 1) for t in range(0, 200)]
    wins += 1 if sum(1 for x in seq if x == 2) == 2 else 0
    endr(b, "win" if sum(1 for x in seq if x == 2) == 2 else "loss")
check(wins >= 14, "then mostly the option that won (%d of 20)" % wins)
b2 = L.eval("new_brain")(CFG + "\n[Prompts]\nintro_choice = off\n", 5, "")
setpk(b2, True)
check(all(pb(b2, t, 1) == 0 for t in range(0, 200)), "Prompts.intro_choice = off: nothing pressed")
b3 = L.eval("new_brain")(CFG, 5, "")
check(all(pb(b3, t, 1) == 0 for t in range(0, 200)), "a character without a picker: nothing pressed")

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
