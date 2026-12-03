# Adaptive AI for MUGEN characters on Ikemen GO  (v3.3)

Replaces the engine's random CPU behaviour with an AI that **learns during every match**, avoids move spam, spends
meter deliberately, and plays around spacing, corners and timing. Works on any character without editing it.
Everything is configurable in `adaptive_ai.cfg` or the GUI (`python tools/adaptive_ai_gui.py`).

## Preview
*Adaptive AI Test* - the full recording in 13 parts: settings GUI, launching a match, then CPU vs CPU fights with the
module's console log alongside.

![Adaptive AI test, part 1 (0:00)](media/preview-01.gif)

![Adaptive AI test, part 2 (0:30)](media/preview-02.gif)

![Adaptive AI test, part 3 (1:00)](media/preview-03.gif)

![Adaptive AI test, part 4 (1:30)](media/preview-04.gif)

![Adaptive AI test, part 5 (2:00)](media/preview-05.gif)

![Adaptive AI test, part 6 (2:15)](media/preview-06.gif)

![Adaptive AI test, part 7 (2:30)](media/preview-07.gif)

![Adaptive AI test, part 8 (3:00)](media/preview-08.gif)

![Adaptive AI test, part 9 (3:30)](media/preview-09.gif)

![Adaptive AI test, part 10 (4:00)](media/preview-10.gif)

![Adaptive AI test, part 11 (4:30)](media/preview-11.gif)

![Adaptive AI test, part 12 (5:00)](media/preview-12.gif)

![Adaptive AI test, part 13 (5:30)](media/preview-13.gif)

## New in v3.3: stalemates, time-outs, built-in character AI, match simulator
**1. Guard stalemates and Ikemen's Auto Guard.** Rounds no longer stall with one side blocking and the other doing nothing.
* The standoff timer now measures *damage*: blocked attacks, whiffs and chip below `Stalemate.progress_damage` (3% life) no
  longer reset it. Before, every blocked hit reset it, so a fight where everything was blocked never counted as a standoff.
* Under pressure the AI closes in and commits with moves that can actually reach, instead of throwing attacks at thin air.
* **Turtle detection** (`[Guard]`): when most of its recent attacks are blocked, when Ikemen's *Auto Guard* option is on
  (read with `gameOption`/`isAsserted`), or when it remembers this opponent blocks a lot, the AI walks into throw range and
  throws (it learns its real throw reach), prefers moves that chip, and stops being put off by blocked moves.
* **Shields and stances:** an enemy attack state that lasts `stance_frames` without touching anything gets its own context
  (the AI learns what works against it, with a nudge toward throwing it), and the AI drops its guard after
  `max_block_frames` instead of holding back for the rest of the round.
* **Round timer:** with `timer_urgency_seconds` (25) left the AI pushes for a KO and stops waiting/backing off.
  `leader_plays_safe = 1` lets a side that is clearly ahead run down the clock instead (off by default).
* **Learning from time-outs:** a round that ends on time devalues the waiting/backing off done in it and raises a learned
  `push` (extra aggression) for that character and against that opponent; KOs slowly lower it again (`Learning.timeout_*`).

**2. Characters' own built-in AI** (`[NativeAI] mode`, settable per character as `NativeAI.mode` in `[char:...]`):
* `suppress` (default): while Adaptive AI plays a character, its built-in AI is switched off with Ikemen's `NoAILevel` and
  `NoAICheat` flags (`data/adaptive_ai_native.zss`). That is why characters sometimes acted with their own AI's aggression.
* `keep`: both run, the old behaviour.  `native`: the character's own AI plays and Adaptive AI watches and learns from it.
* `status.txt` shows each slot's AI level and mode, and counts attacks the AI did not ask for (`built-in-AI-attacks`); the
  character scan reports how much built-in AI code a character has.
* These flags need a recent Ikemen GO build. If Ikemen reports an error in `adaptive_ai_native.zss`, re-run the installer with
  `--no-native-flags`; everything else keeps working and `suppress` then behaves like `keep`.

**3. Match simulator** (`python tools/simulate.py "path/to/Ikemen GO"`, or the GUI *Simulate* tab): runs batches of real
CPU-vs-CPU matches (`--pairs ryu:ken,kfm:kfm`, `--random 6`, `--tmode simul --partners a:b`, `--fast` for `-speedtest`),
then reports KO vs time-out per character, hit and block rates, throws, built-in-AI activity, and any new lines in the faults
log. `--tune` suggests per-character settings for characters whose rounds keep timing out (the worst offender is blamed
first, so its opponents are not tuned too); `--apply --cycles 3` writes them into `[char:<key>]` sections (backup
`adaptive_ai.cfg.sim.bak`) and repeats until the time-out share is below `--target` (20%). `--report` summarises every round
logged so far, including normal play. Every round is logged to `save/adaptive_ai_rounds.csv` (`General.round_log`); the GUI
shows it under *Status & logs*.

Measured in the bundled simulator (60-second rounds, 16 matches per scenario, fresh brains; share of rounds that ended on the
timer, v3.2 -> v3.3, and v3.3 over the second half once trained):

| Scenario | v3.2 | v3.3 | v3.3 trained |
|---|---|---|---|
| AI vs AI, Auto Guard on both sides | 95% | 46% | 25% |
| AI vs AI, no Auto Guard | 78% | 38% | 24% |
| AI vs AI, one side has a damage-soaking shield move | 84% | 24% | 14% |
| AI vs an opponent that guards everything and rarely attacks | 49% | 3% | 0% |
| AI vs a bot that keeps raising a shield | 16% | 16% | 0% |

The learning evaluation did not regress (trained win rate 94%, was 92%). The simulator is a simple fake fighting game, so treat
these as indicative; real characters will differ.

## Install / update
`python tools/install.py "path/to/Ikemen GO"` copies the files, registers `data/adaptive_ai.zss` and `data/adaptive_ai_native.zss` in `save/config.ini`
(backup kept) and **merges every new setting, skill and behavior preset into your existing `adaptive_ai.cfg` without
touching your values** (sections of removed features, such as the old Speech tab, are dropped).
Add `--scan` to also scan every character in `chars/` (see *Character scan* below; strongly recommended). Uninstall: `--uninstall`. **Replace all files; do not mix with patched copies from v1/v2.**
Settings apply at the start of the next match.

### Updating from v3.0 / v3.1 (character keys changed)
A character is identified by its folder and `.def` name. Earlier versions flattened every space, dot and accent to `_`, so
**different characters could end up with the same key** ("Alternative Tiga IG" and "alternative_tiga_ig" both became
`alternative_tiga_ig_alternative_tiga_ig`): the GUI's scan tab crashed on the duplicate, and the two would have shared one scan and one
learned profile. Now names made only of letters, digits, `_` and `-` keep their old key (`kfm_kfm` is unchanged); any other name
gets `-<hash of the exact name>` appended. Python and the engine use the same code (checked on the real VM for 14 awkward names).
* Your existing learned profiles are still found under the old key and are saved under the new one (the old file is left in place).
  If two look-alike characters previously shared a profile, both start from that shared data and then diverge.
* Scans are never borrowed from the old key: every scan now records which character it belongs to, and the engine refuses one made
  for a different character (it logs why in `faults.log`). **Please rescan** (`python tools/aai_scan.py "path/to/Ikemen GO"`).
* The GUI no longer crashes on duplicate names, and its scan tab opens in a folder that already contains characters.

### Updating from v2 (the "registry overflow" crash)
Ikemen GO embeds *gopher-lua*, where `table.concat` pushes every piece onto a small fixed register stack and fails with
"registry overflow" above ~2,500 pieces. v1/v2 saved profiles with one giant `table.concat`, so saving failed for most
characters almost from the start (and an uncaught error also stopped the other characters that frame).
v3 rewrote persistence for this VM: a line-based `.aai` format streamed in 3 ms slices, written to a temp file and
renamed, with size caps, independent per-character saves, and a status/fault log. Old `.dat` profiles (up to 512 KB)
are imported once; anything unreadable is kept as `.bad`. Profiles are keyed by folder+file (`kfm_kfm`).

## What it does
* **Control:** a Lua module reads the fight each frame and writes inputs into character Maps; `data/adaptive_ai.zss`
  turns them into `AssertInput`, so the character's own command system performs motions. No CMD parsing.
* **Learning:** discovers moves by trying generic input macros, measures range/startup/cost, and learns a value table
  over (distance, opponent behaviour, stance, corner, meter) plus per-opponent tables, a **combo book** (routes and
  which move follows which) and **imitation** (watches human-controlled characters it already knows moves for).
* **Skill and behavior are separate** (ported from the Combat AI Strategist mod): skill = novice, adept, brawler,
  champion, master; behavior = classic, aggressive, dynamic, defensive. Set both globally or per side.
* **Per player:** `[side:p1]` / `[side:p2]` take `skill`, `behavior`, `profile`, `blacklist` and any `Section.key`.
  Precedence: defaults < file < skill < behavior < profile < side < `[char:*]` < `[char:name]` < `[char:key]`.
* **Fight director:** preferred winner (p1/p2), strength, pacing (natural/competitive/cinematic).
* **Resource strategy:** adaptive / spend / save, plus super policy, reserve and measured super cost.
* **Resource hints:** `[hints:name]` `var.12 = weight=0.5 cap=3 curve=diminish threshold=3 bonus=0.4` rewards the
  change of a character's own variables.
* **Standoff breaker**, action discipline (throw repeats, repeat streaks), anti-spam (repeat limits, share cap,
  cooldowns, whiff lockout), whiff punishing, anti-air, corner pressure/escape, crouch/stand blocking, fall recovery.
* **Character scan (new in v3.1):** `python tools/aai_scan.py "path/to/Ikemen GO"` (or the GUI *Character scan* tab) reads
  each character's own `.def`, `.cmd`, `.cns`/`.st` and `.air` files and writes `save/adaptive_ai_<key>.scan`. The AI then
  knows the real commands (including charge and hold-direction moves), which stance each needs, meter costs, state numbers,
  startup, hitbox reach, damage, projectile / throw / anti-air moves and which moves cancel into which, instead of trying
  ~70 generic inputs to find out. In `auto` mode the blind guesses are dropped once the scan found a usable move set; cancels
  are limited to routes the character really has; slow supers are never thrown out raw. **Scanning only reads files; nothing
  in a character is ever modified.** Characters without a scan still work (blind discovery), and `status.txt` shows which
  ones still need one. Approach inspired by the static analysis in the MUGEN Enhanced AI Generator, which instead writes AI
  code into each character.
* **Movelist:** reads `getMovelist()` (movelist.dat text). `hint` mode confirms and adds moves; `strict` also drops
  blind guesses. Check any file: GUI "Movelist check" or `python tools/aai_movelist.py movelist.dat`.
* **Team modes / Random Test:** slots 1-12, benched characters skipped, tag-ins learn, enemies tracked as they change.
  Demo mode is off (`disabled_modes = demo`); `frozen_modes` plays without learning or saving.
* **Diagnostics:** `save/adaptive_ai_status.txt` (every slot and why it is or is not learning, each profile's last
  save), `save/adaptive_ai_faults.log`, `save/adaptive_ai_rounds.csv` (one line per round), `save/adaptive_ai_simulate.log`
  (simulator reports), optional `study_log`. All shown in the GUI "Status & logs" tab.

## Not ported from the mod
Turn-based lookahead search, directional-influence prediction, parry/burst solving, thinking-time limits and
locked-move UI: they depend on YOMI Hustle's turn-based design and have no real-time MUGEN equivalent. Its "passive idle
penalty" was ported but defaults to **0**: in real time, backing away from an advancing opponent is often right
(it cut the hardest simulated matchup from 67% to 31%).

## Tests
`tests/run_all.sh`. Python tests need `pip install lupa pillow`; the GUI test needs python3-tk and xvfb.
v3.3 adds `tests/test_timeouts.py` (26 checks: Auto Guard duels, turtle detection and throws, time-out learning and its
persistence, timer urgency, standoff timer, shield patience, built-in AI detection, NativeAI modes in the engine, timer unit
conversion, Auto Guard option, round log and `simulate.py` reading it) and `tests/stalemate_eval.py` (the table above).
**How v3.3 was tested:** neither lupa nor the gopher-lua VM could be installed in the build environment this time, so the
Python suites ran on a lupa-compatible stand-in over Lua 5.4 and the `tests/vm` scripts on Lua 5.3 (LuaTeX), both with Lua 5.1
compatibility shims. All suites pass there (33 feature, 27 scanner, 18 mod-feature, 26 time-out checks, engine end-to-end,
VM 2 + 13 + 18 + 25 + 21 checks); `test_keys` documents a gopher-lua-only crash and only passes on the real VM. The GUI was
checked with a stand-in for tkinter (every tab builds, the Simulate tab produces the right commands), not on screen.
The v3.3 Lua avoids everything gopher-lua is known to choke on (no big `table.concat`, no Lua 5.2+ features), but the
gopher-lua runs below are from v3.2.
**Real-VM tests** (`tests/vm/`, build instructions in `tests/vm/README.md`) run on gopher-lua v1.1.0 itself:
per-tick cost (0.08 ms average), persistence (round trip, slicing, caps, damaged/huge/wrong files, unicode),
the engine with four large profiles in one match, one failing save not blocking another, legacy import, demo mode,
and every feature path for thousands of ticks, plus the scan (loading, cost gating, cancel routes, strict pruning,
observer, damaged files, engine pickup). Final run: real-VM 2 + 13 + 18 + 25 + 21 + 6 checks, engine end-to-end, 33 feature,
27 scanner, 18 mod-feature and 26 GUI checks, all passing.

Simulator measurements (a simple fake fighting game, so treat as indicative):
* **character scan:** first-four-match win rate against the hardest opponent 15% without a scan, 58% with a scan in hint
  mode, 92% in the default auto mode (the simulator's scan is perfect by construction; real scans will have gaps, so expect less).
* win rate 48% random -> 75% first matches -> 88% trained; the hardest opponent is the weak spot (50-85% depending on
  the brain: the mean of six independent brains was about 80%, minimum 43%).
* master beats novice 13-1; preferred side under the director wins about 70-80% vs 50% natural (subtle/strong/
  determined are not reliably separable at this sample size); passive-vs-passive standoffs: no damage in 40 s without the
  breaker, first damage after ~8 s with it; hints roughly double use of the move that builds the hinted variable (59 vs 23
  uses); strict movelist raises first-matches win rate against the hardest opponent from ~27% to ~79%.

## Not verified
v3.3: the `NoAILevel`/`NoAICheat` flags and `gameOption("Options.AutoGuard")` exist in current Ikemen GO source, but I could
not check which release added them (see `--no-native-flags`). `timeRemaining()` units are measured at run time, not assumed.
`simulate.py` was tested against a fake Ikemen executable: the command-line flags (`-rounds`, `-time`, `-tmode1`, `-p3`,
`-speedtest`, `-loadmotif`) come from Ikemen's own help text, but whether `-speedtest` runs external mods in your build is
untested (use `--speed 9` if not).

The real game was never run: no Go build of Ikemen GO or display was available. API usage was checked against the
engine source and the Lua code against the same VM, but treat the first launch as a smoke test. Unconfirmed: Random Test and
watch menus, real characters' movelists (formats vary), how complete the scan is on unusual characters (it is regex based
and the simulator's scan is perfect by construction), and `StateDef -4` compiling in
your build (it mirrors the engine's own `training.zss`). If anything misbehaves, send me `save/adaptive_ai_status.txt`
and `save/adaptive_ai_faults.log`; they were designed to show exactly why a character is or is not being saved.
