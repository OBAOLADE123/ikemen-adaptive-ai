"""Python (lupa, Lua 5.1) wrapper around tests/ikemen_stub.lua."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim
from lupa.lua51 import LuaRuntime

HERE = os.path.dirname(os.path.abspath(__file__))


class Env:
    def __init__(self, cfg_extra="", cfg_base=None):
        self.tmp = tempfile.mkdtemp()
        self.L = LuaRuntime(unpack_returned_tuples=True)
        L = self.L
        L.execute("package.path = '%s/?.lua;' .. package.path" % sim.ROOT)
        L.execute(open(os.path.join(HERE, "ikemen_stub.lua"), encoding="utf-8").read())
        cfg = open(os.path.join(sim.ROOT, "adaptive_ai.cfg"), encoding="utf-8").read() if cfg_base is None else cfg_base
        cfg = cfg.replace("data_prefix = save/adaptive_ai_", "data_prefix = %s/adaptive_ai_" % self.tmp) + "\n" + cfg_extra
        self.cfgpath = os.path.join(self.tmp, "adaptive_ai.cfg")
        open(self.cfgpath, "w", encoding="utf-8").write(cfg)
        L.execute("""
          local U = require('external.adaptive_ai.util')
          local real = U.read_file
          U.read_file = function(p) if p == 'adaptive_ai.cfg' then return real('%s') end return real(p) end
        """ % self.cfgpath.replace("\\", "/"))
        L.execute("dofile('%s/external/mods/adaptive_ai.lua')" % sim.ROOT)
        self.G = L.globals()
        self.hook = L.eval("HOOKS['adaptive_ai']")
        self._set = L.eval("STUB.set_slots")
        self._step = L.eval("STUB.step")
        self._round = L.eval("STUB.round_end")

    def set_slots(self, slots, movelists=None):
        out = []
        for sl in slots:
            d = dict(sl)
            if "def" not in d:
                d["def"] = "chars/x/x.def"
            if movelists and sl["pn"] in movelists:
                d["movelist"] = movelists[sl["pn"]]
            out.append(self.L.table_from(d, recursive=True))
        self._set(self.L.table_from(out))

    def step(self, n=1):
        self._step(n)

    def maps(self, pn):
        m = self.G.MAPS[pn]
        return {k: m[k] for k in m.keys()} if m else {}

    def files(self, ext=None):
        skip = ("adaptive_ai_status.txt", "adaptive_ai_faults.log", "adaptive_ai_study.log", "adaptive_ai_rounds.csv", "adaptive_ai_rounds.csv.old")
        fl = sorted(f for f in os.listdir(self.tmp) if f.startswith("adaptive_ai_") and f not in skip and not f.endswith(".tmp"))
        return [f for f in fl if ext is None or f.endswith(ext)]

    def drain(self):
        self.L.execute("package.loaded['external.adaptive_ai.engine'].drain()")

    def round_flow(self, won_by_side1=True, frames=12):
        self._round(won_by_side1, frames)
        self.drain()  # saves run in the background; the tests wait for them
