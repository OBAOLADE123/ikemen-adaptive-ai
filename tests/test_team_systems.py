"""Tag systems other than Ikemen GO's own (v3.25): VPFG's universal tag (VP_Tag.zss, built on PotS's Active Tag) and
add004 (a common1.cns for MUGEN / Ikemen GO; Simul teams) and, v3.25.1, the Uno Tag System (patched into the
characters by Uno Tag Team Patcher; Simul teams).
Run: python tests/test_team_systems.py

Reports (Discord): "test characters that use the add004 [...] tag system so that the tag patcher is optimized" and
"possibly account for VPFG's universal tag system". Found in real matches (Ikemen GO nightly + VPFG 3.0 / the MUGEN
add004 common1.cns next to the characters):
 * VPFG read the Adaptive AI's characters as its own CPU (their NoAILevel came too late in the frame), so its assist
   buttons did nothing; the pack's state files now go first in [Common] States.
 * VPFG charges its own tag gauge: no tag / hyper cancel pulse there; assists are forward + the tag button; a counter tag
   needs a bar and its gauge.
 * add004: the members not fighting stand by in states 190190-190199, and its system reads the buttons of the team's
   first player only (y + a + forward switches, y + a calls a striker) - the AI never switched before.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sim

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
F, A, Y, W, D, TC, HC = 8, 16, 256, 32768, 65536, 131072, 262144


def brain(extra="", seed=3):
    b = L.eval("new_brain")(CFG + "\n" + extra, seed, "")
    b.match_start(b, "foe")
    L.eval("function(b) b.round_t0 = -100000 end")(b)
    return b


def view(life=1000, mt="I", stype="S", state=0, pn=1, power=0, x=300, ctrl=None, hit=0):
    return {"stateNo": state, "stateType": stype, "moveType": mt, "ctrl": (mt == "I") if ctrl is None else ctrl, "time": 0,
            "life": life, "lifeMax": 1000, "power": power, "powerMax": 3000, "facing": 1, "moveHit": hit, "moveGuarded": 0,
            "moveContact": hit, "inGuardDist": mt == "A", "backEdge": 200, "frontEdge": 200, "canRecover": False,
            "guardflag": "MA", "posX": x, "posY": 0, "vars": {}, "autoguard": False, "pn": pn, "redLife": None,
            "dizzy": False}


def team(me_life=1000, mate_life=1000, me_pn=1, mate_pn=3, standby=True, **kw):
    ms = [{"pn": mate_pn, "life": mate_life, "lifeMax": 1000, "standby": standby, "benched": True, "alive": mate_life > 0}]
    t = {"mates": ms, "waiting": 1 if standby and mate_life > 0 else 0, "life": me_life + mate_life, "opp_life": 2000,
         "ko": 0, "opp_ko": 0, "order": sorted([me_pn, mate_pn]), "self_standby": False}
    t.update(kw)
    return t


def obs(t, me, op, tm, d=150):
    return L.table_from({"t": t, "roundState": 2, "dist": d, "disty": 0, "me": me, "opp": op, "team": tm}, recursive=True)


def run(b, t0, me, op, tm, frames=30, d=150):
    bits = []
    for f in range(frames):
        r = b.tick(b, obs(t0 + f, me, op, tm, d))
        r = r[0] if isinstance(r, tuple) else r
        bits.append(int(r or 0))
    return bits


NOASSIST = "[Tag]\nexplore = 0\nteam_assists = off\n"

print("== VPFG's universal tag ==")
b = brain(NOASSIST)
bits = run(b, 1000, view(life=200), view(pn=2, x=500), team(me_life=200, vp=True, vpa=True))
check(any(x & W for x in bits[:3]) and not any(x & W and x & F for x in bits),
      "low on life: the tag button alone (forward + w is an assist call in VPFG)")
CANCEL_PAYS = L.eval("function(b) b.p.tg_cancel_t = 0.5 end")
b = brain(NOASSIST)
CANCEL_PAYS(b)
me = view(life=500, mt="A", state=200, hit=1, power=0)
bits = run(b, 1000, me, view(pn=2, mt="H", x=400), team(me_life=500, vp=True, vpa=True), frames=3)
check(any(x & W for x in bits) and not any(x & (TC | HC) for x in bits),
      "a combo that hits: VPFG's active switch is free - w with no meter (no tag-cancel pulse)")
b = brain(NOASSIST)
CANCEL_PAYS(b)
bits = run(b, 1000, me, view(pn=2, mt="H", x=400), team(me_life=500), frames=3)
check(not any(x & (W | TC) for x in bits), "on Ikemen's own tag without half a bar: no tag cancel (unchanged)")

b = brain("[Tag]\nexplore = 0\n")
bits = run(b, 1000, view(life=1000), view(pn=2, x=480), team(vp=True, vpa=True), frames=12, d=180)
fw_first = [i for i, x in enumerate(bits) if x & F]
w_at = [i for i, x in enumerate(bits) if x & W]
check(fw_first and w_at and min(fw_first) < min(w_at) and all(bits[i] & F for i in w_at) and len(w_at) == 2,
      "an assist call: forward held first, then the tag button once while it is held (%s)" % bits[:8])
b = brain("[Tag]\nexplore = 0\n")
bits = run(b, 1000, view(life=1000), view(pn=2, x=480), team(vp=True, vpa=False), frames=12, d=180)
check(not any(x & (W | D) for x in bits), "PotS's Active Tag (no VPFG assists): no assist call - there it would be a switch")
b = brain("[Tag]\nexplore = 0\nteam_assists = off\n")
bits = run(b, 1000, view(life=1000), view(pn=2, x=480), team(vp=True, vpa=True), frames=12, d=180)
check(not any(x & (W | D) for x in bits), "Tag.team_assists = off: no assist calls")
b = brain("[Tag]\nexplore = 0\n")
bits = run(b, 1000, view(life=1000), view(pn=2, x=480), team(), frames=12, d=180)
check(not any(x & (W | D) for x in bits), "Ikemen's own tag: no assists (it has none)")

hit = view(life=300, mt="H", stype="S", state=5000, power=1000, ctrl=False)
b = brain(NOASSIST)
bits = run(b, 1000, hit, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=True, vp_gauge=500, vp_cost=400), frames=4)
check(any(x & W for x in bits), "being comboed with a bar and VPFG's gauge: a counter tag (w while hit)")
b = brain(NOASSIST)
bits = run(b, 1000, hit, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=True, vp_gauge=100, vp_cost=400), frames=4)
check(not any(x & W for x in bits), "not enough of VPFG's gauge: no counter tag")
b = brain(NOASSIST)
h2 = dict(hit, power=500)
bits = run(b, 1000, h2, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=True, vp_gauge=500, vp_cost=400), frames=4)
check(not any(x & W for x in bits), "less than a bar: no counter tag")
b = brain(NOASSIST)
bits = run(b, 1000, hit, view(pn=2, mt="A", x=400), team(me_life=300), frames=4)
check(not any(x & W for x in bits), "Ikemen's own tag: nothing while being hit (unchanged)")
b = brain(NOASSIST)
h0 = dict(hit, power=0)
bits = run(b, 1000, h0, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=False, pots_ready=True), frames=4)
check(any(x & W for x in bits), "PotS's Active Tag: a counter tag with the team's tag gauge full, no power needed")
b = brain(NOASSIST)
bits = run(b, 1000, h0, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=False, pots_ready=False), frames=4)
check(not any(x & W for x in bits), "PotS's Active Tag, gauge not full: no counter tag")
b = brain(NOASSIST + "vp_counter = off\n")
bits = run(b, 1000, hit, view(pn=2, mt="A", x=400), team(me_life=300, vp=True, vpa=True, vp_gauge=500, vp_cost=400), frames=4)
check(not any(x & W for x in bits), "Tag.vp_counter = off: no counter tags")

print("== add004 (Simul) ==")
b = brain(NOASSIST)
bits = run(b, 1000, view(life=200, pn=1), view(pn=2, x=500), team(me_life=200, a4=True, a4_root=1))
pr = [x for x in bits if x & Y]
check(pr and all(x & A and x & F for x in pr) and not any(x & (W | D) for x in bits),
      "low on life: y + a with forward held (add004's switch), no w / d")
check(L.eval("function(b) return b.route_t end")(b) is None, "the team's first player presses it itself")
b = brain(NOASSIST)
bits = run(b, 1000, view(life=200, pn=3), view(pn=2, x=500), team(me_life=200, me_pn=3, mate_pn=1, a4=True, a4_root=1))
rt = L.eval("function(b) return b.route_t end")(b)
check(any(x & Y for x in bits) and rt is not None,
      "the second member decides it, and the press is marked to go out through the first player (route %s)" % rt)
b = brain("[Tag]\nexplore = 0\n")
bits = run(b, 1000, view(life=1000), view(pn=2, x=480), team(a4=True, a4_root=1), frames=12, d=180)
pr = [x for x in bits if x & Y]
check(pr and all(x & A and not x & F for x in pr), "a striker call: y + a, no direction held")
b = brain(NOASSIST)
CANCEL_PAYS(b)
L.eval("function(b) b.p.tg_dhc_t = 0.5 end")(b)
sup = view(life=500, mt="A", state=3000, hit=1, power=2000)
bits = run(b, 1000, sup, view(pn=2, mt="H", x=400), team(me_life=500, a4=True, a4_root=1), frames=3)
check(not any(x & (Y | HC) for x in bits), "a super that hits: no switch (add004 switch-cancels below state 3000 only)")
b = brain(NOASSIST)
CANCEL_PAYS(b)
nor = view(life=500, mt="A", state=200, hit=1, power=600)
bits = run(b, 1000, nor, view(pn=2, mt="H", x=400), team(me_life=500, a4=True, a4_root=1), frames=3)
check(any(x & Y and x & A and x & F for x in bits) and not any(x & TC for x in bits),
      "a normal move that hits, half a bar: add004's switch-cancel (y + a + forward, no pulse)")

print("== Uno Tag System (Simul) ==")
UNO = L.eval("function(b, t, a) b.uno_btn = { tag = t, assist = a } end")
b = brain(NOASSIST)
UNO(b, 576, 1024)
bits = run(b, 1000, view(life=200, pn=1), view(pn=2, x=500), team(me_life=200, uno=True))
check(any(x == 576 for x in bits[:3]) and not any(x & (W | D | F) for x in bits[:22]),
      "low on life: the character's own tag command (z + c here), not Ikemen's w / d")
b = brain("[Tag]\nexplore = 0\n")
UNO(b, 576, 1024)
bits = run(b, 1000, view(life=1000, power=600), view(pn=2, x=480), team(uno=True), frames=12, d=180)
check(any(x == 1024 for x in bits), "an assist call with half a bar: its assist command (s)")
b = brain("[Tag]\nexplore = 0\n")
UNO(b, 576, 1024)
bits = run(b, 1000, view(life=1000, power=100), view(pn=2, x=480), team(uno=True), frames=12, d=180)
check(not any(x & 1024 for x in bits), "less than half a bar: no assist (Uno Tag would refuse it)")
b = brain("[Tag]\nexplore = 0\n")
UNO(b, 576, 0)
bits = run(b, 1000, view(life=1000, power=600), view(pn=2, x=480), team(uno=True), frames=12, d=180)
check(not any(x for x in bits if x in (576, 1024)), "no assist command found: no assist calls")
b = brain(NOASSIST)
CANCEL_PAYS(b)
UNO(b, 576, 1024)
bits = run(b, 1000, view(life=500, mt="A", state=200, hit=1, power=600), view(pn=2, mt="H", x=400), team(me_life=500, uno=True), frames=3)
check(any(x == 576 for x in bits) and not any(x & TC for x in bits), "a move that hits: its tag command again (Uno's change attack), no pulse")
b = brain(NOASSIST)
CANCEL_PAYS(b)
L.eval("function(b) b.p.tg_dhc_t = 0.5 end")(b)
UNO(b, 576, 1024)
bits = run(b, 1000, view(life=500, mt="A", state=3000, hit=1, power=2000), view(pn=2, mt="H", x=400), team(me_life=500, uno=True), frames=3)
check(not any(x & (576 | HC) for x in bits), "a super that hits: no switch")
pick = L.eval("""function(b)
  local mk = function(id, st, cost, raw) return { id = id, cat = 'partner', ptr = 'tag', raw = raw, cmd = id, cost = cost,
    stanceset = { [1] = true }, state = st } end
  b:set_scan({ meta = { front = 16, ut = 1, utt = 576, uta = 1024 }, moves = { mk('sc_team_sheoun', 1251127, 1000, '~D, DF, F, z+c'),
    mk('sc_team_palit', 1251110, 0, 'z+c'), mk('sc_team_ahsonn', 1251128, 1000, '~D, DB, B, z+c') }, edges = {} })
  return b.pt_tag and b.pt_tag.state or -1, b.uno_btn and b.uno_btn.tag or -1, b.uno_btn and b.uno_btn.assist or -1 end""")
st, ut, ua = pick(brain())
check(st == 1251110, "of the team moves the scan marks (delayed hyper, desperation mode, tag) it takes the plain tag (%s)" % st)
check(ut == 576 and ua == 1024, "the scan's Uno buttons reach the brain (%s / %s)" % (ut, ua))

print("== scanner ==")
import aai_scan
tmp = tempfile.mkdtemp()
A4 = ('[State 0]\ntype=varset\ntriggerall=roundstate=2 && numpartner && var(22)=4\n'
      'trigger1=(root,command="y") && (root,command="a") && ((root,command="holdfwd") || (root,command="holdback"))\n'
      ';>>sys::tag_mode_cmd_change\n var(48)=11\n; partners 190191 helper 90900\n')
for nm, own in (("a4own", True), ("a4data", False), ("plain", None)):
    d = os.path.join(tmp, "chars", nm)
    os.makedirs(d)
    open(os.path.join(d, nm + ".def"), "w").write("[Info]\nname=%s\n[Files]\ncmd=%s.cmd\ncns=%s.cns\nst=%s.cns\nstcommon=common1.cns\n" % ((nm,) * 4))
    open(os.path.join(d, nm + ".cmd"), "w").write('[Command]\nname = "x"\ncommand = x\n[Statedef -1]\n[State -1, x]\ntype = ChangeState\nvalue = 200\ntrigger1 = command = "x" && ctrl\n')
    open(os.path.join(d, nm + ".cns"), "w").write("[Data]\nlife = 1000\n[Size]\nground.front = 16\n[Statedef 200]\ntype = S\nmovetype = A\nanim = 200\n[State 200, hit]\ntype = HitDef\ntrigger1 = !time\ndamage = 30\n[State 200, end]\ntype = ChangeState\ntrigger1 = time > 20\nvalue = 0\nctrl = 1\n")
    if own:
        open(os.path.join(d, "common1.cns"), "w").write(A4)
f_own = aai_scan.find_files(os.path.join(tmp, "chars", "a4own", "a4own.def"))
f_data = aai_scan.find_files(os.path.join(tmp, "chars", "a4data", "a4data.def"))
check(aai_scan.add004_tag(f_own["stcommon"]), "add004's common1.cns next to the character is found")
check(f_data["stcommon"] is None, "no common1.cns anywhere: none")
os.makedirs(os.path.join(tmp, "data"))
open(os.path.join(tmp, "data", "common1.cns"), "w").write(A4)
f_data = aai_scan.find_files(os.path.join(tmp, "chars", "a4data", "a4data.def"))
check(aai_scan.add004_tag(f_data["stcommon"]), "... or in the game's data folder (where Ikemen GO looks next)")
open(os.path.join(tmp, "data", "common1.cns"), "w").write("[Statedef 0]\ntype = S\n")
check(not aai_scan.add004_tag(aai_scan.find_files(os.path.join(tmp, "chars", "plain", "plain.def"))["stcommon"]),
      "an ordinary common1.cns: not add004")
sc = aai_scan.scan_character(os.path.join(tmp, "chars", "a4own", "a4own.def"))
out = os.path.join(tmp, "a4own.scan")
aai_scan.write_scan(sc, out)
line = open(out).read().splitlines()[1]
check(sc["meta"].get("at") == 1 and " at=1" in line and "sv=%d" % aai_scan.SCAN_VERSION in line, "the scan says at=1 (current scan version): %s" % line[:80])
sc2 = aai_scan.scan_character(os.path.join(tmp, "chars", "plain", "plain.def"))
check(not sc2["meta"].get("at"), "an ordinary character: no at")

check(aai_scan.button_bits("z+c") == 576 and aai_scan.button_bits("s") == 1024 and aai_scan.button_bits("~D, DF, F, z+c") is None
      and aai_scan.button_bits("/F, x") is None, "Uno buttons: buttons pressed together only")
cmds = {"palit": "z+c", "turtleuno": "s", "sheoun": "~D, DF, F, z+c"}
u = aai_scan.uno_tag(cmds, {0: {}, 1251110: {}, 1251112: {}})
check(u == {"tag": 576, "assist": 1024}, "Uno Tag found from its commands and stand-by states: %s" % u)
check(aai_scan.uno_tag(cmds, {0: {}, 200: {}}) is None and aai_scan.uno_tag({"x": "x"}, {1251112: {}}) is None,
      "without its states or its tag command: not Uno Tag")

print("== engine (stub) ==")
from ikemen_stub import Env


def a4_env(p3_life=200):
    e = Env()
    e.L.execute("""
      function teamMode() return STATE[CUR].teamMode or 'simul' end
      function map(k) local m = STATE[CUR].maps return (m and m[k]) or 0 end
    """)
    e.set_slots([dict(pn=1, name="Cyber", **{"def": "chars/cyber/cyber.def"}, ai=6, posX=100, stateNo=190191),
                 dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=0, posX=600),
                 dict(pn=3, name="Regina", **{"def": "chars/regina/regina.def"}, ai=6, posX=300, life=p3_life),
                 dict(pn=4, name="Foe2", **{"def": "chars/foe2/foe2.def"}, ai=0, posX=700)])
    e.step(2)
    e.L.execute("""local E = package.loaded['external.adaptive_ai.engine']
      for _, pn in ipairs({1, 3}) do local k = E.slots[pn].idkey
        E.scans[k] = E.scans[k] or { meta = {}, moves = {}, edges = {} } E.scans[k].meta.at = 1 end""")
    e.G.RS = 2
    return e


e = a4_env()
seen1 = seen3 = 0
noai1 = 0
for i in range(700):
    e.step(1)
    m1, m3 = e.maps(1), e.maps(3)
    if m1.get("aai_y") and m1.get("aai_a"):
        seen1 += 1
    if m3.get("aai_y") and m3.get("aai_a"):
        seen3 += 1
    noai1 += 1 if m1.get("aai_noai") == 1 and m1.get("aai_on") == 1 else 0
check(seen1 >= 1 and seen3 == 0,
      "P3 on the field at 20%% life: y + a goes out through P1 (the first player, standing by) - P1 %d frames, P3 %d" % (seen1, seen3))
check(noai1 >= 600, "P1 standing by in add004's state stays under the Adaptive AI (its own AI and CPU buttons off): %d" % noai1)
st = e.L.eval("function() local E = package.loaded['external.adaptive_ai.engine'] return E.slots[1].why end")()
check(st == "benched / KO'd", "P1 in state 190191 counts as benched (%s)" % st)
e = a4_env(p3_life=900)
for i in range(700):
    e.step(1)
    if e.maps(1).get("aai_y") and e.maps(1).get("aai_fw"):
        break
else:
    i = None
check(i is None, "healthy: no switch")

# Uno Tag: members standing by in its states are benched, and stay under the Adaptive AI with no buttons
e = Env()
e.L.execute("function teamMode() return 'simul' end function map(k) return 0 end")
e.set_slots([dict(pn=1, name="UnoA", **{"def": "chars/unoa/unoa.def"}, ai=6, posX=100),
             dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=0, posX=600),
             dict(pn=3, name="UnoB", **{"def": "chars/unob/unob.def"}, ai=6, posX=-400, stateNo=1251112)])
e.step(2)
e.L.execute("""local E = package.loaded['external.adaptive_ai.engine']
  for _, pn in ipairs({1, 3}) do local k = E.slots[pn].idkey
    E.scans[k] = E.scans[k] or { meta = {}, moves = {}, edges = {} } E.scans[k].meta.ut = 1 end""")
e.G.RS = 2
e.step(30)
why3 = e.L.eval("function() return package.loaded['external.adaptive_ai.engine'].slots[3].why end")()
tv = e.L.eval("function() local E = package.loaded['external.adaptive_ai.engine'] E.tick = E.tick + 1 "
              "local v = E.team_view(1, 1) return v.waiting, v.uno end")
w, un = tv()
m3 = e.maps(3)
check(why3 == "benched / KO'd" and w == 1 and un, "Uno stand-by (1251112): benched, ready to be called, team marked Uno")
check(m3.get("aai_on") == 1 and not any(m3.get(k) for k in ("aai_a", "aai_x", "aai_z", "aai_s", "aai_fw")),
      "the member standing by is kept quiet under the Adaptive AI")
e.L.execute("STATE[3].stateNo = 1251111")
check(tv()[0] == 0, "still leaving (1251111): not ready yet")

# a partner still leaving the screen is on the bench but cannot be called back yet (Ikemen's and VPFG's tag alike)
e = Env()
e.set_slots([dict(pn=1, name="Hero", **{"def": "chars/hero/hero.def"}, ai=6, posX=100),
             dict(pn=2, name="Foe", **{"def": "chars/foe/foe.def"}, ai=0, posX=600),
             dict(pn=3, name="Mate", **{"def": "chars/mate/mate.def"}, ai=6, posX=-300, standby=True, stateNo=6565610)])
e.step(2)
tv = e.L.eval("function() local E = package.loaded['external.adaptive_ai.engine'] E.tick = E.tick + 1 "
              "local v = E.team_view(1, 1) return v.waiting end")
check(tv() == 0, "partner benched but still leaving the screen (state 6565610): not ready to be called")
e.L.execute("STATE[3].stateNo = 6565611")
check(tv() == 1, "waiting outside (6565611): ready")

print("\n%d / %d" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
