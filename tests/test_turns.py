"""Turns mode (v4.1): each member of a team plays with its own profile.
Run: python tests/test_turns.py

Report (MP, Discord): in Turns mode every member of a team used the profile of the team's first character - the GUI
showed "slot 1 p1 Godzilla key=mtg_mtg" - and its AI settings too, so every match past the first characters played and
learned with the wrong profile. Tag mode was right.

Why: a character's profile key comes from its .def, found through the select screen's list (start.p[side].t_selected)
by player number. The select screen numbers a team 1, 3, 5... (2, 4, 6...) in every mode, but in Turns every member
plays as the team's first player, one after another - so player 1 always found member 1. Now the member is the one on
the list whose select-screen name (getCharName: displayname, else name) is the name of the character playing.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ikemen_stub import Env

OK = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    OK.append(bool(c))


MTG = dict(name="MTG", def_="chars/MTG/MTG.def")
GOD = dict(name="Godzilla", def_="chars/GodzillaEvolved/Godzilla.def")
SKULL = dict(name="Skull", def_="chars/Skull/Skull_AI.def")
SEIA = dict(name="seia", def_="chars/seia/seia.def")


def entry(c, pn, playing=None, **kw):
    d = dict(pn=pn, name=c["name"], ai=8, **kw)
    d["def"] = c["def_"]
    if playing is None:
        d["sel_only"] = True
    else:
        d["selpn"], d["pn"] = pn, playing
    return d


e = Env()
eng = e.L.eval("package.loaded['external.adaptive_ai.engine']")
slot = e.L.eval("function(pn) local s = package.loaded['external.adaptive_ai.engine'].slots[pn] "
                "return s and s.idkey, s and s.brain and s.brain.p.key end")
_ident = e.L.eval("function(pn, n) player(pn) return (package.loaded['external.adaptive_ai.engine'].identity_raw(pn, n)) end")


def ident(pn, n):
    r = _ident(pn, n)
    return r[0] if isinstance(r, tuple) else r

# round 1: the first members are out (MTG for P1's team, Skull for P2's)
e.set_slots([entry(MTG, 1, playing=1), entry(GOD, 3), entry(SKULL, 2, playing=2), entry(SEIA, 4)])
check(ident(1, "MTG") == "mtg_mtg" and ident(2, "Skull") == "skull_skull_ai", "round 1: the first members' own keys")
e.G.RS = 2
e.step(30)
check(slot(1) == ("mtg_mtg", "mtg_mtg") and slot(2) == ("skull_skull_ai", "skull_skull_ai"),
      "... and their own profiles: %s %s" % (slot(1), slot(2)))
e.round_flow(won_by_side1=False)

# round 2: MTG lost - Godzilla comes out, as player 1 (its select-screen number is 3)
e.set_slots([entry(MTG, 1), entry(GOD, 3, playing=1), entry(SKULL, 2, playing=2), entry(SEIA, 4)])
check(ident(1, "Godzilla") == "godzillaevolved_godzilla",
      "round 2: player 1 is Godzilla now, found by its name, not member 1 (was mtg_mtg): %s" % ident(1, "Godzilla"))
e.G.RS = 2
e.step(30)
check(slot(1) == ("godzillaevolved_godzilla", "godzillaevolved_godzilla"),
      "the slot switches to Godzilla's own profile (the GUI showed key=mtg_mtg): %s" % (slot(1),))
check(slot(2) == ("skull_skull_ai", "skull_skull_ai"), "the other team keeps its member: %s" % (slot(2),))
e.round_flow(won_by_side1=True)
e.drain()
check("adaptive_ai_mtg_mtg.aai" in " ".join(e.files()) and "adaptive_ai_godzillaevolved_godzilla" in " ".join(e.files()),
      "both members' rounds are saved under their own names: %s" % [f for f in e.files() if f.endswith(".aai")])

# round 3: Skull lost - seia comes out as player 2
e.set_slots([entry(MTG, 1), entry(GOD, 3, playing=1), entry(SKULL, 2), entry(SEIA, 4, playing=2)])
e.G.RS = 2
e.step(30)
check(slot(2) == ("seia_seia", "seia_seia"), "P2's second member gets its own profile too (was skull_skull_ai): %s"
      % (slot(2),))

# a select-screen name that is the character's displayname, not its name
e.set_slots([entry(dict(name="DJ ReShia", def_="chars/DJReShia_CamrenSp/DJReShia.def"), 1, playing=1, selname="DJ ReShia"),
             entry(dict(name="Reshia", def_="chars/x/reshia.def"), 3), entry(SKULL, 2, playing=2)])
e.L.execute("STATE[1].displayName = 'DJ ReShia'; function displayName() return STATE[CUR].displayName end")
e.L.execute("STATE[1].name = 'DJReShia_internal'")
check(ident(1, "DJReShia_internal") == "djreshia_camrensp_djreshia", "found by its displayname as well: %s" %
      ident(1, "DJReShia_internal"))

# Tag / single matches are unchanged: the select-screen number is the player number
e.set_slots([entry(MTG, 1, playing=1), entry(GOD, 3, playing=3), entry(SKULL, 2, playing=2)])
check(ident(3, "Godzilla") == "godzillaevolved_godzilla" and ident(1, "MTG") == "mtg_mtg", "Tag: unchanged")
# two members with the same name: the player number decides, as before
e.set_slots([entry(dict(name="Kung Fu Man", def_="chars/kfm/kfm.def"), 1, playing=1),
             entry(dict(name="Kung Fu Man", def_="chars/kfm720/kfm720.def"), 3, playing=3), entry(SKULL, 2, playing=2)])
check(ident(3, "Kung Fu Man") == "kfm720_kfm720" and ident(1, "Kung Fu Man") == "kfm_kfm",
      "same name twice in a Tag team: each by its player number")
# a name the list does not have (a character that renames itself): the old way
e.set_slots([entry(MTG, 1, playing=1), entry(GOD, 3), entry(SKULL, 2, playing=2)])
check(ident(1, "MTG (Awakened)") == "mtg_mtg", "a name the select screen does not know: the player number, as before")

print("\n%d/%d passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
