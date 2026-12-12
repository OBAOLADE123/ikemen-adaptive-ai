"""Modes that read their own inputs (hub states), v3.22 / v3.22.1.
Run: python tests/test_hub.py

Report (Discord): Ms. Marvel (UltraRoboNinja & ZVitor) - once the AI entered Binary mode it did one or two attacks and
then stood there until the Binary meter ran out, even after being taught. Her Binary mode is state 3310: she flies there
without control, steered by the held directions, and x/y/z/a/b/c start her Binary attacks (3320-3332), which come back
to 3310. The scan found those attacks but listed them as ordinary standing normals; in 3310 the AI waited for control
that never came, and only the prompt answers threw a button now and then.
"""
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


# ------------------------------------------------------------ scanner: a mode state with its own inputs
print("== scan ==")
d = tempfile.mkdtemp()
hd = os.path.join(d, "binary")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), hd)
with open(os.path.join(hd, "mini.st"), "a", encoding="utf-8") as f:
    f.write("""
[Statedef 3300]
type = S
movetype = A
anim = 0
[State 3300, go]
type = ChangeState
trigger1 = animtime = 0
value = 3310

[Statedef 3310]
type = A
movetype = I
physics = N
ctrl = 0
anim = 0
[State 3310, fly]
type = VelSet
trigger1 = command = "holdfwd"
x = 6
[State 3310, x]
type = ChangeState
trigger1 = command = "x"
value = 3320
[State 3310, y]
type = ChangeState
trigger1 = command = "y"
value = 3321
[State 3310, a]
type = ChangeState
trigger1 = command = "a"
value = 3330

[Statedef 3320]
type = A
movetype = A
anim = 200
[State 3320, hit]
type = HitDef
trigger1 = time = 2
damage = 40
[State 3320, cancel]
type = ChangeState
trigger1 = movehit && command = "y"
value = 3321
[State 3320, back]
type = ChangeState
trigger1 = animtime = 0
value = 3310

[Statedef 3321]
type = A
movetype = A
anim = 200
[State 3321, hit]
type = HitDef
trigger1 = time = 2
damage = 60
[State 3321, back]
type = ChangeState
trigger1 = animtime = 0
value = 3310

[Statedef 3330]
type = A
movetype = A
anim = 200
[State 3330, hit]
type = HitDef
trigger1 = time = 2
damage = 45
[State 3330, back]
type = ChangeState
trigger1 = animtime = 0
value = 3310
""")
cmd = open(os.path.join(hd, "mini.cmd"), encoding="utf-8").read()
cmd = cmd.replace("[Statedef -1]", "[Statedef -1]\n[State -1, binary]\ntype = ChangeState\nvalue = 3300\n"
                  "triggerall = command = \"QCFx2_x\" && power >= 1000\ntrigger1 = ctrl\n", 1)
open(os.path.join(hd, "mini.cmd"), "w", encoding="utf-8").write(cmd)
sc = S.scan_character(os.path.join(hd, "mini.def"))
bys = {m["state"]: m for m in sc["moves"]}
check(all(bys.get(s, {}).get("hub") == 3310 for s in (3320, 3321, 3330)),
      "the attacks read in the flying state are found and marked as usable only there (%s)" % {s: bys.get(s, {}).get("hub") for s in (3320, 3321, 3330)})
check(bys.get(200) and bys[200].get("hub") is None, "the ordinary x (state 200) stays an ordinary move")
check(3300 in bys and bys[3300].get("hub") is None, "the move that starts the mode is an ordinary move")
out = os.path.join(d, "out")
S.write_scan(sc, os.path.join(out, "binary.scan"))
txt = open(os.path.join(out, "binary.scan"), encoding="utf-8").read()
check(re.search(r"^s \S+ state=3320 .*hub=3310", txt, re.M) is not None, "the scan file carries hub=3310")
check("sv=%d" % S.SCAN_VERSION in txt and S.SCAN_VERSION >= 7, "scan version 7: older scans show 'old scan: rescan' in the GUI")



def mini_with(st_text):
    d2 = tempfile.mkdtemp()
    h2 = os.path.join(d2, "c")
    shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), h2)
    with open(os.path.join(h2, "mini.st"), "a", encoding="utf-8") as f:
        f.write(st_text)
    return {m["state"]: m for m in S.scan_character(os.path.join(h2, "mini.def"))["moves"]}


def st(no, mtype, lines):
    return "\n[Statedef %d]\ntype = A\nmovetype = %s\nanim = 200\nctrl = 0\n%s\n" % (no, mtype, lines)


def cs(no, to, trig):
    return "[State %d, c]\ntype = ChangeState\ntrigger1 = %s\nvalue = %d\n" % (no, trig, to)


def hit(no):
    return "[State %d, h]\ntype = HitDef\ntrigger1 = time = 2\ndamage = 50\n" % no


# a smaller mode: two buttons, both moves come back to it
two = (st(4000, "A", cs(4000, 4010, "animtime = 0")) + st(4010, "I", cs(4010, 4020, 'command = "x"') + cs(4010, 4021, 'command = "y"'))
       + st(4020, "A", hit(4020) + cs(4020, 4010, "animtime = 0")) + st(4021, "A", hit(4021) + cs(4021, 4010, "animtime = 0")))
two_cmd = "[State -1, m]\ntype = ChangeState\nvalue = 4000\ntriggerall = command = \"QCFx2_x\"\ntrigger1 = ctrl\n"
d3 = tempfile.mkdtemp()
h3 = os.path.join(d3, "c")
shutil.copytree(os.path.join(HERE, "fixtures", "minichar"), h3)
open(os.path.join(h3, "mini.st"), "a", encoding="utf-8").write(two)
c3 = open(os.path.join(h3, "mini.cmd"), encoding="utf-8").read().replace("[Statedef -1]", "[Statedef -1]\n" + two_cmd, 1)
open(os.path.join(h3, "mini.cmd"), "w", encoding="utf-8").write(c3)
b3s = {m["state"]: m for m in S.scan_character(os.path.join(h3, "mini.def"))["moves"]}
check(b3s.get(4020, {}).get("hub") == 4010 and b3s.get(4021, {}).get("hub") == 4010,
      "a smaller mode with only two buttons is found too, when both moves come back to it (%s)" % {k: b3s.get(k, {}).get("hub") for k in (4020, 4021)})
# a rekka: the follow-up state reads two inputs, but its follow-ups never come back to it -> not a mode
rek = (st(4100, "A", hit(4100) + cs(4100, 4110, "animtime = 0")) + st(4150, "A", hit(4150) + cs(4150, 4110, "animtime = 0"))
       + st(4110, "A", cs(4110, 4120, 'command = "x"') + cs(4110, 4121, 'command = "y"') + cs(4110, 0, "animtime = 0"))
       + st(4120, "A", hit(4120) + cs(4120, 0, "animtime = 0")) + st(4121, "A", hit(4121) + cs(4121, 0, "animtime = 0")))
rs_ = mini_with(rek)
check(all(m.get("hub") is None for m in rs_.values()), "a rekka's follow-up state is not taken for a mode")

# ------------------------------------------------------------ brain
print("== brain ==")
L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
SCAN = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(os.path.join(out, "binary.scan"))[0]
BIT = {"U": 1, "D": 2, "B": 4, "F": 8, "x": 16 * 8, "y": 16 * 16, "a": 16}
BITS = L.eval("function() local U = require('external.adaptive_ai.util') return U.BIT end")()
BX, BY, BA = BITS["x"], BITS["y"], BITS["a"]
BF, BU, BD = BITS["F"], BITS["U"], BITS["D"]


def brain(seed=1):
    b = L.eval("new_brain")(CFG, seed, "")
    b.set_scan(b, SCAN)
    b.match_start(b, "foe")
    return b


def view(state=0, stype="S", mtype="I", ctrl=True, hit=0, life=1000):
    return {"stateNo": state, "stateType": stype, "moveType": mtype, "ctrl": ctrl, "time": 0, "life": life, "lifeMax": 1000,
            "power": 0, "powerMax": 3000, "facing": 1, "moveHit": hit, "moveGuarded": 0, "moveContact": hit,
            "inGuardDist": False, "backEdge": 200, "frontEdge": 200, "canRecover": False, "guardflag": "", "posX": 300,
            "vars": {}, "autoguard": False}


def run(b, frames, me_fn, dist=50, disty=10, t0=0):
    outs = []
    for i in range(frames):
        o = L.table_from({"t": t0 + i, "roundState": 2, "dist": dist, "disty": disty, "me": me_fn(i), "opp": view()},
                         recursive=True)
        r = b.tick(b, o)
        outs.append(int(r[0] if isinstance(r, tuple) else r or 0))
    return outs


b = brain()
outs = run(b, 300, lambda i: view(3310, "A", "I", False), dist=50)
presses = sum(1 for v in outs if v & (BX | BY | BA))
check(presses >= 60, "in the flying state without control the AI keeps attacking in reach (buttons on %d of 300 frames)" % presses)
kinds = set(v & (BX | BY | BA) for v in outs if v & (BX | BY | BA))
check(len(kinds) >= 2, "with more than one of its flying attacks (%d kinds)" % len(kinds))
far = run(brain(2), 120, lambda i: view(3310, "A", "I", False), dist=220, disty=10)
check(sum(1 for v in far if v & BF) >= 100 and not any(v & (BX | BY | BA) for v in far), "far away it flies toward the opponent (forward held %d of 120 frames)" % sum(1 for v in far if v & BF))
up = run(brain(3), 60, lambda i: view(3310, "A", "I", False), dist=220, disty=-60)
dn = run(brain(3), 60, lambda i: view(3310, "A", "I", False), dist=220, disty=90)
check(sum(1 for v in up if v & BU) >= 40 and sum(1 for v in dn if v & BD) >= 40,
      "and up / down to reach an opponent above or below")
ids = L.eval("""function(b) local t = {} for _, a in ipairs(b.actions) do if a.hub then t[#t+1] = a.id end end
  table.sort(t) return table.concat(t, ',') end""")(b)
check(ids.count(",") == 2, "the three flying attacks are their own actions, not merged with x / y / a on the ground (%s)" % ids)
used = L.eval("""function(b) local n = 0 for i, id in ipairs(b.hist) do local a = b.byid[id] if a and a.hub then n = n + 1 end end
  return n end""")
b2 = brain(4)
run(b2, 600, lambda i: view(0, "S", "I", True), dist=50)
check(used(b2) == 0, "on the ground with control the flying attacks are never chosen")
b3 = brain(5)
o3 = run(b3, 300, lambda i: view(3310, "A", "I", False), dist=500, disty=10)
pr = L.eval("function(b) return b.pr_try and 1 or 0 end")(b3)
check(pr == 0, "no prompt answers in the flying state (it is not a stuck prompt)")
can = L.eval("""function(b, o)
  b.exec = nil b.next_t = 0
  local k = b:context(o)
  local a = b:choose(o, k, 'cancel')
  return a and a.id or ''
end""")
o = L.table_from({"t": 1000, "roundState": 2, "dist": 40, "disty": 10, "me": view(3320, "A", "A", False, hit=1), "opp": view(mtype="H")},
                 recursive=True)
picks = set(can(brain(s), o) for s in range(6, 30))
check(any("3321" in p or p.endswith("_y") for p in picks if p) and not any("3330" in p for p in picks),
      "after a flying x hits, it cancels into the flying y the move allows, not into others (%s)" % sorted(picks))


print("== taught in the mode ==")
# the player shows it the flying a (3330) again and again in practice; then the AI flies
bt = brain(40)
bt.observer = True
t = 0
for rep in range(45):
    for (stn, mt, n, h) in ((3310, "I", 12, 0), (3330, "A", 6, 0), (3330, "A", 8, 1), (3310, "I", 10, 0)):
        for _ in range(n):
            t += 1
            bt.tick_observer(bt, L.table_from({"t": t, "roundState": 2, "dist": 50, "disty": 10,
                                               "me": view(stn, "A", mt, False, hit=h), "opp": view(mtype="H" if h else "I")}, recursive=True))
taught = L.eval("""function(b) local n = 0 for _, c in ipairs(b.p._ts.list) do local a = b.byid[c.id] if a and a.hub == 3310 then n = n + (c.n or 1) end end
  return math.max(n, b.p._ts.total or 0), #b.p._ts.list end""")(bt)
taught = taught[0]
check(taught >= 30, "what the player does in the mode is kept as taught examples (%d)" % taught)
bt.observer = False
L.execute("""HUBPICK = {} local B = require('external.adaptive_ai.brain') local f = B.begin
  B.begin = function(self, a, ...) if a and a.hub then HUBPICK[a.id] = (HUBPICK[a.id] or 0) + 1 end return f(self, a, ...) end""")
run(bt, 600, lambda i: view(3310, "A", "I", False), dist=50, t0=t + 10)
cnt = L.eval("""function() local a, o = 0, 0 for id, n in pairs(HUBPICK) do if id:find("_a") then a = a + n else o = o + n end end
  return a, o end""")()
check(cnt[0] > cnt[1] / 2, "and the AI then uses the taught flying attack more than its share of the three, anti-spam rules still applying (a %d times, the other two %d together)" % tuple(cnt))

print("== a small mode whose attacks keep missing ==")
sc3 = S.scan_character(os.path.join(h3, "mini.def"))
S.write_scan(sc3, os.path.join(out, "two.scan"))
SCAN2 = L.eval("function(p) return require('external.adaptive_ai.scan').load(p) end")(os.path.join(out, "two.scan"))[0]
b6 = L.eval("new_brain")(CFG, 7, "")
b6.set_scan(b6, SCAN2)
b6.match_start(b6, "foe")
o6 = run(b6, 600, lambda i: view(4010, "A", "I", False), dist=50)
press = [i for i, v in enumerate(o6) if v & (BX | BY)]
gap = max(b - a for a, b in zip(press, press[1:])) if len(press) > 1 else 600
check(len(press) >= 60 and gap <= 40,
      "with two attacks that miss, the anti-spam rules never leave it hovering in the mode (%d frames with a button, longest pause %d)" % (len(press), gap))

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
