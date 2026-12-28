#!/bin/sh
# Python tests need:  pip install lupa pillow   (GUI test also needs python3-tk and xvfb)
# Real-VM tests need the runner built as described in tests/vm/README.md (skipped if missing).
cd "$(dirname "$0")/.." || exit 1
set -e
if [ -x tests/vm/glua ]; then
  for t in test_perf test_persist test_engine_vm test_paths test_scan test_keys; do echo "== VM: $t"; tests/vm/glua tests/vm/$t.lua | tail -3; done
else echo "(real-VM tests skipped: build tests/vm/glua first, see tests/vm/README.md)"; fi
cd tests
python3 make_sample_movelist.py
python3 test_engine.py
python3 test_features.py
python3 test_scan.py
python3 test_mod_features.py
python3 test_scan_inputs.py
python3 test_timeouts.py
python3 test_balance.py
python3 test_teach.py
python3 test_systems.py
python3 test_update.py
python3 test_scan_guard.py
python3 test_utility.py
python3 test_tag.py
python3 test_prompts.py
python3 test_native_learn.py
python3 test_team_real.py
python3 test_input_helpers.py
python3 test_hub.py
python3 test_team_systems.py
python3 test_options.py
python3 test_stuck_downed.py
python3 test_compat.py
python3 test_turns.py
python3 test_sparring.py
python3 test_grab.py
python3 test_only_chars.py
python3 test_flyer.py
python3 test_otika.py
python3 evaluate.py
python3 stalemate_eval.py 8
if command -v xvfb-run >/dev/null 2>&1 && python3 -c "import tkinter" 2>/dev/null; then xvfb-run -a python3 test_gui.py; else echo "(GUI test skipped: no tkinter/xvfb)"; fi
