"""Scanned inputs are the character's own, and the AI recognises one move however it was found.
Run: python tests/test_scan_inputs.py

Built from user reports: a command defined twice (full motion + shortcut) was scanned as the shortcut; D, D, x became
D, D, D+x and the two Ds were sent as one long press; a level 3 that starts with a pause state was not found (nor one whose
State -1 entry lives in a .st file); the same move from movelist.dat and from the scan counted as two moves."""
import os
import re
import shutil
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


# ------------------------------------------------------------ a character with the reported patterns
d = tempfile.mkdtemp()
ch = os.path.join(d, "king")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), ch)
with open(os.path.join(ch, "mini.cmd"), "a") as f:
    f.write('''
[Command]
name = "hcf_x"
command = ~B, DB, D, DF, F, x
[Command]
name = "hcf_x"
command = ~D, B, x
[Command]
name = "dd_x"
command = D, D, x

[State -1, HCF]
type = ChangeState
value = 1400
triggerall = command = "hcf_x"
trigger1 = statetype = S
trigger1 = ctrl

[State -1, DD]
type = ChangeState
value = 1300
triggerall = command = "dd_x"
trigger1 = statetype = S
trigger1 = ctrl
''')
with open(os.path.join(ch, "mini.cmd"), "a") as f:
    f.write('''
[Command]
name = "lv3"
command = ~D, DF, F, D, DF, F, y
''')
with open(os.path.join(ch, "mini.st"), "a") as f:
    f.write('''
[Statedef -1]

[State -1, Level 3]
type = ChangeState
value = 3100
triggerall = command = "lv3"
triggerall = power >= 3000
trigger1 = statetype = S
trigger1 = ctrl

[Statedef 1300]
type = S
movetype = A
anim = 1300
[State 1300, hit]
type = HitDef
trigger1 = Time = 0
attr = S, SA
damage = 60
guardflag = MA

[Statedef 1400]
type = S
movetype = A
anim = 1400
[State 1400, hit]
type = HitDef
trigger1 = Time = 0
attr = S, SA
damage = 90
guardflag = MA

[Statedef 3100]
type = S
movetype = A
anim = 3100
[State 3100, pause]
type = SuperPause
trigger1 = Time = 0
[State 3100, cost]
type = PowerAdd
trigger1 = Time = 0
value = -3000
[State 3100, go]
type = ChangeState
trigger1 = AnimTime = 0
value = 3101

[Statedef 3101]
type = S
movetype = A
anim = 3101
[State 3101, hit]
type = HitDef
trigger1 = Time = 0
attr = S, HA
damage = 400
guardflag = MA
''')
with open(os.path.join(ch, "mini.air"), "a") as f:
    f.write('''
[Begin Action 1300]
1300,0, 0,0, 5
Clsn1: 1
 Clsn1[0] = 10,-60, 60,-40
1300,1, 0,0, 4
1300,2, 0,0, 10

[Begin Action 1400]
1400,0, 0,0, 7
Clsn1: 1
 Clsn1[0] = 10,-60, 90,-40
1400,1, 0,0, 4
1400,2, 0,0, 12

[Begin Action 3100]
3100,0, 0,0, 30

[Begin Action 3101]
3101,0, 0,0, 4
Clsn1: 1
 Clsn1[0] = 0,-90, 140,-10
3101,1, 0,0, 20
3101,2, 0,0, 15
''')

sc = S.scan_character(os.path.join(ch, "mini.def"))
by_state = {m["state"]: m for m in sc["moves"]}
print("== scanner ==")
hcf = by_state.get(1400)
check(hcf and S.describe(hcf) == "B, D+B, D, D+F, F, x", "a command defined twice keeps its full motion, not the later shortcut (%s)" % (hcf and S.describe(hcf)))
dd = by_state.get(1300)
check(dd and S.describe(dd) == "D, D, x", "D, D, x is scanned as exactly that: no direction added to the button (%s)" % (dd and S.describe(dd)))
qcf = by_state.get(1000)
check(qcf and S.describe(qcf) == "D, D+F, F, x", "a fireball is D, DF, F, x (%s)" % (qcf and S.describe(qcf)))
l3 = by_state.get(3100)
check(l3 is not None, "a level 3 whose first state only pauses is found (its HitDef is in the next state)")
if l3:
    check(l3["cat"] == "super" and l3["cost"] == 3000 and abs(l3["dmg"] - round(400 / sc["meta"]["life"], 4)) < 1e-6,
          "it is a 3000-power super with the damage of the state that hits (cost %s, damage %s)" % (l3["cost"], l3["dmg"]))
    check(l3.get("rf") == 140 and l3.get("su") == 35, "reach comes from the hitting state, startup includes the 30-frame pause (reach %s, startup %s)" % (l3.get("rf"), l3.get("su")))
check(any(m["state"] == 3100 for m in sc["moves"]), "State -1 entries in a .st file are read too")
holdfwd = next(m for m in sc["moves"] if m["state"] == 230)
check(S.describe(holdfwd) == "F+x", "a held direction (/$F) is still pressed together with its button")

# ------------------------------------------------------------ the engine side
print("== AI side ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
out = os.path.join(d, "king.scan")
S.write_scan(sc, out)
L.execute("SC = require('external.adaptive_ai.scan'); ML = require('external.adaptive_ai.movelist')")
frames = L.eval("""function(p, sn)
  local s = SC.load(p)
  for _, m in ipairs(s.moves) do if m.state == sn then
    local st = SC.steps(m.raw, 2, 3)
    local t = {}
    for i, x in ipairs(st) do t[i] = x[1] .. 'x' .. x[2] end
    return table.concat(t, ' ')
  end end
end""")
check(frames(out.replace("\\", "/"), 1300) == "2x2 0x2 2x2 128x3", "D, D, x is executed as D, release, D, then x alone (%s)" % frames(out.replace("\\", "/"), 1300))
sig = L.eval("function(t) local s = {} for i, x in ipairs(t) do s[i] = {x[1], x[2]} end return ML.signature(s) end")
old_style = sig(L.table_from([L.table_from([2, 2]), L.table_from([10, 2]), L.table_from([8, 2]), L.table_from([136, 3])]))
new_style = sig(L.table_from([L.table_from([2, 2]), L.table_from([10, 2]), L.table_from([8, 2]), L.table_from([128, 3])]))
movelist = L.eval("function(t) local r = ML.parse(t, {mh=2,bh=3,cf=40}) return ML.signature(r.moves[1].steps) end")("Fireball _QCF^X\n")
check(old_style == new_style == movelist, "the same move written three ways (old scan, new scan, movelist.dat) has one signature (%s)" % new_style)
charge_scan = sig(L.table_from([L.table_from([4, 33]), L.table_from([8, 2]), L.table_from([16, 3])]))
charge_ml = L.eval("function(t) local r = ML.parse(t, {mh=2,bh=3,cf=40}) return ML.signature(r.moves[1].steps) end")("Charge _~B_F^A\n")
check(charge_scan == charge_ml, "a charge move matches although the scan holds 33 frames and the movelist 40 (%s / %s)" % (charge_scan, charge_ml))

b = L.eval("new_brain")(CFG, 7, "")
b.set_movelist(b, L.eval("function(t) return ML.parse(t, {mh=2,bh=3,cf=40}) end")("Fireball _QCF^X\nDouble down _D_D^X\nSuper _QCF_QCF^X\n"))
n_before = len(b.actions)
b.set_scan(b, L.eval("function(p) local s = SC.load(p) return s end")(out.replace("\\", "/")))
info = b.scan_info
names = [a.id for a in b.actions.values()]
check(info.matched >= 3, "moves listed in movelist.dat are recognised in the scan instead of being added twice (matched %d)" % info.matched)
qcf_like = [a.id for a in b.actions.values() if a.steps and L.eval("ML.signature")(a.steps) == new_style and not (a.stance[3] and not a.stance[1])]
check(len(qcf_like) == 1, "one action for the fireball, not one per source (%s)" % qcf_like)

# head start: a freshly scanned strong move is preferred in range without any experience
print("== head start ==")
o = sim.Sim()
o.opp.x = o.hero.x + 110
obs = L.table_from(o.obs(o.hero, o.opp, 1), recursive=True)
scores = {}
for w in (0, 0.6):
    bb = L.eval("new_brain")(CFG + "\n[Scan]\nprior_weight = %s" % w, 7, "")
    bb.match_start(bb, "foe")
    bb.set_scan(bb, L.eval("function(p) local s = SC.load(p) return s end")(out.replace("\\", "/")))
    k = bb.context(bb, obs)
    a = next(x for x in bb.actions.values() if x.scan and L.eval("ML.signature")(x.steps) == "4;6;2;10;8;128")   # the half-circle special
    scores[w] = bb.score(bb, a, obs, k)
check(scores[0.6] > scores[0] + 0.2, "a fresh character leans on its scan: an in-range special scores %.2f instead of %.2f" % (scores[0.6], scores[0]))


# ------------------------------------------------------------ an input-buffer character (KOF style, as in Vans' characters)
# Commands are read by a helper that stores them in variables; State -1 checks helper(10371), var(N) instead of command.
bd = os.path.join(d, "buffered")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), bd)
cmd = open(os.path.join(bd, "mini.cmd"), encoding="utf-8").read()
cmd = cmd[:cmd.index("[Statedef -1]")] + """
[Command]
name = "qcb"
command = ~D, DB, B
[Command]
name = "qcf"
command = ~D, DF, F
[Command]
name = "2qcf"
command = ~D, DF, F, D, DF, F
[Command]
name = "hop"
command = ~D, D
time = 10
[Command]
name = "z"
command = z
[Command]
name = "holdback"
command = /$B

[Statedef -1]

[State -1, Super - both punches]
type = ChangeState
value = 3000
triggerall = !AILevel || AILevel && var(42) = 1
triggerall = numhelper(10371)
triggerall = helper(10371), var(41)
triggerall = helper(10371), var(17)
triggerall = power >= 1000
trigger1 = ctrl

[State -1, Fireball]
type = ChangeState
value = 1000
triggerall = !AILevel || AILevel && var(42) = 1
triggerall = helper(10371), var(21)
triggerall = (helper(10371), var(0) = [1,3]) || (helper(10371), var(1) = [1,3])
trigger1 = ctrl

[State -1, Hop kick]
type = ChangeState
value = 1200
triggerall = !AILevel || AILevel && var(42) = 1
triggerall = helper(10371), var(24)
triggerall = helper(10371), var(3) = [1,3]
trigger1 = ctrl

[State -1, Forward X (AILevel cond)]
type = ChangeState
value = 230
triggerall = !AILevel || AILevel && var(42) = 1
triggerall = cond((AILevel && var(42) = 1), (helper(10371), sysvar(1)) & 2, command = "holdfwd")
triggerall = helper(10371), var(0) = [1,3]
trigger1 = ctrl

[State -1, Crouch A]
type = ChangeState
value = 400
triggerall = (helper(10371), sysvar(1)) & 8
triggerall = helper(10371), var(3) = [1,3]
trigger1 = ctrl

[State -1, Stand A close or far]
type = ChangeState
value = ifelse(p2bodydist x <= 20, 210, 200)
triggerall = !((helper(10371), sysvar(1)) & 8)
triggerall = helper(10371), var(3) = [1,3]
trigger1 = ctrl
"""
open(os.path.join(bd, "mini.cmd"), "w", encoding="utf-8").write(cmd)
with open(os.path.join(bd, "mini.st"), "a", encoding="utf-8") as f:
    f.write("""
[Statedef 10371]
anim = 1
ctrl = 0

[State 10371, DOWN]
type = VarSet
triggerall = !(sysvar(1)&8)
trigger1 = !root,AILevel
trigger1 = command = "holddown"
trigger2 = root,AILevel && fvar(2)
trigger2 = partner,command = "holddown"
sysvar(1) = sysvar(1)+8

[State 10371, LEFT]
type = VarSet
trigger1 = !root,AILevel
trigger1 = p2dist X >= 0 && command = "holdfwd"
trigger2 = !root,AILevel
trigger2 = p2dist X < 0 && command = "holdback"
sysvar(1) = sysvar(1)+2

[State 10371, LP Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command = "x"
trigger2 = root,AILevel && fvar(2)
trigger2 = partner,command = "x"
var(0) = 3

[State 10371, MP Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command = "y"
var(1) = 3

[State 10371, LK Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command = "a"
var(3) = 3

[State 10371, 2xQCF Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = p2dist X >= 0 && command = "2qcf" && command != "holdback"
trigger2 = !root,AILevel
trigger2 = p2dist X < 0 && command = "2qcb" && command != "holdfwd"
var(41) = 18

[State 10371, QCF Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command != "holddown"
trigger1 = p2dist X >= 0 && command = "qcf" && command != "holdback"
trigger2 = !root,AILevel
trigger2 = p2dist X < 0 && command = "qcb" && command != "holdfwd"
var(21) = 13

[State 10371, D,D Init]
type = VarSet
trigger1 = !root,AILevel
trigger1 = command = "hop"
var(24) = 11

[State c, double button check]
type = null
trigger1 = var(17) := (((var(0) = [1,3]) && (var(1) = [1,3])))
""")
# a controller labelled with another state's number still belongs to the Statedef above it (MUGEN ignores the label)
st = open(os.path.join(bd, "mini.cns"), encoding="utf-8").read()
st = st.replace("[State 1200, ", "[State 99999, ", 1)
open(os.path.join(bd, "mini.cns"), "w", encoding="utf-8").write(st)

bsc = S.scan_character(os.path.join(bd, "mini.def"))
bym = {m["state"]: m for m in bsc["moves"]}
desc = lambda n: S.describe(bym[n]) if n in bym else None
check(any("input buffer" in n for n in bsc["notes"]), "an input-buffer system is recognised (%s)" % bsc["notes"][:1])
check(desc(1000) == "D, D+F, F, x", "a buffered fireball is scanned as its motion + button, not the cross-up mirror (%s)" % desc(1000))
check(desc(3000) == "D, D+F, F, D, D+F, F, x+y" and bym[3000]["cat"] == "super",
      "a buffered super needs the motion and both buttons of its double-button check (%s)" % desc(3000))
check(desc(1200) == "D, D, a", "a buffered D, D move keeps both downs (%s)" % desc(1200))
check(desc(230) == "F+x", "cond(AILevel, ..., command = \"holdfwd\") takes the branch a human uses: F+x (%s)" % desc(230))
check(desc(400) == "D+a", "a direction held in the buffer's sysvar is pressed with the button: D+a (%s)" % desc(400))
check(desc(200) == "a", "value = ifelse(close, 210, 200) gives the default state 200 (%s)" % desc(200))
check(1200 in bym and bym[1200].get("dmg", 0) > 0, "a HitDef whose header carries another state's number is still read")
check(bsc["meta"].get("ag") == 1 and any("ignored while AILevel" in n for n in bsc["notes"]),
      "inputs gated by !AILevel are reported, and the scan tells the engine to silence the built-in AI")
check(not any(m["state"] == 195 for m in bsc["moves"]), "nothing is invented for states the buffer never reaches")


# ------------------------------------------------------------ POTS-style input maps (map(cmd_236p), a State -4 input reader)
# From a user report: POTS characters "could barely do anything other than block". Their moves check maps named in numpad
# notation, set by a ZSS input reader in State -4 that only runs while AILevel is 0.
pd = os.path.join(d, "potsish")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), pd)
cmd = open(os.path.join(pd, "mini.cmd"), encoding="utf-8").read()
cmd = cmd[:cmd.index("[Statedef -1]")] + """
[Statedef -1]

[State -1, Super]
type = changestate
value = 3000
triggerall = !AIlevel
triggerall = map(cmd_236236p)
triggerall = power >= 1000 && map(customcombo) <= 60
trigger1 = ctrl

[State -1, EX DP]
type = changestate
value = 1100
triggerall = !AIlevel
triggerall = map(cmd_623pp)
triggerall = power >= 500
trigger1 = ctrl

[State -1, Fireball]
type = changestate
value = 1000
triggerall = !AIlevel
triggerall = map(cmd_236p)
trigger1 = ctrl || stateno = [100, 101]

[State -1, Forward Roll]
type = changestate
value = 720
triggerall = !AIlevel
triggerall = map(cmd_ax)
trigger1 = ifelse(map(cmd_reverse), command = "/$B", command = "/$F")
trigger1 = ctrl

[State -1, Dodge]
type = changestate
value = 710
triggerall = !AIlevel
triggerall = map(cmd_ax)
trigger1 = ctrl

[State -1, Custom Combo]
type = changestate
value = ifelse(statetype = A, 905, 900)
triggerall = !AIlevel
triggerall = map(cmd_cz)
triggerall = power >= 2000
trigger1 = ctrl

[State -1, Throw]
type = changestate
value = 800
triggerall = command = "holdfwd" || command = "holdback"
triggerall = map(cmd_pp) || map(cmd_kk)
trigger1 = ctrl

[State -1, Crouch A]
type = changestate
value = 400
triggerall = map(cmd_a)
triggerall = statetype != A && command = "holddown"
trigger1 = ctrl

[State -1, Forward Dash]
type = changestate
value = 102
triggerall = map(cmd_66)
trigger1 = ctrl
"""
open(os.path.join(pd, "mini.cmd"), "w", encoding="utf-8").write(cmd)
with open(os.path.join(pd, "mini.st"), "a", encoding="utf-8") as f:
    f.write("""
[Statedef 102]
type = S
movetype = I
anim = 0
[State 102, go]
type = VelSet
trigger1 = 1
x = 6

[Statedef 710]
type = S
movetype = I
anim = 0
[State 710, invincible]
type = NotHitBy
trigger1 = 1
value = SCA

[Statedef 720]
type = S
movetype = I
anim = 0
[State 720, invincible]
type = NotHitBy
trigger1 = 1
value = SCA
[State 720, roll]
type = VelSet
trigger1 = 1
x = 5

[Statedef 900]
type = S
movetype = I
anim = 0
[State 900, cost]
type = PowerAdd
trigger1 = 1
value = -2000
[State 900, invincible during the flash]
type = NotHitBy
trigger1 = 1
value = SCA

[Statedef 800]
type = S
movetype = A
anim = 200
[State 800, grab]
type = HitDef
trigger1 = 1
attr = S, NT
damage = 0
p2stateno = 820
""")
open(os.path.join(pd, "inputs.zss"), "w", encoding="utf-8").write("""[Statedef -4]

# Human players only
ignorehitpause if !AIlevel && !ishelper {
	let button_a = inputTime(a);
	if $button_a = 1 {mapSet{map: "cmd_a"; value: 5}}
}
""")
dtxt = open(os.path.join(pd, "mini.def"), encoding="utf-8").read()
dtxt = re.sub(r"(?im)^(st\s*=.*)$", r"\1\nst9 = inputs.zss", dtxt, count=1)
open(os.path.join(pd, "mini.def"), "w", encoding="utf-8").write(dtxt)
st = open(os.path.join(pd, "mini.cns"), encoding="utf-8").read()
st = re.sub(r"(?i)(damage\s*=\s*)(\d+)", lambda m: m.group(1) + "ceil(ifElse(fvar(11) * %s < 7, 7, fvar(11) * %s))" % (m.group(2), m.group(2)), st, count=1)
open(os.path.join(pd, "mini.cns"), "w", encoding="utf-8").write(st)

psc = S.scan_character(os.path.join(pd, "mini.def"))
pym = {m["state"]: m for m in psc["moves"]}
pdesc = lambda n: S.describe(pym[n]) if n in pym else None
check(pdesc(1000) == "D, D+F, F, x", "map(cmd_236p) is read as quarter circle forward + punch (%s)" % pdesc(1000))
check(pdesc(1100) == "F, D, D+F, x+y" and pym[1100]["cost"] == 500, "map(cmd_623pp): dragon punch with two punches, an EX move costing 500 (%s)" % pdesc(1100))
check(pdesc(3000) == "D, D+F, F, D, D+F, F, x" and pym[3000]["cat"] == "super", "map(cmd_236236p) is a super (%s)" % pdesc(3000))
check(pdesc(400) == "D+a", "map(cmd_a) + holddown is a crouching kick (%s)" % pdesc(400))
check(pdesc(800) == "F+x+y", "a throw with holdfwd || holdback presses forward only, never both (%s)" % pdesc(800))
check(pym.get(720, {}).get("cat") == "evade" and pdesc(720) == "F+a+x" and pym[720].get("dir") == 1,
      "the forward roll is found as an evasion, F+a+x, moving forward (ifelse(map(cmd_reverse), ...) takes the normal side)")
check(pym.get(710, {}).get("cat") == "evade" and pdesc(710) == "a+x" and pym[710].get("dir") == 0, "the dodge (invincible, no hit) is an evasion too")
check(pym.get(900, {}).get("cat") == "super" and pym[900].get("buff") == 1 and pym[900]["cost"] == 2000,
      "Custom Combo (costs 2000, no hit of its own) is kept as a power-up used up close")
check(pym.get(102, {}).get("cat") == "move" and pdesc(102) == "F, F", "the dash (map(cmd_66)) is found")
check(psc["meta"].get("a4") == 1 and any("State -4" in n for n in psc["notes"]),
      "an input reader in the character's own State -4 that checks AILevel is detected (the AI level gets set to 0)")
dmg0 = [m for m in sc["moves"] if m["state"] == min(m2["state"] for m2 in sc["moves"] if m2["cat"] == "normal")]
check(S.state_value("1000 + 10 * (var(50) > 0)") == 1000 and S.state_value("ifelse(abs(map(truebodydistx)) <= 13, 201, 200)") == 200,
      "state numbers written as 'base + mode offset' or close/far ifelse give the base move")
check(S.damage_value("ceil(ifElse(fvar(11) * 25 < 7, 7, fvar(11) * 25)), 0") == 25 and S.damage_value("60, 8") == 60,
      "damage written as a scaling expression is read as its constant (25), not the variable number (11)")

# ------------------------------------------------------------ explod buffers (EXPLODsive Buffering System, e.g. KarmaChameleon)
ed = os.path.join(d, "explodish")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), ed)
cmd = open(os.path.join(ed, "mini.cmd"), encoding="utf-8").read()
cmd = cmd[:cmd.index("[Statedef -1]")] + """
;Down:										90000002
;Down-right:									90000003
;Down-left:									90000001
;x:										90000200
;y:										90000210
;z:										90000220
;a:										90000230
;Down (3 ticks):					(D with a 3 tick buffer)		90000012
;D, DR, R:					(QCF)				90010006
;D, DL, L:					(QCB)				90010104
;D, DR, R, D, DR, R:				(QCFx2)				90030016

[Statedef -1]

[State -1, Press x]
type = Explod
trigger1 = NumHelper(90000005) && !IsHelper && !AILevel
trigger1 = Helper(90000005), command = "x"
anim = 1
ID = 90000200

[State -1, Super]
type = ChangeState
value = 3000
triggerAll = !AILevel
triggerAll = (ifElse(P2Dist x < 0, Facing = -1, Facing = 1) && NumExplod(90030016)) || (ifElse(P2Dist x < 0, Facing = 1, Facing = -1) && NumExplod(90030114))
triggerAll = NumExplod(90000200) || NumExplod(90000205) || NumExplod(90000210)
triggerAll = Power >= 1000
trigger1 = ctrl

[State -1, EX Fireball]
type = ChangeState
value = 1100
triggerAll = !AILevel
triggerAll = (ifElse(P2Dist x < 0, Facing = -1, Facing = 1) && NumExplod(90010006)) || (ifElse(P2Dist x < 0, Facing = 1, Facing = -1) && NumExplod(90010104))
triggerAll = (ifElse(NumExplod(90000200), 1, 0) + ifElse(NumExplod(90000210), 1, 0) + ifElse(NumExplod(90000220), 1, 0) >= 2) || (ifElse(NumExplod(90000205), 1, 0) + ifElse(NumExplod(90000215), 1, 0) >= 2)
triggerAll = Power >= 500
trigger1 = ctrl

[State -1, Fireball]
type = ChangeState
value = 1000
triggerAll = !AILevel
triggerAll = (ifElse(P2Dist x < 0, Facing = -1, Facing = 1) && NumExplod(90010006)) || (ifElse(P2Dist x < 0, Facing = 1, Facing = -1) && NumExplod(90010104))
triggerAll = NumExplod(90000200) || NumExplod(90000205)
trigger1 = ctrl

[State -1, Crouching Light Kick]
type = ChangeState
value = 400
triggerAll = !AILevel
triggerAll = (NumExplod(90000002) || NumExplod(90000003) || NumExplod(90000001)) && (NumExplod(90000230) || command = "a")
trigger1 = ctrl

[State -1, Standing Light Kick]
type = ChangeState
value = 200
triggerAll = !AILevel
triggerAll = (!NumExplod(90000002) && !NumExplod(90000003) && !NumExplod(90000001)) && (NumExplod(90000230) || command = "a")
trigger1 = ctrl
"""
open(os.path.join(ed, "mini.cmd"), "w", encoding="utf-8").write(cmd)
esc = S.scan_character(os.path.join(ed, "mini.def"))
eym = {m["state"]: m for m in esc["moves"]}
edesc = lambda n: S.describe(eym[n]) if n in eym else None
check(any("explod" in n for n in esc["notes"]), "an explod buffer is recognised from its legend (%s)" % esc["notes"][:1])
check(edesc(1000) == "D, D+F, F, x", "NumExplod(90010006) + NumExplod(90000200) = quarter circle forward + x (%s)" % edesc(1000))
check(edesc(1100) == "D, D+F, F, x+y", "'any two of x/y/z' presses exactly two buttons, not three (%s)" % edesc(1100))
check(edesc(3000) == "D, D+F, F, D, D+F, F, x" and eym[3000]["cat"] == "super", "the QCFx2 super (%s)" % edesc(3000))
check(edesc(400) == "D+a" and edesc(200) == "a", "held-down explods make the crouching kick D+a; the standing one is a (%s / %s)" % (edesc(400), edesc(200)))


# ------------------------------------------------------------ MASA-style choices, idle hub states, self-damage (v3.11)
md = os.path.join(d, "masaish")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), md)
cmd = open(os.path.join(md, "mini.cmd"), encoding="utf-8").read()
cmd = cmd[:cmd.index("[Statedef -1]")] + """
[Command]
name = "boom_x"
command = ~60$B, $F, x
[Command]
name = "boom_y"
command = ~60$B, $F, y
[Command]
name = "boom_x3"
command = ~10$B, $F, x

[Statedef -1]
[State -1]
Type = ChangeState
TriggerAll = Ctrl && RoundState = 2
Trigger1 = (Command="boom_x"||Command="boom_y") && Var(10) = 0
Trigger2 = Command="boom_x3" && Var(12) = -2
Trigger3 = (Command="x"||Command="y") && Command="holdfwd" && Var(10) = 2
Value = IFelse(Command="boom_x"||Command="boom_x3"||Command="x", 1000, 1100)

[State -1]
Type = ChangeState
Trigger1 = (Command="x"||Command="y"||Command="a") && StateType = S && Ctrl
Value = IFelse(Command="x",200,IFelse(Command="y",210,230))
"""
open(os.path.join(md, "mini.cmd"), "w", encoding="utf-8").write(cmd)
msc = S.scan_character(os.path.join(md, "mini.def"))
mdesc = {}
for m in msc["moves"]:
    mdesc.setdefault(m["state"], []).append(S.describe(m))
check(mdesc.get(1000) == ["B (hold 63), F, x"] and mdesc.get(1100) == ["B (hold 63), F, y"],
      "one ChangeState for light and medium charge moves (Command=a||Command=b, value = IFelse(Command=...)) gives both, "
      "with the full charge only (%s / %s)" % (mdesc.get(1000), mdesc.get(1100)))
check(mdesc.get(200) == ["x"] and mdesc.get(210) == ["y"] and mdesc.get(230) == ["a"],
      "several normals in one ChangeState are told apart by the IFelse in its value (%s)" % {k: mdesc.get(k) for k in (200, 210, 230)})

hd = os.path.join(d, "hubish")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), hd)
cmd = open(os.path.join(hd, "mini.cmd"), encoding="utf-8").read()
open(os.path.join(hd, "mini.cmd"), "w", encoding="utf-8").write(cmd[:cmd.index("[Statedef -1]")] + "[Statedef -1]\n")
with open(os.path.join(hd, "mini.st"), "a", encoding="utf-8") as f:
    f.write("""
[Statedef 3900]
type = S
movetype = I
anim = 0
[State 3900, jab]
type = ChangeState
trigger1 = command = "x"
value = 200
[State 3900, kick]
type = ChangeState
trigger1 = command = "a"
value = 230
[State 3900, drain super]
type = ChangeState
trigger1 = command = "QCF_x" && power >= 1000
value = 3500

[Statedef 3500]
type = S
movetype = A
anim = 200
[State 3500, hit]
type = HitDef
trigger1 = 1
damage = 100
[State 3500, drain on]
type = VarSet
trigger1 = time = 0
var(11) = 1
[State 3500, back]
type = ChangeState
trigger1 = animtime = 0
value = 3900

[Statedef 3600]
type = S
movetype = A
anim = 200
[State 3600, hit]
type = HitDef
trigger1 = 1
damage = 80
[State 3600, costs life]
type = LifeAdd
trigger1 = time = 0
value = -120
[State 3600, back]
type = ChangeState
trigger1 = animtime = 0
value = 3900

[Statedef -3]
[State -3, drain]
type = LifeAdd
triggerall = var(11) = 1
trigger1 = gametime % 3 = 0
value = -3

[Statedef 195]
type = S
anim = 0
[State 195]
type = ChangeState
trigger1 = animtime = 0
value = 3900
[Statedef 5900]
type = S
anim = 0
[State 5900]
type = ChangeState
trigger1 = time = 0
value = 3900
""")
st = open(os.path.join(hd, "mini.st"), encoding="utf-8").read()
st = st.replace("[State 3900, drain super]", "[State 3900, life super]\ntype = ChangeState\ntrigger1 = command = \"DP_y\"\nvalue = 3600\n\n[State 3900, drain super]", 1)
open(os.path.join(hd, "mini.st"), "w", encoding="utf-8").write(st)
hsc = S.scan_character(os.path.join(hd, "mini.def"))
hym = {m["state"]: m for m in hsc["moves"]}
check(200 in hym and 230 in hym and 3500 in hym and any("state 3900" in n for n in hsc["notes"]),
      "a character that idles in its own state (3900) and reads its inputs there gets its moves found (%s)" % sorted(hym))
check(abs(hym.get(3600, {}).get("sd", 0) - 120.0 / hsc["meta"]["life"]) < 1e-3 and hym.get(3500, {}).get("sd") == 0.3,
      "moves that cost their user life are marked: a LifeAdd on itself, and switching on a life drain (%s / %s)" % (
          hym.get(3600, {}).get("sd"), hym.get(3500, {}).get("sd")))
check(not hym.get(200, {}).get("sd"), "going back to the idle state does not make every move look self-damaging")


# ------------------------------------------------------------ MASA's Zangief (v3.12)
zd2 = os.path.join(d, "grappler")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), zd2)
cmd = open(os.path.join(zd2, "mini.cmd"), encoding="utf-8").read()
cmd = cmd[:cmd.index("[Statedef -1]")] + """
[Command]
name = "z"
command = z
time = 1
[Command]
name = "spd"
command = ~F, U, B, D, x
time = 15
[Command]
name = "spd"
command = ~B, D, F, U, x
time = 15

[Statedef -1]
[State -1]
Type = ChangeState
Trigger1 = Command = "spd" && (StateType!=A) && (Ctrl||StateNo=40) && AILevel=0
Value = 1400
[State -1]
Type = ChangeState
Trigger1 = (Command="x"&&Command="y"&&Command="z") && StateType!=A && Ctrl && AILevel=0
Value = 1500
"""
open(os.path.join(zd2, "mini.cmd"), "w", encoding="utf-8").write(cmd)
with open(os.path.join(zd2, "mini.st"), "a", encoding="utf-8") as f:
    f.write("""
[StateDef 1400]
Type = U
MoveType = A
Anim = 200
[State 1400]
Type = HitDef
Trigger1 = Time = 0
Damage = 0
P1StateNo = 1401
P2StateNo = 1402
[StateDef 1401]
Type = S
MoveType = A
Anim = 200
[State 1401]
Type = TargetState
Trigger1 = AnimTime = 0
Value = 1403
[StateDef 1402]
Type = S
MoveType = H
Anim = 200
[State 1402]
Type = ChangeAnim2
Trigger1 = 1
Value = 1
[StateDef 1403]
Type = A
MoveType = H
Anim = 200
[State 1403]
Type = LifeAdd
Trigger1 = Time = 0
Value = -350
[StateDef 1500]
Type = S
MoveType = A
Anim = 200
[State 1500]
Type = HitDef
Trigger1 = 1
Attr = S, SA
Damage = Ceil((26+(Random<600&&Var(10)!=1)-(Var(10)=1)*5) *IFelse(P2Life>210,1,IFelse(P2Life>179,.875,.25)))*7
""")
gsc = S.scan_character(os.path.join(zd2, "mini.def"))
gym = {m["state"]: m for m in gsc["moves"]}
gdesc = lambda n: S.describe(gym[n]) if n in gym else None
life = float(gsc["meta"]["life"])
check(gdesc(1500) == "x+y+z" and gym[1500]["cat"] == "special",
      "Command=x && Command=y && Command=z presses all three at once, and the lariat is a special (%s, %s)" % (gdesc(1500), gym.get(1500, {}).get("cat")))
check(abs(gym.get(1500, {}).get("dmg", 0) - 182 / life) < 1e-3,
      "a damage formula is worked out (Ceil((26 + random bonus) * life scaling) * 7 = 182), not read as its largest number (600)")
check(gdesc(1400) == "B, D, F, U, x", "of the ways a 360 is written, the one ending on up is used, so it does not jump first (%s)" % gdesc(1400))
check(gym.get(1400, {}).get("cat") == "throw" and abs(gym[1400]["dmg"] - 350 / life) < 1e-3,
      "a command grab whose damage is in the opponent's thrown state (via TargetState) gets that damage (%.3f)" % gym.get(1400, {}).get("dmg", 0))

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
