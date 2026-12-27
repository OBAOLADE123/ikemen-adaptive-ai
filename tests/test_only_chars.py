"""Only some characters (v4.2): General.only_chars, General.skip_chars, NativeAI.mode = off.
Run: python tests/test_only_chars.py

Asked on the Discord (Pedro Andrade): can the Adaptive AI be set to specific characters only instead of the whole roster?
A character left out must be left completely alone: its own AI flags untouched, no buttons from us, no brain, no profile.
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


slot = None


def setup(extra):
    global slot
    e = Env(cfg_extra=extra)
    slot = e.L.eval("function(pn) local s = package.loaded['external.adaptive_ai.engine'].slots[pn] "
                    "return s and s.brain ~= nil, s and s.kind, s and s.why end")
    e.set_slots([dict(pn=1, name="Kung Fu Man", ai=8, **{"def": "chars/kfm/kfm.def"}),
                 dict(pn=2, name="Batman", ai=8, **{"def": "chars/Batman/Batman.def"})])
    e.G.RS = 2
    e.step(40)
    return e


def taken(e, pn):
    b, kind, why = slot(pn)
    return bool(b) and kind == "ai"


def alone(e, pn):
    b, kind, why = slot(pn)
    m = e.maps(pn)
    return (not b) and kind is None and m.get("aai_noai", 0) == 0 and m.get("aai_on", 0) in (0, None), why


# default: everyone
e = setup("")
check(taken(e, 1) and taken(e, 2), "empty lists: both characters are played by the Adaptive AI")

# only_chars by folder name, any case
e = setup("[General]\nonly_chars = KFM\n")
a, why = alone(e, 2)
check(taken(e, 1), "only_chars = KFM: Kung Fu Man (chars/kfm) is played")
check(a, "... Batman is left completely alone (no brain, own AI not switched off, no buttons): %s" % why)
check("only_chars" in str(why), "... and the status file says why: %s" % why)
e.round_flow(won_by_side1=True)
e.drain()
check(not any("batman" in f for f in e.files()), "... nothing is saved for Batman: %s" % e.files())

# only_chars by name, folder/def, list with spaces
e = setup("[General]\nonly_chars = Batman/Batman.def , kung fu man\n")
check(taken(e, 1) and taken(e, 2), "only_chars by folder/def and by name, comma list with spaces: both played")

# skip_chars wins over only_chars
e = setup("[General]\nonly_chars = kfm, batman\nskip_chars = chars/Batman\n")
check(taken(e, 1) and alone(e, 2)[0], "skip_chars = chars/Batman: Batman left alone even though only_chars names him")

# per character: NativeAI.mode = off, also as a whitelist through [char:*]
e = setup("[char:batman]\nNativeAI.mode = off\n")
check(taken(e, 1) and alone(e, 2)[0], "[char:batman] NativeAI.mode = off: Batman left alone")
e = setup("[char:*]\nNativeAI.mode = off\n[char:kung fu man]\nNativeAI.mode = suppress\n")
check(taken(e, 1) and alone(e, 2)[0], "[char:*] off + [char:kung fu man] suppress: only Kung Fu Man is played")

print()
print("%d/%d passed" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
