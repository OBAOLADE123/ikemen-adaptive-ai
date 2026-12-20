"""Run with:  python tests/evaluate.py      (needs: pip install lupa)

Validates the Lua brain (under Lua 5.1, same as Ikemen GO) in a simulated fight.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim

CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
KINDS = ["rusher", "spam_heavy", "turtle", "jumper"]
LIVE = {"st_a", "st_b", "st_x", "st_y", "cr_a", "qcf_x", "dp_y", "qcf_qcf_x", "air_a"}


def new_brain(L, extra="", seed=1, prof=""):
    return L.eval("new_brain")(CFG + "\n" + extra, seed, prof)


def play(L, b, kinds, n, seed0, log=None):
    wins = 0
    for i in range(n):
        k = kinds[i % len(kinds)]
        hw, ow = sim.run_match(L, b, k, seed0 + i)
        wins += hw > ow
    return wins / n


def winrate_by_kind(L, b, n_per, seed0):
    out = {}
    for k in KINDS:
        out[k] = play(L, b, [k], n_per, seed0 + hash(k) % 1000)
    return out


def spam_stats(L, b):
    """Collect decision ids through the brain's own logger and measure repetition."""
    seq = []
    b.logf = lambda s: seq.append(s.split()[1])
    return seq


def main():
    L = sim.make_lua()
    t0 = time.time()
    N = 12
    print("== 1. learning vs random baseline (win rate over %d matches per opponent) ==" % N)
    base = new_brain(L, "[Learning]\nenabled = 0\nexploration = 1\nmin_exploration = 1\nexploration_decay = 1", seed=5)
    rb = winrate_by_kind(L, base, N, 1000)

    ad = new_brain(L, seed=11)
    fresh = winrate_by_kind(L, ad, 5, 2000)  # first 6 matches per opponent, learning as it goes
    # train on a mixed schedule
    for rep in range(8):
        play(L, ad, KINDS, 12, 3000 + rep * 100)
    trained = winrate_by_kind(L, ad, N, 9000)
    print("%-12s %9s %9s %9s" % ("opponent", "random", "early", "trained"))
    for k in KINDS:
        print("%-12s %8.0f%% %8.0f%% %8.0f%%" % (k, rb[k] * 100, fresh[k] * 100, trained[k] * 100))
    avg = lambda d: sum(d.values()) / len(d) * 100
    print("%-12s %8.0f%% %8.0f%% %8.0f%%" % ("AVERAGE", avg(rb), avg(fresh), avg(trained)))

    print("\n== 2. move discovery (live moves of the fake character: %s) ==" % ", ".join(sorted(LIVE)))
    P = ad.p.macros
    alive = {k for k, m in P.items() if not m.dead and m.uses > 0 and (m.hits or 0) > 0 and m.state}
    hit_live = {k for k in alive if k in LIVE}
    print("found working:", sorted(hit_live))
    print("missed:       ", sorted(LIVE - hit_live))
    dead_n = sum(1 for k, m in P.items() if m.dead)
    print("macros flagged dead/alias: %d of %d tried" % (dead_n, len(list(P.keys()))))
    for k in ("st_c", "st_z", "qcb_x", "fw_x", "throw_Fy"):
        m = P[k]
        print("  %-10s dead=%s alias=%s" % (k, bool(m.dead) if m else None, m.alias if m else None))

    print("\n== 3. anti-spam (trained brain, 6 matches per opponent) ==")
    seq = spam_stats(L, ad)
    for k in KINDS:
        play(L, ad, [k], 5, 12000)
    ad.logf = None
    attacks = [s for s in seq if s not in ("wait", "walk_f", "walk_b", "dash_f", "dash_b", "jump_n", "jump_f", "jump_b", "air_f", "air_b")]
    run = best = 1
    for a, b2 in zip(seq, seq[1:]):  # truly consecutive decisions
        run = run + 1 if a == b2 and a in set(attacks) else 1
        best = max(best, run)
    worst_share = 0
    for i in range(0, len(attacks) - 12):
        w = attacks[i:i + 12]
        worst_share = max(worst_share, max(w.count(x) for x in set(w)) / 12)
    from collections import Counter
    top = Counter(attacks).most_common(3)
    print("decisions=%d attack-decisions=%d  longest identical run=%d (limit %d)  worst 12-window share=%.0f%%" % (
        len(seq), len(attacks), best, int(ad.c.antispam.max_consecutive), worst_share * 100))
    print("most used attacks:", [(a, round(c / len(attacks) * 100)) for a, c in top])

    print("\n== 4. resource management ==")
    sup = P["qcf_qcf_x"]
    if sup:
        print("super qcf_qcf_x: uses=%s hits=%s whiffs=%s measured cost=%s" % (sup.uses, sup.hits, sup.whiffs, sup.cost))
    else:
        print("super qcf_qcf_x was never attempted")
    for pol in ("never", "always", "smart"):
        b = new_brain(L, "[Resources]\nsuper_policy = %s" % pol, seed=21)
        seq2 = []
        b.logf = lambda s, seq2=seq2: seq2.append(s.split()[1])
        play(L, b, KINDS, 12, 20000)
        print("  policy %-6s -> super attempts: %d" % (pol, sum(1 for s in seq2 if s.startswith("qcf_qcf") or s.startswith("qcb_qcb"))))

    print("\n== 5. persistence ==")
    blob = L.eval("dump")(ad)
    again = new_brain(L, seed=11, prof=blob)
    print("serialized %d bytes; reloaded matches=%d rounds=%d macros=%d" % (
        len(blob), again.p.matches, again.p.rounds, len(list(again.p.macros.keys()))))
    wr = play(L, again, KINDS, 12, 30000)
    print("win rate right after reload: %.0f%%" % (wr * 100))
    print("\nelapsed %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
