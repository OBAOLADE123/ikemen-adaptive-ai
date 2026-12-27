#!/usr/bin/env python3
"""Adaptive AI control panel (Tkinter, no extra packages).

Run:  python tools/adaptive_ai_gui.py [path/to/ikemen_folder]

Tabs: Home (folder, install, the main switches) - Settings (every option, searchable) - Roster (character scans,
built-in AI, balance ratings) - Players & presets - Simulate - Learned data - Logs.
Settings are generated from the annotated adaptive_ai.cfg, so new options appear automatically.
"""
import contextlib
import io
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aai_cfg  # noqa: E402
import aai_scan  # noqa: E402
import aai_update  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.abspath(os.environ.get("AAI_BASE") or (sys.argv[1] if len(sys.argv) > 1 else aai_cfg.ROOT))
CFG = os.path.join(BASE, "adaptive_ai.cfg")
EXTRA_KEYS = ["blacklist", "whitelist", "force_super"]

# (section, title shown in the GUI, expert?)  sections not listed here are shown under their own name, as expert
SECTIONS = [
    ("General", "General", False), ("Difficulty", "Difficulty", False), ("NativeAI", "Characters' own AI", False),
    ("Balance", "Balance", False), ("Teach", "Teaching (play it yourself)", False), ("Behavior", "Play styles", False), ("Director", "Fight director", False),
    ("Stalemate", "Stalemates & timer", False), ("Guard", "Guard breaking", False), ("Combos", "Combos", False),
    ("AntiSpam", "Anti-spam", False),
    ("Learning", "Learning", True), ("Rewards", "Rewards", True), ("Resources", "Meter & supers", True),
    ("Positioning", "Spacing", True), ("Timing", "Timing & reactions", True), ("Defense", "Defense", True),
    ("Discipline", "Discipline", True), ("Moves", "Moves", True), ("Movelist", "Movelist", True),
    ("Scan", "Character scan", True), ("Storage", "Files & saving", True), ("Macros", "Input macros", True),
]
TITLE = {s: t for s, t, _ in SECTIONS}

# The Home tab: the switches most people need, in plain words
QUICK = [
    ("General", "enabled", "Adaptive AI on", "Master switch."),
    ("General", "apply_to", "Who it plays", "ai = every CPU-controlled fighter; p1 / p2 = only that side; all = everyone, humans included."),
    ("General", "only_chars", "Only these characters", "Comma-separated folder names (kfm, Batman). Empty = every character. The rest keep their own AI, untouched."),
    ("General", "skip_chars", "Never these characters", "Comma-separated folder names left completely alone."),
    ("General", "skill", "Skill", "default follows each CPU's Ikemen AI level."),
    ("General", "behavior", "Play style", "classic, aggressive, dynamic or defensive."),
    ("NativeAI", "mode", "Characters' own AI", "suppress = Adaptive AI plays alone; native = the character's own AI plays (Adaptive AI learns from it); keep = both; study = native first, then Adaptive AI takes over; off = leave the character alone."),
    ("Balance", "mode", "Balance characters", "auto = hold strong characters back and help weak ones, from their results."),
    ("Balance", "strength", "Balance strength", "1 = aim for fully even fights."),
    ("Balance", "damage", "Balance damage too", "Also scale damage up/down (most effective). 0 = off."),
    ("Guard", "autoguard", "Auto Guard", "auto reads Ikemen's Auto Guard option and how often attacks get blocked."),
    ("Stalemate", "timer_urgency_seconds", "Go for the KO with ... s left", "Seconds left on the round timer when the AI stops waiting."),
    ("Learning", "enabled", "Keep learning", "Off = play with what was learned, change nothing."),
    ("Teach", "mode", "Learn from my play", "auto = what you do when you play a character is copied when the AI plays it."),
    ("Teach", "weight", "Copy my play", "How often the AI copies you when a stored situation fits (0-1)."),
    ("Director", "preferred", "Help a side win", "natural = no steering."),
]


def friendly(key):
    return key.replace("_", " ").capitalize()


class OverrideEditor(ttk.Frame):
    """Edits one kind of special section: [char:x], [side:p1|p2], [skill:x], [behavior:x], [profile:x] or [hints:x]."""

    def __init__(self, parent, app, kind, help_text, fixed=None, extra_keys=(), add_label="New name"):
        super().__init__(parent)
        self.app, self.kind, self.fixed = app, kind, fixed
        ttk.Label(self, text=help_text, wraplength=860, justify="left").pack(anchor="w", padx=8, pady=6)
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=8)
        self.names = tk.Listbox(left, height=16, exportselection=False, width=24)
        self.names.pack()
        self.names.bind("<<ListboxSelect>>", lambda e: self.show())
        if not fixed:
            ttk.Label(left, text=add_label).pack(anchor="w", pady=(6, 0))
            self.new = tk.StringVar()
            ttk.Entry(left, textvariable=self.new, width=24).pack()
            b = ttk.Frame(left)
            b.pack(pady=2)
            ttk.Button(b, text="Add", command=self.add).pack(side="left")
            ttk.Button(b, text="Remove", command=self.remove).pack(side="left", padx=4)
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=8)
        self.tree = ttk.Treeview(right, columns=("key", "value"), show="headings", height=13)
        self.tree.heading("key", text="Setting")
        self.tree.heading("value", text="Value")
        self.tree.column("key", width=300)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick_row())
        row = ttk.Frame(right)
        row.pack(fill="x", pady=6)
        self.key, self.val = tk.StringVar(), tk.StringVar()
        self.keys = list(extra_keys) + sorted("%s.%s" % (s.section, s.key) for s in app.settings if s.section != "Macros")
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        cb = ttk.Combobox(row, values=self.keys, textvariable=self.key)
        cb.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        cb.bind("<<ComboboxSelected>>", lambda e: self.describe())
        ttk.Entry(row, textvariable=self.val).grid(row=0, column=1, sticky="ew", padx=(0, 4))
        ttk.Button(row, text="Set", width=6, command=self.set).grid(row=0, column=2, padx=2)
        ttk.Button(row, text="Delete", width=8, command=self.delete).grid(row=0, column=3, padx=2)
        self.hint = tk.StringVar(value="Pick a setting, type a value, press Set.")
        ttk.Label(right, textvariable=self.hint, foreground="#555", wraplength=600, justify="left").pack(anchor="w")
        self.refresh()

    @property
    def data(self):
        return self.app.overrides.setdefault(self.kind, {})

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

    def describe(self):
        st = self.app.setting_by_name(self.key.get().strip())
        if st:
            self.hint.set("%s   (default %s)" % (st.desc, st.value))
            if not self.val.get().strip():
                self.val.set(self.app.value_of(st))
        else:
            self.hint.set({"blacklist": "Move ids this side/character never uses (comma separated, see the Roster tab).",
                           "whitelist": "Only these move ids may be used.", "force_super": "Supers to use whenever affordable."}.get(
                self.key.get().strip(), ""))

    def pick_row(self):
        sel = self.tree.selection()
        if sel:
            k, v = self.tree.item(sel[0])["values"][:2]
            self.key.set(str(k))
            self.val.set(str(v))
            self.describe()

    def add(self):
        n = self.new.get().strip().lower()
        if n:
            self.data.setdefault(n, {})
            self.new.set("")
            self.refresh()
            self.app.profiles_changed()
            self.app.mark_dirty()

    def remove(self):
        c = self.current()
        if c:
            self.data.pop(c, None)
            self.refresh()
            self.app.profiles_changed()
            self.app.mark_dirty()

    def set(self):
        c = self.current()
        if c and self.key.get().strip():
            self.data[c][self.key.get().strip()] = self.val.get().strip()
            self.show()
            self.app.mark_dirty()

    def delete(self):
        c, sel = self.current(), self.tree.selection()
        if c and sel:
            self.data[c].pop(str(self.tree.item(sel[0])["values"][0]), None)
            self.show()
            self.app.mark_dirty()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.base, self.cfg_path = BASE, CFG
        self.geometry("1040x720")
        self.vars, self.settings, self.defaults = {}, [], {}
        self.overrides = {"char": {}, "side": {}, "profile": {}}
        self.pick_boxes = {"skill": [], "behavior": [], "profile": []}
        self.panel_boxes = {"skill": [], "behavior": [], "profile": []}
        self.dirty = False
        self.ik = tk.StringVar(value=BASE)
        self.minsize(640, 400)
        # the Save / Reload bar is packed first, at the bottom, so a small window shrinks the tabs, never the bar
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=6, pady=(0, 6))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab)
        self.wheel_canvases = []
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.bind_all(ev, self.on_wheel)
            except Exception:
                pass
        self.status = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.status).pack(side="left")
        ttk.Button(bar, text="Save", command=self.save).pack(side="right")
        ttk.Button(bar, text="Reload", command=self.ask_reload).pack(side="right", padx=4)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.load()
        self.after(1500, self.update_auto_check)

    # ------------------------------------------------------------ build / load
    def load(self):
        if not os.path.isfile(self.cfg_path):
            messagebox.showerror("Missing file", "adaptive_ai.cfg not found in\n" + self.base)
            return
        for t in self.nb.tabs():
            self.nb.forget(t)
        self.vars.clear()
        self.pick_boxes = {"skill": [], "behavior": [], "profile": []}
        self.panel_boxes = {"skill": [], "behavior": [], "profile": []}
        self.settings = aai_cfg.load_settings(self.cfg_path)
        dflt = os.path.join(self.base, "adaptive_ai.default.cfg")
        if not os.path.isfile(dflt):
            dflt = os.path.join(aai_cfg.ROOT, "adaptive_ai.default.cfg")
        self.defaults = {(s.section, s.key): s.value for s in aai_cfg.load_settings(dflt)} if os.path.isfile(dflt) else {}
        self.prefix = next((s.value for s in self.settings if s.section == "General" and s.key == "data_prefix"), "save/adaptive_ai_")
        self.overrides = aai_cfg.load_overrides(self.cfg_path)
        for st in self.settings:
            self.vars[(st.section, st.key)] = self.make_var(st)
        self.build_simple_tab()
        self.build_home_tab()
        self.build_settings_tab()
        self.build_roster_tab()
        self.build_players_tab()
        self.build_simulate_tab()
        self.build_data_tab()
        self.build_status_tab()
        self.profiles_changed()
        self.apply_view()
        self.dirty = False
        self.update_title()
        self.status.set("Editing " + self.cfg_path)

    def ask_reload(self):
        if self.dirty and not messagebox.askyesno("Reload", "Discard your unsaved changes and reload adaptive_ai.cfg?"):
            return
        self.load()

    def update_title(self):
        self.title("Adaptive AI - %s%s" % (self.base, "  *unsaved*" if self.dirty else ""))

    def mark_dirty(self, *_):
        if not self.dirty:
            self.dirty = True
            self.update_title()

    def on_close(self):
        if self.dirty:
            r = messagebox.askyesnocancel("Unsaved changes", "Save your changes before closing?")
            if r is None:
                return
            if r:
                self.save()
        self.destroy()

    def setting_by_name(self, dotted):
        sec, _, key = dotted.partition(".")
        return next((s for s in self.settings if s.section == sec and s.key == key), None)

    def choices_for(self, kind):
        names = sorted(self.overrides.get(kind, {}))
        return (["default"] if kind in ("skill", "profile") else []) + names

    def profiles_changed(self):
        for group in (self.pick_boxes, self.panel_boxes):
            for kind, boxes in group.items():
                for cb in boxes:
                    try:
                        cb["values"] = self.choices_for(kind)
                    except tk.TclError:
                        pass

    def make_var(self, st):
        k = st.kind
        if k == "bool":
            var = tk.IntVar(value=int(float(st.value or 0)))
        elif k == "int":
            var = tk.IntVar(value=int(float(st.value)))
        elif k == "float":
            var = tk.DoubleVar(value=float(st.value))
        else:
            var = tk.StringVar(value=st.value)
        var.trace_add("write", self.mark_dirty)
        return var

    def make_widget(self, frame, st, row, col=1, boxes=None):
        """Input widget for a setting, bound to the shared variable (the same variable is used on every tab)."""
        var = self.vars[(st.section, st.key)]
        k = st.kind
        if st.section == "General" and st.key in ("profile", "skill", "behavior"):
            cb = ttk.Combobox(frame, values=[st.value], textvariable=var, state="readonly", width=16)
            cb.grid(row=row, column=col, sticky="w")
            (boxes if boxes is not None else self.pick_boxes)[st.key].append(cb)
        elif k == "bool":
            ttk.Checkbutton(frame, variable=var).grid(row=row, column=col, sticky="w")
        elif k in ("int", "float"):
            box = ttk.Frame(frame)
            box.grid(row=row, column=col, sticky="w")
            res = 1 if k == "int" else max((st.hi - st.lo) / 100.0, 0.005)
            ttk.Scale(box, from_=st.lo, to=st.hi, variable=var, length=150,
                      command=lambda v, var=var, res=res, k=k: var.set(round(float(v) / res) * res if k == "float" else round(float(v)))).pack(side="left")
            ttk.Spinbox(box, from_=st.lo, to=st.hi, increment=res, textvariable=var, width=8).pack(side="left", padx=4)
        elif k == "choice":
            ttk.Combobox(frame, values=st.choices, textvariable=var, state="readonly", width=16).grid(row=row, column=col, sticky="w")
        else:
            ttk.Entry(frame, textvariable=var, width=30).grid(row=row, column=col, sticky="w")
        return var

    def value_of(self, st):
        v = self.vars[(st.section, st.key)].get()
        try:
            if st.kind in ("int", "bool"):
                return str(int(round(float(v))))
            if st.kind == "float":
                f = float(v)
                return "%.1f" % f if f == int(f) else ("%.4f" % f).rstrip("0").rstrip(".")
        except (ValueError, tk.TclError):
            return st.value
        return str(v)

    def is_changed(self, st):
        d = self.defaults.get((st.section, st.key))
        if d is None:
            return False
        try:
            return abs(float(self.value_of(st)) - float(d)) > 1e-9
        except ValueError:
            return self.value_of(st) != d

    def set_default(self, st):
        d = self.defaults.get((st.section, st.key))
        if d is not None:
            self.vars[(st.section, st.key)].set(float(d) if st.kind in ("int", "float", "bool") else d)

    def scrollable(self, parent):
        """a frame inside a canvas with a vertical scroll bar; the mouse wheel scrolls whichever one is under the
        pointer (on_wheel), and the inner frame always takes the canvas's width"""
        outer = ttk.Frame(parent)
        canvas = tk.Canvas(outer, highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        frame = ttk.Frame(canvas)
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        alive = []
        for c in self.wheel_canvases:
            try:
                if c.winfo_exists():
                    alive.append(c)
            except Exception:
                alive.append(c)
        self.wheel_canvases = alive + [canvas]
        return outer, frame

    def on_wheel(self, e):
        """scroll the scrollable area under the mouse pointer (Windows / macOS: MouseWheel; Linux: Button-4 / 5)"""
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except Exception:
            w = None
        while w is not None and w not in self.wheel_canvases:
            w = getattr(w, "master", None)
        if w is None:
            return
        if getattr(e, "num", None) == 4:
            step = -1
        elif getattr(e, "num", None) == 5:
            step = 1
        else:
            d = getattr(e, "delta", 0) or 0
            step = -1 if d > 0 else 1 if d < 0 else 0
            if abs(d) >= 120:
                step = int(-d / 120)
        if step:
            w.yview_scroll(step, "units")

    def select_tab(self, text):
        for t in self.nb.tabs():
            if self.nb.tab(t, "text") == text:
                self.nb.select(t)

    # ------------------------------------------------------------ simple view (v3.20.1)
    # For players who just want it to work: one tab, a few plain choices, big buttons. Its switch shows / hides the
    # full GUI's tabs; the choice is remembered (adaptive_ai_gui_view.txt next to adaptive_ai.cfg). Both views edit
    # the same settings.
    SIMPLE_SKILL = [("default", "Follow Ikemen's AI level"), ("novice", "Easy"), ("adept", "Normal"),
                    ("brawler", "Tough"), ("champion", "Hard"), ("master", "Very hard")]
    SIMPLE_STYLE = [("classic", "Balanced"), ("aggressive", "Aggressive"), ("dynamic", "Adapts during the fight"),
                    ("defensive", "Defensive")]

    def view_file(self):
        return os.path.join(self.base, "adaptive_ai_gui_view.txt")

    def get_view(self):
        try:
            v = open(self.view_file(), encoding="utf-8").read().strip()
            return v if v in ("simple", "full") else "full"
        except OSError:
            return "full"

    def set_view(self, v):
        try:
            open(self.view_file(), "w", encoding="utf-8").write(v + "\n")
        except OSError:
            pass
        self.apply_view()

    def apply_view(self):
        """simple: only the Simple tab; full: every tab"""
        v = self.get_view()
        self.view_now = v
        if hasattr(self, "simple_switch"):
            self.simple_switch.set(v == "full")
        hidden = getattr(self, "hidden_tabs", None)
        if hidden is None or not all(h in self.nb.tabs() for h in hidden):
            hidden = self.hidden_tabs = []
        if v == "simple":
            for t in self.nb.tabs():
                if self.nb.tab(t, "text") != "Simple" and t not in hidden:
                    try:
                        self.nb.hide(t)
                        hidden.append(t)
                    except Exception:
                        pass
        else:
            for t in list(hidden):
                try:
                    self.nb.add(t)              # a hidden tab comes back where it was
                except Exception:
                    pass
                hidden.remove(t)
        if v == "simple" or not os.path.isfile(self.view_file()):
            self.select_tab("Simple")          # also the first time the GUI opens, so new players start there

    def build_simple_tab(self):
        outer, f = self.scrollable(self.nb)
        self.nb.add(outer, text="Simple")
        top = ttk.Frame(f)
        top.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(top, text="Adaptive AI - simple view", font=("TkDefaultFont", 14, "bold")).pack(side="left")
        self.simple_switch = tk.BooleanVar(value=self.get_view() == "full")
        ttk.Checkbutton(top, text="Show all tabs (full view)", variable=self.simple_switch,
                        command=lambda: self.set_view("full" if self.simple_switch.get() else "simple")).pack(side="right")
        ttk.Label(f, text="Follow the steps from top to bottom. You never need to type commands.",
                  foreground="#555").pack(anchor="w", padx=10)

        def step(title):
            b = ttk.LabelFrame(f, text=title)
            b.pack(fill="x", padx=10, pady=6)
            return b
        b1 = step("1. Where is Ikemen GO?")
        r = ttk.Frame(b1)
        r.pack(fill="x", padx=6, pady=6)
        ttk.Entry(r, textvariable=self.ik, width=55).pack(side="left")
        ttk.Button(r, text="Browse...", command=self.browse_folder).pack(side="left", padx=6)
        ttk.Label(b1, text="Pick the folder that has Ikemen_GO.exe in it.", foreground="#555").pack(anchor="w", padx=6, pady=(0, 6))
        b2 = step("2. Install (or update) the AI into it")
        r = ttk.Frame(b2)
        r.pack(fill="x", padx=6, pady=6)
        ttk.Button(r, text="Install / update", command=lambda: self.run_install(False)).pack(side="left")
        ttk.Button(r, text="Get the newest version from the internet",
                   command=lambda: self.update_start(True)).pack(side="left", padx=6)
        ttk.Label(b2, text="Close Ikemen GO first. Your settings and what the AI has learned are kept.",
                  foreground="#555").pack(anchor="w", padx=6, pady=(0, 6))
        b3 = step("3. Let it read your characters")
        r = ttk.Frame(b3)
        r.pack(fill="x", padx=6, pady=6)
        ttk.Button(r, text="Scan my characters", command=self.scan_new_from_home).pack(side="left")
        ttk.Label(b3, text="Do this again after adding new characters. A big roster can take a few minutes.",
                  foreground="#555").pack(anchor="w", padx=6, pady=(0, 6))
        b4 = step("4. How should the computer play?")
        g = ttk.Frame(b4)
        g.pack(fill="x", padx=6, pady=6)
        on = self.vars.get(("General", "enabled"))
        if on is not None:
            ttk.Checkbutton(g, text="Use the Adaptive AI for computer players", variable=on, onvalue=1, offvalue=0
                            ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        sk = self.vars.get(("General", "skill"))
        if sk is not None:
            ttk.Label(g, text="Difficulty:").grid(row=1, column=0, sticky="nw", padx=(0, 8))
            for i, (val, lab) in enumerate(self.SIMPLE_SKILL):
                ttk.Radiobutton(g, text=lab, value=val, variable=sk).grid(row=1 + i // 3, column=1 + i % 3, sticky="w", padx=4)
        bh = self.vars.get(("General", "behavior"))
        if bh is not None:
            ttk.Label(g, text="Play style:").grid(row=4, column=0, sticky="nw", padx=(0, 8), pady=(8, 0))
            for i, (val, lab) in enumerate(self.SIMPLE_STYLE):
                ttk.Radiobutton(g, text=lab, value=val, variable=bh).grid(row=4 + i // 2, column=1 + i % 2, sticky="w", padx=4,
                                                                           pady=(8 if i < 2 else 0, 0))
        lr = self.vars.get(("Learning", "enabled"))
        if lr is not None:
            ttk.Checkbutton(g, text="Keep learning from every match", variable=lr, onvalue=1, offvalue=0
                            ).grid(row=7, column=0, columnspan=4, sticky="w", pady=(8, 0))
        tg = self.vars.get(("Tag", "mode"))
        if tg is not None:
            ttk.Checkbutton(g, text="Switch partners in tag team matches (experimental)", variable=tg, onvalue="on",
                            offvalue="off").grid(row=8, column=0, columnspan=4, sticky="w")
        b5 = step("5. Save")
        r = ttk.Frame(b5)
        r.pack(fill="x", padx=6, pady=6)
        ttk.Button(r, text="Save my choices", command=self.save).pack(side="left")
        ttk.Label(r, text="They take effect at the start of the next match.", foreground="#555").pack(side="left", padx=8)
        ttk.Label(f, text="Everything else (balance, teaching, per-character settings, simulations) is in the full view: "
                          "tick \"Show all tabs\" at the top.", foreground="#555", wraplength=700,
                  justify="left").pack(anchor="w", padx=10, pady=(4, 10))

    # ------------------------------------------------------------ home
    def build_home_tab(self):
        outer, f = self.scrollable(self.nb)          # scrolls when the window is too small for everything
        self.nb.add(outer, text="Home")
        box = ttk.LabelFrame(f, text="Ikemen GO folder")
        box.pack(fill="x", padx=8, pady=8)
        r = ttk.Frame(box)
        r.pack(fill="x", padx=6, pady=6)
        ent = ttk.Entry(r, textvariable=self.ik, width=60)
        ent.pack(side="left")
        ent.bind("<Return>", lambda e: self.use_folder(self.ik.get().strip()))
        ttk.Button(r, text="Browse...", command=self.browse_folder).pack(side="left", padx=4)
        ttk.Button(r, text="Install / update", command=lambda: self.run_install(False)).pack(side="left", padx=(12, 0))
        ttk.Button(r, text="Uninstall", command=lambda: self.run_install(True)).pack(side="left", padx=4)
        ttk.Button(r, text="Check compatibility", command=self.run_compat).pack(side="left", padx=4)
        ttk.Button(r, text="Simple view", command=lambda: self.set_view("simple")).pack(side="right", padx=4)
        self.home_info = tk.StringVar(value="")
        ttk.Label(box, textvariable=self.home_info, justify="left").pack(anchor="w", padx=6, pady=(0, 6))
        up = ttk.LabelFrame(f, text="Updates (from GitHub: %s, branch %s)" % (aai_update.REPO, aai_update.BRANCH))
        up.pack(fill="x", padx=8, pady=4)
        ur = ttk.Frame(up)
        ur.pack(fill="x", padx=6, pady=6)
        ttk.Button(ur, text="Check for updates", command=lambda: self.update_start(False)).pack(side="left")
        self.update_btn = ttk.Button(ur, text="Update now", command=lambda: self.update_start(True))
        self.update_btn.pack(side="left", padx=6)
        self.update_auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(ur, text="Check when the GUI starts", variable=self.update_auto,
                        command=self.update_auto_changed).pack(side="left", padx=12)
        self.update_msg = tk.StringVar(value=getattr(self, "update_last", None) or
                                       "Close Ikemen GO before updating. Your settings, learned data and scans are kept.")
        self.update_msg.trace_add("write", lambda *a: setattr(self, "update_last", self.update_msg.get()))
        ttk.Label(up, textvariable=self.update_msg, justify="left", wraplength=900).pack(anchor="w", padx=6, pady=(0, 6))
        q = ttk.LabelFrame(f, text="Main options (everything else is under Settings)")
        q.pack(fill="x", padx=8, pady=4)
        for i, (sec, key, label, help_) in enumerate(QUICK):
            st = next((s for s in self.settings if s.section == sec and s.key == key), None)
            if not st:
                continue
            ttk.Label(q, text=label, width=28).grid(row=i, column=0, sticky="w", padx=6, pady=3)
            self.make_widget(q, st, i)
            ttk.Label(q, text=help_, foreground="#555", wraplength=520, justify="left").grid(row=i, column=2, sticky="w", padx=8)
        a = ttk.Frame(f)
        a.pack(fill="x", padx=8, pady=8)
        ttk.Button(a, text="Scan new characters", command=self.scan_new_from_home).pack(side="left")
        ttk.Button(a, text="Roster & balance", command=lambda: self.select_tab("Roster")).pack(side="left", padx=6)
        ttk.Button(a, text="Run a simulation", command=lambda: self.select_tab("Simulate")).pack(side="left")
        ttk.Button(a, text="What is the AI doing? (status)", command=lambda: self.select_tab("Logs")).pack(side="left", padx=6)
        ttk.Label(f, text="Changes take effect at the start of the next match after you press Save.", foreground="#555").pack(anchor="w", padx=8)
        self.refresh_home()

    # ------------------------------------------------------------ updates from GitHub (aai_update.py)
    def update_auto_check(self):
        """one quiet check per GUI start, unless switched off; only shows a line on the Home tab"""
        d = self.folder()
        if not hasattr(self, "update_auto") or not os.path.isdir(os.path.join(d, "save")):
            return
        if aai_update.read_state(d).get("auto_check", True) is False:
            self.update_auto.set(False)
            return
        self.update_start(False, quiet=True)

    def update_auto_changed(self):
        d = self.folder()
        if os.path.isdir(os.path.join(d, "save")):
            aai_update.write_state(d, auto_check=bool(self.update_auto.get()))

    def update_start(self, install, quiet=False):
        """check (install=False) or update (install=True) in the background; the GUI stays usable"""
        d = self.folder()
        if not os.path.isdir(os.path.join(d, "external")):
            if not quiet:
                messagebox.showerror("Update", "Choose your Ikemen GO folder first.")
            return
        if install and not quiet and not messagebox.askyesno(
                "Update", "Download the newest Adaptive AI from GitHub and install it into\n%s ?\n\nClose Ikemen GO first. "
                "Your adaptive_ai.cfg values, learned profiles, scans and taught examples are kept, and the installed "
                "files are backed up to save/ first." % d):
            return
        if getattr(self, "update_busy", False):
            return
        self.update_busy = True
        self.update_msg.set("Updating..." if install else "Checking GitHub...")
        lines, result = [], {}

        def worker():
            try:
                if install:
                    result["done"] = aai_update.update(d, log=lines.append)
                else:
                    result["check"] = aai_update.check(d)
            except aai_update.UpdateError as e:
                result["error"] = str(e)
            except Exception as e:                       # never take the GUI down
                result["error"] = "%s: %s" % (type(e).__name__, e)

        t = threading.Thread(target=worker, daemon=True)
        t.start()

        def poll():
            if t.is_alive():
                self.after(200, poll)
                return
            self.update_busy = False
            if "error" in result:
                self.update_msg.set("Update check failed: %s" % result["error"])
                if install and not quiet:
                    messagebox.showerror("Update", result["error"] + ("\n\n" + "\n".join(lines)[-1500:] if lines else ""))
                return
            if install:
                self.update_msg.set(lines[0] if not result.get("done") and lines else
                                    "Updated. Restart the GUI to use its new version.")
                if not quiet:
                    messagebox.showinfo("Update", "\n".join(lines)[-2500:] or "Done.")
                if result.get("done"):
                    self.use_folder(d)
                    self.refresh_home()
            else:
                self.update_msg.set(aai_update.describe(result["check"]))
        self.after(200, poll)

    def browse_folder(self):
        d = filedialog.askdirectory(initialdir=self.ik.get() or None)
        if d:
            self.ik.set(d)
            self.use_folder(d)

    def use_folder(self, d):
        """Point the whole GUI at an Ikemen GO folder (its adaptive_ai.cfg, save/ and chars/), if it has the pack installed."""
        d = os.path.abspath(d)
        cfg = os.path.join(d, "adaptive_ai.cfg")
        if os.path.isfile(cfg) and os.path.abspath(cfg) != os.path.abspath(self.cfg_path):
            if self.dirty and not messagebox.askyesno("Switch folder", "Discard unsaved changes to the current config?"):
                return
            self.base, self.cfg_path = d, cfg
            self.load()
        else:
            self.refresh_home()
            self.scan_refresh()

    def folder(self):
        return (self.ik.get().strip() or self.base)

    def refresh_home(self):
        d = self.folder()
        installed = os.path.isfile(os.path.join(d, "external", "mods", "adaptive_ai.lua"))
        chars = aai_scan.find_defs(os.path.join(d, "chars")) if os.path.isdir(os.path.join(d, "chars")) else []
        scanned = sum(1 for c in chars if os.path.exists(self.scan_file(aai_scan.char_key(c))))
        lines = ["Installed: %s    Characters: %d (scanned %d)    Learned profiles: %d    Config being edited: %s" % (
            "yes" if installed else "no - press Install / update", len(chars), scanned, len(self.profile_keys()), self.cfg_path)]
        rounds = self.round_rows()
        if rounds:
            n = len(rounds)
            to = sum(1 for r in rounds if r.get("cause") == "timeout")
            lines.append("Round log: %d rounds, %.0f%% ended on the timer (see Simulate -> Summarise for details)" % (n, 100.0 * to / n))
        if installed:
            try:
                import aai_compat
                rep = aai_compat.check(d)
                bad = [m for l, m in rep if l == aai_compat.PROBLEM]
                lines.append("Compatibility with this build and its other mods: %s%s" % (
                    aai_compat.summary(rep), (" - " + bad[0].splitlines()[0][:110] + "  (press Check compatibility)")
                    if bad else ""))
            except Exception:
                pass
        self.home_info.set("\n".join(lines))

    def run_compat(self):
        """tools/aai_compat.py: what in this build or its other mods stops the Adaptive AI; offers --fix-mods"""
        import aai_compat
        d = self.folder()
        if not os.path.isdir(d):
            messagebox.showerror("Compatibility", "Choose your Ikemen GO folder first.")
            return
        rep = aai_compat.check(d)
        fixable = [m for l, m in rep if l == aai_compat.PROBLEM and "--fix-mods" in m]
        txt = aai_compat.text(rep)
        if fixable and messagebox.askyesno("Compatibility", txt[-2500:] + "\n\nOther mods ask for the MUGEN / Ikemen "
                                           "version in a way this build cannot read. Rewrite those checks now? "
                                           "(the original files are kept as .aai-bak)"):
            done = aai_compat.fix_other_mods(d)
            rep = aai_compat.check(d)
            txt = "Rewrote: %s\n\n%s" % (", ".join("%s (%d)" % (f, n) for f, n, _ in done) or "nothing",
                                          aai_compat.text(rep))
            messagebox.showinfo("Compatibility", txt[-2500:])
        elif not fixable:
            messagebox.showinfo("Compatibility", txt[-2500:])
        try:
            with open(os.path.join(d, "save", "adaptive_ai_compat.txt"), "w", encoding="utf-8") as f:
                f.write(aai_compat.text(rep) + "\n")
        except OSError:
            pass
        self.refresh_home()

    def round_rows(self):
        try:
            import simulate
            p = os.path.join(self.save_dir(), "adaptive_ai_rounds.csv")
            return simulate.parse_rounds(open(p, encoding="utf-8", errors="replace").read()) if os.path.exists(p) else []
        except Exception:
            return []

    def run_install(self, remove):
        import install
        d = self.folder()
        if not os.path.isdir(d):
            messagebox.showerror("Install", "Choose your Ikemen GO folder first.")
            return
        if remove and not messagebox.askyesno("Uninstall", "Remove Adaptive AI from\n%s ?\n(learned data in save/ is kept)" % d):
            return
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                (install.uninstall if remove else install.install)(d)
        except SystemExit as e:
            messagebox.showerror("Install", "%s\n\n%s" % (e, out.getvalue()[-1500:]))
            return
        messagebox.showinfo("Uninstalled" if remove else "Installed", out.getvalue()[-2500:] or "Done.")
        if not remove:
            self.use_folder(d)
        self.refresh_home()

    def scan_new_from_home(self):
        self.select_tab("Roster")
        self.scan_refresh()
        self.scan_start(False)

    # ------------------------------------------------------------ settings
    def build_settings_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Settings")
        left = ttk.Frame(f)
        left.pack(side="left", fill="y", padx=8, pady=8)
        ttk.Label(left, text="Search").pack(anchor="w")
        self.search = tk.StringVar()
        e = ttk.Entry(left, textvariable=self.search, width=26)
        e.pack(anchor="w")
        self.search.trace_add("write", lambda *a: self.show_section())
        ttk.Label(left, text="Sections").pack(anchor="w", pady=(8, 0))
        self.sec_list = tk.Listbox(left, height=26, width=26, exportselection=False)
        self.sec_list.pack(fill="y", expand=True)
        self.sec_list.bind("<<ListboxSelect>>", lambda e: (self.search.set(""), self.show_section()))
        present = []
        for s in self.settings:
            if s.section not in present:
                present.append(s.section)
        order = [s for s, _, _ in SECTIONS if s in present] + [s for s in present if s not in TITLE]
        common = [s for s in order if s in TITLE and not dict((x, e_) for x, _, e_ in SECTIONS)[s]]
        expert = [s for s in order if s not in common]
        self.sec_order = []
        for s in common:
            self.sec_list.insert("end", TITLE.get(s, s))
            self.sec_order.append(s)
        self.sec_list.insert("end", "--- expert ---")
        self.sec_order.append(None)
        for s in expert:
            self.sec_list.insert("end", TITLE.get(s, s))
            self.sec_order.append(s)
        self.sec_list.selection_set(0)
        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, pady=8)
        top = ttk.Frame(right)
        top.pack(fill="x")
        self.sec_title = tk.StringVar()
        ttk.Label(top, textvariable=self.sec_title, font=("", 11, "bold")).pack(side="left")
        ttk.Button(top, text="Reset this section to defaults", command=self.reset_section).pack(side="right", padx=8)
        self.sec_host = ttk.Frame(right)
        self.sec_host.pack(fill="both", expand=True)
        self.sec_panel = None
        self.show_section()

    def current_section(self):
        sel = self.sec_list.curselection()
        return self.sec_order[sel[0]] if sel else None

    def show_section(self):
        if self.sec_panel is not None:
            try:
                self.sec_panel.destroy()
            except tk.TclError:
                pass
        self.panel_boxes = {"skill": [], "behavior": [], "profile": []}
        for var, tid in getattr(self, "panel_traces", []):
            try:
                var.trace_remove("write", tid)
            except (tk.TclError, ValueError):
                pass
        self.panel_traces = []
        q = self.search.get().strip().lower()
        if q:
            items = [s for s in self.settings if q in s.key.lower() or q in s.desc.lower() or q in TITLE.get(s.section, s.section).lower()]
            self.sec_title.set("%d setting(s) matching '%s'" % (len(items), q))
        else:
            sec = self.current_section()
            items = [s for s in self.settings if s.section == sec] if sec else []
            self.sec_title.set(TITLE.get(sec, sec or "") or "")
        self.shown_items = items
        outer, frame = self.scrollable(self.sec_host)
        outer.pack(fill="both", expand=True)
        self.sec_panel = outer
        r = 0
        last = None
        for st in items:
            if q and st.section != last:
                ttk.Label(frame, text=TITLE.get(st.section, st.section), font=("", 10, "bold")).grid(row=r, column=0, sticky="w", padx=6, pady=(8, 2))
                r += 1
                last = st.section
            mark = tk.StringVar(value="*" if self.is_changed(st) else "")
            ttk.Label(frame, textvariable=mark, foreground="#c05000", width=1).grid(row=r, column=0, sticky="e")
            ttk.Label(frame, text=friendly(st.key), width=26).grid(row=r, column=1, sticky="w", padx=4, pady=3)
            var = self.make_widget(frame, st, r, col=2, boxes=self.panel_boxes)
            self.panel_traces.append((var, var.trace_add("write", lambda *a, st=st, mark=mark: mark.set("*" if self.is_changed(st) else ""))))
            ttk.Button(frame, text="Default", width=7, command=lambda st=st: self.set_default(st)).grid(row=r, column=3, padx=4)
            ttk.Label(frame, text=st.desc, foreground="#555", wraplength=420, justify="left").grid(row=r, column=4, sticky="w", padx=6)
            r += 1
        if not items:
            ttk.Label(frame, text="Nothing here.").grid(row=0, column=0, padx=8, pady=8)
        self.profiles_changed()

    def reset_section(self):
        items = list(getattr(self, "shown_items", []))
        for st in items:
            self.set_default(st)
        self.status.set("%d setting(s) set to their defaults (not saved yet)" % len(items))

    # ------------------------------------------------------------ roster: scans, built-in AI, balance
    def save_dir(self):
        p = self.prefix.replace("\\", "/")
        d = os.path.dirname(p) or "save"
        return d if os.path.isabs(d) else os.path.join(self.base, d)

    def scan_out_dir(self):
        return self.save_dir()

    def scan_file(self, key):
        return os.path.join(self.save_dir(), os.path.basename(self.prefix) + key + ".scan")

    def build_roster_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Roster")
        ttk.Label(f, text="Every character in chars/. Scan reads the character's own files (nothing is changed) so the AI knows its real moves. "
                          "Rating comes from its results (1500 = average) and drives Balance: strong characters are held back, weak ones helped. "
                          "Handicap: auto, or a number from -1 (help a lot) to 1 (hold back a lot).",
                  wraplength=980, justify="left").pack(anchor="w", padx=8, pady=6)
        row = ttk.Frame(f)
        row.pack(fill="x", padx=8)
        self.scan_only_new = tk.IntVar(value=1)
        ttk.Button(row, text="Scan all", command=lambda: self.scan_start(False)).pack(side="left")
        ttk.Button(row, text="Scan selected", command=lambda: self.scan_start(True)).pack(side="left", padx=4)
        ttk.Checkbutton(row, text="only new characters and old scans", variable=self.scan_only_new).pack(side="left", padx=6)
        ttk.Button(row, text="Estimate balance from scans", command=self.estimate_priors).pack(side="left", padx=(16, 0))
        ttk.Button(row, text="Refresh", command=self.scan_refresh).pack(side="left", padx=4)
        row2 = ttk.Frame(f)
        row2.pack(fill="x", padx=8, pady=4)
        ttk.Label(row2, text="Selected:  handicap").pack(side="left")
        self.hc_val = tk.StringVar(value="auto")
        ttk.Combobox(row2, textvariable=self.hc_val, width=7, values=["auto", "-0.5", "-0.3", "0", "0.3", "0.5", "0.7", "1"]).pack(side="left", padx=4)
        ttk.Button(row2, text="Set", command=self.set_handicap).pack(side="left")
        ttk.Label(row2, text="   own AI").pack(side="left")
        self.native_val = tk.StringVar(value="(global)")
        ttk.Combobox(row2, textvariable=self.native_val, width=9, state="readonly", values=["(global)", "auto", "suppress", "keep", "native", "study", "off"]).pack(side="left", padx=4)
        ttk.Button(row2, text="Set", command=self.set_native).pack(side="left")
        ttk.Button(row2, text="Forget rating", command=self.forget_rating).pack(side="left", padx=(16, 0))
        ttk.Label(row2, text="   Click a column title to sort (again to reverse).").pack(side="left")
        self.scan_msg = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.scan_msg).pack(anchor="w", padx=8)
        body = ttk.PanedWindow(f, orient="vertical")
        body.pack(fill="both", expand=True, padx=8, pady=4)
        cols = ("char", "status", "ai", "est", "rating", "rounds", "handicap", "ownai", "taught")
        self.scan_list = ttk.Treeview(body, columns=cols, show="headings", height=12, selectmode="extended")
        self.roster_titles = dict(zip(cols, ("Character", "Scan", "Built-in AI", "Scan estimate", "Rating", "Rated rounds", "Handicap",
                                             "Own AI", "Taught")))
        self.roster_sort = None          # (column, descending) - kept across refreshes
        for c, w in zip(cols, (190, 150, 80, 90, 70, 85, 110, 80, 70)):
            self.scan_list.heading(c, text=self.roster_titles[c], command=lambda c=c: self.sort_roster(c))
            self.scan_list.column(c, width=w)
        self.scan_list.bind("<<TreeviewSelect>>", lambda e: self.scan_show())
        mcols = ("id", "cat", "state", "stance", "cost", "su", "reach", "dmg", "inputs")
        self.scan_moves = ttk.Treeview(body, columns=mcols, show="headings", height=8)
        for c, w in zip(mcols, (110, 55, 45, 50, 45, 55, 45, 55, 300)):
            self.scan_moves.heading(c, text={"su": "Startup", "dmg": "Damage", "id": "Move id"}.get(c, c.title()))
            self.scan_moves.column(c, width=w)
        body.add(self.scan_list, weight=3)
        body.add(self.scan_moves, weight=2)
        self.scan_defs = {}
        self.scan_busy = False
        self.scan_refresh()

    def profile_numbers(self, key):
        """elo / elo_n / rounds / wins from a learned profile (.aai), if any."""
        out = {}
        p = os.path.join(self.base, self.prefix + key + ".aai")
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for ln in f:
                    if ln.startswith("n "):
                        parts = ln.split()
                        if len(parts) >= 3 and parts[1] in ("elo", "elo_n", "rounds", "wins"):
                            out[parts[1]] = float(parts[2])
                    elif ln.startswith("tc "):         # a taught example; its weight = how often it was shown
                        parts = ln.split()
                        out["taught"] = out.get("taught", 0) + 1
                        try:
                            out["shown"] = out.get("shown", 0) + int(float(parts[14]))
                        except (IndexError, ValueError):
                            out["shown"] = out.get("shown", 0) + 1
        except OSError:
            pass
        return out

    def balance_setting(self, key, name, ov):
        if "Balance." + name in ov:
            return ov["Balance." + name]
        st = self.setting_by_name("Balance." + name)
        return self.value_of(st) if st else None

    def handicap_text(self, key, prof, prior):
        ov = self.overrides.get("char", {}).get(key, {})
        hc = self.balance_setting(key, "handicap", ov)
        try:
            return "%+.2f (set)" % float(hc)
        except (TypeError, ValueError):
            pass
        mode = self.balance_setting(key, "mode", ov)
        if mode != "auto":
            return "off" if mode == "off" else "0 (manual)"
        try:
            strength = float(self.balance_setting(key, "strength", ov))
            mx = float(self.balance_setting(key, "max_handicap", ov))
            mn = max(1.0, float(self.balance_setting(key, "min_rounds", ov)))
            pr = float(ov.get("Balance.prior", prior if prior is not None else 0) or 0)
        except (TypeError, ValueError):
            return "auto"
        w = min(1.0, prof.get("elo_n", 0) / mn)
        h = w * ((prof.get("elo", 1500) - 1500) / 400.0 * strength) + (1 - w) * pr
        return "auto %+.2f" % max(-mx, min(mx, h))

    def scan_refresh(self):
        if not hasattr(self, "scan_list"):
            return
        for i in self.scan_list.get_children():
            self.scan_list.delete(i)
        self.scan_defs = {}
        root = self.folder()
        if os.path.isdir(os.path.join(root, "chars")):
            root = os.path.join(root, "chars")
        if not os.path.isdir(root) and not os.path.isfile(root):
            self.scan_msg.set("Ikemen GO folder not found: set it on the Home tab")
            return
        try:
            defs = aai_scan.find_defs(root)
        except OSError as e:
            self.scan_msg.set(str(e))
            return
        metas = {}
        for d in defs:
            k = aai_scan.char_key(d)
            if os.path.exists(self.scan_file(k)):
                metas[k] = aai_scan.read_scan_meta(self.scan_file(k))
        try:
            self.priors = aai_scan.balance_priors(metas)
        except Exception:          # never let one odd scan file keep the GUI from opening
            self.priors = {}
        for d in defs:
            key = aai_scan.char_key(d)
            label = os.path.basename(os.path.dirname(d)) + "/" + os.path.basename(d)
            if key in self.scan_defs:        # same key as another character (practically impossible now): never overwrite its scan
                dup = "%s__duplicate%d" % (key, len(self.scan_defs) + 1)
                self.scan_defs[dup] = None
                self.scan_list.insert("", "end", iid=dup, values=(label, "SKIPPED: same key as " + os.path.basename(self.scan_defs[key])))
                continue
            self.scan_defs[key] = d
            self.scan_list.insert("", "end", iid=key, values=self.roster_values(key, label, metas.get(key)))
        self.sort_roster(None)
        self.scan_msg.set("%d character(s), %d scanned" % (len(defs), len(metas)))

    def roster_values(self, key, label, meta):
        prof = self.profile_numbers(key)
        ov = self.overrides.get("char", {}).get(key, {})
        if meta is None:
            scan, ai = "not scanned", "?"
        else:
            scan = "scanned" if (meta.get("sv") or 0) >= aai_scan.SCAN_VERSION else "old scan: rescan"
            nai = meta.get("nai")
            ai = "?" if nai is None else ("yes (%d)" % nai if nai else "no")
        est = self.priors.get(key) if hasattr(self, "priors") else None
        rating = "%.0f" % prof["elo"] if "elo" in prof else "-"
        return (label, scan, ai, "" if est is None else "%+.2f" % est, rating, "%d" % prof.get("elo_n", 0),
                self.handicap_text(key, prof, est), ov.get("NativeAI.mode", "(global)"),
                "%d" % prof.get("shown", 0) if prof.get("taught") else "-")

    @staticmethod
    def sort_value(col, text):
        """Sort key for a roster cell: numbers as numbers ("auto +0.25" -> 0.25), "-"/empty below every number."""
        if col in ("char", "status", "ai", "ownai"):
            return (0, str(text).lower())
        m = re.search(r"[-+]?\d+(\.\d+)?", str(text))
        return (1, float(m.group(0))) if m else (0, 0.0)

    def sort_roster(self, col=None, toggle=True):
        if col is None:
            if not self.roster_sort:
                return
            col, desc = self.roster_sort
        else:
            prev = self.roster_sort
            # numbers start highest first (best rating on top), names A-Z; clicking the same title again reverses
            desc = (not prev[1]) if (toggle and prev and prev[0] == col) else col not in ("char", "status", "ai", "ownai")
            self.roster_sort = (col, desc)
        idx = list(self.scan_list["columns"]).index(col)
        rows = []
        for i in self.scan_list.get_children():
            vals = list(self.scan_list.item(i)["values"] or [])
            rows.append((self.sort_value(col, vals[idx] if len(vals) > idx else ""), i))
        num = col not in ("char", "status", "ai", "ownai")
        filled = [r for r in rows if not num or r[0][0] == 1]
        empty = [r for r in rows if num and r[0][0] == 0]      # unrated / no value: always at the bottom
        filled.sort(key=lambda r: r[0], reverse=desc)
        rows = filled + empty
        for pos, (_, i) in enumerate(rows):
            self.scan_list.move(i, "", pos)
        for c, t in self.roster_titles.items():
            self.scan_list.heading(c, text=t + ((" \u25bc" if desc else " \u25b2") if c == col else ""))

    def scan_run(self, defs, progress=None):
        """Scan the given .def files (synchronously). Returns {key: (ok, text)}."""
        out = {}
        gs = aai_scan.GuardedScanner()          # a character that would hang or eat memory is stopped and skipped
        try:
            for d in defs:
                self._scan_one(gs, d, out, progress)
        finally:
            gs.stop()
        return out

    def _scan_one(self, gs, d, out, progress):
        key = aai_scan.char_key(d)
        self.scan_current = key
        try:
            sc = gs.scan(d)
            aai_scan.write_scan(sc, self.scan_file(key))
            out[key] = (True, "%d attack(s), %d special/super" % (len(sc["moves"]), sum(1 for m in sc["moves"] if m["cat"] in ("special", "super"))))
        except Exception as e:  # one broken character never stops the batch
            out[key] = (False, "failed: %s" % e)
        if progress:
            progress(key, out[key])

    def scan_start(self, selected_only):
        if self.scan_busy:
            return
        keys = list(self.scan_list.selection()) if selected_only else list(self.scan_defs)
        if self.scan_only_new.get() and not selected_only:
            keys = [k for k in keys if not os.path.exists(self.scan_file(k))
                    or (aai_scan.read_scan_meta(self.scan_file(k)).get("sv") or 0) < aai_scan.SCAN_VERSION]
        defs = [self.scan_defs[k] for k in keys if self.scan_defs.get(k)]
        if not defs:
            self.scan_msg.set("nothing to scan (every character has an up-to-date scan; untick 'only new characters and old scans' to rescan all)")
            return
        self.scan_busy, results, done = True, {}, []

        def worker():
            self.scan_run(defs, progress=lambda k, r: results.__setitem__(k, r))
            done.append(1)

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            for k, (ok, text) in list(results.items()):
                if self.scan_list.exists(k):
                    v = list(self.scan_list.item(k)["values"])
                    v[1] = text if ok else "FAILED"
                    self.scan_list.item(k, values=v)
            self.scan_msg.set("scanning... %d / %d   (now: %s)" % (len(results), len(defs), getattr(self, "scan_current", "")))
            if done:
                self.scan_busy = False
                failed = sum(1 for r in results.values() if not r[0])
                self.scan_refresh()
                for k, (ok, text) in results.items():   # keep what was found visible after the refresh
                    if self.scan_list.exists(k):
                        v = list(self.scan_list.item(k)["values"])
                        v[1] = text if ok else "FAILED"
                        self.scan_list.item(k, values=v)
                self.scan_msg.set("done: %d scanned, %d failed" % (len(results) - failed, failed))
                self.refresh_home()
            else:
                self.after(250, poll)

        self.after(250, poll)

    def scan_show(self):
        for i in self.scan_moves.get_children():
            self.scan_moves.delete(i)
        sel = self.scan_list.selection()
        if not sel or not self.scan_defs.get(sel[0]):
            return
        ov = self.overrides.get("char", {}).get(sel[0], {})
        self.hc_val.set(ov.get("Balance.handicap", "auto"))
        self.native_val.set(ov.get("NativeAI.mode", "(global)"))
        try:
            with aai_scan.GuardedScanner(time_limit=30) as gs:
                sc = gs.scan(self.scan_defs[sel[0]])
        except Exception as e:
            self.scan_msg.set("could not read: %s" % e)
            return
        self.scan_msg.set("%s   |   %s" % (sel[0], " | ".join(n for n in sc["notes"] if "AI" in n or "found" in n)[:160]))
        for m in sc["moves"]:
            self.scan_moves.insert("", "end", values=(m["id"], m["cat"], m["state"], m["stance"], m["cost"], m.get("su", "?"), m.get("rf", "?"),
                                                      "%.1f%%" % (m["dmg"] * 100), aai_scan.describe(m) + ("  [cancel only]" if m.get("co") else "")))
        if not sc["moves"]:
            self.scan_moves.insert("", "end", values=("(none found)", "", "", "", "", "", "", "", "; ".join(sc["notes"])))

    def selected_keys(self):
        return [k for k in self.scan_list.selection() if self.scan_defs.get(k)]

    def set_char_override(self, key, name, value):
        ov = self.overrides.setdefault("char", {})
        if value is None:
            if key in ov:
                ov[key].pop(name, None)
                if not ov[key]:
                    ov.pop(key)
        else:
            ov.setdefault(key, {})[name] = value
        self.mark_dirty()

    def set_handicap(self):
        keys = self.selected_keys()
        v = self.hc_val.get().strip().lower()
        if not keys:
            self.scan_msg.set("select one or more characters first")
            return
        if v not in ("", "auto"):
            try:
                v = "%.2f" % max(-1.0, min(1.0, float(v)))
            except ValueError:
                messagebox.showerror("Handicap", "Use auto or a number from -1 to 1.")
                return
        for k in keys:
            self.set_char_override(k, "Balance.handicap", None if v in ("", "auto") else v)
        self.after_override_change("handicap set for %d character(s) - press Save" % len(keys))

    def set_native(self):
        keys = self.selected_keys()
        v = self.native_val.get()
        for k in keys:
            self.set_char_override(k, "NativeAI.mode", None if v == "(global)" else v)
        self.after_override_change("own-AI mode set for %d character(s) - press Save" % len(keys))

    def estimate_priors(self):
        pri = getattr(self, "priors", {})
        if not pri:
            messagebox.showinfo("Balance", "Scan at least three characters first.")
            return
        for k, v in pri.items():
            self.set_char_override(k, "Balance.prior", None if abs(v) < 0.01 else "%.2f" % v)
        self.after_override_change("scan estimates stored for %d character(s) as their starting handicap - press Save. "
                                   "Real results take over after Balance.min_rounds rounds." % len(pri))

    def after_override_change(self, msg):
        sel = list(self.scan_list.selection())
        self.scan_refresh()
        for k in sel:
            if self.scan_list.exists(k):
                self.scan_list.selection_add(k)
        if hasattr(self, "chars_tab"):
            self.chars_tab.refresh()
        self.scan_msg.set(msg)

    def forget_rating(self):
        keys = self.selected_keys()
        if not keys or not messagebox.askyesno("Forget rating", "Reset the balance rating of %d character(s) to average?\n(close the game first)" % len(keys)):
            return
        for k in keys:
            self.strip_lines(k, lambda ln: ln.startswith("n elo ") or ln.startswith("n elo_n "))
        self.scan_refresh()

    # ------------------------------------------------------------ players & presets
    def build_players_tab(self):
        nb = ttk.Notebook(self.nb)
        self.nb.add(nb, text="Players & presets")
        self.players_tab = OverrideEditor(
            nb, self, "side",
            "Player 1 and Player 2 separately: give each side its own skill, behavior or custom bundle, and/or override any single "
            "setting. P1 = slots 1,3,5,7 (every team member), P2 = slots 2,4,6,8. 'blacklist' lists moves this side never uses.",
            fixed=["p1", "p2"], extra_keys=["skill", "behavior", "profile", "blacklist", "whitelist", "force_super"])
        nb.add(self.players_tab, text="Player 1 / Player 2")
        self.chars_tab = OverrideEditor(
            nb, self, "char",
            "Settings for one character. Name = the character's key from the Roster (e.g. kfm_kfm) or its lowercase name; * = every "
            "character. The Roster tab writes handicap and own-AI choices here for you.", extra_keys=EXTRA_KEYS, add_label="Character key or name")
        nb.add(self.chars_tab, text="Per character")
        self.skill_tab = OverrideEditor(nb, self, "skill",
                                        "Skill presets: decision quality, reaction and defence. A preset lists only what it changes. "
                                        "Pick one on the Home tab or per player.")
        nb.add(self.skill_tab, text="Skill presets")
        self.behavior_tab = OverrideEditor(nb, self, "behavior", "Play-style presets (aggressive, defensive, dynamic...), independent of skill.")
        nb.add(self.behavior_tab, text="Play-style presets")
        self.profile_tab = OverrideEditor(nb, self, "profile",
                                          "Your own bundles of settings; apply one with Settings -> General -> profile or per player.")
        nb.add(self.profile_tab, text="Custom bundles")
        self.hints_tab = OverrideEditor(
            nb, self, "hints",
            "Resource hints: what a character's own variables are worth (meters, stocks). Add the character's name or key (* = all), "
            "then keys like var.12 with values such as  weight=0.5 cap=3 curve=diminish threshold=3 bonus=0.4", extra_keys=["var.0", "fvar.0"])
        nb.add(self.hints_tab, text="Resource hints")

    # ------------------------------------------------------------ learned data
    def build_data_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Learned data")
        ttk.Label(f, text="What each character has learned. Close the game before changing anything here (it reloads profiles at every new match).",
                  wraplength=980, justify="left").pack(anchor="w", padx=8, pady=6)
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=4)
        ttk.Button(top, text="Refresh", command=self.refresh_profiles).pack(side="left")
        ttk.Button(top, text="Clear combo routes", command=lambda: self.strip_profile(("cr", "cp"), "combo routes")).pack(side="left", padx=(12, 4))
        ttk.Button(top, text="Forget opponents", command=lambda: self.strip_profile(("o", "oq", "om", "or", "ow", "ox"), "opponent knowledge")).pack(side="left")
        ttk.Button(top, text="Forget teaching", command=lambda: self.strip_profile(("tc",), "everything you taught it")).pack(side="left", padx=(12, 4))
        ttk.Button(top, text="Export teaching...", command=self.export_teaching).pack(side="left")
        ttk.Button(top, text="Import teaching...", command=self.import_teaching).pack(side="left", padx=(4, 0))
        ttk.Button(top, text="Reset character", command=self.reset_profile).pack(side="left", padx=(12, 4))
        ttk.Button(top, text="Reset ALL learning", command=lambda: self.reset_profile(all_=True)).pack(side="left")
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=8)
        self.prof_list = tk.Listbox(body, width=36, exportselection=False)
        self.prof_list.pack(side="left", fill="y")
        self.prof_list.bind("<<ListboxSelect>>", lambda e: self.show_profile())
        self.prof_text = tk.Text(body, wrap="none", font=("Courier", 9))
        self.prof_text.pack(side="left", fill="both", expand=True, padx=6)
        self.prof_keys = []
        self.refresh_profiles()

    def profile_keys(self):
        d, base = self.save_dir(), os.path.basename(self.prefix)
        keys = set()
        try:
            for fn in os.listdir(d):
                if fn.startswith(base):
                    for ext in (".txt", ".aai", ".dat"):
                        if fn.endswith(ext):
                            keys.add(fn[len(base):-len(ext)])
        except OSError:
            pass
        keys -= {"status", "faults", "study"}   # log files share the prefix but are not profiles
        return sorted(keys)

    def display_of(self, key):
        t = os.path.join(self.base, self.prefix + key + ".txt")
        try:
            first = open(t, encoding="utf-8", errors="replace").readline()
            name = first.split(":", 1)[1].split("[")[0].strip()
            return "%s  (%s)" % (name, key) if name else key
        except (OSError, IndexError):
            return key

    def refresh_profiles(self):
        if not hasattr(self, "prof_list"):
            return
        self.prof_list.delete(0, "end")
        self.prof_keys = self.profile_keys()
        for k in self.prof_keys:
            self.prof_list.insert("end", self.display_of(k))
        self.prof_text.delete("1.0", "end")

    def show_profile(self):
        sel = self.prof_list.curselection()
        if sel:
            t = os.path.join(self.base, self.prefix + self.prof_keys[sel[0]] + ".txt")
            self.prof_text.delete("1.0", "end")
            self.prof_text.insert("1.0", open(t, encoding="utf-8", errors="replace").read() if os.path.exists(t) else "(no report yet)")

    def selected_profile(self):
        sel = self.prof_list.curselection()
        if not sel:
            self.status.set("Select a character first")
            return None
        return self.prof_keys[sel[0]]

    def export_teaching(self, dest=None):
        """Write a character's taught examples to a .teach file (to share, or to keep before a reset)."""
        key = self.selected_profile()
        if not key:
            return
        src = os.path.join(self.base, self.prefix + key + ".aai")
        lines = []
        if os.path.exists(src):
            with open(src, encoding="utf-8", errors="replace") as f:
                lines = [ln.rstrip("\n") for ln in f if ln.startswith("tc ")]
        if not lines:
            messagebox.showinfo("Export teaching", "Nothing taught to %s yet: play it yourself (Teach.mode = auto) first." % key)
            return
        dest = dest or filedialog.asksaveasfilename(defaultextension=".teach", initialfile=key + ".teach",
                                                    filetypes=[("Taught examples", "*.teach"), ("All files", "*.*")])
        if not dest:
            return
        with open(dest, "w", encoding="utf-8", newline="\n") as f:
            f.write("AAITEACH1 %s\n" % key)
            f.write("\n".join(lines) + "\n")
        self.status.set("Exported %d taught example(s) of %s" % (len(lines), key))

    def import_teaching(self, src=None):
        """Add the examples in a .teach file to the selected character (close the game first)."""
        key = self.selected_profile()
        if not key:
            return
        src = src or filedialog.askopenfilename(filetypes=[("Taught examples", "*.teach"), ("All files", "*.*")])
        if not src:
            return
        with open(src, encoding="utf-8", errors="replace") as f:
            lines = [ln.rstrip("\n") for ln in f if ln.startswith("tc ")]
        if not lines:
            messagebox.showerror("Import teaching", "No taught examples in that file.")
            return
        dst = os.path.join(self.base, self.prefix + key + ".aai")
        new = not os.path.exists(dst)
        with open(dst, "a", encoding="utf-8", newline="\n") as f:
            if new:
                f.write("AAI3\n")
            f.write("\n".join(lines) + "\n")
        self.status.set("Imported %d taught example(s) into %s (the game keeps up to Teach.max_cases)" % (len(lines), key))
        self.refresh_profiles()

    def reset_profile(self, all_=False):
        keys = list(self.prof_keys)
        if not all_:
            sel = self.prof_list.curselection()
            keys = [keys[sel[0]]] if sel else []
        if keys and messagebox.askyesno("Reset learning", "Delete learned data for %d character(s)?" % len(keys)):
            for k in keys:
                for ext in (".txt", ".aai", ".dat", ".aai.tmp", ".aai.bad", ".txt.tmp"):   # the .scan file is kept: it is not learned data
                    p = os.path.join(self.base, self.prefix + k + ext)
                    if os.path.exists(p):
                        os.remove(p)
            self.refresh_profiles()

    def strip_lines(self, key, drop):
        path = os.path.join(self.base, self.prefix + key + ".aai")
        if not os.path.exists(path):
            return 0
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
        keep = [ln for ln in lines if not drop(ln)]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(keep))
        return len(lines) - len(keep)

    def strip_profile(self, tags, what):
        sel = self.prof_list.curselection()
        if not sel:
            self.status.set("Select a character first")
            return
        key = self.prof_keys[sel[0]]
        if not os.path.exists(os.path.join(self.base, self.prefix + key + ".aai")):
            messagebox.showinfo("Learned data", "No .aai profile for this character yet.")
            return
        if not messagebox.askyesno("Learned data", "Remove %s from %s?" % (what, key)):
            return
        n = self.strip_lines(key, lambda ln: ln.split(" ", 1)[0] in tags)
        self.status.set("Removed %d line(s) of %s from %s" % (n, what, key))

    def on_tab(self, _e):
        try:
            t = self.nb.tab(self.nb.select(), "text")
            if t == "Learned data":
                self.refresh_profiles()
            elif t == "Logs":
                self.refresh_status()
            elif t == "Home":
                self.refresh_home()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ logs
    LOGS = (("Status", "status.txt"), ("Faults", "faults.log"), ("Round log", "rounds.csv"), ("Simulator", "simulate.log"), ("Study log", "study.log"))
    LOG_HELP = {"Status": "Every player slot, why it is or is not learning, its rating and handicap, and each profile's last save.",
                "Faults": "Errors and failed saves. Send this file (with Status) when reporting a problem.",
                "Round log": "One line per round: KO or time-out, length, attacks, hits, blocks, throws.",
                "Simulator": "Reports from the Simulate tab.",
                "Study log": "Every decision with its top candidates (needs Settings -> General -> study log)."}

    def build_status_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Logs")
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=6)
        self.log_choice = tk.StringVar(value="Status")
        for label, _ in self.LOGS:
            ttk.Radiobutton(top, text=label, value=label, variable=self.log_choice, command=self.refresh_status).pack(side="left", padx=4)
        ttk.Button(top, text="Refresh", command=self.refresh_status).pack(side="left", padx=10)
        ttk.Button(top, text="Clear this log", command=self.clear_log).pack(side="left")
        self.log_help = tk.StringVar()
        ttk.Label(f, textvariable=self.log_help, foreground="#555").pack(anchor="w", padx=8)
        self.log_text = tk.Text(f, wrap="none", font=("Courier", 9))
        self.log_text.pack(fill="both", expand=True, padx=8, pady=6)
        self.refresh_status()

    def log_path(self):
        return os.path.join(self.save_dir(), "adaptive_ai_" + dict(self.LOGS)[self.log_choice.get()])

    def refresh_status(self):
        p = self.log_path()
        self.log_help.set(self.LOG_HELP.get(self.log_choice.get(), ""))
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

    # ------------------------------------------------------------ simulate
    def build_simulate_tab(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="Simulate")
        ttk.Label(f, text="Plays real CPU-vs-CPU matches in Ikemen GO (the folder on the Home tab) and reports how rounds end per character. "
                          "Every match also trains the AI and updates the balance ratings. 'Tune' suggests settings for characters whose "
                          "rounds keep running out the clock; 'Apply' writes them to the config and repeats up to 'Cycles' times.",
                  wraplength=980, justify="left").pack(anchor="w", padx=8, pady=6)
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
            ttk.Entry(g, textvariable=self.sim[k], width=34 if k == "pairs" else 28).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=(0, 16), sticky="w")
        o = ttk.Frame(f)
        o.pack(fill="x", padx=8, pady=4)
        self.sim_flags = {k: tk.IntVar(value=v) for k, v in dict(fast=0, tune=1, apply=0, nosound=1).items()}
        for k, lab in (("fast", "Fast (-speedtest)"), ("nosound", "No sound"), ("tune", "Tune"), ("apply", "Apply to config")):
            ttk.Checkbutton(o, text=lab, variable=self.sim_flags[k]).pack(side="left", padx=(0, 12))
        ttk.Button(o, text="Pairs from Roster selection (everyone vs everyone)", command=self.pairs_from_roster).pack(side="left", padx=12)
        b = ttk.Frame(f)
        b.pack(fill="x", padx=8, pady=4)
        self.sim_btn = ttk.Button(b, text="Run simulation", command=lambda: self.run_simulate(False))
        self.sim_btn.pack(side="left")
        ttk.Button(b, text="Summarise round log", command=lambda: self.run_simulate(True)).pack(side="left", padx=6)
        ttk.Button(b, text="Stop", command=self.stop_simulate).pack(side="left")
        self.sim_text = tk.Text(f, wrap="none", font=("Courier", 9), height=18)
        self.sim_text.pack(fill="both", expand=True, padx=8, pady=6)
        self.sim_proc = None

    def pairs_from_roster(self):
        keys = self.selected_keys() if hasattr(self, "scan_list") else []
        if len(keys) < 2:
            messagebox.showinfo("Simulate", "Select two or more characters in the Roster tab first (Ctrl/Shift-click).")
            return
        names = []
        for k in keys:
            d = self.scan_defs[k]
            folder, fn = os.path.basename(os.path.dirname(d)), os.path.basename(d)
            names.append(folder if fn[:-4].lower() == folder.lower() else folder + "/" + fn)
        pairs = ["%s:%s" % (a, b) for i, a in enumerate(names) for b in names[i + 1:]]
        self.sim["pairs"].set(",".join(pairs))
        self.status.set("%d pair(s) from %d characters" % (len(pairs), len(names)))

    def simulate_cmd(self, report):
        folder = self.folder()
        v = {k: x.get().strip() for k, x in self.sim.items()}
        cmd = [sys.executable, "-u", os.path.join(TOOLS, "simulate.py"), folder]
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
        if self.sim_proc and self.sim_proc.poll() is None:
            messagebox.showinfo("Simulate", "A simulation is already running.")
            return
        if self.sim_flags["apply"].get() and self.dirty:
            if not messagebox.askyesno("Simulate", "Apply will change adaptive_ai.cfg. Save your unsaved changes first?"):
                return
            self.save()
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
                        applied = self.sim_flags["apply"].get() and not report
                        self.status.set("Simulation finished" + (" - adaptive_ai.cfg was updated and reloaded" if applied else ""))
                        if applied:
                            self.load()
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

    # ------------------------------------------------------------ save
    def save(self):
        values = {(s.section, s.key): self.value_of(s) for s in self.settings}
        aai_cfg.write_settings(values, self.overrides, self.cfg_path)
        self.dirty = False
        self.update_title()
        self.status.set("Saved %s. Changes apply at the start of the next match." % self.cfg_path)


if __name__ == "__main__":
    App().mainloop()
