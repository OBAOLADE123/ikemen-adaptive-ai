"""Does a character scan speed up learning? Early win rate (first 4 matches) with and without it, simulated character."""
import os, statistics, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import sim, aai_scan as S

def sim_scan():
    def steps(cmd): return S.command_steps(cmd)
    spec = [("a", 200, "S", 45, 4, 0, 0.03, 0, 0), ("b", 210, "S", 65, 7, 0, 0.05, 0, 0), ("x", 220, "S", 90, 10, 0, 0.07, 0, 0),
            ("y", 230, "S", 100, 14, 0, 0.10, 0, 0), ("~D, DF, F, x", 1000, "S", 260, 14, 0, 0.06, 1, 0),
            ("~F, D, DF, y", 1100, "S", 50, 3, 0, 0.09, 0, 1), ("~D, DF, F, D, DF, F, x", 3000, "S", 200, 8, 1000, 0.25, 0, 0)]
    moves = []
    for i, (cmd, state, stance, rng, su, cost, dmg, proj, aa) in enumerate(spec):
        moves.append(dict(id="sc_%d" % i, cmd=cmd, state=state, steps=steps(cmd), stance=stance, cost=cost, co=0, rf=rng + 4, rb=5,
                          su=su, act=3, total=su + 20, y1=-60, y2=-20, dmg=dmg, hits=1, proj=proj, aa=aa, anim=state, gain=0,
                          cat="super" if cost else ("special" if len(steps(cmd)) > 1 else "normal")))
    moves.append(dict(id="sc_ca", cmd="a", state=400, steps=steps("a"), stance="SC", cost=0, co=0, rf=54, rb=5, su=6, act=3, total=20,
                      y1=-30, y2=-5, dmg=0.035, hits=1, proj=0, aa=0, anim=400, gain=0, cat="normal"))
    moves[-1]["steps"] = [(18, "b", 0)]
    moves.append(dict(id="sc_air", cmd="a", state=600, steps=steps("a"), stance="A", cost=0, co=0, rf=49, rb=5, su=5, act=3, total=15,
                      y1=-50, y2=-10, dmg=0.04, hits=1, proj=0, aa=0, anim=600, gain=0, cat="normal"))
    return dict(meta=dict(name="sim", life=1000, front=16, xscale=1, def_path="sim.def"), moves=moves, edges=[], notes=[])

L = sim.make_lua()
path = os.path.join(tempfile.mkdtemp(), "sim.scan")
S.write_scan(sim_scan(), path)
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
load = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")
scan = load(path)[0]

def trial(use, extra, seed):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    if use: b.set_scan(b, scan)
    wins = 0
    for i in range(4):
        hw, ow = sim.run_match(L, b, "spam_heavy", seed * 10 + i)
        wins += hw > ow
    return wins / 4, len(b.actions)

if __name__ == "__main__":
    for label, use, extra in (("no scan", False, ""), ("scan, hint mode", True, "[Scan]\nmode = hint\n"), ("scan, auto (default)", True, "")):
        r = [trial(use, extra, s) for s in range(1, 13)]
        print("%-22s first-4-match win rate vs the hardest opponent: %3.0f%%   (%d actions to choose from)" % (label, 100 * statistics.mean(x[0] for x in r), r[0][1]), flush=True)
