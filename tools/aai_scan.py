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
import math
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


RE_ZSS_HINT = re.compile(r"(?im)^\s*(?:ignorehitpause\s+|persistent\s*\(\s*\d+\s*\)\s+)*(?:if\b[^\n]*\{|[a-z_][a-z0-9_.]*\s*\{)")


def is_zss(text):
    """ZSS (Ikemen's brace syntax) rather than CNS: controllers written as name{...} / if ... {...}, no 'type =' lines."""
    return bool(RE_ZSS_HINT.search(text)) and not re.search(r"(?im)^\s*type\s*=", text)


def zss_sections(text):
    """A ZSS file in the same shape as sections() gives for CNS: [("statedef N", params), ("state N, zss", kv), ...].
    Every controller becomes one state section whose `triggerall` lines are the conditions of the `if`s around it
    (an `else` branch keeps only the outer ones), so the CNS analysis applies unchanged.
    [Function ...] blocks are skipped; let / call / for / switch bodies are walked with the conditions they sit in."""
    # comments: '#' to the end of the line, outside strings
    lines = []
    for ln in text.splitlines():
        out, q = [], False
        for ch in ln:
            if ch == '"':
                q = not q
            if ch == "#" and not q:
                break
            out.append(ch)
        lines.append("".join(out))
    t = "\n".join(lines)
    res = []
    n = len(t)

    def match_close(i, op, cl):
        """index just past the bracket closing the one at t[i]"""
        depth, q = 0, False
        while i < n:
            ch = t[i]
            if ch == '"':
                q = not q
            elif not q:
                if ch == op:
                    depth += 1
                elif ch == cl:
                    depth -= 1
                    if depth == 0:
                        return i + 1
            i += 1
        return n

    def params_of(body):
        kv, depth, cur, q = [], 0, "", False
        for ch in body + ";":
            if ch == '"':
                q = not q
            if not q and ch in "([":
                depth += 1
            elif not q and ch in ")]":
                depth -= 1
            if not q and depth == 0 and ch in ";\n":
                part = cur.strip()
                cur = ""
                if not part:
                    continue
                m = re.match(r"^([a-z_][a-z0-9_.]*)\s*[:=]\s*(.*)$", part, re.I | re.S)
                if m:
                    kv.append((m.group(1).lower(), " ".join(m.group(2).split())))
                continue
            cur += ch
        return kv

    def block(i, end, conds, sno):
        prev = []                                     # conditions of the if / else-if chain being continued
        while i < end:
            m = re.compile(r"\s+|;").match(t, i)
            if m and m.end() > i:
                i = m.end()
                continue
            m = re.compile(r"(ignorehitpause|persistent\s*\(\s*\d+\s*\))\s*", re.I).match(t, i)
            if m:
                i = m.end()
                continue
            m = re.compile(r"else\s+if\b", re.I).match(t, i)
            if m or re.compile(r"if\b", re.I).match(t, i):
                chain = bool(m)
                j = m.end() if m else i + 2
                k = t.find("{", j, end)
                if k < 0:
                    return
                cond = " ".join(t[j:k].split())
                close = match_close(k, "{", "}")
                # (the conditions of earlier branches are not repeated negated: an input check inside a negation
                # would read as an input of this branch)
                block(k + 1, close - 1, conds + [cond], sno)
                prev = (prev if chain else []) + [cond]
                i = close
                continue
            m = re.compile(r"else\s*\{", re.I).match(t, i)
            if m:
                close = match_close(m.end() - 1, "{", "}")
                block(m.end(), close - 1, conds, sno)
                prev, i = [], close
                continue
            m = re.compile(r"(for|while|switch)\b[^{]*\{", re.I).match(t, i)
            if m:
                close = match_close(m.end() - 1, "{", "}")
                block(m.end(), close - 1, conds, sno)
                prev, i = [], close
                continue
            m = re.compile(r"(case\b[^:]*|default)\s*:", re.I).match(t, i)
            if m:
                i = m.end()
                continue
            m = re.compile(r"(let|call|break|continue)\b", re.I).match(t, i)
            if m:
                e = min([x for x in (t.find(";", i), t.find("\n", i)) if x >= 0] or [end])
                i = e + 1
                continue
            m = re.compile(r"([a-z_][a-z0-9_.]*)\s*\{", re.I).match(t, i)
            if m:
                close = match_close(m.end() - 1, "{", "}")
                kv = [("type", m.group(1))] + [("triggerall", c) for c in conds] + [("trigger1", "1")]
                res.append(("state %s, zss" % sno, kv + params_of(t[m.end():close - 1])))
                prev, i = [], close
                continue
            e = t.find("\n", i)                       # anything else: skip the line
            i = end if e < 0 else e + 1

    i = 0
    while True:
        m = re.compile(r"\[\s*(statedef|function)\b", re.I).search(t, i)
        if not m:
            break
        hclose = match_close(m.start(), "[", "]")
        header = t[m.start() + 1:hclose - 1]
        nxt = re.compile(r"\[\s*(statedef|function)\b", re.I).search(t, hclose)
        body_end = nxt.start() if nxt else n
        if m.group(1).lower() == "statedef":
            hm = re.match(r"\s*statedef\s+(-?\d+)\s*;?(.*)$", header, re.I | re.S)
            if hm:
                sno = hm.group(1)
                res.append(("statedef " + sno, params_of(hm.group(2))))
                block(hclose, body_end, [], sno)
        i = body_end
    return res


def sections(text):
    """[(header_lowercase, [(key_lowercase, value), ...])] in file order. ZSS files are converted (zss_sections)."""
    if is_zss(text):
        return zss_sections(text)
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
    m = re.search(r"-?(\d+(\.\d*)?|\.\d+)", str(v))      # (".8" is 0.8, not 8)
    return float(m.group(0)) if m else default


# ------------------------------------------------------------------ command strings -> input steps
def command_steps(raw, charge_default=40):
    """MUGEN command string -> list of (bits, kind, n)  kind: d = direction, b = button (+ any direction pressed with it),
    c = charge n frames. Returns [] for commands without any button (walking, running, holds).
    The inputs are the command's own, in order: after a motion the button is pressed on its own (`~D, DF, F, x` is
    D, DF, F, x - not ..., F+x), so nothing is added that could turn the move into another (holding D on `D, D, x`
    would make the character crouch). A direction is pressed together with the button only when the command says so:
    `F+x`, or a held direction (`/F, x`, `/$D` + x)."""
    elems = [e.strip() for e in raw.split(",") if e.strip()]
    steps, nbutton = [], 0
    for e in elems:
        e = e.lstrip(">")
        charge = None
        m = re.match(r"^~(\d+)(.*)$", e)
        if m:
            charge, e = int(m.group(1)), m.group(2)
        hold = e.lstrip("~$>").startswith("/")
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
        steps.append((bits, btn, charge, hold))
    if not nbutton:
        return []
    out = []
    for bits, btn, charge, hold in steps:
        if charge is not None and bits and not btn:
            out.append((bits, "c", min(90, max(10, charge + 3))))
        elif bits and not btn:
            out.append((bits, "h" if hold else "d", 0))
        elif btn and charge is not None and not bits:
            # `~30x`: hold the button 30 frames and let go (Gotengo's freeze ray, Reitou): held, then the release
            # comes by itself when the input ends (v4.2.2)
            out.append((btn, "c", min(90, max(10, charge + 3))))
        elif btn:
            if bits:                                   # direction + button in one element
                out.append((bits | btn, "b", 0))
            elif out and out[-1][1] == "h":            # held direction: still held when the button is hit
                out[-1] = (out[-1][0] | btn, "b", 0)
            else:
                out.append((btn, "b", 0))
    return [(b, "d" if k == "h" else k, n) for b, k, n in out][:14]


def steps_str(steps):
    return ",".join("%d%s%s" % (b, k, n if k == "c" else "") for b, k, n in steps)


# ------------------------------------------------------------------ [Command] and State -1
def parse_commands(secs):
    """name -> command string. MUGEN allows the same name several times (a full motion plus easier shortcuts, any of
    which triggers it); the longest one is kept, since it is the input the movelist shows and it works everywhere."""
    cmds = {}
    for head, kv in secs:
        if head != "command":
            continue
        d = dict(kv)
        name = d.get("name", "").strip().strip('"').lower()
        if not name:
            continue
        raw = d.get("command", "")
        old = cmds.get(name)
        if old is None or len(command_steps(raw)) > len(command_steps(old)) or \
                (len(command_steps(raw)) == len(command_steps(old)) and _up_early(old) and not _up_early(raw)):
            cmds[name] = raw
    return cmds


def _up_early(raw):
    """a motion that goes through up before its last direction: the character jumps before it is done (of the eight
    ways MASA writes a 360, prefer one that ends on up, so the button comes during the jump start)"""
    dirs = [t.strip().lstrip("~/$>0123456789") for t in raw.split(",")]
    dirs = [d for d in dirs if re.fullmatch(r"[UDBF]{1,2}", d)]
    return any("U" in d for d in dirs[:-1])


RE_CMD = re.compile(r'(?<![!\w.,])(?<!,\s)command\s*=\s*"([^"]+)"', re.I)
# input buffers: helper(ID), var(N) / root var(N) set from commands elsewhere (KOF-style "buffering" systems)
RE_HBUF = re.compile(r"(!\s*)?\(?\s*helper\s*\(\s*(\d+)\s*\)\s*,\s*var\s*\(\s*(\d+)\s*\)\s*(=\s*\[|=\s*0\b|<|>)?", re.I)
RE_HSYS = re.compile(r"(!\s*\(?\s*)?\(\s*helper\s*\(\s*(\d+)\s*\)\s*,\s*sysvar\s*\(\s*(\d+)\s*\)\s*\)\s*&\s*(\d+)", re.I)
RE_RBUF = re.compile(r"(?<![\w.,)])(!\s*)?var\s*\(\s*(\d+)\s*\)\s*(=\s*\[|=\s*0\b|<|>|:=)?", re.I)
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


def strip_ai_cond(text):
    """cond(AILevel..., a, b) / ifelse(AILevel..., a, b) -> b: the branch a human (and this mod, under NoAILevel) takes.
    Same for ifelse(map(cmd_reverse), a, b) (controls swapped when facing the other way): b is the normal case."""
    out, i, low = [], 0, text.lower()
    while True:
        m = re.compile(r"\b(cond|ifelse)\s*\(", re.I).search(text, i)
        if not m:
            out.append(text[i:])
            return "".join(out)
        j, depth, args, start = m.end(), 1, [], m.end()
        while j < len(text) and depth:
            ch = text[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if not depth:
                    args.append(text[start:j])
            elif ch == "," and depth == 1:
                args.append(text[start:j])
                start = j + 1
            j += 1
        if depth or len(args) != 3:
            out.append(text[i:m.end()])
            i = m.end()
            continue
        if re.search(r"ailevel|reverse|p2(body)?dist\s*x\s*<\s*0", args[0], re.I):
            pick = args[2]                             # the human / normal-facing branch
        elif re.search(r"command|numexplod|map\s*\(", args[1] + args[2], re.I):
            pick = args[1]                             # some mode switch: one branch, never both inputs at once
        else:
            out.append(text[i:m.end()])
            i = m.end()
            continue
        out.append(text[i:m.start()] + "(" + strip_ai_cond(pick) + ")")
        i = j


# POTS-style input maps: map(cmd_236p) / map(cmd_2363214kk) / map(cmd_root236pp) / map(cmd_cz), named in numpad notation
# 2: buttons no longer pressed with the last direction of a motion; 3: input maps / explod buffers, system moves (v3.8)
# 4: input choices in one ChangeState, idle hub states, self-damage (v3.11)
# 5: buttons pressed together, 360s ending on up, damage formulas, throw damage in target states (v3.12)
# 6: utility moves, variable gates (v3.17)
# 7: moves read in a hub state carry hub=<state> (only usable there: Ms. Marvel's Binary mode, v3.22)
# 8: a smaller mode (two buttons) whose moves come back to it is a hub too (v3.22.1)
# 9: a character's own tag system: team moves (cat=partner, ptr=tag|assist), no longer taken for evades (v3.23)
# 10: kh=1 - buttons read in a keyctrl helper (input buffer): AI level set to 0 for it (v3.24)
# 11: at=1 - the character's common states (stcommon) are add004's, with its tag system for Simul teams (v3.25)
# 12: ut=1 (+ utt / uta buttons) - Uno Tag System (type-R / -S / -K) patched into the character (v3.25.1)
# 13: bit-flag gates on variables, rq ops b / B / z (Link's items, v3.25.2)
# 14: pk=1 - the character offers a choice (style, items) in its intro: up / down, then Start (Reiko Hikari, v3.25.3)
# 15: dn=1 - attacks that hit an opponent lying down (hitflag D, v3.25.4)
# 16: a variable set only by the character's AI commands (AI1..AI31) is its AI switch, not an input buffer (v4.1.1)
# 17: ChangeState values like `var(7) := 3500`, hold-button commands, `triggerall = 0`; aiv = the built-in AI's
#     on/off variable (Kurumi Tokisaki, v4.1.2)
# 22: ChangeState values with a variable reset; command-code variables (Hoshino, Alt Eisen, v4.2.4)
# 21: hit-flag variables count as contact (Otika's characters, v4.2.3)
# 20: idle states whose moves are read in -1 are hubs (Kirbey's Gotengo, v4.2.2)
# 19: the built-in-AI switch written over a block's trigger lines (ZMR characters' var(59), v4.2.1)
# 18: follow-ups written in the command file (`command = "seoi" && stateno = 2010`: Kirbey's grapples, v4.1.3)
SCAN_VERSION = 22
RE_MAPCMD = re.compile(r"(!\s*)?\bmap\s*\(\s*\"?cmd_([a-z0-9]+)\"?\s*\)(\s*(:=|=\s*0\b))?", re.I)
# other characters keep a command's result in a map of the same name: map(qcf_x)
RE_MAPANY = re.compile(r"(!\s*)?\bmap\s*\(\s*\"?([a-z_][a-z0-9_]*)\"?\s*\)(\s*(:=|=\s*0\b))?", re.I)
# explod-based buffers (JustMorphPointman's EXPLODsive Buffering System and similar): NumExplod(90010006)
RE_NEXP = re.compile(r"(!\s*)?\bnumexplod\s*\(\s*(\d{6,})\s*\)(\s*=\s*0\b)?", re.I)
RE_NEXP_COUNT = re.compile(r"((?:if\s*else\s*\(\s*numexplod\s*\(\s*\d+\s*\)\s*,\s*1\s*,\s*0\s*\)\s*\+?\s*){2,})>=\s*(\d)", re.I)
NUMPAD = {"1": "DB", "2": "D", "3": "DF", "4": "B", "5": "", "6": "F", "7": "UB", "8": "U", "9": "UF"}


def numpad_command(tok):
    """'236p' -> 'D, DF, F, x'; '2363214kk' -> '..., a+b'; '66' -> 'F, F'; 'cz' -> 'c+z'. None if it is not an input."""
    m = re.fullmatch(r"(?:root)?([1-9]*)(p{1,3}|k{1,3}|[abcxyz]{1,3})?", tok.lower())
    if not m or not (m.group(1) or m.group(2)) or (not m.group(2) and len(m.group(1)) < 2):
        return None
    btns = {"p": ["x"], "pp": ["x", "y"], "ppp": ["x", "y", "z"], "k": ["a"], "kk": ["a", "b"],
            "kkk": ["a", "b", "c"]}.get(m.group(2) or "", list(m.group(2) or ""))
    dirs = [NUMPAD[c] for c in m.group(1) if NUMPAD[c]]
    return ", ".join(dirs + (["+".join(btns)] if btns else []))


def legend_buffers(text):
    """Explod buffer IDs from the legend comment such systems carry: ';D, DR, R:  (QCF)  90010006', ';x:  90000200',
    ';Down:  90000002'. L/R are screen directions; the legend is written facing right, so R = forward."""
    out = {}
    words = {"down": "D", "up": "U", "left": "B", "right": "F", "down-right": "DF", "down-left": "DB",
             "up-right": "UF", "up-left": "UB"}
    for ln in text.splitlines():
        m = re.match(r"^\s*;+\s*([^:;]+?)\s*:\s.*?\b(9\d{7})\s*$", ln)
        if not m:
            continue
        mot, eid = m.group(1).strip(), int(m.group(2))
        if "tick" in mot.lower():
            continue
        charge = mot.lower().startswith("(charge)")
        mot = re.sub(r"^\(charge\)\s*", "", mot, flags=re.I)
        if mot.lower() in words:                       # a direction being held right now
            d = words[mot.lower()]
            out[eid] = ([(DIRS[d], "h", 0)], 0, {"D": "down", "U": "up", "B": "back", "F": "fwd"}.get(d, d.lower()))
            continue
        toks = [t.strip() for t in mot.split(",") if t.strip()]
        dirs, btns, ok = [], [], True
        for t in toks:
            if re.fullmatch(r"[abcxyz]", t):
                btns.append(t)
            elif re.fullmatch(r"[UDLR]{1,2}", t):
                dirs.append(t.replace("L", "B").replace("R", "F"))
            else:
                ok = False
        if not ok or not (dirs or btns):
            continue
        if charge and dirs:
            dirs[0] = "~30" + dirs[0]
        raw = ", ".join(dirs + (["+".join(btns)] if btns else []))
        b = raw_to_buf(raw, "x".join(btns) if btns and not dirs else
                       re.sub(r"[^a-z0-9]", "", m.group(0).split("(")[-1].split(")")[0].lower()) if "(" in m.group(0) else "m%d" % eid)
        if b:
            out[eid] = b
    return out


def raw_to_buf(raw, label):
    """(direction steps, button bits, label) of a command string, as the buffers store them."""
    dirs, btn = [], 0
    st = command_steps(raw)
    if st:
        for b, k, c in st:
            if k == "b":
                btn |= b & ~15
                if b & 15:
                    dirs.append((b & 15, "d", 0))
            else:
                dirs.append((b, k, c))
    else:
        dirs = motion_steps(raw)
    return (dirs, btn, label) if (dirs or btn) else None


def first_alt(text):
    """Keep only the first alternative of every `a || b`, at every bracket level:
    '(A || B) && (C || D)' -> '(A) && (C)'. One way to do the move is enough, and pressing every alternative at once
    could make a different move."""
    def group(i):
        parts = [""]
        while i < len(text):
            ch = text[i]
            if ch == "(":
                inner, i = group(i + 1)
                parts[-1] += "(" + inner + ")"
                continue
            if ch == ")":
                return parts[0], i + 1
            if text.startswith("||", i):
                parts.append("")
                i += 2
                continue
            parts[-1] += ch
            i += 1
        return parts[0], i
    return group(0)[0]


def buffer_refs(lines):
    """[(owner, n)] buffer variables a trigger group requires: owner 'h' = a helper's var, 'r' = the character's own.
    Of `a || b` only the first alternative is taken (`LP || MP` means either button, not both)."""
    out = []
    for ln in lines:
        whole = strip_ai_cond(ln)
        mc = RE_NEXP_COUNT.search(first_alt(whole))
        if mc:                                         # "(ifelse(NumExplod(x),1,0) + ... >= 2)": the first N of them
            ids = [int(i) for i in re.findall(r"numexplod\s*\(\s*(\d+)", mc.group(1), re.I)][:int(mc.group(2))]
            out += [("e", i) for i in ids]
            whole = whole.replace(mc.group(0), "1")
        first = first_alt(whole)
        for m in RE_NEXP.finditer(first):
            if not m.group(1) and not m.group(3):
                out.append(("e", int(m.group(2))))
        for m in RE_MAPCMD.finditer(first):
            if not m.group(1) and not m.group(3):
                out.append(("np", m.group(2).lower()))
        for m in RE_MAPANY.finditer(first):
            if not m.group(1) and not m.group(3) and not m.group(2).lower().startswith("cmd_"):
                out.append(("mc", m.group(2).lower()))
        for m in RE_HSYS.finditer(first):                # (helper(X), sysvar(1)) & 8: a direction held in the buffer
            if not m.group(1):
                out.append(("h", ("sys", int(m.group(3)), int(m.group(4)))))
        for m in RE_HBUF.finditer(first):
            if not m.group(1) and (m.group(4) is None or m.group(4).startswith("=") and "[" in m.group(4)):
                out.append(("h", int(m.group(3))))
        for m in RE_RBUF.finditer(re.sub(r"helper\s*\(\s*\d+\s*\)\s*,\s*var", "hvar", first, flags=re.I)):
            if not m.group(1) and (m.group(3) is None or "[" in m.group(3)):
                out.append(("r", int(m.group(2))))
    return out


RE_PARTNER = re.compile(r"\bnumpartner\b|\bpartner\s*,", re.I)


def analyse_group(lines):
    lines = [strip_ai_cond(ln) for ln in lines]
    text = " && ".join(lines)
    # "holdfwd || holdback": one of them, not both at once. A line that only stores something and is always true
    # (`var(9) := (command = "holdy") || 1`: Kurumi's EX version) asks for none of the commands it mentions (v4.1.2)
    ctext = " && ".join(first_alt(ln) for ln in lines if not re.search(r":=.*\|\|\s*1\s*(;.*)?$", ln))
    cmds = RE_CMD.findall(ctext)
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
    has_ctrl = bool(re.search(r"(?<![!\w.,])\s*ctrl\b(?!\s*=\s*0)", text, re.I))
    # needs a team-mate (a character's own tag system: `NumPartner`, `Partner,StateNo = 100512`)
    partner = bool(RE_PARTNER.search(text))
    return dict(cmds=cmds, partner=partner, stance="".join(c for c in "SCA" if c in stance), explicit=explicit, power=power, stnos=stnos,
                has_ctrl=has_ctrl, gates=var_gates(lines),
                ranges=ranges, contact=contact_in(text), bufs=buffer_refs(lines))


# Hit-flag variables of the character being scanned: set while a move touches the opponent (Otika's characters:
# `[State 200] type = VarSet, trigger1 = MoveContact, var(1) = 1`, and in -1 `trigger2 = stateno = 1000 && var(1)`).
# A trigger that reads one counts as contact, like MoveContact (v4.2.3). Filled by scan_character.
CONTACT_VARS = set()


def contact_in(text):
    if RE_CONTACT.search(text):
        return True
    for n in CONTACT_VARS:
        # read as a flag: `var(1)`, `var(1) = 1`, `var(1) != 0`, `var(1) > 0` - not compared with something else
        if re.search(r"(?<![!\w])var\s*\(\s*%d\s*\)(?:\s*(?:=\s*1|!=\s*0|>\s*0)\b|(?!\s*[=<>!:]))" % n,
                     text, re.I) and not re.search(r"(?<![!\w])var\s*\(\s*%d\s*\)\s*(?:=(?!\s*1\b)|[<>]=?(?!\s*0\b))" % n, text, re.I):
            return True
    return False


def contact_vars(all_secs):
    """var(N) that only a hit or a guarded hit sets to non-zero, in 3 or more states (VarSet / VarAdd with a
    MoveContact / MoveHit / MoveGuarded / target trigger), and not set otherwise more than twice as often."""
    on, other = {}, {}
    for secs in all_secs:
        for head, kv in secs:
            if not head.startswith("state ") or head.startswith("statedef"):
                continue
            d = dict(kv)
            if d.get("type", "").strip().lower() != "varset":
                continue
            for k, v in kv:
                m = re.match(r"var\s*\(\s*(\d+)\s*\)$", k.strip(), re.I)
                if not m:
                    if k.strip().lower() == "v":
                        m = re.match(r"(\d+)$", d.get("v", "").strip())
                        v = d.get("value", "")
                    if not m:
                        continue
                n = int(m.group(1))
                if first_int(v, 0) == 0:
                    continue
                if first_int(v, 0) != 1:   # a flag is set to 1 (a variable set to move numbers is something else)
                    other[n] = other.get(n, 0) + 1
                    continue
                trig = " && ".join(tv for tk, tv in kv if tk.strip().lower().startswith("trigger"))
                if RE_CONTACT.search(trig) or re.search(r"\b(numtarget|target\s*,|proj(contact|hit|guarded)(time)?)\b", trig, re.I):
                    on[n] = on.get(n, 0) + 1
                else:
                    other[n] = other.get(n, 0) + 1
    # also set by timing in some moves (a "cancel flag" opened at a frame): still a flag the moves set, read like a hit
    return {n for n, c in on.items() if c >= 3 and c * 2 >= other.get(n, 0)}


RE_GATE = re.compile(r"^\s*\(?\s*var\s*\(\s*(\d+)\s*\)\s*(>=|<=|!=|=|>|<)\s*(-?\d+)\s*\)?\s*$", re.I)
GATE_OPS = {"=": "e", "!=": "n", ">=": "g", ">": "G", "<=": "l", "<": "L"}


# bit flags in a variable (v3.25.2): `(var(57) & 8) != 0` - Link's items, one bit each, set by its options / shop.
# op b = (var & mask) != 0, B = (var & mask) = mask, z = (var & mask) = 0
RE_BITGATE = re.compile(r"^\s*\(*\s*var\s*\(\s*(\d+)\s*\)\s*&\s*(\d+)\s*\)*\s*(?:(!=|=|>)\s*(-?\d+))?\s*\)*\s*$", re.I)


RE_NOTBIT = re.compile(r"^\s*!\s*\(\s*var\s*\(\s*(\d+)\s*\)\s*&\s*(\d+)\s*\)\s*$", re.I)


def _bit_gate(term):
    term = re.sub(r";.*$", "", term)
    mn = RE_NOTBIT.match(term)
    if mn and int(mn.group(2)) > 0:
        return (int(mn.group(1)), "z", int(mn.group(2)))
    m = RE_BITGATE.match(term)
    if not m or term.count("(") != term.count(")"):
        return None
    n, mask, op, val = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
    if mask <= 0:
        return None
    if op is None or (op in ("!=", ">") and int(val) == 0):
        return (n, "b", mask)
    if op == "=" and int(val) == 0:
        return (n, "z", mask)
    if op == "=" and int(val) == mask:
        return (n, "B", mask)
    return None


def var_gates(lines):
    """Simple conditions on the character's own variables that every line of a trigger group requires:
    `var(48) >= 3` (ammo), `var(3) = 0` (which stand is out), `(var(57) & 8) != 0` (an item owned, as a bit).
    -> {(n, op, value)}; op as in GATE_OPS, or b / B / z for bit flags.
    Lines with || are skipped (the condition is not required then); redirected vars (helper(1),var(3)) never match."""
    out = set()
    for ln in lines:
        if "||" in ln or "|" in ln.replace("||", ""):
            continue
        for term in ln.split("&&"):
            m = RE_GATE.match(term)
            if m:
                out.add((int(m.group(1)), GATE_OPS[m.group(2)], int(m.group(3))))
                continue
            bg = _bit_gate(term)
            if bg:
                out.add(bg)
    return out


def gate_ok(g, val):
    n, op, v = g
    if op in ("b", "B", "z"):
        x = int(val) & v
        return x != 0 if op == "b" else (x == v if op == "B" else x == 0)
    return {"e": val == v, "n": val != v, "g": val >= v, "G": val > v, "l": val <= v, "L": val < v}[op]


def gates_str(gates):
    return ".".join("%d%s%d" % g for g in sorted(gates)).replace("-", "m")


def var_effects(sno, states, depth=0, seen=None):
    """What a move's states do to the character's own variables (VarSet / VarAdd with a constant), following its
    ChangeStates 2 deep: {n: ("set", value) | ("add", value)} - the first one found per variable wins."""
    seen = seen if seen is not None else set()
    out = {}
    if sno in seen or sno not in states or depth > 2:
        return out
    seen.add(sno)
    nxt = []
    for kv in states[sno]["ctrls"]:
        d = dict(kv)
        t = d.get("type", "").lower()
        if t in ("varset", "varadd"):
            n, val = None, None
            if "v" in d:
                n, val = first_int(d["v"], None), d.get("value", "")
            else:
                for k, v in kv:
                    mm = re.fullmatch(r"var\s*\(\s*(\d+)\s*\)", k.strip(), re.I)
                    if mm:
                        n, val = int(mm.group(1)), v
            if n is None or val is None or not re.fullmatch(r"\s*-?\d+\s*", str(val).split(";")[0]):
                continue
            out.setdefault(n, ("set" if t == "varset" else "add", int(str(val).split(";")[0])))
        elif t == "changestate":
            # only the move's own course (time / animation), not branches on helpers or variables (Pucci's C-Moon
            # moves turn into Made in Heaven's states while its helper is out)
            trig = " ".join(v for k, v in kv if k.startswith("trigger")).lower()
            to = first_int(d.get("value", ""), None)
            if to is not None and to >= 0 and to not in (0, 11, 20, 40, 52) and not re.search(r"helper|var\s*\(|random|command", trig):
                nxt.append(to)
    for to in nxt:
        for n, e in var_effects(to, states, depth + 1, seen).items():
            out.setdefault(n, e)
    return out


DAMAGE_CAP = 100000          # a hit never does more than this (instant-kill moves use 99999999 and the like)


def eval_damage(expr):
    """Work out a damage formula for a typical hit: integer variables 0, float variables 1 (damage scaling), random checks false, the opponent at full life
    ('P2Life > 210' true), IfElse / Cond evaluated. MASA writes Ceil((22 + (Random<600) ...) * IFelse(P2Life>210, 1, ...)) * 7.
    None if the formula cannot be read."""
    e = expr.lower()
    e = re.sub(r"\b(?:sys)?fvar\s*\(\s*\d+\s*\)", "1", e)     # float variables are mostly scaling factors
    e = re.sub(r"\b(?:sys)?var\s*\(\s*\d+\s*\)", "0", e)
    e = re.sub(r"\b(?:p2life|life|p2power|power)\b", "1000", e)
    e = re.sub(r"\brandom\b", "999", e)
    e = re.sub(r"\bp2(?:body)?dist\s+[xy]\b", "50", e)
    e = re.sub(r"\b[a-z_][a-z0-9_]*\s+[xy]\b", "0", e)            # vel x, pos y ...
    e = re.sub(r"\bconst\s*\([^)]*\)", "1", e)
    e = re.sub(r"\bif\s*else\s*\(", "IF(", e)
    e = re.sub(r"\bcond\s*\(", "IF(", e)
    e = e.replace("&&", " and ").replace("||", " or ")
    e = re.sub(r"!(?!=)", " not ", e)
    e = re.sub(r"(?<![<>!=])=(?!=)", "==", e)
    if "^" in e:        # powers: 999 ^ 999 ^ ... would take forever to compute; read the formula the simple way instead
        return None
    if re.search(r"[^\w\s().,+\-*/<>=!%]", e) or "__" in e:
        return None
    try:
        val = _safe_eval(e)
        if val is None or not math.isfinite(val):
            return None
        return int(max(0, min(DAMAGE_CAP, round(val))))
    except Exception:
        return None


_BIG = 1e12          # any intermediate value beyond this means the formula is not a plain damage number


def _safe_eval(e):
    """Evaluate a translated damage formula with numbers only: + - * / %, comparisons, and/or/not, IF/ceil/floor/abs/
    min/max. Unknown names are 0. Anything else (tuples, lists, attributes, powers, strings) -> None. Never builds big
    objects: with eval(), '256*256*256*64*(enemynear, 1)' repeated a tuple a billion times, which on Windows ate all memory
    (Rick's Jinx froze the scan)."""
    import ast
    tree = ast.parse(e, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 400:
        return None

    def num(x):
        if isinstance(x, bool):
            return 1.0 if x else 0.0
        if not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > _BIG:
            raise ValueError("not a plain number")
        return float(x)

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return num(n.value)
        if isinstance(n, ast.Name):
            return 0.0
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            if isinstance(n.op, ast.USub):
                return -v
            if isinstance(n.op, ast.UAdd):
                return v
            if isinstance(n.op, ast.Not):
                return 0.0 if v else 1.0
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            op = n.op
            if isinstance(op, ast.Add):
                return num(a + b)
            if isinstance(op, ast.Sub):
                return num(a - b)
            if isinstance(op, ast.Mult):
                return num(a * b)
            if isinstance(op, ast.Div):
                return num(a / b) if b else 0.0
            if isinstance(op, ast.Mod):
                return num(math.fmod(a, b)) if b else 0.0
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return 1.0 if (all(vals) if isinstance(n.op, ast.And) else any(vals)) else 0.0
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, rn in zip(n.ops, n.comparators):
                right = ev(rn)
                ok = {ast.Eq: left == right, ast.NotEq: left != right, ast.Lt: left < right, ast.LtE: left <= right,
                      ast.Gt: left > right, ast.GtE: left >= right}.get(type(op))
                if ok is None:
                    raise ValueError("comparison")
                if not ok:
                    return 0.0
                left = right
            return 1.0
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            f = n.func.id
            if f == "IF" and len(n.args) == 3:
                return ev(n.args[1]) if ev(n.args[0]) else ev(n.args[2])
            args = [ev(a) for a in n.args]
            if f in ("ceil", "floor", "abs") and len(args) == 1:
                return num({"ceil": math.ceil, "floor": math.floor, "abs": abs}[f](args[0]))
            if f in ("min", "max") and args:
                return (min if f == "min" else max)(args)
        raise ValueError("unsupported")
    try:
        return ev(tree)
    except (ValueError, ZeroDivisionError, RecursionError, OverflowError):
        return None


def damage_value(v):
    """Hit damage of a HitDef's `damage = hit, guard`. Plain numbers as they are; for expressions such as
    `ceil(ifelse(fvar(11) * 25 < 7, 7, fvar(11) * 25))` (damage scaling) the largest constant, ignoring the numbers
    that only index variables or helpers."""
    v = (v or "").strip()
    depth, cut = 0, len(v)
    for i, ch in enumerate(v):                     # the hit part: up to the first top-level comma
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            cut = i
            break
    hit = v[:cut]
    if re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", hit):
        return int(min(DAMAGE_CAP, float(hit)))
    ev = eval_damage(hit)
    if ev is not None and ev > 0:
        return ev
    hit = re.sub(r"\b[a-z_]+\s*\(\s*\d+\s*\)", " ", hit, flags=re.I)    # var(11), fvar(3), numexplod(900), ...
    nums = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", hit)]
    return int(min(DAMAGE_CAP, max(nums))) if nums else 0


def state_value(v, current=None):
    """State number of a ChangeState/Helper value: "1000", "ifelse(p2bodydist x <= 22, 205, 200)" (-> the default 200),
    "1120 + (var(23) * 10)" (-> 1120, the first of the family), "stateno + 1" (-> current + 1). None if unknown."""
    v = (v or "").strip()
    if re.fullmatch(r"\d+", v):
        return int(v)
    # "var(7) := 3500": the state, noted in a variable on the way (Hikariebun's Kurumi Tokisaki, v4.1.2)
    m = re.fullmatch(r"(?:f|sys|sysf)?var\s*\(\s*\d+\s*\)\s*:=\s*(.+)", v, re.I)
    if m:
        return state_value(m.group(1), current)
    m = re.fullmatch(r"if\s*else\s*\((.*),\s*(\d+)\s*,\s*(\d+)\s*\)", v, re.I)
    if m:
        return int(m.group(3))
    m = re.match(r"^(\d+)\s*\+\s*[(a-z0-9]", v, re.I)    # 1120 + (var(23) * 10), 1000 + 10 * (var(50) > 0)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"stateno\s*\+\s*(\d+)", v, re.I)
    if m and current is not None:
        return current + int(m.group(1))
    # "(var(11):=0)+1400": a variable reset on the way, then the state (Aitoro's Takanashi Hoshino, v4.2.4)
    m = re.fullmatch(r"\(\s*(?:f|sys|sysf)?var\s*\(\s*\d+\s*\)\s*:=\s*-?[\d.]+\s*\)\s*\+\s*(\d+)", v, re.I) or \
        re.fullmatch(r"(\d+)\s*\+\s*\(\s*(?:f|sys|sysf)?var\s*\(\s*\d+\s*\)\s*:=\s*0\s*\)", v, re.I)
    if m:
        return int(m.group(1))
    return None


def command_vars(all_secs):
    """Characters with an input buffer of their own: -2 writes a code into a variable when a command is pressed and
    -1 reads the code instead of the command (kn's Alt Eisen: `trigger4 = command = "dwn_b"`,
    `trigger4 = var(17) := 5012` - then `triggerall = var(17) % 1000 = 12`). -> {var: [(value, command)]}"""
    out = {}
    for secs in all_secs:
        for head, kv in secs:
            if not head.startswith("state "):
                continue
            for g in groups_of(kv):
                cmd = val = None
                for ln in g:
                    m = re.fullmatch(r"\s*command\s*=\s*\"([^\"]+)\"\s*", ln, re.I)
                    if m:
                        cmd = m.group(1)
                    m = re.fullmatch(r"\s*var\s*\(\s*(\d+)\s*\)\s*:=\s*(\d+)\s*", ln, re.I)
                    if m:
                        val = (int(m.group(1)), int(m.group(2)))
                if cmd and val:
                    out.setdefault(val[0], []).append((val[1], cmd))
    return {k: v for k, v in out.items() if len(v) >= 3}


def apply_command_vars(secs, cvars):
    """Rewrite `var(17) % 1000 = 12` / `var(17) = 5012` in trigger lines into the command it stands for."""
    if not cvars:
        return secs
    def sub(text):
        def rep_mod(m):
            n, mod, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
            cmds = [cmd for val, cmd in cvars.get(n, ()) if mod and val % mod == c]
            if not cmds:
                return m.group(0)
            return "(" + " || ".join('command = "%s"' % x for x in dict.fromkeys(cmds)) + ")"
        def rep_eq(m):
            n, c = int(m.group(1)), int(m.group(2))
            cmds = [cmd for val, cmd in cvars.get(n, ()) if val == c]
            return "(" + " || ".join('command = "%s"' % x for x in dict.fromkeys(cmds)) + ")" if cmds else m.group(0)
        text = re.sub(r"var\s*\(\s*(\d+)\s*\)\s*%\s*(\d+)\s*=\s*(\d+)", rep_mod, text, flags=re.I)
        return re.sub(r"var\s*\(\s*(\d+)\s*\)\s*=\s*(\d+)\b", rep_eq, text, flags=re.I)
    return [(h, [(k, sub(v) if k.lower().startswith("trigger") else v) for k, v in kv]) for h, kv in secs]


def _split_top(text, sep):
    """split at `sep` outside brackets and strings"""
    parts, depth, cur, i, q = [], 0, "", 0, False
    while i < len(text):
        ch = text[i]
        if ch == '"':
            q = not q
        if not q:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif depth == 0 and text.startswith(sep, i):
                parts.append(cur)
                cur, i = "", i + len(sep)
                continue
        cur += ch
        i += 1
    parts.append(cur)
    return parts


def split_command_choice(line):
    """'(Command="x"||Command="y") && ...' -> one line per alternative (None if the line offers no such choice).
    MASA-style characters put the light/medium/hard versions (or several normals) in one ChangeState this way and pick
    the state with ifelse(Command=..., ...) in its value."""
    stack = []
    for i, ch in enumerate(line):
        if ch == "(":
            stack.append(i)
        elif ch == ")" and stack:
            p = stack.pop()
            if stack:
                continue                                 # only bracket groups at the top of the line
            parts = _split_top(line[p + 1:i], "||")
            if len(parts) >= 2 and all(re.search(r"command\s*=", x, re.I) for x in parts):
                return [line[:p] + "(" + x + ")" + line[i + 1:] for x in parts]
    return None


def expand_choices(g, limit=12):
    """trigger group -> list of trigger groups, one per input choice it offers"""
    out = [list(g)]
    for _ in range(2):
        nxt = []
        for gg in out:
            for i, ln in enumerate(gg):
                alts = split_command_choice(ln)
                if alts:
                    nxt += [gg[:i] + [a] + gg[i + 1:] for a in alts]
                    break
            else:
                nxt.append(gg)
        out = nxt[:limit]
    return out


def eval_cond(text, active):
    """truth of a trigger condition when exactly the commands in `active` are pressed; anything that is not a command
    test counts as false (so ifelse picks its default branch: the far / standing / not-moving version)"""
    text = text.strip()
    ors = _split_top(text, "||")
    if len(ors) > 1:
        return any(eval_cond(x, active) for x in ors)
    ands = _split_top(text, "&&")
    if len(ands) > 1:
        return all(eval_cond(x, active) for x in ands)
    if text.startswith("!") and not text.startswith("!="):
        return not eval_cond(text[1:], active)
    if text.startswith("(") and text.endswith(")") and len(_split_top(text[1:-1], "\0")) == 1:
        return eval_cond(text[1:-1], active)
    m = re.fullmatch(r"(?:root\s*,\s*)?command\s*(!?=)\s*\"([^\"]+)\"", text, re.I)
    if m:
        on = m.group(2).lower() in active
        return on if m.group(1) == "=" else not on
    return False


def value_for(v, active, current=None):
    """the state a ChangeState value gives when the commands in `active` are pressed: evaluates
    IFelse(Command="x", 200, IFelse(Command="y", 210, 220)); other values as state_value"""
    v = (v or "").strip()
    m = re.match(r"^if\s*else\s*\(", v, re.I)
    if m and v.endswith(")"):
        args = _split_top(v[m.end():-1], ",")
        if len(args) == 3:
            return value_for(args[1] if eval_cond(args[0], active) else args[2], active, current)
    return state_value(v, current)


def parse_state_minus1(secs, only=-1):
    """-> list of dicts: {to, cmds, stance, power, from(set), contact}. `only` = the state whose ChangeStates count as
    move starts (-1, or a hub state some characters idle in)"""
    out, cur = [], None
    for head, kv in secs:
        m = re.match(r"^statedef\s+(-?\d+)", head)
        if m:
            cur = int(m.group(1))
            continue
        # inside a Statedef the controller belongs to it whatever its label says; before any Statedef, go by the label
        if not re.match(r"^state\b", head) or (cur != only if cur is not None else not re.match(r"^state\s+-1\b", head)):
            continue
        d = dict(kv)
        typ = d.get("type", "").lower().split(";")[0].strip()
        helper = typ == "helper" and "stateno" in d          # a command that only calls out a helper (Pucci's Made in Heaven)
        if typ not in ("changestate", "selfstate") and not helper:
            continue
        for g0 in groups_of(kv):
            if any(re.fullmatch(r"\s*0\s*(;.*)?", ln) for ln in g0):
                continue                               # `triggerall = 0`: switched off by its author
            for g in expand_choices(g0):
                a = analyse_group(g)
                if not (a["cmds"] or a["bufs"]):
                    continue
                active = set(n.lower() for n in a["cmds"])
                to = value_for(d.get("stateno" if helper else "value", ""), active)
                if to is not None:
                    out.append(dict(to=to, helper=helper, **a))
    return out


def drain_vars(secs_list):
    """Variables that make the character lose life every few frames while set (a LifeAdd with a negative value in a
    negative state, gated on var(N)): a move that sets one costs life for as long as it lasts (Kirbey's Manda)."""
    out = set()
    for secs in secs_list:
        cur = None
        for head, kv in secs:
            m = re.match(r"^statedef\s+(-?\d+)", head)
            if m:
                cur = int(m.group(1))
                continue
            if cur is None or cur >= 0 or not re.match(r"^state\b", head):
                continue
            d = dict(kv)
            if d.get("type", "").lower() != "lifeadd" or (first_int(d.get("value", ""), 0) or 0) >= 0:
                continue
            txt = " && ".join(v for k, v in kv if k.startswith("trigger"))
            for mm in re.finditer(r"(?<![!\w,])\s*var\s*\(\s*(\d+)\s*\)\s*(=\s*[1-9]|>|!=\s*0)?", txt, re.I):
                if mm.group(2) is not None or not re.search(r"var\s*\(\s*%s\s*\)\s*(=\s*0|<)" % mm.group(1), txt, re.I):
                    out.add(int(mm.group(1)))
    return out


def self_damage(start, states, opp_states, drains, life, skip=()):
    """Life a move costs its user, as a fraction of life: LifeAdd / LifeSet on itself in the move's own states (not in
    the custom states it puts the opponent in), or 0.3 when it switches on a life-draining variable."""
    total, seen, todo = 0.0, set(), [(start, 0, False)]
    while todo:
        sno, depth, helper = todo.pop()
        if sno in seen or sno not in states or sno in opp_states or (sno != start and sno in skip):
            continue
        seen.add(sno)
        for kv in states[sno]["ctrls"]:
            d = dict(kv)
            t = d.get("type", "").lower()
            if t == "lifeadd" and not helper and "redirectid" not in d:
                v = damage_value(d.get("value", "").lstrip("-")) if d.get("value", "").strip().startswith("-") else 0
                total += min(v, life) / float(life)
            elif t in ("varset", "parentvarset", "rootvarset") and (not helper or t != "varset"):
                for k, v in kv:
                    mm = re.fullmatch(r"var\((\d+)\)", k.replace(" ", ""))
                    if mm and int(mm.group(1)) in drains and (first_int(v, 0) or 0) != 0:
                        total += 0.3
            elif t == "changestate" and depth < 3:
                to = state_value(d.get("value", ""), sno)
                if to is not None and to >= 200 and not any(analyse_group(g)["cmds"] for g in groups_of(kv)):
                    todo.append((to, depth + 1, helper))     # (a ChangeState on an input starts another move)
            elif t == "helper" and depth < 3:
                hs = state_value(d.get("stateno", ""), sno)
                if hs is not None:
                    todo.append((hs, depth + 1, True))
    return round(min(1.0, total), 3)


def keyctrl_input_helpers(states):
    """States of helpers made with keyctrl = 1 that read commands (an input-buffer helper: LB Chizuru's
    buffering.kofy, KOF-style engines). In Ikemen GO such a helper only gets the inputs the mod gives when the player's
    AI level is 0 - with the NoAILevel flag alone it gets the engine's AI inputs (checked in Ikemen GO, v3.24)."""
    out = []
    for sno, st in states.items():
        for kv in st.get("ctrls", []):
            d = {k.lower(): v for k, v in kv}
            if d.get("type", "").lower() != "helper" or not re.fullmatch(r"\s*1\s*", d.get("keyctrl", "") or ""):
                continue
            hs = state_value(d.get("stateno", ""), sno)
            if hs is None or hs in out or hs not in states:
                continue
            text = " ".join(" ".join(" ".join(g) for g in groups_of(c)) for c in states[hs].get("ctrls", []))
            if re.search(r"\bcommand\s*!?=", text, re.I):
                out.append(hs)
    return sorted(out)


def partner_role(states, start, depth=3):
    """A team move of a character's own tag system: does the character come back to its stand by itself (an assist
    call: 100700 -> 0 when its animation ends) or does it leave for good (a tag: 100510 -> 100511 -> 100512, where it
    waits until its partner calls it back)? Follows ChangeStates that do not wait on the partner or the round."""
    seen, front = {start}, [start]
    for _ in range(depth):
        nxt = []
        for sno in front:
            for kv in states.get(sno, {}).get("ctrls", []):
                d = dict(kv)
                if d.get("type", "").lower() not in ("changestate", "selfstate"):
                    continue
                text = " ".join(" ".join(g) for g in groups_of(kv))
                if RE_PARTNER.search(text) or re.search(r"\broundstate\b|\bwin\b|\blose\b", text, re.I):
                    continue
                to = state_value(d.get("value", ""), sno)
                if to is None or to in seen:
                    continue
                if 0 <= to < 1000:
                    return "assist"
                seen.add(to)
                nxt.append(to)
        front = nxt
    return "tag"


def find_hubs(states):
    """States a character idles in instead of 0 that read its inputs themselves (Kirbey's Manda lives in state 3000,
    whose ChangeStates on commands are its moves; Ms. Marvel's Binary flight 3310): entered from two or more states
    without any input, and holding three or more ChangeStates on commands - or two, when both moves come back to it."""
    inc = {}
    for sno, st in states.items():
        for kv in st["ctrls"]:
            d = dict(kv)
            if d.get("type", "").lower() != "changestate":
                continue
            to = state_value(d.get("value", ""), sno)
            if to is None or to == sno or to < 0:
                continue
            if not any(analyse_group(g)["cmds"] for g in groups_of(kv)):
                inc.setdefault(to, set()).add(sno)
    hubs = []
    for to, src in inc.items():
        if len(src) < 2 or to not in states or 0 <= to < 200:
            continue
        targets = set()
        n = 0
        for kv in states[to]["ctrls"]:
            d = dict(kv)
            if d.get("type", "").lower() == "changestate" and any(analyse_group(g)["cmds"] for g in groups_of(kv)):
                n += 1
                t2 = state_value(d.get("value", ""), to)
                if t2 is not None:
                    targets.add(t2)
        # three or more moves read there; or a smaller mode (two buttons) whose moves come back to it by themselves -
        # a rekka state reading its follow-ups is not one: they never return to it
        if n >= 3 or (n >= 2 and len(targets & src) >= 2):
            hubs.append(to)
    return sorted(hubs)


def find_minus1_hubs(m1, states, hubs):
    """Idle states read from [Statedef -1] instead: Kirbey's Gotengo flies in state 1210 (and 2210 in its attack
    mode) without control, steered by the held directions, and its moves are `ChangeState` in -1 with
    `triggerall = Stateno = 1210`. Those used to count as cancels from a move, so the AI only used them after a hit
    and mostly floated around (v4.2.2). A state counts when 3 or more moves in -1 are read only from it (without
    Ctrl), it is not an attack (movetype I or none) and it is entered without an input from two or more states."""
    cnt = {}
    for g in m1:
        if g.get("has_ctrl") or g.get("hub") is not None or g.get("ranges") or g.get("contact"):
            continue
        sn = set(g.get("stnos") or ())
        if len(sn) == 1:
            n = next(iter(sn))
            cnt[n] = cnt.get(n, 0) + 1
    inc = {}
    for sno, st in states.items():
        for kv in st["ctrls"]:
            d = dict(kv)
            if d.get("type", "").lower() != "changestate":
                continue
            to = state_value(d.get("value", ""), sno)
            if to is None or to == sno or to < 0:
                continue
            if not any(analyse_group(g)["cmds"] for g in groups_of(kv)):
                inc.setdefault(to, set()).add(sno)
    out = []
    for n, c in cnt.items():
        if c < 3 or n in hubs or n not in states or 0 <= n < 200 or len(inc.get(n, ())) < 2:
            continue
        mt = str(states[n]["params"].get("movetype", "I")).strip().lower()[:1]
        if mt not in ("i", ""):
            continue
        out.append(n)
    return sorted(out)


RE_AIPOS = re.compile(r"(?<![!\w])\s*(root\s*,\s*)?ailevelf?\b(?!\s*=\s*0)", re.I)


def ai_flag_vars(secs):
    """Variables a character uses as its 'AI is on' switch: set to a non-zero value in a negative state by a trigger
    group that checks AILevel (e.g. `[State -1, AI ON] type = VarSet  triggerall = AILevel  v = 59  value = 15`)."""
    out, cur = set(), None
    for head, kv in secs:
        m = re.match(r"^statedef\s+(-?\d+)", head)
        if m:
            cur = int(m.group(1))
            continue
        if cur is None or cur >= 0 or not re.match(r"^state\b", head):
            continue
        d = dict(kv)
        if d.get("type", "").lower() != "varset":
            continue
        target = None
        for k, v in kv:
            mm = re.fullmatch(r"var\((\d+)\)", k.replace(" ", ""))
            if mm and (first_int(v, 0) or 0) != 0:
                target = int(mm.group(1))
        if target is None and "v" in d and (first_int(d.get("value", ""), 0) or 0) != 0:
            target = first_int(d["v"])
        if target is None:
            continue
        for g in groups_of(kv):
            txt = " && ".join(g)
            if RE_AIPOS.search(re.sub(r"!\s*\(?\s*(root\s*,\s*)?ailevelf?\b", " ", txt, flags=re.I)):
                out.add(target)
    return out


def ai_flag_on(txt, flags):
    """the trigger text requires one of the AI switch variables to be on (var(59), var(59) > 0, var(59) != 0)"""
    for n in flags:
        for m in re.finditer(r"(!\s*)?\bvar\s*\(\s*%d\s*\)\s*(<=?\s*0\b|=\s*0\b|!=\s*0\b|>=?\s*\d+)?" % n, txt, re.I):
            if m.group(1) or (m.group(2) and re.match(r"<=?\s*0|=\s*0", m.group(2))):
                continue
            if m.start() > 0 and txt[max(0, m.start() - 6):m.start()].rstrip().endswith(","):
                continue                                   # helper(x), var(59): somebody else's variable
            return True
    return False


def parse_ai_only(secs, flags=()):
    """Target states of ChangeStates in negative states that only the built-in AI takes: their trigger group checks
    AILevel (not `!AILevel`) and reads no input. AI-only characters (made to be played by their own AI) have most or
    all of their moves behind these."""
    out, cur = set(), None
    for head, kv in secs:
        m = re.match(r"^statedef\s+(-?\d+)", head)
        if m:
            cur = int(m.group(1))
            continue
        if cur is None or cur >= 0 or not re.match(r"^state\b", head):
            continue
        d = dict(kv)
        if d.get("type", "").lower() not in ("changestate", "selfstate"):
            continue
        to = state_value(d.get("value", ""))
        if to is None:
            continue
        for g in groups_of(kv):
            txt = " && ".join(g)
            if RE_AIPOS.search(re.sub(r"!\s*\(?\s*(root\s*,\s*)?ailevelf?\b", " ", txt, flags=re.I)) \
                    or ai_flag_on(txt, flags):
                a = analyse_group(g)
                bufs = [b for b in a["bufs"] if not (b[0] == "r" and b[1] in flags)]   # the AI switch is no input
                if not a["cmds"] and not bufs:
                    out.add(to)
    return out


def parse_followups(states, commands, buf, starts, depth_max=3):
    """Inputs a move waits for once it has started: a ChangeState inside the move's own states triggered by a command
    (rekkas, 'press a button now' prompts, follow-up hits). -> [(state the input is read in, target, steps)]."""
    out, seen = [], set()
    todo = [(s0, 0) for s0 in starts]
    while todo:
        sno, depth = todo.pop()
        if sno in seen or sno not in states:
            continue
        seen.add(sno)
        for kv in states[sno]["ctrls"]:
            d = dict(kv)
            if d.get("type", "").lower() not in ("changestate", "selfstate"):
                continue
            to = state_value(d.get("value", ""), sno)
            if to is None:
                continue
            got = False
            for g in groups_of(kv):
                a = analyse_group(g)
                steps = []
                if a["bufs"] and buf:
                    steps = buffer_steps(a["bufs"], buf)[0]
                if not steps:
                    for n in a["cmds"]:
                        st = command_steps(commands.get(n.lower(), ""))
                        if len(st) > len(steps):
                            steps = st
                if steps and any(k == "b" for _b, k, _n in steps):
                    out.append((sno, to, steps))
                    got = True
                    break
            if not got and depth < depth_max and to >= 200:
                todo.append((to, depth + 1))             # the move goes on in another state: look there too
    return out


def parse_buffers(secs_list, commands):
    """Input buffers: {(owner, n): (direction steps, button bits)} for variables a buffer sets from a command.
    owner 'r' = set in the character's own negative states, 'h' = set in a helper's state. The normal-facing trigger group
    is used (cross-up mirror groups with p2dist X < 0, tag-partner commands and release-only commands are skipped);
    `var(N) := (var(a) ...) && (var(b) ...)` combines two buffered buttons (double-button checks)."""
    buf, combos = {}, {}
    for secs in secs_list:
        cur = None
        for head, kv in secs:
            m = re.match(r"^statedef\s+(-?\d+)", head)
            if m:
                cur = int(m.group(1))
                continue
            if cur is None or not re.match(r"^state\s", head):
                continue
            owner = "r" if cur < 0 else "h"
            d = dict(kv)
            t = d.get("type", "").lower()
            if t in ("varset", "varadd"):
                for k, v in kv:                                # sysvar(1) = sysvar(1) + 8 when "holddown": held-direction bits
                    mm = re.fullmatch(r"sysvar\((\d+)\)", k.replace(" ", ""))
                    mb = re.fullmatch(r"\s*sysvar\s*\(\s*(\d+)\s*\)\s*\+\s*(\d+)\s*", v, re.I)
                    if mm and mb and mm.group(1) == mb.group(1):
                        key = (owner, ("sys", int(mm.group(1)), int(mb.group(2))))
                        for g in groups_of(kv):
                            txt = " && ".join(g)
                            if re.search(r"p2(body)?dist\s*x\s*<|partner\s*,", txt, re.I):
                                continue
                            held = {"holddown": 2, "holdup": 1, "holdfwd": 8, "holdback": 4}
                            dirs = [held[n.lower()] for n in RE_CMD.findall(txt) if n.lower() in held]
                            if dirs and key not in buf:
                                buf[key] = ([(dirs[0], "h", 0)], 0, {1: "up", 2: "down", 4: "back", 8: "fwd"}[dirs[0]])
                                break
                target = None
                for k, v in kv:
                    mm = re.fullmatch(r"var\((\d+)\)", k.replace(" ", ""))
                    if mm and (first_int(v, 0) or 0) > 0:
                        target = int(mm.group(1))
                if target is None and "v" in d and (first_int(d.get("value", ""), 0) or 0) > 0:
                    target = first_int(d["v"])
                if target is None or (owner, target) in buf:
                    continue
                for g in groups_of(kv):
                    txt = " && ".join(g)
                    if re.search(r"p2(body)?dist\s*x\s*<", txt, re.I):
                        continue
                    names = [n for n in RE_CMD.findall(txt) if n.lower() in commands]
                    if names and all(re.match(r"(ai|cpu|com)[\W_]*\d", n, re.I) for n in names):
                        # the character's AI switch (var(51) = 1 on command "AI1".."AI31": inputs no player makes) -
                        # not an input buffer; a move gated on it is the built-in AI's (Cure Aqua, v4.1.1)
                        continue
                    dirs, btn, used = [], 0, []
                    for n in names:
                        raw = commands[n.lower()].strip()
                        if re.fullmatch(r"~\s*\$?[UDBF]{1,2}", raw):      # release only (relf/relb): no new input
                            continue
                        if not re.match(r"^hold", n, re.I):
                            used.append(n)
                        st = command_steps(raw)
                        if st:
                            for b, k, c in st:
                                if k == "b":
                                    btn |= b & ~15
                                    if b & 15:
                                        dirs.append((b & 15, "d", 0))
                                else:
                                    dirs.append((b, k, c))
                        else:
                            dirs += motion_steps(raw)
                    if dirs or btn:
                        buf[(owner, target)] = (dirs, btn, "_".join(used[:2]) or "v%d" % target)
                        break
            elif t == "null":
                for g in groups_of(kv):
                    for ln in g:
                        mm = re.search(r"var\s*\(\s*(\d+)\s*\)\s*:=\s*(.*)", ln, re.I)
                        if mm:
                            parts = [int(x) for x in re.findall(r"var\s*\(\s*(\d+)\s*\)", mm.group(2), re.I)]
                            if len(parts) >= 2:
                                combos[(owner, int(mm.group(1)))] = parts
    for (owner, n), parts in combos.items():
        if (owner, n) in buf:
            continue
        dirs, btn, lab = [], 0, []
        for p in parts:
            if (owner, p) in buf:
                d0, b0, l0 = buf[(owner, p)]
                dirs, btn = dirs or d0, btn | b0
                lab.append(l0)
        if btn:
            buf[(owner, n)] = (dirs, btn, "".join(lab))
    return buf


def motion_steps(raw):
    """Direction steps of a command without buttons ("~D, DF, F")."""
    out = []
    for e in [e.strip() for e in raw.split(",") if e.strip()]:
        charge = None
        m = re.match(r"^~(\d+)(.*)$", e)
        if m:
            charge, e = int(m.group(1)), m.group(2)
        bits = 0
        for tok in e.lstrip("~/$%>").split("+"):
            tok = tok.strip().lstrip("~/$%>")
            if tok in DIRS:
                bits |= DIRS[tok]
        if bits:
            out.append((bits, "c", min(90, max(10, charge + 3))) if charge is not None else (bits, "d", 0))
    return out


def buffer_steps(refs, buf):
    """Steps for a move that checks buffer variables: the motion (if any) followed by all its buttons at once."""
    dirs, btn, held, names = [], 0, 0, []
    for ref in refs:
        if ref in buf:
            d, b, lab = buf[ref]
            if not b and len(d) == 1 and d[0][1] == "h":
                held |= d[0][0]                           # direction held with the button (crouching / forward normal)
                names.append(lab)
                continue
            if d and not dirs:
                dirs = list(d)
            btn |= b
            names.append(lab)
    if not btn:
        if len(dirs) >= 2 and not held:               # a direction-only input (dash, run, hop)
            return list(dirs), names
        return [], names
    if dirs and dirs[-1][1] == "h":
        dirs[-1] = (dirs[-1][0], "d", 0)
    return dirs + [(btn | held, "b", 0)], names


# ------------------------------------------------------------------ states (.cns / .st / .cmd)
def parse_states(secs):
    states, cur = {}, None
    for head, kv in secs:
        m = re.match(r"^statedef\s+(-?\d+)", head)
        if m:
            cur = int(m.group(1))
            states[cur] = dict(params=dict(kv), ctrls=[], no=cur)
            continue
        # a controller belongs to the Statedef above it; the number in "[State N, label]" is only a label (MUGEN and
        # Ikemen ignore it, and many characters copy-paste headers like "[State 205, 1]" into Statedef 200)
        if cur is not None and re.match(r"^state\b", head):
            states[cur]["ctrls"].append(kv)
    return states


def throw_targets(start, states, depth_max=4):
    """from the thrower's own states: the states TargetState sends the opponent to, and the largest TargetLifeAdd"""
    out, tla, seen, todo = [], 0, set(), [(start, 0)]
    while todo:
        sno, depth = todo.pop()
        if sno in seen or sno not in states:
            continue
        seen.add(sno)
        for kv in states[sno]["ctrls"]:
            d = dict(kv)
            t = d.get("type", "").lower()
            if t == "targetstate":
                v = state_value(d.get("value", ""), sno)
                if v is not None:
                    out.append(v)
            elif t == "targetlifeadd":
                v = d.get("value", "").strip()
                if v.startswith("-"):
                    tla += damage_value(v[1:])
            elif t in ("changestate", "selfstate") and depth < depth_max:
                to = state_value(d.get("value", ""), sno)
                if to is not None:
                    todo.append((to, depth + 1))
    return out, tla


def opp_state_damage(start, states, depth_max=4):
    """life taken by LifeAdd (negative) in the custom states a throw puts the opponent in, following its ChangeStates"""
    total, seen, todo = 0, set(), [(start, 0)]
    while todo:
        sno, depth = todo.pop()
        if sno in seen or sno not in states:
            continue
        seen.add(sno)
        for kv in states[sno]["ctrls"]:
            d = dict(kv)
            t = d.get("type", "").lower()
            if t == "lifeadd":
                v = d.get("value", "").strip()
                if v.startswith("-"):
                    total += damage_value(v[1:])
            elif t in ("changestate", "selfstate") and depth < depth_max:
                to = state_value(d.get("value", ""), sno)
                if to is not None:
                    todo.append((to, depth + 1))
    return total


def state_facts(st, states, depth=0, seen=None):
    """Attack facts of one state: hitdef, power, projectile/helper, cancels. Follows ChangeState into the states that
    come next (up to 3 deep): many supers start with a pause/flash state and only hit in the state after it."""
    seen = seen if seen is not None else {id(st)}
    f = dict(anim=first_int(st["params"].get("anim", "")), hitdefs=0, damage=None, attr="", guardflag="", hitflag="",
             cost=0, gain=0, proj=False, reversal=False, throw=False, cancels=[], getpower=None, anim_hit=None, chained=False,
             inv=False, vx=0)
    pa = first_int(st["params"].get("poweradd", ""))
    if pa is not None and pa < 0:
        f["cost"] = -pa
    for kv in st["ctrls"]:
        d = dict(kv)
        t = d.get("type", "").lower()
        if t == "hitdef":
            f["hitdefs"] += 1
            if f["anim_hit"] is None:
                f["anim_hit"] = f["anim"]
            if f["damage"] is None:
                f["damage"] = damage_value(d.get("damage", ""))
                f["attr"] = d.get("attr", "").replace(" ", "").upper()
                f["guardflag"] = d.get("guardflag", "").upper()
                f["hitflag"] = d.get("hitflag", "").upper()
                f["getpower"] = first_int(d.get("getpower", ""))
            # a throw sends both players into custom states and cannot be guarded; a blockable hit that only uses a
            # custom get-hit state (knockdown, spin) is not a throw
            if ("p2stateno" in d or "p1stateno" in d) and not d.get("guardflag", "").strip():
                f["throw"] = True
            p2 = first_int(d.get("p2stateno", ""), None)
            if p2 is not None and (f["damage"] or 0) == 0:
                # throws (MASA's Spinning Piledriver...) hurt in the states they put the opponent in, not in the HitDef:
                # the p2stateno state and those the thrower's own states send it to (TargetState), or TargetLifeAdd
                p1 = first_int(d.get("p1stateno", ""), None)
                cands, tla = [p2], 0
                if p1 is not None:
                    ts, tl = throw_targets(p1, states)
                    cands += ts
                    tla = tl
                dmg = max([opp_state_damage(c, states) for c in cands] + [tla])
                if dmg:
                    f["damage"] = dmg
        elif t == "reversaldef":
            f["reversal"] = True
        elif t in ("nothitby", "hitby"):                 # invincible frames: a dodge or a roll
            f["inv"] = True
        elif t in ("velset", "veladd") and not f["vx"]:
            mvx = re.match(r"\s*(-?\d+(\.\d+)?)", d.get("x", ""))
            if mvx and float(mvx.group(1)) != 0:
                f["vx"] = 1 if float(mvx.group(1)) > 0 else -1
        elif t == "poweradd":
            v = first_int(d.get("value", ""))
            if v is not None:
                if v < 0:
                    f["cost"] = max(f["cost"], -v)
                else:
                    f["gain"] = max(f["gain"], v)
        elif t == "projectile":
            f["proj"] = True
            # its own hit: damage, attr and guard flags are the Projectile's (they were not read before v4.1.2: every
            # Projectile-only attack scanned as doing no damage - Kurumi Tokisaki's guns, many fireballs)
            dv = damage_value(d.get("damage", ""))
            if dv:
                f["hitdefs"] += 1
                if not f["damage"]:
                    f["damage"] = dv
                    f["attr"] = d.get("attr", f["attr"])
                    f["guardflag"] = d.get("guardflag", f["guardflag"])
                    f["hitflag"] = d.get("hitflag", f["hitflag"])
        elif t == "helper" and depth <= 3:
            hs = state_value(d.get("stateno", ""), st.get("no"))
            if hs is not None and hs in states and id(states[hs]) not in seen:
                seen.add(id(states[hs]))
                sub = state_facts(states[hs], states, depth + 1, seen)
                if sub["hitdefs"]:
                    f["proj"] = True
                    if f["damage"] is None:
                        f["damage"], f["attr"], f["guardflag"] = sub["damage"], sub["attr"], sub["guardflag"]
                        f["hitdefs"] = max(f["hitdefs"], 1)
        elif t in ("targetbind", "targetstate"):
            f["tbind"] = True
        elif t == "changeanim" and f["anim"] is None:
            f["anim"] = first_int(d.get("value", ""))
        elif t == "changestate":
            to = state_value(d.get("value", ""), st.get("no"))
            if to is None:
                continue
            groups = [analyse_group(g) for g in groups_of(kv)]
            for a in groups:
                if a["cmds"] and a["contact"]:
                    f["cancels"].append((to, a["cmds"]))
            # the move continues in another state (not a command cancel, not back to standing/crouching/landing)
            if depth < 3 and to >= 200 and to in states and id(states[to]) not in seen and not any(a["cmds"] for a in groups):
                seen.add(id(states[to]))
                sub = state_facts(states[to], states, depth + 1, seen)
                if sub["hitdefs"] or sub["proj"] or sub["reversal"]:
                    f["chained"] = True
                    f["hitdefs"] += sub["hitdefs"]
                    f["proj"] = f["proj"] or sub["proj"]
                    f["reversal"] = f["reversal"] or sub["reversal"]
                    f["throw"] = f["throw"] or sub["throw"]
                    f["tbind"] = f.get("tbind") or sub.get("tbind")
                    if f["damage"] is None and sub["damage"] is not None:
                        f["damage"], f["attr"], f["guardflag"], f["hitflag"] = sub["damage"], sub["attr"], sub["guardflag"], sub["hitflag"]
                        f["getpower"] = sub["getpower"] if f["getpower"] is None else f["getpower"]
                    if f["anim_hit"] is None:
                        f["anim_hit"] = sub["anim_hit"] if sub["anim_hit"] is not None else sub["anim"]
                f["cost"] = max(f["cost"], sub["cost"])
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
    # its common states: the character's folder first, then the game's data folder (as Ikemen GO looks for them)
    stc = res(files.get("stcommon"))
    if not stc and files.get("stcommon"):
        game_data = os.path.join(base, os.pardir, os.pardir, "data")
        nm = files.get("stcommon").strip().strip('"').replace("\\", os.sep)
        for cand in (os.path.join(game_data, nm), os.path.join(game_data, os.path.basename(nm))):
            if os.path.exists(cand):
                stc = cand
                break
    info = {}
    for head, kv in secs:
        if head == "info":
            info = dict(kv)
    return dict(cmd=cmd, cns=cns, st=[p for p in sts if p], air=airs, name=info.get("displayname", info.get("name", "")).strip('"'),
                stcommon=stc)


def button_bits(raw):
    """'z+c' -> 576: a command of buttons pressed together (no motion, no hold, no release); else None"""
    raw = (raw or "").strip().strip('"')
    if not raw or re.search(r"[~,/$>]", raw):
        return None
    bits = 0
    for t in raw.split("+"):
        t = t.strip()
        v = {"a": 16, "b": 32, "c": 64, "x": 128, "y": 256, "z": 512, "s": 1024}.get(t)
        if v is None:
            return None
        bits |= v
    return bits or None


RE_PK_UPDN = re.compile(r'\b(?:parent|root)\s*,\s*command\s*=\s*"(?:hold)?(up|down)"', re.I)
RE_PK_OK = re.compile(r'\b(?:parent|root)\s*,\s*command\s*=\s*"(?:start|s)"', re.I)


def intro_pickers(states):
    """States (a helper's) that let the player pick an option before the fight: up / down change it and Start locks it
    in, read from the player's own commands (Reiko Hikari's style select, Link's object menu). -> sorted state numbers"""
    out = []
    for sno, st in states.items():
        text = " ".join(" ".join(" ".join(g) for g in groups_of(c)) for c in st.get("ctrls", []))
        dirs = {m.group(1).lower() for m in RE_PK_UPDN.finditer(text)}
        # (a menu holds the intro open; a helper that watches every input to tell a human from the CPU - Game.com
        # Chameleon's state 9741 - reads up / down / Start too but holds nothing)
        flags = " ".join(str(dict(c).get("flag", "")) + " " + str(dict(c).get("flag2", "")) for c in st.get("ctrls", []))
        if dirs == {"up", "down"} and RE_PK_OK.search(text) and re.search(r"\bintro\b", flags, re.I):
            out.append(sno)
    return sorted(out)


def uno_tag(commands, states):
    """Uno Tag System (UnoShe / TurtleUno, put into a character by Uno Tag Team Patcher; Simul teams): the member
    not fighting stands by in states 1251110-1251115, its own "palit" command (z+c by default) switches, "turtleuno"
    (s) calls the partner in for an assist. -> None or dict(tag=bits or 0, assist=bits or 0)"""
    if "palit" not in commands or not any(1251110 <= n <= 1251115 for n in states):
        return None
    return dict(tag=button_bits(commands.get("palit")) or 0, assist=button_bits(commands.get("turtleuno")) or 0)


def add004_tag(path):
    """add004 (a common1.cns for MUGEN / Ikemen GO by PIE): in Simul teams one member fights while the others stand by
    (states 190190-190199); y + a + forward/back switches, y + a calls the partner in for a strike. All of it runs in a
    system helper (90900) that reads the inputs of the team's first player."""
    if not path or not os.path.exists(path):
        return False
    t = read_text(path)
    if "tag_mode_cmd_change" in t:
        return True
    return "90900" in t and "190191" in t and re.search(r'root\s*,\s*command\s*=\s*"y"', t, re.I) is not None


AI_TRIGGER_RE = re.compile(r"\bailevelf?\b", re.I)
# "!AILevel || ..." on a command move or an input buffer: the character ignores its own inputs while its AI level is on
AI_GATE_RE = re.compile(r"!\s*(root\s*,\s*)?ailevelf?\s*(\|\||&&|\{|$)", re.I)
AI_COMMAND_RE = re.compile(r'^\s*name\s*=\s*"?\s*(ai|cpu|com)[\s_-]*\d*\s*"?\s*(;.*)?$', re.I | re.M)


def ai_switch_var(f):
    """The variable a character keeps its built-in AI on/off in, read by every move (Hikariebun's Kurumi Tokisaki:
    `((command = "holda" ...) && (var(59) = 0)) || ((var(55) = 200) && (var(59) != 0))` - the player's input when
    var(59) = 0, the AI's choice when it is not). Such a variable can be switched on in the first frames of a match,
    before the Adaptive AI has said it plays the character, and some characters never switch it off again: the player's
    inputs are then refused for good. -> the variable number, or None (v4.1.2)"""
    count = {}
    p = f.get("cmd")
    if not p or not os.path.exists(p):
        return None
    for ln in read_text(p).splitlines():
        code = ln.split(";")[0]
        if not re.match(r"\s*trigger", code, re.I) or "command" not in code.lower() or "||" not in code:
            continue
        for m in re.finditer(r"var\s*\(\s*(\d+)\s*\)\s*=\s*0\b", code, re.I):
            n = m.group(1)
            if re.search(r"var\s*\(\s*%s\s*\)\s*!=\s*0" % n, code, re.I):
                count[int(n)] = count.get(int(n), 0) + 1
    best = max(count.items(), key=lambda t: t[1]) if count else None
    if best and best[1] >= 3:
        return best[0]
    return ai_switch_var_blocks(read_text(p))


def ai_switch_var_blocks(text):
    """The same switch written over several trigger lines of a block (Zander's Mugen Remastered, the ZMR characters:
    `triggerall = !var(59)||(var(59)&&(var(50)=1))` above `triggerall = command = "x"`, and the AI's own blocks
    `triggerall = var(59) && var(50)>5` with no command). var(59) gets the AI level at round start and keeps it, so
    every player input was refused: the characters only walked (v4.2.1). A variable counts when at least 3 blocks
    that read a command refuse it (`!var(N)` / `var(N) = 0`) and at least 3 blocks without a command need it."""
    neg, pos = {}, {}
    blocks = re.split(r"(?m)^\s*\[", text)
    for b in blocks[1:]:
        lines = [ln.split(";")[0] for ln in b.splitlines()[1:]]
        trig = [ln for ln in lines if re.match(r"\s*trigger", ln, re.I)]
        if not trig:
            continue
        has_cmd = any(re.search(r"\bcommand\s*(=|!=)", ln, re.I) for ln in trig)
        seen_n, seen_p = set(), set()
        for ln in trig:
            for m in re.finditer(r"(?<![\w)!=<>])!\s*var\s*\(\s*(\d+)\s*\)(?!\s*[=<>!:])", ln, re.I):
                seen_n.add(int(m.group(1)))
            for m in re.finditer(r"var\s*\(\s*(\d+)\s*\)\s*=\s*0\b", ln, re.I):
                seen_n.add(int(m.group(1)))
            m = re.match(r"\s*trigger(?:all|\d+)\s*=\s*var\s*\(\s*(\d+)\s*\)\s*(?:&&|!=\s*0\b|>\s*0\b|$)", ln, re.I)
            if m:
                seen_p.add(int(m.group(1)))
        for n in seen_n:
            if has_cmd:
                neg[n] = neg.get(n, 0) + 1
        for n in seen_p:
            if not has_cmd:
                pos[n] = pos.get(n, 0) + 1
    cand = [(neg[n], n) for n in neg if neg[n] >= 3 and pos.get(n, 0) >= 3]
    return max(cand)[1] if cand else None


def native_ai_info(f):
    """How much built-in CPU code the character has: AILevel checks and AI-activation commands (old-style AI patches)."""
    trig = cmds = gate = 0
    early = 0           # AILevel read in the character's own Statedef -4: it runs before this mod's -4 can silence the AI
    for p in [f.get("cmd"), f.get("cns")] + list(f.get("st") or []):
        if not p or not os.path.exists(p):
            continue
        cur = None
        for ln in read_text(p).splitlines():
            m = re.match(r"\s*\[\s*statedef\s+(-?\d+)", ln, re.I)
            if m:
                cur = int(m.group(1))
            elif cur == -4 and re.search(r"\bailevelf?\b", ln.split(";")[0].split("#")[0], re.I):
                early += 1
    f["_early"] = early
    for p in [f.get("cmd"), f.get("cns")] + list(f.get("st") or []):
        if not p:
            continue
        try:
            text = read_text(p)
        except OSError:
            continue
        lines = [strip_comment(ln) for ln in text.splitlines()]
        trig += sum(len(AI_TRIGGER_RE.findall(ln)) for ln in lines)
        gate += sum(1 for ln in lines if AI_GATE_RE.search(ln))
        if p == f.get("cmd"):
            cmds += len(AI_COMMAND_RE.findall(text))
    return trig, cmds, gate


def scan_character(def_path):
    """-> dict(meta, moves, edges, notes)"""
    f = find_files(def_path)
    notes = []
    if not f["cmd"]:
        notes.append("no .cmd file found")
    cmd_secs = sections(read_text(f["cmd"])) if f["cmd"] else []
    commands = parse_commands(cmd_secs)
    all_secs = [cmd_secs] + [sections(read_text(p)) for p in [f["cns"]] + list(f["st"]) if p and os.path.exists(p)]
    CONTACT_VARS.clear()
    CONTACT_VARS.update(contact_vars(all_secs))
    cvars = command_vars(all_secs)
    if cvars:
        cmd_secs = apply_command_vars(cmd_secs, cvars)
    m1 = parse_state_minus1(cmd_secs)
    flags = set()
    for sx in all_secs:
        flags |= ai_flag_vars(sx)
    ai_targets = parse_ai_only(cmd_secs, flags)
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
        m1 += parse_state_minus1(secs)            # [Statedef -1] is allowed in any state file, not only the .cmd
        ai_targets |= parse_ai_only(secs, flags)
    hubs = find_hubs(states)
    for h in hubs:                                # moves read from an idle state of the character's own
        fake = [("statedef %d" % h, [])] + [("state %d, hub" % h, kv) for kv in states[h]["ctrls"]]
        got = parse_state_minus1(fake, only=h)
        if got:
            for g in got:
                g["hub"] = h                      # only there: a mode (Ms. Marvel's Binary flight) or an idle state
            m1 += got
            notes.append("moves are read in state %d (a mode or an idle state of its own: those inputs work only there)" % h)
    for h in find_minus1_hubs(m1, states, hubs):  # idle states whose moves are read in -1 (Kirbey's Gotengo, v4.2.2)
        for g in m1:
            if not g.get("has_ctrl") and g.get("hub") is None and set(g.get("stnos") or ()) == {h}:
                g["hub"] = h
        hubs.append(h)
        notes.append("moves are read in state %d (an idle state of its own, from -1: those inputs work only there)" % h)
    air = parse_air(read_text(f["air"])) if f["air"] else {}
    if f["air"] is None:
        notes.append("no animation (.air) file found: reach and timing unknown")

    # input buffers (helper or own variables set from commands) - KOF-style systems check those instead of commands
    buf = parse_buffers([cmd_secs] + [sections(read_text(p)) for p in [f["cns"]] + f["st"] if p], commands)
    # explod legends, numpad-named input maps, maps named after commands
    leg = {}
    for pth in [f["cmd"], f["cns"]] + list(f["st"]):
        if pth:
            leg.update(legend_buffers(read_text(pth)))
    for g in m1:
        for ref in g["bufs"]:
            if ref in buf:
                continue
            if ref[0] == "e" and ref[1] in leg:
                buf[ref] = leg[ref[1]]
            elif ref[0] == "np":
                raw = numpad_command(ref[1])
                b = raw and raw_to_buf(raw, ref[1].replace("root", "j"))
                if b:
                    buf[ref] = b
            elif ref[0] == "mc" and ref[1] in commands:
                b = raw_to_buf(commands[ref[1]], ref[1])
                if b:
                    buf[ref] = b
    if buf:
        kinds = set({"e": "explod", "np": "map", "mc": "map"}.get(k[0], "variable") for k in buf)
        notes.append("input buffer: %d buffered command(s) read through %s" % (
            len(buf), ", ".join("%ss" % k for k in sorted(kinds))))

    # one move per (command, target state); a neutral start beats a cancel-only start
    moves, by_key = [], {}
    for g in m1:
        names = g["cmds"]
        steps_list = [(n, command_steps(commands.get(n.lower()) or (n if re.fullmatch(r"[~/$>]*[UDBF]{1,2}", n) else "")))
                      for n in names]
        primary = max(steps_list, key=lambda x: len(x[1])) if steps_list else ("", [])
        if g["bufs"] and buf:
            bsteps, bnames = buffer_steps(g["bufs"], buf)
            if bsteps and len(bsteps) >= len(primary[1]):
                primary = ("buf:" + "_".join(bnames), bsteps)
        if not primary[1]:
            continue                                   # walking / holds / no button
        steps = list(primary[1])
        # buttons that must all be pressed (Command="x" && Command="y" && Command="z": a three-punch lariat)
        lone = [st[0][0] for n, st in steps_list if len(st) == 1 and st[0][1] == "b" and st[0][0] & 15 == 0]
        if len(lone) >= 2 and steps and steps[-1][1] == "b":
            bits = steps[-1][0]
            for b in lone:
                bits |= b
            steps[-1] = (bits, "b", steps[-1][2])
        for n, st in steps_list:                       # "holddown + x" style combinations
            raw = commands.get(n.lower()) or (n if re.fullmatch(r"[~/$>]*[UDBF]{1,2}", n) else "")
            if n is not primary[0] and not st and re.fullmatch(r"\s*/?\$?[UDBF]\s*", raw):
                bits = DIRS[re.sub(r"[^UDBF]", "", raw)]
                b, k, c = steps[-1]
                steps[-1] = (b | bits, k, c)
        # (`Ctrl || (Time < 2 && StateNo = [200, 399])`: usable from neutral as well as a cancel)
        # Some characters ask for the neutral states themselves instead of Ctrl: `(stateno = [0,19]) || (stateno =
        # [20,21]) || stateno = 120` (Kurumi Tokisaki) - standing, crouching, walking or in the air: from neutral too
        free = {0, 11, 20, 50}
        neutral = g.get("has_ctrl") or g.get("hub") is not None or \
            (not g["stnos"] and not g["ranges"] and not g["contact"]) or \
            (free & set(g["stnos"]) or any(lo <= f <= hi for lo, hi in g["ranges"] for f in free))
        key = (primary[0].lower(), g["to"])
        if key in by_key:
            mv = by_key[key]
            if g["explicit"]:
                if mv["explicit"]:
                    mv["stance"] = "".join(sorted(set(mv["stance"]) | set(g["stance"])))
                else:
                    mv["stance"], mv["explicit"] = g["stance"], True
            mv["cost"] = min(mv["cost"], g["power"]) if mv["cost"] and g["power"] else max(mv["cost"], g["power"])
            mv["gates"] = mv["gates"] & g.get("gates", set())
            mv["pt"] = mv.get("pt", False) and g.get("partner", False)
            if neutral:
                mv["co"] = 0
            continue
        mv = dict(cmd=primary[0], state=g["to"], steps=steps, stance=g["stance"] if g["explicit"] else "S",
                  explicit=g["explicit"], cost=g["power"], co=0 if neutral else 1, gates=set(g.get("gates", set())),
                  helper=g.get("helper", False), pt=g.get("partner", False))
        if g.get("hub") is not None:
            mv["hub"] = g["hub"]
        by_key[key] = mv
        moves.append(mv)

    # one state reached by several inputs: a motion beats a lone button (MASA's Guile offers "F+x" for his Sonic Boom
    # only in a charge-free mode), and a neutral start beats inputs that only work as a cancel from one move
    best = {}
    for mv in moves:
        rank = (mv["co"] == 0, sum(1 for b, k, _n in mv["steps"] if k != "b") >= 2)
        best[mv["state"]] = max(best.get(mv["state"], rank), rank)
    moves = [mv for mv in moves if (mv["co"] == 0, sum(1 for b, k, _n in mv["steps"] if k != "b") >= 2) >= best[mv["state"]]]
    # charge moves listed with several charge times (shorter ones only in special modes): keep the full charge
    def _nohold(mv):
        return tuple((b, k) for b, k, _n in mv["steps"])
    longest = {}
    for mv in moves:
        key = (mv["state"], _nohold(mv))
        longest[key] = max(longest.get(key, 0), sum(n for _b, k, n in mv["steps"] if k == "c"))
    moves = [mv for mv in moves if sum(n for _b, k, n in mv["steps"] if k == "c") >= longest[(mv["state"], _nohold(mv))]]
    # the same input listed for several states (an ifelse on things the scan cannot see): keep the first
    seen_in = {}
    kept_m = []
    for mv in moves:
        sig = (steps_str(mv["steps"]), mv["stance"], mv["co"], mv.get("hub"))
        prev = seen_in.get(sig)
        if prev is not None and mv["co"] == 0 and any(
                g[0] == h[0] and ((g[1] == "e" and h[1] == "e" and g[2] != h[2]) or
                                  (g[1] in "bB" and h[1] in "bB" and g[2] != h[2]))
                for g in prev["gates"] for h in mv["gates"]):
            kept_m.append(mv)                       # one input, a different move per stand / mode (var(3) = 0 / 1 / 2)
            continue
        if sig in seen_in and mv["co"] == 0:
            # versions of one input for different amounts of a resource (Miku's supers with and without notes):
            # the input works either way, so only what all versions need is kept
            seen_in[sig]["gates"] = seen_in[sig]["gates"] & mv["gates"]
            continue
        seen_in[sig] = mv
        kept_m.append(mv)
    moves = kept_m

    from collections import Counter
    name_count = Counter(re.sub(r"[^a-z0-9]+", "_", m["cmd"].lower().replace("buf:", "")).strip("_") for m in moves)
    # variables that gate moves (ammo, notes, which stand is out): AI-switch and input-buffer variables do not count
    skip_vars = {n for n in flags if isinstance(n, int)} | {r[1] for r in buf if r[0] == "r"}
    for mv in moves:
        mv["gates"] = {g for g in mv["gates"] if g[0] not in skip_vars}
    res_vars, mode_vars = {}, set()
    for g in m1:
        for n, op, v in g.get("gates", ()):
            if n in skip_vars:
                continue
            if op in "gG":                           # a move needs at least this much of it: a resource
                res_vars[n] = max(res_vars.get(n, 0), v + (1 if op == "G" else 0))
            elif op in "en":
                mode_vars.add(n)
    gate_users = {}
    for g in m1:
        for n in {gg[0] for gg in g.get("gates", ())}:
            gate_users[n] = gate_users.get(n, 0) + 1
    ids = set()
    kept = []
    for mv in moves:
        st = states.get(mv["state"])
        if not st:
            continue
        fx = state_facts(st, states)
        eff = var_effects(mv["state"], states)
        for n, (kind, val) in var_effects(mv["state"], states, depth=2).items():   # its own state only
            # the move spends a resource (one bullet per Desert Eagle shot)
            if n in res_vars and kind == "add" and val < 0:
                mv["uz"] = n
                break
        if mv.get("helper") and (fx["hitdefs"] or fx["reversal"] or fx["proj"]):
            continue                                   # helper attacks: the AI could not tell whether they came out
        if not (fx["hitdefs"] or fx["reversal"] or fx["proj"]):
            # utility moves: they change a variable other moves depend on - a reload / note-charging taunt (refill) or
            # a transformation into another stand or mode (mode); used when it is safe, outside the attack learning
            ut = None
            if mv.get("helper"):
                eff = {}                               # a helper's variables are its own, not the character's
            nbtn = sum(1 for b, k, _n in mv["steps"] if k == "b")
            cost = max(mv["cost"], fx["cost"])
            for n, (kind, val) in sorted(eff.items()):
                # transformations cost meter (C-Moon, Made in Heaven); free toggles (a stand on/off) are left alone
                if n in mode_vars and kind == "set" and cost >= 1000:
                    ut = ("mode", n, val)
                    break
            if ut is None:
                # the resource most moves depend on, a full reload (VarSet) before a top-up (VarAdd)
                cands = [(gate_users.get(n, 0), kind == "set", n, val) for n, (kind, val) in eff.items()
                         if n in res_vars and val > 0]
                if cands:
                    _u, is_set, n, val = max(cands)
                    ut = ("refill", n, val if is_set else max(res_vars[n], val))
            if ut and ut[0] == "refill" and fx["inv"]:
                ut = None                              # invincible: a dodge first (Homura's Void Field)
            if ut is None and mv.get("helper") and nbtn and cost >= 1000:
                ut = ("mode", -1, 0)                   # a super that only calls out a helper: a transformation
            if re.match(r"(ai|cpu|com)[\W_]*\d", mv["cmd"].lower().replace("buf:", "")) or \
                    (mv["steps"] and bin(mv["steps"][-1][0] >> 4).count("1") >= 4):
                ut = None                              # the character's own AI commands (ai_01: a+b+c+x+y)
            if ut and nbtn:
                mv.update(cat="util", ut=ut[0], uv=ut[1], ux=ut[2], cost=max(mv["cost"], fx["cost"]), dmg=0.0, hits=0,
                          proj=0, aa=0, gain=0, anim=fx["anim"] if fx["anim"] is not None else -1)
                a = anim_facts(air.get(fx["anim"], []), consts["xscale"]) if fx["anim"] is not None else None
                if a:
                    mv.update({k: a[k] for k in ("su", "total") if k in a})
                slug = re.sub(r"[^a-z0-9]+", "_", mv["cmd"].lower().replace("buf:", "")).strip("_") or "move"
                mid = "sc_" + ut[0] + "_" + slug[:20]
                while mid in ids:
                    mid += "_"
                ids.add(mid)
                mv["id"] = mid
                mv["_cancels"] = []
                kept.append(mv)
                continue
            if mv.get("helper"):
                continue
            # not an attack: keep the system moves the AI can use - dodges/rolls (invincible), dashes/runs (a double tap)
            # and power-up modes that cost a bar or more (Custom Combo, MAX mode); drop taunts, charging, transforms
            nbtn = sum(1 for b, k, _n in mv["steps"] if k == "b")
            dirs_only = [b for b, k, _n in mv["steps"] if k != "b"]
            if mv.get("pt") and nbtn:
                # the character's own tag system (087-B's Tag Team template and the like, for Simul teams): calling the
                # partner in (pt=tag: this one leaves) or for an assist (pt=assist: this one stays). Never an evade.
                mv["cat"], mv["ptr"] = "partner", partner_role(states, mv["state"])
            elif nbtn and max(mv["cost"], fx["cost"]) >= 1000 and "S" in mv["stance"]:
                mv["cat"], mv["buff"] = "super", 1
            elif fx["inv"] and nbtn and "S" in mv["stance"]:
                mv["cat"], mv["dir"] = "evade", fx["vx"] or (1 if any(b & 15 == 8 for b, k, _n in mv["steps"]) else 0)
            elif not nbtn and len(dirs_only) >= 2 and len(set(dirs_only)) == 1 and dirs_only[0] in (4, 8):
                mv["cat"], mv["dir"] = "move", 1 if dirs_only[0] == 8 else -1
            else:
                continue                               # taunt, charge, transformation...: nothing to use
            mv["cost"] = max(mv["cost"], fx["cost"])
            a = anim_facts(air.get(fx["anim"], []), consts["xscale"]) if fx["anim"] is not None else None
            if a:
                mv.update({k: a[k] for k in ("su", "total") if k in a})
            mv.update(dmg=0.12 if mv.get("buff") else 0.0, hits=0, proj=0, aa=0, gain=0,
                      anim=fx["anim"] if fx["anim"] is not None else -1)
            if mv.get("buff"):
                mv.update(rf=90, rb=0, su=mv.get("su") or 10)   # used up close: it only pays off if attacks follow
            slug = re.sub(r"[^a-z0-9]+", "_", mv["cmd"].lower().replace("buf:", "")).strip("_") or "move"
            mid = "sc_" + {"evade": "evade_", "move": "dash_", "partner": "team_"}.get(mv["cat"], "mode_") + slug[:20]
            while mid in ids:
                mid += "_"
            ids.add(mid)
            mv["id"] = mid
            mv["_cancels"] = []
            kept.append(mv)
            continue
        mv["cost"] = max(mv["cost"], fx["cost"])
        a = anim_facts(air.get(fx["anim"], []), consts["xscale"]) if fx["anim"] is not None else None
        if not a and fx["anim_hit"] is not None and fx["anim_hit"] != fx["anim"]:
            # the first state only flashes/pauses; reach and timing come from the state that hits
            a = anim_facts(air.get(fx["anim_hit"], []), consts["xscale"])
            if a:
                lead = sum(max(0, fr["time"]) for fr in air.get(fx["anim"], [])) if fx["anim"] is not None else 0
                a["su"] += lead
                a["total"] += lead
        if a:
            mv.update(a)
        dmg = fx["damage"] or 0
        mv["dmg"] = round(min(1.0, dmg / max(1, consts["life"])), 4)     # more than a whole life bar counts as one
        mv["hits"] = fx["hitdefs"]
        mv["proj"] = 1 if fx["proj"] else 0
        # hitflag D: hits an opponent lying on the ground (OTG); other attacks pass over a downed opponent (v3.25.4)
        if "D" in (fx.get("hitflag") or "").replace("-", "").replace("+", ""):
            mv["dn"] = 1
        mv["anim"] = fx["anim"] if fx["anim"] is not None else -1
        mv["gain"] = fx["getpower"] if fx["getpower"] is not None else 0
        attr2 = fx["attr"].split(",")[1] if "," in fx["attr"] else ""
        # TargetBind / TargetState: a throw's hold - unless the move hits with an ordinary attack first (Otika's
        # characters bind an airborne opponent after a normal or a special: attr "S, NA" - v4.2.3)
        tb_throw = fx.get("tbind") and not (attr2[1:2] in ("A", "P") and fx["hitdefs"])
        is_throw = fx["throw"] or tb_throw or "T" in attr2 or "throw" in mv["cmd"].lower() or "grab" in mv["cmd"].lower()
        nmotion = sum(1 for _, k, _n in mv["steps"] if k in ("d", "c"))
        if mv["cost"] >= 1000 or attr2.startswith("H"):
            cat = "super"
        elif is_throw:
            cat = "throw"
        elif nmotion >= 2 or any(k == "c" for _, k, _n in mv["steps"]) or mv["cost"] > 0 \
                or attr2[:1] == "S" \
                or (mv["state"] >= 1000 and sum(1 for b in (16, 32, 64, 128, 256, 512)
                                                 if mv["steps"] and mv["steps"][-1][0] & b) >= 2):
            # (attr "S, SA" = special attack; MASA's lariats are three punches at once in a 1000+ state)
            cat = "special"
        else:
            cat = "normal"
        mv["cat"] = cat
        # anti-air: a ground move whose hitbox reaches clearly above head height
        mv["aa"] = 1 if ("S" in mv["stance"] and mv.get("y1") is not None and mv["y1"] <= -110 and not mv["proj"]) else 0
        slug = re.sub(r"[^a-z0-9]+", "_", mv["cmd"].lower().replace("buf:", "")).strip("_") or "move"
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
    ai_trig, ai_cmds, ai_gate = native_ai_info(f)
    if ai_trig or ai_cmds:
        notes.append("built-in AI: %d AILevel check(s), %d AI-activation command(s) (see NativeAI.mode)" % (ai_trig, ai_cmds))
    if ai_cmds and not [m for m in moves if m.get("cat") in ("normal", "special", "super", "throw")]:
        notes.append("no player moves: this .def's command file holds only the character's built-in AI (an \"_AI\" "
                     "version?) - it plays itself; for the Adaptive AI use the character's normal .def")
    if f.get("_early"):
        notes.append("its own State -4 checks AILevel (%d line(s), e.g. a POTS-style input reader): the built-in AI is "
                     "switched off through the AI level while the adaptive AI plays" % f["_early"])
    if ai_gate:
        notes.append("inputs are ignored while AILevel is on (%d check(s)): the built-in AI is always silenced for this "
                     "character, even with NativeAI.mode = keep" % ai_gate)
    else:
        notes.append("no built-in AI found")
    # moves that cost their user life (self-damaging supers, life-draining modes)
    opp_states = set()
    for st in states.values():
        for kv in st["ctrls"]:
            d = dict(kv)
            if d.get("type", "").lower() in ("hitdef", "targetstate") and (d.get("p2stateno") or d.get("value")):
                v = first_int(d.get("p2stateno") or (d.get("value") if d.get("type", "").lower() == "targetstate" else ""), None)
                if v is not None:
                    opp_states.add(v)
    drains = drain_vars([sections(read_text(p)) for p in [f["cmd"], f["cns"]] + list(f["st"]) if p and os.path.exists(p)])
    nsd = 0
    for mv in moves:
        sd = self_damage(mv["state"], states, opp_states, drains, consts["life"],
                         skip=set(hubs) | set(m2["state"] for m2 in moves))
        if sd > 0:
            mv["sd"] = sd
            nsd += 1
    if nsd:
        notes.append("%d move(s) cost their user life: the AI keeps them for when it can afford them" % nsd)
    # moves only the character's own AI uses (no input leads to them)
    have = set(m["state"] for m in moves)
    ai_only = sorted(t for t in ai_targets if t not in have and t in states
                     and (lambda fx: fx["hitdefs"] or fx["proj"])(state_facts(states[t], states)))
    # everything the built-in AI starts on its own (moves it shares with players included), to compare with what the scan found
    ai_reach = sorted(t for t in ai_targets if t >= 200 and t in states and t not in (195,))
    # states the built-in AI starts that the scan found no input for (its shots, helpers or modes may not be readable
    # as attacks here, so they are counted whether or not a hit was found)
    ai_miss = [t for t in ai_reach if t not in have]
    if ai_only:
        notes.append("%d attack state(s) only the built-in AI can reach (no input leads to them)%s" % (
            len(ai_only), ": an AI-only character - NativeAI.mode = auto lets its own AI play" if len(ai_only) >= max(3, len(moves)) else ""))
    # inputs a move waits for after it started (follow-ups, button prompts)
    fol = parse_followups(states, commands, buf, sorted(have))
    # ... and the same written in the command file: `trigger1 = command = "seoi" && stateno = 2010` - Kirbey's Godzilla
    # holds his opponent in state 2010 (reached through his grab's p1stateno) until he picks a throw with an input or
    # the opponent mashes free (v4.1.3: the AI never picked one, so both stood locked for 1000 frames)
    seenf = set((a, b) for a, b, _st in fol)
    for g in m1:
        if g.get("contact") or g.get("has_ctrl") or g.get("ranges") or not g.get("stnos") or g["to"] in have:
            continue
        steps = []
        for n in g["cmds"]:
            st = command_steps(commands.get(n.lower(), ""))
            if len(st) > len(steps):
                steps = st
        if not steps or not any(k == "b" for _b, k, _n in steps):
            continue
        for sno in g["stnos"]:
            if sno >= 200 and sno in states and (sno, g["to"]) not in seenf and sno != g["to"]:
                seenf.add((sno, g["to"]))
                fol.append((sno, g["to"], steps))
    fol = [x for x in fol if x[1] != x[0] and x[1] not in have]   # cancels into other moves are combo routes, not prompts
    picks = intro_pickers(states)
    if picks:
        notes.append("offers a choice before the fight (state %d: up / down, then Start): the Adaptive AI tries each "
                     "and learns which wins most" % picks[0])
    uno = uno_tag(commands, states)
    if uno:
        notes.append("uses Uno Tag System: in Simul teams the Adaptive AI switches with its tag command%s"
                     % (" and calls assists" if uno["assist"] else ""))
    if add004_tag(f.get("stcommon")):
        notes.append("uses add004's tag system (its common states): in Simul teams the Adaptive AI switches with y + a + "
                     "forward and calls strikers with y + a")
    kh = keyctrl_input_helpers(states)
    if kh:
        notes.append("reads its buttons in a helper (state %s): the AI level is set to 0 while Adaptive AI plays it" % kh[0])
    meta = dict(name=f["name"], life=consts["life"], front=consts["front"], xscale=consts["xscale"], def_path=def_path, nai=ai_trig + ai_cmds, ag=1 if ai_gate else 0, a4=1 if f.get("_early") else 0,
                kh=1 if kh else 0, at=1 if add004_tag(f.get("stcommon")) else 0,
                pk=1 if picks else 0, ut=1 if uno else 0, utt=(uno or {}).get("tag", 0), uta=(uno or {}).get("assist", 0), ao=len(ai_only), ar=len(ai_reach), am=len(ai_miss), sv=SCAN_VERSION)
    aiv = ai_switch_var(f)
    if aiv is not None:
        meta["aiv"] = aiv
        notes.append("built-in AI switch in var(%d) (its moves read the player's input while it is 0): set back to 0 "
                     "while the Adaptive AI plays it with the built-in AI suppressed" % aiv)
    meta.update(power_features(moves, edges, consts["life"]))
    return dict(meta=meta, moves=moves, edges=sorted(edges), notes=notes, followups=fol)


def power_features(moves, edges, life):
    """Rough strength indicators from the scan (compared across the roster by balance_priors):
    pb = burst (mean damage of the 3 strongest moves, share of a 1000-life bar), ps = fastest normal startup (frames),
    pc = cancel routes per move (combo potential), pp = projectiles, pl = own life / 1000."""
    dm = sorted((min(1.0, max(0.0, m.get("dmg") or 0.0)) for m in moves), reverse=True)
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
    def enough(m):
        try:
            return "pb" in m and float(m.get("nm", 0) or 0) >= 3
        except (TypeError, ValueError):
            return False
    feats = {k: m for k, m in metas.items() if enough(m)}
    if len(feats) < 3:
        return {}

    limits = dict(pb=(0.0, 1.0), pc=(0.0, 100.0), ps=(0.0, 120.0), pl=(0.0, 10.0), pp=(0.0, 50.0))

    def num(m, name):
        """a feature value, kept in a sane range (old or odd scans may hold 1e300, inf or text)"""
        try:
            v = float(m.get(name) or 0)
        except (TypeError, ValueError):
            return 0.0
        lo, hi = limits[name]
        return min(hi, max(lo, v)) if math.isfinite(v) else lo

    def z(name, invert=False):
        vals = [num(m, name) for m in feats.values()]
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
    if scan["meta"].get("ag"):
        L[1] += " ag=1"
    if scan["meta"].get("aiv") is not None:
        L[1] += " aiv=%d" % scan["meta"]["aiv"]
    if scan["meta"].get("a4"):
        L[1] += " a4=1"
    if scan["meta"].get("kh"):
        L[1] += " kh=1"
    if scan["meta"].get("at"):
        L[1] += " at=1"
    if scan["meta"].get("pk"):
        L[1] += " pk=1"
    if scan["meta"].get("ut"):
        L[1] += " ut=1 utt=%d uta=%d" % (scan["meta"].get("utt") or 0, scan["meta"].get("uta") or 0)
    for k in ("ao", "ar", "am"):
        if scan["meta"].get(k):
            L[1] += " %s=%d" % (k, scan["meta"][k])
    for k in ("sv", "nm", "pb", "ps", "pc", "pp", "pl"):
        if scan["meta"].get(k) is not None:
            L[1] += " %s=%s" % (k, scan["meta"][k])
    for mv in scan["moves"]:
        fields = ["state=%d" % mv["state"], "cat=%s" % mv["cat"], "stance=%s" % mv["stance"], "cost=%d" % mv["cost"],
                  "co=%d" % mv.get("co", 0), "steps=%s" % steps_str(mv["steps"]), "cmd=%s" % enc(mv["cmd"])]
        for k in ("su", "act", "total", "rf", "rb", "y1", "y2", "hits", "proj", "aa", "dn", "anim", "gain", "dir", "buff", "sd",
                  "ut", "uv", "ux", "uz", "hub", "ptr"):
            if mv.get(k) is not None:
                fields.append("%s=%s" % (k, mv[k]))
        if mv.get("gates"):
            fields.append("rq=%s" % gates_str(mv["gates"]))
        fields.append("dmg=%s" % mv.get("dmg", 0))
        L.append("s %s %s" % (mv["id"], " ".join(fields)))
    for fr, to in scan["edges"]:
        L.append("e %s %d" % ("*" if fr < 0 else fr, to))
    for sno, to, steps in scan.get("followups", [])[:200]:
        L.append("f %d %d %s" % (sno, to, steps_str(steps)))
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
    for d in sorted(os.listdir(base), key=lambda n: (n.lower(), n)):      # the order Explorer shows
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


# ------------------------------------------------------------------ guarded scanning
# One character's files must never freeze the computer: every scan runs in a separate worker process that is stopped
# when it takes longer than TIME_LIMIT seconds or uses more than MEMORY_LIMIT_MB of memory; the character is then
# reported as failed and skipped (the AI falls back to its movelist / generic play for it).
TIME_LIMIT = 60
MEMORY_LIMIT_MB = 1500


class ScanTimeout(Exception):
    pass


def _proc_mem_mb(proc):
    """resident memory of a child process in MB, or None if it cannot be read"""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            h = int(proc._handle)
            if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(pmc), pmc.cb):
                return max(pmc.WorkingSetSize, pmc.PagefileUsage) / 1048576.0
            return None
        with open("/proc/%d/status" % proc.pid) as f:
            for ln in f:
                if ln.startswith("VmRSS:"):
                    return int(ln.split()[1]) / 1024.0
    except Exception:
        return None
    return None


class GuardedScanner:
    """Scans characters in a long-lived worker process (python aai_scan.py --worker), restarted after a stop.
    Falls back to scanning in this process if the worker cannot be started."""

    def __init__(self, time_limit=None, memory_mb=None):
        self.time_limit = TIME_LIMIT if time_limit is None else time_limit
        self.memory_mb = MEMORY_LIMIT_MB if memory_mb is None else memory_mb
        self.proc = None
        self.lines = None
        self.broken = False
        self.cmd = None                 # tests: run another worker command

    def _start(self):
        import subprocess
        import threading
        import queue
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW: no console flashing up from the GUI
        cmd = self.cmd or [sys.executable, os.path.abspath(__file__), "--worker"]
        self.proc = subprocess.Popen(list(cmd) + [str(int(self.memory_mb))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     creationflags=flags)
        self.lines = queue.Queue()
        out, q = self.proc.stdout, self.lines

        def reader():
            for ln in iter(out.readline, b""):
                q.put(ln)
            q.put(None)
        threading.Thread(target=reader, daemon=True).start()

    def stop(self):
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(5)
            except Exception:
                pass
            for f in (self.proc.stdin, self.proc.stdout):
                try:
                    f.close()
                except Exception:
                    pass
        self.proc = None

    def scan(self, def_path):
        import base64
        import pickle
        import queue
        import time
        if self.broken:
            return scan_character(def_path)
        try:
            if not self.proc or self.proc.poll() is not None:
                self._start()
            self.proc.stdin.write(base64.b64encode(os.path.abspath(def_path).encode("utf-8")) + b"\n")
            self.proc.stdin.flush()
        except Exception:
            self.stop()
            self.broken = True                                   # cannot run a worker here: scan directly
            return scan_character(def_path)
        t0 = time.time()
        while True:
            try:
                ln = self.lines.get(timeout=0.2)
            except queue.Empty:
                ln = False
            if ln is None:                                        # the worker died (out of memory, crash)
                self.stop()
                raise ScanTimeout("the scan stopped after using too much memory (over %d MB); skipped" % self.memory_mb)
            if ln:
                kind, _, data = ln.strip().partition(b" ")
                obj = pickle.loads(base64.b64decode(data))       # written by our own worker process
                if kind == b"ok":
                    return obj
                raise Exception(obj)
            el = time.time() - t0
            mem = _proc_mem_mb(self.proc)
            if mem is not None and mem > self.memory_mb:
                self.stop()
                raise ScanTimeout("the scan used more than %d MB of memory; stopped and skipped" % self.memory_mb)
            if el > self.time_limit:
                self.stop()
                raise ScanTimeout("the scan took longer than %d s; stopped and skipped" % self.time_limit)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.stop()


def worker_main(memory_mb):
    """--worker: read base64 .def paths from stdin, answer 'ok <base64 pickle>' or 'err <base64 pickle>' per line"""
    import base64
    import pickle
    try:
        import resource                                           # POSIX: a hard memory cap as well
        lim = int(memory_mb * 1.2) * 1048576
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    except Exception:
        pass
    out = sys.stdout.buffer
    for ln in sys.stdin.buffer:
        ln = ln.strip()
        if not ln:
            continue
        try:
            res = b"ok " + base64.b64encode(pickle.dumps(scan_character(base64.b64decode(ln).decode("utf-8"))))
        except MemoryError:
            return
        except Exception as e:
            res = b"err " + base64.b64encode(pickle.dumps(str(e)))
        out.write(res + b"\n")
        out.flush()


def scan_all(root, out_dir, prefix="adaptive_ai_", log=print, live=None, time_limit=None):
    """Scan every character (each in the guarded worker). live(key) is called before each one, so a slow character
    shows by name while it is being scanned."""
    with GuardedScanner(time_limit) as gs:
        return _scan_all(root, out_dir, prefix, log, live, gs)


def _scan_all(root, out_dir, prefix, log, live, gs):
    results, used = [], {}
    for dp in find_defs(root):
        key = char_key(dp)
        if key in used:      # practically impossible now; never let two characters write the same file
            results.append(dict(key=key, def_path=dp, scan=None, error="same key as %s" % used[key]))
            log("%-34s SKIPPED: same key as %s (would overwrite its scan)" % (key, used[key]))
            continue
        used[key] = dp
        if live:
            live(key)
        try:
            scan = gs.scan(dp)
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


def live_line(key):
    """console: show the character being scanned on the line its result will replace"""
    try:
        sys.stdout.write("scanning %-34s\r" % key[:34])
        sys.stdout.flush()
    except Exception:
        pass


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker_main(float(sys.argv[2]) if len(sys.argv) > 2 else MEMORY_LIMIT_MB)
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="Ikemen GO folder, a chars folder, or one character .def")
    ap.add_argument("--out", default=None, help="where to write .scan files (default: <Ikemen GO folder>/save)")
    ap.add_argument("--list", action="store_true", help="print every detected move")
    ap.add_argument("--time-limit", type=float, default=TIME_LIMIT, help="seconds before one character's scan is stopped "
                    "and skipped (default %(default)s)")
    a = ap.parse_args()
    root = a.path
    out = a.out or os.path.join(root if os.path.isdir(root) else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(root)))), "save")
    res = scan_all(root, out, live=live_line, time_limit=a.time_limit)
    if a.list:
        for r in res:
            if r["scan"]:
                print("\n== %s" % r["key"])
                for mv in r["scan"]["moves"]:
                    print("  %-18s %-8s st=%-4d stance=%-3s cost=%-5d su=%-3s reach=%-4s dmg=%.1f%%  %s%s" % (
                        mv["id"], mv["cat"], mv["state"], mv["stance"], mv["cost"], mv.get("su", "?"), mv.get("rf", "?"),
                        mv["dmg"] * 100, describe(mv), "  [cancel only]" if mv.get("co") else "")
                        + ("  [%s var(%s)%s]" % (mv["ut"], mv["uv"], " -> %s" % mv["ux"] if mv["ut"] == "mode" else " up to %s" % mv["ux"])
                           if mv.get("ut") else "")
                        + ("  [needs %s]" % gates_str(mv["gates"]) if mv.get("gates") else "")
                        + ("  [uses var(%d)]" % mv["uz"] if mv.get("uz") is not None else ""))
    if a.list:
        for r in res:
            if r["scan"] and r["scan"]["edges"]:
                print("  cancel routes of %s: %s" % (r["key"], ", ".join("%s->%d" % ("any" if f < 0 else f, t) for f, t in r["scan"]["edges"])))
    print("\n%d character(s) scanned, %d failed. Files written to %s" % (sum(1 for r in res if r["scan"]), sum(1 for r in res if r["error"]), out))


if __name__ == "__main__":
    main()
