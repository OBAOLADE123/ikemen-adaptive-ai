"""Sparring (v4.1): against people the AI stays a little better than you instead of running away from you.
Run: python tests/test_sparring.py

From the Discord: "I hope it doesn't turn out like CBR where the AI gets too good to the point of you having to reset
often. As a player, it should be better than you to learn from, it should also take your weak points and run with it."
Balance only measured characters against each other (CPU vs CPU); against a person, what it learned only ever added
up. Now every character keeps its own handicap against people, moved after each round against one toward winning
Sparring.target (60%) of them, and (Sparring.own_profile) learns what works against a person's character apart from
what works against that character as a CPU.
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
from ikemen_stub import Env

L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []
ENG = "package.loaded['external.adaptive_ai.engine']"


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def brain(extra="", seed=1):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.match_start(b, "foe")
    return b


# ------------------------------------------------------------ 1. the handicap against people
print("== 1. handicap ==")
b = brain()
b.p.elo, b.p.elo_n = 1800, 100
b.compute_handicap(b)
hb = b.hc
check(hb > 0.5, "CPU vs CPU: Balance decides as before (rating 1800 -> %+.2f)" % hb)
b.set_vs_human(b, True)
check(b.hc == 0 and b.damage_mult(b) == 1, "against a person: its own handicap against people (none yet), not Balance's")
b.round_end(b, "win", "ko")
check(abs(b.p.spar_h - 0.12 * (1 - 0.6)) < 1e-9 and b.p.spar_n == 1 and abs(b.hc - b.p.spar_h) < 1e-9,
      "a round won against a person: holds back a little more (%+.3f)" % b.p.spar_h)
b.round_end(b, "loss", "ko")
check(abs(b.p.spar_h - 0.12 * (0.4 - 0.6)) < 1e-9, "a round lost: holds back less, here helped a little (%+.3f)" % b.p.spar_h)
check(b.damage_mult(b) > 1, "... with the damage scaling of Sparring.damage (x%.3f)" % b.damage_mult(b))
b.set_vs_human(b, False)
check(abs(b.hc - hb) < 1e-9, "back against a CPU: Balance's handicap again (%+.2f)" % b.hc)
n = b.p.spar_n
b.round_end(b, "win", "ko")
check(b.p.spar_n == n, "CPU rounds do not move the handicap against people")
st = b.status_line(b)
check("vs-people=no handicap -0.02 after 2 round(s), won 50%" in st, "status line: " + st[st.find("vs-people"):][:60])
b.p.spar_h = 5
b.set_vs_human(b, True)
check(abs(b.hc - 0.8) < 1e-9, "capped at Sparring.max_handicap (0.8)")
bo = brain("[Sparring]\nmode = off")
bo.p.elo, bo.p.elo_n = 1800, 100
bo.set_vs_human(bo, True)
bo.round_end(bo, "win", "ko")
check(abs(bo.hc - hb) < 1e-9 and not bo.p.spar_n, "Sparring.mode = off: Balance's handicap, nothing recorded")
bm = brain("[Balance]\nhandicap = 0.3")
bm.set_vs_human(bm, True)
bm.round_end(bm, "win", "ko")
check(abs(bm.hc - 0.3) < 1e-9 and not bm.p.spar_n, "a handicap set by hand (Balance.handicap, Roster tab) stays in force")
bf = brain()
bf.set_vs_human(bf, True)
bf.frozen = True
bf.round_end(bf, "win", "ko")
check(not bf.p.spar_n, "frozen modes (training) do not move it")

# ------------------------------------------------------------ 2. it settles where it was asked to
print("== 2. a player who improves, an AI that learns ==")
# a model of the fight: the AI's chance of winning a round falls with its handicap; it starts far stronger than the
# player (it has learned a lot) and keeps getting stronger, the player gets better too
rng = random.Random(4)
b = brain()
b.set_vs_human(b, True)
wins, log = [], []
for i in range(400):
    edge = 0.35 + 0.0006 * i - 0.0004 * i          # AI learns, the player learns (a little slower)
    pwin = min(0.97, max(0.03, 0.5 + edge - 0.75 * b.hc))
    r = "win" if rng.random() < pwin else "loss"
    wins.append(r == "win")
    b.round_end(b, r, "ko")
    log.append(b.hc)
first, last = sum(wins[:20]) / 20, sum(wins[200:]) / 200
check(first > 0.6, "starting with no handicap it won %.0f%% of its first 20 rounds against the player" % (100 * first))
check(0.52 <= last <= 0.68, "after that it settles at about Sparring.target: %.0f%% of rounds 200-400 (target 60%%)"
      % (100 * last))
check(0.3 < log[-1] <= 0.8, "holding back %+.2f by then" % log[-1])
b2 = brain("[Sparring]\ntarget = 0.5")
b2.set_vs_human(b2, True)
w2 = []
for i in range(400):
    pwin = min(0.97, max(0.03, 0.85 - 0.75 * b2.hc))
    r = "win" if rng.random() < pwin else "loss"
    w2.append(r == "win")
    b2.round_end(b2, r, "ko")
check(0.42 <= sum(w2[200:]) / 200 <= 0.58, "target 0.5: an even fight (%.0f%%)" % (100 * sum(w2[200:]) / 200))
b3 = brain()
b3.set_vs_human(b3, True)
w3 = []
for i in range(300):
    pwin = min(0.97, max(0.03, 0.25 - 0.75 * b3.hc))   # the player is much better than the AI
    r = "win" if rng.random() < pwin else "loss"
    w3.append(r == "win")
    b3.round_end(b3, r, "ko")
check(b3.hc < -0.3 and sum(w3[150:]) / 150 > 0.4, "against a far better player it gets help (%+.2f) and wins %.0f%%"
      % (b3.hc, 100 * sum(w3[150:]) / 150))

# ------------------------------------------------------------ 3. in a match (Ikemen API stub)
print("== 3. in a match ==")
e = Env()
e.set_slots([dict(pn=1, name="Hero", ai=8, posX=200), dict(pn=2, name="You", ai=0, posX=500)])
e.G.RS = 2
e.step(40)
br = e.L.eval("function() local s = %s.slots[1] return s and s.brain end" % ENG)()
check(br is not None and br.vs_human, "an AI facing a person knows it")
check(br.opp_name == "you_x_x", "and learns what works against the person apart (opponent 'you_x_x': %s)" % br.opp_name)
e.round_flow(won_by_side1=True)
check(br.p.spar_n == 1 and br.p.spar_h > 0, "a round won against the person moved its handicap against people (%+.3f)"
      % br.p.spar_h)
check((br.p.elo_n or 0) == 0, "and is not a rated round for Balance (CPU vs CPU only)")
e2 = Env()
e2.set_slots([dict(pn=1, name="Hero", ai=8, posX=200), dict(pn=2, name="Foe", ai=8, posX=500)])
e2.G.RS = 2
e2.step(40)
br2 = e2.L.eval("function() local s = %s.slots[1] return s and s.brain end" % ENG)()
check(br2 is not None and not br2.vs_human and br2.opp_name == "x_x", "CPU vs CPU: unchanged (opponent 'x_x')")
e2.round_flow(won_by_side1=True)
check(not br2.p.spar_n, "... and no handicap against people")

# ------------------------------------------------------------ 4. an existing config gets the new settings
import re
import shutil
import tempfile
sys.path.insert(0, os.path.join(sim.ROOT, "tools"))
import aai_cfg
d = tempfile.mkdtemp()
old = re.sub(r"\n\[Sparring\].*?(?=\n\[Learning\])", "", CFG, flags=re.S).replace("strength = 0.9", "strength = 0.5")
open(os.path.join(d, "u.cfg"), "w", encoding="utf-8").write(old)
added = aai_cfg.upgrade_cfg(os.path.join(d, "u.cfg"), os.path.join(sim.ROOT, "adaptive_ai.default.cfg"))
new = open(os.path.join(d, "u.cfg"), encoding="utf-8").read()
check("Sparring.mode" in added and "strength = 0.5" in new, "updating adds [Sparring] and keeps the user's own values")
check("; Every character keeps a handicap of its own against people" in new,
      "... with the whole explanation above each new setting (only its last line was copied before)")
shutil.rmtree(d, ignore_errors=True)

print("\n%d/%d passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
