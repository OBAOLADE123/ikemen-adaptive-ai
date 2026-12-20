"""Teaching by example (Teach section): recording a human's play as cases, using them, keeping them.
Run: python tests/test_teach.py

From a user report: a character's AI stayed random for a long time and they asked to be able to teach it by playing,
like CBR AI. The brain parts use the simulator; the engine part uses the Ikemen API stub."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan as S
import teach_eval as TE
from ikemen_stub import Env

L = sim.make_lua()
L.execute("PR = require('external.adaptive_ai.persist'); TEACH = require('external.adaptive_ai.teach')")
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


path = os.path.join(tempfile.mkdtemp(), "sim.scan")
S.write_scan(TE.sim_scan(), path)
SCAN = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]


def brain(extra="", seed=1):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.set_scan(b, SCAN)
    b.match_start(b, "foe")
    return b


def view(state=0, stype="S", mtype="I", x=300, ctrl=True, life=1000):
    return {"stateNo": state, "stateType": stype, "moveType": mtype, "ctrl": ctrl, "time": 0, "life": life, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0, "moveContact": 0, "inGuardDist": False,
            "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "", "posX": x, "vars": {}, "autoguard": False}


def obs(t, me, op, dist):
    return L.table_from({"t": t, "roundState": 2, "dist": dist, "disty": 0, "me": me, "opp": op}, recursive=True)


# ------------------------------------------------------------ 1. the case store
print("== case store ==")
f = L.eval("""function(d, om, pv) return { d = d, dy = 0, ms = 1, os = 1, om = om, mc = 0, oc = 0, ld = 0, cm = 0, pw = 0, pv = pv } end""")
sim_same = L.eval("TEACH.similarity")(f(150, 0, "-"), f(150, 0, "-"))
sim_far = L.eval("TEACH.similarity")(f(150, 0, "-"), f(40, 0, "-"))
sim_atk = L.eval("TEACH.similarity")(f(150, 0, "-"), f(150, 1, "-"))
check(abs(sim_same - 1) < 1e-9 and sim_far < 0.85 and sim_atk < 0.85,
      "same situation = 1, another distance or an attacking opponent is clearly different (%.2f, %.2f)" % (sim_far, sim_atk))
st = L.eval("function() return TEACH.new_store({}) end")()
add = L.eval("function(s, f, id, cap) return TEACH.add(s, f, id, cap) end")
for i in range(10):
    add(st, f(150 + (i % 2), 0, "-"), "qcf_x", 100)
add(st, f(40, 0, "-"), "cr_a", 100)
check(len(st.list) == 2 and st.total == 11, "a repeated habit is one case that grows heavier, not ten copies (%d cases, %d demonstrations)" % (len(st.list), st.total))
pick = L.eval("""function(s, f, ids, ms) local allowed = {} for _, i in ipairs(ids) do allowed[i] = true end
    local c, sim = TEACH.pick(s, f, allowed, ms, 1000) return c and c.id or "none", sim or 0 end""")
check(pick(st, f(145, 0, "-"), L.table_from(["qcf_x", "cr_a"]), 0.78)[0] == "qcf_x", "at range it picks what was done at range")
check(pick(st, f(45, 0, "-"), L.table_from(["qcf_x", "cr_a"]), 0.78)[0] == "cr_a", "up close it picks what was done up close")
check(pick(st, f(145, 0, "-"), L.table_from(["cr_a", "st_x"]), 0.78)[0] != "qcf_x", "an action that is not possible right now is never picked")
check(pick(st, f(320, 2, "x"), L.table_from(["qcf_x", "cr_a"]), 0.95)[0] == "none", "nothing is copied when no stored situation is close enough")
for i in range(40):
    add(st, f(i * 7, i % 3, "p%d" % i), "st_x", 20)
check(len(st.list) <= 20, "the store keeps to Teach.max_cases (%d)" % len(st.list))

# ------------------------------------------------------------ 2. recording a human
print("== recording ==")
b = brain()
t = [0]
def feed(me, op, dist, n=1):
    for _ in range(n):
        t[0] += 1
        b.tick_observer(b, obs(t[0], me, op, dist))
op = view(x=500)
feed(view(0, x=300), op, 170, 5)
for i in range(6):                                   # walk forward
    feed(view(20, x=300 + 2 * i), op, 170 - 2 * i)
feed(view(0, x=312), op, 158, 3)
feed(view(1000, mtype="A", ctrl=False, x=312), op, 158, 5)   # fireball (state 1000 from the scan)
feed(view(0, x=312), op, 158, 25)                     # stands still with control: waiting is a choice too
for i in range(10):                                   # jump back
    feed(view(40, stype="A", x=312 - 3 * i, ctrl=False), op, 158 + 3 * i)
ids = [b.p._ts.list[i].id for i in range(1, len(b.p._ts.list) + 1)]
fb = L.eval("function(b) for id, m in pairs(b.p.macros) do if m.state == 1000 then return id end end end")(b)
check(ids[:4] == ["walk_f", fb, "wait", "jump_b"], "walking forward, a special, standing still and a back jump are recorded as the AI's own actions (%s)" % ids)
check(b.p._ts.list[2].pv == "walk_f", "each case remembers what came just before it (strings and set-ups)")
b2 = brain("[Teach]\nmode = use")
b2.tick_observer(b2, obs(1, view(0), op, 170))
b2.tick_observer(b2, obs(2, view(1000, mtype="A", ctrl=False), op, 170))
check(b2.teach_count(b2) == 0, "Teach.mode = use records nothing")
b3 = brain()
b3.frozen = True
b3.tick_observer(b3, obs(1, view(0), op, 170))
b3.tick_observer(b3, obs(2, view(1000, mtype="A", ctrl=False), op, 170))
check(b3.teach_count(b3) == 0, "nothing is recorded in frozen modes")

# ------------------------------------------------------------ 3. using what was taught
print("== using it ==")
def taught_brain(mode, seed=3):
    bb = brain("[Teach]\nmode = %s\nmin_cases = 10" % mode, seed)
    for i in range(30):   # the 'player' always dashes in from mid range (no fireball) and sweeps up close
        tt = 10 * i
        bb.tick_observer(bb, obs(tt + 1, view(0), view(x=500), 170))
        bb.tick_observer(bb, obs(tt + 2, view(100, ctrl=False), view(x=500), 170))
        bb.tick_observer(bb, obs(tt + 3, view(0), view(x=380), 45))
        bb.tick_observer(bb, obs(tt + 4, view(400, stype="C", mtype="A", ctrl=False), view(x=380), 45))
        bb.tick_observer(bb, obs(tt + 5, view(0), view(x=380), 45))
    bb.reset_round(bb)
    return bb
choose = L.eval("function(b, o) b.next_t = 0 local k = b:context(o) local a = b:choose(o, k) return a and a.id or 'none' end")
def share(bb, dist, want, n=60):
    hits = 0
    for i in range(n):
        o = obs(5000 + i * 50, view(0), view(x=300 + dist), dist)
        hits += choose(bb, o) == want
    return hits / n
cra = L.eval("function(b) for id, m in pairs(b.p.macros) do if m.state == 400 then return id end end end")
tb = taught_brain("auto")
fb_id, cr_id = L.eval("function(b) for id, m in pairs(b.p.macros) do if m.state == 1000 then return id end end end")(tb), cra(tb)
fresh = brain("[Teach]\nmode = auto\nmin_cases = 10", 3)
s_t, s_f = share(tb, 170, "dash_f"), share(fresh, 170, "dash_f")
c_t, c_f = share(tb, 45, cr_id), share(fresh, 45, cr_id)
check(s_t > 0.5 and s_t > s_f + 0.3, "after being shown, it dashes in from mid range most of the time (%.0f%% vs %.0f%% untaught)" % (100 * s_t, 100 * s_f))
check(c_t > 0.5 and c_t > c_f + 0.3, "and sweeps up close like it was shown (%.0f%% vs %.0f%% untaught)" % (100 * c_t, 100 * c_f))
rb = taught_brain("record")
check(share(rb, 170, "dash_f") < s_t - 0.3, "Teach.mode = record stores but does not copy")
# a taught habit that keeps failing for the AI fades
credit = L.eval("function(b, id, r) for _, c in ipairs(b.p._ts.list) do if c.id == id then for i = 1, 25 do TEACH.credit(c, r) end end end end")
credit(tb, "dash_f", -3)
s_bad = share(tb, 170, "dash_f")
check(s_bad < s_t - 0.3, "a taught move that keeps getting punished is copied less (%.0f%% -> %.0f%%)" % (100 * s_t, 100 * s_bad))

# ------------------------------------------------------------ 4. kept in the profile
print("== saved ==")
tmpf = os.path.join(tempfile.mkdtemp(), "t.aai")
L.eval("function(b, p) PR.save_now(b.p, p) end")(tb, tmpf)
p2 = L.eval("function(path) return PR.load(path) end")(tmpf)
p2 = p2[0] if isinstance(p2, tuple) else p2
n2 = len(p2.teach) if p2.teach else 0
check(n2 == tb.teach_count(tb), "taught cases survive saving and loading (%d of %d)" % (n2, tb.teach_count(tb)))
b4 = L.eval("""function(cfgtext, prof) local cfg = U.new_cfg(U.parse_ini(cfgtext), D):resolve('hero')
    return B.new(cfg, prof, 'hero', U.new_rng(1)) end""")(CFG, p2)
check(b4.p._ts.total == tb.p._ts.total, "a reloaded profile counts the same demonstrations (%s)" % b4.p._ts.total)

# ------------------------------------------------------------ 5. engine: a human-played character is recorded
print("== engine ==")
e = Env("[Learning]\nobserve_humans = 0")
e.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=0, posX=300),
             dict(pn=2, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=8, posX=500)])
e.G.RS = 2
e.step(60)
e.round_flow(True, 10)
check(any("hero" in x for x in e.files()), "with imitation off, a human-played character still gets a profile to hold what it is taught")

# ------------------------------------------------------------ 6. simulator: plays like its teacher
print("== simulator ==")
res = TE.main(3)
for kind in ("spam_heavy", "rusher", "jumper"):
    g0 = res[(kind, "watched 3 matches, imitation only")][1]
    g1 = res[(kind, "watched 3 matches, Teach on")][1]
    check(g1 < g0 - 0.15, "vs %s: after watching 3 matches the AI's habits are much closer to its teacher's (gap %.2f vs %.2f)" % (kind, g1, g0))

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
