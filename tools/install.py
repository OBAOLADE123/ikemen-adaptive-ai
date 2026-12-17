#!/usr/bin/env python3
"""Install / uninstall Adaptive AI into an Ikemen GO folder.

    python tools/install.py "C:/Games/Ikemen_GO"            install
    python tools/install.py "C:/Games/Ikemen_GO" --uninstall
    python tools/install.py "C:/Games/Ikemen_GO" --no-native-flags   for Ikemen builds that reject NoAILevel/NoAICheat
    python tools/install.py "C:/Games/Ikemen_GO" --fix-mods   also rewrite other mods' MUGEN/Ikemen version checks
                                                              for this build (keeps .aai-bak copies)
Later updates can come straight from GitHub:  python tools/aai_update.py "C:/Games/Ikemen_GO"  (or the GUI's Home tab).
"""
import argparse
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import re
import shutil
import sys

PACK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZSS = "data/adaptive_ai.zss"
TAG_ZSS = "data/adaptive_ai_tag.zss"           # the tag buttons w / d (Ikemen GO builds with tag mode)
NATIVE_ZSS = "data/adaptive_ai_native.zss"   # silences characters' built-in AI (needs a recent Ikemen GO build)
OUR_ORDER = [ZSS, NATIVE_ZSS, TAG_ZSS]          # listed first in [Common] States, in this order
CORE = [
    "external/adaptive_ai/compat.lua", "external/adaptive_ai/util.lua", "external/adaptive_ai/defaults.lua",
    "external/adaptive_ai/movelist.lua",
    "external/adaptive_ai/persist.lua", "external/adaptive_ai/scan.lua", "external/adaptive_ai/teach.lua",
    "external/adaptive_ai/brain.lua", "external/adaptive_ai/engine.lua", "external/mods/adaptive_ai.lua", ZSS, NATIVE_ZSS, TAG_ZSS,
]
TOOLS = [
    "adaptive_ai.default.cfg", "tools/aai_cfg.py", "tools/aai_movelist.py", "tools/aai_scan.py", "tools/adaptive_ai_gui.py",
    "tools/install.py", "tools/train.py", "tools/simulate.py", "tools/aai_update.py", "adaptive_ai.version",
    "Start Adaptive AI.bat",
]
FILES = CORE + TOOLS


def patch_config(path, add, zss=ZSS, backup=True):
    """Add/remove a state file in the [Common] States list. Keeps a .bak copy."""
    if not os.path.isfile(path):
        return "save/config.ini not found - start Ikemen GO once so it creates it, then run this again."
    text = open(path, encoding="utf-8", errors="replace").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    sec = None
    for i, ln in enumerate(lines):
        m = re.match(r"^\s*\[(.+?)\]", ln)
        if m:
            sec = m.group(1).lower()
        m = re.match(r"^(\s*States\s*=\s*)(.*)$", ln, re.I)
        if sec == "common" and m:
            items = [x.strip() for x in m.group(2).split(",") if x.strip()]
            has = zss in items
            if add:
                # ours go first, in this order (v3.25): the native file's NoAILevel has to be on before the states of
                # systems such as VPFG's universal tag read AILevel in the same frame - listed after them, VPFG took
                # the Adaptive AI for its own CPU and ignored its assist buttons
                items = items if has else items + [zss]
                ours = [x for x in OUR_ORDER if x in items]
                new = ours + [x for x in items if x not in OUR_ORDER]
                if new == items:
                    return None
                items = new
            else:
                if not has:
                    return None
                items = [x for x in items if x != zss]
            lines[i] = m.group(1) + ", ".join(items)
            if backup:
                shutil.copyfile(path, path + ".aai.bak")
            open(path, "w", encoding="utf-8", newline="").write(nl.join(lines))
            return None
    return "Could not find a 'States =' line under [Common] in %s. Add '%s' to it by hand." % (path, zss)


def common_values(ini_path, key):
    """the comma-separated values of a [Common] key in save/config.ini (States, Cmd, Air...), all numbered variants"""
    out = []
    try:
        text = open(ini_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return out
    sec = None
    for ln in text.splitlines():
        m = re.match(r"^\s*\[(.+?)\]", ln)
        if m:
            sec = m.group(1).lower()
        m = re.match(r"^\s*%s\d*\s*=\s*(.*)$" % key, ln, re.I)
        if sec == "common" and m:
            out += [x.strip() for x in m.group(1).split(";")[0].split(",") if x.strip()]
    return out


def has_tag_mode(dest):
    """Ikemen GO's tag system switches partners on the TagShiftFwd / TagShiftBack commands of the common command file
    (data/common.cmd, or the one save/config.ini names - addtag has its own); those are the w and d buttons. Builds
    without them would reject the tag file, so it is only registered where they exist."""
    cmds = common_values(os.path.join(dest, "save", "config.ini"), "Cmd") or ["data/common.cmd"]
    for rel in cmds:
        try:
            txt = open(os.path.join(dest, rel), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        if re.search(r'name\s*=\s*"TagShiftFwd"', txt, re.I) or re.search(r'^\s*command\s*=\s*w\s*$', txt, re.I | re.M):
            return True
    return False


# ------------------------------------------------------------------ addtag (removed in v3.19.3)
# v3.19 - v3.19.2 could install BurningSoul's addtag tag system. It is gone again: its switching clashed with the
# adaptive AI's. Its ideas (tag cancels, hyper cancels, assists) are now the AI's own, on Ikemen GO's tag mode.
# An installation of it made by the pack is taken out again on the next install / update.
ADDTAG_DIR = "data/addtag"
ADDTAG_STATES = ["data/addtag/Add.cns", "data/addtag/Add.zss", "data/addtag/Tag.cns"]
ADDTAG_SET = {"Air": "data/addtag/common.air", "Cmd": "data/addtag/common.cmd", "Const": "data/addtag/common.const"}
ADDTAG_FX = "data/addtag/Tag.def"
ADDTAG_STATE_FILE = "adaptive_ai_addtag.json"


def _edit_common(path, edit):
    """edit(key, values) -> new values or None for each [Common] line; writes back with the same line endings"""
    text = open(path, encoding="utf-8", errors="replace").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    sec, changed = None, False
    for i, ln in enumerate(lines):
        m = re.match(r"^\s*\[(.+?)\]", ln)
        if m:
            sec = m.group(1).lower()
        m = re.match(r"^(\s*)(\w+?)(\s*=\s*)(.*)$", ln)
        if sec == "common" and m and not ln.lstrip().startswith(";"):
            key = m.group(2)
            vals = [x.strip() for x in m.group(4).split(",") if x.strip()]
            new = edit(key, vals)
            if new is not None and new != vals:
                lines[i] = m.group(1) + key + m.group(3) + ", ".join(new)
                changed = True
    if changed:
        shutil.copyfile(path, path + ".addtag_removed.bak")
        open(path, "w", encoding="utf-8", newline="").write(nl.join(lines))
    return changed


def remove_addtag(dest):
    """take addtag out of save/config.ini (the old Air / Cmd / Const come back, its States and Fx entries go) and
    delete data/addtag if the pack installed it. Returns a message, or None if there was nothing to do."""
    import json
    ini = os.path.join(dest, "save", "config.ini")
    state_path = os.path.join(dest, "save", ADDTAG_STATE_FILE)
    ours = os.path.isfile(state_path)
    old = {}
    if ours:
        try:
            old = json.load(open(state_path, encoding="utf-8"))
        except Exception:
            old = {}
    defaults = {"Air": ["data/common.air"], "Cmd": ["data/common.cmd"], "Const": ["data/common.const"]}

    def edit(key, vals):
        k = key.lower()
        for name, val in ADDTAG_SET.items():
            if k == name.lower() and val in vals:
                return old.get(name) or defaults[name]
        if k.startswith("states"):
            return [v for v in vals if v not in ADDTAG_STATES]
        if k == "fx":
            return [v for v in vals if v.lower() != ADDTAG_FX.lower()]
        return None
    changed = os.path.isfile(ini) and _edit_common(ini, edit)
    removed = False
    if ours:
        shutil.rmtree(os.path.join(dest, ADDTAG_DIR), ignore_errors=True)
        os.remove(state_path)
        removed = True
    shutil.rmtree(os.path.join(dest, "tools", "addons", "addtag"), ignore_errors=True)
    try:
        os.rmdir(os.path.join(dest, "tools", "addons"))
    except OSError:
        pass
    if not changed and not removed:
        return None
    return ("Took addtag out of save/config.ini (backup: config.ini.addtag_removed.bak)" if changed else "") + \
        ((" and deleted " + ADDTAG_DIR) if removed else "") + \
        ". Tag cancels, hyper cancels and assists are now the adaptive AI's own, on Ikemen GO's tag mode."


def install(dest, scan=False, native_flags=True, tag=None, fix_mods=False):
    dest = os.path.abspath(dest)
    if not os.path.isdir(os.path.join(dest, "external")):
        sys.exit("'%s' does not look like an Ikemen GO folder (no 'external' directory)." % dest)
    for rel in FILES:
        src, dst = os.path.join(PACK, rel), os.path.join(dest, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copyfile(src, dst)
    cfg_dst = os.path.join(dest, "adaptive_ai.cfg")
    if not os.path.exists(cfg_dst):
        shutil.copyfile(os.path.join(PACK, "adaptive_ai.cfg"), cfg_dst)
    else:
        import aai_cfg
        added = aai_cfg.upgrade_cfg(cfg_dst, os.path.join(PACK, "adaptive_ai.cfg"))
        print("kept your existing adaptive_ai.cfg" + (" and added %d new setting(s): %s" % (len(added), ", ".join(added[:8]) + (" ..." if len(added) > 8 else "")) if added else " (already up to date)"))
    os.makedirs(os.path.join(dest, "save"), exist_ok=True)
    ini = os.path.join(dest, "save", "config.ini")
    err = patch_config(ini, True)
    print("Installed into", dest)
    if err:
        print("WARNING:", err)
    else:
        print("Registered", ZSS, "in save/config.ini (backup: config.ini.aai.bak)")
        err2 = patch_config(ini, native_flags, NATIVE_ZSS, backup=False)
        if err2:
            print("WARNING:", err2)
        elif native_flags:
            print("Registered", NATIVE_ZSS, "(switches off characters' built-in AI while Adaptive AI plays them; NativeAI.mode).")
            print("  If Ikemen GO reports an error in that file, your build is older: run this again with --no-native-flags.")
        else:
            print("Left out", NATIVE_ZSS, "(--no-native-flags): characters' built-in AI keeps running next to Adaptive AI.")
        msg = remove_addtag(dest)
        if msg:
            print(msg)
        use_tag = has_tag_mode(dest) if tag is None else tag
        err3 = patch_config(ini, use_tag, TAG_ZSS, backup=False)
        if err3:
            print("WARNING:", err3)
        elif use_tag:
            print("Registered", TAG_ZSS, "(lets the AI switch partners in tag team matches).")
        else:
            print("Left out", TAG_ZSS, "(this Ikemen GO has no TagShiftFwd command in data/common.cmd; --tag adds it anyway).")
    flt = os.path.join(dest, "save", "adaptive_ai_faults.log")
    if os.path.isfile(flt) and os.path.getsize(flt) > 0:
        # its errors are from the version installed before; kept for reference, out of the way of the new one's
        os.replace(flt, os.path.join(dest, "save", "adaptive_ai_faults.old.log"))
        print("Moved the faults log of the previous version to save/adaptive_ai_faults.old.log.")
    compat_report(dest, fix_mods)
    if scan:
        import aai_scan
        print("Scanning characters (reads their files, changes nothing)...")
        res = aai_scan.scan_all(dest, os.path.join(dest, "save"), live=aai_scan.live_line)
        print("Scanned %d character(s), %d failed." % (sum(1 for r in res if r["scan"]), sum(1 for r in res if r["error"])))
    else:
        print("Tip: run  python tools/aai_scan.py \"%s\"  (or the GUI 'Character scan' tab) so the AI knows each character's real moves." % dest)
    print("Start Ikemen GO, play a CPU match and watch the console for '[AdaptiveAI] module loaded'.")


def compat_report(dest, fix_mods=False):
    """after installing: check the build and its other mods for what stops the Adaptive AI (tools/aai_compat.py)"""
    try:
        import aai_compat
        if fix_mods:
            for f, n, left in aai_compat.fix_other_mods(dest):
                print("Rewrote %d version check(s) in %s for this Ikemen build%s." % (n, f, (" (%d left for you)" % left)
                                                                                   if left else ""))
        rep = aai_compat.check(dest)
        with open(os.path.join(dest, "save", "adaptive_ai_compat.txt"), "w", encoding="utf-8") as f:
            f.write(aai_compat.text(rep) + "\n")
        print("Compatibility check:", aai_compat.summary(rep), "(save/adaptive_ai_compat.txt)")
        for lvl, msg in rep:
            if lvl == aai_compat.PROBLEM:
                print("  PROBLEM:", msg)
        return rep
    except Exception as e:  # the check never stops an install
        print("Compatibility check skipped:", e)
        return []


def uninstall(dest):
    dest = os.path.abspath(dest)
    err = patch_config(os.path.join(dest, "save", "config.ini"), False)
    patch_config(os.path.join(dest, "save", "config.ini"), False, NATIVE_ZSS, backup=False)
    patch_config(os.path.join(dest, "save", "config.ini"), False, TAG_ZSS, backup=False)
    for rel in CORE + TOOLS[:1]:
        p = os.path.join(dest, rel)
        if os.path.exists(p):
            os.remove(p)
    shutil.rmtree(os.path.join(dest, "external", "adaptive_ai"), ignore_errors=True)
    print("Removed Adaptive AI files." + ("  WARNING: " + err if err else ""))
    print("Your adaptive_ai.cfg and learned profiles in save/ were left in place.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ikemen_dir")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--scan", action="store_true", help="also scan every character in chars/ (recommended)")
    ap.add_argument("--fix-mods", action="store_true", help="rewrite other mods' MUGEN/Ikemen version checks for this "
                                                             "build (keeps .aai-bak copies)")
    ap.add_argument("--no-native-flags", action="store_true",
                    help="do not register data/adaptive_ai_native.zss (for Ikemen builds without NoAILevel/NoAICheat)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--tag", dest="tag", action="store_true", default=None, help="register the tag buttons file even "
                   "if data/common.cmd has no TagShiftFwd command")
    g.add_argument("--no-tag", dest="tag", action="store_false", help="never register the tag buttons file")
    a = ap.parse_args()
    uninstall(a.ikemen_dir) if a.uninstall else install(a.ikemen_dir, a.scan, not a.no_native_flags, a.tag, a.fix_mods)
