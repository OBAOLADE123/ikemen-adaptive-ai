"""Utility moves (v3.17): reloads, resource recharges and meter transformations, and moves gated on variables.
Run: python tests/test_utility.py

From the Discord (MP):
  * Enrico Pucci by 0011 never used the supers that move him up from Whitesnake to C-Moon and Made in Heaven
    (non-damaging moves with other uses);
  * Kohaku's Homura Akemi has ammunition for some of her moves and reloads with the B button;
  * YU_Toharu's Hatsune Miku (MIKU_APPEND) regenerates her notes by taunting.
The characters themselves are not shipped; these fixtures copy the patterns their files use.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan as S

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def char(files):
    d = tempfile.mkdtemp(prefix="aai_util_")
    for n, t in files.items():
        open(os.path.join(d, n), "w", encoding="utf-8").write(t)
    return os.path.join(d, "c.def")


DEF = "[Info]\nname = \"C\"\n[Files]\ncmd = c.cmd\ncns = c.cns\nst = c.cns\nanim = c.air\n"
AIR = "".join("[Begin Action %d]\nClsn1: 1\n Clsn1[0] = 0,-80,60,-20\n0,0, 0,0, 4\n0,0, 0,0, 10\n" % n
              for n in (200, 1000, 1001, 2000, 2500, 3500, 760, 195, 3000))


def hitdef(dmg):
    return "[State x, hit]\ntype = HitDef\ntrigger1 = AnimElem = 2\nattr = S, NA\ndamage = %d\nguardflag = MA\n" % dmg


# ------------------------------------------------------------------ Homura-style ammo
HOMURA_CMD = """[Command]
name = "qcf_x"
command = ~D, DF, F, x
[Command]
name = "qcf_xy"
command = ~D, DF, F, x+y
[Command]
name = "x"
command = x
[Command]
name = "b"
command = b
[Statedef -1]
[State -1, DE EX]
type = ChangeState
value = 2000
triggerall = command = "qcf_xy"
triggerall = power >= 1000
triggerall = Var(48) >= 3
trigger1 = ctrl
[State -1, Desert Eagle]
type = ChangeState
value = 1000
triggerall = command = "qcf_x"
trigger1 = ctrl
[State -1, Reload]
type = ChangeState
value = 760
triggerall = Statetype != A
triggerall = command = "b"
trigger1 = ctrl
[State -1, jab]
type = ChangeState
value = 200
triggerall = command = "x"
trigger1 = ctrl
"""
HOMURA_CNS = """[Data]
life = 1000
[Size]
xscale = 1
[Statedef 200]
type = S
movetype = A
anim = 200
""" + hitdef(30) + """
[Statedef 1000]
type = S
movetype = A
anim = 1000
[State 1000, VarAdd]
type = VarAdd
trigger1 = Var(48) >= 1
trigger1 = AnimElem = 2
v = 48
value = -1
""" + hitdef(60) + """
[Statedef 2000]
type = S
movetype = A
anim = 2000
poweradd = -1000
[State 2000, VarAdd]
type = VarAdd
trigger1 = time = 0
v = 48
value = -3
""" + hitdef(150) + """
[Statedef 760]
type = S
movetype = I
anim = 760
ctrl = 0
[State 760, VarSet]
type = VarSet
trigger1 = AnimElem = 2
V = 48
Value = 10
[State 760, end]
type = ChangeState
trigger1 = AnimTime = 0
value = 0
ctrl = 1
"""

# ------------------------------------------------------------------ Pucci-style stands
PUCCI_CMD = """[Command]
name = "C-MOON"
command = ~D, DB, B, x+y+z
[Command]
name = "qcf_x"
command = ~D, DF, F, x
[Command]
name = "a"
command = a
[Statedef -1]
[State -1, Made in Heaven]
type = Helper;ChangeState
triggerall = var(3) = 1
triggerall = command = "C-MOON"
triggerall = NumHelper(3500) = 0
triggerall = power >= 1000
trigger1 = statetype != A
trigger1 = ctrl
stateno = 3500
id = 3500
[State -1, C-Moon]
type = ChangeState
value = 2500
triggerall = var(3) = 0
triggerall = command = "C-MOON"
triggerall = power >= 2000
trigger1 = statetype != A
trigger1 = ctrl
[State -1, Whitesnake special]
type = ChangeState
value = 1000
triggerall = var(3) = 0
triggerall = command = "qcf_x"
trigger1 = ctrl
[State -1, C-Moon special]
type = ChangeState
value = 1001
triggerall = var(3) = 1
triggerall = command = "qcf_x"
trigger1 = ctrl
[State -1, stand toggle]
type = ChangeState
value = 3000
triggerall = command = "a"
trigger1 = ctrl
"""
PUCCI_CNS = """[Data]
life = 1000
[Statedef 1000]
type = S
movetype = A
anim = 1000
""" + hitdef(50) + """
[Statedef 1001]
type = S
movetype = A
anim = 1001
""" + hitdef(70) + """
[Statedef 2500]
type = S
movetype = I
anim = 2500
poweradd = -2000
[State 2500, stand]
type = VarSet
trigger1 = time = 0
trigger1 = var(3) = 0
var(3) = 1
[State 2500, out]
type = ChangeState
trigger1 = AnimTime = 0
value = 0
ctrl = 1
[Statedef 3500]
type = A
movetype = I
anim = 3500
[State 3500, own]
type = VarSet
trigger1 = time = 0
var(49) = 0
[Statedef 3000]
type = S
movetype = I
anim = 3000
[State 3000, toggle]
type = VarSet
trigger1 = time = 0
var(3) = 0
"""

# ------------------------------------------------------------------ Miku-style notes
MIKU_CMD = """[Command]
name = "super"
command = ~D, DF, F, D, DF, F, a+b
[Command]
name = "start"
command = s
[Command]
name = "a"
command = a
[Statedef -1]
[State ];super with a note
type=ChangeState
value=2000
triggerall=var(49) >=1
triggerall=command="super"
triggerall=power>=1000
trigger1=ctrl
[State ];super without notes
type=ChangeState
value=2001
triggerall=var(49) <=0
triggerall=command="super"
triggerall=power>=1000
trigger1=ctrl
[State ];taunt
type=ChangeState
value=195
triggerall=command="start"
trigger1=statetype=S
trigger1=ctrl
[State ];jab
type=ChangeState
value=200
triggerall=command="a"
trigger1=ctrl
"""
MIKU_CNS = """[Data]
life=1000
[Statedef 200]
type=S
movetype=A
anim=200
""" + hitdef(30) + """
[Statedef 2000]
type=S
movetype=A
anim=2000
[State 2000, note]
type=VarAdd
trigger1=time=0
var(49)=-1
""" + hitdef(200) + """
[Statedef 2001]
type=S
movetype=A
anim=2000
""" + hitdef(150) + """
[Statedef 195]
type=S
movetype=I
anim=195
[State 195, note]
type=Varadd
trigger1=var(49)<5&&(time=0||time=20||time=40)
var(49)=1
[State 195, end]
type=ChangeState
trigger1=time=99
value=0
ctrl=1
"""

print("== scan ==")
h = S.scan_character(char({"c.def": DEF, "c.cmd": HOMURA_CMD, "c.cns": HOMURA_CNS, "c.air": AIR}))
hm = {m["state"]: m for m in h["moves"]}
check(760 in hm and hm[760]["cat"] == "util" and hm[760]["ut"] == "refill" and hm[760]["uv"] == 48 and hm[760]["ux"] == 10,
      "Homura: the B-button reload is a refill of var(48) up to 10 (%s)" % {k: hm.get(760, {}).get(k) for k in ("cat", "ut", "uv", "ux")})
check(hm[2000].get("gates") == {(48, "g", 3)}, "the EX shot needs var(48) >= 3 (%s)" % hm[2000].get("gates"))
check(hm[1000].get("uz") == 48, "the Desert Eagle spends var(48) (it only clicks when empty)")
check(not hm[200].get("gates") and hm[200].get("uz") is None, "a plain jab needs and spends nothing")

p = S.scan_character(char({"c.def": DEF, "c.cmd": PUCCI_CMD, "c.cns": PUCCI_CNS, "c.air": AIR}))
pm = {m["state"]: m for m in p["moves"]}
check(2500 in pm and pm[2500]["cat"] == "util" and pm[2500]["ut"] == "mode" and pm[2500]["uv"] == 3 and pm[2500]["ux"] == 1
      and pm[2500]["gates"] == {(3, "e", 0)}, "Pucci: C-Moon is a transformation (var(3) 0 -> 1, 2 bars)")
check(3500 in pm and pm[3500]["cat"] == "util" and pm[3500]["ut"] == "mode" and pm[3500]["gates"] == {(3, "e", 1)},
      "Made in Heaven (a Helper called from State -1, same input as C-Moon) is found too and needs C-Moon out")
check(pm.get(1000, {}).get("gates") == {(3, "e", 0)} and pm.get(1001, {}).get("gates") == {(3, "e", 1)},
      "the same input is kept once per stand, each needing its stand")
check(3000 not in pm, "a free stand toggle is not used as a transformation")

mk = S.scan_character(char({"c.def": DEF, "c.cmd": MIKU_CMD, "c.cns": MIKU_CNS, "c.air": AIR}))
mm = {m["state"]: m for m in mk["moves"]}
check(195 in mm and mm[195]["ut"] == "refill" and mm[195]["uv"] == 49 and mm[195]["steps"][-1][0] & 1024,
      "Miku: the taunt (start button) recharges her notes, var(49)")
sup = [m for m in mk["moves"] if m["state"] in (2000, 2001)]
check(len(sup) == 1 and not sup[0].get("gates"),
      "a super with a version for 'notes' and one for 'no notes' needs neither (%s)" % [(m["state"], m.get("gates")) for m in sup])

path = os.path.join(tempfile.mkdtemp(), "h.scan")
S.write_scan(h, path)
txt = open(path).read()
check(" ut=refill uv=48 ux=10" in txt and "rq=48g3" in txt and "uz=48" in txt, "the scan file carries it (ut/uv/ux, rq, uz)")

print("== brain ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
load = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")


def brain(scanobj, scan_path, extra="", seed=4):
    S.write_scan(scanobj, scan_path)
    sc = load(scan_path)[0]
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.set_scan(b, sc)
    b.match_start(b, "foe")
    return b


def view(state=0, mt="I", stype="S", x=300, power=0, vars=None):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": mt == "I", "time": 0, "life": 1000, "lifeMax": 1000,
            "power": power, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0, "moveContact": 0,
            "inGuardDist": mt == "A", "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "MA", "posX": x,
            "vars": vars or {}, "autoguard": False}


def obs(t, me, op, d):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op}, recursive=True)


def util_pick(b, t, me, op, d):
    o = obs(t, me, op, d)
    return L.eval("function(b, o) b.util_next = 0 local a = b:pick_util(o, b:context(o)) return a and a.id or nil end")(b, o)


hb = brain(h, path)
check(list(L.eval("function(b) local t = {} for _, n in ipairs(b.watch_vars) do t[#t+1] = n end return table.concat(t, ',') end")(hb).split(",")) == ["48"],
      "the brain asks the engine for var(48) only")
far_empty = util_pick(hb, 1000, view(vars={"var48": 0}), view(x=600), 250)
check(far_empty and "refill" in far_empty, "out of ammo and the opponent far away: it reloads (%s)" % far_empty)
check(util_pick(hb, 2000, view(vars={"var48": 3}), view(x=600), 250) is not None, "low on ammo (3 of 10): it reloads")
check(util_pick(hb, 3000, view(vars={"var48": 8}), view(x=600), 250) is None, "with plenty left it does not")
check(util_pick(hb, 4000, view(vars={"var48": 0}), view(220, "A", x=340), 40) is None,
      "never while the opponent is attacking up close")
check(util_pick(hb, 5000, view(vars={"var48": 0}), view(5050, "L", stype="L", x=340), 40) is not None,
      "but it does while the opponent is knocked down, even close")
check(util_pick(hb, 6000, view(), view(x=600), 250) is None, "when the variable cannot be read, nothing is guessed")

valid = L.eval("function(b, id, o) local a = b.byid[id] return b:valid(a, o, b:context(o)) end")
ex_id = L.eval("function(b) for _, a in ipairs(b.actions) do if a.rq then return a.id end end end")(hb)
check(not valid(hb, ex_id, obs(7000, view(power=3000, vars={"var48": 2}), view(x=360), 60)),
      "the EX shot is not tried with 2 bullets (needs 3)")
check(valid(hb, ex_id, obs(7100, view(power=3000, vars={"var48": 5}), view(x=360), 60)), "and is with 5")
de_id = L.eval("function(b) for _, a in ipairs(b.actions) do if a.uz == 48 and not a.rq then return a.id end end end")(hb)
n_ok = sum(1 for i in range(200) if valid(hb, de_id, obs(8000 + i * 50, view(vars={"var48": 0}), view(x=360), 60)))
check(n_ok < 90, "an empty Desert Eagle is mostly skipped (%d of 200)" % n_ok)
check(valid(hb, de_id, obs(30000, view(vars={"var48": 4}), view(x=360), 60)), "a loaded one is not")
ids = set()
choose = L.eval("function(b, o) b.next_t = 0 local a = b:choose(o, b:context(o)) return a and a.id or 'none' end")
for i in range(200):
    ids.add(choose(hb, obs(40000 + i * 40, view(vars={"var48": 0}), view(x=500), 150)))
check(not any("refill" in i for i in ids), "the reload is never picked as an attack")

# full ticks: the reload is pressed (b), and given up after it never comes out
hb2 = brain(h, path, seed=9)
pressed = 0
for f in range(40):
    r = hb2.tick(hb2, obs(50000 + f, view(vars={"var48": 0}), view(x=600), 250))
    r = r[0] if isinstance(r, tuple) else r
    pressed += 1 if r and int(r) & 32 else 0
check(pressed >= 1, "ticking with no ammo, far away: it presses B to reload (%d frames)" % pressed)
for i in range(12):
    for f in range(60):
        hb2.tick(hb2, obs(60000 + i * 1000 + f, view(vars={"var48": 0}), view(x=600), 250))
dead = L.eval("function(b) local n = 0 for _ in pairs(b.util_dead) do n = n + 1 end return n end")(hb2)
check(dead == 1, "a reload that never comes out (state never changes) is given up after a few tries")
hoff = brain(h, path, "[Utility]\nmode = off")
check(util_pick(hoff, 1000, view(vars={"var48": 0}), view(x=600), 250) is None, "Utility.mode = off: never")

pb = brain(p, path, "[Utility]\nmode_chance = 1")
cm = util_pick(pb, 1000, view(power=2000, vars={"var3": 0, "var49": 0}), view(x=600), 250)
check(cm is not None and next(m for m in p["moves"] if m["id"] == cm)["state"] == 2500,
      "Pucci with 2 bars in Whitesnake: C-Moon (%s)" % cm)
check(util_pick(pb, 2000, view(power=1500, vars={"var3": 0}), view(x=600), 250) is None, "not with less than 2 bars")
mih = util_pick(pb, 3000, view(power=1000, vars={"var3": 1}), view(x=600), 250)
check(mih is not None and next(m for m in p["moves"] if m["id"] == mih)["state"] == 3500,
      "in C-Moon with a bar: Made in Heaven (%s)" % mih)
check(util_pick(pb, 4000, view(power=3000, vars={"var3": 2}), view(x=600), 250) is None, "in Made in Heaven: nothing more")
ws = L.eval("function(b) for _, a in ipairs(b.actions) do if a.scan then return a.id end end end")(pb)
check(ws and valid(pb, ws, obs(5000, view(vars={"var3": 1}), view(x=360), 60)) and valid(pb, ws, obs(5100, view(vars={"var3": 0}), view(x=360), 60)),
      "an input every stand has (a different move in each) is tried in any stand")

mb = brain(mk, path)
tn = util_pick(mb, 1000, view(vars={"var49": 0}), view(x=600), 250)
check(tn is not None and "refill" in tn, "Miku without notes, far away: she taunts to get them back")
check(util_pick(mb, 2000, view(vars={"var49": 4}), view(x=600), 250) is None, "with 4 of 5 notes she does not")

print("== engine ==")
from ikemen_stub import Env
import re


def b_frames(ammo):
    e = Env("[Utility]\nsafe_distance = 60")       # the stub keeps the players 100 apart
    fmt = re.search(r'S\.FORMAT\s*=\s*"([^"]+)"', open(os.path.join(sim.ROOT, "external", "adaptive_ai", "scan.lua")).read()).group(1)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(
        fmt + "\nv name=Hero life=1000 front=16\n"
        "s sc_refill_b state=760 cat=util stance=SC cost=0 co=0 steps=32b cmd=b ut=refill uv=48 ux=10 dmg=0\n"
        "s sc_x state=200 cat=normal stance=SC cost=0 co=0 steps=128b cmd=x su=4 rf=60 dmg=0.03\n")
    e.set_slots([dict(pn=1, name="Rusher", **{"def": "chars/rusher/rusher.def"}, ai=0, posX=100),
                 dict(pn=2, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=600, vars={48: ammo})])
    e.G.RS = 2
    n = 0
    for i in range(300):
        e.step(1)
        n += 1 if e.maps(2).get("aai_b") else 0
    return n


n0, n10 = b_frames(0), b_frames(10)
check(n0 >= n10 + 6, "in a match, the engine reads var(48) and the character reloads when empty (B held %d frames "
      "empty, %d full)" % (n0, n10))

# ------------------------------------------------------------------ v4.1.1: an AI switch is not an input buffer
# Sakuraka's Minazuki Karen / Cure Aqua (MP: "she doesn't actually perform any actual attacks, just movement, jumping,
# and the back dash"): commands AI1..AI31 (U,D,U,D,U,D,U,D within 1 tick - nothing a player presses) set var(51) = 1;
# her built-in AI's moves need var(51) = 1, the player's need var(51) != 1. The scanner took var(51) for an input
# buffer (KOF-style systems set a variable from a command and check that) and gave every move the AI1 input, which
# never comes out - every player move was replaced, so only walking, jumping and dashing were left.
AQUA_CMD = """[Command]
name = "AI1"
command = U, D, U, D, U, D, U, D
time = 1
[Command]
name = "AI2"
command = D, U, D, U, D, U, D, U
time = 1
[Command]
name = "qcb_x"
command = ~D, DB, B, x
[Command]
name = "x"
command = x
[Command]
name = "y"
command = y
[Statedef -1]
[State -1, AI]
type = VarSet
triggerall = var(51) != 1
trigger1 = command = "AI1"
trigger2 = command = "AI2"
v = 51
value = 1
[State -1, AI jab]
type = ChangeState
value = 200
triggerall = var(51) = 1 && var(50) <= 0
trigger1 = ctrl && random < 300
[State -1, AI kick]
type = ChangeState
value = 210
triggerall = var(51) = 1 && var(50) <= 0
trigger1 = stateno = 200 && movecontact
[State -1, special]
type = ChangeState
value = 1000
triggerall = var(51) != 1
triggerall = var(50) <= 0
triggerall = command = "qcb_x"
trigger1 = ctrl
[State -1, jab]
type = ChangeState
value = 200
triggerall = var(51) != 1
triggerall = var(50) <= 0
triggerall = command = "x"
trigger1 = ctrl
[State -1, kick]
type = ChangeState
value = 210
triggerall = var(51) != 1
triggerall = var(50) <= 0
triggerall = command = "y"
trigger1 = ctrl
trigger2 = stateno = 200 && movecontact
"""
AQUA_CNS = "[Data]\nlife = 1000\n" + "".join(
    "[Statedef %d]\ntype = S\nmovetype = A\nphysics = S\nanim = %d\nctrl = 0\n%s" % (n, n, hitdef(40)) for n in (200, 210, 1000))
AQUA_AIR = AIR + "[Begin Action 210]\nClsn1: 1\n Clsn1[0] = 0,-80,60,-20\n0,0, 0,0, 4\n0,0, 0,0, 10\n"
sc = S.scan_character(char({"c.def": DEF, "c.cmd": AQUA_CMD, "c.cns": AQUA_CNS, "c.air": AQUA_AIR}))
cmds = {m["state"]: m["cmd"] for m in sc["moves"]}
check(cmds.get(200) == "x" and cmds.get(210) == "y" and cmds.get(1000) == "qcb_x",
      "AI-switch variable: the player's own buttons for every move (was buf:AI1 for all): %s" % cmds)
check(not any("ai" in m["cmd"].lower() for m in sc["moves"]), "no move asks for the AI's own command")
r = [m for m in sc["moves"] if m["state"] == 200][0]
check((51, "n", 1) in set(map(tuple, r.get("gates") or [])),
      "the move keeps its gate var(51) != 1 (true while the built-in AI is off)")
# ------------------------------------------------------------------ v4.1.2: Kurumi Tokisaki by Hikariebun
# MP: "detects no attacks or supers when scanned". Her command file writes every move as
#   value = var(7) := 200
#   triggerall = ((command = "holda" && command != "holdfwd") && (var(59)=0)) || ((var(55)=200) && (var(59)!=0))
#   trigger1 = (stateno = [0,19]) || (stateno = [20,21]) || STATENO = 120
# - the state stored in a variable on the way, held buttons, the neutral states named instead of Ctrl, and her built-in
# AI's choice (var(55)) in place of the input while var(59) is on; her attacks are Projectiles.
KURUMI_CMD = """[Command]
name = "holda"
command = /$a
time = 1
[Command]
name = "holdb"
command = /$b
time = 1
[Command]
name = "holdy"
command = /$y
time = 1
[Command]
name = "holdz"
command = /$z
time = 1
[Command]
name = "holddown"
command = /$D
time = 1
[Command]
name = "holdfwd"
command = /$F
time = 1
[Command]
name = "holds"
command = /$s
time = 1
[Statedef -1]
[State -1, 1000]
type = changestate
value = var(7) := 1000
triggerall = ((command = "holds" && command = "holddown") && (var(59)=0)) || ((var(55)=1000) && (var(59)!=0))
triggerall = power >= 1500
trigger1 = (stateno = [0,999]) && (stateno != 300)
[State -1, 1050]
type = changestate
value = var(7) := 1050
triggerall = 0
triggerall = ((command = "holds" && command = "holdfwd") && (var(59)=0)) || ((var(55)=1050) && (var(59)!=0))
trigger1 = (stateno = [0,999])
[State -1, 300]
type = changestate
value = var(7) := 300
triggerall = ((command = "holdz") && (var(59)=0)) || ((var(55)=300) && (var(59)!=0))
trigger1 = (stateno = [0,19]) || (stateno = [20,21]) || (stateno = [200,999])
trigger1 = var(9) := 0 + (fvar(2) >= 1000) * (((command = "holdy") && (var(59)=0)) || ((var(56) > 0) && (var(59)!=0))) || 1
[State -1, 210]
type = changestate
value = var(7) := 210
triggerall = statetype != A
triggerall = ((command = "holdb") && (var(59)=0)) || ((var(55)=210) && (var(59)!=0))
trigger1 = (stateno = [0,19]) || (stateno = [20,21]) || STATENO = 120
[State -1, 200]
type = changestate
value = var(7) := 200
triggerall = statetype != A
triggerall = ((command = "holda" && command != "holdfwd") && (var(59)=0)) || ((var(55)=200) && (var(59)!=0))
trigger1 = (stateno = [0,19]) || (stateno = [20,21]) || STATENO = 120
"""
def shot(n, dmg):
    return ("[Statedef %d]\ntype = S\nmovetype = A\nphysics = S\nanim = %d\nctrl = 0\n"
            "[State %d, shot]\ntype = Projectile\ntrigger1 = AnimElem = 2\nprojanim = 210\nattr = S, NP\n"
            "damage = 1+ceil((%d)*fvar(0)),ceil(5*fvar(0))\n" % (n, n, n, dmg))
KURUMI_CNS = "[Data]\nlife = 1000\n" + shot(200, 30) + shot(210, 50) + shot(300, 70) + shot(1000, 150) + shot(1050, 99)
KAIR = AIR + "".join("[Begin Action %d]\n0,0, 0,0, 4\n0,0, 0,0, 10\n" % n for n in (210, 300, 1050))
sc = S.scan_character(char({"c.def": DEF, "c.cmd": KURUMI_CMD, "c.cns": KURUMI_CNS, "c.air": KAIR}))
mv = {m["state"]: m for m in sc["moves"]}
check(sorted(mv) == [200, 210, 300, 1000], "a state stored on the way (`value = var(7) := 200`) is the state; "
      "`triggerall = 0` (switched off) is left out: %s" % sorted(mv))
check(mv.get(200, {}).get("steps") == [(16, "b", 0)] and mv.get(1000, {}).get("steps") == [(1026, "b", 0)],
      "held buttons: a for the jab, s + down for the super (%s)" % (mv.get(1000, {}).get("steps"),))
check(mv.get(300, {}).get("steps") == [(512, "b", 0)],
      "a line that only stores something (`var(9) := ... holdy ... || 1`) asks for no y: %s" % (mv.get(300, {}).get("steps"),))
check(all(m["co"] == 0 for m in mv.values()), "`stateno = [0,19] || [20,21]` (the neutral states, not Ctrl): usable "
      "from neutral, not only as cancels")
check(abs(mv.get(210, {}).get("dmg", 0) - 0.051) < 1e-9 and mv.get(1000, {}).get("cost") == 1500 and
      mv.get(1000, {}).get("cat") == "super", "Projectile damage counts (it was 0): jab-shot %.3f, super %.3f"
      % (mv.get(210, {}).get("dmg", 0), mv.get(1000, {}).get("dmg", 0)))
check(sc["meta"].get("aiv") == 59, "var(59) is her built-in AI's switch (aiv=59)")
w = os.path.join(tempfile.mkdtemp(), "k.scan")
S.write_scan(sc, w)
check(" aiv=59" in open(w).read().splitlines()[1], "... written to the scan for the engine")
sc2 = S.scan_character(char({"c.def": DEF, "c.cmd": HOMURA_CMD, "c.cns": HOMURA_CNS, "c.air": AIR}))
check(sc2["meta"].get("aiv") is None, "no switch where there is none (the Homura fixture)")
# v4.2.1: Zander's Mugen Remastered (ZMR) characters write the switch over a block's trigger lines
ZMR_CMD = "[Statedef -1]\n" + "".join(
    "[State -1, P%d]\ntype = ChangeState\nvalue = %d\ntriggerall = !var(59)||(var(59)&&(var(50)=1))\n"
    "triggerall = command = \"%s\"\ntrigger1 = ctrl\n\n" % (i, 200 + 10 * i, b) for i, b in enumerate("xyz")) + "".join(
    "[State -1, AI %d]\ntype = ChangeState\nvalue = %d\ntriggerall = var(59) && var(50)>5\ntrigger1 = random < 50\n"
    "trigger1 = ctrl\n\n" % (i, 200 + 10 * i) for i in range(3))
check(S.ai_switch_var_blocks(ZMR_CMD) == 59, "ZMR style (`triggerall = !var(59)||...` above `command = \"x\"`, AI blocks "
      "`var(59) && var(50)>5`): var(59) is the switch")
STANCE_CMD = "[Statedef -1]\n" + "".join(
    "[State -1, S%d]\ntype = ChangeState\nvalue = %d\ntriggerall = !var(5)\ntriggerall = command = \"%s\"\ntrigger1 = ctrl\n\n"
    % (i, 200 + i, b) for i, b in enumerate("xyz")) + "".join(
    "[State -1, T%d]\ntype = ChangeState\nvalue = %d\ntriggerall = var(5)\ntriggerall = command = \"%s\"\ntrigger1 = ctrl\n\n"
    % (i, 300 + i, b) for i, b in enumerate("xyz"))
check(S.ai_switch_var_blocks(STANCE_CMD) is None, "a stance variable (commands with !var(5) and with var(5)) is no switch")
z = open(os.path.join(sim.ROOT, "data", "adaptive_ai.zss"), encoding="utf-8").read()
check("ignoreHitPause if !isHelper && map(aai_aiv) > 0 && map(aai_noai) = 1 {\n\tif var(map(aai_aiv) - 1) := 0 {" in z
      and "varSet{" not in z,
      "adaptive_ai.zss sets it back to 0 while her built-in AI is suppressed")
# in a match: the engine publishes it only while the built-in AI is suppressed
from ikemen_stub import Env
for mode, want in (("suppress", 60), ("keep", 0)):
    e = Env("[NativeAI]\nmode = %s\n" % mode)
    open(os.path.join(e.tmp, "adaptive_ai_hero_hero.scan"), "w").write(
        "AAIS1\nv name=Hero life=1000 front=16 nai=1 aiv=59\n"
        "s sc_a state=200 cat=normal stance=SC cost=0 co=0 steps=16b cmd=a dmg=0.05\n")
    e.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=8, posX=300),
                 dict(pn=2, name="Foe", ai=8, posX=500)])
    e.G.RS = 2
    e.step(30)
    check(e.maps(1).get("aai_aiv") == want, "NativeAI.mode = %s: map aai_aiv = %s (var 59 + 1, or 0)" % (mode, e.maps(1).get("aai_aiv")))

print("%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
