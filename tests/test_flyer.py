"""Flying idle states read from [Statedef -1] (v4.2.2): Kirbey's Gotengo (SNES).
Run: python tests/test_flyer.py

MP (Discord): "Kirbey's Gotengo doesn't really seem to do much of anything... it DOES do stuff, but isn't as
aggressive as I expected." Gotengo, a flying battleship, jumps into state 1210 and stays there: no control, steered by
the held directions (8 ways), and its moves are ChangeStates in -1 with `triggerall = Stateno = 1210` (2210 in its
attack mode). The scanner took them for cancels out of a move, so the AI used them only after a hit and otherwise
waited for control that 1210 never gives. Its freeze ray `~30x` (hold x, let go) was read as a plain x.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
sys.path.insert(0, os.path.join(sim.ROOT, "tools"))
import aai_scan as S

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


DEF = "[Files]\ncmd = c.cmd\ncns = c.cns\nanim = c.air\n"
CMD = """[Command]
name = "a"
command = a
time = 1
[Command]
name = "x"
command = x
time = 1
[Command]
name = "Reitou"
command = ~30x
time = 20
[Command]
name = "kakusanL"
command = ~D, F, a
[Command]
name = "hhoushaL"
command = ~D, B, a
[Statedef -1]
[State -1]
type = ChangeState
value = 1250
triggerall = Stateno = 1210
trigger1 = command = "Reitou"
[State -1]
type = ChangeState
value = 1230
triggerall = Stateno = 1210
trigger1 = command = "kakusanL"
[State -1]
type = ChangeState
value = 1240
triggerall = Stateno = 1210
trigger1 = command = "hhoushaL"
[State -1]
type = ChangeState
value = 1220
triggerall = Stateno = 1210
triggerall = time > 30
trigger1 = command = "a"
[State -1, a cancel stays a cancel]
type = ChangeState
value = 1300
triggerall = Stateno = 1220
trigger1 = command = "x"
"""
CNS = """[Data]
life = 1000
[Statedef 40]
type = S
ctrl = 0
[State 40, fly]
type = ChangeState
trigger1 = time > 3
value = 1210
[Statedef 1210]
type = S
movetype = I
physics = N
ctrl = 0
anim = 0
[Statedef 1211]
type = S
movetype = I
ctrl = 0
[State 1211, back]
type = ChangeState
trigger1 = time > 180
value = 1210
"""
for n in (1220, 1230, 1240, 1250, 1300):
    CNS += """[Statedef %d]
type = S
movetype = A
physics = N
anim = %d
ctrl = 0
[State %d, hit]
type = HitDef
trigger1 = time = 2
damage = 30
attr = S, NA
[State %d, back]
type = ChangeState
trigger1 = AnimTime = 0
value = 1210
""" % (n, n, n, n)
AIR = "".join("[Begin Action %d]\nClsn1: 1\n Clsn1[0] = 0,-80,40,-20\n0,0, 0,0, 5\n0,0, 0,0, 10\n" % n
              for n in (0, 1220, 1230, 1240, 1250, 1300))
d = tempfile.mkdtemp()
for n, t in {"c.def": DEF, "c.cmd": CMD, "c.cns": CNS, "c.air": AIR}.items():
    open(os.path.join(d, n), "w").write(t)
sc = S.scan_character(os.path.join(d, "c.def"))
by = {m["state"]: m for m in sc["moves"]}
fly = [by.get(n) for n in (1220, 1230, 1240, 1250)]
check(all(fly), "the four moves read in state 1210 are found: %s" % sorted(by))
check(all(m and m.get("hub") == 1210 for m in fly), "... read only in 1210: hub = 1210 (an idle state of its own, "
      "entered from 40 and 1211 without an input)")
check(all(m and m["co"] == 0 for m in fly), "... and usable from there, not only as a cancel after a hit")
check(by.get(1300) and by[1300]["co"] == 1 and by[1300].get("hub") is None, "a move read only from an attack (1220) "
      "is still a cancel")
r = by.get(1250)
check(r and S.steps_str(r["steps"]) == "128c33", "`~30x` (hold x, let go): x held 33 frames, then released: %s"
      % (r and S.steps_str(r["steps"])))
check(S.steps_str(S.command_steps("~D, F, a")) == "2d,8d,16b", "`~D, F, a` (a release-free motion) is unchanged")
check(S.steps_str(S.command_steps("~a")) == "16b", "`~a` (let go of a, no hold time) stays a press")

# not a hub: an attack state that reads follow-ups (a rekka's second hit), even when moves come back to it
CNS2 = CNS.replace("[Statedef 1210]\ntype = S\nmovetype = I", "[Statedef 1210]\ntype = S\nmovetype = A")
open(os.path.join(d, "c.cns"), "w").write(CNS2)
sc2 = S.scan_character(os.path.join(d, "c.def"))
by2 = {m["state"]: m for m in sc2["moves"]}
check(by2.get(1230) and by2[1230].get("hub") is None and by2[1230]["co"] == 1,
      "1210 an attack (movetype = A): no hub, the moves read there stay cancels")

print()
print("%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
