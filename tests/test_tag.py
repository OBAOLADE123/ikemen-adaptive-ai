"""Tag team matches (v3.18): the AI switches with a benched partner, and learns when switching pays off.
Run: python tests/test_tag.py

Report: in tag team matches the AI played but never tagged in another character, not at low health and not when the
opponent was stunned. Ikemen GO's tag system (data/tag.zss) switches on the TagShiftFwd / TagShiftBack commands (the
w / d buttons); its own random AI switching only runs while the character's AILevel is above 0, which the adaptive AI
switches off - so nobody pressed them.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
W, D = 32768, 65536


def brain(extra="", seed=3):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.match_start(b, "foe")
    return b


def view(life=1000, mt="I", stype="S", state=0, pn=2, red=None, dizzy=False, x=300, ctrl=None):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": (mt == "I") if ctrl is None else ctrl, "time": 0,
            "life": life, "lifeMax": 1000, "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0,
            "moveContact": 0, "inGuardDist": mt == "A", "backEdge": 200, "frontEdge": 200, "canRecover": False,
            "guardflag": "MA", "posX": x, "vars": {}, "autoguard": False, "pn": pn, "redLife": red, "dizzy": dizzy}


def team(me_life=1000, mates=((4, 1000),), opp_life=1000, me_pn=2, order=None, standby=True):
    ms = [{"pn": p, "life": l, "lifeMax": 1000, "standby": standby, "alive": l > 0} for p, l in mates]
    return {"mates": ms, "waiting": sum(1 for m in ms if m["standby"] and m["alive"]), "life": me_life + sum(l for _, l in mates),
            "opp_life": opp_life, "ko": 0, "opp_ko": 0, "order": order or sorted([me_pn] + [p for p, _ in mates]),
            "self_standby": False}


def obs(t, me, op, tm, d=150):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op, "team": tm}, recursive=True)


def run(b, t0, me, op, tm, frames=30):
    bits = []
    for f in range(frames):
        r = b.tick(b, obs(t0 + f, me, op, tm))
        r = r[0] if isinstance(r, tuple) else r
        bits.append(int(r or 0))
    return bits


print("== deciding ==")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=200), view(pn=1, x=500), team(me_life=200))
check(any(x & W for x in bits[:5]), "low on life with a healthy partner on the bench: it presses the tag button (w) at once")
check(sum(1 for x in bits if x & W) >= 3 and not any(x & ~(W) & 0xFFFF for x in bits[:10] if x & W),
      "it taps w (press / release) and nothing else while waiting for the switch")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=900), view(pn=1, x=500), team(me_life=900))
check(not any(x & (W | D) for x in bits), "healthy: no tag")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=200), view(pn=1, x=500), team(me_life=200, mates=((4, 150),)))
check(not any(x & (W | D) for x in bits), "the partner is no better off: no tag")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=200), view(pn=1, x=500), team(me_life=200, standby=False))
check(not any(x & (W | D) for x in bits), "no partner waiting on the bench (simul / turns): no tag")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=700), view(pn=1, state=5300, mt="H", stype="S", dizzy=True, ctrl=False), team(me_life=700))
check(any(x & W for x in bits), "the opponent is dizzy: it switches to use the opening")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=700), view(pn=1, state=5110, mt="H", stype="L", ctrl=False), team(me_life=700))
check(any(x & W for x in bits), "the opponent is knocked down: likewise")
b = brain("[Tag]\nexplore = 0\nopenings = off")
bits = run(b, 1000, view(life=700), view(pn=1, state=5110, mt="H", stype="L", ctrl=False), team(me_life=700))
check(not any(x & (W | D) for x in bits), "Tag.openings = off: not then")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=500, red=750), view(pn=1, x=500), team(me_life=500))
check(any(x & W for x in bits), "hurt with a lot of red life (it comes back on the bench): it switches")
b = brain("[Tag]\nmode = off")
bits = run(b, 1000, view(life=100), view(pn=1, x=500), team(me_life=100))
check(not any(x & (W | D) for x in bits), "Tag.mode = off: never")
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=200, mt="H", ctrl=False), view(pn=1, mt="A", x=330), team(me_life=200), frames=10)
check(not any(x & (W | D) for x in bits), "never while being hit")

# three members: which button reaches the healthiest partner (P2 leads; P4 hurt, P6 fresh; order 2, 4, 6)
b = brain("[Tag]\nexplore = 0")
bits = run(b, 1000, view(life=200, pn=2), view(pn=1, x=500), team(me_life=200, mates=((4, 300), (6, 1000)), order=[2, 4, 6]))
check(any(x & D for x in bits) and not any(x & W for x in bits), "with three, it presses d (back) to reach P6 straight away")
bits = run(brain("[Tag]\nexplore = 0"), 1000, view(life=200, pn=2), view(pn=1, x=500),
           team(me_life=200, mates=((4, 1000), (6, 300)), order=[2, 4, 6]))
check(any(x & W for x in bits) and not any(x & D for x in bits), "and w (forward) to reach P4")

print("== learning ==")
b = brain("[Tag]\nexplore = 0")
run(b, 1000, view(life=200), view(pn=1, x=500), team(me_life=200), frames=3)
tm = team(me_life=200)
tm["self_standby"] = True
L.eval("function(b, t, v) b:tag_settle(t, v, 2) end")(b, 1010, L.table_from(tm, recursive=True))
tm2 = team(me_life=200, mates=((4, 950),), opp_life=600)
tm2["self_standby"] = True
L.eval("function(b, t, v) b:tag_settle(t, v, 2) end")(b, 1400, L.table_from(tm2, recursive=True))
q = L.eval("function(b) return b.p.tg_low_t, b.p.tg_low_tn end")(b)
check(q[1] == 1 and q[0] > 0.25, "a switch after which the partner dealt 400 and took 50 is learned as good (q %.2f)" % q[0])

# a character whose switches keep going badly learns to stay, and the other way round
bad = brain("[Tag]\nexplore = 0")
L.eval("function(b) b.p.tg_low_t, b.p.tg_low_tn, b.p.tg_low_s, b.p.tg_low_sn = -0.4, 6, 0.1, 6 end")(bad)
bits = run(bad, 1000, view(life=200), view(pn=1, x=500), team(me_life=200))
check(not any(x & (W | D) for x in bits), "where tagging at low life has gone badly (and staying better), it stays")
pend = L.eval("function(b) local r = b.tag_pend[1] return r and r.arm or 'none' end")(bad)
check(pend == "stay", "and judges that choice too (%s)" % pend)
ex = brain("[Tag]\nexplore = 0.5", seed=11)
L.eval("function(b) b.p.tg_low_t, b.p.tg_low_tn, b.p.tg_low_s, b.p.tg_low_sn = -0.4, 6, 0.1, 6 end")(ex)
tags = 0
for i in range(20):
    bits = run(ex, 5000 + i * 200, view(life=200), view(pn=1, x=500), team(me_life=200), frames=4)
    tags += any(x & W for x in bits)
    L.eval("function(b) b.tag_want, b.tag_next = nil, 0 end")(ex)
check(2 <= tags <= 18, "with exploration it still tries the other choice now and then (%d of 20)" % tags)

# no tag mode (the button does nothing): gives up after a few tries
nt = brain("[Tag]\nexplore = 0")
for i in range(6):
    run(nt, 10000 + i * 200, view(life=200), view(pn=1, x=500), team(me_life=200), frames=120)
dead = L.eval("function(b) return b.tag_dead == true end")(nt)
check(dead, "when switching never works (still out after pressing), it stops trying for the match")
check(L.eval("function(b) return b.p.tg_low_tn or 0 end")(nt) == 0, "and failed switches are not learned as bad switches")

print("== engine ==")
from ikemen_stub import Env


def match(p2_life, p4_life=1000, extra=""):
    e = Env(extra)
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=100),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=600, life=p2_life),
                 dict(pn=4, name="Mate", **{"def": "chars/mate/mate.def"}, ai=6, posX=900, life=p4_life, standby=True)])
    e.G.RS = 2
    n = 0
    for i in range(240):
        e.step(1)
        n += 1 if e.maps(2).get("aai_tw") else 0
    return n, e


n_low, e = match(200)
n_ok, _ = match(900)
check(n_low >= 2 and n_ok == 0, "in a stub tag match the leader at 20%% life presses w (%d frames), at 90%% it does not" % n_low)
check(not e.maps(4).get("aai_tw"), "the benched partner presses nothing")
n_off, _ = match(200, extra="[Tag]\nmode = off")
check(n_off == 0, "Tag.mode = off in the config: never")

print("== installer ==")
import install
d = tempfile.mkdtemp()
try:
    os.makedirs(os.path.join(d, "external"))
    os.makedirs(os.path.join(d, "save"))
    os.makedirs(os.path.join(d, "data"))
    open(os.path.join(d, "save", "config.ini"), "w").write("[Common]\nStates = data/action.zss\n")
    check(not install.has_tag_mode(d), "no data/common.cmd: no tag mode")
    open(os.path.join(d, "data", "common.cmd"), "w").write('[Command]\nname = "TagShiftFwd"\ncommand = w\ntime = 1\n')
    check(install.has_tag_mode(d), "TagShiftFwd in data/common.cmd: tag mode")
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        install.install(d)
    ini = open(os.path.join(d, "save", "config.ini")).read()
    check("data/adaptive_ai_tag.zss" in ini and os.path.isfile(os.path.join(d, "data", "adaptive_ai_tag.zss")),
          "the installer copies and registers data/adaptive_ai_tag.zss")
    with contextlib.redirect_stdout(io.StringIO()):
        install.install(d, tag=False)
    check("adaptive_ai_tag.zss" not in open(os.path.join(d, "save", "config.ini")).read(), "--no-tag takes it out again")
    z = open(os.path.join(sim.ROOT, "data", "adaptive_ai_tag.zss")).read()
    check("assertInput{flag: w}" in z and "assertInput{flag: d}" in z and "map(aai_tw)" in z, "the file asserts w / d from the maps")
finally:
    shutil.rmtree(d, ignore_errors=True)

print("%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
