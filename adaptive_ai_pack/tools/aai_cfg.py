"""Adaptive AI - config model shared by the GUI, installer and tests.

The annotated adaptive_ai.cfg is the single source of truth. Every setting is
preceded by a ';' comment that may carry  @range MIN MAX  or  @choices a|b|c
so the GUI can build the right widget without a separate schema file.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPECIAL = ("char:", "opponent:", "side:", "profile:", "skill:", "behavior:", "hints:")
OBSOLETE = ("speech",)   # removed features: dropped from old configs, never shown
OBSOLETE_KEYS = {("tag", "system"), ("tag", "assists")}   # settings that no longer exist (addtag v3.19.3, assists v3.19.4)
SECTION_RE = re.compile(r"^\[(.+?)\]\s*$")
KEY_RE = re.compile(r"^([A-Za-z0-9_.]+)\s*=\s*(.*?)\s*$")


class Setting:
    def __init__(self, section, key, value, desc, lo=None, hi=None, choices=None, is_int=False, comment=""):
        self.comment = comment
        self.is_int = is_int
        self.section, self.key, self.value = section, key, value
        self.desc, self.lo, self.hi, self.choices = desc, lo, hi, choices

    @property
    def kind(self):
        if self.choices:
            return "choice"
        if self.lo is not None:
            return "int" if self.is_int else "float"
        if self.value in ("0", "1") and not self.choices:
            return "bool"
        return "text"

    def coerce(self):
        k = self.kind
        try:
            if k in ("int", "bool"):
                return int(float(self.value))
            if k == "float":
                return float(self.value)
        except ValueError:
            pass
        return self.value


def _strip_tags(text):
    lo = hi = None
    choices = None
    is_int = "@int" in text
    m = re.search(r"@range\s+(-?[\d.]+)\s+(-?[\d.]+)", text)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
    m = re.search(r"@choices\s+([\w|]+)", text)
    if m:
        choices = m.group(1).split("|")
    return re.sub(r"\s*@(range\s+\S+\s+\S+|choices\s+\S+|int\b)", "", text).strip(), lo, hi, choices, is_int


def load_settings(path=None):
    """Return (ordered list of Setting, list of raw lines after the Macros/override area)."""
    path = path or os.path.join(ROOT, "adaptive_ai.cfg")
    section, pending = None, ""
    out = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            s = line.strip()
            m = SECTION_RE.match(s)
            if m:
                section, pending = m.group(1), ""
                continue
            if section and section.lower() in OBSOLETE:
                continue
            if s.startswith(";"):
                if section and not s.startswith(";   ") and not s.startswith("; ["):
                    pending = s[1:].strip()
                continue
            m = KEY_RE.match(s)
            if m and section and (section.lower(), m.group(1).lower()) in OBSOLETE_KEYS:
                pending = ""
                continue
            if m and section and not section.lower().startswith(SPECIAL):
                desc, lo, hi, ch, ii = _strip_tags(pending)
                out.append(Setting(section, m.group(1), m.group(2), desc, lo, hi, ch, ii, pending))
                pending = ""
    return out


def load_overrides(path=None):
    """Parse the special sections -> {"char": {name: {key: value}}, "side": {...}, "profile": {...}}."""
    path = path or os.path.join(ROOT, "adaptive_ai.cfg")
    res = {"char": {}, "side": {}, "profile": {}, "skill": {}, "behavior": {}, "hints": {}, "opponent": {}}
    cur = None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            s = raw.strip()
            if not s or s.startswith((";", "#")):
                continue
            m = SECTION_RE.match(s)
            if m:
                name = m.group(1)
                kind, _, rest = name.partition(":")
                cur = None
                if kind.lower() in res and rest:
                    cur = (kind.lower(), rest.strip().lower())
                    res[cur[0]].setdefault(cur[1], {})
                continue
            m = KEY_RE.match(s)
            if m and cur is not None:
                res[cur[0]][cur[1]][m.group(1)] = re.sub(r"\s+[;#].*$", "", m.group(2))
    return res


def write_settings(values, overrides=None, path=None):
    """Rewrite adaptive_ai.cfg in place: values = {(section, key): str}. Keeps every comment on the
    normal sections; char/side/profile sections are regenerated from `overrides`."""
    path = path or os.path.join(ROOT, "adaptive_ai.cfg")
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    out, section, skipping = [], None, False
    for line in lines:
        s = line.strip()
        m = SECTION_RE.match(s)
        if m:
            section = m.group(1)
            skipping = section.lower().startswith(SPECIAL)
        if skipping:
            continue
        m = KEY_RE.match(s)
        if m and section and (section, m.group(1)) in values:
            line = "%s = %s" % (m.group(1), values[(section, m.group(1))])
        out.append(line)
    # remove the banner comments that introduced the (now regenerated) special sections
    while out and (out[-1] == "" or out[-1].startswith(";")):
        out.pop()
    text = "\n".join(out) + "\n"
    overrides = overrides or {}
    banners = {
        "skill": "skill presets (General.skill or per side)",
        "behavior": "behavior presets (General.behavior or per side)",
        "hints": "character resource hints",
        "profile": "custom setting bundles (General.profile or per side)",
        "side": "per-player settings: [side:p1] = slots 1,3,5,7   [side:p2] = slots 2,4,6,8",
        "char": "per-character overrides (name = lowercase character name or folder_file key)",
        "opponent": "settings used against a specific opponent",
    }
    for kind in ("skill", "behavior", "profile", "side", "hints", "char", "opponent"):
        items = {k: v for k, v in overrides.get(kind, {}).items() if v}
        if not items:
            continue
        text += "\n; ===================== %s ======================\n" % banners[kind]
        for name in sorted(items):
            text += "\n[%s:%s]\n" % (kind, name)
            for k, v in items[name].items():
                text += "%s = %s\n" % (k, v)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# (section, key) -> a previous shipped default that has since changed
OLD_DEFAULTS = {("breaker", "min_hits"): "4", ("breaker", "chance"): "0.5", ("breaker", "hold_frames"): "10",
                ("tag", "cooldown"): "8", ("tag", "explore"): "0.15"}


REFRESH_COMMENTS = ("tag",)


def _comment_blocks(lines):
    """{(section, key): [comment lines right above it]}"""
    out, sect, block = {}, None, []
    for ln in lines:
        st = ln.strip()
        m = SECTION_RE.match(st)
        if m:
            sect, block = m.group(1).lower(), []
            continue
        if st.startswith(";"):
            block.append(ln)
            continue
        mk = KEY_RE.match(st)
        if mk and sect:
            out[(sect, mk.group(1).lower())] = block
        block = []
    return out


def _refresh_comments(lines, default_path, sections):
    with open(default_path, encoding="utf-8") as f:
        want = _comment_blocks(f.read().split("\n"))
    out, sect, block, changed = [], None, [], set()
    for ln in lines:
        st = ln.strip()
        m = SECTION_RE.match(st)
        if m:
            out += block
            sect, block = m.group(1).lower(), []
            out.append(ln)
            continue
        if st.startswith(";"):
            block.append(ln)
            continue
        mk = KEY_RE.match(st)
        if mk and sect in sections and (sect, mk.group(1).lower()) in want:
            new = want[(sect, mk.group(1).lower())]
            if [b.strip() for b in new] != [b.strip() for b in block]:
                block = list(new)
                changed.add(sect)
        out += block
        block = []
        out.append(ln)
    out += block
    return out, changed


def upgrade_cfg(user_path, default_path):
    """Add settings / sections / profiles that exist in the shipped default but not in the user's cfg.
    The user's own values and comments are never touched. Returns a list of what was added."""
    have = {(x.section.lower(), x.key.lower()) for x in load_settings(user_path)}
    with open(user_path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    added = []
    # drop sections of features that no longer exist (keeps the comment block that precedes each header)
    kept, skip, removed = [], False, []
    for ln in lines:
        m = SECTION_RE.match(ln.strip())
        if m:
            skip = m.group(1).lower() in OBSOLETE
            if skip:
                removed.append(m.group(1))
        if not skip:
            kept.append(ln)
    if removed:
        lines = kept
        added.extend("removed [%s]" % r for r in removed)
    # single obsolete settings, with the comment lines right above them
    kept, sect, drop = [], None, []
    for ln in lines:
        m = SECTION_RE.match(ln.strip())
        if m:
            sect = m.group(1).lower()
        mk = KEY_RE.match(ln.strip())
        if mk and sect and (sect, mk.group(1).lower()) in OBSOLETE_KEYS:
            while kept and kept[-1].strip().startswith(";"):
                kept.pop()
            drop.append("%s.%s" % (sect, mk.group(1).lower()))
            continue
        kept.append(ln)
    if drop:
        lines = kept
        added.extend("removed %s" % d for d in drop)
    # sections whose explanations were rewritten: the comment block above each setting is replaced by the shipped one
    # (the user's values stay). [Tag]: v3.19.3 / 3.19.4 removed addtag and assists, the old text still mentioned them.
    lines, refreshed = _refresh_comments(lines, default_path, REFRESH_COMMENTS)
    if refreshed:
        added.append("updated the explanations in [%s]" % ", ".join(sorted(refreshed)))

    # defaults that changed between versions: a value still equal to the old shipped default was never chosen by the
    # user, so it moves to the new default (anything else is left alone)
    newdef = {(x.section.lower(), x.key.lower()): x.value for x in load_settings(default_path)}
    sect = None
    for i, ln in enumerate(lines):
        m = SECTION_RE.match(ln.strip())
        if m:
            sect = m.group(1).lower()
            continue
        mk = KEY_RE.match(ln.strip())
        if not mk or sect is None:
            continue
        key = (sect, mk.group(1).lower())
        old = OLD_DEFAULTS.get(key)
        if old is not None and ln.split("=", 1)[1].split(";")[0].strip() == old and key in newdef and newdef[key] != old:
            lines[i] = ln.split("=", 1)[0] + "= " + newdef[key]
            added.append("%s.%s %s -> %s (new default)" % (key[0], key[1], old, newdef[key]))

    def header_index(section):
        for i, ln in enumerate(lines):
            m = SECTION_RE.match(ln.strip())
            if m and m.group(1).lower() == section.lower():
                return i
        return None

    def first_special():
        for i, ln in enumerate(lines):
            m = SECTION_RE.match(ln.strip())
            if m and m.group(1).lower().startswith(SPECIAL):
                while i > 0 and (lines[i - 1].strip() == "" or lines[i - 1].lstrip().startswith(";")):
                    i -= 1  # keep the banner comment with its section
                return i
        return len(lines)

    with open(default_path, encoding="utf-8") as f:
        full = _comment_blocks(f.read().split("\n"))
    for st in load_settings(default_path):
        if (st.section.lower(), st.key.lower()) in have:
            continue
        # the whole explanation above the setting, as shipped (only its last line was copied before v4.1)
        cm = full.get((st.section.lower(), st.key.lower())) or (["; " + st.comment] if st.comment else [])
        block = list(cm) + ["%s = %s" % (st.key, st.value)]
        idx = header_index(st.section)
        if idx is None:
            at = first_special()
            lines[at:at] = ["", "[%s]" % st.section] + block
        else:
            j, last = idx + 1, idx
            while j < len(lines) and not SECTION_RE.match(lines[j].strip()):
                if KEY_RE.match(lines[j].strip()):
                    last = j
                j += 1
            lines[last + 1:last + 1] = block
        added.append("%s.%s" % (st.section, st.key))
    user_ov, def_ov = load_overrides(user_path), load_overrides(default_path)
    for kind in ("skill", "behavior", "profile"):
        for name, kv in def_ov[kind].items():
            if name not in user_ov[kind]:
                while lines and lines[-1].strip() == "":
                    lines.pop()
                lines += ["", "[%s:%s]" % (kind, name)] + ["%s = %s" % (k, v) for k, v in kv.items()]
                added.append("%s:%s" % (kind, name))
    if added:
        with open(user_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines).rstrip("\n") + "\n")
    return added


def _lua_val(v):
    if re.fullmatch(r"-?\d+(\.\d+)?", v):
        return v
    return '"%s"' % v.replace("\\", "\\\\").replace('"', '\\"')


def generate_defaults(cfg_path=None, out_path=None):
    """Emit external/adaptive_ai/defaults.lua from the shipped cfg."""
    cfg_path = cfg_path or os.path.join(ROOT, "adaptive_ai.cfg")
    out_path = out_path or os.path.join(ROOT, "external", "adaptive_ai", "defaults.lua")
    secs = {}
    for st in load_settings(cfg_path):
        secs.setdefault(st.section.lower(), []).append(st)
    lines = ["-- GENERATED by tools/aai_cfg.py from adaptive_ai.cfg. Do not edit by hand.", "return {"]
    for sec, items in secs.items():
        lines.append("\t%s = {" % sec)
        for st in items:
            lines.append("\t\t%s = %s," % (st.key.lower(), _lua_val(st.value)))
        lines.append("\t},")
    lines.append("}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


if __name__ == "__main__":
    print("wrote", generate_defaults())
    sys.exit(0)
