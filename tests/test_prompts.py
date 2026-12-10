"""Prompts (v3.20): a character held in an opponent's state waiting for an answer (Riddler's riddles) answers it.
Run: python tests/test_prompts.py

Report: Riddler's riddle hyper cages the opponent and shows two answers (up / down moves the cursor, any attack button
answers). A CPU fighter never answered, so the round ran out on the timer.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sim

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
U, D, B, F, A, X = 1, 2, 4, 8, 16, 128


def brain(extra="", seed=5):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.match_start(b, "riddler")
    return b


def view(state=0, mt="I", stype="S", ctrl=None, life=1000, dizzy=False, pn=2, x=300):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": (mt == "I" and state == 0) if ctrl is None else ctrl,
            "time": 0, "life": life, "lifeMax": 1000, "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0,
            "moveGuarded": 0, "moveContact": 0, "inGuardDist": False, "backEdge": 200, "frontEdge": 200,
            "canRecover": False, "guardflag": "MA", "posX": x, "vars": {}, "autoguard": False, "pn": pn, "dizzy": dizzy}


def tick(b, t, me, op):
    r = b.tick(b, L.table_from({"t": t, "roundState": 2, "dist": 120, "disty": 0, "me": me, "opp": op}, recursive=True))
    return int((r[0] if isinstance(r, tuple) else r) or 0)


caged = view(state=15006, ctrl=False)
riddler = view(state=15003, pn=1, x=500, ctrl=False)
b = brain("[Prompts]\nexplore = 0")
bits = [tick(b, 1000 + f, caged, riddler) for f in range(140)]
first = next((i for i, x in enumerate(bits) if x), None)
check(first is not None and first >= 75, "caged by the riddle, it waits about 1.25 s (time to read) before answering (%s)" % first)
check(first is not None and bits[first] & A and not bits[first] & (U | D), "with nothing learned yet it simply answers (a)")
later = [x for x in bits[first + 46:]] if first is not None else []
check(any(x & (U | D) for x in later), "still caged 45 frames later: it tries another way (up / down then answer)")

b = brain("[Prompts]\nmode = off")
bits = [tick(b, 1000 + f, caged, riddler) for f in range(200)]
check(not any(bits), "Prompts.mode = off: it waits (as before)")

# learning: answering straight away got it dizzied; going down first freed it
b = brain("[Prompts]\nexplore = 0")
for f in range(80):
    tick(b, 2000 + f, caged, riddler)
for f in range(50):
    tick(b, 2080 + f, view(state=5300, mt="H", ctrl=False, dizzy=True), riddler)
q = L.eval("function(b) return b.p.pr_confirm or 0 end")(b)
check(q < 0, "answering and then being dizzied counts against that way of answering (%.2f)" % q)
L.eval("function(b) b.p.pr_down_confirm, b.p.pr_down_confirmn = 0.6, 3 end")(b)
bits = [tick(b, 5000 + f, caged, riddler) for f in range(90)]
first = next((i for i, x in enumerate(bits) if x), None)
check(first is not None and bits[first] & D, "next riddle: it goes with what worked (down, then answer)")
for f in range(50):
    tick(b, 5090 + f, view(), riddler)
q2 = L.eval("function(b) return b.p.pr_down_confirm end")(b)
check(q2 > 0.6, "freed unharmed afterwards: that way of answering gains (%.2f)" % q2)

# no false alarms
for name, me in (("being hit", view(state=5000, mt="H", ctrl=False)), ("lying down", view(state=5110, mt="H", stype="L", ctrl=False)),
                 ("in its own long attack", view(state=3000, mt="A", ctrl=False)), ("with control", view())):
    b = brain("[Prompts]\nexplore = 0")
    bits = [tick(b, 1000 + f, me, riddler) for f in range(150)]
    pressed = sum(1 for x in bits if x & (U | D | A))
    check(name == "with control" or pressed == 0, "no answering while %s" % name)

# struggle prompts: mashing is one of the ways it tries
b = brain("[Prompts]\nexplore = 0")
L.eval("function(b) b.p.pr_mash, b.p.pr_mashn = 0.8, 4 end")(b)
bits = [tick(b, 1000 + f, caged, riddler) for f in range(140)]
check(sum(1 for x in bits if x & (A | X)) >= 6 and any(x & B for x in bits) and any(x & F for x in bits),
      "where mashing has worked, it mashes (directions and buttons alternating)")

print("== engine ==")
from ikemen_stub import Env
e = Env()
e.set_slots([dict(pn=1, name="Riddler", **{"def": "chars/riddler/riddler.def"}, ai=0, posX=500, stateNo=15003, ctrl=False),
             dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=300, stateNo=15006, ctrl=False)])
e.G.RS = 2
pressed = []
for i in range(200):
    e.step(1)
    if e.maps(2).get("aai_a"):
        pressed.append(i)
check(pressed and pressed[0] >= 70, "in a stub match the caged CPU answers the riddle (a at frame %s)" % (pressed[:1]))

print("%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
