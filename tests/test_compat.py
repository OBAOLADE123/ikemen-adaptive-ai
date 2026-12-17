"""v4.0: other Ikemen GO builds and the mods in them.
Run: python tests/test_compat.py

* DCvsSNK Type-R (Ikemen GO nightly 2025.11.21 + VPFG 2.1 mods): adaptive_ai.zss used `mugenVersion(major) = 0`, which
  only 1.0 and later read - every character failed to load. The reverse happens to VPFG 2.1 on 1.0 ("Missing '(' after
  mugenversion"). The pack's state files now use no version checks at all, and tools/aai_compat.py finds (and with
  --fix-mods rewrites) the other mods' checks that the build in front of it cannot read.
* The same build has its Lua triggers in lower case (stateno, roundstate...). compat.lua maps the names the Adaptive AI
  uses onto the build's own spelling; without it the AI switched itself off after 30 errors and never played.
tests/data/ikemen_lua_*.txt are the Lua function names each build registers (read from their source).
"""
import contextlib
import glob
import io
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sim
import aai_compat as AC
import install

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


def names(f):
    return set(open(os.path.join(HERE, "data", f), encoding="utf-8").read().split())


OLD, V10, DEV = names("ikemen_lua_2025-11-21.txt"), names("ikemen_lua_1.0.0.txt"), names("ikemen_lua_2026-12-15.txt")
OLD_LOWER = {n.lower() for n in OLD}
LUA = "".join(open(f, encoding="utf-8").read() for f in
              glob.glob(os.path.join(ROOT, "external", "adaptive_ai", "*.lua")) +
              [os.path.join(ROOT, "external", "mods", "adaptive_ai.lua")])
COMPAT_SRC = open(os.path.join(ROOT, "external", "adaptive_ai", "compat.lua"), encoding="utf-8").read()
C_NAMES = set(re.findall(r'"(\w+)"', COMPAT_SRC.split("C.NAMES")[1].split("}")[0]))

# ------------------------------------------------------------------ every engine trigger the Lua uses, in every build
used = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", LUA)) & (V10 | DEV)
check(len(used) >= 30, "the Adaptive AI calls %d engine triggers" % len(used))
need_alias = sorted(n for n in used if n not in OLD and n.lower() in OLD_LOWER)
check(need_alias and all(n in C_NAMES for n in need_alias),
      "every trigger the 2025.11 build spells differently is in compat.lua's list (%d: %s ...)" %
      (len(need_alias), ", ".join(need_alias[:6])))
absent = sorted(n for n in used if n.lower() not in OLD_LOWER)
check(absent == ["getMovelist"], "only getMovelist is missing from the 2025.11 build: %s" % absent)
check(re.search(r"safe\(getMovelist\)", LUA), "... and it is only ever called through safe() (pcall)")
check(all(n in V10 for n in used if n != "getMovelist") and all(n in DEV for n in used),
      "1.0 and the 2026 nightly have every trigger under the name the Lua uses")
check("external/adaptive_ai/compat.lua" in install.CORE, "the installer copies compat.lua")
check(re.search(r'pcall\(require, "external\.adaptive_ai\.compat"\)', LUA), "engine.lua loads compat.lua under pcall")

# ------------------------------------------------------------------ compat.lua in a build with lower-case triggers
L = sim.LuaRuntime(unpack_returned_tuples=True)
L.execute("package.path = '%s/?.lua;' .. package.path" % ROOT.replace("\\", "/"))
L.execute("""
    for _, n in ipairs({'stateno', 'roundstate', 'movetype', 'roundno', 'posX'}) do
        _G[n] = function() return n end
    end
    stateNo = nil; roundState = nil
    C = require('external.adaptive_ai.compat')
""")
check(L.eval("stateNo()") == "stateno" and L.eval("roundState()") == "roundstate" and L.eval("moveType()") == "movetype",
      "stateNo / roundState / moveType reach the build's stateno / roundstate / movetype")
check(L.eval("posX()") == "posX", "a name the build already has is left alone")
al = set(L.eval("table.concat(C.aliased, ',')").split(","))
check({"stateNo", "roundState", "moveType", "roundNo"} <= al and "posX" not in al, "C.aliased lists what was mapped")
check("lifeMax" in L.eval("table.concat(C.missing, ',')"), "names the build has in no spelling are listed as missing")
note = L.eval("C.note()")
check(note and "older Ikemen GO build" in note and "this build has no" in note, "one console line says so: " + str(note)[:80])
L.execute("""
    for _, n in ipairs(C.NAMES) do _G[n] = function() end end
    C.install()
""")
check(L.eval("C.note()") is None, "a 1.0+ build gets no note")
L.execute("getMovelist = nil; C.install()")
check(L.eval("C.note()") is None, "... nor one without getMovelist (optional: the 2025.11 nightly has none)")

# ------------------------------------------------------------------ our state files: no version checks
for f in AC.OURS:
    t = open(os.path.join(ROOT, f), encoding="utf-8").read()
    code = "\n".join(l.split(";")[0].split("#")[0] for l in t.splitlines())
    check(not re.search(r"(mugen|ikemen)version", code, re.I), "%s asks no MUGEN / Ikemen version (reads in every build)" % f)

# ------------------------------------------------------------------ version checks written for another build
OLD_FORMS = ["if mugenVersion < 1.0 {", "trigger1 = mugenversion >= 1.0", "if ikemenversion = 1.0 {",
             "trigger1 = mugenversion = 1.1"]
NEW_FORMS = ["if mugenVersion(major) = 0 {", "trigger1 = mugenVersion(major) != 1", "if mugenVersion(major) >= 1 {"]
for t in OLD_FORMS:
    check(AC.version_mismatches(t, "1.0+") and not AC.version_mismatches(t, "pre-1.0"), "1.0+ stops on: " + t)
for t in NEW_FORMS:
    check(AC.version_mismatches(t, "pre-1.0") and not AC.version_mismatches(t, "1.0+"), "pre-1.0 stops on: " + t)
check(not AC.version_mismatches("; if mugenVersion < 1.0 {\n# mugenVersion(major) = 0", "1.0+") and
      not AC.version_mismatches("x = 1 ; mugenVersion < 1.0", "1.0+"), "comments are not read")
conv = {"mugenVersion < 1.0": "mugenVersion(major) < 1", "mugenversion >= 1.0": "mugenVersion(major) >= 1",
        "mugenversion = 1.1": "(mugenVersion(major) = 1 && mugenVersion(minor) = 1)",
        "ikemenVersion != 1.0": "!(ikemenVersion(major) = 1 && ikemenVersion(minor) = 0)"}
for a, b in conv.items():
    new, n, left = AC.convert_version_triggers("if %s {" % a, "1.0+")
    check(new == "if %s {" % b and n == 1, "1.0+: %s -> %s" % (a, b))
back = {"mugenVersion(major) = 0": "(mugenVersion >= 0.0 && mugenVersion < 1.0)",
        "mugenVersion(major) >= 1": "mugenVersion >= 1.0", "mugenVersion(major) != 1": "!(mugenVersion >= 1.0 && mugenVersion < 2.0)"}
for a, b in back.items():
    new, n, left = AC.convert_version_triggers("trigger1 = " + a, "pre-1.0")
    check(new == "trigger1 = " + b and n == 1, "pre-1.0: %s -> %s" % (a, b))
new, n, left = AC.convert_version_triggers("trigger1 = ikemenVersion(minor) = 0", "pre-1.0")
check(n == 0 and left == 1, "a minor-version check it cannot turn into the old form is left and counted")
new, n, left = AC.convert_version_triggers("if mugenVersion < 1.0 { ; mugenVersion < 1.0\n", "1.0+")
check(new == "if mugenVersion(major) < 1 { ; mugenVersion < 1.0\n", "the comment after the code stays as written")

# ------------------------------------------------------------------ a Type-R-like folder on a 1.0 build
d = tempfile.mkdtemp()
try:
    os.makedirs(os.path.join(d, "data", "VPFG_2.1"))
    os.makedirs(os.path.join(d, "save"))
    os.makedirs(os.path.join(d, "external", "script"))
    for f in AC.OURS:
        shutil.copy(os.path.join(ROOT, f), os.path.join(d, f))
    open(os.path.join(d, "data", "common1.cns.zss"), "w").write("if mugenVersion(major) = 0 {\n}\n")
    open(os.path.join(d, "external", "script", "main.lua"), "w").write("if roundState() == 2 then end\n")
    vp = os.path.join(d, "data", "VPFG_2.1", "action.zss")
    open(vp, "w", newline="\r\n").write("[StateDef -2]\n; mugenVersion < 1.0 in a comment\nif mugenVersion < 1.0 {\n"
                                        "  null{}\n}\n")
    open(os.path.join(d, "data", "VPFG_2.1", "autostagecamera.zss"), "w").write("[StateDef -2]\nif mugenversion >= 1.0 {}\n")
    open(os.path.join(d, "data", "action.zss"), "w").write("if mugenVersion(major) = 0 {}\n")
    open(os.path.join(d, "save", "config.ini"), "w").write(
        "[Common]\nStates = data/adaptive_ai.zss, data/adaptive_ai_native.zss, data/adaptive_ai_tag.zss, "
        "data/action.zss, data/VPFG_2.1/action.zss, data/VPFG_2.1/autostagecamera\n")
    check(AC.engine_generation(d) == "1.0+", "the build is told apart by its common1.cns.zss")
    rep = AC.check(d)
    probs = [m for l, m in rep if l == AC.PROBLEM]
    check(any("VPFG_2.1/action.zss" in m and "Line 3" in m for m in probs),
          "the VPFG file is a PROBLEM, with the line Ikemen GO would stop on")
    check(any("autostagecamera" in m for m in probs), "... also when [Common] States leaves out its extension")
    check(not any(m.startswith("data/action.zss") for m in probs), "the build's own action.zss is not flagged")
    check(any(l == AC.INFO and "without its extension" in m for l, m in rep), "a missing extension is only info now")
    raw = open(vp, "rb").read()
    done = AC.fix_other_mods(d)
    check(sorted(f for f, n, l in done) == ["data/VPFG_2.1/action.zss", "data/VPFG_2.1/autostagecamera.zss"],
          "--fix-mods rewrites both mods' files, not the Adaptive AI's: %s" % done)
    check(open(vp + ".aai-bak", "rb").read() == raw, "... keeping the original as .aai-bak")
    fixed = open(vp, "rb").read()
    check(b"if mugenVersion(major) < 1 {\r\n" in fixed and b"; mugenVersion < 1.0 in a comment\r\n" in fixed,
          "... line endings and comments as they were")
    check(not [m for l, m in AC.check(d) if l == AC.PROBLEM and "VPFG" in m], "after the fix: no problems with the mods")
    AC.fix_other_mods(d)
    check(open(vp + ".aai-bak", "rb").read() == raw, "running it again keeps the first backup")
    # Ikemen.log
    log = os.path.join(d, "Ikemen.log")
    open(log, "w").write("Error log:\nmain.lua:1162: data/VPFG_2.1/action.zss:1875:\nMissing '(' after mugenversion\n")
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.PROBLEM and "--fix-mods" in r[0][1], "Ikemen.log: another mod's version error -> the fix")
    open(log, "w").write("Error log:\nmain.lua:1162: data/VPFG_2.1/shadowassist.zss:455:\n"
                         "Unknown state controller parameter(s): helperid\n")
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.PROBLEM and "Take it out of [Common] States" in r[0][1],
          "Ikemen.log: any other error in another mod's file -> take it out")
    open(log, "w").write("Error log:\nstart.lua:1705: chars/Kyo/Kyo.def:\ndata/adaptive_ai.zss:101:\n"
                         "No comparison operator\nToken = '(' String = 'major) = 0'\n[ECID 3]\n")
    os.utime(log, (time.time() - 3600, time.time() - 3600))
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.INFO and "before" in r[0][1], "an Ikemen.log older than the installed files is only info")
    os.utime(log, None)
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.PROBLEM, "... a newer one is a PROBLEM")
    # the installer's report
    rep = install.compat_report(d)
    check(os.path.isfile(os.path.join(d, "save", "adaptive_ai_compat.txt")) and rep,
          "the installer runs the check and writes save/adaptive_ai_compat.txt")
finally:
    shutil.rmtree(d, ignore_errors=True)

# ------------------------------------------------------------------ v4.0.2: a faults log from the version before
import datetime
FAULTS = ("[tick 1 | 2026-12-17 14:28:09] runtime error (1 in a row, 1 total): .\\external\\adaptive_ai\\engine.lua:849: "
          "attempt to call a non-function object\nstack traceback:\n\t...\n"
          "[tick 30 | 2026-12-17 15:01:22] too many errors in a row - Adaptive AI is switched off for this session\n")
d = tempfile.mkdtemp()
try:
    os.makedirs(os.path.join(d, "save"))
    os.makedirs(os.path.join(d, "external", "adaptive_ai"))
    open(os.path.join(d, "save", "adaptive_ai_faults.log"), "w").write(FAULTS)
    eng = os.path.join(d, "external", "adaptive_ai", "engine.lua")
    open(eng, "w").write("-- x")
    t = datetime.datetime(2026, 12, 17, 15, 50).timestamp()
    os.utime(eng, (t, t))
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.INFO and "from the version installed before" in r[0][1] and "fixed in v4.0" in r[0][1],
          "a faults log older than the installed files is info, not a PROBLEM (the Type-R report): %s" % r[0][1][:90])
    t = datetime.datetime(2026, 12, 17, 14, 0).timestamp()
    os.utime(eng, (t, t))
    r = []
    AC.check_logs(d, r)
    check(r and r[0][0] == AC.PROBLEM and "15:01:22" in r[0][1], "a newer one is still a PROBLEM, with its time")
    open(os.path.join(d, "save", "adaptive_ai_faults.log"), "w").write(
        "== Adaptive AI 4.0.2, session started 2026-12-17 16:00:00\n" + FAULTS.replace("14:28", "16:00").replace("15:01", "16:01"))
    r = []
    AC.check_logs(d, r)
    check(r and "Adaptive AI 4.0.2 switched itself off" in r[0][1], "... naming the version that wrote it")
    open(os.path.join(d, "save", "config.ini"), "w").write("[Common]\nStates = data/functions.zss\n")
    open(os.path.join(d, "save", "adaptive_ai_faults.log"), "w").write(FAULTS)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        install.install(d)
    check(not os.path.exists(os.path.join(d, "save", "adaptive_ai_faults.log")) and
          open(os.path.join(d, "save", "adaptive_ai_faults.old.log")).read() == FAULTS,
          "installing moves the old faults log aside (save/adaptive_ai_faults.old.log)")
finally:
    shutil.rmtree(d, ignore_errors=True)
from ikemen_stub import Env
e = Env()
e.set_slots([dict(pn=1, name="Hero", ai=6, posX=100), dict(pn=2, name="Foe", ai=0, posX=600)])
e.step(2)
eng = e.L.eval("package.loaded['external.adaptive_ai.engine']")
eng.fault("test fault")
eng.fault("second")
fl = open(os.path.join(e.tmp, "adaptive_ai_faults.log"), encoding="utf-8").read().splitlines()
check(fl[0].startswith("== Adaptive AI ") and "session started" in fl[0] and fl[1].endswith("test fault")
      and fl[2].endswith("second") and sum(1 for l in fl if l.startswith("==")) == 1,
      "the faults log starts each session with the pack version (once): %s" % fl[0])

print("\n%d/%d passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
