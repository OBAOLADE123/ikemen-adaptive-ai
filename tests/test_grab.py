"""Grapples (v4.1.3): Kirbey's kaiju (Godzilla SNES / 1999, Hedorah, Biollante, Mecha-King Ghidorah).
Run: python tests/test_grab.py

MP (Discord): "Against Kirbey's Godzilla, Adaptive AI locks both players in a grab that requires the grabbed player to
mash buttons in order to escape. The Adaptive AI almost never does this, and as such, stalls out the match."
Godzilla's grab (state 2000) puts him in state 2010 and his opponent in his state 2020. In 2010 he picks a throw with
an input (`trigger1 = command = "seoi" && stateno = 2010` in his command file); his opponent escapes by pressing 30
buttons (`Target,Command = "a"` counts them down); otherwise both stand there 1000 frames. Reproduced in Ikemen GO
(2026 nightly): 12 grabs, all 1001 frames. The AI did neither: the throw inputs were not found as follow-ups (they are
in the command file, not in the grab's states), and a held character pressed nothing.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
sys.path.insert(0, os.path.join(sim.ROOT, "tools"))
import aai_scan as S

L = sim.make_lua()
CFG = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read()
OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


# ------------------------------------------------------------------ 1. the grabber's throws are follow-ups
print("== scan ==")
DEF = "[Files]\ncmd = c.cmd\ncns = c.cns\nanim = c.air\n"
CMD = """[Command]
name = "b"
command = b
[Command]
name = "seoi"
command = ~F, U, B, b
time = 15
[Command]
name = "kamituki"
command = ~F, D, b
[Statedef -1]
[State -1, grab]
type = ChangeState
value = 2000
trigger1 = command = "b"
trigger1 = ctrl
[State -1, seoi]
type = ChangeState
value = 2100
trigger1 = command = "seoi"
trigger1 = stateno = 2010
[State -1, bite]
type = ChangeState
value = 2300
trigger1 = command = "kamituki"
trigger1 = stateno = 2010
"""
CNS = """[Data]
life = 1000
[Statedef 2000]
type = S
movetype = A
physics = S
anim = 2000
ctrl = 0
[State 2000, grab]
type = HitDef
trigger1 = time = 0
attr = S, NT
p1stateno = 2010
p2stateno = 2020
[Statedef 2010]
type = S
movetype = A
physics = S
anim = 2010
[State 2010, out]
type = ChangeState
trigger1 = time > 1000
value = 0
[Statedef 2100]
type = S
movetype = A
anim = 2010
[Statedef 2300]
type = S
movetype = A
anim = 2010
"""
AIR = "".join("[Begin Action %d]\nClsn1: 1\n Clsn1[0] = 0,-80,40,-20\n0,0, 0,0, 5\n0,0, 0,0, 10\n" % n
              for n in (0, 2000, 2010))
d = tempfile.mkdtemp()
for n, t in {"c.def": DEF, "c.cmd": CMD, "c.cns": CNS, "c.air": AIR}.items():
    open(os.path.join(d, n), "w").write(t)
sc = S.scan_character(os.path.join(d, "c.def"))
fol = {(a, b) for a, b, _s in sc["followups"]}
check({(2010, 2100), (2010, 2300)} <= fol, "the throws picked in the hold state (stateno = 2010 in the command file) "
      "are follow-ups of state 2010: %s" % sorted(fol))
check(2000 in [m["state"] for m in sc["moves"]], "the grab itself is still a move")

# ------------------------------------------------------------------ 2. mashing while held
print("== mash ==")
L.execute("""function _mk(t, st, mt, stype, ctrl)
  local me = { stateNo = st, stateType = stype or 'S', moveType = mt, ctrl = ctrl or false, time = 0, life = 1000,
    lifeMax = 1000, power = 0, powerMax = 3000, facing = 1, moveHit = 0, moveGuarded = 0, moveContact = 0,
    inGuardDist = false, backEdge = 200, frontEdge = 200, canRecover = false, guardflag = 'MA', posX = 300, posY = 0,
    vars = {}, autoguard = false, pn = 1, dizzy = false }
  local op = {} for k, v in pairs(me) do op[k] = v end
  op.pn = 2 op.posX = 330 op.ctrl = false op.stateNo = 2010 op.moveType = 'A'
  return { t = t, roundState = 2, dist = 30, disty = 0, me = me, opp = op }
end
function _run(b, n, st, mt, stype, ctrl, t0)
  local out = {}
  for i = 1, n do
    local bits = b:tick(_mk(t0 + i, st, mt, stype, ctrl))
    out[#out + 1] = bits or 0
  end
  return out
end""")
BITS = {16: "a", 32: "b", 64: "c", 128: "x", 256: "y", 512: "z"}


def run(b, n, st, mt="H", stype="S", ctrl=False, t0=1000):
    r = L.eval("_run")(b, n, st, mt, stype, ctrl, t0)
    return [int(r[i + 1]) for i in range(n)]


b = L.eval("new_brain")(CFG, 3, "")
b.match_start(b, "foe")
out = run(b, 120, 2020)
presses = [x for x in out if x]
check(18 <= len(presses) <= 31, "held in the grabber's state (2020): %d presses in 2 s (Prompts.mash = 12 a second, "
      "85-115%% of it each time)"
      % len(presses))
check(all(x in BITS for x in presses) and len(set(presses)) == 6,
      "one button at a time, all six in turn (each press is a new press): %s"
      % "".join(BITS.get(x, "?") for x in presses[:12]))
check(all(out[i] == 0 for i in range(1, len(out)) if out[i - 1]), "released between presses")
check(not any(run(b, 60, 5000, t0=3000)), "ordinary hit stun (5000): no mashing")
check(not any(run(b, 60, 150, t0=4000)), "guarding (150): none")
check(not any(run(b, 60, 2020, stype="L", t0=5000)), "lying down: none")
check(L.eval("function(b) return b:mash(_mk(7000, 2020, 'H', 'S', true)) end")(b) is None,
      "with control back: no mashing, the normal AI decides")
b0 = L.eval("new_brain")(CFG + "\n[Prompts]\nmash = 0\n", 3, "")
b0.match_start(b0, "foe")
check(not any(run(b0, 120, 2020)), "Prompts.mash = 0: never mashes")
b6 = L.eval("new_brain")(CFG + "\n[Prompts]\nmash = 6\n", 3, "")
b6.match_start(b6, "foe")
check(9 <= sum(1 for x in run(b6, 120, 2020) if x) <= 16, "Prompts.mash = 6: half as fast")

# ------------------------------------------------------------------ 3. VPFG 3.0 (v4.1.4)
# VPFG reads its mini-games as a person's buttons for the Adaptive AI's characters (they read as AILevel 0 there):
# Fury Rush (state 3021500: whoever presses more), the clash (map _vnix_clash: the first attack button wins), dizzy
# (each press shortens it) and Safe Fall (y + b together while falling, 5050).
print("== VPFG 3.0 ==")
L.execute("""function _run2(b, n, st, mt, stype, ctrl, t0, clash, safefall, dizzy)
  b.vpx = { clash = clash, safefall = safefall }
  b.mash_n = nil
  local out = {}
  for i = 1, n do
    local o = _mk(t0 + i, st, mt, stype, ctrl)
    o.me.dizzy = dizzy
    out[#out + 1] = b:tick(o) or 0
  end
  return out
end""")


def run2(b, n, st, mt="I", stype="S", ctrl=False, t0=20000, clash=0, safefall=0, dizzy=False):
    r = L.eval("_run2")(b, n, st, mt, stype, ctrl, t0, clash, safefall, dizzy)
    return [int(r[i + 1]) for i in range(n)]


bv = L.eval("new_brain")(CFG, 4, "")
bv.match_start(bv, "foe")
fr = run2(bv, 120, 3021500, stype="U")
check(18 <= sum(1 for x in fr if x) <= 31 and all(x in BITS for x in fr if x),
      "Fury Rush (state 3021500): mashes, one button at a time (%d presses in 2 s)" % sum(1 for x in fr if x))
cl = run2(bv, 30, 1915201000, mt="A", ctrl=True, t0=21000, clash=1)
check(cl[0] in BITS and sum(1 for x in cl if x) >= 5, "a VPFG clash (map _vnix_clash): presses straight away and "
      "keeps pressing, even with control (%s...)" % cl[:6])
dz = run2(bv, 60, 5300, mt="H", t0=22000, dizzy=True)
check(sum(1 for x in dz if x) >= 8, "dizzy: mashes out (%d presses a second)" % sum(1 for x in dz if x))
sf = run2(bv, 10, 5050, mt="H", stype="A", t0=23000, safefall=1)
ph = 0 if sf[0] else 1
check(all(x == 32 + 256 for x in sf[ph::2]) and not any(sf[1 - ph::2]),
      "VPFG Safe Fall on: y + b together while falling (5050), released in between")
check(not any(x == 32 + 256 for x in run2(bv, 10, 5050, mt="H", stype="A", t0=24000, safefall=0)),
      "Safe Fall off (or no VPFG): not pressed")

paces = set()
for seed in range(1, 9):
    bs = L.eval("new_brain")(CFG, 104729 * seed + 7, "")
    bs.match_start(bs, "foe")
    paces.add(sum(1 for x in run2(bs, 300, 3021500, stype="U", t0=30000 + seed * 1000) if x))
check(len(paces) >= 3, "each spell of mashing goes at its own pace, so two AIs in a Fury Rush rarely tie: %s" % sorted(paces))

print("\n%d/%d passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
