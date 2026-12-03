#!/usr/bin/env python3
"""Adaptive AI control panel (Tkinter, no extra packages).

Run:  python tools/adaptive_ai_gui.py [path/to/ikemen_folder]
Setting tabs are generated from the annotated adaptive_ai.cfg, so new settings appear automatically.
"""
import glob
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aai_cfg  # noqa: E402
import aai_movelist  # noqa: E402
import aai_scan  # noqa: E402
import threading  # noqa: E402

BASE = os.path.abspath(os.environ.get("AAI_BASE") or (sys.argv[1] if len(sys.argv) > 1 else aai_cfg.ROOT))
CFG = os.path.join(BASE, "adaptive_ai.cfg")
EXTRA_KEYS = ["blacklist", "whitelist", "force_super"]


class OverrideEditor(ttk.Frame):
    """Edits one kind of special section: [char:x], [side:p1|p2] or [profile:x]."""

    def __init__(self, parent, app, kind, help_text, fixed=None, extra_keys=()):
        super().__init__(parent)
        self.app, self.kind, self.fixed = app, kind, fixed
        ttk.Label(self, text=help_text, wraplength=800, justify="left").pack(anchor="w", padx=8, pady=6)
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=8)
        self.names = tk.Listbox(left, height=16, exportselection=False, width=22)
        self.names.pack()
        self.names.bind("<<ListboxSelect>>", lambda e: self.show())
        if not fixed:
            self.new = tk.StringVar()
            ttk.Entry(left, textvariable=self.new, width=22).pack(pady=4)
            ttk.Button(left, text="Add", command=self.add).pack()
            ttk.Button(left, text="Remove", command=self.remove).pack(pady=2)
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=8)
        self.tree = ttk.Treeview(right, columns=("key", "value"), show="headings", height=14)
        self.tree.heading("key", text="Setting")
        self.tree.heading("value", text="Value")
        self.tree.pack(fill="both", expand=True)
        row = ttk.Frame(right)
        row.pack(fill="x", pady=6)
        self.key, self.val = tk.StringVar(), tk.StringVar()
        self.keys = list(extra_keys) + sorted("%s.%s" % (s.section, s.key) for s in app.settings if s.section != "Macros")
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        ttk.Combobox(row, values=self.keys, textvariable=self.key).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ttk.Entry(row, textvariable=self.val).grid(row=0, column=1, sticky="ew", padx=(0, 4))
        ttk.Button(row, text="Set", width=6, command=self.set).grid(row=0, column=2, padx=2)
        ttk.Button(row, text="Delete", width=8, command=self.delete).grid(row=0, column=3, padx=2)
        self.refresh()

    @property
    def data(self):
        return self.app.overrides[self.kind]

    def refresh(self):
        if self.fixed:
            for n in self.fixed:
                self.data.setdefault(n, {})
        self.names.delete(0, "end")
        for n in (self.fixed or sorted(self.data)):
            self.names.insert("end", n)
        if self.fixed and not self.names.curselection():
            self.names.selection_set(0)
        self.show()

    def current(self):
        sel = self.names.curselection()
        return self.names.get(sel[0]) if sel else None

    def show(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        c = self.current()
        if c:
            for k, v in self.data.get(c, {}).items():
                self.tree.insert("", "end", values=(k, v))

    def add(self):
        n = self.new.get().strip().lower()
        if n:
            self.data.setdefault(n, {})
            self.refresh()
            self.app.profiles_changed()

    def remove(self):
        c = self.current()
        if c:
            self.data.pop(c, None)
            self.refresh()
            self.app.profiles_changed()

    def set(self):
        c = self.current()
        if c and self.key.get().strip():
            self.data[c][self.key.get().strip()] = self.val.get().strip()
            self.show()

    def delete(self):
        c, sel = self.current(), self.tree.selection()
        if c and sel:
            self.data[c].pop(str(self.tree.item(sel[0])["values"][0]), None)
            self.show()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Adaptive AI for MUGEN / Ikemen GO")
        self.geometry("980x680")
        self.vars, self.settings = {}, []
        self.overrides = {"char": {}, "side": {}, "profile": {}}
        self.pick_boxes = {"skill": [], "behavior": [], "profile": []}
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab)
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=6, pady=(0, 6))
        self.status = tk.StringVar(value="Config: " + CFG)
        ttk.Label(bar, textvariable=self.status).pack(side="left")
        ttk.Button(bar, text="Save", command=self.save).pack(side="right")
        ttk.Button(bar, text="Reload", command=self.load).pack(side="right", padx=4)
        ttk.Button(bar, text="Reset settings tab to defaults", command=self.reset_section).pack(side="right")
        self.load()

    # ------------------------------------------------------------ build / load
    def load(self):
        if not os.path.isfile(CFG):
            messagebox.showerror("Missing file", "adaptive_ai.cfg not found in\n" + BASE)
            return
        for t in self.nb.tabs():
            self.nb.forget(t)
        self.vars.clear()
        self.pick_boxes = {"skill": [], "behavior": [], "profile": []}
        self.settings = aai_cfg.load_settings(CFG)
        self.prefix = next((s.value for s in self.settings if s.key == "data_prefix"), "save/adaptive_ai_")   # the scan tab needs it before the data tab is built
        self.overrides = aai_cfg.load_overrides(CFG)
        sections = []
        for s in self.settings:
            if s.section not in sections:
                sections.append(s.section)
        self.set_nb = ttk.Notebook(self.nb)
        self.nb.add(self.set_nb, text="Settings")
        for sec in sections:
            self.build_tab(sec, [s for s in self.settings if s.section == sec])
        self.players_tab = OverrideEditor(
            self.nb, self, "side",
            "Configure Player 1 and Player 2 separately: give each side its own skill, behavior or custom bundle, and/or override any "
            "single setting. P1 side = slots 1,3,5,7 (all team members), P2 side = slots 2,4,6,8. 'blacklist' lists moves this side never "
            "uses. Overrides here beat the presets; per-character overrides beat these.", fixed=["p1", "p2"],
            extra_keys=["skill", "behavior", "profile", "blacklist", "whitelist", "force_super"])
        self.nb.add(self.players_tab, text="Players P1/P2")
        presets = ttk.Notebook(self.nb)
        self.nb.add(presets, text="Presets")
        self.skill_tab = OverrideEditor(presets, self, "skill",
            "Skill presets: decision quality, reaction and defence. Pick one in Settings -> General -> skill or per player. "
            "A preset lists only the settings it changes.")
        self.behavior_tab = OverrideEditor(presets, self, "behavior",
            "Behavior presets: play style (aggressive, defensive, dynamic...). Independent of skill.")
        self.profile_tab = OverrideEditor(presets, self, "profile",
            "Your own setting bundles (apply with General -> profile or per player). Type a name and press Add.")
        presets.add(self.skill_tab, text="Skill")
        presets.add(self.behavior_tab, text="Behavior")
        presets.add(self.profile_tab, text="Custom bundles")
        self.hints_tab = OverrideEditor(
            self.nb, self, "hints",
            "Resource hints: tell the AI what a character's own variables are worth. Add a section named after the character "
            "(lowercase name or folder_file key, or * for all), then keys like  var.12  or  fvar.3  with values such as  "
            "weight=0.5 cap=3 curve=diminish threshold=3 bonus=0.4", extra_keys=["var.0", "fvar.0"])
        self.nb.add(self.hints_tab, text="Hints")
        self.chars_tab = OverrideEditor(
            self.nb, self, "char",
            "Per-character overrides. Name = the character's lowercase name as the game shows it, or its folder_file key "
            "(see the Learned data tab). Use * for every character. Extra keys: blacklist, whitelist, force_super "
            "(comma separated move ids).", extra_keys=EXTRA_KEYS)
        self.nb.add(self.chars_tab, text="Characters")
        self.build_scan_tab()
        self.build_movelist_tab()
        self.build_data_tab()
        self.build_status_tab()
        self.build_install_tab()
        self.build_simulate_tab()
        self.profiles_changed()
        self.status.set("Loaded " + CFG)

    def choices_for(self, kind):
        names = sorted(self.overrides.get(kind, {}))
        return (["default"] if kind in ("skill", "profile") else []) + names

    def profiles_changed(self):
        for kind, boxes in self.pick_boxes.items():
            for cb in boxes:
                cb["values"] = self.choices_for(kind)

    def build_tab(self, sec, items):
        outer = ttk.Frame(self.set_nb)
        self.set_nb.add(outer, text=sec)
        canvas = tk.Canvas(outer, highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        frame = ttk.Frame(canvas)
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=frame, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for r, st in enumerate(items):
            ttk.Label(frame, text=st.key.replace("_", " ").title(), width=26).grid(row=r, column=0, sticky="w", padx=6, pady=4)
            self.vars[(st.section, st.key)] = self.make_widget(frame, st, r)
            ttk.Label(frame, text=st.desc, foreground="#555", wraplength=380, justify="left").grid(row=r, column=2, sticky="w", padx=8)

    def make_widget(self, frame, st, row):
        k = st.kind
        if st.section == "General" and st.key in ("profile", "skill", "behavior"):
            var = tk.StringVar(value=st.value)
            cb = ttk.Combobox(frame, values=[st.value], textvariable=var, state="readonly", width=14)
            cb.grid(row=row, column=1, sticky="w")
            self.pick_boxes[st.key].append(cb)
            return var
        if k == "bool":
            var = tk.IntVar(value=int(float(st.value or 0)))
            ttk.Checkbutton(frame, variable=var).grid(row=row, column=1, sticky="w")
        elif k in ("int", "float"):
            var = tk.IntVar(value=int(float(st.value))) if k == "int" else tk.DoubleVar(value=float(st.value))
            box = ttk.Frame(frame)
            box.grid(row=row, column=1, sticky="w")
            res = 1 if k == "int" else max((st.hi - st.lo) / 100.0, 0.005)
            ttk.Scale(box, from_=st.lo, to=st.hi, variable=var, length=150,
                      command=lambda v, var=var, res=res, k=k: var.set(round(float(v) / res) * res if k == "float" else round(float(v)))).pack(side="left")
            ttk.Spinbox(box, from_=st.lo, to=st.hi, increment=res, textvariable=var, width=8).pack(side="left", padx=4)
        elif k == "choice":
            var = tk.StringVar(value=st.value)
            ttk.Combobox(frame, values=st.choices, textvariable=var, state="readonly", width=14).grid(row=row, column=1, sticky="w")
        else:
            var = tk.StringVar(value=st.value)
            ttk.Entry(frame, textvariable=var, width=28).grid(row=row, column=1, sticky="w")
        return var

    def value_of(self, st):
        v = self.vars[(st.section, st.key)].get()
        if st.kind in ("int", "bool"):
            return str(int(round(float(v))))
        if st.kind == "float":
            f = float(v)
            return "%.1f" % f if f == int(f) else ("%.4f" % f).rstrip("0").rstrip(".")
        return str(v)

    # ------------------------------------------------------------ character scan
    def build_scan_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Character scan")
        ttk.Label(f, text="Reads each character's own files (.cmd, .cns, .air) and saves its real moves, meter costs, reach, startup and cancel "
                          "routes, so the AI does not have to find them by trial and error. Nothing in the character is changed. "
                          "Scan once per character (again if you update it).", wraplength=930, justify="left").pack(anchor="w", padx=8, pady=6)
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8)
        self.scan_root = tk.StringVar(value=BASE)
        ttk.Label(top, text="Ikemen GO or chars folder:").pack(side="left")
        ttk.Entry(top, textvariable=self.scan_root, width=52).pack(side="left", padx=4)
        ttk.Button(top, text="Browse...", command=lambda: self.scan_root.set(filedialog.askdirectory() or self.scan_root.get())).pack(side="left")
        ttk.Button(top, text="Refresh list", command=self.scan_refresh).pack(side="left", padx=6)
        row = ttk.Frame(f)
        row.pack(fill="x", padx=8, pady=6)
        self.scan_only_new = tk.IntVar(value=1)
        ttk.Button(row, text="Scan all characters", command=lambda: self.scan_start(False)).pack(side="left")
        ttk.Button(row, text="Scan selected", command=lambda: self.scan_start(True)).pack(side="left", padx=6)
        ttk.Checkbutton(row, text="skip characters that already have a scan", variable=self.scan_only_new).pack(side="left", padx=8)
        self.scan_msg = tk.StringVar(value="")
        ttk.Label(row, textvariable=self.scan_msg).pack(side="left", padx=8)
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=8)
        self.scan_list = ttk.Treeview(body, columns=("char", "status"), show="headings", height=18)
        self.scan_list.heading("char", text="Character")
        self.scan_list.heading("status", text="Scan")
        self.scan_list.column("char", width=150)
        self.scan_list.column("status", width=150)
        self.scan_list.pack(side="left", fill="y")
        self.scan_list.bind("<<TreeviewSelect>>", lambda e: self.scan_show())
        cols = ("id", "cat", "state", "stance", "cost", "su", "reach", "dmg", "inputs")
        self.scan_moves = ttk.Treeview(body, columns=cols, show="headings", height=18)
        for c, w in zip(cols, (100, 55, 45, 50, 45, 55, 45, 55, 250)):
            self.scan_moves.heading(c, text={"su": "Startup", "dmg": "Damage"}.get(c, c.title()))
            self.scan_moves.column(c, width=w)
        self.scan_moves.pack(side="left", fill="both", expand=True, padx=6)
        self.scan_defs = {}
        self.scan_busy = False
        self.scan_refresh()

    def scan_out_dir(self):
        return os.path.join(BASE, os.path.dirname(self.prefix) or "save")

    def scan_file(self, key):
        return os.path.join(self.scan_out_dir(), os.path.basename(self.prefix) + key + ".scan")

    def scan_refresh(self):
        for i in self.scan_list.get_children():
            self.scan_list.delete(i)
        self.scan_defs = {}
        root = self.scan_root.get().strip()
        if not os.path.isdir(root) and not os.path.isfile(root):
            self.scan_msg.set("folder not found")
            return
        try:
            defs = aai_scan.find_defs(root)
        except OSError as e:
            self.scan_msg.set(str(e))
            return
        for d in defs:
            key = aai_scan.char_key(d)
            label = os.path.basename(os.path.dirname(d)) + "/" + os.path.basename(d)
            if key in self.scan_defs:        # same key as another character (practically impossible now): never overwrite its scan
                dup = "%s__duplicate%d" % (key, len(self.scan_defs) + 1)
                self.scan_defs[dup] = None
                self.scan_list.insert("", "end", iid=dup, values=(label, "SKIPPED: same key as " + os.path.basename(self.scan_defs[key])))
                continue
            self.scan_defs[key] = d
            self.scan_list.insert("", "end", iid=key, values=(label, "scanned" if os.path.exists(self.scan_file(key)) else "not scanned"))
        self.scan_msg.set("%d character(s), %d scanned" % (len(defs), sum(1 for k in self.scan_defs if os.path.exists(self.scan_file(k)))))

    def scan_run(self, defs, progress=None):
        """Scan the given .def files (synchronously). Returns {key: (ok, text)}."""
        out = {}
        for d in defs:
            key = aai_scan.char_key(d)
            try:
                sc = aai_scan.scan_character(d)
                aai_scan.write_scan(sc, self.scan_file(key))
                out[key] = (True, "%d attack(s), %d special/super" % (len(sc["moves"]), sum(1 for m in sc["moves"] if m["cat"] in ("special", "super"))))
            except Exception as e:  # one broken character never stops the batch
                out[key] = (False, "failed: %s" % e)
            if progress:
                progress(key, out[key])
        return out

    def scan_start(self, selected_only):
        if self.scan_busy:
            return
        keys = list(self.scan_list.selection()) if selected_only else list(self.scan_defs)
        if self.scan_only_new.get() and not selected_only:
            keys = [k for k in keys if not os.path.exists(self.scan_file(k))]
        defs = [self.scan_defs[k] for k in keys if self.scan_defs.get(k)]
        if not defs:
            self.scan_msg.set("nothing to scan")
            return
        self.scan_busy, results, done = True, {}, []
        def worker():
            self.scan_run(defs, progress=lambda k, r: results.__setitem__(k, r))
            done.append(1)
        threading.Thread(target=worker, daemon=True).start()
        def poll():
            for k, (ok, text) in list(results.items()):
                if self.scan_list.exists(k):
                    self.scan_list.item(k, values=(self.scan_list.item(k)["values"][0], text if ok else "FAILED"))
            self.scan_msg.set("scanning... %d / %d" % (len(results), len(defs)))
            if done:
                self.scan_busy = False
                self.scan_msg.set("done: %d scanned, %d failed" % (sum(1 for r in results.values() if r[0]), sum(1 for r in results.values() if not r[0])))
                self.scan_show()
            else:
                self.after(250, poll)
        self.after(250, poll)

    def scan_show(self):
        for i in self.scan_moves.get_children():
            self.scan_moves.delete(i)
        sel = self.scan_list.selection()
        if not sel or not self.scan_defs.get(sel[0]):
            return
        try:
            sc = aai_scan.scan_character(self.scan_defs[sel[0]])
        except Exception as e:
            self.scan_msg.set("could not read: %s" % e)
            return
        self.scan_msg.set(" | ".join(n for n in sc["notes"] if "AI" in n or "found" in n)[:160])
        for m in sc["moves"]:
            self.scan_moves.insert("", "end", values=(m["id"], m["cat"], m["state"], m["stance"], m["cost"], m.get("su", "?"), m.get("rf", "?"),
                                                      "%.1f%%" % (m["dmg"] * 100), aai_scan.describe(m) + ("  [cancel only]" if m.get("co") else "")))
        if not sc["moves"]:
            self.scan_moves.insert("", "end", values=("(none found)", "", "", "", "", "", "", "", "; ".join(sc["notes"])))

    # ------------------------------------------------------------ movelist checker
    def build_movelist_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Movelist check")
        ttk.Label(f, text="Check a character's movelist.dat: shows which moves the AI can extract from it and which it cannot use. "
                          "(In the game the AI reads the same text straight from the engine; set Movelist -> use_movelist and mode.)",
                  wraplength=820, justify="left").pack(anchor="w", padx=8, pady=6)
        row = ttk.Frame(f)
        row.pack(fill="x", padx=8)
        self.ml_path = tk.StringVar()
        ttk.Entry(row, textvariable=self.ml_path, width=70).pack(side="left")
        ttk.Button(row, text="Browse...", command=self.pick_movelist).pack(side="left", padx=4)
        ttk.Button(row, text="Check", command=self.check_movelist).pack(side="left")
        self.ml_summary = tk.StringVar()
        ttk.Label(f, textvariable=self.ml_summary).pack(anchor="w", padx=8, pady=4)
        self.ml_tree = ttk.Treeview(f, columns=("name", "cat", "air", "inputs"), show="headings", height=18)
        for c, w in (("name", 200), ("cat", 80), ("air", 50), ("inputs", 460)):
            self.ml_tree.heading(c, text=c.title())
            self.ml_tree.column(c, width=w)
        self.ml_tree.pack(fill="both", expand=True, padx=8, pady=4)

    def pick_movelist(self):
        p = filedialog.askopenfilename(title="movelist.dat", filetypes=[("Movelist", "*.dat *.txt"), ("All files", "*")])
        if p:
            self.ml_path.set(p)
            self.check_movelist()

    def check_movelist(self):
        p = self.ml_path.get().strip()
        if os.path.isdir(p):
            hits = glob.glob(os.path.join(p, "**", "movelist*.dat"), recursive=True)
            p = hits[0] if hits else p
        if not os.path.isfile(p):
            messagebox.showerror("Movelist", "File not found:\n" + p)
            return
        r = aai_movelist.parse(aai_movelist.read_movelist(p))
        for i in self.ml_tree.get_children():
            self.ml_tree.delete(i)
        for m in r["moves"]:
            self.ml_tree.insert("", "end", values=(m["name"], m["cat"], "air" if m["air"] else "",
                                                   ", ".join(aai_movelist.describe_step(b) for b, _ in m["steps"])))
        for n, why in r["unsupported"]:
            self.ml_tree.insert("", "end", values=(n, "unusable", "", "unsupported input: " + why))
        self.ml_summary.set("%s  -  %d lines, %d usable moves, %d unusable" % (os.path.basename(p), r["lines"], len(r["moves"]), len(r["unsupported"])))

    # ------------------------------------------------------------ learned data
    def build_data_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Learned data")
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=6)
        self.prefix = next((s.value for s in self.settings if s.key == "data_prefix"), "save/adaptive_ai_")
        ttk.Button(top, text="Refresh", command=self.refresh_profiles).pack(side="left")
        ttk.Button(top, text="Reset selected character", command=self.reset_profile).pack(side="left", padx=6)
        ttk.Button(top, text="Reset ALL learning", command=lambda: self.reset_profile(all_=True)).pack(side="left")
        top2 = ttk.Frame(f)
        top2.pack(fill="x", padx=8)
        ttk.Button(top2, text="Clear combo routes (selected)", command=lambda: self.strip_profile(("cr", "cp"), "combo routes")).pack(side="left")
        ttk.Button(top2, text="Forget opponents (selected)", command=lambda: self.strip_profile(("o", "oq", "om", "or", "ow"), "opponent knowledge")).pack(side="left", padx=6)
        ttk.Label(top2, text="(close the game first; the game reloads profiles at every new match)").pack(side="left", padx=8)
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=8)
        self.prof_list = tk.Listbox(body, width=34, exportselection=False)
        self.prof_list.pack(side="left", fill="y")
        self.prof_list.bind("<<ListboxSelect>>", lambda e: self.show_profile())
        self.prof_text = tk.Text(body, wrap="none", font=("Courier", 9))
        self.prof_text.pack(side="left", fill="both", expand=True, padx=6)
        self.prof_keys = []
        self.refresh_profiles()

    def profile_keys(self):
        pre = os.path.join(BASE, self.prefix)
        keys = set()
        for ext in (".txt", ".aai", ".dat"):
            for p in glob.glob(pre + "*" + ext):
                keys.add(os.path.basename(p)[len(os.path.basename(pre)):-4])
        keys -= {"status", "faults", "study"}   # log files share the prefix but are not profiles
        return sorted(keys)

    def display_of(self, key):
        t = os.path.join(BASE, self.prefix + key + ".txt")
        try:
            first = open(t, encoding="utf-8", errors="replace").readline()
            name = first.split(":", 1)[1].split("[")[0].strip()
            return "%s  (%s)" % (name, key) if name else key
        except (OSError, IndexError):
            return key

    def refresh_profiles(self):
        self.prof_list.delete(0, "end")
        self.prof_keys = self.profile_keys()
        for k in self.prof_keys:
            self.prof_list.insert("end", self.display_of(k))
        self.prof_text.delete("1.0", "end")

    def show_profile(self):
        sel = self.prof_list.curselection()
        if sel:
            t = os.path.join(BASE, self.prefix + self.prof_keys[sel[0]] + ".txt")
            self.prof_text.delete("1.0", "end")
            self.prof_text.insert("1.0", open(t, encoding="utf-8", errors="replace").read() if os.path.exists(t) else "(no report yet)")

    def reset_profile(self, all_=False):
        keys = list(self.prof_keys)
        if not all_:
            sel = self.prof_list.curselection()
            keys = [keys[sel[0]]] if sel else []
        if keys and messagebox.askyesno("Reset learning", "Delete learned data for %d character(s)?" % len(keys)):
            for k in keys:
                for ext in (".txt", ".aai", ".dat", ".aai.tmp", ".aai.bad", ".txt.tmp"):   # the .scan file is kept: it is not learned data
                    p = os.path.join(BASE, self.prefix + k + ext)
                    if os.path.exists(p):
                        os.remove(p)
            self.refresh_profiles()

    def strip_profile(self, tags, what):
        sel = self.prof_list.curselection()
        if not sel:
            return
        key = self.prof_keys[sel[0]]
        path = os.path.join(BASE, self.prefix + key + ".aai")
        if not os.path.exists(path):
            messagebox.showinfo("Learned data", "No .aai profile for this character yet.")
            return
        if not messagebox.askyesno("Learned data", "Remove %s from %s?" % (what, key)):
            return
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
        keep = [ln for ln in lines if ln.split(" ", 1)[0] not in tags]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(keep))
        self.status.set("Removed %d line(s) of %s from %s" % (len(lines) - len(keep), what, key))

    def on_tab(self, _e):
        try:
            t = self.nb.tab(self.nb.select(), "text")
            if t == "Learned data":
                self.refresh_profiles()
            elif t == "Status & logs":
                self.refresh_status()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ status & logs
    LOGS = (("Status", "status.txt"), ("Faults", "faults.log"), ("Round log", "rounds.csv"), ("Simulator", "simulate.log"), ("Study log", "study.log"))

    def build_status_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Status & logs")
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=6)
        self.log_choice = tk.StringVar(value="Status")
        for label, _ in self.LOGS:
            ttk.Radiobutton(top, text=label, value=label, variable=self.log_choice, command=self.refresh_status).pack(side="left", padx=4)
        ttk.Button(top, text="Refresh", command=self.refresh_status).pack(side="left", padx=10)
        ttk.Button(top, text="Clear this log", command=self.clear_log).pack(side="left")
        ttk.Label(f, text="Status shows every player slot, why it is or is not learning, and each profile's last save. "
                          "Faults lists errors and failed saves. Round log has one line per round (KO or time-out, length, "
                          "blocked attacks); Simulator holds the reports of the Simulate tab. The study log needs General -> study_log.",
                  wraplength=900, justify="left").pack(anchor="w", padx=8)
        self.log_text = tk.Text(f, wrap="none", font=("Courier", 9))
        self.log_text.pack(fill="both", expand=True, padx=8, pady=6)
        self.refresh_status()

    def log_path(self):
        fname = dict(self.LOGS)[self.log_choice.get()]
        pre = os.path.join(BASE, self.prefix)
        return os.path.join(os.path.dirname(pre), "adaptive_ai_" + fname)

    def refresh_status(self):
        p = self.log_path()
        self.log_text.delete("1.0", "end")
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                data = f.read()
            self.log_text.insert("1.0", data[-60000:])
        else:
            self.log_text.insert("1.0", "(nothing yet: %s)" % p)

    def clear_log(self):
        p = self.log_path()
        if os.path.exists(p) and messagebox.askyesno("Clear log", "Delete %s ?" % os.path.basename(p)):
            os.remove(p)
            self.refresh_status()

    # ------------------------------------------------------------ install
    def build_install_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Install / Train")
        self.ik = tk.StringVar(value=BASE if os.path.isdir(os.path.join(BASE, "external")) else "")
        r = ttk.Frame(f)
        r.pack(fill="x", padx=8, pady=10)
        ttk.Label(r, text="Ikemen GO folder:").pack(side="left")
        ttk.Entry(r, textvariable=self.ik, width=50).pack(side="left", padx=4)
        ttk.Button(r, text="Browse...", command=lambda: self.ik.set(filedialog.askdirectory() or self.ik.get())).pack(side="left")
        r2 = ttk.Frame(f)
        r2.pack(fill="x", padx=8)
        ttk.Button(r2, text="Install / update", command=lambda: self.run_install(False)).pack(side="left")
        ttk.Button(r2, text="Uninstall", command=lambda: self.run_install(True)).pack(side="left", padx=6)
        ttk.Separator(f).pack(fill="x", pady=12, padx=8)
        ttk.Label(f, text="Self-play training (CPU vs CPU, profiles keep learning between launches)", font=("", 10, "bold")).pack(anchor="w", padx=8)
        g = ttk.Frame(f)
        g.pack(fill="x", padx=8, pady=6)
        self.t = {k: tk.StringVar(value=v) for k, v in dict(exe="", p1="kfm", p2="kfm", stage="stages/kfm.def", n="20", ai="8").items()}
        for i, (k, lab) in enumerate([("exe", "Ikemen GO executable"), ("p1", "Player 1"), ("p2", "Player 2"),
                                      ("stage", "Stage"), ("n", "Matches"), ("ai", "AI level")]):
            ttk.Label(g, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(g, textvariable=self.t[k], width=48).grid(row=i, column=1, padx=6)
        ttk.Button(f, text="Start training", command=self.start_training).pack(anchor="w", padx=8, pady=6)
        ttk.Label(f, text="Tip: watch mode -> Random Test trains many characters at once (set General -> frozen_modes empty).").pack(anchor="w", padx=8)

    def run_install(self, remove):
        import install
        try:
            (install.uninstall if remove else install.install)(self.ik.get())
            messagebox.showinfo("Done", "Finished. See the console output for details.")
        except SystemExit as e:
            messagebox.showerror("Install", str(e))

    def start_training(self):
        import subprocess
        t = {k: v.get() for k, v in self.t.items()}
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "train.py"), "--exe", t["exe"], "--p1", t["p1"],
               "--p2", t["p2"], "--stage", t["stage"], "-n", t["n"], "--ai", t["ai"]]
        subprocess.Popen(cmd)
        self.status.set("Training started in the background (close the Ikemen window to stop a match)")

    # ------------------------------------------------------------ simulate
    def build_simulate_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Simulate")
        ttk.Label(f, text="Run batches of real CPU-vs-CPU matches in Ikemen GO and see how rounds end (KO or time-out) per character. "
                          "With 'Tune' the characters whose rounds keep running out the clock get per-character settings; with "
                          "'Apply' they are written to adaptive_ai.cfg ([char:<key>] sections, backup adaptive_ai.cfg.sim.bak) and the "
                          "batch repeats up to 'Cycles' times. Uses the Ikemen GO folder from the Install / Train tab.",
                  wraplength=900, justify="left").pack(anchor="w", padx=8, pady=6)
        g = ttk.Frame(f)
        g.pack(fill="x", padx=8)
        self.sim = {k: tk.StringVar(value=v) for k, v in dict(pairs="kfm:kfm", random="0", matches="3", rounds="3", time="0", ai="8",
                                                               stage="", cycles="3", target="0.2", exe="").items()}
        rows = [("pairs", "Pairs (p1:p2, comma separated)"), ("random", "Extra random pairs"), ("matches", "Matches per pair"),
                ("rounds", "Rounds per match"), ("time", "Round time in s (0 = your setting)"), ("ai", "AI level"),
                ("stage", "Stage (empty = any)"), ("cycles", "Cycles (with Apply)"), ("target", "Acceptable time-out share"),
                ("exe", "Executable (empty = find it)")]
        for i, (k, lab) in enumerate(rows):
            ttk.Label(g, text=lab).grid(row=i // 2, column=(i % 2) * 2, sticky="w", pady=2, padx=(0, 4))
            ttk.Entry(g, textvariable=self.sim[k], width=28).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=(0, 16), sticky="w")
        o = ttk.Frame(f)
        o.pack(fill="x", padx=8, pady=4)
        self.sim_flags = {k: tk.IntVar(value=v) for k, v in dict(fast=0, tune=1, apply=0, nosound=1).items()}
        for k, lab in (("fast", "Fast (-speedtest)"), ("nosound", "No sound"), ("tune", "Tune"), ("apply", "Apply to config")):
            ttk.Checkbutton(o, text=lab, variable=self.sim_flags[k]).pack(side="left", padx=(0, 12))
        b = ttk.Frame(f)
        b.pack(fill="x", padx=8, pady=4)
        self.sim_btn = ttk.Button(b, text="Run simulation", command=lambda: self.run_simulate(False))
        self.sim_btn.pack(side="left")
        ttk.Button(b, text="Summarise round log", command=lambda: self.run_simulate(True)).pack(side="left", padx=6)
        ttk.Button(b, text="Stop", command=self.stop_simulate).pack(side="left")
        self.sim_text = tk.Text(f, wrap="none", font=("Courier", 9), height=18)
        self.sim_text.pack(fill="both", expand=True, padx=8, pady=6)
        self.sim_proc = None

    def simulate_cmd(self, report):
        folder = self.ik.get().strip() or BASE
        v = {k: x.get().strip() for k, x in self.sim.items()}
        cmd = [sys.executable, "-u", os.path.join(os.path.dirname(os.path.abspath(__file__)), "simulate.py"), folder]
        if report:
            cmd.append("--report")
        else:
            cmd += ["--pairs", v["pairs"], "--random", v["random"] or "0", "--matches", v["matches"] or "3", "--rounds", v["rounds"] or "3",
                    "--time", v["time"] or "0", "--ai", v["ai"] or "8", "--cycles", v["cycles"] or "1", "--target", v["target"] or "0.2"]
            if v["stage"]:
                cmd += ["--stage", v["stage"]]
            if v["exe"]:
                cmd += ["--exe", v["exe"]]
            if self.sim_flags["fast"].get():
                cmd.append("--fast")
            if self.sim_flags["nosound"].get():
                cmd.append("--nosound")
        if self.sim_flags["tune"].get():
            cmd.append("--tune")
        if self.sim_flags["apply"].get():
            cmd.append("--apply")
        return cmd

    def run_simulate(self, report):
        import subprocess
        import threading
        import queue
        if self.sim_proc and self.sim_proc.poll() is None:
            messagebox.showinfo("Simulate", "A simulation is already running.")
            return
        cmd = self.simulate_cmd(report)
        self.sim_text.delete("1.0", "end")
        self.sim_text.insert("end", " ".join(cmd[2:]) + "\n\n")
        try:
            self.sim_proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        except OSError as e:
            messagebox.showerror("Simulate", str(e))
            return
        q = queue.Queue()

        def reader(proc):
            for line in proc.stdout:
                q.put(line)
            q.put(None)

        threading.Thread(target=reader, args=(self.sim_proc,), daemon=True).start()

        def pump():
            try:
                while True:
                    line = q.get_nowait()
                    if line is None:
                        self.status.set("Simulation finished" + (" - adaptive_ai.cfg was updated, press Reload" if self.sim_flags["apply"].get() else ""))
                        return
                    self.sim_text.insert("end", line)
                    self.sim_text.see("end")
            except queue.Empty:
                pass
            self.after(150, pump)

        self.status.set("Simulation running...")
        pump()

    def stop_simulate(self):
        if self.sim_proc and self.sim_proc.poll() is None:
            self.sim_proc.terminate()
            self.status.set("Simulation stopped (the running Ikemen GO match may need closing by hand)")

    # ------------------------------------------------------------ save / reset
    def save(self):
        values = {(s.section, s.key): self.value_of(s) for s in self.settings}
        aai_cfg.write_settings(values, self.overrides, CFG)
        self.status.set("Saved. Changes apply at the start of the next match.")

    def reset_section(self):
        tab = self.set_nb.tab(self.set_nb.select(), "text")
        default = aai_cfg.load_settings(os.path.join(BASE, "adaptive_ai.default.cfg"))
        for s in default:
            if s.section == tab and (s.section, s.key) in self.vars:
                self.vars[(s.section, s.key)].set(float(s.value) if s.kind in ("int", "float", "bool") else s.value)
        self.status.set("Tab reset (not saved yet)")


if __name__ == "__main__":
    App().mainloop()
