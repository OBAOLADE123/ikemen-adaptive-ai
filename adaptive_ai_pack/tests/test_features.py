"""Tests for: team modes, saving, demo/frozen modes, profiles, per-side config, movelist.  Run: python tests/test_features.py"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import tempfile
import sim
import make_sample_movelist  # writes the sample movelist
from ikemen_stub import Env
ML_PATH = os.path.join(tempfile.gettempdir(), "ml_sample.txt")
import aai_movelist

OK = []
def check(cond, msg):
    print(("PASS  " if cond else "FAIL  ") + msg)
    OK.append(bool(cond))

def slot(pn, name, d, **kw):
    return dict(pn=pn, name=name, **{"def": d}, **kw)

# ---------------------------------------------------------------- 1. team modes (randomtest-like)
print("== 1. team modes: simul 2v2 / tag / turns, randomtest game mode ==")
e = Env()
e.G.MODE = "randomtest"
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500),
             slot(3, "Chun", "chars/chun/chun.def", posX=320), slot(4, "Guile", "chars/guile/guile.def", posX=520)])
e.round_flow(True, frames=40)
check(len(e.files()) == 8, "simul 2v2: all 4 characters get their own .aai and .txt (%s)" % e.files())
check(e.maps(1).get("aai_on") == 1 and e.maps(4).get("aai_on") == 1, "inputs published for all four slots")

e = Env()
e.G.MODE = "randomtest"
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500),
             slot(3, "Chun", "chars/chun/chun.def", posX=300, standby=True), slot(4, "Guile", "chars/guile/guile.def", posX=500, standby=True)])
e.round_flow(True, frames=40)
fl = e.files()
check(len(fl) == 4 and not any("chun" in f or "guile" in f for f in fl), "tag/turns: benched characters create no profile (%s)" % fl)
check(e.maps(3).get("aai_on", 0) in (0, None) or e.maps(3).get("aai_on") == 0, "benched character gets no AI input")

# partner tags in: the bench swap happens inside the same match and the newcomer fights
e.G.STATE[1]["standby"] = True; e.G.STATE[3]["standby"] = False
e.G.STATE[1]["alive"] = False
e.G.RS = 2
e.step(40)
for pn in list(e.G.STATE.keys()): e.G.STATE[pn]["won"] = (e.G.STATE[pn]["teamSide"] == 1)
e.G.RS = 3; e.step(3)
fl = e.files()
check(any("chun" in f for f in fl), "tagged-in partner is learned and saved (%s)" % [f for f in fl if 'chun' in f])
check(any("ryu" in f for f in fl), "the KO'd/benched character's earlier learning is kept")

# ---------------------------------------------------------------- 2. saving
print("\n== 2. saving / identity ==")
e = Env()
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.round_flow(True, 30)
before = e.files()
# new match: slot 1 now holds a DIFFERENT character with the SAME display name, slot 2 a non-ASCII name
e.G.MATCHNO = 2
e.set_slots([slot(1, "Ryu", "chars/ryu_evil/ryu.def", posX=300), slot(2, "\u30b1\u30f3", "chars/jp/ken.def", posX=500)])
e.round_flow(False, 30)
after = e.files()
check(len([f for f in after if f.endswith(".aai")]) == 4, "same display name, different folder -> separate profiles (%s)" % [f for f in after if f.endswith('.aai')])
check(all(f in after for f in before), "previous match's data survived the character swap")
e.set_slots([slot(1, "\u30b1\u30f3\u30b1\u30f3", "chars/jp2/x.def", posX=300), slot(2, "\u30ea\u30e5\u30a6", "chars/jp3/y.def", posX=500)])
e.G.MATCHNO = 3
e.round_flow(True, 30)
check(len([f for f in e.files() if f.endswith('.aai')]) == 6, "different non-ASCII characters never collapse into one file")

# mid-round autosave: simulate the game being closed before any round ends
e = Env()
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.G.RS = 2; e.step(16 * 60 + 5)
check(len(e.files()) >= 2, "autosave writes data even if the match is abandoned mid-round (%s)" % e.files())

# ---------------------------------------------------------------- 3. demo + frozen modes
print("\n== 3. game modes ==")
e = Env()
e.G.MODE = "demo"
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.round_flow(True, 40)
check(e.files() == [], "demo mode: nothing learned or saved")
check(not e.maps(1) or e.maps(1).get("aai_on") in (None, 0), "demo mode: engine's own AI left untouched")
e = Env("[General]\nfrozen_modes = randomtest")
e.G.MODE = "randomtest"
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.round_flow(True, 40)
check(e.files() == [] and e.maps(1).get("aai_on") == 1, "frozen mode: AI plays but nothing is saved")
e = Env()
e.G.MODE = "randomtest"
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.round_flow(True, 40)
check(len(e.files()) == 4, "randomtest learns by default")

# ---------------------------------------------------------------- 4. skill / behavior / per side
print("\n== 4. skill and behavior presets, per-player settings ==")
Lr = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
resolve = Lr.eval("""function(cfgtext, side)
  local U = require('external.adaptive_ai.util'); local D = require('external.adaptive_ai.defaults')
  return U.new_cfg(U.parse_ini(cfgtext), D):resolve('hero', side, 'hero_hero')
end""")
def with_(cfg, key, val):
    assert "\n%s = default" % key in cfg or "\n%s = classic" % key in cfg
    return cfg.replace("\n%s = default" % key, "\n%s = %s" % (key, val)).replace("\n%s = classic" % key, "\n%s = %s" % (key, val))
vals = {}
for p in ("novice", "adept", "brawler", "champion", "master"):
    c = resolve(with_(CFG, "skill", p), None)
    vals[p] = (c.difficulty.fixed_skill, c.timing.reaction_frames, c.defense.block_skill, c.learning.temperature)
    print("   %-9s skill=%.2f react=%s block=%.2f temperature=%.2f" % ((p,) + vals[p]))
order = [vals[p][0] for p in ("novice", "adept", "brawler", "champion", "master")]
check(order == sorted(order) and len(set(order)) == 5, "skill rises novice < adept < brawler < champion < master")
check(vals["novice"][3] > vals["master"][3], "novice picks far more randomly than master (temperature)")
styles = {}
for b in ("classic", "aggressive", "dynamic", "defensive"):
    c = resolve(with_(CFG, "behavior", b), None)
    styles[b] = (c.behavior.mode, c.positioning.aggression)
check(styles["aggressive"][1] > styles["classic"][1] > styles["defensive"][1] and styles["dynamic"][0] == "dynamic", "behaviors are independent of skill: aggressive > classic > defensive aggression, dynamic mode set")
side_cfg = CFG + "\n[side:p1]\nskill = master\nbehavior = aggressive\n[side:p2]\nskill = novice\nTiming.reaction_frames = 12\n"
c, d = resolve(side_cfg, "p1"), resolve(side_cfg, "p2")
check(c.difficulty.fixed_skill == 1.0 and d.difficulty.fixed_skill == 0.35, "P1 master / P2 novice resolve independently")
check(c.behavior.mode == "aggressive" and d.behavior.mode == "classic", "P1 aggressive / P2 classic behavior")
check(d.timing.reaction_frames == 12 and c.timing.reaction_frames == 3, "side key override beats the skill preset value")
c = resolve(CFG + "\n[side:p2]\nskill = novice\n[char:hero]\nTiming.reaction_frames = 1\n", "p2")
check(c.timing.reaction_frames == 1 and c.difficulty.fixed_skill == 0.35, "character override beats side/skill, the rest is kept")
c = resolve(CFG + "\n[side:p1]\nblacklist = qcb_z\n[char:hero]\nblacklist = st_a\n", "p1")
check(c.char.blacklist == "qcb_z,st_a", "never-use lists from side and character are merged")
e = Env("[side:p1]\nskill = master\n[side:p2]\nskill = novice\n")
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)])
e.G.RS = 2; e.step(5)
slots_tbl = e.L.eval("package.loaded['external.adaptive_ai.engine'].slots")
for _ in range(40):
    if slots_tbl[1].brain and slots_tbl[2].brain: break
    e.step(5)
s1, s2 = slots_tbl[1].brain.skill, slots_tbl[2].brain.skill
check(abs(s1 - 1.0) < 1e-6 and abs(s2 - 0.35) < 1e-6, "engine: P1 brain skill %.2f, P2 brain skill %.2f" % (s1, s2))

def duel(pa, pb, n=14):
    wins = [0, 0]
    for i in range(n):
        a = Lr.eval("new_brain")(with_(CFG, "skill", pa), 100 + i, "")
        b = Lr.eval("new_brain")(with_(CFG, "skill", pb), 200 + i, "")
        r = sim.run_brain_duel(Lr, a, b, 300 + i)
        wins[0] += r[0] > r[1]; wins[1] += r[1] > r[0]
    return wins
w = duel("master", "novice")
print("   master vs novice (fresh brains, %d matches): master %d - novice %d" % (sum(w), w[0], w[1]))
check(w[0] > w[1], "master beats novice head to head")
w2 = duel("champion", "novice"); check(w2[0] >= w2[1], "champion >= novice head to head (%d-%d)" % tuple(w2))

# ---------------------------------------------------------------- 5. movelist
print("\n== 5. movelist.dat ==")
txt = open(ML_PATH).read()
lua_parse = Lr.eval("function(t) local M = require('external.adaptive_ai.movelist'); local r = M.parse(t, {mh=2,bh=3,cf=40}); local out = {}; for i, m in ipairs(r.moves) do out[i] = m.id .. '|' .. m.cat .. '|' .. tostring(m.air) .. '|' .. M.signature(m.steps) end; local un = {}; for i, u in ipairs(r.unsupported) do un[i] = u.name end; return table.concat(out, '\\n'), table.concat(un, '\\n') end")
lo, lu = lua_parse(txt)
py = aai_movelist.parse(txt)
po = "\n".join("%s|%s|%s|%s" % (m["id"], m["cat"], "true" if m["air"] else "false", aai_movelist.signature(m["steps"])) for m in py["moves"])
check(lo == po, "Lua and Python movelist parsers agree on all %d moves" % len(py["moves"]))
check(lu == "\n".join(n for n, _ in py["unsupported"]) and lu == "Giga Move", "both flag unusable moves identically (%s)" % lu)

def brain_with(extra, text):
    b = Lr.eval("new_brain")(CFG + extra, 1, "")
    parsed = Lr.eval("function(t) return require('external.adaptive_ai.movelist').parse(t, {mh=2,bh=3,cf=40}) end")(text)
    b.set_movelist(b, parsed)
    return b
b = brain_with("", txt)
ids = {a.id for a in b.actions.values()}
info = b.ml_info
print("   hint mode:", dict(info.items()), "actions:", len(ids))
check(info.matched >= 5 and info.added >= 1, "hint: listed moves confirm built-in macros (%d) and add unknown ones (%d)" % (info.matched, info.added))
check(b.byid["qcf_x"].ml and b.byid["qcf_qcf_x"].cat == "super", "qcf_x confirmed by the movelist; Super Fireball treated as a super")
b2 = brain_with("[Movelist]\nmode = strict", txt)
check(b2.ml_info.pruned > 20 and len(b2.actions) < len(b.actions), "strict: blind motion guesses dropped (%d pruned, %d -> %d actions)" % (b2.ml_info.pruned, len(b.actions), len(b2.actions)))
b3 = brain_with("[Movelist]\nuse_movelist = 0", txt)
check(b3.ml_info.listed == 0 and len(b3.actions) == len(Lr.eval("new_brain")(CFG, 1, "").actions), "use_movelist = 0 ignores the file")
b4 = brain_with("[Movelist]\nmode = strict", "just words\nno glyphs here\n")
check(len(b4.actions) == len(Lr.eval("new_brain")(CFG, 1, "").actions), "strict with an empty/unusable movelist falls back to normal behaviour")
# engine path: getMovelist() text reaches the brain
e = Env()
e.set_slots([slot(1, "Ryu", "chars/ryu/ryu.def", posX=300), slot(2, "Ken", "chars/ken/ken.def", posX=500)], movelists={1: txt})
e.G.RS = 2; e.step(3)
slots_tbl = e.L.eval("package.loaded['external.adaptive_ai.engine'].slots")
check(slots_tbl[1].brain.ml_info.listed == 13 and slots_tbl[2].brain.ml_info.listed == 0, "engine feeds getMovelist() to the right slot only")

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
