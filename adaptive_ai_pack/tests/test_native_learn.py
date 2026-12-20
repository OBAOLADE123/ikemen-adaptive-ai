"""Learning from a character's own built-in AI (NativeAI.mode = native / study), v3.21.
Run: python tests/test_native_learn.py

Report (Discord, mondoeggo): with the native option, the adaptive AI did not learn from the built-in AI's movements,
for characters with configurable AI patches (DMM, Holn). Checked on DMM's Giant Chicken patch: the patch's AI
combos almost everything (cancels from one attack into the next), and the watcher only counted an attack that started
from a neutral state, so every cancel was ignored; and an input that leads to two states (x = punch from afar, throw up
close) was known by one state only, so the punch was "a move we cannot reproduce". Nothing reached the AI's tables.
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
from ikemen_stub import Env

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


FMT = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"',
                open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua"), encoding="utf-8").read()).group(1)
SCAN_TXT = (FMT + "\nv name=Chicken life=1000 front=16\n"
            "s sc_x_900 state=900 cat=throw stance=S cost=0 co=1 steps=128b cmd=x su=4 rf=40 dmg=0.1\n"
            "s sc_x_200 state=200 cat=normal stance=S cost=0 co=0 steps=128b cmd=x su=5 rf=90 dmg=0.015\n"
            "s sc_y_210 state=210 cat=normal stance=S cost=0 co=0 steps=256b cmd=y su=6 rf=70 dmg=0.035\n"
            "s sc_qcb_y state=1210 cat=special stance=S cost=0 co=0 steps=2d,6d,4d,256b cmd=qcb_y su=7 rf=90 dmg=0.07\n"
            "e 200 210\ne 210 1210\n")
path = os.path.join(tempfile.mkdtemp(), "chicken.scan")
open(path, "w").write(SCAN_TXT)
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
SCAN = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]


def brain(extra="", native=True, seed=1):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.set_scan(b, SCAN)
    b.observer, b.native_mode = True, native
    b.match_start(b, "foe")
    return b


def view(state=0, mtype="I", ctrl=True, life=1000, hit=0, stype="S", x=300):
    return {"stateNo": state, "stateType": stype, "moveType": mtype, "ctrl": ctrl, "time": 0, "life": life, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": hit, "moveGuarded": 0, "moveContact": hit,
            "inGuardDist": False, "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "", "posX": x,
            "vars": {}, "autoguard": False}


def watch(b, reps=30, chain=True):
    t, ol = [0], [1000]

    def feed(me, op, n):
        for _ in range(n):
            t[0] += 1
            b.tick_observer(b, L.table_from({"t": t[0], "roundState": 2, "dist": 60, "disty": 0, "me": me, "opp": op},
                                            recursive=True))
    for _ in range(reps):
        feed(view(0), view(x=360, life=ol[0]), 10)
        feed(view(200, "A", False), view(x=360, life=ol[0]), 4)
        ol[0] -= 15
        feed(view(200, "A", False, hit=1), view(x=360, life=ol[0], mtype="H"), 4)
        if chain:
            feed(view(210, "A", False), view(x=360, life=ol[0], mtype="H"), 4)
            ol[0] -= 35
            feed(view(210, "A", False, hit=1), view(x=360, life=ol[0], mtype="H"), 6)
            feed(view(1210, "A", False), view(x=360, life=ol[0], mtype="H"), 6)
            ol[0] -= 70
            feed(view(1210, "A", False, hit=1), view(x=360, life=ol[0], mtype="H"), 6)
            feed(view(1211, "A", False, hit=1), view(x=360, life=ol[0], mtype="H"), 8)  # the same special's 2nd part
        feed(view(0), view(x=360, life=ol[0]), 40)
        if ol[0] < 200:
            ol[0] = 1000


info = L.eval("""function(b)
  local sm = b:state_map()
  local q = {} for _, row in pairs(b.p.q1) do for id, e in pairs(row) do q[id] = (q[id] or 0) + e.n end end
  local routes = 0 for _ in pairs(b.p.routes) do routes = routes + 1 end
  local pr = b.p.pairs[sm[200]] and b.p.pairs[sm[200]][sm[210]]
  local ids = {} for _, c in ipairs(b.p._ts.list) do ids[c.id] = true end
  local obs = 0 for _ in pairs(b.p.obs) do obs = obs + 1 end
  return { s200 = sm[200], s900 = sm[900], s210 = sm[210], s1210 = sm[1210], s1211 = sm[1211],
    q200 = sm[200] and q[sm[200]] or 0, q210 = sm[210] and q[sm[210]] or 0, q1210 = sm[1210] and q[sm[1210]] or 0,
    routes = routes, pair_n = pr and pr.n or 0, seen = b.p.nat_seen or 0, taught210 = sm[210] and ids[sm[210]] or false,
    obs = obs, status = b:status_line() }
end""")

print("== which move a state belongs to ==")
b = brain()
r = info(b)
check(r.s200 is not None and r.s200 == r.s900, "x leads to two states (punch 200 from afar, throw 900 up close): both are known as x (%s, %s)" % (r.s200, r.s900))
check(r.s1211 is None, "a state no input leads to stays unknown")

print("== watching the built-in AI combo ==")
watch(b)
r = info(b)
check(r.q200 >= 25, "the opening punch (state 200) is learned (%d updates)" % r.q200)
check(r.q210 >= 25 and r.q1210 >= 25, "the attacks it cancels into are learned too (210: %d, special: %d)" % (r.q210, r.q1210))
check(r.q1210 <= 35, "the special's second part (1211) is not taken for a new attack (%d updates for the special)" % r.q1210)
check(r.pair_n > 3 + 20, "the cancel 200 -> 210 is learned as a follow-up (%d, prior 3)" % r.pair_n)
check(r.routes >= 1, "the whole string is stored as a combo route")
check(r.taught210, "with Teach on, the cancel is also kept as an example of what to do")
check(r.obs == 0, "nothing is left as 'a move we cannot reproduce'")
check(r.seen >= 90 and "NATIVE AI (watching:" in r.status, "status.txt says how much of the built-in AI was learned (%s)" % r.status[r.status.find("NATIVE"):][:70])
b.round_end(b, "win", "ko")
check(int(L.eval("function(b) return b.p.nat_rounds or 0 end")(b)) == 1, "watched rounds are counted (for NativeAI.mode = study)")

print("== limits ==")
b2 = brain("[Learning]\nobserve_humans = 0")
watch(b2, 10)
r2 = info(b2)
check(r2.q210 > 0, "Learning.observe_humans = 0 is about humans: the built-in AI is still learned from")
b3 = brain("[Learning]\nobserve_humans = 0", native=False)
watch(b3, 10)
r3 = info(b3)
check(r3.q200 == 0 and r3.routes == 0, "a watched human with observe_humans = 0: no tables, no combo routes (only taught examples)")
b4 = brain("[Learning]\nalgorithm = reinforcement")
watch(b4, 10)
r4 = info(b4)
check(r4.q200 == 0 and r4.q210 == 0 and r4.routes == 0, "algorithm = reinforcement learns only from its own play")
b5 = brain("[Learning]\nenabled = 0")
watch(b5, 10)
check(info(b5).seen == 0, "learning off: nothing is counted or stored")

print("== NativeAI.mode = study ==")
SCAN_ENGINE = (FMT + "\nv name=Hero life=1000 front=16\n"
               "s sc_x state=200 cat=normal stance=SC cost=0 co=0 steps=128b cmd=x su=4 rf=60 dmg=0.03\n")


def study_env(nat_rounds=None, extra=""):
    e = Env("[NativeAI]\nmode = study\n" + extra)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(SCAN_ENGINE)
    if nat_rounds is not None:
        open(os.path.join(e.tmp, "adaptive_ai_hero_hero.aai"), "w").write("AAI3\nn nat_rounds %d\nn matches 3\n" % nat_rounds)
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=300),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=420)])
    e.G.RS = 1
    e.step(30)
    e.G.RS = 2
    e.step(20)
    return e


def slot2(e, k):
    return e.L.eval("function(k) local E = require('external.adaptive_ai.engine') return E.slots[2] and E.slots[2][k] end")(k)


e = study_env()
check(slot2(e, "native") == "native" and slot2(e, "kind") == "native", "new character: its own AI plays while it is studied")
check(e.maps(2).get("aai_noai", 0) == 0, "and its own AI is not switched off")
e = study_env(4)
check(slot2(e, "native") == "native", "4 of 6 rounds watched: still studying")
e = study_env(6)
check(slot2(e, "native") == "suppress" and slot2(e, "kind") == "ai", "6 rounds watched: Adaptive AI takes over")
check(e.maps(2).get("aai_noai") == 1, "and switches the built-in AI off like suppress")
e = study_env(3, "study_rounds = 3")
check(slot2(e, "native") == "suppress", "NativeAI.study_rounds sets how many rounds are watched")
e = study_env(5)
for _ in range(3):
    e.round_flow(True, 12)
    e.G.RS = 2
    e.step(20)
nr = e.L.eval("function() local E = require('external.adaptive_ai.engine') local p = E.profiles['hero_hero'] return p and p.nat_rounds or -1 end")()
check(nr >= 6 and slot2(e, "native") == "native", "the switch never happens in the middle of a match (%s rounds watched by now)" % nr)

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
