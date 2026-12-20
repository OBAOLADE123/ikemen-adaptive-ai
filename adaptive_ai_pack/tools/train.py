#!/usr/bin/env python3
"""Self-play / sparring trainer: launches Ikemen GO repeatedly, CPU vs CPU, so profiles keep learning.

    python tools/train.py --exe "C:/Games/Ikemen_GO/Ikemen_GO.exe" --p1 kfm --p2 kfm --stage stages/kfm.def -n 50

Both sides use the Adaptive AI (apply_to = ai) and save to their own profile after every round.
'-loadmotif' is required: without it Ikemen GO starts command-line matches before external
mods are loaded, which would skip this module.
"""
import argparse
import os
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--exe", required=True)
ap.add_argument("--p1", required=True, help="character folder/def, e.g. kfm")
ap.add_argument("--p2", required=True)
ap.add_argument("--stage", default="stages/kfm.def")
ap.add_argument("--ai", type=int, default=8, help="Ikemen AI level 1-8 for both sides")
ap.add_argument("--speed", type=int, default=None, help="optional -speed value (-9..9) to run faster")
ap.add_argument("-n", type=int, default=20, help="number of matches")
a = ap.parse_args()

cwd = os.path.dirname(os.path.abspath(a.exe))
cmd = [a.exe, "-p1", a.p1, "-p2", a.p2, "-p1.ai", str(a.ai), "-p2.ai", str(a.ai), "-s", a.stage, "-loadmotif"]
if a.speed is not None:
    cmd += ["-speed", str(a.speed)]
for i in range(a.n):
    print("match %d/%d" % (i + 1, a.n), flush=True)
    if subprocess.call(cmd, cwd=cwd) != 0:
        print("Ikemen GO exited with an error; stopping.")
        sys.exit(1)
