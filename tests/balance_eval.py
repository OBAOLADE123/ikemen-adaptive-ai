"""How one-sided is a fight between a much stronger and a normal character, with and without Balance?
python tests/balance_eval.py [matches]

The 'strong' character deals 1.6x damage (think: a character with huge damage and long combos). Both are AI-controlled,
sides alternate every match, ratings are updated every round the way the engine does it."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
ROUND = 2400   # 40-second rounds keep this quick


def run(n, extra, strong_mul=1.6, seed0=900, verbose=False):
    L = sim.make_lua()
    mk = L.eval("new_brain")
    rate = L.eval("function(a, b, r) require('external.adaptive_ai.brain').rate_round({a}, {b}, r) end")
    strong, normal = mk(CFG + "\n" + extra, seed0 + 1, ""), mk(CFG + "\n" + extra, seed0 + 2, "")
    wins = []          # per match: strong side's share of rounds
    for i in range(n):
        flip = i % 2 == 1
        b1, b2 = (normal, strong) if flip else (strong, normal)
        S = sim.Sim(seed=seed0 + i, throws=True)
        (S.opp if flip else S.hero).dmul = strong_mul
        b1.side, b2.side = "p1", "p2"
        b1.match_start(b1, "p2")
        b2.match_start(b2, "p1")
        cmds = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
        st = {"t": 0}

        def step():
            st["t"] += 1
            t = st["t"]
            x1, _ = b1.tick(b1, L.table_from(S.obs(S.hero, S.opp, t), recursive=True))
            x2, _ = b2.tick(b2, L.table_from(S.obs(S.opp, S.hero, t), recursive=True))
            sim.step_both(S, int(x1), cmds, int(x2), cmds, t)

        def finish(r):
            if r is None:
                b1.reset_round(b1); b2.reset_round(b2)
                S.hero.amul, S.opp.amul = b1.damage_mult(b1), b2.damage_mult(b2)
                return
            res, cause = r
            b1.round_end(b1, res, cause)
            b2.round_end(b2, {"win": "loss", "loss": "win", "draw": "draw"}[res], cause)
            rate(b1, b2, {"win": 1, "loss": 0, "draw": 0.5}[res])

        rounds = sim._timed_rounds(L, S, step, finish, ROUND)
        sw = sum(1 for r in rounds if (r[0] == "win") != flip and r[0] != "draw")
        wins.append(sw / max(1, len(rounds)))
        if verbose:
            print("  match %2d strong won %d/%d rounds  rating strong %4.0f normal %4.0f  handicap strong %+.2f normal %+.2f"
                  % (i + 1, sw, len(rounds), strong.p.elo or 1500, normal.p.elo or 1500, strong.hc, normal.hc))
    return wins, strong, normal


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    only = sys.argv[2] if len(sys.argv) > 2 else None
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 900
    configs = (("balance off", "[Balance]\nmode = off\ndamage = 0"), ("auto (default)", ""), ("auto, behaviour only", "[Balance]\ndamage = 0"),
               ("auto + damage 0.3", "[Balance]\ndamage = 0.3"), ("max1 behaviour only", "[Balance]\ndamage = 0\nmax_handicap = 1"),
               ("max1 + damage 0.25", "[Balance]\ndamage = 0.25\nmax_handicap = 1"), ("max07 + damage 0.25", "[Balance]\ndamage = 0.25\nmax_handicap = 0.7"))
    for label, extra in configs:
        if only and only not in label:
            continue
        w, s, nm = run(n, extra, seed0=seed)
        a, b = w[: n // 3], w[n // 3:]
        print("%-18s strong side wins %3.0f%% of rounds (first third %3.0f%%, rest %3.0f%%)  final rating %4.0f vs %4.0f, handicap %+.2f / %+.2f"
              % (label, 100 * sum(w) / len(w), 100 * sum(a) / len(a), 100 * sum(b) / len(b), s.p.elo or 1500, nm.p.elo or 1500, s.hc, nm.hc), flush=True)
