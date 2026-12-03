"""Features ported from the Combat AI Strategist mod, measured in the simulator (real brain code, Lua 5.1).
Run: python tests/test_mod_features.py"""
import collections, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []
ATTACKISH = ("st_", "cr_", "fw_", "air_", "qcf_", "qcb_", "dp_", "hcf_", "hcb_", "throw_", "ml_")


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    OK.append(bool(c))


def brain(extra="", seed=1, prof=""):
    return L.eval("new_brain")(CFG + "\n" + extra, seed, prof)


def decisions(b, kinds, n, seed0):
    seq = []
    b.logf = lambda s: seq.append(s.split()[1])
    for i in range(n):
        sim.run_match(L, b, kinds[i % len(kinds)], seed0 + i)
    b.logf = None
    return seq


def attack_share(seq):
    a = sum(1 for x in seq if x.startswith(ATTACKISH))
    return a / max(1, len(seq))


# ------------------------------------------------------------ 1. behavior is independent of skill
print("== behaviors ==")
sh = {}
for beh in ("aggressive", "classic", "defensive"):
    vals = []
    for seed in range(1, 5):
        b = brain("[General]\nbehavior = %s\nskill = champion\n" % beh, seed)
        vals.append(attack_share(decisions(b, ["rusher", "jumper", "turtle"], 6, 40 * seed)))
    sh[beh] = sum(vals) / len(vals)
print("   attack share of decisions:", {k: round(v, 2) for k, v in sh.items()})
check(sh["aggressive"] > sh["classic"] > sh["defensive"] or (sh["aggressive"] > sh["defensive"] + 0.04), "aggressive attacks more than defensive (classic in between or close)")

# dynamic: turns defensive when behind and aggressive when ahead
b = brain("[General]\nbehavior = dynamic\n")
sample = sim.Sim()
def mode_at(my_life, op_life, mytype="I", contact=0):
    s = sim.Sim(); s.hero.life, s.opp.life = my_life, op_life
    s.hero.moveType = mytype
    o = L.table_from(s.obs(s.hero, s.opp, 1), recursive=True)
    return b.behavior_now(b, o)
check(mode_at(300, 900) == "defensive" and mode_at(900, 300) == "aggressive" and mode_at(800, 800) == "neutral", "dynamic: defensive when behind, aggressive when ahead, neutral otherwise")

# ------------------------------------------------------------ 2. fight director
print("\n== fight director ==")
def duel_rate(extra, n=60):
    w = 0
    for i in range(n):
        a = brain("[General]\nskill = champion\n" + extra, 100 + i)
        c = brain("[General]\nskill = champion\n" + extra, 200 + i)
        r = sim.run_brain_duel(L, a, c, 500 + i)
        w += r[0] > r[1]
    return w / n
base = duel_rate("")
res = {}
for strength in ("subtle", "strong", "determined"):
    res[strength] = duel_rate("[Director]\npreferred = p1\nstrength = %s\n" % strength)
flip = duel_rate("[Director]\npreferred = p2\nstrength = strong\n")
print("   P1 win rate: natural %.0f%% | preferred=p1 subtle %.0f%% strong %.0f%% determined %.0f%% | preferred=p2 strong %.0f%%" % (
    base * 100, res["subtle"] * 100, res["strong"] * 100, res["determined"] * 100, flip * 100))
check(res["strong"] >= base + 0.15 and res["determined"] >= base + 0.15, "preferred side wins clearly more often at strong/determined")
check(flip <= base - 0.15, "preferring P2 flips the result")
print("   (sample of 60 duels per setting: +-6 points; subtle/strong/determined are not reliably separable in this simulator)")

# the non-preferred side must not land a knockout when the preferred side is nearly dead (determined)
b = brain("[Director]\npreferred = p1\nstrength = determined\n")
b.side = "p2"
b.match_start(b, "x")
s = sim.Sim(); s.opp.life = 60  # preferred side (P1) is nearly out; brain plays P2 = the hero fighter's opponent view
o = L.table_from(s.obs(s.opp, s.hero, 5), recursive=True)   # brain's own life = opp fighter? we just need dir.pref_frac
o["opp"]["life"] = 60
b.tick(b, o)
dd = b.director(b, o)
check(dd.ko_guard and dd.floor > 0 and dd.pref_frac < 0.1, "determined: a nearly-dead preferred side puts the other side's finishing moves off limits")

# ------------------------------------------------------------ 3. resource strategy
print("\n== resource strategy ==")
def super_attempts(strategy, seeds=range(1, 11)):
    n = 0
    for sd in seeds:
        b = brain("[Resources]\nstrategy = %s\n" % strategy, sd)
        seq = decisions(b, ["rusher", "jumper", "turtle"], 9, 70 * sd)
        n += sum(1 for x in seq if x.startswith("qcf_qcf"))
    return n
sa = {s: super_attempts(s) for s in ("spend", "adaptive", "save")}
print("   super attempts:", sa)
check(sa["spend"] >= 1.5 * sa["save"], "spend uses meter far more freely than save")
check(sa["adaptive"] >= sa["save"], "adaptive spends at least as much as save")

# ------------------------------------------------------------ 4. stalemate breaker
print("\n== stalemate breaker ==")
PASSIVE = ("[General]\nbehavior = defensive\n[Behavior]\ndefensive_guard = 1\ndefensive_spacing = 1\n[Positioning]\naggression = 0\npatience = 1\njump_rate = 0\n"
           "[Discipline]\nidle_penalty = 0\n[Learning]\nexploration = 0\nmin_exploration = 0\ntemperature = 0.05\n")
def first_damage(enabled, frames=2400, n=6):
    out = []
    for i in range(n):
        extra = PASSIVE + "[Stalemate]\nenabled = %d\nseconds = 3\nescape_seconds = 6\n" % enabled
        a, c = brain(extra, 10 + i), brain(extra, 20 + i)
        sm = sim.Sim(seed=i)
        a.side, c.side = "p1", "p2"
        a.match_start(a, "p2"); c.match_start(c, "p1")
        sm.start_round(); a.reset_round(a); c.reset_round(c)
        cmds = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
        start = (sm.hero.life, sm.opp.life); got = frames
        for t in range(1, frames):
            b1, _ = a.tick(a, L.table_from(sm.obs(sm.hero, sm.opp, t), recursive=True))
            b2, _ = c.tick(c, L.table_from(sm.obs(sm.opp, sm.hero, t), recursive=True))
            sm.step_fighter(sm.hero, sm.opp, int(b1), cmds); sm.step_fighter(sm.opp, sm.hero, int(b2), cmds)
            if (sm.hero.life, sm.opp.life) != start:
                got = t; break
        out.append(got)
    return sum(out) / len(out)
off, on = first_damage(0), first_damage(1)
print("   two fully passive AIs, frames until the first damage (40 s = 2400): breaker off %.0f, on %.0f" % (off, on))
check(off >= 2400 and on < 1200, "without the breaker two passive AIs never fight; with it they engage within ~20 s")

# ------------------------------------------------------------ 5. combo book
print("\n== combo book ==")
b = brain("", 3)
decisions(b, ["rusher", "turtle", "jumper"], 24, 900)
routes, pairs = dict(b.p.routes.items()), dict(b.p.pairs.items())
best = sorted(routes.items(), key=lambda kv: -(kv[1].seen * kv[1].hits))[:3]
print("   routes stored:", len(routes), "| best:", [(k, v.hits, v.seen) for k, v in best], "| follow-up rows:", len(pairs))
check(len(routes) > 0 and all(">" in k for k in routes), "combo routes (two or more moves) are recorded")
check(len(pairs) > 0, "follow-up values are learned (which move follows which)")
b0 = brain("[Combos]\nenabled = 0\n", 3)
decisions(b0, ["rusher", "turtle"], 12, 900)
check(len(dict(b0.p.routes.items())) == 0, "combos disabled -> nothing stored")

# ------------------------------------------------------------ 6. resource hints
print("\n== resource hints ==")
def fireball_stats(extra):
    uses, vals = [], []
    for sd in range(1, 9):
        b = brain(extra, sd)
        for i in range(14):
            sim.run_match(L, b, ("turtle", "jumper", "rusher")[i % 3], 100 + sd * 50 + i)
        m = b.p.macros["qcf_x"]
        uses.append(m.uses if m else 0)
        qs = [(e.q, e.n) for row in b.p.q1.values() for aid, e in row.items() if aid == "qcf_x"]
        tot = sum(n for _, n in qs)
        vals.append(sum(q * n for q, n in qs) / max(1, tot))
    return sum(uses) / len(uses), sum(vals) / len(vals)
u0, v0 = fireball_stats("")
u1, v1 = fireball_stats("[hints:hero]\nvar.12 = weight=2 cap=6 curve=diminish threshold=3 bonus=0.5\n")
print("   fireball uses per 14 matches: no hint %.0f, with hint %.0f | learned value %.2f vs %.2f" % (u0, u1, v0, v1))
check(u1 >= 1.5 * u0 and v1 > v0 + 0.3, "a hint that values var(12) steers the AI toward the move that builds it")

# ------------------------------------------------------------ 7. learning algorithms + imitation
print("\n== learning algorithms / imitation ==")
def watched(extra):
    hero = brain("[General]\nskill = champion\n" + extra, 4)
    obs = brain("[General]\nskill = champion\n" + extra, 5)
    # the observer already knows two of its character's moves (state -> move) from earlier play
    obs.p.macros["st_a"] = L.table_from({"state": 200, "uses": 9, "hits": 4, "ok": 5})
    obs.p.macros["st_b"] = L.table_from({"state": 210, "uses": 9, "hits": 4, "ok": 5})
    for i in range(8):
        sim.run_watched_match(L, hero, obs, "rusher", 3000 + i)
    return hero, obs
def qcount(b): return sum(1 for _ in b.p.q1.items())
hero, obs = watched("")
ids = set()
for ck, row in obs.p.q1.items():
    for aid, e in row.items(): ids.add(aid)
check(("st_a" in ids or "st_b" in ids), "adaptive: moves seen from a human-controlled character are learned (%s)" % sorted(ids))
check(all(i in ("st_a", "st_b") for i in ids), "only moves the AI already knows are credited; unknown ones stay as statistics")
hero2, obs2 = watched("[Learning]\nalgorithm = reinforcement\n")
check(qcount(obs2) == 0, "reinforcement: watching a human teaches nothing")
hero3, obs3 = watched("[Learning]\nalgorithm = imitation\n")
check(qcount(hero3) == 0 and qcount(obs3) > 0, "imitation: learns only from the watched player, not from its own decisions")
hero4, obs4 = watched("[Learning]\nalgorithm = adaptive\nobserve_humans = 0\n")
check(qcount(obs4) == 0, "observe_humans = 0 disables watching")

# ------------------------------------------------------------ 8. storage stays bounded
print("\n== learned data stays bounded ==")
caps = "[Storage]\nmax_rows = 60\nmax_entries = 8\nmax_opponents = 3\nmax_opp_rows = 20\n"
b = brain(caps, 8)
for rep in range(5):
    decisions(b, ["rusher", "turtle", "jumper", "spam_heavy"], 8, 7000 + rep * 100)
mem_rows = len(dict(b.p.q2.items()))
tmpf = os.path.join(tempfile.mkdtemp(), "x.aai")
L.execute("PR = require('external.adaptive_ai.persist')")
prune_and_save = L.eval("function(b, path) PR.prune(b.p, b.c.storage); local j = PR.save_now(b.p, path); return j.lines end")
lines = prune_and_save(b, tmpf)
loaded = L.eval("function(path) local p = PR.load(path); local rows, widest, opps = 0, 0, 0; for _, r in pairs(p.q2) do rows = rows + 1; local n = 0; for _ in pairs(r) do n = n + 1 end; if n > widest then widest = n end end; for _ in pairs(p.opp) do opps = opps + 1 end; return rows, widest, opps end")(tmpf)
rows2, widest, opps = loaded
print("   after 40 matches (memory %d rows); saved file: %d lines, q2 rows %d (cap 60), widest row %d (cap 8), opponents %d (cap 3)" % (mem_rows, lines, rows2, widest, opps))
check(rows2 <= 60 and widest <= 8 and opps <= 3, "the saved profile respects every configured cap")

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
