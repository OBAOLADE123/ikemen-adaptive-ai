"""Does teaching by example work? A scripted 'player' plays the simulated character for a few matches while the AI
watches (Teach.mode records what it does); then the AI plays that character itself. Compared with a fresh AI and with
one that only watched with the older imitation learning (Teach.mode = off).
Run: python tests/teach_eval.py [seeds]"""
import os
import random
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import sim
import aai_scan as S
from sim import U, D, B, F, A, X, Y, QCF, DP


def sim_scan():
    steps = S.command_steps
    spec = [("a", 200, 45, 4, 0, 0.03), ("b", 210, 65, 7, 0, 0.05), ("x", 220, 90, 10, 0, 0.07), ("y", 230, 100, 14, 0, 0.10),
            ("~D, DF, F, x", 1000, 260, 14, 0, 0.06), ("~F, D, DF, y", 1100, 50, 3, 0, 0.09),
            ("~D, DF, F, D, DF, F, x", 3000, 200, 8, 1000, 0.25)]
    moves = []
    for i, (cmd, state, rng, su, cost, dmg) in enumerate(spec):
        moves.append(dict(id="sc_%d" % i, cmd=cmd, state=state, steps=steps(cmd), stance="S", cost=cost, co=0, rf=rng + 4, rb=5,
                          su=su, act=3, total=su + 20, y1=-60, y2=-20, dmg=dmg, hits=1, proj=1 if state == 1000 else 0,
                          aa=1 if state == 1100 else 0, anim=state, gain=0,
                          cat="super" if cost else ("special" if len(steps(cmd)) > 1 else "normal")))
    moves.append(dict(id="sc_ca", cmd="a", state=400, steps=[(18, "b", 0)], stance="SC", cost=0, co=0, rf=54, rb=5, su=6, act=3,
                      total=20, y1=-30, y2=-5, dmg=0.035, hits=1, proj=0, aa=0, anim=400, gain=0, cat="normal"))
    return dict(meta=dict(name="sim", life=1000, front=16, xscale=1, def_path="sim.def"), moves=moves, edges=[], notes=[])


class Teacher:
    """A decent human-like player for the simulated hero: fireballs at range, anti-airs, blocks, punishes, sweeps."""
    def __init__(self, rng):
        self.rng, self.q = rng, []

    def act(self, s, me, op):
        if self.q:
            return self.q.pop(0)
        if me.atk or me.stun:
            return 0
        d, r = s.dist(), self.rng.random()
        if op.stateType == "A" and d < 90:
            self.q = [D, D | F, Y]
            return F
        if op.atk and op.atk_t < op.atk["su"] and d < op.atk["rng"] + 30:
            return B
        if op.atk and d < 70 and op.atk_t >= op.atk["su"]:
            return X if r < 0.7 else B                  # punish the recovery
        if me.power >= 1000 and 120 < d < 200 and r < 0.3:
            self.q = [D | F, F, D, D | F, F, X]
            return D
        if 120 < d < 260 and r < 0.25:
            self.q = [D | F, F, X]
            return D
        if d <= 55 and r < 0.4:
            return D | A
        if 55 < d <= 95 and r < 0.25:
            return X
        if d > 260:
            return F
        return 0 if r < 0.7 else B


def teach(L, b, kind, seed, matches):
    for m in range(matches):
        s = sim.Sim(seed=seed * 100 + m)
        bot = sim.Bot(kind, random.Random(seed * 31 + m))
        t = Teacher(random.Random(seed * 17 + m))
        b.match_start(b, kind)
        cmds = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
        tt = hw = ow = played = 0
        while hw < 2 and ow < 2 and played < 4:
            played += 1
            s.start_round(); b.reset_round(b); t.q = []
            for fr in range(900):
                tt += 1
                b.tick_observer(b, L.table_from(s.obs(s.hero, s.opp, tt), recursive=True))
                sim.step_both(s, t.act(s, s.hero, s.opp), cmds, bot.act(s, s.opp, s.hero), bot.cmds, tt)
                if s.hero.life <= 0 or s.opp.life <= 0:
                    break
            res = "win" if s.opp.life < s.hero.life else ("loss" if s.hero.life < s.opp.life else "draw")
            hw += res == "win"; ow += res == "loss"
            b.round_end(b, res)
        yield hw > ow


def band(d):
    return "close" if d < 60 else "mid" if d < 120 else "far"


def style_gap(a, b):
    """how differently two players spend their free decisions (with control, not cancels): mean over distance bands of the total variation distance
    between their action shares (0 = same habits, 1 = nothing in common)"""
    gaps = []
    for bd in ("close", "mid", "far"):
        x, y = a.get(bd, {}), b.get(bd, {})
        nx, ny = sum(x.values()), sum(y.values())
        if nx < 3 or ny < 3:
            continue
        ids = set(x) | set(y)
        gaps.append(0.5 * sum(abs(x.get(i, 0) / nx - y.get(i, 0) / ny) for i in ids))
    return statistics.mean(gaps) if gaps else 1.0


def tally(hist, d, aid):
    if aid in ("wait", None):
        return
    hist.setdefault(band(d), {})
    hist[band(d)][aid] = hist[band(d)].get(aid, 0) + 1


def trial(L, scan, cfg, kind, seed, watch, teach_mode, play=4, teacher_hist=None):
    b = L.eval("new_brain")(cfg + "\n[Teach]\nmode = %s\n" % teach_mode, seed, "")
    b.set_scan(b, scan)
    # what the teacher did, as the AI's own action ids (recorded by watching, Teach on or off)
    th = {}
    rec = L.eval("""function(b, f)
        local orig = b.teach_store
        b.teach_store = function(self, ft, id, t) f(ft.d, id) return orig(self, ft, id, t) end
    end""")
    rec(b, lambda d, aid: tally(th, d, aid))
    if teach_mode == "off" and watch:     # still observe what the teacher does, without storing it for the AI
        L.eval("function(b) b.c.teach.mode = 'record' b.c.teach.weight = 0 end")(b)
    tw = list(teach(L, b, kind, seed, watch)) if watch else []
    if teach_mode == "off" and watch:
        L.eval("function(b) b.c.teach.mode = 'off' end")(b)
    ah = {}
    L.eval("""function(b, f)
        local orig = b.begin
        b.begin = function(self, a, o, k) if o.me.ctrl then f(o.dist, a.id) end return orig(self, a, o, k) end
    end""")(b, lambda d, aid: tally(ah, d, aid))
    wins = 0
    for i in range(play):
        hw, ow = sim.run_match(L, b, kind, seed * 10 + i)
        wins += hw > ow
    if teacher_hist is not None:
        teacher_hist.update(th)
    return wins / max(1, play), (sum(tw) / len(tw) if tw else None), b.teach_count(b), int(b.teach_n or 0), th, ah


def main(seeds=8):
    L = sim.make_lua()
    path = os.path.join(tempfile.mkdtemp(), "sim.scan")
    S.write_scan(sim_scan(), path)
    scan = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]
    cfg = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
    out = {}
    for kind in ("spam_heavy", "rusher", "jumper"):
        ref = {}
        for sd in range(1, seeds + 1):   # the teacher's habits for this opponent, for the style comparison
            ref[sd] = trial(L, scan, cfg, kind, sd, 3, "off", play=0)[4]
        for label, watch, tm in (("fresh AI", 0, "off"), ("watched 3 matches, imitation only", 3, "off"),
                                 ("watched 3 matches, Teach on", 3, "auto")):
            r = [trial(L, scan, cfg, kind, sd, watch, tm) for sd in range(1, seeds + 1)]
            wr = statistics.mean(x[0] for x in r)
            gap = statistics.mean(style_gap(ref[sd], x[5]) for sd, x in zip(range(1, seeds + 1), r))
            out[(kind, label)] = (wr, gap)
            print("%-11s %-34s wins %3.0f%%  style gap to the teacher %.2f%s" % (
                kind, label, 100 * wr, gap,
                ("   (%d cases, copied %d times)" % (statistics.mean(x[2] for x in r), statistics.mean(x[3] for x in r))) if tm == "auto" else ""),
                flush=True)
    return out


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
