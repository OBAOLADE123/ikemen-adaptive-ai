"""GUI test (run via: xvfb-run -a python tests/test_gui.py). Drives the real Tk widgets through the App's own methods.
Set SHOTS=<folder> to save screenshots of each tab (needs pillow)."""
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "save"))
for f in ("adaptive_ai.cfg", "adaptive_ai.default.cfg"):
    shutil.copy(os.path.join(ROOT, f), tmp)
open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.txt"), "w").write("Adaptive AI profile: Ryu [ryu_ryu]\nmatches=3\n")
open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai"), "w").write(
    "AAI3\nn matches 3\nn elo 1620\nn elo_n 4\nq 1 311 st_a 0.5 4\ntc qcf_x 150 0 1 1 0 0 0 0 0 0 - 0.2 3 0\ntc cr_a 40 0 1 1 0 0 0 0 0 0 qcf_x 0 2 1\ncr 2 3 0.2 st_a%3est_b\ncp st_a st_b 0.4 3 0.1\no foe 1 1 1\nox foe push=0.1 to=1 gb=0.5 gn=3\noq foe 311 st_a 0.2 2\n")
open(os.path.join(tmp, "save", "adaptive_ai_ken_x.aai"), "w").write("AAI3\n")
open(os.path.join(tmp, "save", "adaptive_ai_status.txt"), "w").write("Adaptive AI status\nslot 1 p1 Ryu key=ryu_ryu\n")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import aai_scan as _S  # noqa: E402
_fx = os.path.join(ROOT, "tests", "fixtures")
_src = next(os.path.join(_fx, d) for d in sorted(os.listdir(_fx)) if os.path.isdir(os.path.join(_fx, d))
            and any(f.endswith(".def") for f in os.listdir(os.path.join(_fx, d))))
for i, pb in enumerate(("1e300", "0.2", "0.1")):   # scans from before v3.14 could hold absurd numbers: the GUI must still open
    shutil.copytree(_src, os.path.join(tmp, "chars", "odd%d" % i))
for _d in _S.find_defs(tmp):
    _i = int(os.path.basename(os.path.dirname(_d))[3:])
    open(os.path.join(tmp, "save", "adaptive_ai_%s.scan" % _S.char_key(_d)), "w").write(
        "AAIS1\nv name=Odd life=1000 front=16 sv=5 nm=10 pb=%s ps=5 pc=%s pp=0 pl=1\n" % (("1e300", "0.2", "0.1")[_i], "1e308" if _i == 1 else "2"))
os.environ["AAI_BASE"] = tmp
sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tkinter
import tkinter.messagebox as mb
import adaptive_ai_gui as g
import aai_cfg

OUT = os.environ.get("SHOTS")
mb.askyesno = lambda *a, **k: True
mb.askyesnocancel = lambda *a, **k: True
mb.showinfo = lambda *a, **k: None
mb.showerror = lambda *a, **k: print("   (error dialog)", a)
g.messagebox = mb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_update as tu  # fake GitHub (no network in tests)
GH = tu.FakeGitHub("f" * 40, tu.pack_zip("f" * 40), version="9.99")
g.aai_update.http_get = GH

app = g.App()
app.update()
ok = []
print("PASS  the GUI opens although old scans hold absurd numbers (priors: %s)" % sorted(app.priors.items()))
ok.append(len(app.priors) == 3)


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    ok.append(bool(c))


def pump(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        app.update()
        if hasattr(tkinter, "run_after"):
            tkinter.run_after()
        if cond():
            return True
        time.sleep(0.05)
    return False


def shot(name):
    app.update_idletasks()
    app.update()
    if OUT:
        from PIL import ImageGrab
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"], bbox=(0, 0, 1040, 720)).save(os.path.join(OUT, name + ".png"))


def tab(text):
    app.select_tab(text)
    app.update()


tabs = [app.nb.tab(t, "text") for t in app.nb.tabs()]
print("tabs:", tabs)
check(tabs == ["Simple", "Home", "Settings", "Roster", "Players & presets", "Simulate", "Learned data", "Logs"], "eight clear tabs, in order (Simple first)")
check("Movelist check" not in tabs and "Install / Train" not in tabs and "Character scan" not in tabs, "redundant tabs are gone (movelist check, train, separate scan tab)")
secs = [app.sec_list.get(i) for i in range(app.sec_list.size())]
check(all(s in secs for s in ("General", "Balance", "Characters' own AI", "Guard breaking", "Stalemates & timer", "Anti-spam", "--- expert ---", "Learning")),
      "settings sections have readable names, common ones first (%d entries)" % len(secs))
check(secs.index("Balance") < secs.index("--- expert ---") < secs.index("Learning"), "expert sections come after the common ones")
check({"novice", "adept", "brawler", "champion", "master"} <= set(app.pick_boxes["skill"][0]["values"]), "Home -> Skill offers novice/adept/brawler/champion/master")
check({"classic", "aggressive", "dynamic", "defensive"} <= set(app.pick_boxes["behavior"][0]["values"]), "Home -> Play style offers the four styles")
check(not app.dirty, "nothing is marked unsaved right after loading")
shot("1_home")

# ---- Settings: sections, search, change markers, defaults
tab("Settings")
idx = secs.index("Guard breaking")
app.sec_list.selection_clear(0, "end")
app.sec_list.selection_set(idx)
app.show_section()
check(app.sec_title.get() == "Guard breaking" and any(s.key == "turtle_throw_bonus" for s in app.shown_items), "choosing a section shows its settings")
shot("2_settings")
app.search.set("timer")
check(any(s.key == "timeout_penalty" for s in app.shown_items) and "matching" in app.sec_title.get(), "search finds settings by words in their description")
app.search.set("")
v = app.vars[("Guard", "turtle_throw_bonus")]
v.set(2.0)
st = next(s for s in app.settings if s.section == "Guard" and s.key == "turtle_throw_bonus")
check(app.dirty and app.is_changed(st), "a changed value marks the config unsaved and the setting as changed")
app.set_default(st)
check(not app.is_changed(st) and abs(float(v.get()) - 1.2) < 1e-6, "'Default' puts one setting back")
app.vars[("Guard", "chip_bonus")].set(1.5)
app.sec_list.selection_clear(0, "end")
app.sec_list.selection_set(idx)
app.show_section()
app.reset_section()
check(abs(float(app.vars[("Guard", "chip_bonus")].get()) - 0.6) < 1e-6, "'Reset this section' restores the whole section")

# ---- the Home tab edits the same values as Settings
app.vars[("General", "skill")].set("adept")
app.vars[("General", "behavior")].set("dynamic")
app.vars[("Balance", "mode")].set("manual")
app.vars[("AntiSpam", "max_consecutive")].set(3)
app.vars[("Director", "preferred")].set("p1")
app.vars[("Movelist", "mode")].set("strict")
app.players_tab.data["p1"]["skill"] = "master"
app.players_tab.data["p1"]["behavior"] = "aggressive"
app.players_tab.data["p1"]["blacklist"] = "qcb_z"
app.players_tab.data["p2"]["skill"] = "novice"
app.players_tab.data["p2"]["Timing.reaction_frames"] = "12"
app.chars_tab.data["kfm"] = {"Positioning.aggression": "0.8", "blacklist": "qcb_z"}
app.hints_tab.data["kfm"] = {"var.12": "weight=0.5 cap=3"}
app.skill_tab.data["legend"] = {"Difficulty.fixed_skill": "1.0"}
app.save()
check(not app.dirty, "Save clears the unsaved mark")
cfgp = os.path.join(tmp, "adaptive_ai.cfg")
st = {(s.section, s.key): s.value for s in aai_cfg.load_settings(cfgp)}
ov = aai_cfg.load_overrides(cfgp)
check(st[("General", "skill")] == "adept" and st[("General", "behavior")] == "dynamic" and st[("AntiSpam", "max_consecutive")] == "3"
      and st[("Balance", "mode")] == "manual", "settings saved to file")
check(st[("Director", "preferred")] == "p1" and st[("Movelist", "mode")] == "strict", "director and movelist settings saved")
check(ov["side"]["p1"]["skill"] == "master" and ov["side"]["p1"]["behavior"] == "aggressive" and ov["side"]["p2"]["skill"] == "novice"
      and ov["side"]["p2"]["Timing.reaction_frames"] == "12", "P1 and P2 configured separately (skill, behavior, overrides) and saved")
check(ov["side"]["p1"]["blacklist"] == "qcb_z", "per-side never-use list saved")
check(ov["char"]["kfm"]["blacklist"] == "qcb_z" and ov["hints"]["kfm"]["var.12"] == "weight=0.5 cap=3" and "master" in ov["skill"] and "legend" in ov["skill"],
      "characters, hints and skill presets preserved")
app.load()
app.update()
check(app.players_tab.data["p1"]["skill"] == "master" and "legend" in app.skill_tab.data, "reload shows the saved per-player settings and custom preset")
check("legend" in app.pick_boxes["skill"][0]["values"], "a new preset appears in the skill picker")
app.vars[("Balance", "mode")].set("auto")
app.save()
ed = app.chars_tab
ed.names.selection_clear(0, "end")
ed.names.selection_set(list(ed.names.get(0, "end")).index("kfm"))
ed.key.set("Positioning.aggression")
ed.val.set("")
ed.describe()
check("default" in ed.hint.get() and ed.val.get() != "", "picking a setting in an override editor shows its description, default and current value")
tab("Players & presets")
shot("3_players")

# ---- Roster: scans, built-in AI, balance
ik = os.path.join(tmp, "ik")
os.makedirs(os.path.join(ik, "chars"))
for n in ("mini", "mini2", "mini3"):
    shutil.copytree(os.path.join(ROOT, "tests", "fixtures", "minichar"), os.path.join(ik, "chars", n))
    if n != "mini":
        os.rename(os.path.join(ik, "chars", n, "mini.def"), os.path.join(ik, "chars", n, n + ".def"))
os.makedirs(os.path.join(ik, "chars", "broken"))
open(os.path.join(ik, "chars", "broken", "broken.def"), "w").write("[Files]\ncmd = nope.cmd\n")
tab("Roster")
app.ik.set(ik)
app.use_folder(ik)          # no adaptive_ai.cfg there: keeps editing the current config, lists that folder's characters
rows = {k: app.scan_list.item(k)["values"] for k in app.scan_list.get_children()}
check(set(rows) == {"mini_mini", "mini2_mini2", "mini3_mini3", "broken_broken"} and rows["mini_mini"][1] == "not scanned",
      "the roster lists the characters of the Ikemen folder, none scanned yet")
app.scan_start(False)
check(pump(lambda: not app.scan_busy), "'Scan all' runs in the background and finishes")
check(os.path.exists(os.path.join(tmp, "save", "adaptive_ai_mini_mini.scan")), "it writes <key>.scan")
rows = {k: app.scan_list.item(k)["values"] for k in app.scan_list.get_children()}
check("attack" in str(rows["mini_mini"][1]) and str(rows["mini_mini"][2]) == "no", "the list shows what was found and that there is no built-in AI (%s)" % rows["mini_mini"][:3])
app.scan_list.selection_set("mini_mini")
app.scan_show()
mv = [app.scan_moves.item(i)["values"] for i in app.scan_moves.get_children()]
check(len(mv) == 10 and any(str(m[1]) == "super" and str(m[4]) == "1000" for m in mv), "selecting a character shows its 10 moves, including the 1000-power super")
shot("4_roster")
open(os.path.join(tmp, "save", "adaptive_ai_mini_mini.aai"), "w").write("AAI3\nn rounds 30\nn elo 1700\nn elo_n 30\n")
app.scan_refresh()
r = app.scan_list.item("mini_mini")["values"]
check(str(r[4]) == "1700" and str(r[5]) == "30" and "auto +0.45" in str(r[6]), "rating, rated rounds and the automatic handicap are shown (%s)" % r[4:7])
app.scan_list.selection_set("mini_mini")
app.hc_val.set("0.3")
app.set_handicap()
app.native_val.set("native")
app.set_native()
r = app.scan_list.item("mini_mini")["values"]
# sorting by rating (requested by a user): click the column title; numbers highest first, again to reverse
open(os.path.join(tmp, "save", "adaptive_ai_mini2_mini2.aai"), "w").write("AAI3\nn elo 1400\nn elo_n 12\n")
open(os.path.join(tmp, "save", "adaptive_ai_mini3_mini3.aai"), "w").write("AAI3\nn elo 1550\nn elo_n 12\ntc st_x 80 0 1 1 0 0 0 0 0 0 - 0 4 0\n")
app.scan_refresh()
app.sort_roster("rating")
order = list(app.scan_list.get_children())
check(order == ["mini_mini", "mini3_mini3", "mini2_mini2", "broken_broken"], "clicking 'Rating' sorts the roster best first, unrated last (%s)" % order)
app.sort_roster("rating")
order = list(app.scan_list.get_children())
check(order[:3] == ["mini2_mini2", "mini3_mini3", "mini_mini"], "clicking it again reverses the order (%s)" % order)
app.scan_refresh()
check(list(app.scan_list.get_children())[:3] == ["mini2_mini2", "mini3_mini3", "mini_mini"], "the chosen order survives a refresh")
check(str(app.scan_list.item("mini3_mini3")["values"][8]) == "4" and str(app.scan_list.item("mini2_mini2")["values"][8]) == "-",
      "the Taught column counts the examples a player showed the character")
app.sort_roster("char")
check(list(app.scan_list.get_children())[0] == "broken_broken", "names sort A-Z")
check("+0.30 (set)" in str(r[6]) and str(r[7]) == "native" and app.dirty, "a fixed handicap and own-AI mode can be set for the selected character")
check(app.overrides["char"]["mini_mini"] == {"Balance.handicap": "0.30", "NativeAI.mode": "native"}, "they are per-character overrides")
app.estimate_priors()
check(len(app.priors) == 3 and all(abs(v) < 1e-9 for v in app.priors.values()), "scan estimates are computed across the scanned roster (identical characters: 0) %s" % app.priors)
app.save()
ov = aai_cfg.load_overrides(cfgp)
check(ov["char"]["mini_mini"]["Balance.handicap"] == "0.30" and ov["char"]["mini_mini"]["NativeAI.mode"] == "native", "and saved")
app.scan_list.selection_set("mini_mini")
app.forget_rating()
check("elo" not in open(os.path.join(tmp, "save", "adaptive_ai_mini_mini.aai")).read(), "'Forget rating' removes only the rating lines")
os.remove(os.path.join(tmp, "save", "adaptive_ai_mini_mini.scan"))
app.scan_refresh()
check(app.scan_list.item("mini_mini")["values"][1] == "not scanned", "list updates when a scan file disappears")
# simulate: pairs from the roster selection
app.scan_list.selection_set(("mini_mini", "mini2_mini2", "mini3_mini3"))
app.pairs_from_roster()
check(app.sim["pairs"].get() == "mini:mini2,mini:mini3,mini2:mini3", "Simulate can take everyone-vs-everyone pairs from the roster (%s)" % app.sim["pairs"].get())
cmd = app.simulate_cmd(False)
check(cmd[3] == ik and "--pairs" in cmd and "--tune" in cmd, "the simulation uses the Home folder")

# the exact layout from an old crash report: two different characters whose names flatten to the same text
ik2 = os.path.join(tmp, "ik2")
for d in ("Alternative Tiga IG", "alternative_tiga_ig"):
    os.makedirs(os.path.join(ik2, "chars", d))
    shutil.copytree(os.path.join(ROOT, "tests", "fixtures", "minichar"), os.path.join(ik2, "chars", d), dirs_exist_ok=True)
    os.rename(os.path.join(ik2, "chars", d, "mini.def"), os.path.join(ik2, "chars", d, d + ".def"))
app.ik.set(ik2)
app.use_folder(ik2)
ids = list(app.scan_list.get_children())
check(len(ids) == 2 and len(set(ids)) == 2 and all(app.scan_defs[i] for i in ids), "two look-alike characters both appear in the list: %s" % ids)
app.scan_start(False)
pump(lambda: not app.scan_busy)
files = [f for f in os.listdir(os.path.join(tmp, "save")) if f.endswith(".scan") and "tiga" in f]
check(len(files) == 2, "each gets its own scan file, none overwrites the other (%s)" % files)

# ---- Learned data
tab("Learned data")
items = list(app.prof_list.get(0, "end"))
check(any("Ryu" in i and "ryu_ryu" in i for i in items) and any("ken_x" in i for i in items), "learned data lists name+key, including profiles with no report (%s)" % items)
app.prof_list.selection_clear(0, "end")
app.prof_list.selection_set(items.index([i for i in items if "ryu_ryu" in i][0]))
app.show_profile()
shot("5_learned")
app.strip_profile(("cr", "cp"), "combo routes")
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check("cr " not in txt and "cp " not in txt and "q 1 311" in txt and "oq foe" in txt, "'Clear combo routes' removes only the combo lines")
app.strip_profile(("o", "oq", "om", "or", "ow", "ox"), "opponent knowledge")
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check("oq foe" not in txt and "\no foe" not in txt and "ox foe" not in txt and "q 1 311" in txt and "n elo 1620" in txt, "'Forget opponents' removes only opponent lines")
teach_file = os.path.join(tmp, "ryu.teach")
app.export_teaching(teach_file)
check(open(teach_file).read().count("\ntc ") == 2, "'Export teaching' writes the taught examples to a file to share")
app.strip_profile(("tc",), "everything you taught it")
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check("tc " not in txt and "q 1 311" in txt, "'Forget teaching' removes only the taught examples")
app.import_teaching(teach_file)
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check(txt.count("tc ") == 2 and "q 1 311" in txt, "'Import teaching' adds them back (or to another character)")

# ---- Logs
tab("Logs")
app.refresh_status()
check("slot 1 p1 Ryu" in app.log_text.get("1.0", "end"), "the Logs tab shows the status file")
app.log_choice.set("Faults")
app.refresh_status()
check("nothing yet" in app.log_text.get("1.0", "end") and "Errors" in app.log_help.get(), "missing logs are handled and each log is explained")
shot("6_logs")
app.reset_profile(all_=True)
check([f for f in os.listdir(os.path.join(tmp, "save")) if f.startswith("adaptive_ai_ryu") or f.startswith("adaptive_ai_ken")] == [], "reset ALL removes profiles (.aai and .txt)")

# ---- install from the Home tab, then the GUI edits that folder's config
ik3 = os.path.join(tmp, "ik3")
os.makedirs(os.path.join(ik3, "save"))
os.makedirs(os.path.join(ik3, "external"))
open(os.path.join(ik3, "save", "config.ini"), "w").write("[Common]\nStates = data/functions.zss\n")
tab("Home")
app.ik.set(ik3)
app.run_install(False)
check(os.path.isfile(os.path.join(ik3, "external", "mods", "adaptive_ai.lua")) and "adaptive_ai.zss" in open(os.path.join(ik3, "save", "config.ini")).read(),
      "Install / update from the Home tab installs into the chosen folder")
check(os.path.abspath(app.cfg_path) == os.path.abspath(os.path.join(ik3, "adaptive_ai.cfg")), "afterwards the GUI edits that folder's adaptive_ai.cfg")
check("Installed: yes" in app.home_info.get(), "the Home tab reports the install (%s)" % app.home_info.get().splitlines()[0][:60])
# ---- Check compatibility: another mod's version check written for the other kind of build is rewritten on Yes
check("Compatibility with this build" in app.home_info.get(), "the Home tab has a compatibility line")
os.makedirs(os.path.join(ik3, "data", "VPFG"), exist_ok=True)
open(os.path.join(ik3, "data", "common1.cns.zss"), "w").write("if mugenVersion(major) = 0 {}\n")
open(os.path.join(ik3, "data", "VPFG", "a.zss"), "w").write("if mugenVersion < 1.0 {}\n")
ini3 = os.path.join(ik3, "save", "config.ini")
t3 = open(ini3).read()
open(ini3, "w").write(t3.replace("data/functions.zss", "data/functions.zss, data/VPFG/a.zss"))
app.refresh_home()
check("PROBLEM" not in app.home_info.get() and "1 problem" in app.home_info.get(), "... which names the problem (%s)" %
      [l for l in app.home_info.get().splitlines() if "Compat" in l][0][:90])
app.run_compat()
check("mugenVersion(major) < 1" in open(os.path.join(ik3, "data", "VPFG", "a.zss")).read() and
      os.path.isfile(os.path.join(ik3, "data", "VPFG", "a.zss.aai-bak")), "Check compatibility rewrites it (backup kept)")
check("no problems" in app.home_info.get(), "... and the Home tab line clears")
# ---- updates from GitHub (fake): the start-up check reports, Update now installs, the switch is remembered
app.update_auto_check()            # what the GUI does 1.5 s after it starts on an Ikemen GO folder
pump(lambda: "9.99" in app.update_msg.get() and not app.update_busy, 10)
check("Update available" in app.update_msg.get() or "GitHub has 9.99" in app.update_msg.get(),
      "the start-up check reports the newest version on GitHub (%s)" % app.update_msg.get()[:70])
app.update_start(True)
pump(lambda: not app.update_busy, 60)
check(g.aai_update.read_state(ik3).get("sha") == "f" * 40 and "Updated" in app.update_msg.get(),
      "Update now installs the newest commit (%s)" % app.update_msg.get()[:60])
app.update_start(False)
pump(lambda: not app.update_busy, 10)
check("Up to date" in app.update_msg.get(), "Check for updates then says up to date")
app.update_auto.set(False)
app.update_auto_changed()
check(g.aai_update.read_state(ik3).get("auto_check") is False, "the start-up check switch is remembered")
GH.fail = "could not reach GitHub (offline)"
app.update_start(False)
pump(lambda: not app.update_busy, 10)
check("could not reach" in app.update_msg.get(), "no internet gives a readable message, the GUI keeps working")
GH.fail = None
# ---- small windows (v3.19.2): Home scrolls, the wheel scrolls the area under the pointer, Save / Reload stay
home_canvas = next((c for c in app.wheel_canvases if not getattr(c, "destroyed", False)
                    and any(getattr(ch, "children_", None) is not None for ch in c.children_)), None)
check(len([c for c in app.wheel_canvases if not getattr(c, "destroyed", False)]) >= 1, "the Home tab sits in a scrollable area")
scrolled = []
target = None
for c in app.wheel_canvases:
    if getattr(c, "destroyed", False):
        continue
    c.yview_scroll = (lambda cc: (lambda n, u: scrolled.append((cc, n))))(c)
    target = c
inner = target.children_[0] if target.children_ else target
app.winfo_containing = lambda x, y: inner


class _Ev:
    x_root = y_root = 0
    delta = -120
    num = None


app.on_wheel(_Ev())
check(scrolled and scrolled[-1] == (target, 1), "the mouse wheel scrolls the area under the pointer (%s)" % scrolled[-1:])
_Ev.delta, _Ev.num = 0, 4
app.on_wheel(_Ev())
check(scrolled[-1] == (target, -1), "Linux wheel buttons (4 / 5) work too")
app.winfo_containing = lambda x, y: None
n0 = len(scrolled)
app.on_wheel(_Ev())
check(len(scrolled) == n0, "outside any scrollable area the wheel does nothing")
src = open(os.path.join(ROOT, "tools", "adaptive_ai_gui.py"), encoding="utf-8").read()
check(src.index('bar.pack(side="bottom"') < src.index("self.nb.pack("), "the Save / Reload bar is packed before the tabs, at the bottom")

# ---- simple view (v3.20.1)
names = [app.nb.tab(t, "text") for t in app.nb.tabs()]
check(names and names[0] == "Simple", "the Simple tab comes first (%s)" % names[:3])
app.set_view("simple")
check(app.view_now == "simple" and open(app.view_file()).read().strip() == "simple" and not app.simple_switch.get(),
      "Simple view is remembered and unticks 'Show all tabs'")
app.vars[("General", "skill")].set("champion")
check(app.vars[("General", "skill")].get() == "champion" and app.dirty, "a choice in the Simple tab is the same setting as in Settings")
app.set_view("full")
check(app.view_now == "full" and app.simple_switch.get(), "and back to the full view")
src = open(os.path.join(ROOT, "Start Adaptive AI.bat"), encoding="utf-8").read()
check("pyw -3" in src and "python.org/downloads" in src and "\r\n" in open(os.path.join(ROOT, "Start Adaptive AI.bat"), newline="").read(),
      "a double-click launcher for Windows comes with it (opens python.org if Python is missing)")

# closing with unsaved changes offers to save
app.vars[("Balance", "strength")].set(0.5)
app.on_close()
check(aai_cfg.load_settings(app.cfg_path) and {(s.section, s.key): s.value for s in aai_cfg.load_settings(app.cfg_path)}[("Balance", "strength")] == "0.5",
      "closing with unsaved changes saves them when you answer Yes")
print("%d / %d" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
