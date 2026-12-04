#!/usr/bin/env python3
"""Adaptive AI - character scanner.

Reads a MUGEN / Ikemen GO character (.def, .cmd, .cns/.st, .air) and writes a compact move database
(save/adaptive_ai_<key>.scan) that the AI loads to skip the slow "try every input and see" phase:
exact inputs, stance, meter cost, state number, startup / reach / damage, and which moves cancel into which.

    python tools/aai_scan.py "path/to/Ikemen GO"            scan every character in chars/
    python tools/aai_scan.py chars/kfm/kfm.def --list       scan one character and print its moves
    python tools/aai_scan.py "path/to/Ikemen GO" --out save

The idea (static analysis of the character's own files) follows the approach of the MUGEN Enhanced AI
Generator, but instead of writing code into the character it only *reads* it and never modifies a file.
"""
import argparse
import glob
import os
import re
import sys

BIT = dict(U=1, D=2, B=4, F=8, a=16, b=32, c=64, x=128, y=256, z=512, s=1024)
DIRS = {"U": 1, "D": 2, "B": 4, "F": 8, "DB": 6, "DF": 10, "UB": 5, "UF": 9}
FORMAT = "AAIS1"


# ------------------------------------------------------------------ helpers shared with the Lua engine
def _ascii_lower(s):
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def safe_name(s):
    """Same as util.lua U.safe_name: ASCII-lowercase, [a-z0-9_-] kept, other ASCII -> '_', bytes >127 -> hex."""
    out = []
    for b in _ascii_lower(str(s)).encode("utf-8"):
        ch = chr(b)
        if b >= 128:
            out.append("%02x" % b)
        elif ch.isalnum() or ch in "_-":
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)[:80]


def name_hash(s):
    """24-bit hash, identical to util.lua U.name_hash."""
    h = 5381
    for b in s.encode("utf-8"):
        h = (h * 33 + b) % 4294967296
    return "%06x" % (h % 16777216)


def char_keys(def_path):
    """(key, legacy_key) exactly like util.lua U.char_key. Plain names keep 'folder_file'; names that would be
    flattened (spaces, dots, accents...) get '-<hash>' so look-alike characters never share a profile or scan."""
    p = def_path.replace("\\", "/")
    parts = [x for x in p.split("/") if x]
    folder, fname = (parts[-2], parts[-1]) if len(parts) >= 2 else ("", parts[-1])
    fname = re.sub(r"\.def$", "", fname, flags=re.I)
    plain = safe_name(folder + "_" + fname)
    legacy = safe_name(folder.lower() + "_" + fname.lower())
    if re.fullmatch(r"[A-Za-z0-9_\-]*", folder + fname) and len(folder) + len(fname) < 79:
        return plain, legacy
    return plain[:70] + "-" + name_hash(_ascii_lower(folder + "/" + fname)), legacy


def char_key(def_path):
    return char_keys(def_path)[0]


def def_id(def_path):
    """'folder/file' (ASCII-lowercased, without .def): stored in every scan so the engine can refuse a scan that
    belongs to a different character with a similar name."""
    parts = [x for x in def_path.replace("\\", "/").split("/") if x]
    folder, fname = (parts[-2], parts[-1]) if len(parts) >= 2 else ("", parts[-1])
    return _ascii_lower(folder + "/" + re.sub(r"\.def$", "", fname, flags=re.I))


def enc(s):
    """Percent-encode like persist.lua's enc(): keep [A-Za-z0-9_-], everything else as %xx per UTF-8 byte."""
    return "".join(chr(b) if (b < 128 and (chr(b).isalnum() or chr(b) in "_-")) else "%%%02x" % b for b in str(s).encode("utf-8"))


def read_text(path):
    raw = open(path, "rb").read()
    for e in ("utf-8-sig", "cp932", "cp1252"):
        try:
            return raw.decode(e)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def strip_comment(line):
    out, q = [], False
    for ch in line:
        if ch == '"':
            q = not q
        if ch == ";" and not q:
            break
        out.append(ch)
    return "".join(out).strip()


def sections(text):
    """[(header_lowercase, [(key_lowercase, value), ...])] in file order."""
    res, cur = [], None
    for raw in text.splitlines():
        line = strip_comment(raw)
        if not line:
            continue
        if line.startswith("[") and "]" in line:
            cur = (line[1:line.index("]")].strip().lower(), [])
            res.append(cur)
        elif cur is not None and "=" in line:
            k, v = line.split("=", 1)
            cur[1].append((k.strip().lower(), v.strip()))
    return res


def first_int(v, default=None):
    m = re.search(r"-?\d+", str(v))
    return int(m.group(0)) if m else default


def first_float(v, default=None):
    m = re.search(r"-?\d+(\.\d+)?", str(v))
    return float(m.group(0)) if m else default


# ------------------------------------------------------------------ command strings -> input steps
def command_steps(raw, charge_default=40):
    """MUGEN command string -> list of (bits, kind, n)  kind: d = direction held, b = button, c = charge n frames.
    Returns [] for commands without any button (walking, running, holds)."""
    elems = [e.strip() for e in raw.split(",") if e.strip()]
    steps, nbutton = [], 0
    for e in elems:
        e = e.lstrip(">")
        charge = None
        m = re.match(r"^~(\d+)(.*)$", e)
        if m:
            charge, e = int(m.group(1)), m.group(2)
        e = e.lstrip("~/$%>")
        bits, btn = 0, 0
        for tok in e.split("+"):
            tok = tok.strip().lstrip("~/$%>")
            if tok in DIRS:
                bits |= DIRS[tok]
            elif tok in ("a", "b", "c", "x", "y", "z", "s"):
                btn |= BIT[tok]
            elif tok in ("A", "B", "C", "X", "Y", "Z"):   # some old files capitalise buttons
                btn |= BIT[tok.lower()]
            elif tok in ("L", "R"):
                bits |= DIRS["B" if tok == "L" else "F"]
        if btn:
            nbutton += 1
        steps.append((bits, btn, charge))
    if not nbutton:
        return []
    out, ndir = [], 0
    for bits, btn, charge in steps:
        if charge is not None and bits and not btn:
            out.append((bits, "c", min(90, max(10, charge + 3))))
            ndir += 1
        elif bits and not btn:
            out.append((bits, "d", 0))
            ndir += 1
        elif btn:
            if bits:                                   # direction + button in one element
                out.append((bits | btn, "b", 0))
            elif ndir == 1 and out and out[-1][1] == "d":   # single direction then button = held together
                out[-1] = (out[-1][0] | btn, "b", 0)
            elif ndir >= 2 and out:                    # motion: last direction stays held while the button is hit
                out.append((out[-1][0] | btn, "b", 0))
            else:
                out.append((btn, "b", 0))
            ndir = 0
    return out[:14]


def steps_str(steps):
    return ",".join("%d%s%s" % (b, k, n if k == "c" else "") for b, k, n in steps)


# ------------------------------------------------------------------ [Command] and State -1
def parse_commands(secs):
    cmds = {}
    for head, kv in secs:
        if head != "command":
            continue
        d = dict(kv)
        name = d.get("name", "").strip().strip('"').lower()
        if name:
            cmds[name] = d.get("command", "")
    return cmds


RE_CMD = re.compile(r'(?<![!\w.])command\s*=\s*"([^"]+)"', re.I)
RE_ST = re.compile(r"statetype\s*(!?=)\s*([SCAL])", re.I)
RE_POWER = re.compile(r"(?<![\w.])power\s*(>=|>)\s*(\d+)", re.I)
RE_STNO = re.compile(r"(?<![\w.])stateno\s*=\s*(\d+)", re.I)
RE_STNO_RANGE = re.compile(r"(?<![\w.])stateno\s*=\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]", re.I)
RE_CONTACT = re.compile(r"(?<![\w.!])(movecontact|movehit|moveguarded)\b", re.I)


def groups_of(params):
    """Split one [State ...] block into trigger groups (triggerall lines + each triggerN)."""
    allt, num = [], {}
    for k, v in params:
        if k == "triggerall":
            allt.append(v)
        else:
            m = re.match(r"trigger(\d+)$", k)
            if m:
                num.setdefault(int(m.group(1)), []).append(v)
    if not num:
        return [allt] if allt else []
    return [allt + lines for _, lines in sorted(num.items())]


def analyse_group(lines):
    text = " && ".join(lines)
    cmds = RE_CMD.findall(text)
    pos = {m.group(2).upper() for m in RE_ST.finditer(text) if m.group(1) == "="}
    neg = {m.group(2).upper() for m in RE_ST.finditer(text) if m.group(1) == "!="}
    explicit = bool(pos or neg)
    stance = pos or ({"S", "C", "A"} - neg)
    stance = stance & {"S", "C", "A"} or {"S"}
    power = 0
    for m in RE_POWER.finditer(text):
        power = max(power, int(m.group(2)) + (1 if m.group(1) == ">" else 0))
    stnos = {int(x) for x in RE_STNO.findall(text)}
    ranges = [(int(lo), int(hi)) for lo, hi in RE_STNO_RANGE.findall(text)]
    return dict(cmds=cmds, stance="".join(c for c in "SCA" if c in stance), explicit=explicit, power=power, stnos=stnos,
                ranges=ranges, contact=bool(RE_CONTACT.search(text)))


def parse_state_minus1(secs):
    """-> list of dicts: {to, cmds, stance, power, from(set), contact}"""
    out = []
    for head, kv in secs:
        if not re.match(r"^state\s+-1\b", head):
            continue
        d = dict(kv)
        if d.get("type", "").lower() not in ("changestate", "selfstate"):
            continue
        to = first_int(d.get("value", ""))
        if to is None or not re.fullmatch(r"\s*\d+\s*", d.get("value", "")):
            continue
        for g in groups_of(kv):
            a = analyse_group(g)
            if a["cmds"]:
                out.append(dict(to=to, **a))
    return out


# ------------------------------------------------------------------ states (.cns / .st / .cmd)
def parse_states(secs):
    states, cur = {}, None
    for head, kv in secs:
        m = re.match(r"^statedef\s+(-?\d+)", head)
        if m:
            cur = int(m.group(1))
            states[cur] = dict(params=dict(kv), ctrls=[])
            continue
        m = re.match(r"^state\s+(-?\d+)", head)
        if m and int(m.group(1)) in states:
            states[int(m.group(1))]["ctrls"].append(kv)
    return states


def state_facts(st, states, depth=0):
    """Attack facts of one state: hitdef, power, projectile/helper, cancels."""
    f = dict(anim=first_int(st["params"].get("anim", "")), hitdefs=0, damage=None, attr="", guardflag="", hitflag="",
             cost=0, gain=0, proj=False, reversal=False, throw=False, cancels=[], getpower=None)
    pa = first_int(st["params"].get("poweradd", ""))
    if pa is not None and pa < 0:
        f["cost"] = -pa
    for kv in st["ctrls"]:
        d = dict(kv)
        t = d.get("type", "").lower()
        if t == "hitdef":
            f["hitdefs"] += 1
            if f["damage"] is None:
                f["damage"] = first_int(d.get("damage", ""), 0)
                f["attr"] = d.get("attr", "").replace(" ", "").upper()
                f["guardflag"] = d.get("guardflag", "").upper()
                f["hitflag"] = d.get("hitflag", "").upper()
                f["getpower"] = first_int(d.get("getpower", ""))
            if "p2stateno" in d or "p1stateno" in d:
                f["throw"] = True
        elif t == "reversaldef":
            f["reversal"] = True
        elif t == "poweradd":
            v = first_int(d.get("value", ""))
            if v is not None:
                if v < 0:
                    f["cost"] = max(f["cost"], -v)
                else:
                    f["gain"] = max(f["gain"], v)
        elif t == "projectile":
            f["proj"] = True
        elif t == "helper" and depth == 0:
            hs = first_int(d.get("stateno", ""))
            if hs is not None and hs in states and states[hs] is not st:
                sub = state_facts(states[hs], states, 1)
                if sub["hitdefs"]:
                    f["proj"] = True
                    if f["damage"] is None:
                        f["damage"], f["attr"], f["guardflag"] = sub["damage"], sub["attr"], sub["guardflag"]
                        f["hitdefs"] = max(f["hitdefs"], 1)
        elif t in ("targetbind", "targetstate"):
            f["throw"] = True
        elif t == "changeanim" and f["anim"] is None:
            f["anim"] = first_int(d.get("value", ""))
        elif t == "changestate":
            to = first_int(d.get("value", ""))
            if to is None or not re.fullmatch(r"\s*\d+\s*", d.get("value", "")):
                continue
            for g in groups_of(kv):
                a = analyse_group(g)
                if a["cmds"] and a["contact"]:
                    f["cancels"].append((to, a["cmds"]))
    return f


# ------------------------------------------------------------------ .air
def parse_air(text):
    actions, cur = {}, None
    c1d, c1, def1 = [], [], True
    for raw in text.splitlines():
        line = strip_comment(raw)
        if not line:
            continue
        m = re.match(r"^\[\s*begin\s+action\s+(-?\d+)", line, re.I)
        if m:
            cur = int(m.group(1))
            actions[cur] = []
            c1d, c1, def1 = [], [], True
            continue
        if cur is None:
            continue
        low = line.lower()
        if low.startswith("clsn1default"):
            c1d, kind = [], "d"
            continue
        if low.startswith("clsn1:"):
            c1, def1 = [], False
            continue
        m = re.match(r"^clsn1\[\d+\]\s*=\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)", line, re.I)
        if m:
            box = [int(m.group(i)) for i in range(1, 5)]
            (c1 if not def1 else c1d).append(box)
            continue
        m = re.match(r"^clsn1\[\d+\]\s*=", line, re.I)
        if m:
            continue
        if line[0].isdigit() or line[0] == "-":
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 5 and re.fullmatch(r"-?\d+", parts[4]):
                flip = parts[5].lower() if len(parts) > 5 else ""
                boxes = list(c1) if not def1 else list(c1d)
                actions[cur].append(dict(time=int(parts[4]), boxes=boxes, flip="h" in flip))
                c1, def1 = [], True
    return actions


def anim_facts(frames, xscale=1.0):
    if not frames:
        return None
    startup = total = active = 0
    seen = False
    ended = False
    rf = rb = y1 = y2 = None
    for f in frames:
        t = f["time"]
        if t < 0:
            t = 0
        total += t
        if f["boxes"]:
            seen = True
            if not ended:
                active += t
            for l, tp, r, bt in f["boxes"]:
                x1, x2 = min(l, r), max(l, r)
                if f["flip"]:
                    x1, x2 = -x2, -x1
                rf = x2 if rf is None else max(rf, x2)
                rb = x1 if rb is None else min(rb, x1)
                y1 = min(tp, bt) if y1 is None else min(y1, tp, bt)
                y2 = max(tp, bt) if y2 is None else max(y2, tp, bt)
        else:
            if seen:
                ended = True
            elif not seen:
                startup += t
    if not seen:
        return None
    return dict(su=startup + 1, act=active, total=total, rf=int(rf * xscale), rb=int(rb * xscale), y1=int(y1), y2=int(y2))


# ------------------------------------------------------------------ whole character
def find_files(def_path):
    base = os.path.dirname(def_path)
    secs = sections(read_text(def_path))
    files = {}
    for head, kv in secs:
        if head == "files":
            files = dict(kv)
    def res(name):
        if not name:
            return None
        p = os.path.join(base, name.strip().strip('"').replace("\\", os.sep))
        if os.path.exists(p):
            return p
        low = os.path.basename(p).lower()
        d = os.path.dirname(p)
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.lower() == low:
                    return os.path.join(d, fn)
        return None
    cmd = res(files.get("cmd"))
    cns = res(files.get("cns"))
    sts = [res(files.get("st%d" % i)) for i in range(10)] + [res(files.get("st"))]
    airs = res(files.get("anim"))
    info = {}
    for head, kv in secs:
        if head == "info":
            info = dict(kv)
    return dict(cmd=cmd, cns=cns, st=[p for p in sts if p], air=airs, name=info.get("displayname", info.get("name", "")).strip('"'))


AI_TRIGGER_RE = re.compile(r"\bailevelf?\b", re.I)
AI_COMMAND_RE = re.compile(r'^\s*name\s*=\s*"?\s*(ai|cpu|com)[\s_-]*\d*\s*"?\s*(;.*)?$', re.I | re.M)


def native_ai_info(f):
    """How much built-in CPU code the character has: AILevel checks and AI-activation commands (old-style AI patches)."""
    trig = cmds = 0
    for p in [f.get("cmd"), f.get("cns")] + list(f.get("st") or []):
        if not p:
            continue
        try:
            text = read_text(p)
        except OSError:
            continue
        lines = [strip_comment(ln) for ln in text.splitlines()]
        trig += sum(len(AI_TRIGGER_RE.findall(ln)) for ln in lines)
        if p == f.get("cmd"):
            cmds += len(AI_COMMAND_RE.findall(text))
    return trig, cmds


def scan_character(def_path):
    """-> dict(meta, moves, edges, notes)"""
    f = find_files(def_path)
    notes = []
    if not f["cmd"]:
        notes.append("no .cmd file found")
    cmd_secs = sections(read_text(f["cmd"])) if f["cmd"] else []
    commands = parse_commands(cmd_secs)
    m1 = parse_state_minus1(cmd_secs)
    states = parse_states(cmd_secs)
    consts = dict(life=1000, xscale=1.0, front=16)
    if not f["cns"]:
        notes.append("no .cns file found: damage and costs may be missing")
    for p in [f["cns"]] + f["st"]:
        if not p:
            continue
        secs = sections(read_text(p))
        for head, kv in secs:
            d = dict(kv)
            if head == "data" and "life" in d:
                consts["life"] = first_int(d["life"], 1000)
            if head == "size":
                if "xscale" in d:
                    consts["xscale"] = first_float(d["xscale"], 1.0)
                if "ground.front" in d:
                    consts["front"] = first_int(d["ground.front"], 16)
        for no, st in parse_states(secs).items():
            if no not in states or not states[no]["ctrls"]:
                states[no] = st
    air = parse_air(read_text(f["air"])) if f["air"] else {}
    if f["air"] is None:
        notes.append("no animation (.air) file found: reach and timing unknown")

    # one move per (command, target state); a neutral start beats a cancel-only start
    moves, by_key = [], {}
    for g in m1:
        names = g["cmds"]
        steps_list = [(n, command_steps(commands.get(n.lower(), ""))) for n in names]
        primary = max(steps_list, key=lambda x: len(x[1]))
        if not primary[1]:
            continue                                   # walking / holds / no button
        steps = list(primary[1])
        for n, st in steps_list:                       # "holddown + x" style combinations
            raw = commands.get(n.lower(), "")
            if n is not primary[0] and not st and re.fullmatch(r"\s*/?\$?[UDBF]\s*", raw):
                bits = DIRS[re.sub(r"[^UDBF]", "", raw)]
                b, k, c = steps[-1]
                steps[-1] = (b | bits, k, c)
        neutral = not g["stnos"] and not g["ranges"] and not g["contact"]
        key = (primary[0].lower(), g["to"])
        if key in by_key:
            mv = by_key[key]
            if g["explicit"]:
                if mv["explicit"]:
                    mv["stance"] = "".join(sorted(set(mv["stance"]) | set(g["stance"])))
                else:
                    mv["stance"], mv["explicit"] = g["stance"], True
            mv["cost"] = min(mv["cost"], g["power"]) if mv["cost"] and g["power"] else max(mv["cost"], g["power"])
            if neutral:
                mv["co"] = 0
            continue
        mv = dict(cmd=primary[0], state=g["to"], steps=steps, stance=g["stance"] if g["explicit"] else "S",
                  explicit=g["explicit"], cost=g["power"], co=0 if neutral else 1)
        by_key[key] = mv
        moves.append(mv)

    from collections import Counter
    name_count = Counter(re.sub(r"[^a-z0-9]+", "_", m["cmd"].lower()).strip("_") for m in moves)
    ids = set()
    kept = []
    for mv in moves:
        st = states.get(mv["state"])
        if not st:
            continue
        fx = state_facts(st, states)
        if not (fx["hitdefs"] or fx["reversal"] or fx["proj"]):
            continue                                   # taunt, charge, transformation...: not an attack
        mv["cost"] = max(mv["cost"], fx["cost"])
        a = anim_facts(air.get(fx["anim"], []), consts["xscale"]) if fx["anim"] is not None else None
        if a:
            mv.update(a)
        dmg = fx["damage"] or 0
        mv["dmg"] = round(dmg / max(1, consts["life"]), 4)
        mv["hits"] = fx["hitdefs"]
        mv["proj"] = 1 if fx["proj"] else 0
        mv["anim"] = fx["anim"] if fx["anim"] is not None else -1
        mv["gain"] = fx["getpower"] if fx["getpower"] is not None else 0
        attr2 = fx["attr"].split(",")[1] if "," in fx["attr"] else ""
        is_throw = fx["throw"] or "T" in attr2 or "throw" in mv["cmd"].lower() or "grab" in mv["cmd"].lower()
        nmotion = sum(1 for _, k, _n in mv["steps"] if k in ("d", "c"))
        if mv["cost"] >= 1000 or attr2.startswith("H"):
            cat = "super"
        elif is_throw:
            cat = "throw"
        elif nmotion >= 2 or any(k == "c" for _, k, _n in mv["steps"]) or mv["cost"] > 0:
            cat = "special"
        else:
            cat = "normal"
        mv["cat"] = cat
        # anti-air: a ground move whose hitbox reaches clearly above head height
        mv["aa"] = 1 if ("S" in mv["stance"] and mv.get("y1") is not None and mv["y1"] <= -110 and not mv["proj"]) else 0
        slug = re.sub(r"[^a-z0-9]+", "_", mv["cmd"].lower()).strip("_") or "move"
        base = "sc_" + slug[:24] + ("_%d" % mv["state"] if name_count[slug] > 1 else "")
        mid, n = base, 1
        while mid in ids:
            n += 1
            mid = "%s_%d" % (base, n)
        ids.add(mid)
        mv["id"] = mid
        kept.append(mv)
        mv["_cancels"] = fx["cancels"]
    moves = kept

    # cancel routes: from-state -> to-state (never from a move to itself)
    state_ids = {}
    for mv in moves:
        state_ids.setdefault(mv["state"], mv)
    edges = set()
    for g in m1:
        if g["contact"]:
            to = g["to"]
            if to not in state_ids:
                continue
            frs = set(g["stnos"])
            for lo, hi in g["ranges"]:
                frs |= {sn for sn in state_ids if lo <= sn <= hi}
            if frs:
                for fr in frs:
                    if fr != to:
                        edges.add((fr, to))
            else:
                edges.add((-1, to))                      # cancels from any attack that connected
    for mv in moves:
        for to, cmds_ in mv["_cancels"]:
            if to in state_ids and to != mv["state"]:
                edges.add((mv["state"], to))
    for mv in moves:
        mv.pop("_cancels", None)
        mv.pop("explicit", None)
    notes.append("%d command(s), %d state(s), %d animation(s)" % (len(commands), len(states), len(air)))
    ai_trig, ai_cmds = native_ai_info(f)
    if ai_trig or ai_cmds:
        notes.append("built-in AI: %d AILevel check(s), %d AI-activation command(s) (see NativeAI.mode)" % (ai_trig, ai_cmds))
    else:
        notes.append("no built-in AI found")
    meta = dict(name=f["name"], life=consts["life"], front=consts["front"], xscale=consts["xscale"], def_path=def_path, nai=ai_trig + ai_cmds)
    meta.update(power_features(moves, edges, consts["life"]))
    return dict(meta=meta, moves=moves, edges=sorted(edges), notes=notes)


def power_features(moves, edges, life):
    """Rough strength indicators from the scan (compared across the roster by balance_priors):
    pb = burst (mean damage of the 3 strongest moves, share of a 1000-life bar), ps = fastest normal startup (frames),
    pc = cancel routes per move (combo potential), pp = projectiles, pl = own life / 1000."""
    dm = sorted(((m.get("dmg") or 0.0) for m in moves), reverse=True)
    top = dm[:3]
    su = sorted(m["su"] for m in moves if m.get("cat") == "normal" and m.get("su"))
    return dict(nm=len(moves), pb=round(sum(top) / len(top), 4) if top else 0.0, ps=su[0] if su else 0,
                pc=round(len(edges) / max(1, len(moves)), 3), pp=sum(1 for m in moves if m.get("proj")),
                pl=round((life or 1000) / 1000.0, 3))


def read_scan_meta(path):
    """The 'v' line of a .scan file as a dict (numbers converted)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for ln in f:
                if ln.startswith("v "):
                    out = {}
                    for part in ln.split()[1:]:
                        k, _, v = part.partition("=")
                        try:
                            out[k] = float(v)
                        except ValueError:
                            out[k] = v
                    return out
    except OSError:
        pass
    return {}


def balance_priors(metas):
    """{key: prior handicap} from scan meta dicts of the whole roster: characters whose scan looks stronger than the
    roster's average get a positive prior (held back), weaker ones a negative one (helped). Rough: a starting guess that
    real results replace once the character has fought enough (Balance.min_rounds)."""
    # a scan that found (almost) no moves says nothing about strength: leave that character out
    feats = {k: m for k, m in metas.items() if "pb" in m and float(m.get("nm", 0) or 0) >= 3}
    if len(feats) < 3:
        return {}

    def z(name, invert=False):
        vals = [float(m.get(name) or 0) for m in feats.values()]
        if name == "ps":   # 0 = unknown startup: use the roster median
            known = sorted(v for v in vals if v > 0)
            med = known[len(known) // 2] if known else 6
            vals = [v if v > 0 else med for v in vals]
        mu = sum(vals) / len(vals)
        sd = (sum((v - mu) ** 2 for v in vals) / len(vals)) ** 0.5
        if sd < 1e-9 * max(1.0, abs(mu)):   # everyone the same on this feature
            return {k: 0.0 for k in feats}
        return {k: ((mu - v) if invert else (v - mu)) / sd for k, v in zip(feats, vals)}

    parts = [(z("pb"), 0.4), (z("pc"), 0.25), (z("ps", invert=True), 0.15), (z("pl"), 0.1), (z("pp"), 0.1)]
    out = {}
    for k in feats:
        score = sum(w * zz[k] for zz, w in parts)
        out[k] = round(max(-0.5, min(0.5, 0.3 * score)), 2)
    return out


# ------------------------------------------------------------------ output
def write_scan(scan, path):
    L = [FORMAT, "v name=%s life=%d front=%d def=%s" % (enc(scan["meta"]["name"] or "?"), scan["meta"]["life"], scan["meta"]["front"],
                                                        enc(def_id(scan["meta"].get("def_path", "")))) if scan["meta"].get("def_path") else
         "v name=%s life=%d front=%d" % (enc(scan["meta"]["name"] or "?"), scan["meta"]["life"], scan["meta"]["front"])]
    if scan["meta"].get("nai") is not None:
        L[1] += " nai=%d" % scan["meta"]["nai"]
    for k in ("nm", "pb", "ps", "pc", "pp", "pl"):
        if scan["meta"].get(k) is not None:
            L[1] += " %s=%s" % (k, scan["meta"][k])
    for mv in scan["moves"]:
        fields = ["state=%d" % mv["state"], "cat=%s" % mv["cat"], "stance=%s" % mv["stance"], "cost=%d" % mv["cost"],
                  "co=%d" % mv.get("co", 0), "steps=%s" % steps_str(mv["steps"]), "cmd=%s" % enc(mv["cmd"])]
        for k in ("su", "act", "total", "rf", "rb", "y1", "y2", "hits", "proj", "aa", "anim", "gain"):
            if mv.get(k) is not None:
                fields.append("%s=%s" % (k, mv[k]))
        fields.append("dmg=%s" % mv.get("dmg", 0))
        L.append("s %s %s" % (mv["id"], " ".join(fields)))
    for fr, to in scan["edges"]:
        L.append("e %s %d" % ("*" if fr < 0 else fr, to))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")


def find_defs(root):
    """A .def file, a chars/ folder, or an Ikemen GO folder -> list of character .def files."""
    if os.path.isfile(root):
        return [root]
    chars = os.path.join(root, "chars")
    base = chars if os.path.isdir(chars) else root
    defs = []
    for d in sorted(os.listdir(base)):
        folder = os.path.join(base, d)
        if os.path.isdir(folder):
            for fn in sorted(os.listdir(folder)):
                if fn.lower().endswith(".def"):
                    p = os.path.join(folder, fn)
                    try:
                        if any(h == "files" for h, _ in sections(read_text(p))):
                            defs.append(p)
                    except OSError:
                        pass
    return defs


def scan_all(root, out_dir, prefix="adaptive_ai_", log=print):
    results, used = [], {}
    for dp in find_defs(root):
        key = char_key(dp)
        if key in used:      # practically impossible now; never let two characters write the same file
            results.append(dict(key=key, def_path=dp, scan=None, error="same key as %s" % used[key]))
            log("%-34s SKIPPED: same key as %s (would overwrite its scan)" % (key, used[key]))
            continue
        used[key] = dp
        try:
            scan = scan_character(dp)
            write_scan(scan, os.path.join(out_dir, prefix + key + ".scan"))
            results.append(dict(key=key, def_path=dp, scan=scan, error=None))
            log("%-34s %3d attack(s), %2d special/super, %3d cancel route(s)" % (key, len(scan["moves"]),
                sum(1 for m in scan["moves"] if m["cat"] in ("special", "super")), len(scan["edges"])))
        except Exception as e:                      # one broken character never stops the batch
            results.append(dict(key=key, def_path=dp, scan=None, error=str(e)))
            log("%-34s FAILED: %s" % (key, e))
    return results


def describe(mv):
    names = {1: "U", 2: "D", 4: "B", 8: "F", 16: "a", 32: "b", 64: "c", 128: "x", 256: "y", 512: "z", 1024: "s"}
    def one(b, k, n):
        s = "+".join(names[v] for v in sorted(names) if b & v) or "-"
        return s + (" (hold %d)" % n if k == "c" else "")
    return ", ".join(one(*s) for s in mv["steps"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="Ikemen GO folder, a chars folder, or one character .def")
    ap.add_argument("--out", default=None, help="where to write .scan files (default: <Ikemen GO folder>/save)")
    ap.add_argument("--list", action="store_true", help="print every detected move")
    a = ap.parse_args()
    root = a.path
    out = a.out or os.path.join(root if os.path.isdir(root) else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(root)))), "save")
    res = scan_all(root, out)
    if a.list:
        for r in res:
            if r["scan"]:
                print("\n== %s" % r["key"])
                for mv in r["scan"]["moves"]:
                    print("  %-18s %-8s st=%-4d stance=%-3s cost=%-5d su=%-3s reach=%-4s dmg=%.1f%%  %s%s" % (
                        mv["id"], mv["cat"], mv["state"], mv["stance"], mv["cost"], mv.get("su", "?"), mv.get("rf", "?"),
                        mv["dmg"] * 100, describe(mv), "  [cancel only]" if mv.get("co") else ""))
    if a.list:
        for r in res:
            if r["scan"] and r["scan"]["edges"]:
                print("  cancel routes of %s: %s" % (r["key"], ", ".join("%s->%d" % ("any" if f < 0 else f, t) for f, t in r["scan"]["edges"])))
    print("\n%d character(s) scanned, %d failed. Files written to %s" % (sum(1 for r in res if r["scan"]), sum(1 for r in res if r["error"]), out))


if __name__ == "__main__":
    main()
