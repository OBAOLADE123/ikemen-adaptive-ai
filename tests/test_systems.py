"""System mechanics and the built-in AI switch (v3.8).
Run: python tests/test_systems.py

From a user report on a POTS-style roster: POTS characters "could barely do anything other than block", and the AI never
used dodges, rolls, dashes or Custom Combos. Part of it was the scanner (tests/test_scan_inputs.py); this file covers:
  * NativeAI.silence: a character whose own State -4 reads inputs only while AILevel is 0 gets its AI level set to 0
    while the round is fought (the NoAILevel flag comes too late for it), and gets it back afterwards
  * evasions found by the scan are used against incoming attacks, and never in neutral
"""
import os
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


def scan_text(a4, extra_moves=""):
    return ("AAISCAN2\nv name=Hero life=1000 front=16%s\n" % (" a4=1" if a4 else "") +
            "s sc_x state=200 cat=normal stance=SC cost=0 co=0 steps=128b cmd=x su=4 rf=60 dmg=0.03\n"
            "s sc_qcf_x state=1000 cat=special stance=SC cost=0 co=0 steps=2d,10d,8d,128b cmd=qcf_x su=10 rf=250 proj=1 dmg=0.06\n"
            + extra_moves)


def env_with(scan, extra=""):
    e = Env(extra)
    fmt = open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua"), encoding="utf-8").read()
    import re
    tag = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"', fmt).group(1)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(scan.replace("AAISCAN2", tag))
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=300),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=420)])
    return e


def calls(e):
    c = e.G.AILEVEL_CALLS
    return [(c[i][1], c[i][2]) for i in range(1, len(c) + 1)]


print("== NativeAI.silence ==")
e = env_with(scan_text(True))
e.G.RS = 1
e.step(5)
check(calls(e) == [], "nothing changes before the round is fought (intros keep the character's own AI)")
e.G.RS = 2
e.step(30)
c = calls(e)
check(c[:1] == [(2, 0)], "a character whose own State -4 checks AILevel gets AI level 0 while the adaptive AI plays (%s)" % c)
check(e.maps(2).get("aai_on") == 1, "and the slot is still played by the adaptive AI, not mistaken for a human")
e.round_flow(True, 12)
e.step(3)
c = calls(e)
check(c[-1] == (2, 6), "the original AI level (6) is put back when the round ends (%s)" % c[-3:])
e2 = env_with(scan_text(False))
e2.G.RS = 2
e2.step(30)
check(calls(e2) == [], "characters without such a check keep using only the NoAILevel flag")
e3 = env_with(scan_text(True), "[NativeAI]\nsilence = flag")
e3.G.RS = 2
e3.step(30)
check(calls(e3) == [], "NativeAI.silence = flag never touches the AI level")
e4 = env_with(scan_text(True), "[NativeAI]\nmode = native")
e4.G.RS = 2
e4.step(30)
check(calls(e4) == [], "NativeAI.mode = native (the character's own AI plays) never touches it either")

print("== evasions ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
path = os.path.join(tempfile.mkdtemp(), "x.scan")
fmt = L.eval("require('external.adaptive_ai.scan').FORMAT")
open(path, "w").write(scan_text(False, "s sc_evade_ax state=710 cat=evade stance=SC cost=0 co=0 steps=144b cmd=ax total=30 dir=0 dmg=0.0\n"
                                       "s sc_evade_fax state=720 cat=evade stance=SC cost=0 co=0 steps=152b cmd=ax total=30 dir=1 dmg=0.0\n"
                                       "s sc_mode_cz state=900 cat=super stance=S cost=2000 co=0 steps=576b cmd=cz su=10 rf=90 dmg=0.12 buff=1\n").replace("AAISCAN2", fmt))
scan = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]


def brain(extra):
    b = L.eval("new_brain")(CFG + "\n" + extra, 4, "")
    b.set_scan(b, scan)
    b.match_start(b, "foe")
    return b


def view(state=0, mt="I", stype="S", x=300):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": mt == "I", "time": 0, "life": 1000, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0, "moveContact": 0, "inGuardDist": mt == "A",
            "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "MA", "posX": x, "vars": {}, "autoguard": False}


def obs(t, me, op, d):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op}, recursive=True)


def defend_run(b, n=40):
    used = set()
    for i in range(n):
        t = 100 + i * 60
        b.reset_round(b)
        for f in range(8):
            b.tick(b, obs(t + f, view(), view(220, "A", x=360), 50))
            if b.exec and b.exec.a.cat == "evade":
                used.add(b.exec.a.id)
    return used


ev = defend_run(brain("[Defense]\nevade_chance = 1\nblock_skill = 1"))
check(len(ev) >= 1, "with evade_chance = 1 it dodges or rolls through incoming attacks (%s)" % sorted(ev))
check(not defend_run(brain("[Defense]\nevade_chance = 0\nblock_skill = 1")), "with evade_chance = 0 it only blocks")
b = brain("[Defense]\nevade_chance = 1")
picked = set()
for i in range(200):
    o = obs(5000 + i * 40, view(), view(x=500), 150)
    a = L.eval("function(b, o) b.next_t = 0 local a = b:choose(o, b:context(o)) return a and a.id or 'none' end")(b, o)
    picked.add(a)
check(not any(p.startswith("sc_evade") for p in picked), "evasions are never picked in neutral (they are for incoming attacks)")
check(L.eval("function(b) local m = b.p.macros['sc_mode_cz'] return m and m.super and m.cost == 2000 end")(b),
      "a power-up such as Custom Combo is known as a 2-bar super")

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
