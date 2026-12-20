"""End to end through engine.lua: simulator -> Ikemen API stub -> brain -> Maps -> inputs -> simulator.
Slot 1 (P1) is AI controlled; the P2 bot is the scripted opponent (its slot is human-controlled, ai = 0)."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
from ikemen_stub import Env

BITS = {"aai_u": sim.U, "aai_d": sim.D, "aai_bk": sim.B, "aai_fw": sim.F, "aai_a": sim.A, "aai_b": sim.Bt, "aai_c": sim.C,
        "aai_x": sim.X, "aai_y": sim.Y, "aai_z": sim.Z, "aai_s": sim.S}
e = Env("[General]\napply_to = ai")
S = sim.Sim(seed=3)
bot = sim.Bot("rusher", random.Random(3))
cmds = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
used = wins = 0
for match in range(4):
    e.G.MATCHNO = match + 1
    hw = ow = 0
    for rnd in range(3):
        S.start_round()
        for fr in range(700):
            if "slots_ready" not in globals():
                e.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=8, posX=300),
                             dict(pn=2, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=500)])
                slots_ready = True
            for pn, a, b in ((1, S.hero, S.opp), (2, S.opp, S.hero)):
                v = S.obs(a, b, 0)
                st = e.G.STATE[pn]
                for k, val in v["me"].items():
                    if k not in ("name",):
                        st[k] = val
                st["dist"] = v["dist"]
                st["posX"] = a.x
                st["pn"] = pn
            e.G.RS = 2
            e.step()
            m = e.G.MAPS[1]
            bits = sum(v for k, v in BITS.items() if m[k] == 1) if m and m["aai_on"] == 1 else 0
            used += bool(bits)
            S.step_fighter(S.hero, S.opp, bits, cmds)
            S.step_fighter(S.opp, S.hero, bot.act(S, S.opp, S.hero), bot.cmds)
            if S.hero.life <= 0 or S.opp.life <= 0:
                break
        won = S.opp.life < S.hero.life
        hw += won; ow += (not won and S.hero.life < S.opp.life)
        e.G.STATE[1]["won"] = won; e.G.STATE[2]["won"] = not won
        e.G.RS = 3; e.step(3); e.G.RS = 0; e.step(1)
        if hw == 2 or ow == 2:
            break
    wins += hw > ow
files = e.files()
print("matches won %d/4, frames with AI input: %d" % (wins, used))
print("files:", files)
assert wins >= 3, "AI should beat the rusher"
assert used > 500 and "adaptive_ai_hero_hero.aai" in files and "adaptive_ai_hero_hero.txt" in files
assert "adaptive_ai_rusher_rusher.aai" in files, "the human-controlled P2 is watched (observer profile)"
# observer and teaching off -> a human-controlled character gets no profile
e2 = Env("[Learning]\nobserve_humans = 0\n[Teach]\nmode = use")
e2.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=8, posX=300), dict(pn=2, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=500)])
e2.G.RS = 2
e2.step(60)
e2.round_flow(True, 10)
assert not any("rusher" in f for f in e2.files()), "observe_humans = 0 and Teach.mode = use must not create a profile for human characters"
print("ENGINE END-TO-END OK")
