"""How often do rounds end on the timer instead of a KO?   python tests/stalemate_eval.py [matches]

Scenarios (60-second rounds, real timer passed to the brain, throws and modern chip rules on):
  duel_autoguard  AI vs AI, both sides with Ikemen-style Auto Guard (the case reported by users)
  duel_normal     AI vs AI without Auto Guard (must not get worse)
  duel_shield     AI vs AI where side 2 has a barrier move that soaks attacks
  vs_autoguard    AI vs a bot that guards everything automatically and rarely attacks
  vs_shield       AI vs a bot that keeps raising a counter-shield and blocks otherwise
Each scenario trains fresh brains over the matches, so later matches show what the AI learned.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
ROUND = 3600
SHIELD_CMDS = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super", "shield"}


def summarize(rounds):
    n = len(rounds)
    to = sum(1 for r in rounds if r[1] == "timeout")
    avg = sum(r[2] for r in rounds) / max(1, n) / 60
    return n, to, avg


def scenario(name, n, extra="", seed0=100):
    L = sim.make_lua()
    mk = L.eval("new_brain")
    early, late = [], []
    t0 = time.time()
    for i in range(n):
        if name.startswith("duel"):
            if i == 0:
                b1, b2 = mk(CFG + "\n" + extra, seed0 + 1, ""), mk(CFG + "\n" + extra, seed0 + 2, "")
            ag = (True, True) if name == "duel_autoguard" else (False, False)
            if name == "duel_shield":   # side 2 owns a barrier move (qcb + z) and both AIs fight normally
                rs = sim.run_timed_duel(L, b1, b2, seed0 + i, ROUND, autoguard=ag, cmds2=SHIELD_CMDS)
            else:
                rs = sim.run_timed_duel(L, b1, b2, seed0 + i, ROUND, autoguard=ag)
        else:
            if i == 0:
                b1 = mk(CFG + "\n" + extra, seed0 + 1, "")
            kind = "autoguard" if name == "vs_autoguard" else "shield"
            rs = sim.run_timed_bot(L, b1, kind, seed0 + i, ROUND, autoguard=(False, kind == "autoguard"))
        (early if i < n // 2 else late).extend(rs)
    e, l = summarize(early), summarize(late)
    allr = early + late
    w = sum(1 for r in allr if r[0] == "win")
    print("%-15s first half: %2d/%2d rounds timed out (avg %4.1fs)   second half: %2d/%2d timed out (avg %4.1fs)   side-1 round wins %d/%d   [%.0fs]"
          % (name, e[1], e[0], e[2], l[1], l[0], l[2], w, len(allr), time.time() - t0), flush=True)
    return (e[1] + l[1]) / max(1, e[0] + l[0])


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    extra = sys.argv[2].replace("\\n", "\n") if len(sys.argv) > 2 else ""
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else ["duel_autoguard", "duel_normal", "duel_shield", "vs_autoguard", "vs_shield"]
    for nm in names:
        scenario(nm, n, extra)
