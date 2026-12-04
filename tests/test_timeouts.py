"""Guard stalemates, time-outs, built-in character AI and the round log.   Run: python tests/test_timeouts.py
(Brain parts use the simulator; engine parts use the Ikemen API stub.)"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
from ikemen_stub import Env

L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def brain(extra="", seed=1, prof=""):
    return L.eval("new_brain")(CFG + "\n" + extra, seed, prof)


def timeout_share(rounds):
    return sum(1 for r in rounds if r[1] == "timeout") / max(1, len(rounds))


# ------------------------------------------------------------ 1. Auto Guard duel (the reported case)
print("== 1. AI vs AI with Ikemen-style Auto Guard on both sides, 60 s rounds ==")
res = {}
for label, extra in (("new defaults", ""), ("stalemate handling off", "[Stalemate]\nenabled = 0\n[Guard]\nautoguard = off\nturtle_throw_bonus = 0\nturtle_approach = 0\nchip_bonus = 0\nmax_block_frames = 240\n[Learning]\ntimeout_adapt = 0\ntimeout_penalty = 0")):
    b1, b2 = brain(extra, 11), brain(extra, 12)
    rounds = []
    for m in range(6):
        rounds += sim.run_timed_duel(L, b1, b2, 300 + m, 3600, autoguard=(True, True))
    res[label] = timeout_share(rounds)
    print("   %-24s %d rounds, %.0f%% ended on time" % (label, len(rounds), 100 * res[label]))
check(res["new defaults"] < 0.7 and res["new defaults"] < res["stalemate handling off"] - 0.2,
      "far fewer rounds run out the clock with the new handling (%.0f%% vs %.0f%%)" % (100 * res["new defaults"], 100 * res["stalemate handling off"]))

# ------------------------------------------------------------ 2. turtle detection, throws
print("== 2. against an opponent that guards everything ==")
b = brain("", 21)
rounds = []
for m in range(4):
    rounds += sim.run_timed_bot(L, b, "autoguard", 400 + m, 3600, autoguard=(False, True))
thr = sum((mm.hits or 0) for k, mm in b.p.macros.items() if k.startswith("throw_"))
check(b.turtle >= 0.5, "the opponent is recognised as a turtle (level %.2f)" % b.turtle)
check(thr >= 10 and any((mm.trn or 0) >= 2 for k, mm in b.p.macros.items() if k.startswith("throw_")),
      "throws are landed (%d) and the real throw reach is learned" % thr)
o = b.p.opp["autoguard"]
check((o.gn or 0) >= 8 and (o.gb or 0) > 0.3, "this opponent's block rate is remembered (%.0f%% of %d contacts)" % (100 * (o.gb or 0), o.gn or 0))

bo = brain("[Guard]\nautoguard = on", 22)
bo.match_start(bo, "foe")
S0 = sim.Sim()
bo.tick(bo, L.table_from(S0.obs(S0.hero, S0.opp, 1), recursive=True))
check(bo.turtle >= 0.6, "Guard.autoguard = on is honoured (the config reader turns 'on' into 1)")

# ------------------------------------------------------------ 3. time-out learning
print("== 3. learning from rounds that time out ==")
b = brain("", 31)
b.match_start(b, "foe")
k = b.context(b, L.table_from(sim.Sim().obs(sim.Sim().hero, sim.Sim().opp, 1), recursive=True))
b.passive[1] = L.table_from({"k": k, "id": "wait"})
q0 = b.qvalue(b, "wait", k)
b.round_end(b, "draw", "timeout")
q1 = b.qvalue(b, "wait", k)
check(q1[0] < q0[0] - 0.05, "waiting done in a timed-out round loses value (%.2f -> %.2f)" % (q0[0], q1[0]))
check(b.p.timeouts == 1 and abs(b.p.push - 0.08) < 1e-6 and abs(b.opp_p.push - 0.08) < 1e-6, "time-out raises the learned push (character and this opponent)")
for _ in range(10):
    b.round_end(b, "win", "timeout")
check(b.p.push <= 0.5 + 1e-9, "push is capped at 0.5")
b.round_end(b, "win", "ko")
check(b.p.kos == 1 and b.p.push < 0.5, "a KO round slowly undoes it (%.2f)" % b.p.push)
# persistence of the new opponent fields
L.execute("PR = require('external.adaptive_ai.persist')")
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "p.aai").replace("\\", "/")
b.opp_p.gb, b.opp_p.gn = 0.8, 12
job = L.eval("PR.save_now")(b.p, path)
p2 = L.eval("function(p) local q = PR.load(p) return q end")(path)
check(job.ok and abs(p2.opp["foe"].push - b.opp_p.push) < 1e-4 and p2.opp["foe"].to == 11 and abs(p2.opp["foe"].gb - 0.8) < 1e-4 and p2.timeouts == 11,
      "push, time-outs and block rate survive save/load")

# ------------------------------------------------------------ 4. timer urgency
print("== 4. the round timer ==")
b = brain("", 41)
b.match_start(b, "foe")
S = sim.Sim()
S.time_left = 60 * 60
b.tick(b, L.table_from(S.obs(S.hero, S.opp, 1), recursive=True))
early = b.stall_level
S.time_left = 3 * 60
b.tick(b, L.table_from(S.obs(S.hero, S.opp, 2), recursive=True))
check(early == 0 and b.stall_level > 0.8 and b.escape, "no pressure with 60 s left, full push with 3 s left (%.2f)" % b.stall_level)
b2 = brain("[Stalemate]\nleader_plays_safe = 1", 41)
b2.match_start(b2, "foe")
S.opp.life = 500
b2.tick(b2, L.table_from(S.obs(S.hero, S.opp, 2), recursive=True))
check(b2.stall_level == 0, "leader_plays_safe = 1: a side far ahead may run down the clock")

# ------------------------------------------------------------ 5. blocked hits do not reset the standoff timer
print("== 5. standoff timer ==")
b = brain("", 51)
b.match_start(b, "foe")
S = sim.Sim()
for t in range(1, 500):
    S.hero.mctype, S.hero.mctime = ("G", 1) if t % 20 == 0 else (None, 0)   # our attacks keep getting blocked
    S.opp.life -= 0.05                                                         # a little chip
    b.tick(b, L.table_from(S.obs(S.hero, S.opp, t), recursive=True))
check(b.stall > 400 and b.stall_level > 0, "blocked attacks and chip under 3%% are still a standoff (stall %d frames)" % b.stall)

# ------------------------------------------------------------ 6. shields / stances: do not hold guard forever
print("== 6. long attack states that never touch (shield, stance) ==")
b = brain("[Defense]\nblock_skill = 1", 61)
b.match_start(b, "foe")
S = sim.Sim()
S.opp.atk = dict(key="shield", su=2, rec=300, rng=0, dmg=0, cost=0, low=False, air=False)
S.opp.moveType, S.opp.stateNo = "A", 1500
S.opp.x = S.hero.x + 60
blocked, first_free = 0, None
for t in range(1, 200):
    S.opp.time = t
    bits, _ = b.tick(b, L.table_from(S.obs(S.hero, S.opp, t), recursive=True))
    if int(bits) & sim.B:
        blocked += 1
    elif first_free is None and t > 5:
        first_free = t
check(blocked < 80 and first_free is not None and first_free < 90, "guard is dropped after about max_block_frames (blocked %d frames, acting from frame %s)" % (blocked, first_free))
k = b.context(b, L.table_from(S.obs(S.hero, S.opp, 199), recursive=True))
check(k.oc == 9, "a long non-contact attack state gets its own context (shield/stance)")

# ------------------------------------------------------------ 7. built-in AI detection
print("== 7. built-in character AI ==")
b = brain("", 71)
b.match_start(b, "foe")
S = sim.Sim()
for t in range(1, 200):
    S.hero.stun = 1   # no control: the brain never asks for anything
    if t % 40 == 10:
        S.hero.moveType = "A"
    elif t % 40 == 20:
        S.hero.moveType = "I"
    b.tick(b, L.table_from(S.obs(S.hero, S.opp, t), recursive=True))
check(b.native_n >= 4 and "built-in-AI-attacks" in b.status_line(b), "attacks nobody asked for are counted and reported (%d)" % b.native_n)

# ------------------------------------------------------------ 8. engine: NativeAI modes
print("== 8. engine: NativeAI.mode ==")
SL = [dict(pn=1, name="Hero", ai=8, posX=300, **{"def": "chars/hero/hero.def"}), dict(pn=2, name="Foe", ai=6, posX=500, **{"def": "chars/foe/foe.def"})]
e = Env("[General]\napply_to = ai")
e.set_slots(SL)
e.G.RS = 2
e.step(120)
m1 = e.maps(1)
slot = e.L.eval("package.loaded['external.adaptive_ai.engine'].slots[1]")
check(m1.get("aai_on") == 1 and m1.get("aai_noai") == 1, "suppress (default): the built-in AI is switched off (aai_noai = 1)")
check(slot.brain and not slot.brain.observer and slot.ai_seen == 8, "although aiLevel() now reads 0, the slot stays CPU-controlled at level 8")
e2 = Env("[General]\napply_to = ai\n[NativeAI]\nmode = keep")
e2.set_slots(SL)
e2.G.RS = 2
e2.step(60)
check(e2.maps(1).get("aai_on") == 1 and e2.maps(1).get("aai_noai") == 0, "keep: Adaptive AI plays and the built-in AI is left on")
e3 = Env("[General]\napply_to = ai\n[char:hero_hero]\nNativeAI.mode = native")
e3.set_slots(SL)
e3.G.RS = 2
e3.step(60)
s3 = e3.L.eval("package.loaded['external.adaptive_ai.engine'].slots[1]")
check(e3.maps(1).get("aai_on", 0) == 0 and s3.brain and s3.brain.observer and e3.maps(2).get("aai_on") == 1,
      "native per character: Hero's own AI plays (watched and learned from), Foe is still driven by Adaptive AI")
e3.round_flow(True, 10)
check(any(f.startswith("adaptive_ai_hero_hero") for f in e3.files()), "the watched character still gets a profile")

# ------------------------------------------------------------ 9. engine: timer, Auto Guard option, round log
print("== 9. engine: timer, Auto Guard option, round log ==")
for units, per_frame in (("ticks", 1.0), ("seconds", 1 / 60)):
    e = Env("[General]\napply_to = ai")
    e.set_slots(SL)
    e.G.TIME_LEFT = 99 * 60 * per_frame
    e.G.RS = 2
    for _ in range(150):
        e.G.TIME_LEFT = e.G.TIME_LEFT - per_frame
        e.step(1)
    tl = e.L.eval("package.loaded['external.adaptive_ai.engine'].time_left")
    check(tl is not None and abs(tl - (99 * 60 - 150)) < 3, "timeRemaining() in %s is converted to frames left (%s)" % (units, tl))
e.G.OPTIONS["Options.AutoGuard"] = True
e.G.MATCHNO = 2
e.step(5)
e.G.RS = 2
e.step(20)
b = e.L.eval("package.loaded['external.adaptive_ai.engine'].slots[1].brain")
check(e.L.eval("package.loaded['external.adaptive_ai.engine'].ag_opt") is True and b.turtle >= 0.6, "Ikemen's Auto Guard option is read and assumed for the opponent")
e.G.TIME_LEFT = 0
e.round_flow(True, 5)
e.G.RS = 2
e.G.TIME_LEFT = 2000
e.step(30)
e.round_flow(False, 5)
csvp = os.path.join(e.tmp, "adaptive_ai_rounds.csv")
rows = open(csvp, encoding="utf-8").read().strip().splitlines() if os.path.exists(csvp) else []
check(len(rows) == 3 and rows[0].startswith("date,mode") and ",p1,timeout," in rows[1] and ",p2,ko," in rows[2],
      "round log: header, a time-out won by P1, a KO won by P2")
hero = e.L.eval("package.loaded['external.adaptive_ai.engine'].slots[1].brain")
check(hero.p.timeouts == 1 and hero.p.kos == 1, "the engine passes the cause to the brain (timeouts=%s kos=%s)" % (hero.p.timeouts, hero.p.kos))
sys.path.insert(0, os.path.join(sim.ROOT, "tools"))
import simulate
tot, chars = simulate.summarize(simulate.parse_rounds(open(csvp, encoding="utf-8").read()))
check(tot["rounds"] == 2 and tot["timeout"] == 1 and "hero_hero" in chars, "tools/simulate.py reads the engine's round log")

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
