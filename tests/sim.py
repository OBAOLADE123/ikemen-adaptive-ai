"""Minimal 2D fighting-game simulator used to exercise the Lua brain under Lua 5.1.

It is NOT Ikemen GO - it only has to expose the same observations (state types,
move types, contact counters, power, edges...) and react to the same input bits
so the learning/anti-spam/resource logic can be verified end to end.
"""
import os
import random
from lupa.lua51 import LuaRuntime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U, D, B, F, A, Bt, C, X, Y, Z, S = 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024
BTN = {"a": A, "b": Bt, "c": C, "x": X, "y": Y, "z": Z}

# state, startup, active(1 hit frame), recovery, range, damage, cost, low, hits_air
MOVES = {
    "a": (200, 4, 8, 45, 30, 0, False, False),
    "b": (210, 7, 14, 65, 50, 0, False, False),
    "x": (220, 10, 22, 90, 70, 0, False, False),
    "y": (230, 14, 30, 100, 100, 0, False, False),
    "ca": (400, 6, 10, 50, 35, 0, True, False),
    "air_a": (600, 5, 10, 45, 40, 0, False, True),
    "fireball": (1000, 14, 30, 260, 60, 0, False, False),
    "dp_y": (1100, 3, 38, 50, 90, 0, False, True),
    "super": (3000, 8, 40, 200, 250, 1000, False, True),
    "throw": (800, 3, 22, 26, 90, 0, False, False),
    "shield": (1500, 2, 80, 0, 0, 0, False, False),
}


class Fighter:
    def __init__(self, name, x, face):
        self.name, self.x, self.face = name, x, face
        self.dmul, self.amul = 1.0, 1.0
        self.reset(x, face)
        self.hist = []

    def reset(self, x, face):
        self.x, self.face = x, face
        self.life, self.lifeMax, self.power, self.powerMax = 1000, 1000, 0, 3000
        self.stateNo, self.stateType, self.moveType = 0, "S", "I"
        self.time, self.atk, self.atk_t, self.stun, self.guarding = 0, None, 0, 0, False
        self.y, self.vy, self.vx = 0, 0, 0
        self.mctype, self.mctime, self.hit_done = None, 0, False
        self.inp = 0
        self.hist = []
        self.fall = False
        self.vars = {"var12": 0}
        self.autoguard = getattr(self, "autoguard", False)

    @property
    def ctrl(self):
        return self.atk is None and self.stun == 0 and self.stateType in ("S", "C") or (self.stateType == "A" and self.atk is None and self.stun == 0 and False)


def has_motion(hist, seq, window=22):
    """hist: list of direction-only bitmasks (facing-relative U/D/B/F). seq: list of masks."""
    h = hist[-window:]
    i = 0
    for m in h:
        if i < len(seq) and (m & seq[i]) == seq[i]:
            i += 1
    return i == len(seq)


QCF = [D, D | F, F]
DP = [F, D, D | F]


class Sim:
    def __init__(self, hero_names=None, seed=1, throws=False, autoguard=(False, False)):
        self.throws = throws
        self.time_left = None   # frames left in the round (None = the brain is not told)
        self.rng = random.Random(seed)
        self.hero = Fighter("hero", 300, 1)
        self.opp = Fighter("opp", 500, -1)
        self.hero.autoguard, self.opp.autoguard = autoguard
        self.t = 0
        self.log = []  # (frame, move id of hero attack start)
        self.hero_attacks = []

    def start_round(self):
        self.hero.reset(300, 1)
        self.opp.reset(500, -1)
        self.hero.hist = []
        self.opp.hist = []

    # -------- helpers
    def dist(self):
        return abs(self.hero.x - self.opp.x) - 30

    def edge_back(self, f):
        return f.x if f.face == 1 else 800 - f.x

    def edge_front(self, f):
        return 800 - f.x if f.face == 1 else f.x

    def decode(self, f, bits):
        """convert absolute input bits -> facing-relative dir mask + buttons"""
        d = 0
        if bits & U: d |= U
        if bits & D: d |= D
        if bits & B: d |= B
        if bits & F: d |= F
        return d

    def start_attack(self, f, key, o):
        m = MOVES[key]
        f.atk = dict(key=key, state=m[0], su=m[1], rec=m[2], rng=m[3], dmg=m[4], cost=m[5], low=m[6], air=m[7])
        f.atk_t = 0
        f.time = 0
        f.stateNo, f.moveType = m[0], "A"
        f.hit_done = False
        f.mctype, f.mctime = None, 0
        if key == "fireball":
            f.vars["var12"] = f.vars.get("var12", 0) + 1   # a 'charge stock' the hint tests care about
        if m[5]:
            f.power -= m[5]

    def interpret(self, f, o, bits, hero_cmds):
        """Turn the held input bits into an action when f has control (idle)."""
        d = self.decode(f, bits)
        f.hist.append(d)
        if len(f.hist) > 40:
            f.hist.pop(0)
        if f.atk or f.stun:
            return
        btn = None
        for k, v in BTN.items():
            if bits & v:
                btn = k
                break
        grounded = f.stateType in ("S", "C")
        if btn and getattr(f, "newbtn", True):
            if f.stateType == "A":
                if btn == "a" and "air_a" in hero_cmds:
                    self.start_attack(f, "air_a", o)
                return
            if "super" in hero_cmds and btn == "x" and has_motion(f.hist[:-1], QCF + QCF):
                if f.power >= 1000:
                    self.start_attack(f, "super", o)
                    return
            if "fireball" in hero_cmds and btn == "x" and has_motion(f.hist[:-1], QCF):
                self.start_attack(f, "fireball", o)
                return
            if self.throws and btn == "y" and (d & F) and abs(f.x - o.x) - 30 <= MOVES["throw"][3] and o.stateType != "A" and not o.stun:
                self.start_attack(f, "throw", o)
                return
            if "shield" in hero_cmds and btn == "z" and has_motion(f.hist[:-1], [D, D | B, B]):
                self.start_attack(f, "shield", o)
                return
            if "dp_y" in hero_cmds and btn == "y" and has_motion(f.hist[:-1], DP):
                self.start_attack(f, "dp_y", o)
                return
            if btn == "a" and (d & D) and "ca" in hero_cmds:
                self.start_attack(f, "ca", o)
                return
            if btn in ("a", "b", "x", "y") and btn in hero_cmds:
                self.start_attack(f, btn, o)
                return
            return  # c / z do nothing in this fake character
        # movement
        if grounded:
            if d & U:
                f.stateType, f.stateNo, f.vy = "A", 40, 7.5
                f.vx = (2.6 if d & F else -2.2 if d & B else 0) * f.face
                f.y = 1
                return
            f.stateType = "C" if d & D else "S"
            f.stateNo = 11 if d & D else (20 if d & (F | B) else 0)
            if not d & D:
                dash = len(f.hist) > 6 and any(m & F for m in f.hist[-8:-3]) and not all(m & F for m in f.hist[-8:-3]) and d & F
                spd = 5.0 if dash else 2.2
                if d & F:
                    f.x += spd * f.face
                elif d & B:
                    f.x -= (4.5 if len(f.hist) > 6 and any(m & B for m in f.hist[-8:-3]) and not all(m & B for m in f.hist[-8:-3]) else 1.8) * f.face

    def step_fighter(self, f, o, bits, cmds):
        f.newbtn = not (f.inp & (A | Bt | C | X | Y | Z)) or True
        f.guarding = False
        if f.stun > 0:
            f.stun -= 1
            if f.stun == 0:
                f.moveType, f.stateNo = "I", 0
                if f.y > 0:
                    f.stateType, f.stateNo = "A", 40
                else:
                    f.stateType = "S"
            f.hist.append(self.decode(f, bits))
        else:
            self.interpret(f, o, bits, cmds)
        # attacks
        if f.atk:
            f.atk_t += 1
            f.time += 1
            a = f.atk
            if f.atk_t == a["su"] and not f.hit_done:
                self.resolve_hit(f, o, a)
            if f.atk_t >= a["su"] + a["rec"]:
                f.atk, f.moveType, f.time = None, "I", 0
                f.stateNo = 40 if f.y > 0 else (11 if f.stateType == "C" else 0)
        else:
            f.time += 1
        if f.mctime > 0:
            f.mctime += 1
        # air physics
        if f.stateType == "A":
            f.x += f.vx
            f.y += f.vy
            f.vy -= 0.42
            if f.y <= 0:
                f.y, f.vy, f.vx = 0, 0, 0
                f.stateType = "S"
                if f.stun == 0 and not f.atk:
                    f.stateNo = 0
        f.x = max(10, min(790, f.x))
        f.inp = bits

    def blocking(self, f, atk, bits):
        if f.stateType not in ("S", "C") or f.atk or f.stun and f.stateNo != 150:
            return False
        if f.autoguard:
            return True
        if not (bits & B):
            return False
        if atk["low"] and not (bits & D):
            return False
        return True

    def resolve_hit(self, f, o, a):
        reach = a["rng"]
        if a["key"] != "fireball" and a["key"] != "super" and abs(f.x - o.x) - 30 > reach:
            return
        if a["key"] in ("fireball", "super") and abs(f.x - o.x) - 30 > reach:
            return
        if (o.y > 20) and not a["air"]:
            return
        # facing check
        if (o.x - f.x) * f.face < 0:
            return
        f.hit_done = True
        bits = o.inp
        if a["key"] == "shield":
            return
        if a["key"] == "throw":
            if o.stateType == "A" or o.stun:
                return
        elif o.atk and o.atk["key"] == "shield" and o.atk_t > 1:
            # the barrier soaks the attack: no damage, the attacker is pushed back as if blocked
            f.mctype, f.mctime = "G", 1
            f.x -= 10 * f.face
            return
        if a["key"] != "throw" and o.stateType != "A" and self.blocking(o, a, bits):
            o.stun, o.stateNo, o.guarding = 12, 150, True
            o.moveType = "H"
            o.life -= a["dmg"] * f.dmul * f.amul * (0.08 if (not self.throws or a["key"] in ("fireball", "super", "dp_y")) else 0.0)  # modern rules: normals do no chip
            f.mctype, f.mctime = "G", 1
            o.x += 6 * f.face
            f.x -= 2 * f.face
            return
        o.life -= a["dmg"] * f.dmul * f.amul   # dmul: how strong this character is; amul: Balance.damage multiplier
        o.stun = 16 + int(a["dmg"] / 8)
        o.atk = None
        o.stateNo, o.moveType = 5000, "H"
        o.x += 8 * f.face
        f.mctype, f.mctime = "H", 1
        f.power = min(f.powerMax, f.power + 100)
        o.power = min(o.powerMax, o.power + 60)
        if o.stateType == "A":
            o.vy = 3
            o.vx = 1.5 * f.face

    # -------- observation for the Lua brain
    def obs(self, me, op, t):
        def view(a, b):
            atk_on = bool(b.atk)
            return {
                "name": a.name, "stateNo": a.stateNo, "stateType": a.stateType, "moveType": a.moveType,
                "ctrl": bool(a.atk is None and a.stun == 0 and a.stateType in ("S", "C")),
                "time": a.time, "life": a.life, "lifeMax": a.lifeMax, "power": a.power, "powerMax": a.powerMax,
                "facing": a.face, "moveHit": a.mctime if a.mctype == "H" else 0,
                "moveGuarded": a.mctime if a.mctype == "G" else 0, "moveContact": a.mctime if a.mctype else 0,
                "inGuardDist": bool(b.atk and abs(a.x - b.x) - 30 <= b.atk["rng"] + 25),
                "autoguard": bool(a.autoguard),
                "backEdge": self.edge_back(a), "frontEdge": self.edge_front(a),
                "canRecover": False, "guardflag": "L" if (b.atk and b.atk["low"]) else "HA",
                "vars": dict(a.vars), "posX": a.x,
            }
        o = {"t": t, "roundState": 2, "dist": self.dist(), "disty": 0, "me": view(me, op), "opp": view(op, me)}
        if self.time_left is not None:
            o["timeLeft"] = self.time_left
        return o


# ---------------------------------------------------------------- opponent bots
class Bot:
    def __init__(self, kind, rng):
        self.kind, self.rng = kind, rng
        self.cmds = {"a", "b", "x", "y", "ca", "air_a", "shield"}
        self.cool = 0
        self.queue = []

    def act(self, sim, me, op):
        d = sim.dist()
        if self.queue:
            return self.queue.pop(0)
        if me.stun or me.atk:
            return 0
        r = self.rng.random()
        k = self.kind
        if k == "spam_heavy":
            if d < 105:
                return Y
            return F
        if k == "rusher":
            if d > 60:
                return F
            if r < 0.10:
                return A if r < 0.05 else Bt
            if op.atk and r < 0.4:
                return B
            return 0
        if k == "turtle":
            if op.atk or d < 120:
                return B  # stand blocking, never crouches -> low attacks beat it
            if d > 150 and r < 0.04:
                return F
            if r < 0.01:
                return Y
            return B
        if k == "autoguard":
            # Ikemen Auto Guard: guards everything it can without input, rarely commits, punishes whiffs
            if op.atk and op.atk_t > op.atk["su"] and d < 70 and r < 0.5:
                return Bt
            if d > 140:
                return F
            if r < 0.015:
                return A
            return 0
        if k == "shield":
            # a character that keeps raising a counter-shield and otherwise blocks
            if d < 150 and r < 0.06:
                self.queue = [D, D | B, B, B | Z]
                return D
            if d > 160:
                return F
            return B
        if k == "jumper":
            if me.stateType == "S" and d < 220 and d > 100 and r < 0.03:
                self.queue = [U | F] + [F] * 20 + [A] * 3
                return U | F
            if d > 80:
                return F
            if r < 0.06:
                return A
            return B if op.atk else 0
        return 0


def run_match(L, brain, kind, sim_seed, rounds=3, max_frames=900, hero_cmds=None, stats=None):
    """Returns (hero_round_wins, opp_round_wins)."""
    sim = Sim(seed=sim_seed)
    bot = Bot(kind, random.Random(sim_seed * 7 + 1))
    cmds = hero_cmds or {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
    brain.match_start(brain, kind)
    t = 0
    hw = ow = played = 0
    while hw < 2 and ow < 2 and played < 4:
        played += 1
        sim.start_round()
        brain.reset_round(brain)
        for fr in range(max_frames):
            t += 1
            ob = sim.obs(sim.hero, sim.opp, t)
            bits, rec = brain.tick(brain, L.table_from(ob, recursive=True))
            bits = int(bits)
            if stats is not None:
                stats["frames"] += 1
            # record attack starts for spam statistics
            hb = bot.act(sim, sim.opp, sim.hero)
            sim.step_fighter(sim.hero, sim.opp, bits, cmds)
            sim.step_fighter(sim.opp, sim.hero, hb, bot.cmds)
            if sim.hero.life <= 0 or sim.opp.life <= 0:
                break
        res = "draw"
        if sim.opp.life < sim.hero.life:
            hw += 1
            res = "win"
        elif sim.hero.life < sim.opp.life:
            ow += 1
            res = "loss"
        brain.round_end(brain, res)
    return hw, ow


def make_lua(cfg_overrides=None):
    L = LuaRuntime(unpack_returned_tuples=True)
    L.execute("package.path = '%s/?.lua;' .. package.path" % ROOT)
    L.execute(
        """
        U = require('external.adaptive_ai.util')
        B = require('external.adaptive_ai.brain')
        D = require('external.adaptive_ai.defaults')
        function new_brain(cfgtext, seed, profile_str)
            local cfg = U.new_cfg(U.parse_ini(cfgtext), D):resolve('hero')
            local prof = U.deserialize(profile_str) or {}
            return B.new(cfg, prof, 'hero', U.new_rng(seed))
        end
        function dump(b) return U.serialize(b.p) end
        """
    )
    return L


def step_both(sim, bits1, cmds1, bits2, cmds2, t):
    """AI vs AI: alternate which side resolves first each frame, so neither side wins every trade
    (Ikemen resolves both hits of a trade; this simulator steps fighters one after the other)."""
    if t % 2:
        sim.step_fighter(sim.hero, sim.opp, bits1, cmds1)
        sim.step_fighter(sim.opp, sim.hero, bits2, cmds2)
    else:
        sim.step_fighter(sim.opp, sim.hero, bits2, cmds2)
        sim.step_fighter(sim.hero, sim.opp, bits1, cmds1)


def run_brain_duel(L, b1, b2, sim_seed, max_frames=900, hero_cmds=None):
    """Both fighters are driven by Lua brains (each with its own config/profile). Returns (b1 rounds, b2 rounds)."""
    sim = Sim(seed=sim_seed)
    cmds = hero_cmds or {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
    b1.side, b2.side = "p1", "p2"
    b1.match_start(b1, "p2")
    b2.match_start(b2, "p1")
    t = hw = ow = played = 0
    while hw < 2 and ow < 2 and played < 4:
        played += 1
        sim.start_round()
        b1.reset_round(b1)
        b2.reset_round(b2)
        for fr in range(max_frames):
            t += 1
            bits1, _ = b1.tick(b1, L.table_from(sim.obs(sim.hero, sim.opp, t), recursive=True))
            bits2, _ = b2.tick(b2, L.table_from(sim.obs(sim.opp, sim.hero, t), recursive=True))
            step_both(sim, int(bits1), cmds, int(bits2), cmds, t)
            if sim.hero.life <= 0 or sim.opp.life <= 0:
                break
        r1 = r2 = "draw"
        if sim.opp.life < sim.hero.life:
            hw += 1; r1, r2 = "win", "loss"
        elif sim.hero.life < sim.opp.life:
            ow += 1; r1, r2 = "loss", "win"
        b1.round_end(b1, r1)
        b2.round_end(b2, r2)
    return hw, ow


def run_watched_match(L, hero, observer, kind, sim_seed, rounds=3, max_frames=900):
    """hero = Lua brain driving the hero. The opponent is a scripted 'human' (Bot); `observer` watches it and learns."""
    sim = Sim(seed=sim_seed)
    bot = Bot(kind, random.Random(sim_seed * 7 + 1))
    cmds = {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
    hero.match_start(hero, kind)
    observer.match_start(observer, "hero")
    t = hw = ow = played = 0
    while hw < 2 and ow < 2 and played < 4:
        played += 1
        sim.start_round(); hero.reset_round(hero); observer.reset_round(observer)
        for fr in range(max_frames):
            t += 1
            bits, _ = hero.tick(hero, L.table_from(sim.obs(sim.hero, sim.opp, t), recursive=True))
            observer.tick_observer(observer, L.table_from(sim.obs(sim.opp, sim.hero, t), recursive=True))
            sim.step_fighter(sim.hero, sim.opp, int(bits), cmds)
            sim.step_fighter(sim.opp, sim.hero, bot.act(sim, sim.opp, sim.hero), bot.cmds)
            if sim.hero.life <= 0 or sim.opp.life <= 0:
                break
        res = "win" if sim.opp.life < sim.hero.life else ("loss" if sim.hero.life < sim.opp.life else "draw")
        hw += res == "win"; ow += res == "loss"
        hero.round_end(hero, res)
    return hw, ow


def _timed_rounds(L, sim, step_fn, finish_fn, round_frames, max_rounds=4):
    """Shared loop: returns list of (result for side 1, cause, frames)."""
    out = []
    hw = ow = 0
    while hw < 2 and ow < 2 and len(out) < max_rounds:
        sim.start_round()
        finish_fn(None)
        cause, fr = "timeout", round_frames
        for f in range(round_frames):
            sim.time_left = round_frames - f
            step_fn()
            if sim.hero.life <= 0 or sim.opp.life <= 0:
                cause, fr = "ko", f + 1
                break
        res = "draw"
        if sim.opp.life < sim.hero.life:
            hw += 1; res = "win"
        elif sim.hero.life < sim.opp.life:
            ow += 1; res = "loss"
        finish_fn((res, cause))
        out.append((res, cause, fr))
    return out


def run_timed_duel(L, b1, b2, seed, round_frames=3600, autoguard=(True, True), throws=True, cmds=None, cmds2=None):
    """Two Lua brains, real round timer, optional Ikemen-style Auto Guard. Returns list of (b1 result, cause, frames)."""
    sim = Sim(seed=seed, throws=throws, autoguard=autoguard)
    cmds = cmds or {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
    b1.side, b2.side = "p1", "p2"
    b1.match_start(b1, "p2")
    b2.match_start(b2, "p1")
    st = {"t": 0}

    def step():
        st["t"] += 1
        t = st["t"]
        bits1, _ = b1.tick(b1, L.table_from(sim.obs(sim.hero, sim.opp, t), recursive=True))
        bits2, _ = b2.tick(b2, L.table_from(sim.obs(sim.opp, sim.hero, t), recursive=True))
        step_both(sim, int(bits1), cmds, int(bits2), cmds2 or cmds, t)

    def finish(r):
        if r is None:
            b1.reset_round(b1); b2.reset_round(b2)
            return
        res, cause = r
        other = {"win": "loss", "loss": "win", "draw": "draw"}[res]
        b1.round_end(b1, res, cause)
        b2.round_end(b2, other, cause)

    return _timed_rounds(L, sim, step, finish, round_frames)


def run_timed_bot(L, b, kind, seed, round_frames=3600, autoguard=(False, True), throws=True, cmds=None):
    """Lua brain vs a scripted bot with a real round timer. Returns list of (brain result, cause, frames)."""
    sim = Sim(seed=seed, throws=throws, autoguard=autoguard)
    bot = Bot(kind, random.Random(seed * 7 + 1))
    cmds = cmds or {"a", "b", "x", "y", "ca", "air_a", "fireball", "dp_y", "super"}
    b.match_start(b, kind)
    st = {"t": 0}

    def step():
        st["t"] += 1
        bits, _ = b.tick(b, L.table_from(sim.obs(sim.hero, sim.opp, st["t"]), recursive=True))
        hb = bot.act(sim, sim.opp, sim.hero)
        sim.step_fighter(sim.hero, sim.opp, int(bits), cmds)
        sim.step_fighter(sim.opp, sim.hero, hb, bot.cmds)

    def finish(r):
        if r is None:
            b.reset_round(b)
            return
        b.round_end(b, r[0], r[1])

    return _timed_rounds(L, sim, step, finish, round_frames)
