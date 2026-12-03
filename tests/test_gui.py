"""Headless GUI test (run via: xvfb-run -a python tests/test_gui.py). Drives the real Tk widgets."""
import os, shutil, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, "save"))
for f in ("adaptive_ai.cfg", "adaptive_ai.default.cfg"):
    shutil.copy(os.path.join(ROOT, f), tmp)
open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.txt"), "w").write("Adaptive AI profile: Ryu [ryu_ryu]\nmatches=3\n")
open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai"), "w").write("AAI3\nn matches 3\nq 1 311 st_a 0.5 4\ncr 2 3 0.2 st_a%3est_b\ncp st_a st_b 0.4 3 0.1\no foe 1 1 1\noq foe 311 st_a 0.2 2\n")
open(os.path.join(tmp, "save", "adaptive_ai_ken_x.aai"), "w").write("AAI3\n")
open(os.path.join(tmp, "save", "adaptive_ai_status.txt"), "w").write("Adaptive AI status\nslot 1 p1 Ryu key=ryu_ryu\n")
os.environ["AAI_BASE"] = tmp
sys.path.insert(0, os.path.join(ROOT, "tools"))
import adaptive_ai_gui as g
import aai_cfg
OUT = os.environ.get("SHOTS")

app = g.App(); app.update()
ok = []
def check(c, m): print(("PASS  " if c else "FAIL  ") + m); ok.append(bool(c))
def shot(name):
    app.update_idletasks(); app.update()
    if OUT:
        from PIL import ImageGrab
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"], bbox=(0, 0, 980, 680)).save(os.path.join(OUT, name + ".png"))
tabs = [app.nb.tab(t, "text") for t in app.nb.tabs()]
sub = [app.set_nb.tab(t, "text") for t in app.set_nb.tabs()]
print("tabs:", tabs, "| settings:", sub)
check(all(t in tabs for t in ("Settings", "Players P1/P2", "Presets", "Hints", "Characters", "Character scan", "Movelist check", "Learned data", "Status & logs", "Install / Train", "Simulate")) and all(x in sub for x in ("General", "Behavior", "Director", "Combos", "Storage", "Scan", "Movelist", "AntiSpam", "Guard", "NativeAI", "Stalemate")), "all expected tabs exist (%d top-level)" % len(tabs))
check(set(["novice", "adept", "brawler", "champion", "master"]) <= set(app.pick_boxes["skill"][0]["values"]), "General -> skill offers novice/adept/brawler/champion/master")
check("Speech" not in sub and "speech" not in open(os.path.join(tmp, "adaptive_ai.cfg")).read().lower(), "no Speech tab or setting any more")
check(set(["classic", "aggressive", "dynamic", "defensive"]) <= set(app.pick_boxes["behavior"][0]["values"]), "General -> behavior offers classic/aggressive/dynamic/defensive")
app.nb.select(0); app.set_nb.select(0); shot("1_general")
app.vars[("General", "skill")].set("adept")
app.vars[("General", "behavior")].set("dynamic")
app.players_tab.data["p1"]["skill"] = "master"
app.players_tab.data["p1"]["behavior"] = "aggressive"
app.players_tab.data["p1"]["blacklist"] = "qcb_z"
app.players_tab.data["p2"]["skill"] = "novice"
app.players_tab.data["p2"]["Timing.reaction_frames"] = "12"
app.chars_tab.data["kfm"] = {"Positioning.aggression": "0.8", "blacklist": "qcb_z"}
app.hints_tab.data["kfm"] = {"var.12": "weight=0.5 cap=3"}
app.skill_tab.data["legend"] = {"Difficulty.fixed_skill": "1.0"}
app.vars[("AntiSpam", "max_consecutive")].set(3)
app.vars[("Director", "preferred")].set("p1")
app.vars[("Movelist", "mode")].set("strict")
app.save()
st = {(s.section, s.key): s.value for s in aai_cfg.load_settings(os.path.join(tmp, "adaptive_ai.cfg"))}
ov = aai_cfg.load_overrides(os.path.join(tmp, "adaptive_ai.cfg"))
check(st[("General", "skill")] == "adept" and st[("General", "behavior")] == "dynamic" and st[("AntiSpam", "max_consecutive")] == "3", "settings saved to file")
check(st[("Director", "preferred")] == "p1" and st[("Movelist", "mode")] == "strict", "director and movelist settings saved")
check(ov["side"]["p1"]["skill"] == "master" and ov["side"]["p1"]["behavior"] == "aggressive" and ov["side"]["p2"]["skill"] == "novice" and ov["side"]["p2"]["Timing.reaction_frames"] == "12", "P1 and P2 configured separately (skill, behavior, overrides) and saved")
check(ov["side"]["p1"]["blacklist"] == "qcb_z", "per-side never-use list saved")
check(ov["char"]["kfm"]["blacklist"] == "qcb_z" and ov["hints"]["kfm"]["var.12"] == "weight=0.5 cap=3" and "master" in ov["skill"] and "legend" in ov["skill"], "characters, hints and skill presets preserved")
app.load(); app.update()
check(app.players_tab.data["p1"]["skill"] == "master" and "legend" in app.skill_tab.data, "reload shows the saved per-player settings and custom preset")
check("legend" in app.pick_boxes["skill"][0]["values"], "a new preset appears in the skill picker")
for t in app.nb.tabs():
    txt = app.nb.tab(t, "text")
    if txt == "Players P1/P2": app.nb.select(t); app.players_tab.names.selection_clear(0, "end"); app.players_tab.names.selection_set(0); app.players_tab.show(); shot("2_players")
    if txt == "Presets": app.nb.select(t); app.skill_tab.names.selection_set(0); app.skill_tab.show(); shot("3_presets")
# character scan tab
import shutil, time
ik = os.path.join(tmp, "ik")
os.makedirs(os.path.join(ik, "chars"))
shutil.copytree(os.path.join(ROOT, "tests", "fixtures", "minichar"), os.path.join(ik, "chars", "mini"))
os.makedirs(os.path.join(ik, "chars", "broken"))
open(os.path.join(ik, "chars", "broken", "broken.def"), "w").write("[Files]\ncmd = nope.cmd\n")
for t in app.nb.tabs():
    if app.nb.tab(t, "text") == "Character scan": app.nb.select(t)
app.scan_root.set(ik); app.scan_refresh(); app.update()
rows = {k: app.scan_list.item(k)["values"] for k in app.scan_list.get_children()}
check(set(rows) == {"mini_mini", "broken_broken"} and rows["mini_mini"][1] == "not scanned", "scan tab lists the characters it finds, none scanned yet")
shot("7_scan_before")
app.scan_start(False)
for _ in range(80):
    app.update(); time.sleep(0.1)
    if not app.scan_busy: break
check(not app.scan_busy and os.path.exists(os.path.join(tmp, "save", "adaptive_ai_mini_mini.scan")), "'Scan all' runs in the background and writes <key>.scan")
rows = {k: app.scan_list.item(k)["values"][1] for k in app.scan_list.get_children()}
check("attack" in rows["mini_mini"], "the list shows what was found (%s)" % rows["mini_mini"])
app.scan_list.selection_set("mini_mini"); app.update(); app.scan_show()
mv = [app.scan_moves.item(i)["values"] for i in app.scan_moves.get_children()]
check(len(mv) == 10 and any(str(m[1]) == "super" and str(m[4]) == "1000" for m in mv), "selecting a character shows its 10 moves, including the 1000-power super")
shot("8_scan_after")
os.remove(os.path.join(tmp, "save", "adaptive_ai_mini_mini.scan"))
app.scan_refresh()
check(app.scan_list.item("mini_mini")["values"][1] == "not scanned", "list updates when a scan file disappears")

# the exact layout from the crash report: two different characters whose names flatten to the same text
ik2 = os.path.join(tmp, "ik2")
for d in ("Alternative Tiga IG", "alternative_tiga_ig"):
    os.makedirs(os.path.join(ik2, "chars", d))
    shutil.copytree(os.path.join(ROOT, "tests", "fixtures", "minichar"), os.path.join(ik2, "chars", d), dirs_exist_ok=True)
    os.rename(os.path.join(ik2, "chars", d, "mini.def"), os.path.join(ik2, "chars", d, d + ".def"))
app.scan_root.set(ik2); app.scan_refresh(); app.update()
ids = list(app.scan_list.get_children())
check(len(ids) == 2 and len(set(ids)) == 2 and all(app.scan_defs[i] for i in ids), "two look-alike characters both appear in the list (no duplicate-id crash): %s" % ids)
app.scan_start(False)
for _ in range(80):
    app.update(); time.sleep(0.1)
    if not app.scan_busy: break
files = [f for f in os.listdir(os.path.join(tmp, "save")) if f.endswith(".scan") and "tiga" in f]
check(len(files) == 2, "each gets its own scan file, none overwrites the other (%s)" % files)
# the tab must also open when the folder is already populated at start-up (prefix is needed before the data tab exists)
os.environ["AAI_BASE"] = ik2
import importlib
shutil.copy(os.path.join(tmp, "adaptive_ai.cfg"), ik2); shutil.copy(os.path.join(tmp, "adaptive_ai.default.cfg"), ik2)
g2 = importlib.reload(g)
app2 = g2.App(); app2.update()
check(len(app2.scan_list.get_children()) == 2, "the GUI starts cleanly in a folder that already contains characters")
app2.destroy()
os.environ["AAI_BASE"] = tmp
importlib.reload(g)
# movelist checker
open(os.path.join(tmp, "ml.dat"), "w").write(open(os.path.join(__import__("tempfile").gettempdir(), "ml_sample.txt")).read())
app.ml_path.set(os.path.join(tmp, "ml.dat")); app.check_movelist()
rows = [app.ml_tree.item(i)["values"] for i in app.ml_tree.get_children()]
check(len(rows) == 14 and any("unusable" in str(r[1]) for r in rows), "movelist checker lists 13 usable + 1 unusable move")
for t in app.nb.tabs():
    if app.nb.tab(t, "text") == "Movelist check": app.nb.select(t); shot("4_movelist")
# learned data tab
for t in app.nb.tabs():
    if app.nb.tab(t, "text") == "Learned data": app.nb.select(t)
app.update()
items = list(app.prof_list.get(0, "end"))
check(any("Ryu" in i and "ryu_ryu" in i for i in items) and any("ken_x" in i for i in items), "learned data lists name+key, including profiles with no report (%s)" % items)
import tkinter.messagebox as mb
mb.askyesno = lambda *a, **k: True
mb.showinfo = lambda *a, **k: None
app.prof_list.selection_clear(0, "end"); app.prof_list.selection_set(items.index([i for i in items if "ryu_ryu" in i][0])); app.show_profile(); shot("5_learned")
app.strip_profile(("cr", "cp"), "combo routes")
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check("cr " not in txt and "cp " not in txt and "q 1 311" in txt and "oq foe" in txt, "'Clear combo routes' removes only the combo lines")
app.strip_profile(("o", "oq", "om", "or", "ow"), "opponent knowledge")
txt = open(os.path.join(tmp, "save", "adaptive_ai_ryu_ryu.aai")).read()
check("oq foe" not in txt and "\no foe" not in txt and "q 1 311" in txt, "'Forget opponents' removes only opponent lines")
# status tab
for t in app.nb.tabs():
    if app.nb.tab(t, "text") == "Status & logs": app.nb.select(t)
app.update(); app.refresh_status()
check("slot 1 p1 Ryu" in app.log_text.get("1.0", "end"), "status tab shows the status file")
app.log_choice.set("Faults"); app.refresh_status()
check("nothing yet" in app.log_text.get("1.0", "end"), "faults tab handles a missing log")
shot("6_status")
app.reset_profile(all_=True)
check([f for f in os.listdir(os.path.join(tmp, "save")) if f.startswith("adaptive_ai_ryu") or f.startswith("adaptive_ai_ken")] == [], "reset ALL removes profiles (.aai and .txt)")
print("%d / %d" % (sum(ok), len(ok))); sys.exit(0 if all(ok) else 1)
