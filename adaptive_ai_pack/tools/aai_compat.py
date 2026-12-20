"""Adaptive AI :: compatibility check of an Ikemen GO folder (v4.0)

    python tools/aai_compat.py "path/to/Ikemen GO"
    python tools/aai_compat.py --fix-mods "path/to/Ikemen GO"   (rewrite other mods' version checks for this build)

Looks at the Ikemen GO build, its [Common] States list and other mods, and the last errors, and says what could clash
with the Adaptive AI - before it costs a match. Also run by install.py after installing, and by the GUI (Home tab,
"Check compatibility"). Writes nothing except save/adaptive_ai_compat.txt.

Why: DCvsSNK Type-R (an Ikemen GO nightly of 2025.11.21, with VPFG 2.1 modules and other mods) stopped at every
character select with "data/adaptive_ai.zss:101: No comparison operator" - a trigger written the way newer builds
write it - and, once past that, the Adaptive AI switched itself off because that build names its Lua triggers in lower
case. Both are handled now (no version triggers in the pack's state files; external/adaptive_ai/compat.lua); this
check is there to catch the next thing of the kind.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OURS = ["data/adaptive_ai.zss", "data/adaptive_ai_native.zss", "data/adaptive_ai_tag.zss"]
OUR_LUA = ["external/mods/adaptive_ai.lua", "external/adaptive_ai/engine.lua", "external/adaptive_ai/compat.lua"]

OK, INFO, WARN, PROBLEM = "ok", "info", "warning", "PROBLEM"


def _read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _config(d):
    for p in ("save/config.ini", "save/config.json"):
        t = _read(os.path.join(d, p))
        if t:
            return p, t
    return None, ""


def _ini_value(text, section, key):
    sec = None
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("[") and "]" in s:
            sec = s[1:s.index("]")].strip().lower()
            continue
        if sec == section.lower() and "=" in s and not s.startswith(";"):
            k, v = s.split("=", 1)
            if k.strip().lower() == key.lower():
                return v.split(";")[0].strip()
    return None


def _strip_comments(t, zss):
    out = []
    for ln in t.splitlines():
        if zss:
            ln = ln.split("#", 1)[0]
        ln = ln.split(";", 1)[0] if not zss else ln
        out.append(ln)
    return "\n".join(out)


def engine_generation(d):
    """'1.0+' or 'pre-1.0' (or None) from the build's own files: how its common states write the MUGEN version check,
    and how its scripts name the Lua triggers (stateNo / stateno)"""
    c1 = _read(os.path.join(d, "data", "common1.cns.zss"))
    if re.search(r"mugenVersion\s*\(\s*major\s*\)", c1):
        return "1.0+"
    if re.search(r"mugenVersion\s*[<>=]", c1):
        return "pre-1.0"
    scripts = " ".join(_read(os.path.join(d, "external", "script", f)) for f in ("start.lua", "main.lua"))
    if re.search(r"\broundState\s*\(", scripts):
        return "1.0+"
    if re.search(r"\broundstate\s*\(", scripts):
        return "pre-1.0"
    return None


# Ikemen GO's own common state files (only their version checks are looked at)
STANDARD = {"functions.zss", "action.zss", "training.zss", "dizzy.zss", "guardbreak.zss", "score.zss", "system.zss",
            "tag.zss", "demo.zss", "common1.cns.zss", "rank.zss", "redlife.zss"}

# what other common-state files do that can clash with the Adaptive AI
CHECKS = [
    (r"\bsetAILevel\b", WARN, "sets characters' AI level (setAILevel): if it runs on characters the Adaptive AI "
                              "plays, the two fight over it"),
    (r"\bnoailevel\b", INFO, "switches AI level off for some characters (assertSpecial noAILevel)"),
    (r"\bai[_ ]?level\b|\bailevel\b", INFO, "reads characters' AI level: the Adaptive AI's characters read as "
                                             "human players there (its own state files are listed first for that)"),
    (r"\bassert(?:Input|Command)\b", WARN, "presses buttons for characters (assertInput / assertCommand): mixes with "
                                           "the Adaptive AI's own"),
    (r"\bmap\s*\(\s*\"?aai_", PROBLEM, "uses the Adaptive AI's maps (aai_...)"),
    (r"\b(?:noAIButtonJam|noaibuttonjam)\b", INFO, "switches the engine's random CPU buttons off"),
]


# ---------------------------------------------------------------- version checks written for another build
# Ikemen GO 1.0 changed how a MUGEN / Ikemen version is asked for: `mugenVersion(major) = 0` (1.0 and later) against
# `mugenVersion < 1.0` (before). Each build stops on the other form, for the whole file: "No comparison operator ...
# 'major) = 0'" in older builds, "Missing '(' after mugenversion" in newer ones (VPFG 2.1's action.zss on 1.0).
RE_VER_OLD = re.compile(r"\b(mugen|ikemen)version\b(?!\s*\()\s*(<=|>=|!=|<|>|=)\s*(\d+)(?:\.(\d+))?", re.I)
RE_VER_NEW = re.compile(r"\b(mugen|ikemen)version\s*\(\s*(major|minor|patch)\s*\)\s*(<=|>=|!=|<|>|=)\s*(\d+)", re.I)


def _vname(w):
    return "mugenVersion" if w.lower() == "mugen" else "ikemenVersion"


def _old_to_new(m):
    """`mugenVersion < 1.0` -> `mugenVersion(major) < 1`; with a minor version, the same as a comparison of (major,
    minor) pairs"""
    n, op, a, b = _vname(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4) or 0)
    M, mi = "%s(major)" % n, "%s(minor)" % n
    if b == 0 and op in ("<", ">="):
        return "%s %s %d" % (M, op, a)
    if op == "=":
        return "(%s = %d && %s = %d)" % (M, a, mi, b)
    if op == "!=":
        return "!(%s = %d && %s = %d)" % (M, a, mi, b)
    strict = {"<": "<", "<=": "<", ">": ">", ">=": ">"}[op]
    return "(%s %s %d || (%s = %d && %s %s %d))" % (M, strict, a, M, a, mi, op, b)


def _new_to_old(m):
    """`mugenVersion(major) = 0` -> `(mugenVersion < 1.0)`; only major versions convert (None otherwise)"""
    n, part, op, v = _vname(m.group(1)), m.group(2).lower(), m.group(3), int(m.group(4))
    if part != "major":
        return None
    lo, hi = "%d.0" % v, "%d.0" % (v + 1)
    return {"=": "(%s >= %s && %s < %s)" % (n, lo, n, hi), "!=": "!(%s >= %s && %s < %s)" % (n, lo, n, hi),
            "<": "%s < %s" % (n, lo), ">=": "%s >= %s" % (n, lo), ">": "%s >= %s" % (n, hi),
            "<=": "%s < %s" % (n, hi)}[op]


def version_mismatches(text, gen):
    """lines that use the form this build (gen: '1.0+' / 'pre-1.0') cannot read -> [(line number, text)]"""
    out = []
    rx = RE_VER_OLD if gen == "1.0+" else RE_VER_NEW if gen == "pre-1.0" else None
    if not rx:
        return out
    for i, ln in enumerate(text.splitlines(), 1):
        code = re.split(r"[;#]", ln, maxsplit=1)[0] if not ln.lstrip().startswith(("#", ";")) else ""
        if rx.search(code):
            out.append((i, ln.strip()))
    return out


def convert_version_triggers(text, gen):
    """rewrite the version checks of a file into the form build gen reads -> (new text, changed, left unconverted)"""
    changed, left = 0, 0
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith(("#", ";")):
            continue
        cut = re.search(r"[;#]", ln)
        code, rest = (ln[:cut.start()], ln[cut.start():]) if cut else (ln, "")
        if gen == "1.0+":
            new, k = RE_VER_OLD.subn(_old_to_new, code)
            changed += k
        elif gen == "pre-1.0":
            def rep(m):
                r = _new_to_old(m)
                return r if r is not None else m.group(0)
            new = RE_VER_NEW.sub(rep, code)
            left += len(RE_VER_NEW.findall(new))
            changed += len(RE_VER_NEW.findall(code)) - len(RE_VER_NEW.findall(new))
        else:
            new = code
        lines[i] = new + rest
    return "\n".join(lines), changed, left


def fix_other_mods(d, gen=None, files=None):
    """rewrite the version checks of the other [Common] States files for this build; keeps <file>.aai-bak once"""
    gen = gen or engine_generation(d)
    done = []
    if gen not in ("1.0+", "pre-1.0"):
        return done
    cfgp, cfg = _config(d)
    items = files or [x.strip() for x in (_ini_value(cfg, "Common", "States") or "").split(",") if x.strip()]
    for it in items:
        if it in OURS:
            continue
        p = os.path.join(d, it)
        if not os.path.isfile(p):
            p2 = [p + e for e in (".zss", ".cns") if os.path.isfile(p + e)]
            if not p2:
                continue
            p = p2[0]
        raw = open(p, "rb").read()
        t = raw.decode("utf-8", errors="surrogateescape")
        new, n, left = convert_version_triggers(t, gen)
        if n:
            if not os.path.exists(p + ".aai-bak"):
                with open(p + ".aai-bak", "wb") as f:
                    f.write(raw)
            with open(p, "wb") as f:
                f.write(new.encode("utf-8", errors="surrogateescape"))
        if n or left:
            done.append((os.path.relpath(p, d).replace(os.sep, "/"), n, left))
    return done


def check_states(d, cfg_text, report, gen=None):
    states = _ini_value(cfg_text, "Common", "States") or ""
    items = [x.strip() for x in states.split(",") if x.strip()]
    if not items:
        report.append((INFO, "config.ini lists no [Common] States (an older build, or a config.json one)"))
        return
    for o in OURS:
        if o not in items:
            report.append((WARN if o != OURS[0] else PROBLEM, "%s is not in [Common] States - run the installer" % o))
    pos = [items.index(o) for o in OURS if o in items]
    if pos and max(pos) >= len(pos):
        report.append((WARN, "the Adaptive AI's state files are not first in [Common] States - systems that read AI "
                             "level before them take its characters for their CPU (run the installer to fix)"))
    for it in items:
        p = os.path.join(d, it)
        if it in OURS:
            if not os.path.exists(p):
                report.append((PROBLEM, "%s is listed but missing - run the installer" % it))
            continue
        if not os.path.exists(p):
            alt = [p + ext for ext in (".zss", ".cns") if os.path.exists(p + ext)]
            if not alt:
                report.append((WARN, "[Common] States lists %s, which does not exist" % it))
                continue
            report.append((INFO, "[Common] States lists %s without its extension (%s)" % (it, os.path.basename(alt[0]))))
            p, it = alt[0], it + os.path.splitext(alt[0])[1]
        raw = _read(p)
        bad = version_mismatches(raw, gen)
        if bad:
            report.append((PROBLEM, "%s asks for the MUGEN / Ikemen version the way %s builds do - this build (%s) "
                                    "stops on it and no character loads. Line %d: %s\n  Fix: python tools/"
                                    "aai_compat.py --fix-mods \"<Ikemen GO folder>\" (keeps a .aai-bak copy). A mod made for "
                                    "another build can stop on more than this (VPFG 2.1 on Ikemen 1.0 also stops on "
                                    "'helperid'); if Ikemen.log then names another line of it, take it out of "
                                    "[Common] States"
                           % (it, "older" if gen == "1.0+" else "newer", gen, bad[0][0], bad[0][1][:120])))
        if it.replace("\\", "/").split("/")[-1].lower() in STANDARD:
            continue
        t = _strip_comments(raw, it.lower().endswith(".zss"))
        for rx, lvl, msg in CHECKS:
            if re.search(rx, t, re.I):
                report.append((lvl, "%s %s" % (it, msg)))


def check_lua_mods(d, report):
    mods = os.path.join(d, "external", "mods")
    if not os.path.isdir(mods):
        report.append((PROBLEM, "external/mods is missing - Ikemen GO will not load the Adaptive AI"))
        return
    names = sorted(f for f in os.listdir(mods) if f.lower().endswith(".lua"))
    if "adaptive_ai.lua" not in names:
        report.append((PROBLEM, "external/mods/adaptive_ai.lua is missing - run the installer"))
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(HERE)))
        names_lua = open(os.path.join(os.path.dirname(HERE), "external", "adaptive_ai", "compat.lua"),
                         encoding="utf-8").read()
        ours = set(re.findall(r'"([A-Za-z0-9_]+)"', names_lua.split("C.NAMES", 1)[1].split("}", 1)[0]))
    except (OSError, IndexError):
        ours = set()
    for f in names:
        if f == "adaptive_ai.lua":
            continue
        t = _read(os.path.join(mods, f))
        hooks = re.findall(r'hook\.add\(\s*"([^"]+)"', t)
        report.append((INFO, "other mod %s%s" % (f, " (hooks: %s)" % ", ".join(sorted(set(hooks))) if hooks else "")))
        # a mod that defines one of the trigger names the Adaptive AI calls as something else
        for n in sorted(ours):
            if re.search(r"(?m)^\s*(?:function\s+%s\s*\(|%s\s*=\s*function)" % (re.escape(n), re.escape(n)), t):
                report.append((WARN, "%s defines a global %s - the Adaptive AI calls the engine's trigger of that "
                                     "name" % (f, n)))
        if re.search(r"(?m)^\s*hook\s*=\s*", t) or re.search(r"function\s+hook\.(?:add|run)\b", t):
            report.append((WARN, "%s replaces Ikemen's hook system - the Adaptive AI runs from hook 'loop'" % f))


def check_logs(d, report):
    log = _read(os.path.join(d, "Ikemen.log"))
    try:
        stale = os.path.getmtime(os.path.join(d, "Ikemen.log")) < os.path.getmtime(os.path.join(d, OURS[0]))
    except OSError:
        stale = False
    if log:
        m = re.search(r"Error log:\s*(.*?)(?:\n\s*stack traceback|\Z)", log, re.S)
        err = (m.group(1) if m else log).strip()
        mv = re.search(r"(\S+\.(?:zss|cns)):(\d+):.*?(?:mugenversion|ikemenversion|major\) = |minor\) = )", err, re.I | re.S)
        if mv and not re.search(r"adaptive_ai", mv.group(1), re.I):
            report.append((PROBLEM, "Ikemen.log: %s line %s asks for the MUGEN / Ikemen version in a way this build "
                                    "cannot read, so no character loads. Fix: python tools/aai_compat.py --fix-mods "
                                    "\"<Ikemen GO folder>\"" % (mv.group(1), mv.group(2))))
        elif re.search(r"data/[^:\s]+\.(?:zss|cns):\d+:", err) and not re.search(r"adaptive_ai", err, re.I):
            f = re.search(r"(data/[^:\s]+\.(?:zss|cns)):(\d+):\s*(.*)", err, re.S)
            report.append((PROBLEM, "Ikemen.log: %s (line %s) stops this build from loading characters: %s\n  That file "
                                    "is another mod's, made for a different Ikemen GO build. Take it out of [Common] "
                                    "States in save/config.ini (or get its version for this build) - the Adaptive AI "
                                    "itself does not need it" % (f.group(1), f.group(2),
                                                                 " ".join(f.group(3).split())[:160])))
        elif re.search(r"adaptive_ai", err, re.I) and stale:
            report.append((INFO, "Ikemen.log is from before the Adaptive AI files were last installed; its error "
                                 "(in the Adaptive AI's files) may be fixed now: %s" %
                           " ".join(l.strip() for l in err.splitlines()[-4:] if not l.strip().startswith("[ECID"))[:200]))
        elif re.search(r"adaptive_ai", err, re.I):
            report.append((PROBLEM, "Ikemen.log: the last error was in the Adaptive AI's files:\n    " +
                           err.replace("\n", "\n    ") + "\n  Update the pack (or report this error with your "
                           "Ikemen.log); meanwhile 'install.py --no-native-flags' leaves out the newer-build features"))
        else:
            hint = ""
            if re.search(r"menu\.lua:\d+:.*'commandlist'", err):
                hint = (" - the pause menu's Command List opened in a match that set up no command lists (Random "
                        "Test does not). Not the Adaptive AI: a first line 't = t or {name = \"\", tbl = {movelistLine = 1}}' "
                        "in menu.f_commandlistRender (external/script/menu.lua) stops that crash")
            report.append((INFO, "Ikemen.log holds an error not in the Adaptive AI's files: %s%s" %
                           (err.splitlines()[0][:160], hint) if err else "Ikemen.log is there (no error text)"))
    flt = _read(os.path.join(d, "save", "adaptive_ai_faults.log"))
    if "switched off" in flt:
        # the last time it switched itself off, and the first error of that session
        offs = [m for m in re.finditer(r"\[tick \d+ \| ([0-9-]+ [0-9:]+)\] too many errors in a row", flt)]
        when = offs[-1].group(1) if offs else None
        start = flt.rfind("== Adaptive AI", 0, offs[-1].start()) if offs else -1
        cut = flt[max(start, 0):offs[-1].start()] if offs else flt
        errs = re.findall(r"runtime error \(1 in a row[^\n]*\n?", cut) or re.findall(r"runtime error[^\n]*\n?", cut)
        first = (errs[-1] if errs else "see the file").strip()[:300]
        ver = re.findall(r"== Adaptive AI (\S+),", flt[:offs[-1].start()] if offs else flt)
        try:
            import datetime
            t_off = datetime.datetime.strptime(when, "%Y-%m-%d %H:%M:%S") if when else None
            t_inst = datetime.datetime.fromtimestamp(max(os.path.getmtime(os.path.join(d, f)) for f in OUR_LUA
                                                         if os.path.isfile(os.path.join(d, f))))
            old = t_off is not None and t_off < t_inst
        except (ValueError, OSError):
            old, t_inst = False, None
        lower = "attempt to call a non-function object" in first and "engine.lua" in first
        if old:
            report.append((INFO, "save/adaptive_ai_faults.log is from the version installed before: the Adaptive AI "
                                 "switched itself off on %s, and the files now installed are from %s. Its first "
                                 "error: %s%s" % (when, t_inst.strftime("%Y-%m-%d %H:%M"), first.splitlines()[0][:200],
                                                   " - the lower-case trigger names of builds before Ikemen GO 1.0, "
                                                   "fixed in v4.0 (compat.lua)" if lower else "")))
        else:
            report.append((PROBLEM, "the Adaptive AI%s switched itself off after errors%s (save/adaptive_ai_faults.log)"
                                    ": %s" % (" " + ver[-1] if ver else "", " on " + when if when else "", first)))


def check(d):
    report = []
    d = os.path.abspath(d)
    if not os.path.isdir(d):
        return [(PROBLEM, "no such folder: %s" % d)]
    exe = [f for f in os.listdir(d) if re.search(r"\.exe$|^Ikemen_GO|Ikemen", f) and os.path.isfile(os.path.join(d, f))]
    gen = engine_generation(d)
    report.append((INFO, "Ikemen GO build: %s%s" % (gen or "unknown generation",
                                                    " (%s)" % ", ".join(exe[:2]) if exe else "")))
    if gen == "pre-1.0":
        report.append((INFO, "an older build (before 1.0): Lua triggers in lower case - external/adaptive_ai/"
                             "compat.lua maps them; the pack's state files use nothing newer than this build reads"))
    cfgp, cfg = _config(d)
    if not cfg:
        report.append((WARN, "no save/config.ini - start Ikemen GO once, then install"))
    elif cfgp.endswith(".json"):
        report.append((WARN, "save/config.json: an old build (before config.ini) - not supported"))
    else:
        check_states(d, cfg, report, gen)
        lua = _ini_value(cfg, "Common", "Lua")
        if lua is not None and "loop()" not in lua.replace(" ", ""):
            report.append((PROBLEM, "[Common] Lua = %s - 'loop()' is missing, so no mod (the Adaptive AI included) "
                                    "runs during matches" % lua))
    for p in OUR_LUA:
        if not os.path.exists(os.path.join(d, p)):
            report.append((PROBLEM, "%s is missing - run the installer" % p))
    check_lua_mods(d, report)
    check_logs(d, report)
    return report


def summary(report):
    n = {lvl: sum(1 for l, _ in report if l == lvl) for lvl in (PROBLEM, WARN, INFO)}
    if n[PROBLEM]:
        return "%d problem(s), %d warning(s)" % (n[PROBLEM], n[WARN])
    if n[WARN]:
        return "no problems, %d warning(s)" % n[WARN]
    return "no problems"


def text(report):
    order = {PROBLEM: 0, WARN: 1, INFO: 2, OK: 3}
    lines = ["Adaptive AI compatibility check: " + summary(report)]
    for lvl, msg in sorted(report, key=lambda x: order.get(x[0], 9)):
        lines.append("[%s] %s" % (lvl, msg))
    return "\n".join(lines)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    d = args[0]
    if "--fix-mods" in argv:
        done = fix_other_mods(d)
        if not done:
            print("No version checks to rewrite in the other mods' state files.")
        for f, n, left in done:
            print("%s: %d version check(s) rewritten for this build%s" % (f, n, (", %d left (minor versions - "
                  "by hand)" % left) if left else ""))
        print()
    rep = check(d)
    t = text(rep)
    print(t)
    try:
        os.makedirs(os.path.join(d, "save"), exist_ok=True)
        with open(os.path.join(d, "save", "adaptive_ai_compat.txt"), "w", encoding="utf-8") as f:
            f.write(t + "\n")
    except OSError:
        pass
    return 1 if any(l == PROBLEM for l, _ in rep) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
