"""Tag teams, as found by running real Ikemen GO 1.0 matches (v3.23).
Run: python tests/test_team_real.py

Found by playing 2v2 and 3v3 tag matches and Simul matches in Ikemen GO 1.0 (Linux build, under a virtual screen),
logging every player every frame:
 * nobody left on the field: the partner jumping in after a KO was hit on its first frame (a long super still running),
   never became the team leader, was sent back out by tag.zss, and its side stayed empty until the time ran out;
 * tag cancels at full life made most of the switching (what they gained was too small to tell from chance);
 * tag cancels in the air, and some in a super's hit pause, were refused by tag.zss after the meter was spent;
 * characters with a tag system of their own (087-B's Tag Team template, used by the VSD DC characters) had their
   tag-out and assist calls scanned as "evades", so in Simul matches the AI tagged out at random.
"""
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


print("== adaptive_ai_tag.zss: no empty field ==")
z = open(os.path.join(sim.ROOT, "data", "adaptive_ai_tag.zss"), encoding="utf-8").read()
blk = z[z.index("Nobody left on the field"):]
check("[StateDef -2]" in blk and "player(teamLeader),alive = 0" in blk and "tagIn{leader: playerNo}" in blk,
      "a partner fighting while its leader is KO'd takes over as the leader")
check("const(StateTagLeavingScreen)" in blk and "selfState{value: const(StateStand)" in blk,
      "and is not walked off the screen again")
check("time >= 90" in blk and "tagIn{stateno: const(StateTagJumpingIn)}" in blk,
      "nobody came in 1.5 s after the KO: the first partner still waiting jumps in")
check(z.count("pos y >= 0") >= 2, "tag / hyper cancels only on the ground (tag.zss refuses a switch in the air)")
pay = z[z.index("map(aai_zcost) > 0"):]
check("powerAdd{value: -1000}" not in z and "powerAdd{value: -500}" not in z
      and "standby || stateNo = const(StateTagLeavingScreen)" in pay and "powerAdd{value: -map(aai_zcost)}" in pay,
      "and their meter is taken only once the switch has happened (tag.zss turned some down after the meter was gone)")

print("== tag cancels only on the ground (brain) ==")
Lb = sim.make_lua()
CFGb = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
def cancel_bits(stype, y):
    b = Lb.eval("new_brain")(CFGb + "\n[Tag]\nexplore = 0", 3, "")
    b.match_start(b, "foe")
    Lb.eval("function(b) b.round_t0 = -100000 b.p.tg_cancel_t, b.p.tg_cancel_tn = 0.3, 5 end")(b)
    me = {"stateNo": 1101, "stateType": stype, "moveType": "A", "ctrl": False, "time": 0, "life": 500, "lifeMax": 1000,
          "power": 1500, "powerMax": 3000, "facing": 1, "moveHit": 1, "moveGuarded": 0, "moveContact": 1, "inGuardDist": True,
          "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "MA", "posX": 300, "posY": y, "vars": {},
          "autoguard": False, "pn": 2}
    op = dict(me, moveType="H", stateType="S", pn=1, posY=0, life=1000)
    tm = {"mates": [{"pn": 4, "life": 1000, "lifeMax": 1000, "standby": True, "alive": True}], "waiting": 1, "life": 1500,
          "opp_life": 1000, "ko": 0, "opp_ko": 0, "order": [2, 4], "self_standby": False}
    out = []
    for i in range(6):
        o = Lb.table_from({"t": 1000 + i, "roundState": 2, "dist": 40, "disty": 0, "me": me, "opp": op, "team": tm}, recursive=True)
        out.append(int(b.tick(b, o)[0]))
    return any(x & 131072 for x in out)
check(cancel_bits("S", 0), "an attack that hits on the ground, hurt, half a bar: tag cancel")
check(not cancel_bits("S", -111), "the same while rising off the ground (a stand-type jumping special, as Superman's 1101): none")

print("== a character's own tag system (scan) ==")
TEAM = """
[Statedef 100510]
type = S
movetype = I
anim = 0
ctrl = 0
[State 100510, 1]
type = ChangeState
trigger1 = AnimTime = 0
value = 100511
[Statedef 100511]
type = S
movetype = I
anim = 0
ctrl = 0
[State 100511, 1]
type = ChangeState
trigger1 = Time >= 40
value = 100512
[Statedef 100512]
type = A
movetype = I
anim = 0
ctrl = 0
[State 100512, 1]
type = ChangeState
trigger1 = Partner,StateNo = StateNo
value = 52
[Statedef 100700]
type = S
movetype = I
anim = 0
ctrl = 0
[State 100700, 1]
type = ChangeState
trigger1 = AnimTime = 0
value = 0
ctrl = 1
"""
CMD = """[State -1, Tag]
type = ChangeState
value = 100510
triggerall = NumPartner
triggerall = command = "c" && command = "z"
triggerall = var(33) = 1
triggerall = Partner,StateNo = 100512
trigger1 = ctrl
[State -1, Assist]
type = ChangeState
value = 100700
triggerall = NumPartner
triggerall = command = "y" && command = "b"
triggerall = var(33) = 1
triggerall = Partner,StateNo = 100512
trigger1 = ctrl
"""
d = tempfile.mkdtemp()
h = os.path.join(d, "c")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), h)
open(os.path.join(h, "mini.st"), "a", encoding="utf-8").write(TEAM)
c = open(os.path.join(h, "mini.cmd"), encoding="utf-8").read().replace("[Statedef -1]", "[Statedef -1]\n" + CMD, 1)
c = '[Command]\nname = "c"\ncommand = c\ntime = 1\n\n[Command]\nname = "z"\ncommand = z\ntime = 1\n\n' + c
open(os.path.join(h, "mini.cmd"), "w", encoding="utf-8").write(c)
sc = S.scan_character(os.path.join(h, "mini.def"))
mv = {m["state"]: m for m in sc["moves"]}
check(mv.get(100510, {}).get("cat") == "partner" and mv[100510].get("ptr") == "tag",
      "the tag-out move is a team move that takes this character out (%s / %s)" % (mv.get(100510, {}).get("cat"), mv.get(100510, {}).get("ptr")))
check(mv.get(100700, {}).get("cat") == "partner" and mv[100700].get("ptr") == "assist",
      "the assist call is one that comes back (%s / %s)" % (mv.get(100700, {}).get("cat"), mv.get(100700, {}).get("ptr")))
check(not any(m["cat"] == "evade" for m in sc["moves"]), "neither is taken for an evade any more")
out = tempfile.mkdtemp()
S.write_scan(sc, os.path.join(out, "team.scan"))

print("== ... and the brain ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
SCAN = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(os.path.join(out, "team.scan"))[0]
C_, Z_ = 64, 512


def brain(extra=""):
    b = L.eval("new_brain")(CFG + "\n[Tag]\nexplore = 0\n" + extra, 5, "")
    b.set_scan(b, SCAN)
    b.match_start(b, "foe")
    L.eval("function(b) b.round_t0 = -100000 end")(b)
    return b


def view(life=1000, state=0, mt="I", ctrl=True, v33=1, pn=1):
    return {"stateNo": state, "stateType": "S", "moveType": mt, "ctrl": ctrl, "time": 0, "life": life, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": 0, "moveGuarded": 0, "moveContact": 0,
            "inGuardDist": False, "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "MA", "posX": 300,
            "vars": {"var33": v33}, "autoguard": False, "pn": pn}


def simul(me_life=200, mate_life=1000):
    # Simul: the partner is not on Ikemen's tag bench (standby false) - it waits in its own state off screen
    return {"mates": [{"pn": 3, "life": mate_life, "lifeMax": 1000, "standby": False, "alive": True}], "waiting": 0,
            "life": me_life + mate_life, "opp_life": 1000, "ko": 0, "opp_ko": 0, "order": [1, 3], "self_standby": False,
            "out": 2}


def run(b, t0, me, tm, frames=40):
    bits = []
    for i in range(frames):
        o = L.table_from({"t": t0 + i, "roundState": 2, "dist": 150, "disty": 0, "me": me,
                          "opp": view(pn=2), "team": tm}, recursive=True)
        bits.append(int(b.tick(b, o)[0]))
    return bits


b = brain()
check(L.eval("function(b) return b.pt_tag and b.pt_tag.id or 'none' end")(b) != "none", "the brain knows the character's tag move")
check(L.eval("function(b) for _, a in ipairs(b.actions) do if a.cat == 'partner' then return false end end return true end")(b),
      "and never picks it (or the assist) as an ordinary move")
bits = run(b, 1000, view(life=200), simul())
tagged = any(x & C_ and x & Z_ for x in bits)
check(tagged and not any(x & (32768 | 65536) for x in bits),
      "Simul, low on life, a fresh partner: it calls the partner in with its own tag move (c+z), not Ikemen's w / d")
run(b, 1040, view(life=200, state=100510, ctrl=False), simul(), frames=3)
check(L.eval("function(b) return b.tag_ok.low or 0 end")(b) >= 1, "entering the tag state counts as a switch that happened")
b = brain()
bits = run(b, 1000, view(life=900), simul())
check(not any(x & C_ and x & Z_ for x in bits), "healthy: no tag")
b = brain()
bits = run(b, 1000, view(life=200, v33=0), simul())
check(not any(x & C_ and x & Z_ for x in bits), "its tag system switched off (var(33) = 0, as in Ikemen's own tag mode): no tag")
b = brain("[Tag]\nmode = off")
bits = run(b, 1000, view(life=200), simul())
check(not any(x & C_ and x & Z_ for x in bits), "Tag.mode = off: no tag")

print("== tools/simulate.py team matches (v3.23.1) ==")
import simulate
from types import SimpleNamespace
for mode, num in (("simul", "1"), ("turns", "2"), ("tag", "3")):
    a = SimpleNamespace(ai=8, rounds=2, stage="", time=0, tmode=mode, fast=True, speed=None, nosound=True, windowed=True)
    cmd = simulate.build_cmd(a, "ikemen", "kfm", "kfm", ("kfm", "kfm"))
    check(cmd[cmd.index("-tmode1") + 1] == num and cmd[cmd.index("-tmode2") + 1] == num,
          "--tmode %s passes -tmode1/-tmode2 %s (Ikemen reads a number; the name hung the match)" % (mode, num))

print("== built-in AI attacks are only counted while its AI level is on (v3.23.1) ==")
b = brain()
cnt = L.eval("""function(b, ailv)
  b.native_n = 0
  local me1 = { stateNo = 0, stateType = "S", moveType = "I", ctrl = true, time = 0, life = 1000, lifeMax = 1000, power = 0,
    powerMax = 3000, facing = 1, moveHit = 0, moveGuarded = 0, moveContact = 0, inGuardDist = false, backEdge = 200,
    frontEdge = 200, canRecover = false, guardflag = "", posX = 0, vars = {}, autoguard = false, pn = 1, ailv = ailv }
  local op = { stateNo = 0, stateType = "S", moveType = "I", ctrl = true, time = 0, life = 1000, lifeMax = 1000, power = 0,
    powerMax = 3000, facing = -1, moveHit = 0, moveGuarded = 0, moveContact = 0, inGuardDist = false, backEdge = 200,
    frontEdge = 200, canRecover = false, guardflag = "", posX = 200, vars = {}, autoguard = false, pn = 2 }
  for i = 1, 200 do
    local me = {} for k, v in pairs(me1) do me[k] = v end
    if i % 50 == 25 then me.stateNo, me.moveType, me.ctrl = 200, "A", false end
    b.exec = nil b.last_begin_t = nil
    pcall(b.tick, b, { t = 5000 + i, roundState = 2, dist = 200, disty = 0, me = me, opp = op })
  end
  return b.native_n end""")
check(cnt(b, 0) == 0, "AI level 0 (switched off by the mod): a buffered button is not the built-in AI")
check(cnt(b, 8) >= 2, "AI level on (keep / flag): still counted")

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
