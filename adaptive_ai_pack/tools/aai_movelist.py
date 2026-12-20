"""Movelist checker - Python twin of external/adaptive_ai/movelist.lua (kept in sync by tests/test_features.py).

    python tools/aai_movelist.py path/to/movelist.dat

Shows which moves the AI would extract from a character's movelist.dat and which it cannot use.
"""
import re
import sys

BIT = dict(U=1, D=2, B=4, F=8, a=16, b=32, c=64, x=128, y=256, z=512, s=1024)
DIR = dict(DB=BIT["D"] | BIT["B"], DF=BIT["D"] | BIT["F"], UB=BIT["U"] | BIT["B"], UF=BIT["U"] | BIT["F"],
           D=BIT["D"], B=BIT["B"], F=BIT["F"], U=BIT["U"])
MOTION = dict(QCF=["D", "DF", "F"], QDF=["D", "DF", "F"], QCB=["D", "DB", "B"], QDB=["D", "DB", "B"],
              HCF=["B", "DB", "D", "DF", "F"], HCB=["F", "DF", "D", "DB", "B"])
BUTTON = dict(A=BIT["a"], B=BIT["b"], C=BIT["c"], X=BIT["x"], Y=BIT["y"], Z=BIT["z"],
              LP=BIT["x"], MP=BIT["y"], HP=BIT["z"], LK=BIT["a"], MK=BIT["b"], HK=BIT["c"], P=BIT["x"], K=BIT["a"])
BUTTON["3P"] = BIT["x"] + BIT["y"] + BIT["z"]
BUTTON["3K"] = BIT["a"] + BIT["b"] + BIT["c"]
BUTTON["2P"] = BIT["x"] + BIT["y"]
BUTTON["2K"] = BIT["a"] + BIT["b"]
UNSUPPORTED = "QFD QBU QUF QBD QFU QUB HUF HUB FDF FUB FUF FDB DSF DSB TAP".split()
SUPER_WORDS = "super hyper desperation ultimate fatal critical supreme overdrive climax dream max".split()

TOKENS = []
for k in DIR:
    TOKENS += [("_" + k, "dir", k), ("~" + k, "hold", k)]
for k in MOTION:
    TOKENS.append(("_" + k, "motion", k))
for k, v in BUTTON.items():
    TOKENS.append(("^" + k, "button", v))
TOKENS += [("_+", "simul", 0), ("_.", "ignore", 0), ("_-", "ignore", 0), ("_!", "ignore", 0), ("_AIR", "air", 0),
           ("_^", "air", 0), ("_=", "crouch", 0), ("_MAX", "flag", "super"), ("_EX", "flag", "ex"),
           ("_XFF", "bad", "dash"), ("_XBB", "bad", "dash"), ("^S", "bad", "start"), ("^M", "bad", "menu"), ("^W", "bad", "w")]
TOKENS += [("_" + u, "bad", u) for u in UNSUPPORTED]
TOKENS.sort(key=lambda t: -len(t[0]))


def normalize(steps):
    """Same as movelist.lua M.normalize: a button after a motion is pressed on its own, and a repeated direction is
    released for 2 frames in between."""
    out, ndir = [], 0
    for bits, hold in steps:
        d = bits % 16
        btn = bits - d
        prev = out[-1] if out else None
        if btn and d and ndir >= 2 and prev and prev[0] == d:
            bits, d = btn, 0
        if prev and d and prev[0] % 16 == d:
            out.append([0, 2])
        out.append([bits, hold])
        if btn:
            ndir = 0
        elif d:
            ndir += 1
    return out


def signature(steps):
    """What the inputs are, independent of hold lengths (same as movelist.lua M.signature)."""
    return ";".join("%d%s" % (b, "c" if (b < 16 and h >= 10) else "") for b, h in normalize(steps) if b)


def token_at(line, i):
    for t, kind, val in TOKENS:
        if line.startswith(t, i):
            nxt = line[i + len(t):i + len(t) + 1]
            if not nxt.islower():
                return len(t), kind, val
    return None


def parse_command(cmd, mh, bh, cf):
    steps, simul, air, crouch, flag, bad = [], False, False, False, None, None
    nmotion = nbutton = ndir = 0
    i = 0
    while i < len(cmd):
        t = token_at(cmd, i)
        if not t:
            i += 1
            continue
        n, kind, val = t
        i += n
        if kind == "dir":
            if simul and steps:
                steps[-1][0] |= DIR[val]
            else:
                steps.append([DIR[val], mh])
                ndir += 1
            simul = False
        elif kind == "motion":
            for d in MOTION[val]:
                steps.append([DIR[d], mh])
            ndir += len(MOTION[val]); nmotion += 1; simul = False
        elif kind == "hold":
            steps.append([DIR[val], cf]); ndir += 1; nmotion += 1; simul = False
        elif kind == "button":
            if simul and steps:
                steps[-1] = [steps[-1][0] | val, bh]
            elif ndir == 1 and steps:
                steps[-1] = [steps[-1][0] | val, bh]
            elif ndir >= 2 and steps:
                steps.append([steps[-1][0] | val, bh])
            else:
                steps.append([val, bh])
            nbutton += 1; ndir = 0; simul = False
        elif kind == "simul":
            simul = True
        elif kind == "air":
            air = True
        elif kind == "crouch":
            crouch = True
        elif kind == "flag":
            flag = val
        elif kind == "bad":
            bad = bad or val
    if crouch and steps:
        steps[-1][0] |= BIT["D"]
    steps = normalize(steps)
    return dict(steps=steps, air=air, flag=flag, bad=bad, nmotion=nmotion, nbutton=nbutton)


def slug(s):
    s = re.sub(r"[^0-9a-z]+", "_", s.lower()).strip("_")
    return (s or "move")[:24]


def read_movelist(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "shift_jis", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1", "replace")


def parse(text, mh=2, bh=3, cf=40):
    out = dict(moves=[], unsupported=[], lines=0)
    seen, heading = {}, None
    for raw in re.split(r"[\r\n]+", text):
        if not raw:
            continue
        out["lines"] += 1
        line = re.sub(r"(\s)#[0-9a-fA-F]{6}", r"\1", raw)
        line = re.sub(r"^#[0-9a-fA-F]{6}", "", line)
        line = re.sub(r"\s/\s", " ", line)
        first = None
        for i, c in enumerate(line):
            if c in "_^~" and token_at(line, i) and (i == 0 or re.match(r"[\s!-/:-@\[-`{-~]", line[i - 1])):
                first = i
                break
        if first is None:
            if line.strip():
                heading = line.strip()
            continue
        name = line[:first].replace("\t", " ").strip()
        cmd = line[first:]
        if not name:
            name = heading or "move"
        mv = parse_command(cmd, mh, bh, cf)
        lname = (name + " " + re.sub(r"[_^~A-Z0-9+.\-!=]", "", cmd)).lower()
        if mv["nbutton"] == 0:
            continue
        if mv["bad"]:
            out["unsupported"].append((name, mv["bad"]))
            continue
        cat = "normal"
        if mv["nmotion"] >= 1 or len(mv["steps"]) >= 3:
            cat = "special"
        if "throw" in lname or "grab" in lname:
            cat = "throw"
        if mv["flag"] == "super" or mv["nmotion"] >= 2:
            cat = "super"
        if any(w in lname for w in SUPER_WORDS):
            cat = "super"
        mid = "ml_" + slug(name)
        seen[mid] = seen.get(mid, 0) + 1
        if seen[mid] > 1:
            mid += str(seen[mid])
        out["moves"].append(dict(id=mid, name=name, steps=[tuple(s) for s in mv["steps"]], cat=cat, air=mv["air"]))
    return out


def describe_step(bits):
    names = [k for k, v in (("U", 1), ("D", 2), ("B", 4), ("F", 8), ("a", 16), ("b", 32), ("c", 64), ("x", 128), ("y", 256), ("z", 512)) if bits & v]
    return "+".join(names) or "(neutral)"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    r = parse(read_movelist(sys.argv[1]))
    print("%d lines, %d usable moves, %d unusable" % (r["lines"], len(r["moves"]), len(r["unsupported"])))
    for m in r["moves"]:
        print("  %-22s %-8s%s  %s" % (m["name"], m["cat"], " (air)" if m["air"] else "", ", ".join(describe_step(b) for b, _ in m["steps"])))
    for n, why in r["unsupported"]:
        print("  cannot use: %s (%s)" % (n, why))
