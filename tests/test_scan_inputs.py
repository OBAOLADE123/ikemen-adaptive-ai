"""Scanned inputs are the character's own, and the AI recognises one move however it was found.
Run: python tests/test_scan_inputs.py

Built from user reports: a command defined twice (full motion + shortcut) was scanned as the shortcut; D, D, x became
D, D, D+x and the two Ds were sent as one long press; a level 3 that starts with a pause state was not found (nor one whose
State -1 entry lives in a .st file); the same move from movelist.dat and from the scan counted as two moves."""
import os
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

print("\n%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
