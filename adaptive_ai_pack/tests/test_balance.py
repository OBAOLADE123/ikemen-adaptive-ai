"""Balance: ratings, handicaps, their effects, the damage option, scan estimates.   Run: python tests/test_balance.py
(Brain parts use the simulator; engine parts use the Ikemen API stub.)"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
import balance_eval
from ikemen_stub import Env

L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []
ENG = "package.loaded['external.adaptive_ai.engine']"


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def brain(extra="", seed=1):
    return L.eval("new_brain")(CFG + "\n" + extra, seed, "")


rate = L.eval("function(a, b, r) require('external.adaptive_ai.brain').rate_round(a, b, r) end")

# ------------------------------------------------------------ 1. handicap from rating, prior, manual values
print("== 1. handicap ==")
b = brain("")
check(b.hc == 0 and b.damage_mult(b) == 1, "a new character is average: no handicap, normal damage")
b.p.elo, b.p.elo_n = 1700, 100
b.compute_handicap(b)
check(abs(b.hc - 0.45) < 1e-6, "rating 1700 (fully trusted) -> handicap +0.45 at strength 0.9 (%.3f)" % b.hc)
check(abs(b.damage_mult(b) - (1 - 0.25 * 0.45)) < 1e-6, "Balance.damage 0.25 -> it deals %.0f%% damage" % (100 * b.damage_mult(b)))
b.p.elo = 2400
b.compute_handicap(b)
check(abs(b.hc - 0.7) < 1e-6, "auto handicap is capped at max_handicap (0.7)")
b2 = brain("[Balance]\nprior = 0.4")
b2.p.elo, b2.p.elo_n = 1500, 3
b2.compute_handicap(b2)
check(abs(b2.hc - 0.4 * (1 - 3 / 12)) < 1e-6, "until min_rounds, the scan estimate (prior) still counts (%.3f)" % b2.hc)
b3 = brain("[Balance]\nhandicap = -0.6")
check(abs(b3.hc + 0.6) < 1e-6 and b3.damage_mult(b3) > 1, "a fixed handicap is used as is (negative = helped, more damage)")
b4 = brain("[Balance]\nmode = manual")
b4.p.elo, b4.p.elo_n = 1900, 100
b4.compute_handicap(b4)
check(b4.hc == 0, "manual mode ignores ratings")
b5 = brain("[Balance]\nmode = off\nhandicap = 0.8")
check(b5.hc == 0 and b5.damage_mult(b5) == 1, "off means off, even with a handicap set")

# ------------------------------------------------------------ 2. ratings
print("== 2. ratings ==")
a, c = brain("", 2), brain("", 3)
rate(L.table_from([a]), L.table_from([c]), 1)
check(abs(a.p.elo - 1520) < 1e-6 and abs(c.p.elo - 1480) < 1e-6 and a.p.elo_n == 1, "equal characters: the winner gains 20, the loser drops 20")
a2, c2 = brain("[Balance]\nhandicap = 0.5", 4), brain("", 5)
rate(L.table_from([a2]), L.table_from([c2]), 1)
check(a2.p.elo - 1500 > 30, "a win while held back counts for more (+%.1f): ratings measure strength without the handicap" % (a2.p.elo - 1500))
t1, t2, foe = brain("", 6), brain("", 7), brain("", 8)
t2.p = t1.p            # the same character twice in one team
rate(L.table_from([t1, t2]), L.table_from([foe]), 0)
check(t1.p.elo_n == 1 and abs(t1.p.elo - 1480) < 1e-6, "a profile shared by two team members is rated once")
L.execute("PR = require('external.adaptive_ai.persist')")
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "p.aai").replace("\\", "/")
job = L.eval("PR.save_now")(a.p, path)
p2 = L.eval("function(p) local q = PR.load(p) return q end")(path)
check(job.ok and abs(p2.elo - a.p.elo) < 1e-3 and p2.elo_n == 1, "rating survives save/load")

# ------------------------------------------------------------ 3. what a handicap changes
print("== 3. effects ==")
h, n = brain("[Balance]\nhandicap = 0.7", 9), brain("", 10)
h.set_skill(h, 8)
n.set_skill(n, 8)
check(h.skill_base < n.skill_base * 0.75, "held back: slower reactions and decisions (skill %.2f vs %.2f)" % (h.skill_base, n.skill_base))
w = brain("[Balance]\nhandicap = -0.7", 11)
w.set_skill(w, 8)
check(w.skill_base > n.skill_base * 1.15, "helped: quicker (skill %.2f)" % w.skill_base)
S = sim.Sim()
o = L.table_from(S.obs(S.hero, S.opp, 1), recursive=True)
k = h.context(h, o)
drops = 0
act = next(x for x in h.actions.values() if x.cat == "normal")
for i in range(200):
    h.begin(h, act, o, k)
    drops += h.cancel_ok is False
check(60 < drops < 110, "held back at 0.7: about 42%% of combo links are dropped (%d/200)" % drops)
sup = [x for x in n.actions.values() if x.cat == "super"]
if sup:
    s_n = n.score(n, sup[0], o, k)
    s_h = h.score(h, sup[0], o, k)
    check(s_h < s_n - 0.3, "held back: supers are less attractive (%.2f vs %.2f)" % (s_h, s_n))

# ------------------------------------------------------------ 4. a stronger character, AI vs AI, sides alternating
print("== 4. strong (1.6x damage) vs normal, 30 matches ==")
res = {}
for label, extra in (("off", "[Balance]\nmode = off\ndamage = 0"), ("auto", "")):
    shares = []
    for seed in (900, 2100):
        wins, s, nm = balance_eval.run(30, extra, seed0=seed)
        shares += wins[10:]
    res[label] = sum(shares) / len(shares)
    print("   balance %-4s strong side wins %.0f%% of rounds after the first 10 matches" % (label, 100 * res[label]))
check(res["auto"] < res["off"] - 0.12, "balance makes the fight clearly less one-sided (%.0f%% -> %.0f%%)" % (100 * res["off"], 100 * res["auto"]))

# ------------------------------------------------------------ 5. engine
print("== 5. engine ==")
SL = [dict(pn=1, name="Hero", ai=8, posX=300, **{"def": "chars/hero/hero.def"}), dict(pn=2, name="Foe", ai=8, posX=500, **{"def": "chars/foe/foe.def"})]


def env(extra="", slots=SL):
    e = Env("[General]\napply_to = ai\n" + extra)
    e.set_slots(slots)
    e.G.RS = 2
    e.step(60)
    return e


def elo(e, pn):
    return e.L.eval(ENG + ".slots[%d].brain.p.elo" % pn)


e = env()
e.round_flow(True, 5)
check((elo(e, 1) or 1500) > 1500 and (elo(e, 2) or 1500) < 1500, "after an AI-vs-AI round the winner's rating rises, the loser's falls")
eh = env(slots=[dict(SL[0]), dict(SL[1], ai=0)])
eh.round_flow(True, 5)
check(eh.L.eval(ENG + ".slots[1].brain.p.elo") is None, "rounds with a human player are not rated")
ef = env("frozen_modes = versus")
ef.round_flow(True, 5)
check(ef.L.eval(ENG + ".slots[1].brain.p.elo") is None, "frozen modes are not rated")
em = env(slots=[dict(SL[0]), dict(SL[1], name="Hero", **{"def": "chars/hero/hero.def"})])
em.round_flow(True, 5)
check(em.L.eval(ENG + ".slots[1].brain.p.elo") is None, "mirror matches are not rated")
ed = Env("[General]\napply_to = ai\n[char:hero_hero]\nBalance.handicap = 0.6")
ed.set_slots(SL)
ed.G.RS = 1
ed.step(30)
m_intro = ed.maps(1).get("aai_atk")
ed.G.RS = 2
ed.step(60)
m_fight = ed.maps(1).get("aai_atk")
check(m_intro == 85 and m_fight == 0, "damage: 85%% handed over at the start of the round, then withdrawn (%s, %s)" % (m_intro, m_fight))
check(ed.maps(2).get("aai_atk", 0) == 0, "characters without a handicap are left alone")
eu = Env("[General]\napply_to = ai\n[Balance]\nhandicap = 0.6\n")
eu.set_slots([dict(SL[0], ai=0), dict(SL[1])])
eu.G.RS = 1
eu.step(30)
check(eu.maps(1).get("aai_atk", 0) == 0 and eu.maps(2).get("aai_atk") == 85, "a human-controlled character's damage is never changed")
st = e.L.eval(ENG + ".slots[1].brain").status_line(e.L.eval(ENG + ".slots[1].brain"))
check("rating=" in st and "handicap=" in st, "status shows rating and handicap")

# ------------------------------------------------------------ 6. scan estimate
print("== 6. scan estimate ==")
sys.path.insert(0, os.path.join(sim.ROOT, "tools"))
import aai_scan
base = dict(nm=10, pb=0.10, ps=6, pc=0.8, pp=1, pl=1.0)
pri = aai_scan.balance_priors({"avg1": dict(base), "avg2": dict(base, pb=0.11), "brute": dict(base, pb=0.3, pc=2.5, ps=3),
                               "weak": dict(base, pb=0.05, pc=0.1, ps=10), "empty": dict(base, nm=0, pb=0)})
check(pri["brute"] > 0.2 and pri["weak"] < -0.1 and "empty" not in pri, "big damage + many cancels -> held back, weak -> helped, empty scans ignored (%s)" % pri)

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
