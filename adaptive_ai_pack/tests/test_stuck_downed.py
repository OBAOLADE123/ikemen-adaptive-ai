"""v3.25.4: a character stuck out of the fight, and attacks on a downed opponent.
Run: python tests/test_stuck_downed.py

* Game.com Chameleon (Adamlexus; from the Discord): his Babality and Friendship end in his win pose (state 180:
  untouchable, no control until the round is over) whether they killed or not. Against an opponent that lived, the
  round stood still ("stuck aura farming"). Reproduced in Ikemen GO 1.0 with a Babality that misses: 150+ frames in 180
  mid-round. adaptive_ai.zss now lets an AI-controlled character out of its win pose after 1 s while the fight goes on
  (and out of any one state after Prompts.stuck_release seconds without control), and the brain never uses that move
  again.
* Attacks on a lying opponent: MUGEN / Ikemen only let attacks with hitflag D hit it, but the AI even had a bonus for
  attacking then. 12 % of attacks (kfm vs kfm720, 6 matches) started against a lying opponent; now about 5 %.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim
import aai_scan

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()


def view(st=0, stype="S", mt="I", ctrl=None, pn=1, x=300, life=1000):
    return {"stateNo": st, "stateType": stype, "moveType": mt, "ctrl": (mt == "I") if ctrl is None else ctrl, "time": 0,
            "life": life, "lifeMax": 1000, "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0,
            "moveContact": 0, "inGuardDist": False, "backEdge": 200, "frontEdge": 200, "canRecover": False,
            "guardflag": "MA", "posX": x, "posY": 0, "vars": {}, "autoguard": False, "pn": pn, "redLife": None,
            "dizzy": False}


def obs(t, me, op, d=60):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op}, recursive=True)


b = L.eval("new_brain")(CFG, 3, "")
b.match_start(b, "foe")
po = L.eval("""function(b, cat, dn, dnh, proj, st, stype)
  local a = { id = 'mv', cat = cat }
  b.p.macros['mv'] = { dn = dn, dnh = dnh, proj = proj }
  return b:passes_over(a, { stateNo = st, stateType = stype }) end""")
check(not po(b, "normal", None, None, None, 0, "S"), "an ordinary attack against a standing opponent: fine")
check(po(b, "normal", None, None, None, 5110, "L"), "... against a lying one (5110): passes over it - not chosen")
check(not po(b, "normal", None, None, None, 5120, "L"), "... against one getting up (5120): fine (it can meet it as it stands)")
check(not po(b, "special", 1, None, None, 5110, "L"), "an attack with hitflag D (scan dn=1) against a lying one: fine")
check(not po(b, "normal", None, 2, None, 5110, "L"), "one seen hitting a lying opponent: fine")
check(not po(b, "special", None, None, 1, 5110, "L"), "a projectile: fine")
check(not po(b, "move", None, None, None, 5110, "L"), "walking / dashing in: fine")
vsrc = open(os.path.join(sim.ROOT, "external", "adaptive_ai", "brain.lua"), encoding="utf-8").read()
check("if self:passes_over(a, o.opp) then return false end" in vsrc and "self:passes_over(e.a, self.op_down)" in vsrc,
      "used when choosing, and to drop a motion still being entered when the opponent lands")
print("== stuck in the win pose ==")
stuck = L.eval("""function(b, st, ctrl)
  b.last_begun, b.last_begun_t = b.byid['sc_x'], 500
  b.stuck_seen = nil
  b:tick(_G._obs_mk(510, st, ctrl))
  return (b.p.macros['sc_x'] or {}).trap or 0 end""")
L.execute("""function _obs_mk(t, st, ctrl)
  local me = { stateNo = st, stateType = 'S', moveType = 'I', ctrl = ctrl, time = 0, life = 1000, lifeMax = 1000, power = 0,
    powerMax = 3000, facing = 1, moveHit = 0, moveGuarded = 0, moveContact = 0, inGuardDist = false, backEdge = 200,
    frontEdge = 200, canRecover = false, guardflag = 'MA', posX = 300, posY = 0, vars = {}, autoguard = false, pn = 1,
    dizzy = false }
  local op = {} for k, v in pairs(me) do op[k] = v end op.pn = 2 op.posX = 360 op.ctrl = true op.stateNo = 0
  return { t = t, roundState = 2, dist = 60, disty = 0, me = me, opp = op }
end""")
b2 = L.eval("new_brain")(CFG, 3, "")
b2.match_start(b2, "foe")
L.execute("""function _mk(b) b.byid['sc_x'] = { id = 'sc_x', cat = 'normal' } end""")
L.eval("_mk")(b2)
check(stuck(b2, 0, True) == 0, "standing normally after a move: nothing marked")
check(stuck(b2, 180, False) == 1, "in its win pose (180) without control mid-round right after a move: that move is a trap")
check(L.eval("function(b) return b:valid({ id = 'sc_x', cat = 'normal', stance = { S = true } }, { opp = { stateType = 'S', stateNo = 0 }, me = { power = 0 } }, {}, 'neutral') end")(b2) == False,
      "and never chosen again")
b3 = L.eval("new_brain")(CFG, 3, "")
b3.match_start(b3, "foe")
L.eval("_mk")(b3)
far = L.eval("""function(b) b.last_begun, b.last_begun_t = b.byid['sc_x'], 0 b.stuck_seen = nil
  b:tick(_G._obs_mk(2000, 181, false)) return (b.p.macros['sc_x'] or {}).trap or 0 end""")
check(far(b3) == 0, "a move from long before (over 5 s): not blamed")

print("== adaptive_ai.zss / engine ==")
z = open(os.path.join(sim.ROOT, "data", "adaptive_ai.zss"), encoding="utf-8").read()
check("stateNo >= 180 && stateNo <= 189 && time >= 60" in z and "selfState{value: 0; ctrl: 1}" in z,
      "the zss lets a character out of its win pose after 1 s mid-round")
check("map(aai_stk) > 0 && time >= map(aai_stk) * 60" in z and "!(stateNo >= 5000 && stateNo <= 5999)" in z,
      "and out of any one state after Prompts.stuck_release s (not hit states, not being hit)")
check("roundState = 2 && alive && ctrl = 0 && moveType != H" in z, "only mid-round, without control, not being hit")
import re as _re
code = ""
for fn in ("adaptive_ai.zss", "adaptive_ai_native.zss", "adaptive_ai_tag.zss"):
    for ln in open(os.path.join(sim.ROOT, "data", fn), encoding="utf-8"):
        code += ln.split("#", 1)[0]
check(not _re.search(r"mugenVersion|ikemenVersion|assertCommand", code, _re.I),
      "(v3.25.5) no version triggers in the pack's state files - Ikemen builds write them differently and a build "
      "that cannot read one refuses the file (DCvsSNK Type-R's nightly of 2025.11.21: no character could be selected)")
check("assertInput{flag: x; flag2: y; flag3: z}" in z and "assertInput{flag: a; flag2: b; flag3: c}" in z,
      "fall recovery presses the buttons instead, for every character")
from ikemen_stub import Env
e = Env()
e.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=100),
             dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=0, posX=600)])
e.G.RS = 2
e.step(5)
check(e.maps(1).get("aai_stk") == 20, "the engine publishes Prompts.stuck_release (20) for the zss: %s" % e.maps(1).get("aai_stk"))
# v4.0.1: cinematic supers and grabs (Slamgief's Final Atomic Buster, Morshu's supers; from the Discord)
check("&& enemyNear,alive && numTarget = 0 {" in z, "(v4.0.1) never while the character holds someone (a grab, a super)")
check("if stateOwner,id = id {\n\t\t\t\tif enemyNear,ctrl {" in z,
      "(v4.0.1) in its own state: only once the nearest opponent is in control (the fight waits on it)")
check("} else if stateOwner,ctrl {" in z, "(v4.0.1) in another player's state: only once that player is in control")
check("time >= 60 && enemyNear,alive && stateOwner,id = id {" in z, "(v4.0.1) the win-pose rule: own states only")
check("map(aai_rec) = 1 && canRecover && stateOwner,id = id" in z,
      "(v4.0.1) no fall recovery inside another player's state (the grab decides)")
check(z.count('mapSet{map: "aai_rls"; value: stateNo + 1}') == 3 and z.count("selfState{value: 0; ctrl: 1}") == 3,
      "(v4.0.1) every release is reported to the Lua (map aai_rls)")
e.G.MAPS[1]["aai_rls"] = 3008
e.step(2)
eng = e.L.eval("package.loaded['external.adaptive_ai.engine']")
rel = [eng.releases[i] for i in range(1, len(eng.releases) + 1)]
check(e.maps(1).get("aai_rls") == 0 and rel and "Hero let out of state 3007" in rel[-1],
      "(v4.0.1) the engine notes each release (console and status file) and clears the map: %s" % rel)
e2 = Env("[Prompts]\nstuck_release = 0\n")
e2.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=100),
              dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=0, posX=600)])
e2.G.RS = 2
e2.step(5)
check(e2.maps(1).get("aai_stk") == 0, "0 = off")

print("== scanner: hitflag D ==")
tmp = tempfile.mkdtemp()
d = os.path.join(tmp, "c")
os.makedirs(d)
open(os.path.join(d, "c.def"), "w").write("[Info]\nname=c\n[Files]\ncmd=c.cmd\ncns=c.cns\nst=c.cns\n")
open(os.path.join(d, "c.cmd"), "w").write(
    '[Command]\nname = "x"\ncommand = x\n[Command]\nname = "y"\ncommand = y\n[Statedef -1]\n'
    '[State -1, x]\ntype = ChangeState\nvalue = 200\ntrigger1 = command = "x" && ctrl\n'
    '[State -1, y]\ntype = ChangeState\nvalue = 240\ntrigger1 = command = "y" && ctrl\n')
body = ("[Statedef %d]\ntype = S\nmovetype = A\nanim = %d\n[State %d, h]\ntype = HitDef\ntrigger1 = !time\ndamage = 40\n"
        "hitflag = %s\n[State %d, e]\ntype = ChangeState\ntrigger1 = time > 20\nvalue = 0\nctrl = 1\n")
open(os.path.join(d, "c.cns"), "w").write("[Data]\nlife = 1000\n[Size]\nground.front = 16\n" +
                                          body % (200, 200, 200, "MAF", 200) + body % (240, 240, 240, "MAFD", 240))
sc = aai_scan.scan_character(os.path.join(d, "c.def"))
by = {m["state"]: m for m in sc["moves"]}
check(by.get(240, {}).get("dn") == 1 and not by.get(200, {}).get("dn"), "hitflag MAFD: dn=1; MAF: none")
out = os.path.join(tmp, "c.scan")
aai_scan.write_scan(sc, out)
check(" dn=1" in open(out).read() and "sv=%d" % aai_scan.SCAN_VERSION in open(out).read() and aai_scan.SCAN_VERSION >= 15,
      "written to the scan (scan version 15)")

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
