"""Hit-flag variables and binding attacks (v4.2.3): Otika's characters (Accelerator, Kamijo Toma, Kumagawa Misogi).
Run: python tests/test_otika.py

mondoeggo (Discord): not as aggressive as expected. Their combos are written as
`trigger2 = stateno = 1000 && var(1)` in -1, where var(1) is a "cancel flag" each attack sets on contact
(`type = VarSet, trigger1 = MoveContact, var(1) = 1`). The scanner did not know var(1) means "the move hit", so it
found 0 cancel routes for Accelerator and 5 for the others: the AI never combo'd. And an ordinary hit that binds an
airborne opponent afterwards (TargetBind / TargetState after `attr = S, NA`) made the move a throw, used only from
throw range: Kumagawa's standing b, Kamijo's specials.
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
name = "b"
command = b
time = 1
[Command]
name = "qcf_a"
command = ~D, DF, F, a
[Command]
name = "qcf_b"
command = ~D, DF, F, b
[Statedef -1]
[State -1, special]
type = ChangeState
value = 1000
triggerall = command = "qcf_a"
trigger1 = ctrl
trigger2 = stateno = [200,299] && var(1)
[State -1, special b]
type = ChangeState
value = 1010
triggerall = command = "qcf_b"
trigger1 = ctrl
trigger2 = stateno = 200
trigger2 = var(1)
[State -1, a]
type = ChangeState
value = 200
triggerall = command = "a"
trigger1 = ctrl
[State -1, b]
type = ChangeState
value = 210
triggerall = command = "b"
trigger1 = ctrl
trigger2 = stateno = 200 && var(1)
"""
CNS = "[Data]\nlife = 1000\n"
for n, extra in ((200, ""), (210, "[State 210, bind]\ntype = TargetBind\ntrigger1 = numtarget\npos = 30, -40\n"),
                 (1000, ""), (1010, ""), (800, "")):
    attr = "S, NT" if n == 800 else "S, NA"
    gf = "" if n == 800 else "guardflag = MA\n"
    CNS += """[Statedef %d]
type = S
movetype = A
anim = %d
ctrl = 0
[State %d, flag]
type = VarSet
trigger1 = MoveContact
var(1) = 1
[State %d, hit]
type = HitDef
trigger1 = time = 2
attr = %s
damage = 40
%s%s""" % (n, n, n, n, attr, gf, "p2stateno = 820\np1stateno = 810\n" if n == 800 else "") + extra
CNS += "[Statedef -2]\n[State -2, reset]\ntype = VarSet\ntrigger1 = movetype != A\nvar(1) = 0\n"
CMD += """[State -1, throw]
type = ChangeState
value = 800
triggerall = command = "a"
triggerall = command = "b"
trigger1 = ctrl
"""
AIR = "".join("[Begin Action %d]\nClsn1: 1\n Clsn1[0] = 0,-80,40,-20\n0,0, 0,0, 5\n0,0, 0,0, 10\n" % n
              for n in (0, 200, 210, 800, 1000, 1010))
d = tempfile.mkdtemp()
for n, t in {"c.def": DEF, "c.cmd": CMD, "c.cns": CNS, "c.air": AIR}.items():
    open(os.path.join(d, n), "w").write(t)
sc = S.scan_character(os.path.join(d, "c.def"))
edges = {(a, b) for a, b, *_ in sc["edges"]} if sc.get("edges") else set()
check({(200, 1000), (200, 1010), (200, 210)} <= edges, "var(1) set on MoveContact in 5 attacks is a hit flag: "
      "`stateno = 200 && var(1)` (one line or two) is a cancel route: %s" % sorted(edges))
by = {m["state"]: m for m in sc["moves"]}
check(by.get(1000) and by[1000]["co"] == 0, "... the special still works from neutral (trigger1 = ctrl)")
check(by.get(210) and by[210]["cat"] == "normal", "a normal that binds its target after an ordinary hit (S, NA) "
      "is no throw: %s" % (by.get(210) or {}).get("cat"))
check(by.get(800) and by[800]["cat"] == "throw", "a real throw (S, NT, p2stateno, no guardflag) still is")

S.CONTACT_VARS.clear()
S.CONTACT_VARS.add(1)
check(S.contact_in("stateno = 1000 && var(1)") and S.contact_in("var(1) = 1") and S.contact_in("var(1) != 0"),
      "the flag read as a flag counts as contact")
check(not S.contact_in("var(1) = 1100") and not S.contact_in("!var(1)") and not S.contact_in("var(1) = 0")
      and not S.contact_in("var(1) > 2"), "... compared with something else, or negated, it does not")
secs = [S.sections(CNS.replace("var(1) = 1\n", "var(1) = 1100\n"))]
check(S.contact_vars(secs) == set(), "a variable set to move numbers on contact (gcomkt's queued move) is no flag")
S.CONTACT_VARS.clear()

# v4.2.4 (MP: no moves found for Takanashi Hoshino, one for Alt Eisen)
check(S.state_value("(var(11):=0)+1400") == 1400, "Hoshino's `value = (var(11):=0)+1400` is state 1400")
check(S.state_value("1400+(var(11):=0)") == 1400, "... written the other way round too")
ALT = [("state -2, command input", [("type", "null"), ("triggerall", "var(17) = 0"),
        ("trigger1", 'command = "fwd_c"'), ("trigger1", "var(17) := 8017"),
        ("trigger2", 'command = "dwn_b"'), ("trigger2", "stateType != A"), ("trigger2", "var(17) := 5012"),
        ("trigger3", 'command = "b"'), ("trigger3", "var(17) := 5023"),
        ("trigger4", 'command = "FF"'), ("trigger4", "var(17) := 5001"),
        ("trigger5", 'command = "fwd_z"'), ("trigger5", "var(17) := 5019")])]
cv = S.command_vars([ALT])
check(set(cv) == {17} and (5012, "dwn_b") in cv[17], "Alt Eisen's own input buffer: var(17) := 5012 when dwn_b is "
      "pressed: %s" % cv)
m1 = [("statedef -1", []), ("state -1, stake", [("type", "ChangeState"), ("value", "1500"),
       ("triggerall", "var(17) % 1000 = 12"), ("trigger1", "ctrl")]),
      ("state -1, dash", [("type", "ChangeState"), ("value", "100"),
       ("triggerall", "(var(17) % 1000 = 1) || (var(17) % 1000 = 19)"), ("trigger1", "ctrl")])]
rw = S.apply_command_vars(m1, cv)
check('command = "dwn_b"' in dict(rw[1][1])["triggerall"], "`var(17) %% 1000 = 12` reads as `command = \"dwn_b\"`: %s"
      % dict(rw[1][1])["triggerall"])
check('command = "FF"' in dict(rw[2][1])["triggerall"] and 'command = "fwd_z"' in dict(rw[2][1])["triggerall"],
      "... and `(var(17) %% 1000 = 1) || (... = 19)` as FF or fwd_z".replace("%%", "%"))
check(dict(rw[1][1])["value"] == "1500", "values are left alone")
g = S.parse_state_minus1(rw)
check(any(x.get("to") == 1500 and "dwn_b" in [c.lower() for c in x.get("cmds", ())] for x in g),
      "the move is found with its command: %s" % [(x.get("to"), x.get("cmds")) for x in g])

print()
print("%d / %d checks passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
