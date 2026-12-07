"""System mechanics and the built-in AI switch (v3.8).
Run: python tests/test_systems.py

From a user report on a POTS-style roster: POTS characters "could barely do anything other than block", and the AI never
used dodges, rolls, dashes or Custom Combos. Part of it was the scanner (tests/test_scan_inputs.py); this file covers:
  * NativeAI.silence: a character whose own State -4 reads inputs only while AILevel is 0 gets its AI level set to 0
    while the round is fought (the NoAILevel flag comes too late for it), and gets it back afterwards
  * evasions found by the scan are used against incoming attacks, and never in neutral
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan as S
from ikemen_stub import Env

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def scan_text(a4, extra_moves=""):
    return ("AAISCAN2\nv name=Hero life=1000 front=16%s\n" % (" a4=1" if a4 else "") +
            "s sc_x state=200 cat=normal stance=SC cost=0 co=0 steps=128b cmd=x su=4 rf=60 dmg=0.03\n"
            "s sc_qcf_x state=1000 cat=special stance=SC cost=0 co=0 steps=2d,10d,8d,128b cmd=qcf_x su=10 rf=250 proj=1 dmg=0.06\n"
            + extra_moves)


def env_with(scan, extra=""):
    e = Env(extra)
    fmt = open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua"), encoding="utf-8").read()
    import re
    tag = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"', fmt).group(1)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(scan.replace("AAISCAN2", tag))
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=300),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=420)])
    return e


def calls(e):
    c = e.G.AILEVEL_CALLS
    return [(c[i][1], c[i][2]) for i in range(1, len(c) + 1)]


print("== NativeAI.silence ==")
e = env_with(scan_text(True))
e.G.RS = 1
e.step(5)
check(calls(e) == [], "nothing changes before the round is fought (intros keep the character's own AI)")
e.G.RS = 2
e.step(30)
c = calls(e)
check(c[:1] == [(2, 0)], "a character whose own State -4 checks AILevel gets AI level 0 while the adaptive AI plays (%s)" % c)
check(e.maps(2).get("aai_on") == 1, "and the slot is still played by the adaptive AI, not mistaken for a human")
e.round_flow(True, 12)
e.step(3)
c = calls(e)
check(c[-1] == (2, 6), "the original AI level (6) is put back when the round ends (%s)" % c[-3:])
e2 = env_with(scan_text(False))
e2.G.RS = 2
e2.step(30)
check(calls(e2) == [], "characters without such a check keep using only the NoAILevel flag")
e3 = env_with(scan_text(True), "[NativeAI]\nsilence = flag")
e3.G.RS = 2
e3.step(30)
check(calls(e3) == [], "NativeAI.silence = flag never touches the AI level")
e4 = env_with(scan_text(True), "[NativeAI]\nmode = native")
e4.G.RS = 2
e4.step(30)
check(calls(e4) == [], "NativeAI.mode = native (the character's own AI plays) never touches it either")

print("== evasions ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
path = os.path.join(tempfile.mkdtemp(), "x.scan")
fmt = L.eval("require('external.adaptive_ai.scan').FORMAT")
open(path, "w").write(scan_text(False, "s sc_evade_ax state=710 cat=evade stance=SC cost=0 co=0 steps=144b cmd=ax total=30 dir=0 dmg=0.0\n"
                                       "s sc_evade_fax state=720 cat=evade stance=SC cost=0 co=0 steps=152b cmd=ax total=30 dir=1 dmg=0.0\n"
                                       "s sc_mode_cz state=900 cat=super stance=S cost=2000 co=0 steps=576b cmd=cz su=10 rf=90 dmg=0.12 buff=1\n").replace("AAISCAN2", fmt))
scan = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]


def brain(extra):
    b = L.eval("new_brain")(CFG + "\n" + extra, 4, "")
    b.set_scan(b, scan)
    b.match_start(b, "foe")
    return b


def view(state=0, mt="I", stype="S", x=300):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": mt == "I", "time": 0, "life": 1000, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0, "moveContact": 0, "inGuardDist": mt == "A",
            "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "MA", "posX": x, "vars": {}, "autoguard": False}


def obs(t, me, op, d):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op}, recursive=True)


def defend_run(b, n=40):
    used = set()
    for i in range(n):
        t = 100 + i * 60
        b.reset_round(b)
        for f in range(8):
            b.tick(b, obs(t + f, view(), view(220, "A", x=360), 50))
            if b.exec and b.exec.a.cat == "evade":
                used.add(b.exec.a.id)
    return used


ev = defend_run(brain("[Defense]\nevade_chance = 1\nblock_skill = 1"))
check(len(ev) >= 1, "with evade_chance = 1 it dodges or rolls through incoming attacks (%s)" % sorted(ev))
check(not defend_run(brain("[Defense]\nevade_chance = 0\nblock_skill = 1")), "with evade_chance = 0 it only blocks")
b = brain("[Defense]\nevade_chance = 1")
picked = set()
for i in range(200):
    o = obs(5000 + i * 40, view(), view(x=500), 150)
    a = L.eval("function(b, o) b.next_t = 0 local a = b:choose(o, b:context(o)) return a and a.id or 'none' end")(b, o)
    picked.add(a)
check(not any(p.startswith("sc_evade") for p in picked), "evasions are never picked in neutral (they are for incoming attacks)")
check(L.eval("function(b) local m = b.p.macros['sc_mode_cz'] return m and m.super and m.cost == 2000 end")(b),
      "a power-up such as Custom Combo is known as a 2-bar super")


# ------------------------------------------------------------ ZSS characters (kfm_zss style)
print("== ZSS ==")
import shutil, re
base = tempfile.mkdtemp()
zd = os.path.join(base, "zsschar")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), zd)
cmdtxt = open(os.path.join(zd, "mini.cmd"), encoding="utf-8").read()
open(os.path.join(zd, "mini.cmd"), "w", encoding="utf-8").write(cmdtxt[:cmdtxt.index("[Statedef -1]")] +
    "[Command]\nname = \"QCF_a\"\ncommand = ~D, DF, F, a\n\n")
open(os.path.join(zd, "command.zss"), "w", encoding="utf-8").write("""
[Function Combo() ret]
let ret = 0;
if stateType != A && ctrl { let ret = 1; }

[StateDef -1]
if roundState = 2 && !aiLevelF { # human inputs only
let canCombo = call Combo();
#Super
if command = "QCFx2_x" && power >= 1000 && stateType != A &&
	(ctrl || (stateNo = [200, 299] && moveContact)) {
	changeState{value: 3000}
}
if command = "QCF_x" && $canCombo {
	changeState{value: 1000}
} else if command = "DP_y" && $canCombo {
	changeState{value: 1100}
}
ignoreHitPause if command = "x" && command != "holddown" && stateType = S && ctrl {
	changeState{value: 200}
}
}
""")
open(os.path.join(zd, "moves.zss"), "w", encoding="utf-8").write("""
[StateDef 1300; type: S; movetype: A; physics: S; anim: 200; ctrl: 0;]
if animElem = 2 {
	hitDef{
		attr: S, SA;
		damage: 70, 5;   # a special
		guardflag: MA;
		hitflag: MAF;
	}
}
if command = "x" && moveContact {
	changeState{value: 1305}  # follow-up on a button press
}

[StateDef 1305; type: S; movetype: A; physics: S; anim: 200;]
hitDef{attr: S, SA; damage: 40; guardflag: MA}
""")
with open(os.path.join(zd, "command.zss"), "a", encoding="utf-8") as f:
    f.write("""
[StateDef -1]
if command = "QCF_a" && stateType != A && ctrl {
	changeState{value: 1300}
}
""")
dtxt = open(os.path.join(zd, "mini.def"), encoding="utf-8").read()
dtxt = re.sub(r"(?im)^(st\s*=.*)$", r"\1\nst2 = command.zss\nst3 = moves.zss", dtxt, count=1)
open(os.path.join(zd, "mini.def"), "w", encoding="utf-8").write(dtxt)
zs = S.scan_character(os.path.join(zd, "mini.def"))
zm = {m["state"]: m for m in zs["moves"]}
zdesc = lambda n: S.describe(zm[n]) if n in zm else None
check(zdesc(1000) == "D, D+F, F, x" and zdesc(3000) == "D, D+F, F, D, D+F, F, x" and zdesc(200) == "x",
      "moves whose State -1 is written in ZSS (if command = ... { changeState{...} }) are found (%s, %s, %s)" % (zdesc(1000), zdesc(3000), zdesc(200)))
check(zdesc(1100) == "F, D, D+F, y", "an 'else if' branch is a move of its own (%s)" % zdesc(1100))
check(1300 in zm and abs(zm[1300]["dmg"] - 70.0 / zs["meta"]["life"]) < 1e-3, "a ZSS state ([StateDef 1300; ...] + hitDef{...}) gives its damage (%s)" % zm.get(1300, {}).get("dmg"))
check(any(fsn == 1300 and to == 1305 for fsn, to, _st in zs["followups"]),
      "a button the move waits for (command = x inside state 1300 -> 1305) is found as a follow-up")
check(zs["meta"].get("ag") == 1, "!aiLevelF on the inputs is seen as inputs switched off while the built-in AI is on")

# ------------------------------------------------------------ AI-only characters -> NativeAI.mode auto
print("== AI-only characters ==")
ad = os.path.join(base, "aionly")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), ad)
cmdtxt = open(os.path.join(ad, "mini.cmd"), encoding="utf-8").read()
cmdtxt = cmdtxt[:cmdtxt.index("[Statedef -1]")] + "[Statedef -1]\n" + "".join("""
[State -1, AI attack %d]
type = ChangeState
value = %d
triggerall = AILevel && RoundState = 2
trigger1 = ctrl && random < 200 && p2bodydist x < 80
""" % (n, n) for n in (200, 210, 230, 400, 1000, 1100)) + """
[State -1, human jab]
type = ChangeState
value = 200
triggerall = !AILevel
trigger1 = command = "x" && ctrl
"""
open(os.path.join(ad, "mini.cmd"), "w", encoding="utf-8").write(cmdtxt)
asc = S.scan_character(os.path.join(ad, "mini.def"))
check(asc["meta"].get("ao", 0) >= 4 and asc["meta"]["ao"] >= len(asc["moves"]),
      "attacks only the built-in AI can reach are counted (%s AI-only vs %d by input)" % (asc["meta"].get("ao"), len(asc["moves"])))
check(any("AI-only character" in n for n in asc["notes"]), "and the scan says it is an AI-only character")

def auto_mode(meta_extra):
    e = Env("")
    fmt = open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua"), encoding="utf-8").read()
    tag = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"', fmt).group(1)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(scan_text(False).replace("AAISCAN2", tag).replace(
        "front=16", "front=16 " + meta_extra))
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=300),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=420)])
    e.G.RS = 2
    e.step(40)
    return e.L.eval("function() local E = require('external.adaptive_ai.engine') return E.slots[2] and E.slots[2].native end")()

check(auto_mode("nm=2 ao=9") == "native", "auto: an AI-only character (9 AI-only attacks, 2 by input) lets its own AI play")
check(auto_mode("nm=20 ao=4") == "keep", "auto: a few AI-only moves -> both AIs play")
check(auto_mode("nm=20 ao=0") == "suppress", "auto: everything reachable by input -> the adaptive AI alone")

# ------------------------------------------------------------ follow-up inputs and combo breakers (brain)
print("== follow-ups and breakers ==")
open(path, "w").write(scan_text(False, "s sc_qcf_a state=1300 cat=special stance=S cost=0 co=0 steps=2d,10d,8d,16b cmd=qcf_a su=6 rf=60 dmg=0.07\n").replace("AAISCAN2", fmt)
                      + "f 1300 1305 128b\n")
scan2 = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]
bf = L.eval("new_brain")(CFG + "\n[Combos]\nfollowup_chance = 1", 5, "")
bf.set_scan(bf, scan2)
bf.match_start(bf, "foe")
outs = []
for f in range(30):
    me = view(1300, "A", x=300)
    r = bf.tick(bf, obs(9000 + f, me, view(x=360), 50))
    outs.append(r[0] if isinstance(r, tuple) else r)
check(sum(1 for b in outs[:12] if b and (int(b) & 128)) >= 3, "in a state waiting for a button it taps that button straight away (%s)" % outs[:12])

def hit_combo(b, t0, hits, after_state, after_mt):
    pressed = 0
    life = 1000
    for f in range(hits * 6):
        if f % 6 == 0:
            life -= 30
        me = view(5000, "H", x=300)
        me["life"] = life
        me["ctrl"] = False
        r = b.tick(b, obs(t0 + f, me, view(210, "A", x=340), 40))
        r = r[0] if isinstance(r, tuple) else r
        pressed += 1 if r and (int(r) & 128) else 0
    me = view(after_state, after_mt, x=300)
    b.tick(b, obs(t0 + hits * 6 + 1, me, view(x=340), 40))
    return pressed

bb = L.eval("new_brain")(CFG + "\n[Breaker]\nchance = 1\nmin_hits = 3", 6, "")
bb.set_scan(bb, scan2)
bb.match_start(bb, "foe")
p1 = hit_combo(bb, 20000, 6, 1915201910, "A")
check(p1 >= 5, "after 3 hits of a combo it holds the breaker button (%d frames)" % p1)
check((bb.p.brk_ok or 0) == 1, "going straight from being hit into an attack state counts as a successful break")
bn = L.eval("new_brain")(CFG + "\n[Breaker]\nchance = 1\nmin_hits = 3", 7, "")
bn.set_scan(bn, scan2)
bn.match_start(bn, "foe")
tries = 0
for i in range(40):
    tries += hit_combo(bn, 30000 + i * 200, 6, 0, "I") > 0
check((bn.p.brk_n or 0) >= 10 and tries < 22, "a character / system without breakers stops trying after a few failures (%d tries in 40 combos)" % tries)
bo = L.eval("new_brain")(CFG + "\n[Breaker]\nmode = off", 8, "")
bo.set_scan(bo, scan2)
bo.match_start(bo, "foe")
check(hit_combo(bo, 40000, 6, 0, "I") == 0, "Breaker.mode = off never presses")


# ------------------------------------------------------------ v3.10: prompts, breakers held, AI switch variables
print("== v3.10 ==")
# a Retro-Suika-style prompt: the move stops (movetype I, no control) and waits for a, b or x (y needs power)
open(path, "w").write(scan_text(False, "s sc_qcf_a state=1300 cat=special stance=S cost=0 co=0 steps=2d,10d,8d,16b cmd=qcf_a su=6 rf=60 dmg=0.07\n").replace("AAISCAN2", fmt)
                      + "f 1300 1304 256b\nf 1300 1301 16b\nf 1300 1302 32b\nf 1300 1303 128b\n")
scan3 = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]
bp = L.eval("new_brain")(CFG + "\n[Combos]\nfollowup_chance = 1", 11, "")
bp.set_scan(bp, scan3)
bp.match_start(bp, "foe")
seen = set()
for f in range(70):
    me = view(1300, "I", x=300)
    me["ctrl"] = False
    r = bp.tick(bp, obs(50000 + f, me, view(x=360), 50))
    r = int((r[0] if isinstance(r, tuple) else r) or 0)
    if r:
        seen.add(r)
check(len(seen) >= 2, "in a prompt that is not an attack state (movetype I, no control) it presses, and moves on to another "
      "button when one does nothing (e.g. needs power) (%s)" % sorted(seen))

bh = L.eval("new_brain")(CFG + "\n[Breaker]\nchance = 1", 12, "")
bh.set_scan(bh, scan2)
bh.match_start(bh, "foe")
held = hit_combo(bh, 60000, 8, 0, "I")
check(held >= 25, "the breaker button is held for as long as the combo lasts, so a system that only allows it from the "
      "5th hit on still sees it (%d frames held)" % held)
bk = L.eval("new_brain")(CFG, 13, "")
bk.set_scan(bk, scan2)
bk.match_start(bk, "foe")
bk.p.brk_n, bk.p.brk_ok = 3, 1
used = sum(hit_combo(bk, 70000 + i * 200, 5, 0, "I") > 0 for i in range(20))
check(used >= 17, "once a break has worked for a character it is tried in nearly every combo (%d of 20)" % used)

# AI switch variables (Youmu-Chan's characters): AILevel sets var(59), the AI's ChangeStates check var(59)
rd = os.path.join(base, "aiswitch")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), rd)
cmdtxt = open(os.path.join(rd, "mini.cmd"), encoding="utf-8").read()
cmdtxt = cmdtxt[:cmdtxt.index("[Statedef -1]")] + """[Statedef -1]

[State -1, AI ON]
Type = Varset
Triggerall = Ailevel
Trigger1 = roundstate = 2
v = 59
value = 15
""" + "".join("""
[State -1, AI move %d]
type = ChangeState
value = %d
triggerall = var(59)
trigger1 = ctrl && random <= var(59)*10
""" % (n, n) for n in (200, 210, 230, 400, 1000, 1100)) + """
[State -1, human jab]
type = ChangeState
value = 200
triggerall = !var(59)
trigger1 = command = "x" && ctrl
"""
open(os.path.join(rd, "mini.cmd"), "w", encoding="utf-8").write(cmdtxt)
rsc = S.scan_character(os.path.join(rd, "mini.def"))
check(rsc["meta"].get("am", 0) >= 5 and rsc["meta"].get("ao", 0) >= 4,
      "moves behind an 'AI on' variable (var(59) set from AILevel) count as the built-in AI's (am=%s ao=%s)" % (rsc["meta"].get("am"), rsc["meta"].get("ao")))
check(auto_mode("nm=3 am=3") == "native", "auto: its own AI starts as many things as the scan found inputs for -> native (Reisa: 3 and 3)")
check(auto_mode("nm=21 am=6") == "suppress", "auto: a few extra AI states next to many moves by input -> suppress (Momoi Wang: 6 vs 21)")


# ------------------------------------------------------------ v3.11: charge moves, self-damage
print("== charge moves and self-damage ==")
open(path, "w").write(scan_text(False,
    "s sc_boom state=1000 cat=special stance=SC cost=0 co=0 steps=4c63,8d,128b cmd=boom su=10 rf=260 proj=1 dmg=0.08\n"
    "s sc_drain state=3700 cat=super stance=S cost=1000 co=0 steps=2d,10d,8d,2d,10d,8d,512b cmd=drain su=10 rf=120 dmg=0.3 sd=0.3\n").replace("AAISCAN2", fmt))
scan4 = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(path)[0]
bc = L.eval("new_brain")(CFG, 21, "")
bc.set_scan(bc, scan4)
bc.match_start(bc, "foe")
check(bool(bc.has_charge), "a character with a charge move is known as a charge character")
outs = []
for f in range(40):
    r = bc.tick(bc, obs(80000 + f, view(), view(x=700), 400))
    outs.append(int((r[0] if isinstance(r, tuple) else r) or 0))
check(sum(1 for b in outs[-20:] if b & 4) >= 16, "when it is not attacking it keeps holding back (sitting down-back when it would "
      "otherwise stand still), so the charge builds (%s)" % outs[-20:])
check((bc.chg_b or 0) >= 15, "the charge is counted (%s frames)" % bc.chg_b)
L.eval("function(b) b.chg_b = 80 b.chg_d = 80 end")(bc)
first = L.eval("""function(b, o) local a = b.byid['sc_boom'] b:begin(a, o, b:context(o)) return b.exec.i, b.exec.a.steps[b.exec.i][1] end""")(bc, obs(81000, view(), view(x=560), 260))
check(first[0] == 2 and first[1] == 8, "with the charge already held the move starts at the release (forward), not with a new second-long charge (%s)" % (first,))
bc2 = L.eval("new_brain")(CFG, 22, "")
bc2.set_scan(bc2, scan4)
bc2.match_start(bc2, "foe")
first = L.eval("""function(b, o) local a = b.byid['sc_boom'] b:begin(a, o, b:context(o)) return b.exec.i end""")(bc2, obs(81000, view(), view(x=560), 260))
check(first == 1, "without a charge it charges first")
bo2 = L.eval("new_brain")(CFG + "\n[Combos]\ncharge_posture = off", 23, "")
bo2.set_scan(bo2, scan4)
bo2.match_start(bo2, "foe")
outs = []
for f in range(30):
    r = bo2.tick(bo2, obs(82000 + f, view(), view(x=700), 400))
    outs.append(int((r[0] if isinstance(r, tuple) else r) or 0))
check(outs.count(6) <= 2, "Combos.charge_posture = off: no sitting down-back")

valid = L.eval("""function(b, id, o) local a = b.byid[id]
    if not a then for _, x in ipairs(b.actions) do if x.sd then a = x end end end
    return b:valid(a, o, b:context(o)) end""")
def me_life(life, power=3000):
    v = view()
    v["life"] = life
    v["power"] = power
    return v
bd = L.eval("new_brain")(CFG, 24, "")
bd.set_scan(bd, scan4)
bd.match_start(bd, "foe")
check(bool(valid(bd, "sc_drain", obs(90000, me_life(1000), view(x=400), 100))), "a self-damaging super is allowed while it can afford it")
check(not valid(bd, "sc_drain", obs(90001, me_life(450), view(x=400), 100)), "but not when it would leave it below 30% life")
L.eval("function(b) for _, x in ipairs(b.actions) do if x.sd then b.last_use[x.id] = 90000 end end end")(bd)
check(not valid(bd, "sc_drain", obs(90300, me_life(1000), view(x=400), 100)), "and not again within 15 seconds (no using a life drain over and over)")
# learned in play: life lost in its own state right after a move, with the opponent not attacking
bl = L.eval("new_brain")(CFG, 25, "")
bl.set_scan(bl, scan4)
bl.match_start(bl, "foe")
L.eval("function(b, o) local a = b.byid['sc_boom'] b:begin(a, o, b:context(o)) b.exec = nil end")(bl, obs(95000, view(), view(x=560), 260))
life = 1000
for f in range(60):
    v = view(3054, "H", x=300)
    life -= 4 if f < 45 else 0
    v["life"] = life
    v["ctrl"] = False
    bl.tick(bl, obs(95001 + f, v, view(x=560), 260))
sdl = L.eval("function(b) local m = b.p.macros['sc_boom'] return m and m.sdl or 0 end")(bl)
check(sdl > 0.1, "life a move costs its user in play is noticed even when the scan could not see it (%.2f of life)" % sdl)

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
