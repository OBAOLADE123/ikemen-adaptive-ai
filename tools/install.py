#!/usr/bin/env python3
"""Install / uninstall Adaptive AI into an Ikemen GO folder.

    python tools/install.py "C:/Games/Ikemen_GO"            install
    python tools/install.py "C:/Games/Ikemen_GO" --uninstall
    python tools/install.py "C:/Games/Ikemen_GO" --no-native-flags   for Ikemen builds that reject NoAILevel/NoAICheat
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
CORE = [
    "external/adaptive_ai/util.lua", "external/adaptive_ai/defaults.lua", "external/adaptive_ai/movelist.lua",
    "external/adaptive_ai/persist.lua", "external/adaptive_ai/scan.lua", "external/adaptive_ai/teach.lua",
    "external/adaptive_ai/brain.lua", "external/adaptive_ai/engine.lua", "external/mods/adaptive_ai.lua", ZSS, NATIVE_ZSS, TAG_ZSS,
]
TOOLS = [
    "adaptive_ai.default.cfg", "tools/aai_cfg.py", "tools/aai_movelist.py", "tools/aai_scan.py", "tools/adaptive_ai_gui.py",
    "tools/install.py", "tools/train.py", "tools/simulate.py", "tools/aai_update.py", "adaptive_ai.version",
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
            if add and has or (not add and not has):
                return None
            items = items + [zss] if add else [x for x in items if x != zss]
            lines[i] = m.group(1) + ", ".join(items)
            if backup:
                shutil.copyfile(path, path + ".aai.bak")
            open(path, "w", encoding="utf-8", newline="").write(nl.join(lines))
            return None
    return "Could not find a 'States =' line under [Common] in %s. Add '%s' to it by hand." % (path, zss)


def has_tag_mode(dest):
    """Ikemen GO's tag system switches partners on the TagShiftFwd / TagShiftBack commands of data/common.cmd (the w
    and d buttons). Builds without them would reject the tag file, so it is only registered where they exist."""
    try:
        txt = open(os.path.join(dest, "data", "common.cmd"), encoding="utf-8", errors="replace").read()
    except OSError:
        return False
    return bool(re.search(r'name\s*=\s*"TagShiftFwd"', txt, re.I))


def install(dest, scan=False, native_flags=True, tag=None):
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
        use_tag = has_tag_mode(dest) if tag is None else tag
        err3 = patch_config(ini, use_tag, TAG_ZSS, backup=False)
        if err3:
            print("WARNING:", err3)
        elif use_tag:
            print("Registered", TAG_ZSS, "(lets the AI switch partners in tag team matches).")
        else:
            print("Left out", TAG_ZSS, "(this Ikemen GO has no TagShiftFwd command in data/common.cmd; --tag adds it anyway).")
    if scan:
        import aai_scan
        print("Scanning characters (reads their files, changes nothing)...")
        res = aai_scan.scan_all(dest, os.path.join(dest, "save"), live=aai_scan.live_line)
        print("Scanned %d character(s), %d failed." % (sum(1 for r in res if r["scan"]), sum(1 for r in res if r["error"])))
    else:
        print("Tip: run  python tools/aai_scan.py \"%s\"  (or the GUI 'Character scan' tab) so the AI knows each character's real moves." % dest)
    print("Start Ikemen GO, play a CPU match and watch the console for '[AdaptiveAI] module loaded'.")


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
    ap.add_argument("--no-native-flags", action="store_true",
                    help="do not register data/adaptive_ai_native.zss (for Ikemen builds without NoAILevel/NoAICheat)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--tag", dest="tag", action="store_true", default=None, help="register the tag buttons file even "
                   "if data/common.cmd has no TagShiftFwd command")
    g.add_argument("--no-tag", dest="tag", action="store_false", help="never register the tag buttons file")
    a = ap.parse_args()
    uninstall(a.ikemen_dir) if a.uninstall else install(a.ikemen_dir, a.scan, not a.no_native_flags, a.tag)
