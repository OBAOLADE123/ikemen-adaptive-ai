# Adaptive AI for MUGEN characters on Ikemen GO  (v4.2.4)

Replaces the engine's random CPU behaviour with an AI that **learns during every match**, avoids move spam, spends
meter deliberately, plays around spacing, corners and timing, breaks guard stalemates, and keeps strong and weak characters
on a more even level. Works on any character without editing it.
Everything is configurable in `adaptive_ai.cfg` or the GUI (`python tools/adaptive_ai_gui.py`).

## Preview
*Adaptive AI Test* - the full recording in 13 parts: settings GUI, launching a match, then CPU vs CPU fights with the
module's console log alongside.

![Adaptive AI test, part 1 (0:00)](preview-01.gif)

![Adaptive AI test, part 2 (0:30)](preview-02.gif)

![Adaptive AI test, part 3 (1:00)](preview-03.gif)

![Adaptive AI test, part 4 (1:30)](preview-04.gif)

![Adaptive AI test, part 5 (2:00)](preview-05.gif)

![Adaptive AI test, part 6 (2:15)](preview-06.gif)

![Adaptive AI test, part 7 (2:30)](preview-07.gif)

![Adaptive AI test, part 8 (3:00)](preview-08.gif)

![Adaptive AI test, part 9 (3:30)](preview-09.gif)

![Adaptive AI test, part 10 (4:00)](preview-10.gif)

![Adaptive AI test, part 11 (4:30)](preview-11.gif)

![Adaptive AI test, part 12 (5:00)](preview-12.gif)

![Adaptive AI test, part 13 (5:30)](preview-13.gif)

## Install / update
`python tools/install.py "path/to/Ikemen GO"` (or *Install / update* on the GUI's Home tab) copies the files, registers
`data/adaptive_ai.zss` and `data/adaptive_ai_native.zss` in `save/config.ini` (backup kept) and **merges every new setting,
skill and behavior preset into your existing `adaptive_ai.cfg` without touching your values** (sections of removed features,
such as the old Speech tab, are dropped). Settings apply at the start of the next match.
* `--scan` also scans every character in `chars/` (see *Character scan* below; strongly recommended).
* `--no-native-flags` leaves out `adaptive_ai_native.zss`, for Ikemen GO builds that report an error in it (they do not know
  the `NoAILevel` / `NoAICheat` flags). Everything else keeps working.
* `--fix-mods` also rewrites other mods' MUGEN / Ikemen version checks that this build cannot read (see *Other Ikemen
  GO builds and mods* below; the original files are kept as `.aai-bak`).
* `--uninstall` removes the pack; learned data in `save/` is kept.
* After installing, the installer checks the build and its other mods and prints anything that would stop the AI
  (also in `save/adaptive_ai_compat.txt`).

### Other Ikemen GO builds and mods (v4.0)
The pack runs on Ikemen GO 1.0, later nightlies, and the pre-1.0 nightlies that full games such as DCvsSNK Type-R are
built on. What can still go wrong comes from the **other** mods in a build: Ikemen GO 1.0 changed how state files ask
for the MUGEN / Ikemen version (`mugenVersion(major) = 0` in 1.0 and later, `mugenVersion < 1.0` before), each kind of
build stops on the other kind of line, and it then refuses the whole file - so **no character loads**, whichever file
it was in. Check a build with *Check compatibility* on the GUI's Home tab, or

    python tools/aai_compat.py "path/to/Ikemen GO"              (report; nothing is changed)
    python tools/aai_compat.py --fix-mods "path/to/Ikemen GO"   (rewrite the other mods' version checks for this build)

It tells the build apart (from its own `common1.cns.zss` / scripts), goes through every file in `[Common] States`, and
reports the line the build would stop on, other mods that set AI levels, press buttons or use the Adaptive AI's maps,
Lua mods that replace triggers or hooks it needs, a missing file of the pack, the last error in `Ikemen.log` (naming
the file to take out of `[Common] States` when it is another mod's) and an AI that switched itself off. A mod made for
another build can stop on more than its version checks (VPFG 2.1 on Ikemen 1.0 also stops on `helperid`); then the
answer is to take that mod's file out of `[Common] States` - the Adaptive AI does not need it.
* **Replace all files; do not mix with patched copies from v1/v2 or from other sources.**

### Updating from GitHub (v3.13 and later)
Once v3.13 is installed, later versions can come straight from the GitHub repository
(<https://github.com/OBAOLADE123/ikemen-adaptive-ai>, the latest code on the `main` branch):
* GUI, Home tab, *Updates* box: *Check for updates* says whether GitHub has newer code; *Update now* installs it. The GUI also
  checks once when it starts (only a line on the Home tab, nothing is installed without you pressing *Update now*; untick
  *Check when the GUI starts* to stop that).
* Command line: `python tools/aai_update.py "path/to/Ikemen GO" --check`, then the same without `--check` to update
  (`--force` reinstalls even if nothing changed, `--no-native-flags` is passed on to the installer).

**Close Ikemen GO first.** An update downloads the newest commit on `main` as a zip (from github.com only, over HTTPS),
checks that it is the pack, backs up the installed files to `save/adaptive_ai_backup_<date>.zip` (the five newest are kept),
then runs the downloaded installer, so it works exactly like a manual install: your `adaptive_ai.cfg` values, per-character
settings, learned profiles, scans and taught examples are kept and new settings are added. The installed commit is stored in
`save/adaptive_ai_update.json`. Restart the GUI afterwards so it runs its new version, and rescan if the changelog says so.
Characters are never touched. GitHub allows 60 checks an hour from one internet address; beyond that a check fails with a
message saying so. The first update after a manual install always reinstalls (the updater cannot know which commit a
manual install came from).

*For the maintainer:* every push to `main` reaches everyone who presses *Update now*, so upload all files of a version in one
commit (a half-finished upload would be installed as it is), and change `adaptive_ai.version` with each version - the GUI
shows that number.

This only works on Ikemen GO. MUGEN itself has no Lua mods, no way for characters to write files and no external input
control, so learning that carries between matches is not possible there. Run your MUGEN characters in Ikemen GO instead.

## Some characters only / the Adaptive AI alone, even fights
* **Only some characters:** `General.only_chars = kfm, Batman` (folder names, comma separated). Everyone else keeps
  their own AI, untouched. `General.skip_chars` does the opposite. Both are on the GUI's Home tab.
* **The Adaptive AI alone, with the characters' own AI switched off, in fights as even as it can make them:**
  ```
  [General]
  replace_builtin_ai = 1      ; Ikemen's random CPU buttons off (default)
  skill = default
  random_skill_aivai = 0
  [Difficulty]
  fixed_skill = 1             ; the same skill for every CPU, whatever its Ikemen AI level
  [NativeAI]
  mode = suppress             ; every character's built-in AI off (default auto lets some AI-only characters keep theirs)
  [Balance]
  mode = auto
  strength = 1                ; aim for fully even fights (default 0.9)
  damage = 0.35               ; scale damage too (default 0.25, max 0.5)
  [Director]
  preferred = natural         ; no help for either side (default)
  ```
  Balance needs results to work from: a character's rating is fully trusted after `Balance.min_rounds` (12) rounds;
  before that its scan estimate counts (Roster tab: Scan all, then "Estimate balance from scans").
  With `mode = suppress`, a character whose attacks can only be reached by its own AI (an "AI-only" character, shown in
  the Roster tab's Built-in AI column) has fewer moves left for the Adaptive AI; Balance then counts it as weaker and
  helps it. Put `NativeAI.mode = native` in its `[char:name]` section if you would rather it keep its own AI.

## What it does
* **Control:** a Lua module reads the fight each frame and writes inputs into character Maps; `data/adaptive_ai.zss`
  turns them into `AssertInput`, so the character's own command system performs motions. No CMD parsing, and the engine's
  random CPU button mashing is switched off for the characters it controls.
* **Learning:** discovers moves by trying generic input macros (or knows them from a scan), measures range/startup/cost, and
  learns a value table over (distance, opponent behaviour, stance, corner, meter) plus per-opponent tables, a **combo book**
  (routes and which move follows which) and **imitation** (watches human-controlled characters it already knows moves for).
  Profiles are saved per character in `save/`, so learning carries between launches.
* **Teaching by example** (`[Teach]`, on by default): play a character yourself and it learns your habits. Every move,
  walk, dash, jump and pause you make is stored with the situation it was made in (distance, height, both stances, what the
  opponent was doing, corners, life lead, what you did just before); when the AI plays that character it copies what you
  did in the closest stored situation, and stops copying examples that keep failing for it. Works in any mode, Training
  included, against anyone. Same idea as CBR AI, written from scratch for this mod (no engine changes needed).
* **Skill and behavior are separate** (ported from the Combat AI Strategist mod for *Your Only Move Is Hustle*): skill =
  novice, adept, brawler, champion, master; behavior = classic, aggressive, dynamic, defensive. Set both globally or per side.
* **Per player:** `[side:p1]` / `[side:p2]` take `skill`, `behavior`, `profile`, `blacklist` and any `Section.key`.
  Precedence: defaults < file < skill < behavior < profile < side < `[char:*]` < `[char:name]` < `[char:key]`.
* **Characters' own built-in AI** (`[NativeAI] mode`, also per character): `suppress` (default) switches a character's
  own AI off while Adaptive AI plays it (Ikemen's `NoAILevel` / `NoAICheat` flags), `keep` runs both, `native` lets the
  character's own AI play while Adaptive AI watches and learns from it, `study` does that for the character's first
  `study_rounds` rounds (6) and then lets Adaptive AI take over with what it learned.
* **Balance** (`[Balance]`, on by default): every character gets a rating from its own results and a handicap from it.
  Strong characters are held back (slower reactions, shorter combos, fewer supers, stricter anti-spam, up to 25% less
  damage), weak ones are helped. See the v3.4 changelog for details.
* **Sparring** (`[Sparring]`, on by default, v4.1): against people the AI stays a little better than you instead of
  running away from you. Every character keeps its own handicap against people and moves it after each round it plays
  against one, so it wins about `target` (60%) of them however much it has learned; it also learns what works against
  the characters people play apart from what works against them as CPUs, so your habits and weak spots get their own
  record. Balance still decides CPU-vs-CPU matches.
* **Guard stalemates and time-outs** (`[Guard]`, `[Stalemate]`): recognises opponents that block everything (including
  Ikemen's Auto Guard option), closes in and throws, handles shields and stances, pushes for a KO as the round timer runs
  down, and learns from rounds that time out.
* **Fight director:** preferred winner (p1/p2), strength, pacing (natural/competitive/cinematic).
* **Resource strategy:** adaptive / spend / save, plus super policy, reserve and measured super cost.
* **Resource hints:** `[hints:name]` `var.12 = weight=0.5 cap=3 curve=diminish threshold=3 bonus=0.4` rewards the
  change of a character's own variables.
* **Standoff breaker**, action discipline (throw repeats, repeat streaks), anti-spam (repeat limits, share cap,
  cooldowns, whiff lockout), whiff punishing, anti-air, corner pressure/escape, crouch/stand blocking, fall recovery.
* **Character scan:** `python tools/aai_scan.py "path/to/Ikemen GO"` (or the GUI *Roster* tab) reads each character's own
  `.def`, `.cmd`, `.cns`/`.st` and `.air` files and writes `save/adaptive_ai_<key>.scan`. Each scan runs in a separate
  worker process that is stopped if one character takes longer than 60 s (`--time-limit`) or uses more than 1.5 GB of
  memory; that character is reported as FAILED and skipped, and the rest of the roster is still scanned. The character
  being scanned is shown while it runs (console and *Roster* tab), so a slow one can be named. The AI then knows the real
  commands (including charge and hold-direction moves), which stance each needs, meter costs, state numbers, startup, hitbox
  reach, damage, projectile / throw / anti-air moves and which moves cancel into which, instead of trying ~70 generic inputs
  to find out. In `auto` mode the blind guesses are dropped once the scan found a usable move set; cancels are limited to
  routes the character really has; slow supers are never thrown out raw. The scan also reports how much built-in AI code a
  character has and gives Balance a starting estimate of its strength. **Scanning only reads files; nothing in a character
  is ever modified.** Characters without a scan still work (blind discovery), and `status.txt` shows which ones still need
  one. Approach inspired by the static analysis in the MUGEN Enhanced AI Generator, which instead writes AI code into each
  character.
* **Movelist:** reads `getMovelist()` (movelist.dat text). `hint` mode confirms and adds moves; `strict` also drops
  blind guesses. Check any file with `python tools/aai_movelist.py movelist.dat`.
* **Team modes / Random Test:** slots 1-12, benched characters skipped, tag-ins learn, enemies tracked as they change.
* **Tag teams:** switches, tag / hyper cancels and their learning on Ikemen GO's own tag mode, VPFG's universal tag
  (plus its assists and counter tags) and PotS's Active Tag; add004's tag system and the Uno Tag System in Simul teams
  (switches, tag cancels, strikers / assists); characters' own tag moves in Simul (`[Tag]` settings).
* **Characters with options:** moves gated on the character's variables - ammo, stances, modes and bit flags (items) -
  are only used while they can come out; a choice offered in the intro (a style) is tried and learned; an intro that
  waits for a button (a character's option menu) gets Start.
* **No wasted swings at a downed opponent:** only attacks that can hit a lying opponent (hitflag D, projectiles, or seen
  doing it) while it is down; a character stuck out of the fight mid-round (left in its win pose by its own move) is let
  out, and that move is not used again.
  Demo mode is off (`disabled_modes = demo`); `frozen_modes` plays without learning or saving.
* **Match simulator:** `python tools/simulate.py "path/to/Ikemen GO"` (or the GUI *Simulate* tab) runs batches of real
  CPU-vs-CPU matches, reports KOs versus time-outs per character and can tune settings for characters whose rounds keep
  running out the clock. Every match also trains the AI and updates the balance ratings.
* **Diagnostics:** `save/adaptive_ai_status.txt` (every slot, why it is or is not learning, its rating and handicap, each
  profile's last save), `save/adaptive_ai_faults.log`, `save/adaptive_ai_rounds.csv` (one line per round),
  `save/adaptive_ai_simulate.log` (simulator reports), optional `study_log`. All shown in the GUI *Logs* tab.

## The GUI
`python tools/adaptive_ai_gui.py` (from the Ikemen GO folder, or pass the folder as an argument). Seven tabs:
* **Home** - one Ikemen GO folder for everything, *Install / update*, updates from GitHub, the dozen main options in plain words, and a summary of
  the roster and the round log. After installing, the GUI edits that folder's `adaptive_ai.cfg`.
* **Settings** - every option, searchable, common sections first and expert ones after; changed values are marked, with a
  *Default* button per setting and *Reset this section*.
* **Roster** - every character in `chars/`: scan status, built-in AI found, scan estimate, rating, rated rounds, handicap,
  own-AI mode and how many examples you taught it. Click a column title to sort (Rating: best first; click again to reverse;
  unrated characters stay at the bottom). Scan all or selected characters, set a fixed handicap or own-AI mode per character,
  store scan estimates, forget a rating, and see the moves a scan found.
* **Players & presets** - Player 1 / Player 2, per-character overrides, skill and play-style presets, custom bundles and
  resource hints.
* **Simulate** - runs and summarises batches; *Pairs from Roster selection* builds an everyone-vs-everyone batch.
* **Learned data** - what each character has learned; clear combo routes, forget opponents, forget / export / import what you
  taught it (a `.teach` file can be shared or loaded into another copy of the character), or reset learning.
* **Logs** - status, faults, round log, simulator reports and the study log, each explained.

It warns about unsaved changes on close.

## Upgrading
### To v4.2.4
*Update now*, then **rescan** (scan version 22). Changes only characters like the ones below; rescanning the other
test rosters changes nothing.

### To v4.2.3
*Update now*, then **rescan** (scan version 21). Changes Otika's characters (Accelerator, Kamijo Toma, Kumagawa
Misogi) and a few moves of other characters that were wrongly called throws (see the changelog).

### To v4.2.2
*Update now*, then **rescan** (scan version 20). It changes Kirbey's Gotengo and Biollante; nothing else in the test
rosters.

### To v4.2.1
*Update now*, then **rescan** (scan version 19). Needed for the ZMR characters; nothing else changes.

### To v4.2
*Update now* or `install.py` - the installer adds `General.only_chars` and `skip_chars` (both empty: every
character, as before). Nothing to rescan.

### To v4.1.4
*Update now*. Nothing to rescan; `Prompts.mash` keeps your value (its comment is updated).

### To v4.1.3
*Update now*, then **rescan** (scan version 18). The installer adds the new `Prompts.mash` setting.

### To v4.1.2
*Update now*, then **rescan** (scan version 17: Projectile damage, Kurumi Tokisaki's command style). Nothing else.

### To v4.1.1
*Update now*, then **rescan** (scan version 16). Nothing else changes.

### To v4.1
*Update now* or `install.py` - the installer adds the new `[Sparring]` settings to your `adaptive_ai.cfg` without
touching your values. Nothing to rescan. **Sparring is on by default**: against a person, a character now holds back
once it starts winning more than 60% of its rounds against people. For the old behaviour (an AI that only gets
stronger against you) set `Sparring.mode = off`, or `target = 0.9`.

### To v4.0.2
*Update now* or `install.py` (the installer now moves the old faults log aside). Nothing to rescan; no new settings.

### To v4.0.1
*Update now* (or copy `data/adaptive_ai.zss` and `external/adaptive_ai/engine.lua`). Nothing to rescan; no new
settings.

### To v4.0
*Update now* (it adds `external/adaptive_ai/compat.lua`), or run `install.py` again - a copy of the files alone misses
the new file and the compatibility check. Nothing to rescan; no new settings.

### To v3.25.5
*Update now* (or copy `data/adaptive_ai.zss` over the old one). Nothing to rescan.

### To v3.25.4
*Update now*, then **rescan** (scan version 15: attacks that hit a lying opponent are marked). New settings
`Prompts.stuck_release` (20) and `Positioning.downed_penalty` (0.6) are added by the update.

### To v3.25.3
*Update now*, then **rescan** (scan version 14: characters that offer a choice in their intro are marked). New setting
`Prompts.intro_choice` (on) is added by the update.

### To v3.25.2
*Update now*, then **rescan** (scan version 13: moves gated on bit flags in a variable, such as Link's items, are
marked). New setting `Prompts.intro_wait` (15 s) is added by the update.

### To v3.25.1
*Update now*, then **rescan** (scan version 12: characters patched with the Uno Tag System are marked).

### To v3.25
*Update now* (its installer moves the pack's three state files to the front of `[Common] States` in
`save/config.ini` - needed for VPFG and any other system that reads `AILevel` in its own common states; if you update
by copying files instead, run `python tools/install.py "path/to/Ikemen GO"` once). Then **rescan** (scan version 11: add004 characters are
marked). New `[Tag]` settings (`vp_counter`, `team_assists`, `assist_every`) are added to your config by the update.

### To v3.24
*Update now*, then **rescan** (scan version 10: characters that read their buttons in a helper are marked).

### To v3.23.1
*Update now*. No rescan needed.

### To v3.23
*Update now*, then **rescan** (scan version 9: characters with a tag system of their own get their team moves marked).
The update moves `[Tag] cooldown` from 8 to 12 and `explore` from 0.15 to 0.08 if you never changed them, and adds
`cancel_life`. Learned tag data is kept.

### To v3.22.1
*Update now*, then **rescan** (scan version 8). Coming from v3.21 or older this is the one rescan needed.

### To v3.22
*Update now*, then **rescan** (scan version 7; the GUI marks old scans "old scan: rescan"). Characters with a mode
that reads its own buttons (Ms. Marvel's Binary mode) need the rescan to use it.

### To v3.21
*Update now* (or *Install / update*); the new setting `NativeAI.study_rounds` is added to your config by itself. No rescan
needed. What the built-in AI was "seen" doing before v3.21 was mostly thrown away, so characters set to `native` start
learning from it now.

### To v3.20.1
*Update now* (or *Install / update*), then restart the GUI. Nothing else to do.

### To v3.20
*Update now* (or *Install / update*), then restart the GUI. Adds the `[Prompts]` section; no rescan.

### To v3.19.4
*Update now* (or *Install / update*), then restart the GUI. No rescan.

### To v3.19.3
*Update now* (or *Install / update*), then restart the GUI. If addtag was set up through the pack, the update takes it
out of `save/config.ini` and deletes `data/addtag` (backup: `config.ini.addtag_removed.bak`). If you set addtag up by
hand, the update still takes it out of `config.ini` but leaves its folder. No rescan.

### To v3.19.2
*Update now* (then restart the GUI). No rescan.

### To v3.19.1
*Update now* or *Install / update* (adds `[Tag] cooldown` to your config). No rescan.

### To v3.19
Run *Install / update* (or *Update now*). (The addtag option this version added was removed again in v3.19.3.)
No rescan.

### To v3.18
Run *Install / update* (or *Update now*) so the new file `data/adaptive_ai_tag.zss` is copied and registered in
`save/config.ini`, and the `[Tag]` settings are added to `adaptive_ai.cfg`. No rescan.
If Ikemen GO reports an error in `adaptive_ai_tag.zss`, your build has no tag buttons: reinstall with `--no-tag`.

### To v3.17
**Rescan** (the GUI's Roster tab marks every scan as "old scan: rescan"; *Scan* with "only new characters and old scans").
The new scan reads what moves need from the character's own variables and finds reloads, recharges and transformations.
A new `[Utility]` section is added to `adaptive_ai.cfg` by the installer.

### To v3.16
No rescan needed, except Rick's Jinx and any character that FAILED with "too much memory": rescan those.

### To v3.15
Replace the files and open the GUI again; it opens even with the scans that made v3.14 crash. No full rescan needed
(absurd damage in old scans is capped when they are read); rescan the characters that FAILED or froze before, they now scan.

### To v3.14
No rescan needed. If a character showed up as FAILED ("took longer than 60 s" or "too much memory"), please report it with
its files.

### To v3.13
Install this version by hand (zip or GitHub files, then *Install / update*) once; after that use *Update now*. No rescan.

### To v3.12
Rescan (old scans show as "old scan: rescan"): reach, damage and inputs change for many characters (see below).

### To v3.11
Rescan (old scans show as "old scan: rescan"): charge characters written MASA-style and characters that idle in a state of
their own get their moves found, and self-damaging moves are marked.

### To v3.10
Rescan characters with a built-in AI (old scans show as "old scan: rescan"), so `NativeAI.mode = auto` can see what their
own AI does. The installer moves the combo-breaker settings to the new defaults (`Breaker.min_hits = 3`,
`chance = 0.8`, `hold_frames = 0`) if they still had the v3.9 values (4 / 0.5 / 10); values you changed are kept.

### To v3.9
**Rescan your characters** (scans from before v3.9 show as "old scan: rescan"): ZSS characters (like kfm_zss) are read
now, AI-only characters are recognised, and follow-up inputs are found. `NativeAI.mode` is `auto` in new installs, but an
upgrade keeps the value already in your `adaptive_ai.cfg` (`suppress`): to use the automatic choice, set
*NativeAI -> mode* to `auto` in the GUI's Settings tab (per-character settings are kept either way).

### To v3.8
**Rescan your characters** (Roster tab: *Scan all*; the box *only new characters and old scans* now picks up scans made
before v3.8, which show as "old scan: rescan"). POTS-style characters, characters with an explod input buffer
(KarmaChameleon and others using JustMorphPointman's system) and characters whose damage is written as a formula get far
more of their moves, plus their dodges, rolls, dashes and Custom Combo / MAX modes. Profiles and settings carry over.

### To v3.7
Nothing to do: profiles, scans and settings carry over, and teaching is on by default. To teach a character, **play as it**
(Training mode works well, or a real match against the CPU or a friend); then let the AI play it. The Roster's *Taught*
column shows how many examples it has. It starts copying after 30 (`Teach.min_cases`) and copies at full strength from 60.
For a character with input-buffer commands (Vans' KOF characters), rescan it first (v3.6) so your moves can be recognised.

### To v3.6
**Rescan your characters**, at least the KOF-style ones (Vans' characters and others with an input buffer helper). Before
v3.6 the scanner found few or no moves for them, so the AI had little more than jumping, blocking and basic buttons to learn
from. Nothing else changes; profiles and settings carry over.

### To v3.5
**Rescan your characters** (Roster tab -> untick "only characters without a scan" -> *Scan all*, or
`python tools/aai_scan.py "path/to/Ikemen GO"`). Old scans keep working and their inputs are corrected when loaded, but only a
new scan picks up the full version of commands defined more than once, supers that span several states, and State -1 entries
kept in `.st` files.

### To v3.4
Balance is **on by default** (`Balance.mode = auto`, `Balance.damage = 0.25`). Ratings start at average, so nothing changes
until characters have fought; run a few Simulate batches (or *Estimate balance from scans* on the Roster tab) for a head start.
Set `Balance.mode = off` to keep the v3.3 behaviour, or `Balance.damage = 0` for a character that uses its own
`AttackMulSet`. The GUI layout changed (see above); the old Movelist check and Train section are command-line only now.

### From v3.0 / v3.1 (character keys changed in v3.2)
A character is identified by its folder and `.def` name. Earlier versions flattened every space, dot and accent to `_`, so
**different characters could end up with the same key** ("Alternative Tiga IG" and "alternative_tiga_ig" both became
`alternative_tiga_ig_alternative_tiga_ig`): the GUI's scan tab crashed on the duplicate, and the two would have shared one scan
and one learned profile. Now names made only of letters, digits, `_` and `-` keep their old key (`kfm_kfm` is unchanged); any
other name gets `-<hash of the exact name>` appended. Python and the engine use the same code (checked on the real VM for 14
awkward names).
* Your existing learned profiles are still found under the old key and are saved under the new one (the old file is left in place).
  If two look-alike characters previously shared a profile, both start from that shared data and then diverge.
* Scans are never borrowed from the old key: every scan records which character it belongs to, and the engine refuses one made
  for a different character (it logs why in `faults.log`). **Please rescan** (`python tools/aai_scan.py "path/to/Ikemen GO"`).

### From v2 (the "registry overflow" crash)
Ikemen GO embeds *gopher-lua*, where `table.concat` pushes every piece onto a small fixed register stack and fails with
"registry overflow" above ~2,500 pieces. v1/v2 saved profiles with one giant `table.concat`, so saving failed for most
characters almost from the start (and an uncaught error also stopped the other characters that frame).
v3 rewrote persistence for this VM: a line-based `.aai` format streamed in 3 ms slices, written to a temp file and
renamed, with size caps, independent per-character saves, and a status/fault log. Old `.dat` profiles (up to 512 KB)
are imported once; anything unreadable is kept as `.bad`. Profiles are keyed by folder+file (`kfm_kfm`).

### From v1
v2 changed profile names from display names to folder+file keys. Old `save/adaptive_ai_<name>.dat` files are not read under
the new names; rename one to the new key (for example `adaptive_ai_kfm.dat` to `adaptive_ai_kfm_kfm.dat`) to keep it.

## Not ported from the YOMI Hustle mod
Turn-based lookahead search, directional-influence prediction, parry/burst solving, thinking-time limits and
locked-move UI: they depend on YOMI Hustle's turn-based design and have no real-time MUGEN equivalent. Its "passive idle
penalty" was ported but defaults to **0**: in real time, backing away from an advancing opponent is often right
(it cut the hardest simulated matchup from 67% to 31%).

## Tests
`tests/run_all.sh`. Python tests need `pip install lupa pillow`; the GUI test needs python3-tk and xvfb.
* `test_engine.py` (engine end-to-end), `test_features.py` (33), `test_scan.py` (27), `test_mod_features.py` (18),
  `test_teach.py` (21: recording, copying, fading, saving, the engine, and the simulator style check), `teach_eval.py`,
  `test_systems.py` (42: the AI-level switch, evasions, ZSS, AI-only characters and AI switch variables, follow-ups and prompts, breakers, charge moves, self-damage), `test_scan_inputs.py` (50: exact scanned inputs, input buffers, POTS maps, explod buffers, MASA-style choices, hub states, self-damage, grapplers, duplicate commands, multi-state supers, one move across scan/movelist,
  head start), `test_timeouts.py` (27: Auto Guard duels, turtle detection and throws, time-out learning, timer, shields, built-in AI,
  round log), `test_balance.py` (26: ratings, handicaps, their effects, damage hand-over, scan estimates), `test_update.py` (45:
  the GitHub updater against a fake GitHub: install, keeping settings/profiles/scans, backups, refusing broken, foreign or
  unsafe zips, offline), `test_prompts.py` (13: answering prompts like Riddler's riddles, learning which answer works, no false alarms,
  stub match), `test_native_learn.py` (22: learning from a character's own AI - cancels and combos, one input with several
  states, which settings stop it, NativeAI.mode = study), `test_hub.py` (18: modes that read their own buttons - scan, two-button modes, rekkas not mistaken for modes, taught moves in a mode, anti-spam never leaving it idle,
  attacking and flying in Binary-style modes, nothing else chosen there, cancels between its attacks), `test_input_helpers.py` (10: characters that read their buttons in a helper - LB Chizuru), `test_team_real.py` (22: what real Ikemen GO tag / Simul matches showed - no empty field after a KO, cancels on the ground only, characters' own tag systems), `test_grab.py` (17: grapples - the grabber's throw inputs, mashing free while held; VPFG 3.0's Fury Rush, clash, dizzy and Safe Fall), `test_otika.py` (14: hit-flag variables as cancel conditions; a hit that binds its target is no throw; ChangeState values with a variable reset; command-code variables), `test_flyer.py` (8: flying idle states read from -1 - Kirbey's Gotengo; held-button release inputs), `test_only_chars.py` (9: the AI for some characters only; the rest left alone), `test_turns.py` (11: Turns-mode members each with their own profile; Tag unchanged), `test_sparring.py` (25: the handicap against people, where it settles, a match against a person), `test_compat.py` (54: every engine trigger the Lua uses, in the 2025.11 nightly, 1.0 and a 2026 nightly; mapping the
  older build's spelling; no version checks in the pack's state files; finding and rewriting other mods' version checks
  both ways, with backups, line endings and comments kept; reading Ikemen.log; the installer's report; faults logs from an earlier version), `test_stuck_downed.py` (28: a character left in its win pose mid-round - let out by the zss, the move never used again; the stuck-release setting and grabs / cinematic supers; no version triggers in the pack's state files; attacks against a lying opponent - only those that can hit it, a motion still being entered dropped when the opponent lands; the scanner's hitflag D), `test_options.py` (34: characters with options - moves gated on bit flags such as Link's items and Reiko's styles, scanner and Lua; a choice in the intro (Reiko's style) - found, tried, learned, once per match; an intro that waits for a button), `test_team_systems.py` (46: VPFG's universal tag - plain tag button, free active switches, assist calls, counter tags, PotS's Active Tag without assists and its gauge-only counter tags; add004 - y + a + forward, strikers, no switch out of supers, presses going out through the team's first player, stand-by states; Uno Tag - its own tag / assist commands, no switch out of supers, which team move is the tag, stand-by states; the scanner's add004 and Uno checks; partners still leaving the screen), `test_tag.py` (53: tag decisions, which button, learning, giving up, tag cancels / hyper cancels, stub tag matches,
  installer incl. taking an old addtag set-up out), `test_utility.py` (50: reloads, recharges, transformations, moves gated on variables - scan, brain and engine; an AI switch variable is not an input buffer; Kurumi Tokisaki's command style, Projectile damage, the built-in AI's on/off variable),
  `test_scan_guard.py` (19: a hanging or memory-eating character is stopped and skipped, the rest still scanned; powers and
  instant-kill damage; Jinx's formula; balance estimates with huge, infinite or broken values), `test_gui.py` (75),
  `evaluate.py` (learning curve), `stalemate_eval.py` and `balance_eval.py` (the simulator measurements in the changelog).
* **Real-VM tests** (`tests/vm/`, build instructions in `tests/vm/README.md`) run on gopher-lua v1.1.0, the Lua VM Ikemen GO
  embeds: per-tick cost, persistence (round trip, slicing, caps, damaged/huge/wrong files, unicode), the engine with four
  large profiles in one match, one failing save not blocking another, legacy import, demo mode, every feature path for
  thousands of ticks, the scan, and character keys (`test_keys` documents a gopher-lua-only crash the pack avoids).
* **How v3.3 and v3.4 were tested:** neither lupa nor the gopher-lua VM could be installed in the build environment, so the
  Python suites ran on a lupa-compatible stand-in over Lua 5.4 and the `tests/vm` scripts on Lua 5.3, both with Lua 5.1
  compatibility shims. Everything passes there (`test_keys` only passes on the real VM, by design). The GUI test ran against a
  behavioural stand-in for Tk, not on screen. The last runs on the real gopher-lua VM were for v3.2 (2 + 13 + 18 + 25 + 21 + 6
  checks); the v3.3/v3.4 Lua avoids everything gopher-lua is known to choke on (no big `table.concat`, no Lua 5.2+ features).

The simulator is a simple fake fighting game, so every simulator figure below is indicative; real characters will differ.

## Checked in the real game (Ikemen GO 1.0)
Since v3.23 the pack is tested in Ikemen GO itself (the Linux builds of 1.0 and of a nightly from December 2026, run on a
virtual screen, with keys sent the way a keyboard sends them), with Kung Fu Man (kfm, kfm720, kfm_zss, kfm_zaxis), the
VSD DC characters Batman, Superman, Wonder Woman and Supergirl, Retro Suika RSR+ and LB Chizuru (and, for v3.25, VPFG
and add004 characters). Checked there
(v3.23.1 - v3.24):
* **Nightly build:** the pack installs and runs the same as on 1.0 (single matches, tag teams, `simulate.py`).
* **Retro Suika's button prompts (v3.9):** they are `command` checks inside her specials, as the scanner assumed. In 10
  rounds the AI gave the follow-up input in 106 of 125 specials (85 %, the `Combos.followup_chance` default), in all
  of her prompt specials, ground and air.
* **LB Chizuru's input buffer (v3.6):** the scan found her moves, but in the game almost none of them came out - see
  v3.24. Fixed there: from 3.1 to 12.9 attacks per 1000 frames, most moves now coming out 62-85 % of the
  times they are tried, and she went from 0 to 4 rounds won out of 10 against Retro Suika.
* **Loading:** the mod, `adaptive_ai.zss`, `adaptive_ai_native.zss` and `adaptive_ai_tag.zss` load without errors;
  `StateDef -4` compiles and runs.
* **Menus:** VS from the command line, **Random Test** and **Watch mode** (CPU match) all start the AI: the status file
  shows the mode (`randomtest`, `watch`), the AI plays, and rounds are logged, including Random Test's team matches.
* **Scanned moves:** of the 275 moves the AI used 5 times or more across those 7 characters, 271 came out in the game.
  The other 4: Batman's counter (needs an attack to counter), Kung Fu Man's F+x (a built-in guess that never turned into a move for him), and Kung Fu
  Man's throw from his movelist, which does land but is counted under the scanned throw. Movelists (`movelist.dat`)
  were read for all of them.
* **Built-in AI switch (`NativeAI.silence = auto`):** for most characters it is the `NoAILevel` flag; the AI level
  reads 0 in triggers, and a fighter played this way did not react to that player's keys (30 s of tapping a button: no
  extra attacks). For characters that need the AI level itself at 0 (`a4=1` or `kh=1` in their scan: State -4 input
  readers, input-buffer helpers) Ikemen's `setAILevel` is used, and then **that player's keys do reach the
  character** (13 extra attacks in the same test): leave that player's controls alone during AI-vs-AI matches.
* **`NoAILevel` / `NoAICheat`** flags work in 1.0 (Ikemen's random CPU tag switching stays off), and so does
  `gameOption("Options.AutoGuard")` (on and off both read right). `timeRemaining()` counts frames in 1.0.
* **Damage handicap (`AttackMulSet`):** a multiplier of 50 % halved the damage of the same moves (standing y: 29 instead
  of 56, Kung Fu Man vs Kung Fu Man).
* **Teaching:** a scripted player on P1 (real key presses: walking in and pressing standing y) taught Kung Fu Man in one
  3-round match (73 examples). In the next 6 AI rounds standing y went from 1.7 % to 17.7 % of his attacks.
* **`tools/simulate.py`:** `--fast` (Ikemen's `-speedtest`) runs the mod (2 rounds in 7 s), and so does `--speed 9`.
  `--tmode` was broken (fixed in v3.23.1, see the changelog).
* **Tag and Simul teams:** see v3.23.
* **Other tag systems (v3.25):** VPFG 3.0's universal tag (`VP_Tag.zss`) on the nightly build with VPFG's own James Lee
  and Allen plus Batman and Superman; add004 (the MUGEN `common1.cns` from `mugen_a4b_20210813`, next to the characters
  or in `data/`) in Simul matches with add004 versions of Cyber Blue and Regina and add004's sample Kung Fu Man and Ryu.
  See v3.25. The Uno Tag System (types R, S and K) on Kung Fu Man copies patched the way its patcher does: see v3.25.1.
  PotS's Active Tag (`activetag.zss`, 08.11.2026) on 1.0, and Link with his options: see v3.25.2. Reiko Hikari's
  style select: see v3.25.3.

**Pre-1.0 builds (v4.0):** DCvsSNK Type-R as shipped (its data, scripts, settings and VPFG 2.1 mods) on the Linux build
of the same Ikemen GO nightly (2025.11.21), with Type-R's DC characters and the characters of earlier reports: see v4.0.

Still not checked in the game: Youmu-Chan's characters (v3.9); how teaching feels with a real person rather than a
script; Windows-only paths (the GUI, `Start Adaptive AI.bat`); Ikemen GO versions other than 1.0, the 2025.11 nightly and the 2026 nightly;
Uno Tag on characters patched by the real Uno Tag Team Patcher (a Windows program; see v3.25.1); the 2020 Ikemen build of add004 (it does not load on current Ikemen GO, see v3.25).

If anything misbehaves, send `save/adaptive_ai_status.txt`, `save/adaptive_ai_faults.log` and `save/adaptive_ai_rounds.csv`;
they were designed to show exactly what each character is doing and why.

## Changelog

### v4.2.4 - characters with no moves found (MP's list)
* **Takanashi Hoshino** (Aitoro, edited by Whatchamacalit): 0 moves. Every ChangeState is written
  `value = (var(11):=0)+1400` (reset a variable, then go to 1400); the scanner did not read that as a state number.
  Now: 41 moves (26 attacks, 15 specials and supers), 24 cancel routes.
* **Alt Eisen** (kn): 1 move. It has an input buffer of its own: -2 writes a code into var(17) when a command is
  pressed (`command = "dwn_b"` and `var(17) := 5012`) and -1 reads the code (`var(17) % 1000 = 12`), not the command.
  The scanner now finds such variables (3 or more commands writing codes into one) and reads the code as the
  command. Now: 17 moves (the stake, the claymore, the revolving stake hyper...). Same for `alteisen_AI.def`.
* **Tsukuyomi Kei** (609z) and **Grenade** (borderoflife): nothing to press. Kei's .def uses `system/AI.cmd`,
  which has no player moves at all (the player version `system/kei.cmd` is commented out): it is an AI-only
  character. Grenade is a little ship that lives in one state (200) and reads its fire buttons there and in its helpers.
  When the scan finds no move by input, `NativeAI.mode = auto` now lets the character's own AI play (the Adaptive
  AI watches) instead of leaving a character that could only walk. Both play normally that way.
* **Weiss** (bey): `Weiβ.def` names `Weiβ.cmd`, `Weiβ.cns` and `Weiβ.air`, but the files in the archive are named
  `Weiâ+...` (the name garbled when it was packed) and the animation is `Weiss.air`, so Ikemen GO cannot load that
  .def at all. `shao_AI.def` in the same folder is the one that works: 49 moves, 209 cancel routes.
* In Ikemen GO (2026-12-26 nightly), each against KFM: Hoshino, Alt Eisen (both .defs), Weiss (shao_AI), Grenade and
  Tsukuyomi Kei all fight; no faults, no Lua errors.
* Tests: `test_otika.py` 14 (7 new). `test_balance.py`'s "clearly less one-sided" check now asks for 8 points instead
  of 12: Lua's table order differs from run to run, and the same seeds gave 10-26 points.

### v4.2.3 - Otika's characters and Bagilu's Misaka Mikoto (with and without Air's AI)
* mondoeggo: these are "not as aggressive as I thought". Tested in Ikemen GO (2026-12-26 nightly) against KFM,
  each with the Adaptive AI and with its own AI at level 8.
* **Fix: Otika's characters never combo'd.** Their cancels are written `trigger2 = stateno = 1000 && var(1)`, where
  var(1) is a "cancel flag" every attack sets when it touches the opponent (`VarSet`, `trigger1 = MoveContact`,
  `var(1) = 1`). The scanner did not know what var(1) meant: 0 cancel routes for Accelerator, 5 for Kamijo and
  Kumagawa. It now recognises such hit-flag variables (set to 1 on contact - or on a target - in 3 or more states)
  and reads them like MoveContact: 147, 133 and 120 routes. A variable set to other values on contact (gcomkt's
  queued move numbers) is not taken for one.
* **Fix: ordinary hits counted as throws.** A move whose HitDef is a normal or special attack and which then binds
  an airborne opponent (TargetBind / TargetState) was a "throw", used only from throw range: Kumagawa's standing b
  and jumping a / c, Kamijo's specials, Accelerator's b. Only binds without such an attack make a throw now. This also
  turns a few moves of other characters back into normals or specials (Slamgief's punches and kicks, VP James' duel
  moves, Batman's and the ZMR characters' crouching/air heavy) - real throws stay throws.
* Damage dealt per minute of fighting, Adaptive AI (after) / Adaptive AI (before) / own AI: Accelerator 1995 / 1440 /
  699, Kamijo 1567 / 1033 / 528, Kumagawa 1446 / 1865 / 2661, Misaka 2089 / 1736 / 1090, Misaka (Air's AI) 1651 /
  1486 / 1416. No faults, no Lua errors.
* Style, not a fault: Air's AI for Misaka and Kumagawa's own AI rush in and stay close (median distance 54-69
  pixels), the Adaptive AI keeps them at mid range (106-175) because their best damage is long-range (Misaka's
  railgun and lightning, Kumagawa's screws). Kumagawa's own AI is simply very strong. To keep a character's own AI as
  well, set `NativeAI.mode = keep` (both play) or `native` (its own AI plays, the Adaptive AI only learns) in its
  `[char:name]` section, or on the Roster tab.
* Not the mod's: Kamijo's .def asks for `Kamijo.sff` / `Kamijo.snd` but the files are `kamijo.sff` / `kamijo.snd` -
  fine on Windows, fails on Linux (case-sensitive).
* Tests: `test_otika.py` 7 (new).

### v4.2.2 - Kirbey's Gotengo and other flyers that idle in a state of their own
* MP: Gotengo "doesn't really seem to do much of anything". Gotengo is a flying battleship: it jumps into state 1210 and
  stays there, with no control, steered by the held directions; its moves are in -1 as `triggerall = Stateno = 1210`
  (2210 in its attack mode). The scanner read those as cancels out of a move, so the AI only used them after landing
  a hit. Its dodge (B, D, c: 3 seconds invulnerable, no attacks) still went through, and it ended up in that dodge
  more than half of every fight. Measured in Ikemen GO (2026-12-26 nightly), before: 53-59% of the fight in the
  dodge, 10-17 attacks a minute.
* The scanner now treats an idle state like that as a hub (the same thing it already did for Ms. Marvel's Binary
  flight and Kirbey's Manda, whose moves are read inside the state itself): 3 or more moves in -1 read only from
  it, not an attack state, entered without an input from two or more states. Its moves are usable there like
  from neutral, and between them the AI flies toward the opponent.
* Held-button inputs: `~30x` (hold x for 30 frames, let go) was read as a plain x. It is now held 33 frames and let
  go: Gotengo's freeze ray, Biollante's stretching grab.
* After: 0% in the dodge, 27-41 attacks a minute (its own AI: 31-51), using its electron cannons on the ground and
  in the air, the freeze ray, the underground attack. Gotengo vs KFM, Godzilla (SNES), ZMR Khan: no faults.
* Rescanning the other test rosters changes nothing else.
* Tests: `test_flyer.py` 8 (new).

### v4.2.1 - Zander's Mugen Remastered (ZMR) characters
* Stress test with the 11 ZMR demo characters (Khan, Zander Cooper, Alexander Cooper, Ronald, Colonel Sanders,
  Bamberly, Totino, Fried Chicken Man, Expand Dong, Corndog Plate, ZMR Kung Fu Man) and their stages, on the Ikemen GO
  nightly of 2026-12-26. The compatibility check found no problems.
* **Fix: the ZMR characters only walked.** Every round ended on time: they walked, crouched and jumped but never
  attacked. Their built-in AI switch is var(59): it gets the AI level at the start of a round and keeps it, and
  every player command in the character refuses it (`triggerall = !var(59)||(var(59)&&(var(50)=1))`), so all the
  Adaptive AI's button presses were refused. The scanner only knew this switch written on one line (Kurumi
  Tokisaki, v4.1.2); it now also finds it written over a block's trigger lines (at least 3 command blocks that
  refuse the variable and 3 AI-only blocks that need it), and the existing reset puts var(59) back to 0 while the
  built-in AI is suppressed. Found for all 11. Elsewhere in the test folders it also finds VP James' var(59) and
  Hikari Reiko's var(0) (her Winane AI switch); both still play normally.
* After the fix, 13 matches: singles, Simul and Turns of ZMR characters, ZMR vs KFM and KFM ZSS, a CPU at level 3 vs
  level 8, a Tag match with one ZMR character per team. Every round ended in a KO, no faults, no Lua errors; the
  characters use their normals, specials, supers and throws.
* Not the mod's: Tag mode with two ZMR characters on one team stalls (one member waits outside, the other sits in
  the ZMR tag system's own tagged-out state) - also with the Adaptive AI off. The ZMR team's own notes say their tag
  system clashes with Ikemen's Tag modules unless a team has only one ZMR character, as its first member.
* Tests: `test_utility.py` 50 (2 new: the ZMR switch; a stance variable is not taken for one).

### v4.2 - the Adaptive AI for some characters only
* Asked on the Discord (Pedro Andrade): can it be set to specific characters instead of the whole roster? Now yes:
  * `General.only_chars = kfm, Batman, Ryu` - only these characters get the Adaptive AI. Empty (the default) = all.
  * `General.skip_chars = ...` - these never do, whatever `only_chars` says.
  * Names: the character's folder (`chars/kfm` -> `kfm`), `folder/file.def` for one of several .def files, the
    character's name, or its profile key; any case.
  * A character left out is left **completely alone**: its own AI (or Ikemen's CPU) plays it, its own AI is not
    switched off, no buttons from the mod, nothing learned or saved for it, no balancing. The status file says
    `not in General.only_chars` for it.
  * Per character, the same is the new `NativeAI.mode = off` (in a `[char:name]` section, or "own AI: off" for the
    selected characters on the GUI's Roster tab).
  * Both fields are on the GUI's Home tab.
  * Checked in Ikemen GO (2026 nightly): `only_chars = kfm`, Kung Fu Man vs Batman - Kung Fu Man played by the
    Adaptive AI, Batman by his own AI, no faults.
* Tests: `test_only_chars.py` 9 (new).

### v4.1.4 - VPFG 3.0
* **Compatibility with VPFG 3.0** (the new pack: Ikemen GO 2026-09-12 nightly, 80,000 lines of modules): `aai_compat.py`
  finds no problems (1 warning: VPFG's Rush Cancel reads buttons, which the AI presses anyway). All the VPFG maps the
  mod reads are still there. Tested in matching Ikemen GO (2026-09-12, built for Linux): VPFG's own James and Allen,
  KFM vs Batman, Superman vs Regina, Cure Aqua vs Game.com Chameleon, Godzilla SNES vs Kurumi, a Tag match - every round
  played out, no faults, no Lua errors.
* **Fix: round 2 started with the character already KO'd.** Start pressed in a VPFG intro is *Declaration of Victory*
  (round 1: you fight it with full power but half your life, and if you lose it the next round starts with you KO'd) or a
  *Duel* (deciding round). VPFG reads characters under the Adaptive AI as human players, so when the AI tapped Start
  in an intro - to pick an intro option, or because the intro ran past `Prompts.intro_wait` (VPFG's intros run about
  20 s) - it declared. Lost round 1, and round 2 began with its life drained to 0. In VPFG the AI no longer presses
  Start during an intro (a really stuck intro still gets one after `intro_wait` + 45 s).
* **MP's mashing mechanic is the clash's Fury Rush**: after a clash both players mash for about 5 s, more presses wins.
  The AI now mashes there (VPFG reads human players' buttons, and that is what it sees from us), and also while
  dizzied (VPFG and the engine's own dizzy recover faster with presses) and presses Y+B as it lands from a hit for
  VPFG's Safe Fall when that is on. All use `Prompts.mash` (12 presses a second); each spell of mashing goes at its
  own pace (about +-15%, a bit faster for stronger skill), so two AIs rarely tie: in the test, 52 against 63 hits.
  Before, the Fury Rush ended in a tie (57-57). Mashing now comes before the intro/menu prompt handling, which had
  taken over a Fury Rush after about a second.
* VPFG notes, not the mod's: its `mapOptionsPlus.lua` loads `VPFG_MapOptionsPlus` with the wrong case, which only
  breaks on Linux (Windows ignores case). In this test build, Simul with 4 CPU players stayed in its intro with or without the mod.
* Tests: `test_grab.py` 17 (6 new).

### v4.1.3 - grapples you mash out of (Kirbey's kaiju)
* From the Discord (MP): against Kirbey's Godzilla the AI locked both players in his grab. His grab (and Godzilla
  1999's, Hedorah's, Biollante's, Mecha-King Ghidorah's) holds the opponent in a grapple: the grabber picks a throw
  with a motion input, or the held character escapes by pressing 30 buttons; if neither happens, both stand there for
  1000 frames (about 17 s). Reproduced in Ikemen GO (2026 nightly): 12 grabs in 3 rounds, every one 1001 frames.
  The AI did neither:
  * **the grabber's throws were not found**: they are written in the command file (`command = "seoi" && stateno =
    2010`), not in the grab's own states, where the scanner looks for follow-up inputs. Inputs that the command file
    reads only in one of the character's own attack states (no Ctrl, no contact) are now follow-ups of that state, so
    the AI enters one once it is there (`Combos.followup_chance`, 85%). Found for all five kaiju; elsewhere in the
    test folders it adds Superman's 731 -> 730, seia's 610 -> 620 and two of Kurumi Tokisaki's; no move changes.
  * **a held character pressed nothing.** New `Prompts.mash` (12 presses a second, like a quick human; 0 = never):
    while it is getting hit in a state that is neither a common get-hit nor a guard state - that is, held in the
    grabber's own states - the AI presses a, b, c, x, y, z in turn, releasing between presses. Lying down, guarding
    and ordinary hit stun are left alone.
* After the fix, same test: grabs ended in throws within 2-146 frames (146 = mashed free: 30 presses at 12 a second,
  in a run where the grabber was kept from throwing); with default settings, Godzilla SNES vs Godzilla 1999 and Hedorah
  vs Mecha-King Ghidorah on the 2026 nightly and on Type-R's 2025.11 build: every grab ended in a throw at once, no
  errors.
* MP's note about **VPFG** (a mechanic where both players mash to gain an advantage): VPFG 2.1, the version in the
  Type-R build, has no such mechanic (its only button reads are the dash cancels), so it is not handled yet - the
  mash above applies only when held. The VPFG version with it is needed to add it.
* Tests: `test_grab.py` 11 (new).

### v4.1.2 - Kurumi Tokisaki; Projectile damage
* From the Discord (MP): Hikariebun's Kurumi Tokisaki scanned with no attacks or supers. Her command file writes
  every move in a way the scanner did not read, and each of these was enough to lose it:
  * `value = var(7) := 200` - the state, stored in a variable on the way: now read as state 200;
  * `trigger1 = (stateno = [0,19]) || (stateno = [20,21]) || stateno = 120` - she names the neutral states instead
    of `ctrl`, so her moves were taken as cancels only: standing, crouching, walking and air-neutral states now count
    as neutral;
  * `var(9) := ... (command = "holdy") ... || 1` - a line that only stores something and is always true: its command
    is no longer required (it made her shots need y + z);
  * `triggerall = 0` (a move switched off by its author) is left out.
  She now scans with 19 moves on her own buttons (held a/b/c/x/z/s, with directions): normals, guns, her z throw and
  7 meter supers.
* **Projectile damage was never read.** An attack whose hit is a `Projectile` controller (not a HitDef) scanned as
  doing no damage, so the AI rated it worthless until it had seen it hit. All of Kurumi's attacks are Projectiles; in
  the 63 characters of the test folders, Projectile damage now counts for the fireballs and shots of 9 more of them
  (DJ ReShia, seia, Cyber Blue, Regina, Retro Suika RSR+, Kamen Rider Skull, MTG, Game.com Chameleon, Link with options) and 3 more of Cure Aqua's
  specials are found. No move was lost anywhere.
* **Her built-in AI also took over.** Kurumi turns it on from `AILevel` in a helper in the first frames of a match,
  before the Adaptive AI has switched built-in AIs off (`NativeAI.mode = suppress`), and never turns it off again
  (`var(59)`); while it is on, her moves take its choices and refuse the player's inputs. The scanner now finds such a
  switch - a variable every move reads as "player input while 0, the AI's choice while not" (`aiv=59` in the scan) - and
  `adaptive_ai.zss` sets it back to 0 while her built-in AI is suppressed. Written so builds before 1.0 accept it (they
  refuse `VarSet` in ZSS).
* In Ikemen GO - the 2025.11 nightly (Type-R), 1.0 and the 2026 nightly - Kurumi against Kung Fu Man: before, she only
  jumped and moved (and lost), or her own AI played her; now she uses her normals, shots, throw and supers (1000-1350)
  from the Adaptive AI's own choices and won every round.
* Tests: `test_utility.py` 48.

### v4.1.1 - characters with an AI switch variable (Cure Aqua)
* From the Discord (MP): Sakuraka's Minazuki Karen / Cure Aqua only walked, jumped and back-dashed - no attacks.
  Reproduced in Ikemen GO (2026 nightly): 0 frames in any attack in 2 rounds.
* Her command file turns her built-in AI on with commands `AI1`..`AI31` (inputs no player can make: U,D,U,D,U,D,U,D
  within one tick), which set `var(51) = 1`; her AI's moves need `var(51) = 1`, the player's `var(51) != 1`. The
  scanner read `var(51)` as an input buffer (KOF-style characters set a variable from a command and check it instead
  of the command) and, since the "buffered" input was longer than each move's own button, gave every move the `AI1`
  input - which never comes out. So all 9 moves it found were the built-in AI's, under an input that does nothing.
* A variable set only by a character's AI commands is now its AI switch, not an input buffer: Cure Aqua scans with 32
  attacks and 16 specials/supers on her own buttons, and in the same test spent about half of each round in attacks
  (3 rounds, no errors). Of the 62 characters in the test folders, three others change: DJ ReShia (CamrenSp) gets 16
  moves instead of 8 (the same pattern), VP James the same moves under a clearer name, and Kamen Rider Skull's
  `Skull_AI.def` 0 instead of 9 - its command file holds only its built-in AI (the 9 were that AI's moves under its
  AI commands, which do nothing when pressed), so it plays itself as before. The scan now says so for such a .def and
  suggests the character's normal .def (`Skull.def`: 39 attacks, 18 specials/supers).
* Tests: `test_utility.py` 37.

### v4.1 - Turns mode profiles; sparring against people
* **Turns mode used the first character's profile for the whole team** (MP: "slot 1 p1 Godzilla key=mtg_mtg"): every
  member after the first played, learned and saved as the team's first character, and with its per-character settings
  (its NativeAI mode, overrides). The profile comes from the character's .def, found on the select screen's list by
  player number - but the select screen numbers a team 1, 3, 5... in every mode, while in Turns each member plays as
  the team's first player in turn, so player 1 always found member 1. Now the member is the one on that list whose
  select-screen name (displayname, else name) is the name of the character playing; when two share a name, or a
  character renames itself, the player number decides as before. Tag and single matches are unchanged.
  Checked in Ikemen GO (the 2025.11 nightly of Type-R and the 2026 nightly) with MP's teams - MTG and Godzilla (Evolved)
  against Kamen Rider Skull and seia, Turns: round 1 `mtg_mtg`, round 2 Godzilla's own profile (it was `mtg_mtg`).
* **Retro Suika RSR+** (fixed `hypers.cns` from the Discord) loads and plays on the Type-R build now (it did not load
  there in the v4.0 stress test) and on the 2026 nightly: 3 rounds against DJ ReShia on each, no errors or faults.
* **Sparring** (new `[Sparring]`, on by default), from the Discord: "I hope it doesn't turn out like CBR where the AI
  gets too good to the point of you having to reset often... it should be better than you to learn from, it should
  also take your weak points and run with it". Balance only measured characters against each other (CPU vs CPU);
  against a person, what the AI learned only ever added up. Now:
  * every character has its **own handicap against people**, moved after each round it plays against one (won: holds
    back a little more; lost: less, down to help), aiming at `target` = 0.6 - a little better than you, whatever it
    has learned and however much you improve. It uses Balance's handicap effects (slower reactions and decisions,
    dropped combo links, fewer supers, stricter anti-spam, `damage` scaling). In a simulation where the AI started out
    winning about 85% against the player, it settled at 60% (rounds 200-400); with `target = 0.5`, 50%; against a far
    better player it gets help instead (about -0.5) and wins about 55-60%. In Ikemen GO (2026 nightly), Kung Fu Man 720
    against a player 1 left to a person: 2 rounds won, handicap against people +0.10, opponent recorded as `you_kfm_kfm`.
  * `own_profile`: what works against a character **a person plays** is learned apart from what works against it as a
    CPU (opponent `you_<character>`), so your habits and weak spots get their own record - the AI goes for what works
    on you, not on the CPU.
  * Shown in the status (`vs-people=now handicap +0.24 after 30 round(s), won 63%`) and the learned-data view.
    Rounds against people are still not rated for Balance; frozen modes (training) move nothing; a handicap you set
    for a character by hand (Roster tab, `Balance.handicap`) stays in force against people too.
* Updating adds new settings with their whole explanation (before, only the last comment line above each new setting
  was copied into your `adaptive_ai.cfg`).
* Tests: `test_turns.py` 11 and `test_sparring.py` 25 (new).

### v4.0.2 - an old faults log reported as a problem
* From the Type-R build: after updating, *Check compatibility* still said "the Adaptive AI switched itself off after
  errors" (`engine.lua:849: attempt to call a non-function object`). That log was written by the version installed
  before (its last entry: 15:01, before the update): it is the lower-case trigger error that v4.0 fixed, and engine.lua
  in v4.0 and later has no call on that line. Nothing in the log came from the new version - but the check read the
  whole file as current.
* The check now compares the time the AI switched itself off with the time the installed files were written: an
  older log is reported as information ("from the version installed before", with its first error and, for this
  error, that v4.0 fixed it), a newer one is still a PROBLEM and names the pack version that wrote it.
* The installer (and so *Update now*) moves the previous faults log to `save/adaptive_ai_faults.old.log`, and every
  session's first fault line now starts with the pack version and the build note, e.g.
  `== Adaptive AI 4.0.2, session started ... (older Ikemen GO build - 31 trigger names mapped ...)`.
* The `Ikemen.log` error in the same report (`menu.lua:635: attempt to index ... 'commandlist'`, from
  `randomtest.lua`) is not the Adaptive AI's: Ikemen's pause menu opened *Command List* in a Random Test match, which
  sets up no command lists. The check now says so and how to stop that crash in `external/script/menu.lua`.
* Checked on the Linux build of the same nightly with the faults log from the report: the installer moved it aside,
  a match played with no faults, and the check reports no problems.
* Tests: `test_compat.py` 54.

### v4.0.1 - grabs and cinematic supers cut short; nothing recorded on Type-R
* From the Discord: Slamgief's supers (and Morshu's) let their victim go early. Reproduced in Ikemen GO (2026
  nightly) with the release time lowered to 5 s: 6 of 6 of Slamgief's Muscle Bomber supers ended early. It was the
  **attacker** being let out: the stuck release (v3.25.4) freed an AI character that had been in one state without
  control for `Prompts.stuck_release` seconds - and in a long super the attacker is exactly that. When he left the
  super, his victim's states (which check that he is still in it) dropped it back into its own.
* The release now only runs while the fight is waiting on that character: it holds nobody (`numTarget = 0`), and in a
  state of its own the nearest opponent is in control; in a state belonging to someone else (a grab, a cinematic
  super) only once that player is in control again. The win-pose rule (Game.com Chameleon) only applies in the
  character's own states, and fall recovery is no longer pressed inside another player's state - the grab decides when
  its victim may recover. `stateOwner`, used for this, exists in every Ikemen GO build since 0.99 (checked in the
  2025.11 nightly, 1.0 and the 2026 nightly).
* Same test after the fix (release time still 5 s): all 9 of Slamgief's supers in two matches on the nightly ran to
  their end, no character was let out in 7 matches with Slamgief, Morshu and Game.com Chameleon on the nightly and
  the Type-R build, and Chameleon was still never left standing in his win pose mid-round. (On the Type-R build the AI
  used few supers: its rounds end on the timer after about 17 s.)
* Each release is now reported: `[AdaptiveAI] <name> let out of state N` in the console and a list at the end of
  `save/adaptive_ai_status.txt` (GUI: *Logs*), so a wrong one can be found.
* **Type-R: "the AI in the GUI isn't recording anything".** With v3.25.4/3.25.5 on that build the AI never played:
  first no character could load (v3.25.5's error), then the AI switched itself off in the first frames because that
  build spells its Lua triggers in lower case (fixed in v4.0). Nothing was learned, so profiles, the round log and
  the status file stayed empty. Checked with v4.0.1 on the same build: profiles, `adaptive_ai_rounds.csv` and the
  status file are written during matches, and the GUI reads them (18 learned profiles, 54 rounds in the test folder).
  If it still shows nothing, *Check compatibility* on the Home tab says why (for example, an AI that switched itself
  off, with its first error).
* Tests: `test_stuck_downed.py` 28.

### v4.0 - other Ikemen GO builds and the mods in them
After v3.25.5 the Type-R build from the report was run as shipped - its own data, scripts, settings and VPFG 2.1 mods -
on the Linux build of the same Ikemen GO nightly (2025.11.21, built from its source), with the pack installed the way
a user installs it. The version-check error was gone, and **the next thing behind it was worse**:
* **The AI never played on that build.** Ikemen GO 1.0 renamed its Lua triggers (`stateNo`, `roundState`, `moveType`...);
  older builds have them in lower case (`stateno`, `roundstate`). The engine's calls failed every frame, and after 30
  errors in a row it switched itself off - characters fought with their own AI, with no error on screen. New
  `external/adaptive_ai/compat.lua` maps every trigger name the Adaptive AI uses onto the build's own spelling (31 on
  that build; nothing is replaced, only missing names are added). The console says `older Ikemen GO build - 31 trigger
  names mapped`, and names any trigger a build has in no spelling at all.
  `tests/test_compat.py` keeps the list complete against the function lists of three builds.
* **Other mods break builds the same way.** VPFG 2.1 (Type-R's mods) stops Ikemen GO 1.0 and the 2026 nightlies with
  `data/VPFG_2.1/action.zss:1875: Missing '(' after mugenversion` - the reverse of the v3.25.5 error. The pack's own
  state files no longer ask for any version (checked by the tests); for everyone else's there is the new
  **compatibility check** (`tools/aai_compat.py`, *Check compatibility* on the Home tab, and after every install): it
  finds such lines for the build in front of it, rewrites them on request (`--fix-mods`; `mugenVersion < 1.0` becomes
  `mugenVersion(major) < 1` and back, minor versions included, `.aai-bak` copies kept, line endings and comments
  untouched), and also reports mods that fight over AI levels or buttons, Lua mods that replace triggers or the hook
  system, missing pack files, and the last `Ikemen.log` error with the file to take out when it is another mod's.
  The Home tab shows a one-line summary.
* **The installer** now copies `compat.lua` (an engine without it keeps running: it is loaded under `pcall`), runs
  the check and writes `save/adaptive_ai_compat.txt`; `--fix-mods` is new. A missing file extension in
  `[Common] States` (Type-R lists `data/VPFG_2.1/autostagecamera`) is no longer reported as a warning - Ikemen finds it.
* **Stress test, Type-R build (2025.11 nightly + VPFG 2.1, unmodified):** 18 matches, 51 rounds - single, Simul, Tag
  and Turns; VSD DC characters (Batman, Superman, Wonder Woman, Supergirl), Kung Fu Man, Link and Link with his
  options, Reiko, Game.com Chameleon, Cyber Blue and Regina (add004), Uno Tag Kung Fu Man types R and S, LB Chizuru,
  VPFG's James and Allen in VPFG 2.1's active tag. 0 Lua errors, 0 faults, every round played to its end; 8 of 9 tag
  switches with VPFG's tag were the AI's own. The only failure was a character's own file (Retro Suika RSR+ does not
  load on that build: `hypers.cns:1542: 20g movetime`).
* **Same mods on newer builds:** with `--fix-mods`, VPFG 2.1's three files with version checks load on Ikemen GO 1.0 and
  the 2026 nightly, and the next line they stop on is `shadowassist.zss:455: helperid` - VPFG 2.1 was made for older
  builds, and the check now says to take such a file out of `[Common] States`. With VPFG 2.1 out and Type-R's other
  common files in: 6 matches, 20 rounds on 1.0 and the 2026 nightly, 0 errors, real fights in each (65-85 different
  states per character).
* Tests: `test_compat.py` 49 (new), `test_gui.py` 75.

### v3.25.5 - "No comparison operator" in adaptive_ai.zss on older Ikemen GO builds
* Reported with DCvsSNK Type-R (its engine is an Ikemen GO nightly of 2025.11.21): selecting any character stopped
  with `data/adaptive_ai.zss:101: No comparison operator, Token = '(' String = 'major) = 0'`.
* The fall-recovery lines checked the character's MUGEN version as `mugenVersion(major) = 0`, the way Ikemen GO 1.0
  and later nightlies write it. Builds from before that write `mugenVersion < 1.0` and cannot read the new form - and a
  build that cannot read one line refuses the whole file, so no character loads.
* The pack's state files now use no version triggers at all: fall recovery presses x + y + z, then a + b + c, for every
  character (what a player does; it answers each character's "recovery" command and WinMugen characters' own systems
  alike). Checked again in Ikemen GO 1.0 and a 2026 nightly. Everything else in the three files was checked against
  that build's own state files (constants, tag states, `noailevel`, redirections, loops).

### v3.25.4 - a character stuck in its win pose mid-round; attacks on a downed opponent
Both found in Ikemen GO 1.0.
* **Game.com Chameleon** (Adamlexus; from the Discord: "he'll finish an opponent by performing a Fatality, Brutality,
  Babality or Friendship, and he'll be stuck aura farming with no way of getting harmed"). His Babality and Friendship
  go to his win pose (state 180) when their animation ends, whether they killed or not; state 180 makes him untouchable
  and gives control back only once the round is over. Against an opponent that lived through it the round stood still.
  Reproduced with a Babality that misses: 150 frames in his win pose mid-round (until the opponent's dizziness ended it
  by luck - with infinite time it would not end).
  * `adaptive_ai.zss` now lets an AI-controlled character out of its win pose (states 180-189) after 1 s while the
    round still runs, with no control and the opponent still standing; and out of any one state after
    `Prompts.stuck_release` seconds (20; `0` = off; never hit states or while being hit). After the change: 60 frames,
    then back in the fight.
  * The move that put it there is marked a trap and never used again (the move begun within the 5 s before).
  * In normal play the AI did his finishers rarely (a Friendship once in 6 matches, which killed and ended the round
    properly); his own CPU (with its AI level on) picks one at random after "Finish him".
  * Also: his human-or-CPU input watcher (state 9741) was taken for an intro picker (v3.25.3); a picker now has to hold
    the intro open (AssertSpecial intro), which Reiko's style select and Link's object menu do.
* **Attacks on a downed opponent** (your note: most characters still attack a downed opponent). MUGEN and Ikemen only
  let attacks with hitflag D hit an opponent lying on the ground, but the AI even scored attacks higher then. In kfm vs
  kfm720 (6 matches) 12 % of attacks started against a lying opponent. Now:
  * The scanner marks attacks with hitflag D (`dn=1`, scan version 15); the AI also learns which moves hit a lying
    opponent in play (projectiles and helpers that do).
  * While the opponent lies (not yet getting up) only those attacks are chosen; others score lower
    (`Positioning.downed_penalty`) and wait. Once it starts getting up (state 5120) attacks are fine again - begun then
    they meet it as it stands.
  * A special or super still being entered when the opponent hits the floor is dropped before its button.
  * Result: about 5 % (down from 12 %); what is left starts in the frame the opponent lands. Against Batman, 0 of 96.

### v3.25.3 - choosing a character's options at the start of the match (Reiko Hikari)
Reiko Hikari by Kamek (the original and the edited-code version from the Discord), tried in Ikemen GO 1.0.
* **Her style select.** Before the fight Reiko shows a picker (C, A, D, K or the secret X style): up / down move through
  it, Start locks it in. Ikemen's own CPU ends up with a random style from its random buttons; the Adaptive AI pressed
  nothing, so she was always X-style.
* Now the scanner marks characters with such a picker (a state that reads up and down and Start from its player:
  `pk=1`, scan version 14, in the scan's notes). In the intro of a match's first round the AI moves down 0 - 4 times and
  presses Start, tries every option once, then mostly takes the one that won most (per character; each round of the
  match counts for the choice, which stays for the whole match). In 8 matches she was given all five styles and then
  settled on what won. `Prompts.intro_choice = off` turns it off.
* **Her styles' moves** are gated on bits of `var(25)` - `var(25) & 1024`, and `!(var(25) & 128)` for "no EX moves in
  K-style". The bit gates of v3.25.2 now also read the `!( ... )` form and ignore a comment after the condition, so the
  AI only uses the moves the chosen style has.
* The same picker rule also finds Link's object menu (v3.25.2), which now gets an answer at once instead of after 15 s.
* Dark Reiko (Etna) and BBH's alternative sounds are sound packs only - nothing to change for them.

### v3.25.2 - PotS's Active Tag; characters with options (Link)
Both from the Discord, tried in Ikemen GO 1.0.
* **PotS's Active Tag** (`activetag.zss`, put in place of `data/tag.zss`): recognised as VPFG's tag is (VPFG's is built
  on it), without VPFG's assists. In 2 tag matches (Batman / Superman vs Wonder Woman / Supergirl) 32 of 33 switches were
  the AI's own; the field stays empty about 3.4 s after a KO - Active Tag's own fixed hand-over time. Its **counter tag**
  needs the team's tag gauge full and no power (VPFG's needs a bar): the AI now reads that gauge, and counter-tags only
  then (1 of 7 tries got through - the rest were mostly against supers, which Active Tag refuses; learned like the rest).
  (`Lua map()` turned out to work in Ikemen GO 1.0 too, so all of this works there, not only on nightly builds.)
* **Link** (RMX & Silencer) and **Link 0.95** (with Mike Werewolf's options in `Custom.txt`): both play fine with the
  default options (all items). The options showed two problems:
  * **Items as bit flags.** Each item is one bit of `var(57)` (`(var(57) & 8) != 0` in the move's triggers). The scanner
    did not read such conditions, so with no items (Custom.txt's default) the AI kept trying item moves - and as the
    input then came out as another move, they even seemed to work (118 of 249 tries "came out"). The scanner now reads
    bit flags (`rq=57b8`: bit set, `B` all bits, `z` clear; scan version 13) and the AI only uses a move while its bit is
    set, so items bought in Link's shop are picked up as they come. Without items: 0 tries of item moves, and 4 of 4
    rounds won against Kung Fu Man instead of 2 of 4.
  * **An intro that never ends.** With "choose your objects" (`var(17) = -2`) Link shows a menu in his intro and waits
    for Start. Ikemen's own CPU gets past it by pressing buttons at random, which the Adaptive AI switches off: the
    round stayed in its intro forever. Now, after `Prompts.intro_wait` seconds (15) of intro the AI taps Start every 2 s
    (and a, from 10 s later). Link's round then started after 15 s. `0` turns it off.
  * Not checked: Link's shop between Arcade matches (Ikemen's Arcade mode cannot be started from the command line here).

### v3.25.1 - the Uno Tag System
The Uno Tag System files from the Discord (UnoShe / TurtleUno: type-R 4.1, type-S 4.1, type-K 1.4.1 and Uno Tag Team
Patcher 2.1) were tried in Ikemen GO (nightly build), Simul teams, AI against AI.
* **How it works:** the patcher writes the tag system into each character: commands (`palit` = tag, z + c by default;
  `turtleuno` = assist, s), `[Statedef -1]` entries, its states 1251101-1251133 and `[Statedef -2/-3]` code. The member
  not fighting stands by in states 1251110-1251115. Its own CPU code runs only with `AILevel` above 0, so with the
  Adaptive AI (which switches that off) the character's own commands have to be pressed.
* The patcher is a Windows program and could not be run here, so Kung Fu Man copies were patched the way it does (its
  three tag types; default buttons; the character's states for run, taunt, assist and hyper filled in). Uno Tag runs in
  Ikemen GO, types mixed in one team included.
* What v3.25 already did with it: the scanner found its team moves, and the AI switched now and then - but through its
  delayed-hyper command (z + c at the end of a quarter circle, which happens to contain the tag button), with the
  benched member counted as fighting and no assists.
* Now:
  * The scanner marks Uno Tag characters (`ut=1`, with the buttons of its tag and assist commands: `utt` / `uta`; scan
    version 12) and notes it.
  * Members in its stand-by states count as benched (ready to be called in 1251112-1251114) and stay under the
    Adaptive AI with no buttons.
  * Switching (low life, red life, openings) presses the character's own tag command; tag cancels press it during a
    normal move or special that hits (its "change attack", half a bar); no switch out of supers; assists press its
    assist command (with half a bar, as it requires). All learned like the other tag systems (`[Tag]` settings).
  * Of a character's own team moves, the plainest one (no meter, usable standing) is taken as its tag move - Uno Tag
    also marks its delayed hyper and its desperation "Uno mode".
  * If a character's tag command is a motion rather than buttons pressed together, the AI performs it as a move; with
    no assist command found it makes no assist calls.
* Result: 5 - 10 switches per 2-round match and assists (Uno's partner-assist state), with type-R and type-S
  characters in one team.
* Not used: Uno Tag's team hyper, delayed hyper and Uno mode (its own CPU uses them).

### v3.25 - other tag systems: VPFG's universal tag and add004
Asked for on the Discord ("test characters that use the add004 and Unotag tag system", "account for VPFG's universal
tag system"). Both were set up and played in Ikemen GO (nightly build), AI against AI.
* **VPFG's universal tag** (`VP_Tag.zss`, built on PotS's Active Tag code; tag mode). Found in real matches:
  * **VPFG took the Adaptive AI's characters for its own CPU.** It reads `AILevel` in its common states, which Ikemen
    runs before ours (they were listed after VPFG's), so the `NoAILevel` flag came a frame too late: VPFG's assist and
    snap-back buttons ignored the AI, and VPFG's own random CPU switching ran on top of the AI's (12 of 15 switches in
    two matches were VPFG's, 3 the AI's). **The installer now lists the pack's state files first** in `[Common] States`
    (and moves them there on an existing install). Afterwards: 19 of 22 switches the AI's own, assists working.
    This helps with any other common-state system that checks `AILevel` - Ikemen's own `tag.zss` included.
  * VPFG is recognised by itself (a map its tag code sets on every member). With it the AI presses the tag button
    alone (forward + tag button is an assist call there), sends no tag / hyper cancel pulse (VPFG's active switch out
    of a move is free; it charges its own gauge), and does not switch out of combos only on the ground.
  * **Assists:** forward + tag button calls the partner in for one move (pressed with forward already held - a press of
    both together did not register). Into a combo or at mid range, at most every `assist_every` (4) seconds; whether it
    pays is learned like the switches (`Tag.team_assists`). About 15 assists per 2-round match.
  * **Counter tag:** while being comboed, below `cancel_life`, with a bar and enough of VPFG's tag gauge, the AI tags the
    partner in to break the combo (`Tag.vp_counter`). Learned too.
  * VPFG brings the next partner in 2 - 2.3 s after a KO by itself, and its partners have states of their own, so the
    pack's empty-field rescue (v3.23) now leaves VPFG teams alone, except as a late safety net (4 s after the KO with
    still nobody in). The field stays empty for 3.5 - 4 s after a KO in VPFG, the same with or without the Adaptive AI:
    that is VPFG's own KO hand-over.
  * PotS's Active Tag on its own (without VPFG) is handled the same way, minus assists (it has none: the press would be
    a plain switch there).
  * Not used: VPFG's snap-back, aerial rave, dual assault and assemble (its own CPU uses them; the Adaptive AI does not
    yet).
* **add004** (PIE's `common1.cns` system for MUGEN, which also runs in Ikemen GO): in **Simul** teams one member fights
  and the others stand by at the edge (states 190190-190199); y + a with forward or back held switches, y + a alone
  calls a striker, and a switch out of a normal move or special that hits costs half a bar. Its system runs in a helper
  that reads only **the team's first player's buttons**, for every member. In Ikemen this works when add004's
  `common1.cns` (from the MUGEN package, `data/add004/common1.cns`) is next to the characters (`stcommon = common1.cns`
  in their `.def`) or in Ikemen's `data/` folder. Found in real matches: the AI never switched (0 switches; its
  partner only came in after a KO), because nothing pressed those buttons. Now:
  * The scanner marks characters whose common states are add004's (`at=1`, scan version 11) and notes it.
  * Members in add004's stand-by states count as benched (no attacks, and not targeted as opponents).
  * The member on the field decides (low life, red life, openings, switch-cancels, strikers - the same learning as tag
    mode); the buttons go out through the team's first player, also while that one stands by. A benched member stays
    under the Adaptive AI with no buttons, so the engine's random CPU buttons cannot switch for it.
  * Result: Cyber Blue / Regina and the sample Kung Fu Man / Ryu switched 5 - 9 times per 2-round match and called
    strikers.
  * The add004 build for Ikemen GO 0.94 (`add004ikemen20200830a62`, ZSS common states) does not load on current Ikemen
    GO (`a4b_common.zss: Unexpected token: majorversion`); it is not supported. The MUGEN add004 is the one to use.
  * Note: the two `.rar` add004 characters from the Discord gave a CRC error on their `.sff` here (some RAR extractors
    fail on them); add004 does not change sprites, so the original characters' `.sff` was used.
* **Uno Tag** (Uno Tag Team Patcher; it writes its tag code into the characters, Simul mode): no files yet at the time;
  see v3.25.1.
* **Readiness:** a partner on the bench that is still leaving the screen (Ikemen's and VPFG's `StateTagLeavingScreen`)
  no longer counts as ready to be called back - a press then did nothing.
* Checked again on Ikemen's own tag (1.0): 7 of 7 switches the AI's own, no empty field.
* New settings in `[Tag]`: `vp_counter`, `team_assists`, `assist_every`.

### v3.24 - characters that read their buttons in a helper (LB Chizuru), nightly build, Retro Suika
Tested in Ikemen GO (1.0 and a nightly build) with Retro Suika RSR+ and LB Chizuru, sent from the Discord.
* **LB Chizuru hardly attacked.** All her moves are decided from an input-buffer helper (`buffering.kofy`: a helper
  made with `keyctrl = 1` that reads `command` and stores what was pressed). The mod asserted its inputs on the
  character only, and the helper never saw them: forcing a button press every 24 frames gave 0 attacks out of 49 (Kung
  Fu Man: 49 of 49). Two things were needed, both checked in the game:
  * `adaptive_ai.zss` now gives every direction and button to the character's helpers as well (a human's keys reach
    such helpers the same way). With that, 49 presses gave 49 attacks.
  * Such a helper only gets those inputs with the player's AI level itself at 0; with the `NoAILevel` flag alone it got
    the engine's own AI inputs (10 of 49, wrong moves). The scanner now marks characters with a keyctrl helper that
    reads commands (`kh=1`, scan version 10, noted in the scan's notes) and `NativeAI.silence = auto` sets their AI level
    to 0 while the mod plays them, as it already did for State -4 input readers.
  Result in 10 rounds against Retro Suika: Chizuru attacked about 4 times as often (12.9 attacks per 1000 frames
  instead of 3.1), her moves came out 62-85 % of the times they were tried instead of 15-37 %, and she won 4 rounds
  instead of 0.
* **Correction:** v3.23.1 said a player's keys did not reach a character played by the mod. That holds for the
  `NoAILevel` flag (most characters), not for characters whose AI level is set to 0 (`a4` / `kh`): their player's keys
  do reach them. The README says which now.
* **Retro Suika's prompts** (v3.9's open question) work as the scanner assumed: follow-up inputs in 85 % of her
  prompt specials.
* **Nightly build:** the pack runs on it as on 1.0, tag teams included.

### v3.23.1 - the open "not verified" items, checked in Ikemen GO 1.0
Most of the README's "Not verified" list was run in the real game; see "Checked in the real game" for what was found.
Two fixes came out of it:
* **`tools/simulate.py --tmode simul|turns|tag` hung:** it passed the team mode by name (`-tmode1 tag`), and Ikemen's
  `main.lua` reads a number, so the match never started. It now passes 1 / 2 / 3.
* **"built-in AI acted N times" was counted wrongly** in the round log, simulate.py's report and status.txt. With the
  character's AI level at 0 (which the game confirmed), the attacks counted there were buttons left in the command
  buffer by combo breakers and prompts, not the built-in AI. They are now counted only while the character's AI level
  is on, and status.txt lists the states (`built-in-AI-attacks=N/M (states 200x4 ...)`).
* `test_team_real.py` covers both (22 checks).

### v3.23 - tag teams tested in real Ikemen GO matches
The experimental tag support was fixed by running real matches: Ikemen GO 1.0 (Linux build) with Batman, Superman, Wonder
Woman, Supergirl and the Kung Fu Man variants, in 2v2 and 3v3 Tag and in Simul, every player logged every frame. About
30 tag matches and 3 Simul matches were played across the test runs. What they showed, and what changed:
* **Nobody on the field until the time ran out (the "empty screen").** After a KO, Ikemen's `tag.zss` brings the next
  partner in, but that partner only becomes the team leader on the first frame of its jump-in. When a long super was
  still running and hit it on that frame, it never did: it fought on as a "partner", `tag.zss` walked it back off the
  screen, and its side stayed empty for the rest of the round. `data/adaptive_ai_tag.zss` now makes a partner that is
  fighting while its leader is KO'd take over as the leader, and if nobody comes in 1.5 s after a KO, the first partner
  still waiting jumps in. This fixes it for every tag team, whether Adaptive AI plays it or not. Checked by forcing the
  bad case in a real match: before, one side stayed empty for 50 s; now the partner takes over and the match ends
  normally.
* **Calmer switching.** Most switches were tag cancels at full life, and what they gained was too small to tell from
  chance. Tag and hyper cancels now happen only below `cancel_life` (75 % life) and only to a partner with at least
  10 % more life. A switch also has to have shown that it pays by a clear margin, not by a few lucky rounds.
  `cooldown` goes from 8 s to 12 s (6 s when low on life) and `explore` from 0.15 to 0.08. In the same 2v2 matches
  switching dropped from about 3.1 to about 2.5 a minute (both teams together), and the switches left are mostly the
  hurt character going out for a fresher one.
* **Meter spent on cancels that never happened.** `tag.zss` refused tag cancels in the air, and some hyper cancels during
  a super's hit pause, after the meter was already gone. Cancels now happen only on the ground (checked by height too:
  some jumping specials stay "standing"), and the half bar / bar is taken only once the switch has happened.
* **Characters with a tag system of their own** (087-B's Tag Team template, which the VSD DC characters use; it works
  in Simul and Turns). Their tag-out and assist calls were scanned as "evades", so in Simul the AI tagged out at random.
  The scanner now marks them as team moves (`cat=partner`, `ptr=tag` or `assist`). The AI never uses them as ordinary
  moves. In Simul it uses the tag move through the same tag decisions (low on life, hurt, an opening, to a fresher
  partner). Assist calls are left alone. In a real Simul match the partners now come in when the one fighting is hurt.
  In Ikemen's own Tag mode these characters switch their system off, and the AI uses Ikemen's tag buttons as before.
* Checked along the way: every switch in the logged matches came from the Adaptive AI's own decision (Ikemen's random
  CPU tag switching stays off), and plain switches always went through.
* Still open: in Ikemen's basic tag system a partner tagged in by a cancel runs in from the side, so the attack it opens
  with often whiffs. That is how Ikemen's `tag.zss` works.

### v3.22.1 - modes: smaller ones, anti-spam, taught moves
Same Ms. Marvel report, plus: fix other characters with a mode like Binary that only has a few attacks.
* **Never hovering because of the anti-spam rules.** In a mode with few attacks, the anti-spam rules (no more than 2
  of the same move in a row, no move above half of the recent ones, 45 frames off after a miss) could hold back every
  one of them at once, and the AI hovered while the meter drained. In a mode without control, when all of its attacks
  are held back, it now uses one of them anyway. Checked: a two-attack mode whose attacks keep missing used to pause,
  now never pauses longer than the move itself.
* **Smaller modes are found.** The scanner took a state for a mode only if it read 3 or more buttons. A mode with just
  2 is now found too, when both of its moves come back to it by themselves. A rekka's follow-up state, whose follow-ups
  never come back to it, is not taken for one. Scan version 8 - rescan.
* **Teaching in a mode** (practice mode, Teach on): what the player does in the mode is kept as examples and used there,
  with the anti-spam rules still in force (so it mixes in the mode's other attacks).

### v3.22 - modes that read their own buttons (Ms. Marvel's Binary mode)
Report from the Discord: Ms. Marvel (UltraRoboNinja & ZVitor) did one or two attacks after entering Binary mode, then
just hovered until the Binary meter ran out, even after being taught.
* **Why:** Binary mode is a state of its own (3310) that she flies in **without control**: held directions steer her
  and x / y / z / a / b / c start her Binary attacks, which come back to 3310. The scan found those attacks but listed
  them as ordinary standing normals (x was even merged with her ground jab), and in 3310 the AI waited for control that
  never came. Only the prompt answers (v3.20) pressed a button now and then - the one or two attacks.
* **Scan:** moves read in such a state (a "hub") are marked `hub=<state>`: usable only there, or as a cancel the scan
  found from one of them. Scan version 7 - rescan.
* **AI:** in a hub without control it now picks among that hub's attacks the same way it picks moves in neutral (learning,
  combos and taught examples included), and between them flies toward the opponent (forward, up or down) until in
  reach. Nothing else is chosen there, and the prompt answers stay out of it. Attacks from the hub are never used on
  the ground.
* Characters that idle in a state of their own (Kirbey's Manda, v3.11) use the same marking; their moves were already
  only used from there in practice.

### v3.21 - learning from built-in AI patches (native / study)
Report from the Discord (mondoeggo): with `NativeAI.mode = native` the adaptive AI did not learn from the built-in AI's
movements, for characters with configurable AI patches (DMM, Holn). Checked on DMM's Giant Chicken patch and the
Madoka & Kyosuke (Orange Road) AI patch: true, almost nothing reached the AI's tables.
* **Cancels were ignored.** The watcher counted an attack only when it started from a neutral state. AI patches combo
  nearly everything (light punch -> strong punch -> special), so only the opening hit was seen. Attacks cancelled into
  are now learned too, as moves, as follow-ups (which move after which) and as whole combo routes. The later parts of one
  move (a special's second state) are not mistaken for new attacks.
* **One input, several states.** Giant Chicken's x is a punch from afar and a throw up close; the AI knew x by the
  throw's state only, so every punch the built-in AI threw was "a move we cannot reproduce". Every state the scan finds
  for an input now counts (also for the cancel routes the scan reads).
* **`Learning.observe_humans = 0`** no longer stops learning from the built-in AI (it is about humans);
  `algorithm = reinforcement` and `Learning.enabled = 0` still do.
* **`NativeAI.mode = study`** (new, also per character in the GUI's Characters tab): the built-in AI plays the
  character's first `NativeAI.study_rounds` rounds (6) while Adaptive AI learns from it, then Adaptive AI takes over and
  plays with what it learned. The switch only happens between matches: an AI patch switched on at the start of a match
  stays on until it ends.
* **status.txt** shows what was learned: `NATIVE AI (watching: N of its attacks learned this match, N in all, N rounds)`.
* With `native` the built-in AI keeps playing; what is learned is used when Adaptive AI plays the character (`suppress`,
  `auto`, or `study` once the study rounds are done).
* Still out of reach: moves only the built-in AI can start (no input leads to them) cannot be copied, only counted.
  Some Japanese-style configurable patches switch their AI on from their own settings rather than from the AI level
  (Orange Road's patch: the first `value` line under the AI settings in its .cmd). Such a patch can block the normal
  inputs while its AI is on; for those, use `native`/`study`, or set that value to 0 if you want Adaptive AI alone.

### v3.20.1 - simple view for players new to Python
Request from the Discord (mondoeggo): a GUI for those inexperienced with Python.
* **Simple tab** (first tab; opens there the first time): five plain steps - pick the Ikemen GO folder, install /
  update (or get the newest version from the internet), scan the characters, choose how the computer plays
  (difficulty Easy - Very hard or "follow Ikemen's AI level", play style, keep learning, tag on / off), and save. It
  changes the same settings as the full GUI.
* **Switching views:** "Show all tabs (full view)" at the top of the Simple tab brings back every other tab; unticked, only
  the Simple tab is shown. The Home tab has a *Simple view* button. The choice is remembered
  (`adaptive_ai_gui_view.txt`).
* **Start Adaptive AI.bat:** double-click it (in the pack, and in the Ikemen GO folder after installing) to open the
  GUI without typing a command. Python 3 still has to be installed; if it is not, the file opens python.org's download
  page and says what to tick.

### v3.20 - answering prompts (Riddler's riddles); tag marked experimental
Report: Candido159's Riddler has a riddle hyper - the opponent is caged and shown two answers (up / down moves the
cursor, any attack button answers; the right answer dizzies Riddler, the wrong one the answerer). A CPU fighter never
answered, so the round ran out on the timer.
* **Prompts (new, `[Prompts]`):** when a character has no control, is not being hit or lying down, is not attacking,
  and stays in the same state for 1.25 seconds (`wait_frames`), it is being asked for an answer. The AI answers in one of
  four ways - plain answer (a), up then answer, down then answer, or mashing (directions and buttons alternating, for
  struggle-type holds) - and tries another way if nothing changes within 45 frames. Afterwards it judges the result
  (freed unharmed = good; dizzied, hit or hurt = bad) and learns per character which way works; 20% of answers explore.
  Works for any character with this kind of mechanic, not only Riddler.
* For Riddler's riddle itself the right answer depends on which answer the cursor starts on (chosen at random each time
  and shown as text), so the AI gets it right about half the time - but the round no longer stalls into a time out.
* **Tag is marked experimental** in the settings (`[Tag]` mode and the section's explanation): it is new and can still
  misbehave; set `mode = off` if a tag match goes wrong, and please report it.
* Not verified in Ikemen GO itself (tested against a stub of its Lua API): Riddler's riddle with a real CPU opponent.

### v3.19.4 - assists removed: the empty-screen bug
Report (recording + status, v3.19.3, 2v2 tag): the match went fine, then switching got erratic and for long stretches
nobody was on screen until the timer ran out; the status showed both leaders' last tag decision was an assist, called
within a few frames of each other.
* **Cause: the assists.** v3.19.3 brought a partner in for an assist with TagIn and sent it back with TagOut. Ikemen's
  tag system took the called partner for the new leader and sent the real one off; when the AI then sent the "assist"
  back, the side had nobody left - and since it happened on both sides at once, the screen stayed empty. Assists are
  removed (the setting `[Tag] assists` goes away with the update); switches, tag cancels and hyper cancels stay.
* **Fewer switches out of combos.** A tag cancel now starts neutral - the AI only switches out of a combo once trying it
  (15% exploration) has shown it pays for that character - and after any combo decision the next one waits 4 seconds.
  Hyper cancels keep their small head start (they worked well in the recording).
* **Never right after the other side switched** (2 seconds): two switches at the same moment can leave both incoming
  partners waiting off screen.
* **Settings text:** the update rewrites the explanations in `[Tag]` (yours still mentioned addtag); your values stay.

### v3.19.3 - addtag removed; tag cancels, hyper cancels and assists are the AI's own
Report: still the same problem with addtag (the status file showed every fighter as benched); without addtag it
mostly did not happen. So addtag is gone from the pack, and its ideas are rebuilt on Ikemen GO's own tag mode:
* **Removed:** the *Install addtag* / *Remove addtag* buttons, `--addtag` / `--remove-addtag`, `tools/addons/addtag`,
  the `[Tag] system` setting and everything in the AI that read addtag's states. The next install / update takes an
  addtag set-up made by the pack out of `save/config.ini` (old Air / Cmd / Const back, its States and Fx entries gone,
  backup kept) and deletes `data/addtag`.
* **Kept, as the AI's own** (in `data/adaptive_ai_tag.zss`, which works with Ikemen's `tag.zss`):
  * *switches* - as before (low life, hurt with red life, an opening when the partner is fresher), with w / d;
  * *tag cancel* - an attack hits and there is half a bar: for one frame the AI asks the zss to take half a bar and give
    control, presses the tag button, and Ikemen switches; the partner coming in opens with an attack;
  * *hyper cancel* - the same out of a super that hits, for a bar; the partner coming in opens with a super;
  * *assists* - in neutral at mid range or while a hit lands, a partner waiting on the bench is brought in (TagIn), the
    AI plays it for one attack (2.5 s at most), and sends it back (TagOut). The leader keeps fighting meanwhile.
  All of them learned per character as in v3.19 (do it vs not, judged 5 s later), the team cooldown applies.
* The tag zss is still only registered where Ikemen's tag commands exist; if Ikemen GO reports an error in it,
  reinstall with `--no-tag`.
* Not verified in Ikemen GO itself (tested against a stub of its Lua API): the assist part uses the TagIn / TagOut
  controllers with Ikemen's `StateTagEnteringScreen` / `StateTagLeavingScreen` states, and tag.zss may send an
  assisting partner off early; a call that never brings the partner in is withdrawn after a third of a second and
  given up after 4 tries.

### v3.19.2 - addtag switching for real; GUI in small windows
Report (with a recording, 3v3 addtag): the team switched at full life early in the round, then nobody came in - the
opponent stood alone on screen.
* **addtag benches partners its own way.** Ikemen GO's tag.zss takes the waiting partners off the field with *standby*;
  addtag does not - its partners wait off screen in its own states (190190-190199) and an assisting partner is marked by
  addtag itself. The AI went by standby only, so after the first switch it took the character that had just left for
  one still fighting: that one kept being played and kept pressing buttons from off screen (tag, assist, direction),
  which sent the incoming partner back out and left the side empty. Now a character in addtag's partner states, or out
  for an assist, counts as benched: it is not played and presses nothing, and only partners in addtag's "ready" states
  (190191 / 190192) are tagged in or called for assists.
* **No switching at full life.** An opening (opponent dizzy or down) is only a reason to switch when the partner is
  fresher (more life) and the leader is below 90%; no switches in a round's first 5 seconds; and where tagging and
  staying have looked equally good so far, it stays (exploration still tries a switch now and then).
* **GUI:** the Save / Reload bar no longer disappears in a small window (it is laid out first, at the bottom); the Home
  tab scrolls; the mouse wheel scrolls the area under the pointer (before, only the last-built area listened to it) and
  works on Linux too; the window cannot be shrunk below 640 x 400.
* Not verified in Ikemen GO itself: whether its Lua can read `sysfvar(4)` / `map("assist")` (if not, assisting partners
  are still recognised by their addtag states, just not during their assist attack itself).

### v3.19.1 - no more double switches
Report: the AI tagged more than it should - twice in a row, the partner coming in did nothing and tagged straight out
again, until only one character was left on screen. It was the AI, not your settings:
* **It kept pressing.** After deciding to switch it tapped the tag button every few frames for up to 45 frames. The first
  tap started the switch; the next ones, during the tag-out animation, asked the system for another one. Now it taps once
  (2 frames), retries once 20 frames later only if nothing happened yet, and stops the moment its state changes.
* **The incoming partner could switch straight back.** Each character judged on its own, so the one that just came in
  could see an "opening" or low life and leave at once. Now the whole team waits after any switch: `[Tag] cooldown`
  (8 seconds; assist calls 2 seconds), counted from the moment the character on the field changes.
* **The incoming partner stood still at first** while its learned data loaded. Benched members' data is now loaded
  during the match, before they are tagged in.

### v3.19 - BurningSoul's addtag tag system
addtag (by BurningSoul, based on the ZSS version of add004; included with his permission, non-commercial use like the
original) is a tag system for 2v2 and 3v3 tag with switches, tag cancels, assists and dual hypers. It is now shipped in
`tools/addons/addtag` and the AI plays it.
* **Installing it:** Home tab *Install addtag* or `install.py --addtag`: copies it to `data/addtag` and points
  `save/config.ini` at it - Air, Cmd and Const to its common files, `Add.cns`, `Add.zss`, `Tag.cns` into States (before
  `training.zss`), `Tag.def` into Fx - with a backup (`config.ini.addtag.bak`); *Remove addtag* / `--remove-addtag` puts
  the old values back. Do not use it with add004-patched characters or add004's `common1.cns`.
* **Playing it** (`[Tag] system = auto` finds it in config.ini's States; `addtag` / `ikemen` force one):
  * *switch* (low life, hurt with red life, opponent dizzy or down): back + d / w - addtag's `shift_fwd` / `shift_back`;
  * *tag cancel* (new): when one of its attacks hits and it has half a bar, it switches mid-combo so the partner comes
    in attacking;
  * *hyper cancel* (new): when a super hits and it has a bar, down + d / w cancels into the partner's super;
  * *assists* (new): d / w alone calls the partner in for an attack - in neutral at mid range, or while a hit lands
    (addtag allows them after about 5 seconds of a round; the AI waits 5 seconds between calls).
  With three members it picks the button that brings in the healthiest partner (d = previous, w = next).
* **Each of these is learned** like the v3.18 switches: tag-cancel, hyper-cancel, assist in neutral and assist on a hit
  each have their own value for doing it vs not, judged by the damage dealt minus damage taken in the 5 seconds after,
  per character. Something that never comes out after 4 tries (no meter, the system refuses it) is dropped for the match.
* With addtag the characters' built-in AI stays off, as usual; addtag's own AI switching (random, when the leader has
  less life than its partner) only runs for characters with an AI level, so the adaptive AI makes these choices.
* Settings: `[Tag]` system, tag_cancels, hyper_cancels, assists.
* The installer now also checks the command file `save/config.ini` names (addtag's) for the tag commands before
  registering `data/adaptive_ai_tag.zss`.
* Not verified in Ikemen GO itself (tested against a stub of its Lua API): the exact timing addtag accepts for each
  command (the AI presses for up to 7 / 20 / 45 frames and gives up after that); a character with its own super range
  (`superAttacksStartStateno` constants other than 3000-3999) is only seen in a super when the AI started it as one.

### v3.18 - tag team matches
Report: in tag team matches the AI played but never tagged in another character, not at low health and not when the
opponent was stunned.
* **Why:** Ikemen GO's tag system (`data/tag.zss`) switches partners when the leader's commands `TagShiftFwd` /
  `TagShiftBack` (the **w** / **d** buttons of `data/common.cmd`) come in. Its own AI switching only runs for characters
  whose AI level is above 0 - and the adaptive AI switches that off (NoAILevel) so the character's built-in AI keeps
  quiet. Nobody pressed the tag buttons.
* **The AI now tags.** A new state file, `data/adaptive_ai_tag.zss`, gives it the w / d buttons (the installer registers
  it when `data/common.cmd` has `TagShiftFwd`; `--tag` / `--no-tag` override). The leader considers a switch when it has
  control, is on the ground and not being hit, and a partner waits on the bench:
  * *low* - its life is below 30% and a partner has clearly more;
  * *hurt* - below 60% with a lot of red life, which comes back while it rests on the bench;
  * *opening* - the opponent is dizzy or knocked down: a free switch, and the tag-in attack where the tag system
    has one.
  With three or more members it presses the button that reaches the healthiest partner first (w = next, d = previous).
* **It adapts.** Each decision - tag or stay - is judged 5 seconds later (damage dealt minus damage taken by the whole
  team, KOs counted, or at the round's end), and the value of tagging vs staying is learned per situation, per character,
  and kept in its profile. A character whose low-life switches keep going badly learns to fight on, one whose openings
  pay off tags more; 15% of decisions try the less proven choice so it keeps learning. Where switching never works
  (pressed, still out) it stops trying for the match, and those failures are not learned as bad switches.
* Settings: `[Tag]` mode, low_life, hurt_life, openings, explore, judge_seconds.
* Not verified in Ikemen GO itself (tested against a stub of its Lua API): that the tag system reads buttons asserted by
  AssertInput (it reads the same command buffer the characters' moves use, so it should); and on tag systems other than
  Ikemen's own `tag.zss` (for example PotS's active tag) the buttons may differ.

### v3.17 - reloads, resource recharges and transformations
From the Discord (MP): Enrico Pucci by 0011 never used the supers that move him up from Whitesnake to C-Moon and Made in
Heaven; Kohaku's Homura Akemi has ammunition for some of her moves and reloads with B; YU_Toharu's Hatsune Miku
(MIKU_APPEND) gets her notes back by taunting. In general: moves that deal no damage but have another use.
* **Moves gated on the character's variables.** The scan now reads conditions like `Var(48) >= 3` (Homura's EX shots need
  3 bullets) and `var(3) = 0` (a Whitesnake-only move) from each move's command entry, and the engine reads those variables
  in the match, so the AI only tries what the character can actually do right now. Pucci went from 94 to 131 usable
  attacks, each tied to its stand (an input that every stand has stays usable in all of them).
* **Utility moves** (a new kind, kept out of the attack learning, so they are not "punished" for never hitting):
  * *refill*: a move that sets or adds to a resource other moves need - Homura's reload (B, ammo back to 10), Miku's
    taunt (start, +1 note per 20 frames). Used when the resource is below 40% or empty;
  * *transformation*: a move costing a bar or more that switches the variable moves are gated on - Pucci's C-Moon
    (2 bars, Whitesnake -> C-Moon) - or that only calls out a helper from its command entry - Made in Heaven, which the
    scan did not see at all before (it is a `type = Helper` entry, not a ChangeState). Used once possible, half the time
    it is checked.
  Both only when it is safe: the opponent at least 130 pixels away, knocked down, or stuck in a hit. A utility move that
  never comes out is given up after 4 tries. Settings: `[Utility]` mode, safe_distance, refill_below, mode_chance.
* **Moves that spend an empty resource** (a Desert Eagle shot with no bullets only clicks) are mostly skipped while a
  reload exists, so the AI reloads first.
* Free toggles (a stand on/off on one button) and the character's own AI commands are not used as transformations.
* `aai_scan.py --list` shows it: `[refill var(48) up to 10]`, `[mode var(3) -> 1]`, `[needs 48g3]`, `[uses var(48)]`.
* Scan version 6 (rescan).
* Checked on the three characters MP sent: Homura - reload found, EX shots need 2-10 bullets, Desert Eagle / RPG spend
  them; Pucci - C-Moon and Made in Heaven found as transformations, moves tied to their stands; Miku - taunt found as the
  note recharge. Not verified in Ikemen GO itself: that its Lua `var()` reads the character's variables during a match
  (it is the same call the hint settings already use; if it cannot, the gates are ignored and nothing changes).

### v3.16 - the real cause of the scan freeze (Rick's Jinx)
MP found the character that froze the scan: Rick's Jinx. One of its hits has
`damage = floor(256*256*256*64*(EnemyNear,Const(data.defence)/100)*(1/fvar(0)))`. The scanner worked damage formulas out
with Python's own `eval()`, and to Python `(EnemyNear, ...)` with a comma is a list of two values, and
`1073741824 * (list)` means "repeat that list a billion times" - a 16 GB object. Linux refuses that at once, which is why
it never showed up here; Windows hands out the memory and fills it, which froze MP's computer (and in v3.14 got the
character stopped as FAILED by the new memory watch).
* **Damage formulas are now read by a small calculator of our own** that only does arithmetic on numbers (+ - * / %,
  comparisons, and/or/not, IfElse/Cond, ceil/floor/abs/min/max). Lists, powers, attributes, text and any value above a
  trillion are refused at once, and the damage is then read the simple way (largest plain number). Nothing in a character's
  files can make the scanner build large objects any more.
* Jinx now scans in about a second: 29 moves, strongest hit Silver Bullet (25.6% of a life bar).
* v3.14's time and memory guard stays as a safety net.

### v3.15 - the GUI crashed on start after a scan (OverflowError in balance_priors)
After scanning a roster the Roster tab went blank, the GUI crashed, and from then on it would not open
(`OverflowError: (34, 'Result too large')` in `balance_priors`).
* **Cause:** a damage formula using `^` (power, in MUGEN) was worked out with the opponent's life and `random` filled in
  (1000 and 999), so something like `random ^ 3 ^ 2` became a number with hundreds of digits. That character's scan then
  held an astronomically large "burst" value, and comparing it with the roster overflowed. A larger power never finishes at
  all and eats memory while it grows - very likely what froze MP's computer in the v3.13 report.
* **Fixes:**
  * formulas with `^` are no longer computed; their damage is read the simple way (the largest plain number);
  * hit damage is capped at 100000 and a move counts at most one life bar (instant-kill moves such as JHONS_LEE's, which
    the scan counted as 10000 life bars, no longer dwarf the roster);
  * the balance estimate keeps every value in a sane range and skips broken ones, so old scans with absurd numbers no
    longer crash anything; the AI caps their damage when it loads them;
  * the GUI opens even if the estimate fails for any reason (it is only a starting guess).

### v3.14 - a scan can no longer freeze the computer
From the Discord (MP): scanning his roster froze the computer (the scan stopped moving, memory went past 12 GB, forced
restart); he narrowed it to Kishio's JHONS_LEE.
* **Every character is now scanned in a guarded worker process.** If one takes longer than 60 seconds or uses more than
  1.5 GB of memory, the worker is stopped, that character is listed as FAILED with the reason, and the scan carries on with
  a fresh worker. Applies to the command line, the installer's `--scan` and the GUI (including the move list view).
* **The character being scanned is shown while it is scanned** (console: `scanning <name>`; Roster tab: "now: <name>").
  Before, a name was only printed after its scan finished, so a stuck scan showed the previous character.
* **Characters are scanned in the order Windows Explorer shows them** (ignoring upper/lower case). Before, folders with
  capital letters were scanned first, so "the one after the last line" in the console was not the one after it in Explorer:
  JHONS_LEE (capitals) had already been scanned near the start of MP's roster. JHONS_LEE itself scans normally here in 0.4 s
  (25 attacks, 12 specials/supers, with each of its .cns/AI file combinations and on Python 3.11-3.13), so the character
  that really froze is probably the folder right after `jfm` in Explorer whose name is in lower case. With this version
  the scan names it and skips it instead of freezing; please send that character so the cause can be fixed.
* Not verified: the memory watch on Windows (it reads the worker's memory through the Windows API) could only be tested on
  Linux, where the worker also has a hard memory cap; the time limit works the same on both.

### v3.13 - updates straight from GitHub
* **Auto updater** (`tools/aai_update.py`, and an *Updates* box on the GUI's Home tab): checks the newest commit on the `main`
  branch of the GitHub repository, downloads it, backs up the installed files and installs it with the downloaded installer,
  keeping all settings and learned data. Checks once when the GUI starts (can be switched off); never installs on its own.
  Python standard library only; downloads only from GitHub over HTTPS; refuses zips that are not the pack or that contain
  paths outside the folder; a failed download or install leaves the installed files as they were (and the backup is there).
* `adaptive_ai.version` at the pack root holds the version number (3.13) for the updater and GUI to show.
* Not verified: the real download from GitHub could not be run from the build environment (no access to GitHub from its
  shell); the tests use a fake GitHub serving a zip of the pack in GitHub's layout, and GitHub's commit API answer was checked
  by hand to have the fields the updater reads.

### v3.12 - grapplers (MASA's Zangief), and fixes that affect many characters
From the Discord (MP): MASA's Zangief only used normals, never his command grabs or lariats. Five separate scanner bugs:
* **Scale written as `.8`** was read as 8: every reach was ten times too long. This affects any character whose
  `Size.XScale` (or other scale) is written without the leading 0. Zangief's jab now reaches 79 instead of 888.
* **Buttons that must be pressed together** (`Command="x" && Command="y" && Command="z"`, MASA's Double Lariat) were
  scanned as x alone. Now x+y+z, and such moves in the 1000+ range count as specials.
* **`Ctrl || (Time < 2 && StateNo = [200,399])`** made the Spinning Piledriver and lariats look like cancel-only moves, so
  the AI never used them from neutral. A trigger that also allows `Ctrl` is now a neutral move.
* **Damage formulas** such as `Ceil((22 + (Random<600 && ...) ...) * IFelse(P2Life>210, 1, ...)) * 7` were read as their
  largest number (600). They are now worked out for a typical hit: variables 0, float variables 1, random checks false,
  the opponent at full life (154 here). Formulas the scanner cannot read fall back to the old method.
* **Throw damage** lives in the states a throw puts the opponent in, not in the HitDef (`Damage = 0`). The scanner now
  follows `p2stateno` and the thrower's `TargetState` and counts the LifeAdd there: the Spinning Piledriver went from
  0 to 0.62 of a life bar, normal throws from 0 to about 0.27.
* MASA writes each 360 eight ways under one name; the scanner keeps one that ends on up (`B, D, F, U, x`), so the button
  comes during the jump start (his trigger allows `StateNo = 40`) instead of after leaving the ground.
* With these, a fresh Zangief picks the lariats and the Spinning Piledriver up close in the simulator; before, only normals.
  His mode-specific moves (`Var(10) = 2`, Super/X mode) are listed too: in the other modes they do nothing, and the AI
  drops them after a few tries.
* Tests: `test_scan_inputs.py` 50.

### v3.11 - charge moves, self-damaging moves, more input styles
From the Discord (MP), with MASA's SF2 Guile, Magic Geese, Rage Rock (K-Rock_WLS) and Kirbey's Manda:
* **Guile never used his charge moves.** The scanner found 3 moves for him. MASA writes one ChangeState for the light,
  medium and hard versions (`Trigger1 = (Command="waza1_light"||Command="waza1_middle"||...)`) and picks the state in
  the value (`Value = IFelse(Command="waza1_light"..., 1000, IFelse(..., 1001, 1002))`); all his normals work the same
  way. The scanner now splits such a choice into one move per input and works out the state each input leads to.
  Guile: 3 moves -> 32, including Sonic Boom and Flash Kick in all three strengths (charge versions that only exist in
  special modes are dropped in favour of the full charge, and so is a lone-button version of a move that also has a
  motion).
* **Charging like a player.** Charge characters now sit down-back when they would otherwise stand still, and the AI
  counts how long back / down have been held: when a charge move is chosen with the charge already built (from sitting or
  blocking), it goes straight to the release instead of starting a new second-long charge (`Combos.charge_posture`).
* **Manda killed itself.** Its moves are not in State -1 at all: it idles in state 3000, which reads the inputs itself
  (1 move found -> 10). The scanner now recognises such "hub" states. One of its supers switches on a variable that drains
  life every few frames.
* **Self-damage.** The scanner marks moves that cost their user life: a LifeAdd on itself in the move's own states (not
  in the states it puts the opponent in), or switching on a life-draining variable. The AI also notices it in play: life
  lost in its own (non get-hit) state right after a move, with the opponent not attacking, is charged to that move (this
  catches cases the scan cannot follow, such as Rage Rock's supers that hit himself through a helper). Such moves are not
  used when they would leave less than 30% life (`Combos.self_damage_floor`), nor twice within 15 seconds.
* 360 / 720 motions, down-down motions and charge moves next to motion moves were already scanned: Magic Geese's 360
  is found as F, D, B, U, x (71 moves), Rage Rock's charge special as B (hold 33), F, x next to his motions (48 moves).
* Tests: `test_scan_inputs.py` 46, `test_systems.py` 42.

### v3.10 - checked on Retro Suika, Youmu-Chan's characters and VPFG
With the character files from the Discord (Retro Suika RSR+, Uzawa Reisa, Sorasaki Hina, Momoi Wang, Izuna, VP Allen /
James, kfm_zss):
* **Retro Suika's prompts.** Her card moves (1100-1400, 2100-2400) stop with *no* attack state (movetype I, no control)
  and wait for a, b, x or y (y needs 500 power) between frames 9 and 67. v3.9 only gave follow-ups in attack states, so
  it never pressed. Now any state without control that waits for a button gets it; if the chosen button does nothing for
  12 frames (e.g. not enough power), the next option is tried.
* **AI-only characters, detected properly.** Youmu-Chan's characters switch their AI on with a variable (`AILevel` ->
  `var(59) = 15`) and every AI move checks `var(59)`, not `AILevel`, so v3.9 counted none. The scanner now finds such "AI
  on" variables and counts the states the built-in AI starts that no input was found for. `NativeAI.mode = auto` picks
  `native` when that is at least 3 and at least half the moves found by input: Reisa (3 by input, 3 AI-only) and Hina
  (8 / 4) now play with their own AI; Momoi Wang (21 / 6) and Izuna (18 / 3) stay with the adaptive AI, matching what
  was reported (they worked).
* **Combo breakers used more** (MP: "it does know how to use them, just not as often as I think it would"). One try per
  combo with a 10-frame press, at the 4th hit, 50% of the time, missed most chances: VPFG only accepts a break from the
  5th hit on. The button is now held from the 3rd hit for as long as the combo lasts, tried 80% of the time while
  unknown, and nearly every time once a break has worked for that character (after 10 tries without one: 10%).
* Tests: `test_systems.py` now 32.

### v3.9 - ZSS characters, AI-only characters, follow-up prompts, combo breakers
From the Discord: kfm.zss moves were not recognised (Pedro); Retro Suika's "press a button now" moves finished without
the AI pressing anything; the AI never used VPFG's Combo Breaker (or OHMSBY-style bursts); some AI-only characters
(Youmu-Chan's Uzawa Reisa, Sorasaki Hina) lost moves under `suppress`; and a suggestion for an automatic per-character
choice of the built-in AI mode (MP).
* **ZSS.** The scanner now reads Ikemen's ZSS state files: `[StateDef 200; type: S; movetype: A; ...]` headers,
  `hitDef{...}`-style controllers and `if / else if / else` blocks (the conditions of the blocks around a controller become
  its triggers). kfm_zss: 0 moves before, 33 now (normals, specials, EX moves, both supers, the follow-up knees).
  `aiLevelF` is recognised like `AILevel`.
* **`NativeAI.mode = auto`** (default for new installs): decided per character from its scan. The scanner now counts attack states
  that only the character's own AI can reach (ChangeStates behind an `AILevel` check with no input). Mostly AI-only
  (at least 3 such states and at least as many as the moves reachable by input) -> `native` (its own AI plays, the adaptive
  AI watches); a few AI-only moves -> `keep` (both play); otherwise -> `suppress`. Characters without a scan stay `suppress`.
  The console says what was chosen and why.
* **Follow-up inputs.** The scanner looks inside each move's states for ChangeStates triggered by an input (a second
  hit on a button press, rekka follow-ups, prompts that wait for a button). As soon as the character is in such a state,
  the AI gives the input; a lone button is tapped every other frame for up to a second, since when the move starts
  listening is not known (`Combos.followup_chance`, default 0.85).
* **Combo breakers / bursts** (`[Breaker]`). After `min_hits` hits of a combo (default 4) the AI holds a button
  (`buttons`, default x) for `hold_frames`. It learns per character whether it works (being hit -> straight into an attack
  or custom state = a break): after 8 tries with no success it only retries 5% of the time, so characters and games
  without breakers lose nothing. VPFG's Mega Burst (both tag buttons) is not used: the mod's input layer has no tag
  buttons.
* GUI: the per-character built-in AI choice in the Roster has `auto`.
* Tests: `test_systems.py` now 26 (ZSS, AI-only detection and the auto choice, follow-ups, breakers).

### v3.8 - POTS-style characters, explod buffers, dodges/rolls/dashes/Custom Combos
From a Discord report on a mostly POTS-style roster: characters by POTS "could barely do anything other than block",
KarmaChameleon's mostly spammed a handful of moves, and the AI never used dashes, rolls, dodges, Custom Combos or level 2/3
supers (Nexus and BDS characters did well). Checked on POTS's Yuri, KarmaChameleon's Yun, Nexus' Daigo and BDS's Supergirl:

| Character | moves found before | v3.8 |
|---|---|---|
| Yuri (POTS) | 1 | 48 (specials, EX, level 1-3 supers, dodge, rolls, dashes, Custom Combo) |
| Yun (KarmaChameleon) | 22 (normals only) | 47 (specials, EX, supers, Genei-Jin, rolls, dashes, Custom Combo) |
| Daigo (Nexus) | 46 | 49 (+ rolls, MAX mode); damage was read as 11 for every move, now the real values |
| Supergirl (BDS) | 48 | 51 (+ roll, modes) |

* **POTS input maps.** POTS characters read their inputs in a ZSS State -4 and store them in maps named in numpad
  notation; the moves check `map(cmd_236p)`, `map(cmd_2363214kk)`, `map(cmd_623pp)`. The scanner reads those names
  (p = punch, pp = two punches, k / kk = kicks, `root236p` = the air version, `66` = dash). Maps named after a command are
  read too.
* **The built-in AI switch came too late for them.** That input reader only runs while `AILevel` is 0, and it runs in the
  character's own State -4, *before* the common state that asserts NoAILevel (Ikemen compiles common states after the
  character's). So the character never saw the AI's inputs at all; it could only walk, jump and block. When a scan finds
  such a check, the slot's AI level is now set to 0 while the round is fought and restored afterwards
  (`NativeAI.silence = auto|flag|level`).
* **Explod buffers** (JustMorphPointman's EXPLODsive Buffering System, used by KarmaChameleon and others): moves check
  `NumExplod(90010006)` instead of commands. The scanner reads the ID legend the system carries in its comments
  (`;D, DR, R: (QCF) 90010006`), including held directions for crouching normals and "any two of x / y / z" checks (exactly
  two buttons are pressed, never all three).
* **System moves.** Moves that do not hit are no longer thrown away when they are useful: dodges and rolls (invincible
  states) become **evasions** the AI uses against incoming attacks instead of blocking (`Defense.evade_chance`, default 0.2;
  which one is learned; never in neutral), and power-ups that cost a bar or more (Custom Combo, MAX / Genei-Jin modes) are
  kept as supers used up close. Dashes are confirmed (the AI's own double-tap dash covers them).
* **Scanner fixes:** `a || b` keeps only the first alternative at every bracket level (throws no longer press forward and
  back at once); `ifelse(map(cmd_reverse), ...)`, `ifelse(P2Dist x < 0, ...)` and mode switches take one branch; damage
  formulas such as `ceil(ifelse(fvar(11) * 25 < 7, 7, fvar(11) * 25))` read as 25, not 11; state numbers like
  `1000 + 10 * (var(50) > 0)` give the base move; literal `command = "/$F"` counts as holding forward.
* **Teaching** (Pedro: "I don't think it had any effect"): the chance to copy is no longer cut by the AI level or a balance
  handicap, and the console prints after each match how many examples were stored and copied, e.g.
  `teach: Chizuru stored 41 example(s) this match (118 kept), copied them 63 time(s)`. Reminder: teach by playing *as*
  the character; playing against her teaches the character you are using.
* GUI: scans made before v3.8 show as "old scan: rescan" and are included when scanning "only new characters and old scans".
* New tests: `test_systems.py` (11), `test_scan_inputs.py` now 41.

### v3.7 - teach a character by playing it; sort the roster
From the Discord: "I wish there was a way to teach the character by playing against them, like CBR AI" (LB Chizuru was
still too random), and "I would like to be able to sort the characters by Rating".
* **Teaching by example** (`[Teach]`). While a human plays a character, what they do is stored as cases: the situation
  (distance, height, both stances, the opponent's stance and whether it is attacking or being hit, corners, life lead, power,
  the previous action) and the action, in the AI's own action names (a scanned special, a normal, walk, dash, jump, wait).
  When the AI plays that character it looks up the closest stored situation and, if it is close enough
  (`Teach.min_similarity`), does what the player did there (`Teach.weight` = how often). Its own learning still runs
  underneath. An example that keeps failing for the AI loses weight until the AI stops copying it, and the random trying-out
  of moves drops by up to 70% once it has a teacher. Repeated habits are merged into one heavier example; up to
  `Teach.max_cases` examples per character, kept in its profile. Lookups only read nearby distances, so a full store stays
  cheap in Ikemen's Lua VM.
* Measured in the simulator (3 seeds; a scripted "player" plays the character for 3 matches, then the AI plays it): how
  differently the AI spends its free decisions from its teacher (0 = same habits, 1 = nothing in common) went from
  0.66-0.77 with the old imitation learning to 0.26-0.38 with teaching. Win rates stayed the same or rose (vs the hardest
  bot: 75% with imitation only, 100% with teaching).
* The old imitation (`Learning.observe_humans`) is unchanged; teaching records even when it is off. `Teach.mode = use`
  copies existing examples without recording new ones, `record` only records, `off` does neither.
* **GUI:** click any Roster column title to sort (numbers highest first, again to reverse, empty values always last; the
  order is kept on refresh). New *Taught* column. Learned data tab: *Forget teaching*, *Export teaching...* and *Import
  teaching...* (`.teach` files, so a well-taught character can be shared).
* Status line: `taught=<examples> used=<times copied>` per character.

### v3.6 - characters with an input buffer (first character-specific report: LB Chizuru by Vans)
A user reported that LB Chizuru learned very slowly and only jumped, blocked high and pressed a button now and then. The
cause was the scanner, not the learning: it found **0 moves** for her (now 34).
* **Input buffers.** Many KOF-style characters do not check `command = "qcf_x"` in State -1. A helper reads the commands and
  keeps them in variables, and the moves check those (`helper(10371), var(21)` for the motion, `var(0)` for the button,
  `var(17)` for "both punches", `sysvar(1) & 8` for "down is held"). The scanner now reads the helper's `VarSet`s to see
  which command sets which variable, and turns a move's variables back into real inputs: motion, then button(s), with a held
  direction pressed together with the button. Cross-up mirror triggers (`p2dist X < 0`), tag-partner commands and
  release-only checks are skipped. This is generic, not a Chizuru patch.
* **`[State N, label]` headers.** A controller belongs to the Statedef above it; the number in its header is only a label
  (Chizuru's files copy headers like `[State 205, 1]` into Statedef 200). The scanner went by the label and lost most HitDefs.
* **State numbers given as expressions**: `ifelse(p2bodydist x <= 22, 205, 200)` (close/far normals; the default 200 is used),
  `1120 + (var(23) * 10)` and `stateno + 1`.
* **`cond(AILevel..., a, b)` / `ifelse(AILevel..., a, b)`**: the scanner takes the branch a human player uses.
* **Throws**: a blockable hit that only sends the opponent into a custom get-hit state (sweeps, knockdowns) is no longer
  counted as a throw.
* **Inputs switched off while AILevel is on.** Some characters ignore their own inputs while their AI level is above 0
  (`!AILevel || ...` on every move). The scan notes it (`ag=1`), and the engine then silences the built-in AI for that
  character even with `NativeAI.mode = keep`; otherwise the adaptive AI's inputs would do nothing. With the default
  (`suppress`) this was already the case.
* Moves found through a buffer get readable names (`sc_qcf_x`, `sc_2qcf_xy`, `sc_down_a`).

### v3.5 - exact inputs, multi-state supers, faster start
From user reports on real characters:
* **Commands defined more than once** (a full motion plus easier shortcuts, which MUGEN allows) were scanned as the *last*
  definition, often the shortcut: a half-circle could show up as `D, B, x`. The scanner now keeps the full version, which is
  also what the movelist shows.
* **No more added inputs.** After a motion the button used to be pressed together with the motion's last direction
  (`~D, DF, F, x` became `..., F+x`, and `D, D, x` became `D, D, D+x`, which can make a character crouch and get a different
  move). Buttons are now pressed exactly as the command says; a direction goes with the button only when the command asks for
  it (`F+x`, or a held `/F`). Old scans are corrected the same way when they load.
* **Repeated directions** (`D, D, x`) were sent as one long press, so such moves never came out. A short release now goes
  between them.
* **Supers that span several states** (a pause/flash state that changes into the state that hits, typical for level 3s) were
  discarded as "not an attack". The scanner now follows `ChangeState` chains (and helpers in them), taking damage and reach from
  the state that hits and adding the pause to the startup. `[Statedef -1]` blocks in `.st`/`.cns` files are read too, not only
  the `.cmd`.
* **One move, however it was found.** Moves from the scan, `movelist.dat` and the built-in motions were compared including hold
  lengths and the added direction, so the same move often counted as two and its learning was split between them. They are now
  compared by the inputs themselves (a charge counts as a charge whatever its length).
* **Head start for new characters** (`Scan.prior_weight`, 0.6): until a scanned move has been tried a few times, the AI judges
  it by its scanned damage and reach instead of treating it as one blind guess among many. Simulator, 24 fresh brains against
  the hardest opponent: first match won 71% -> 88%; first-four-match learning evaluation 75% -> 90% with the trained result
  unchanged (92%). A character with **no scan** still has to discover its moves by trial, so scanning is the biggest single
  step for a character that seems "braindead" at first.


### v3.4 - character balance and a simpler GUI
**Balance** (`[Balance]`, on by default). MUGEN characters are not made equal: some hit far harder, combo longer or come with
cheap AI patches. With `NativeAI.mode = suppress` every character is already driven by the same Adaptive AI, so what is left is
the character's own power. Balance evens that out:
* Every character gets a **rating** from its own results (Elo-style, 1500 = average), updated after each round in which every
  fighter was CPU-controlled (no humans, no frozen modes, no mirror matches). Ratings take the handicap in force into account,
  so a held-back character that keeps winning keeps a high rating.
* From the rating comes a **handicap** from -1 (help) to +1 (hold back). A held-back character reacts, blocks and decides more
  slowly, drops some combo links, uses fewer supers and is penalised harder for spamming the same move; a helped one is quicker.
  With `Balance.damage` (0.25 by default) its damage is also scaled down/up by up to 25%, using Ikemen's `AttackMulSet` once at
  the start of each round. That is the most effective part; set it to 0 for a character that uses its own attack multiplier.
* Until a character has `min_rounds` rated rounds, its **scan estimate** counts too: the Roster tab compares every scanned
  character's damage, cancel routes, startup, life and projectiles with the rest of your roster ("Estimate balance from scans").
  Reading a character's AI code cannot tell how well it plays, so results are what decide in the end.
* `manual` mode uses only the handicaps you set per character; any character can be given a fixed handicap in the Roster tab.
* Simulator: a character that deals 1.6x damage, AI vs AI, sides alternating, 40 matches, six runs: it won about 88% of rounds
  with balance off and about 63% with the defaults after the first dozen matches (ratings keep converging; `strength = 1`
  aims for fully even). Behaviour handicaps alone could not close a damage gap that large; damage scaling did.
* Simulate tab: "Pairs from Roster selection" builds an everyone-vs-everyone batch, the quickest way to rate a roster.

**GUI** rebuilt around 7 tabs (was 11 tabs plus 25 settings sub-tabs): Home, Settings (searchable), Roster (scan + built-in AI
+ balance), Players & presets, Simulate, Learned data, Logs. One Ikemen GO folder for everything; unsaved-changes warning on
close. Removed from the GUI: the Movelist check (scans replace it; `tools/aai_movelist.py` still works) and the old Train
section (Simulate does the same and reports results; `tools/train.py` still works).

**Fixed:** `Guard.autoguard = on` was read as the number 1 and ignored (the config reader turns on/off into 1/0); `auto`, the
default, was not affected. Character scans that found no moves no longer count toward balance estimates.

### v3.3 - stalemates, time-outs, built-in character AI, match simulator
**Guard stalemates and Ikemen's Auto Guard.** Rounds no longer stall with one side blocking and the other doing nothing.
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

**Characters' own built-in AI** (`[NativeAI] mode`): `suppress` (default) switches it off with `NoAILevel`/`NoAICheat`
(`data/adaptive_ai_native.zss`); that is why characters sometimes acted with their own AI's aggression. `keep` runs both (the
old behaviour); `native` lets the character's own AI play while Adaptive AI watches and learns. `status.txt` counts attacks the
AI did not ask for, and the scan reports how much built-in AI code a character has.

**Match simulator** (`tools/simulate.py`, GUI *Simulate* tab): batches of real CPU-vs-CPU matches (`--pairs ryu:ken,kfm:kfm`,
`--random 6`, `--tmode simul --partners a:b`, `--fast` for `-speedtest`), a KO / time-out report per character with hit and
block rates, throws, built-in-AI activity and new faults-log lines. `--tune` suggests per-character settings for characters
whose rounds keep timing out (the worst offender is blamed first, so its opponents are not tuned too); `--apply --cycles 3`
writes them into `[char:<key>]` sections (backup `adaptive_ai.cfg.sim.bak`) and repeats until the time-out share is below
`--target` (20%). `--report` summarises every round logged so far. Every round is logged to `save/adaptive_ai_rounds.csv`.

**Fixed:** `[opponent:...]` sections were dropped whenever the GUI saved the config.

Measured in the simulator (60-second rounds, 16 matches per scenario, fresh brains; share of rounds that ended on the timer):

| Scenario | v3.2 | v3.3 | v3.3 trained |
|---|---|---|---|
| AI vs AI, Auto Guard on both sides | 95% | 46% | 25% |
| AI vs AI, no Auto Guard | 78% | 38% | 24% |
| AI vs AI, one side has a damage-soaking shield move | 84% | 24% | 14% |
| AI vs an opponent that guards everything and rarely attacks | 49% | 3% | 0% |
| AI vs a bot that keeps raising a shield | 16% | 16% | 0% |

The learning evaluation did not regress (trained win rate 94%, was 92%).

### v3.2 - character keys and the scan-tab crash
* Fixed: the GUI's Character scan tab crashed when two different characters produced the same key (for example
  "Alternative Tiga IG" and "alternative_tiga_ig"). The cause went deeper than the GUI: the two would also have shared one scan
  file and one learned profile. Keys are now unique (see *Upgrading from v3.0 / v3.1*), checked for 14 awkward names on the
  real VM; old profiles are found under their old key.
* Every scan records which character it belongs to, and the engine refuses a scan made for a different character.
* The scan tab read a setting before it existed (fix first spotted in a community patch) and now opens in a folder that
  already contains characters.
* Added a test documenting a gopher-lua crash (reassigning a function parameter from a parenthesised call); the pack avoids it.

### v3.1 - character scan, speech removed
* **Character scan** (`tools/aai_scan.py`, installer `--scan`, GUI *Character scan* tab that scans in the background): reads
  each character's `.def`, `.cmd`, `.cns`/`.st` and `.air` files for real inputs (including charge and hold-direction moves),
  stances, meter costs, startup, reach, damage, projectile / throw / anti-air moves and cancel routes. Only reads; never changes
  a character. Idea taken from the MUGEN Enhanced AI Generator V36, which writes AI code into characters instead.
* The AI drops blind input guesses once a scan finds a usable move set, only tries cancels the character really has, and never
  throws out a slow super raw.
* Simulator: first-four-match win rate against the hardest opponent 15% without a scan, 58% with a scan in hint mode, 92% in
  auto mode (the simulator's scan is perfect by construction; real scans will have gaps). Sagat's Tiger Cannon from a real
  third-party command file decoded to the correct double quarter-circle.
* Fixed: a character with a missing `.cns` crashed the scanner.
* Removed: battle speech captions (and the Speech tab); the installer drops the old `[Speech]` section.

### v3.0 - save system rewrite and the YOMI Hustle mod port
* **Fixed the "registry overflow" crash** that stopped saving (see *Upgrading from v2*): new streamed `.aai` profile format,
  3 ms save/load slices, temp file + rename, size caps that evict dead-move entries first, independent per-character saves,
  one-time import of old `.dat` profiles, `status.txt` and `faults.log`. It also explains why only some characters saved: the
  crash aborted the rest of that frame. Tested on the real gopher-lua v1.1.0 VM with four large profiles in one match, a
  damaged file and a deliberately failing save.
* Ported from the **Combat AI Strategist** mod for *Your Only Move Is Hustle*: skill (novice ... master) separated from behavior
  (classic, aggressive, dynamic, defensive), both settable per side; fight director; resource strategy (adaptive / spend / save);
  combo book; resource hints (`[hints:name]`); standoff breaker; action discipline; choice of learning algorithm.
* **Imitation:** human-controlled characters are watched and get a profile too (`Learning.observe_humans`).
* Per-side never-use move lists, a random-skill option for AI vs AI, GUI tab for status and logs, buttons to clear combo routes
  or forget opponents. Battle speech captions (opt-in; removed again in v3.1).
* Simulator: master beats novice 13-1; the preferred side under the director wins about 70-80% vs 50% natural; resource
  strategies used supers 47 / 32 / 15 times (adaptive / spend / save); hints roughly doubled use of the move that builds the
  hinted variable (59 vs 23 uses); two fully passive AIs went from no damage in 40 s to first damage after ~8 s; overall win
  rate 48% random -> 75% first matches -> 88% trained (hardest opponent: mean of six brains about 80%, minimum 43%).
* The mod's "passive idle penalty" made the AI walk into a spamming opponent (67% -> 31%), so it defaults to 0.

### v2 - team modes, saving fixes, skill levels, P1/P2, movelists
* **Team modes and Random Test:** single, simul, turns and tag with up to 4 characters per side. Benched characters (tag
  partners, turns reserves) get no input and no profile; a tagged-in partner starts learning when it first fights.
* **Saving fixes:** profiles keyed by folder and file (`kfm_kfm`) instead of display name, so two "Ryu"s and non-Latin names
  no longer share a file; data was no longer lost when a slot's character changed between matches; KO'd and benched
  characters are saved; autosave every 15 seconds through a temp file. Demo mode is off by default, and `frozen_modes` lists
  modes where the AI plays but never learns or saves.
* **Skill presets:** novice, adept, brawler, champion and master (plus your own).
* **P1 and P2 configured separately** (`[side:p1]`, `[side:p2]`, Players P1/P2 tab), any setting overridable per side.
* **movelist.dat support:** `hint` adds listed moves and favours them; `strict` also drops blind guesses (simulator: first-four-
  match win rate against the hardest opponent 27% -> 79%). A GUI tab showed what would be extracted from any movelist.
* Fixed: a false "this move is dead" flag could stick forever; dead flags now need repeated evidence, are never set on a move
  that has worked, and are re-tested now and then (six-brain mean against the hardest opponent 56% -> 84%).
* The installer merges new settings and presets into an existing config without touching your values.

### v1 - first release
* Lua module + ZSS bridge: reads the fight every frame, writes inputs into character Maps, `AssertInput` performs them through
  the character's own commands; works on any character, stops the engine's random button mashing for controlled characters.
* Learns by trying generic inputs (buttons, crouch/forward variants, motions, throws): dead inputs and aliases are detected,
  range, startup, meter cost and hit/block/whiff are measured, and a value table over distance, opponent behaviour, own stance,
  corner and meter level is trained after every action, plus per-opponent tables and round-result credit.
* Anti-spam (repeat limits, share cap, cooldowns, whiff lockout, block/punish penalties), meter policy (smart / always / never /
  finisher), learned spacing, corner pressure/escape, whiff punishing, reaction delay, crouch/stand blocking, fall recovery;
  skill scaled with the Ikemen AI level (1-8).
* About 90 settings in the annotated `adaptive_ai.cfg`, per-character overrides and custom move macros; a Tkinter GUI built
  from that file with a learned-data viewer/reset, installer and self-play training launcher (`tools/train.py`).
* Simulator: 56% random baseline -> 80% first matches -> 98% trained; 8 of 9 working moves discovered (aerial attacks missed).
  These single-run figures turned out to be optimistic; v2 re-measured with six independently trained brains.
