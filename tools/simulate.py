#!/usr/bin/env python3
"""Adaptive AI - match simulator and timeout tuner.

Runs batches of real CPU-vs-CPU matches in Ikemen GO, reads how every round ended from
save/adaptive_ai_rounds.csv (written by the module), and reports KOs versus time-outs per character.
With --tune it suggests per-character settings for characters whose rounds keep running out the clock;
with --apply it writes them into adaptive_ai.cfg ([char:<key>] sections, a .bak copy is kept) and can
repeat batch -> tune for several cycles until the time-out rate drops below the target.

Examples (run from anywhere):
    python tools/simulate.py "C:/Games/Ikemen_GO" --pairs kfm:kfm --matches 5
    python tools/simulate.py "C:/Games/Ikemen_GO" --pairs ryu:ken,kfm:ryu --matches 4 --time 60 --tune --apply --cycles 3
    python tools/simulate.py "C:/Games/Ikemen_GO" --random 6 --matches 2          # 6 random pairs from chars/
    python tools/simulate.py "C:/Games/Ikemen_GO" --report                         # summarise every round logged so far
    python tools/simulate.py "C:/Games/Ikemen_GO" --pairs ryu:ken --tmode simul --partners kfm:kfm   # 2v2

Every launch is one match: Ikemen GO plays --rounds rounds and quits. '-loadmotif' is always passed so external
mods (this module) are loaded for command-line matches. --fast adds Ikemen's -speedtest (much faster, no rendering
of every frame); if your build misbehaves with it, use --speed 9 instead.
"""
import argparse
import csv
import io
import os
import random
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aai_cfg  # noqa: E402

EXE_NAMES = ("Ikemen_GO.exe", "Ikemen_GO_x86.exe", "Ikemen_GO_Linux", "Ikemen_GO_LinuxARM", "Ikemen_GO_MacOS", "Ikemen_GO_MacOSARM",
             "Ikemen_GO", "ikemen_go")

# tuning steps: (setting, change, limit) applied to a character whose rounds keep timing out
TUNE_STEPS = [
    ("Positioning.aggression", +0.1, 0.9),
    ("Stalemate.seconds", -1, 3),
    ("Stalemate.escape_seconds", -2, 6),
    ("Stalemate.timer_urgency_seconds", +10, 60),
]
TURTLE_STEPS = [
    ("Guard.turtle_throw_bonus", +0.3, 2.5),
    ("Guard.turtle_approach", +0.2, 1.6),
    ("Guard.turtle_block_ratio", -0.05, 0.4),
]


# ------------------------------------------------------------------ paths
def find_exe(folder, exe=None):
    if exe:
        return exe if os.path.isabs(exe) else os.path.join(folder, exe)
    for n in EXE_NAMES:
        p = os.path.join(folder, n)
        if os.path.isfile(p):
            return p
    return None


def cfg_path(folder):
    return os.path.join(folder, "adaptive_ai.cfg")


def data_dir(folder):
    prefix = "save/adaptive_ai_"
    cp = cfg_path(folder)
    if os.path.isfile(cp):
        for s in aai_cfg.load_settings(cp):
            if s.section == "General" and s.key == "data_prefix":
                prefix = s.value
    d = os.path.dirname(prefix.replace("\\", "/"))
    return d if os.path.isabs(d) else os.path.join(folder, d)


def rounds_path(folder):
    return os.path.join(data_dir(folder), "adaptive_ai_rounds.csv")


def faults_path(folder):
    return os.path.join(data_dir(folder), "adaptive_ai_faults.log")


def report_path(folder):
    return os.path.join(data_dir(folder), "adaptive_ai_simulate.log")


def file_size(p):
    try:
        return os.path.getsize(p)
    except OSError:
        return 0


def read_from(path, offset):
    """Text appended to `path` since `offset` (handles the file being rotated in between)."""
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        f.seek(offset if offset <= size else 0)
        return f.read().decode("utf-8", errors="replace")


# ------------------------------------------------------------------ round log
FIELDS = ("date,mode,match,round,p1,p2,winner,cause,seconds,p1_life,p2_life,p1_attacks,p1_hits,p1_blocked,p1_throws,"
          "p2_attacks,p2_hits,p2_blocked,p2_throws,p1_builtin_ai,p2_builtin_ai,p1_push,p2_push").split(",")


def parse_rounds(text):
    rows = []
    for rec in csv.reader(io.StringIO(text)):
        if not rec or rec[0] == "date" or len(rec) < 9:
            continue
        r = dict(zip(FIELDS, rec))
        for k in FIELDS[8:]:
            try:
                r[k] = float(r.get(k, 0) or 0)
            except ValueError:
                r[k] = 0.0
        rows.append(r)
    return rows


def summarize(rows):
    """Overall and per-character statistics."""
    tot = {"rounds": len(rows), "ko": 0, "timeout": 0, "other": 0, "secs": 0.0}
    chars = {}
    for r in rows:
        c = r.get("cause", "")
        tot["ko" if c == "ko" else "timeout" if c == "timeout" else "other"] += 1
        tot["secs"] += r.get("seconds", 0)
        for side in ("p1", "p2"):
            for key in [k for k in r.get(side, "").split("+") if k]:
                s = chars.setdefault(key, {"rounds": 0, "timeouts": 0, "wins": 0, "atk": 0, "hit": 0, "blk": 0, "thr": 0, "native": 0})
                s["rounds"] += 1
                s["timeouts"] += c == "timeout"
                s["wins"] += r.get("winner") == side
                s["atk"] += r.get(side + "_attacks", 0)
                s["hit"] += r.get(side + "_hits", 0)
                s["blk"] += r.get(side + "_blocked", 0)
                s["thr"] += r.get(side + "_throws", 0)
                s["native"] += r.get(side + "_builtin_ai", 0)
    return tot, chars


def format_summary(tot, chars, title):
    n = max(1, tot["rounds"])
    out = ["== %s ==" % title,
           "rounds %d   KO %d (%.0f%%)   time-out %d (%.0f%%)   other/unknown %d   average round %.1fs"
           % (tot["rounds"], tot["ko"], 100.0 * tot["ko"] / n, tot["timeout"], 100.0 * tot["timeout"] / n, tot["other"], tot["secs"] / n)]
    if chars:
        out.append("%-28s %6s %8s %6s %8s %8s %7s %s" % ("character", "rounds", "timeout%", "win%", "hit%", "blocked%", "throws", "notes"))
        for key, s in sorted(chars.items(), key=lambda kv: -kv[1]["timeouts"] / max(1, kv[1]["rounds"])):
            notes = []
            if s["native"] > 0:
                notes.append("built-in AI acted %d times" % s["native"])
            if s["atk"] > 20 and s["thr"] == 0 and s["blk"] > s["hit"]:
                notes.append("no throws found: add its throw input (Moves.throw_combos or [Macros])")
            out.append("%-28s %6d %7.0f%% %5.0f%% %7.0f%% %7.0f%% %7d %s" % (
                key[:28], s["rounds"], 100.0 * s["timeouts"] / max(1, s["rounds"]), 100.0 * s["wins"] / max(1, s["rounds"]),
                100.0 * s["hit"] / max(1, s["atk"]), 100.0 * s["blk"] / max(1, s["atk"]), s["thr"], "; ".join(notes)))
    return "\n".join(out)


# ------------------------------------------------------------------ tuning
def current_value(settings, overrides, key, setting):
    sec, k = setting.split(".", 1)
    ov = overrides.get("char", {}).get(key, {})
    if setting in ov:
        return float(ov[setting])
    for s in settings:
        if s.section.lower() == sec.lower() and s.key == k:
            return float(s.value)
    return None


def blame(rows, target, min_rounds=3):
    """Characters to tune. The worst offender is picked first; rounds it took part in are then set aside, so a
    character that merely kept meeting it (or a mirror-match partner) is not blamed as well."""
    flagged, left = [], list(rows)
    while True:
        rate = {}
        for r in left:
            keys = set(k for side in ("p1", "p2") for k in r.get(side, "").split("+") if k)
            for k in keys:
                n, t = rate.get(k, (0, 0))
                rate[k] = (n + 1, t + (r.get("cause") == "timeout"))
        cands = [(t / n, n, k) for k, (n, t) in rate.items() if n >= min_rounds and t / n > target]
        if not cands:
            return flagged
        _, _, worst = max(cands)
        flagged.append(worst)
        left = [r for r in left if worst not in set(k for side in ("p1", "p2") for k in r.get(side, "").split("+") if k)]


def suggest(folder, chars, target, min_rounds=3, rows=None):
    """{char key: {setting: new value}} for characters whose time-out rate is above target."""
    cp = cfg_path(folder)
    settings, ov = aai_cfg.load_settings(cp), aai_cfg.load_overrides(cp)
    out = {}
    who = set(blame(rows, target, min_rounds)) if rows is not None else None
    for key, s in chars.items():
        if s["rounds"] < min_rounds or s["timeouts"] / s["rounds"] <= target:
            continue
        if who is not None and key not in who:
            continue
        steps = list(TUNE_STEPS)
        if s["atk"] > 0 and s["blk"] / s["atk"] > 0.35:
            steps += TURTLE_STEPS
        ch = {}
        for setting, delta, limit in steps:
            cur = current_value(settings, ov, key, setting)
            if cur is None:
                continue
            new = min(limit, cur + delta) if delta > 0 else max(limit, cur + delta)
            if abs(new - cur) > 1e-9:
                ch[setting] = ("%d" % new) if float(new).is_integer() and abs(delta) >= 1 else ("%.2f" % new)
        # keep escape after the first push
        if "Stalemate.escape_seconds" in ch or "Stalemate.seconds" in ch:
            sec = float(ch.get("Stalemate.seconds", current_value(settings, ov, key, "Stalemate.seconds") or 6))
            esc = float(ch.get("Stalemate.escape_seconds", current_value(settings, ov, key, "Stalemate.escape_seconds") or 12))
            if esc < sec + 2:
                ch["Stalemate.escape_seconds"] = "%d" % (sec + 2)
        if ch:
            out[key] = ch
    return out


def apply_suggestions(folder, sugg):
    cp = cfg_path(folder)
    shutil.copyfile(cp, cp + ".sim.bak")
    ov = aai_cfg.load_overrides(cp)
    for key, ch in sugg.items():
        ov.setdefault("char", {}).setdefault(key, {}).update(ch)
    aai_cfg.write_settings({}, ov, cp)


# ------------------------------------------------------------------ characters
def list_chars(folder):
    """Character names usable with -p1: folders in chars/ that hold a .def of the same name (or any .def)."""
    root = os.path.join(folder, "chars")
    out = []
    if not os.path.isdir(root):
        return out
    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            continue
        defs = [f for f in os.listdir(p) if f.lower().endswith(".def")]
        if not defs:
            continue
        same = [f for f in defs if f[:-4].lower() == d.lower()]
        out.append(d if same else d + "/" + defs[0])
    return out


def parse_pairs(text):
    pairs = []
    for item in (text or "").split(","):
        item = item.strip()
        if not item:
            continue
        a, _, b = item.partition(":")
        pairs.append((a.strip(), (b or a).strip()))
    return pairs


# ------------------------------------------------------------------ running matches
def build_cmd(a, exe, p1, p2, partners=None):
    cmd = [exe, "-p1", p1, "-p2", p2, "-p1.ai", str(a.ai), "-p2.ai", str(a.ai), "-rounds", str(a.rounds), "-loadmotif"]
    if a.stage:
        cmd += ["-s", a.stage]
    if a.time:
        cmd += ["-time", str(a.time)]
    if a.tmode and a.tmode != "single" and partners:
        # Ikemen's main.lua reads -tmode1/-tmode2 as numbers (tonumber): 0 single, 1 simul, 2 turns, 3 tag. A name gave
        # nil there and the match never started (found running Ikemen GO 1.0 in v3.23.1).
        tm = str(TMODE_NUM[a.tmode])
        cmd += ["-tmode1", tm, "-tmode2", tm, "-p3", partners[0], "-p4", partners[1], "-p3.ai", str(a.ai), "-p4.ai", str(a.ai)]
    if a.fast:
        cmd.append("-speedtest")
    elif a.speed is not None:
        cmd += ["-speed", str(a.speed)]
    if a.nosound:
        cmd.append("-nosound")
    if a.windowed:
        cmd.append("-windowed")
    return cmd


def run_batch(a, folder, exe, pairs, partners, log):
    rp, fp = rounds_path(folder), faults_path(folder)
    r0, f0 = file_size(rp), file_size(fp)
    launched = failed = 0
    limit = max(120, a.rounds * ((a.time or 99) + 25) * 3)
    for i in range(a.matches):
        for (p1, p2) in pairs:
            launched += 1
            cmd = build_cmd(a, exe, p1, p2, partners)
            log("match %d/%d  %s vs %s" % (launched, a.matches * len(pairs), p1, p2))
            if a.dry_run:
                log("   " + " ".join(cmd))
                continue
            try:
                rc = subprocess.call(cmd, cwd=folder, timeout=limit)
                if rc != 0:
                    failed += 1
                    log("   Ikemen GO exited with code %s" % rc)
            except subprocess.TimeoutExpired:
                failed += 1
                log("   match took longer than %ds and was stopped" % limit)
            except OSError as e:
                log("   could not start Ikemen GO: %s" % e)
                return [], "", launched, launched
    rows = parse_rounds(read_from(rp, r0))
    faults = read_from(fp, f0)
    return rows, faults, launched, failed


TMODE_NUM = {"single": 0, "simul": 1, "turns": 2, "tag": 3}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ikemen_dir")
    ap.add_argument("--exe", help="Ikemen GO executable (default: found in the folder)")
    ap.add_argument("--pairs", default="", help="comma separated p1:p2 character names, e.g. kfm:kfm,ryu:ken")
    ap.add_argument("--random", type=int, default=0, help="add N random pairs from chars/")
    ap.add_argument("--matches", type=int, default=3, help="matches per pair and cycle")
    ap.add_argument("--rounds", type=int, default=3, help="rounds per match (Ikemen quits after this many)")
    ap.add_argument("--time", type=int, default=0, help="round time in seconds (0 = your Ikemen setting)")
    ap.add_argument("--ai", type=int, default=8, help="Ikemen AI level 1-8 for every fighter")
    ap.add_argument("--stage", default="", help="stage, e.g. stages/kfm.def (default: Ikemen picks)")
    ap.add_argument("--tmode", default="single", choices=["single", "simul", "turns", "tag"])
    ap.add_argument("--partners", default="", help="team partners for --tmode, as p3:p4")
    ap.add_argument("--fast", action="store_true", help="use Ikemen's -speedtest (fast)")
    ap.add_argument("--speed", type=int, default=None, help="Ikemen -speed value (-9..9) instead of --fast")
    ap.add_argument("--nosound", action="store_true")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--tune", action="store_true", help="suggest per-character settings for characters that keep timing out")
    ap.add_argument("--apply", action="store_true", help="write the suggestions into adaptive_ai.cfg (backup: adaptive_ai.cfg.sim.bak)")
    ap.add_argument("--cycles", type=int, default=1, help="with --apply: repeat batch + tune up to N times")
    ap.add_argument("--target", type=float, default=0.2, help="acceptable share of rounds ending on time (default 0.2)")
    ap.add_argument("--report", action="store_true", help="only summarise the existing round log")
    ap.add_argument("--dry-run", action="store_true", help="print the Ikemen commands without running them")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args(argv)

    folder = os.path.abspath(a.ikemen_dir)
    lines = []

    def log(msg):
        print(msg, flush=True)
        lines.append(msg)

    def save_report():
        try:
            os.makedirs(os.path.dirname(report_path(folder)), exist_ok=True)
            with open(report_path(folder), "a", encoding="utf-8") as f:
                f.write("\n# %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), "\n".join(lines)))
        except OSError:
            pass

    if a.report:
        rows = parse_rounds(read_from(rounds_path(folder), 0))
        if not rows:
            log("No rounds logged yet (%s). Play some CPU matches or run a batch first." % rounds_path(folder))
            return 1
        tot, chars = summarize(rows)
        log(format_summary(tot, chars, "all logged rounds"))
        if a.tune:
            sugg = suggest(folder, chars, a.target, rows=rows)
            log(format_suggestions(sugg))
            if a.apply and sugg:
                apply_suggestions(folder, sugg)
                log("Written to adaptive_ai.cfg (backup: adaptive_ai.cfg.sim.bak).")
        save_report()
        return 0

    exe = find_exe(folder, a.exe)
    if not exe or not os.path.isfile(exe):
        log("Ikemen GO executable not found in %s (use --exe)." % folder)
        return 2
    if not os.path.isfile(cfg_path(folder)):
        log("adaptive_ai.cfg not found in %s: install the pack first (tools/install.py)." % folder)
        return 2
    rng = random.Random(a.seed)
    pairs = parse_pairs(a.pairs)
    if a.random:
        pool = list_chars(folder)
        if len(pool) < 1:
            log("No characters found in %s/chars for --random." % folder)
            return 2
        pairs += [(rng.choice(pool), rng.choice(pool)) for _ in range(a.random)]
    if not pairs:
        log("Nothing to run: give --pairs and/or --random (or --report).")
        return 2
    partners = parse_pairs(a.partners)[0] if a.partners else None
    if a.tmode != "single" and not partners:
        log("--tmode %s needs --partners p3:p4." % a.tmode)
        return 2

    cycles = max(1, a.cycles if a.apply else 1)
    status = 0
    for cyc in range(1, cycles + 1):
        log("== cycle %d/%d: %d pair(s) x %d match(es), %d round(s) each, AI level %d%s" % (
            cyc, cycles, len(pairs), a.matches, a.rounds, a.ai, ", %ds rounds" % a.time if a.time else ""))
        t0 = time.time()
        rows, faults, launched, failed = run_batch(a, folder, exe, pairs, partners, log)
        if a.dry_run:
            return 0
        log("batch finished in %.0fs: %d launch(es), %d problem(s)" % (time.time() - t0, launched, failed))
        if not rows:
            log("No rounds were logged. Check that the module is installed, General.enabled = 1, General.round_log = 1,\n"
                "and that this game mode is not in General.disabled_modes. The console should show '[AdaptiveAI] module loaded'.")
            status = 1
            break
        tot, chars = summarize(rows)
        log(format_summary(tot, chars, "cycle %d" % cyc))
        errs = [ln for ln in faults.splitlines() if ln.strip()]
        if errs:
            log("-- %d new line(s) in the faults log during this batch:" % len(errs))
            for ln in errs[-15:]:
                log("   " + ln)
        rate = tot["timeout"] / max(1, tot["rounds"])
        if not a.tune:
            break
        sugg = suggest(folder, chars, a.target, rows=rows)
        log(format_suggestions(sugg))
        if rate <= a.target:
            log("Time-out rate %.0f%% is within the target (%.0f%%)." % (100 * rate, 100 * a.target))
            break
        if not a.apply or not sugg:
            break
        apply_suggestions(folder, sugg)
        log("Written to adaptive_ai.cfg (backup: adaptive_ai.cfg.sim.bak). Changes apply from the next match.")
    save_report()
    return status


def format_suggestions(sugg):
    if not sugg:
        return "-- tuning: no character needs changes"
    out = ["-- tuning suggestions (per character, as [char:<key>] overrides)"]
    for key, ch in sorted(sugg.items()):
        out.append("[char:%s]  " % key + "  ".join("%s = %s" % kv for kv in sorted(ch.items())))
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
