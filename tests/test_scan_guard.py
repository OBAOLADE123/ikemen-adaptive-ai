"""A character whose scan hangs or eats memory is stopped and skipped; the rest of the roster still gets scanned."""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import aai_scan as S  # noqa: E402

ok = []


def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m, flush=True)
    ok.append(bool(c))


FIX = os.path.join(HERE, "fixtures")
src = next(os.path.join(FIX, d) for d in sorted(os.listdir(FIX)) if os.path.isdir(os.path.join(FIX, d))
           and any(f.endswith(".def") for f in os.listdir(os.path.join(FIX, d))))
tmp = tempfile.mkdtemp()
try:
    chars = os.path.join(tmp, "chars")
    os.makedirs(os.path.join(tmp, "save"))
    for name in ("Alpha", "hang_me", "Zed", "eat_memory", "beta"):
        shutil.copytree(src, os.path.join(chars, name))
    # a fake worker: scans normally, but sleeps forever on 'hang_me' and grows its memory on 'eat_memory'
    fake = os.path.join(tmp, "fake_worker.py")
    open(fake, "w").write('''import sys, time, base64
sys.path.insert(0, %r)
import aai_scan
real = aai_scan.scan_character
def fake(p):
    if "hang_me" in p:
        while True:
            time.sleep(0.05)
    if "eat_memory" in p:
        hog = []
        while True:
            hog.append(bytearray(20 * 1024 * 1024))
            time.sleep(0.01)
    return real(p)
aai_scan.scan_character = fake
if "--no-rlimit" in sys.argv:          # what Windows does: no hard cap in the worker, the parent watches its memory
    import resource
    resource.setrlimit = lambda *a: None
aai_scan.worker_main(float(sys.argv[-1]))
''' % os.path.join(os.path.dirname(HERE), "tools"))

    defs = S.find_defs(tmp)
    names = [os.path.basename(os.path.dirname(d)) for d in defs]
    check(names == ["Alpha", "beta", "eat_memory", "hang_me", "Zed"], "characters are scanned in Explorer's order, ignoring case (%s)" % names)

    seen = []
    orig = S.GuardedScanner.__init__

    def init(self, time_limit=None, memory_mb=None):
        orig(self, 3 if time_limit is None else time_limit, 300)
        self.cmd = [sys.executable, fake]
    S.GuardedScanner.__init__ = init
    t = time.time()
    logs = []
    res = S.scan_all(tmp, os.path.join(tmp, "save"), log=logs.append, live=seen.append, time_limit=3)
    el = time.time() - t
    S.GuardedScanner.__init__ = orig
    by = {os.path.basename(os.path.dirname(r["def_path"])): r for r in res}
    check(seen and len(seen) == 5, "each character is announced before its scan starts")
    check(by["hang_me"]["scan"] is None and "longer than 3 s" in by["hang_me"]["error"], "a hanging scan is stopped after the time limit (%s)" % by["hang_me"]["error"])
    check(by["eat_memory"]["scan"] is None and "memory" in by["eat_memory"]["error"], "a scan eating memory is stopped (%s)" % by["eat_memory"]["error"])
    check(all(by[n]["scan"] and by[n]["scan"]["moves"] for n in ("Alpha", "beta", "Zed")), "the other characters are still scanned, also after a stop")
    check(el < 20, "the whole batch finishes quickly (%.1f s)" % el)
    check(sum(1 for f in os.listdir(os.path.join(tmp, "save")) if f.endswith(".scan")) == 3, "only good scans are written")
    check(any("FAILED" in l and "hang_me" in l for l in logs), "the failure is in the log by name")

    # without the worker's own cap (Windows), the parent sees the memory grow and stops it
    gs = S.GuardedScanner(time_limit=20, memory_mb=300)
    gs.cmd = [sys.executable, fake, "--no-rlimit"]
    try:
        gs.scan(os.path.join(chars, "eat_memory", os.path.basename(defs[0])))
        check(False, "memory watch")
    except S.ScanTimeout as e:
        check("used more than 300 MB" in str(e), "the parent's memory watch stops a growing scan (%s)" % e)
    gs.stop()

    # the real worker gives the same result as scanning in-process
    d = defs[0]
    with S.GuardedScanner() as gs:
        a = gs.scan(d)
        b = gs.scan(d)                      # the worker is reused
    check(a == S.scan_character(d) and a == b, "the worker's scan equals an in-process scan (tuples kept)")
    # a worker that cannot start: scans in-process instead
    gs = S.GuardedScanner()
    gs.cmd = [os.path.join(tmp, "no_such_python")]
    check(gs.scan(d)["moves"] == a["moves"] and gs.broken, "if no worker can be started, the scan runs in-process")
    # a broken character file still reports its error through the worker
    bad = os.path.join(tmp, "bad.def")
    open(bad, "w").write("[Files]\ncmd = nothing.cmd\n")
    with S.GuardedScanner() as gs:
        r = gs.scan(bad)
    check("no .cmd file found" in r["notes"], "notes from the worker come through")
    # ---- absurd numbers (v3.14 report: OverflowError in balance_priors kept the GUI from opening)
    check(S.eval_damage("999 ^ 999 ^ 999") is None, "powers are not computed (they could take forever)")
    check(S.damage_value("99999999") == S.DAMAGE_CAP and S.damage_value("ifelse(var(1), 99999999, 99999999)") == S.DAMAGE_CAP,
          "instant-kill damage is capped")
    metas = {"a": dict(pb=1e300, nm=10, pc=2, ps=5, pl=1, pp=0), "b": dict(pb=0.2, nm=10, pc=1e308, ps=5, pl=1, pp=0),
             "c": dict(pb=0.1, nm=10, pc=1, ps=float("inf"), pl=1, pp=0), "d": dict(pb="x", nm="?", pc=1, ps=4, pl=1, pp=0),
             "e": dict(pb=0.15, nm=10, pc=1.5, ps=6, pl=1, pp=float("nan"))}
    try:
        pr = S.balance_priors(metas)
        check(set(pr) == {"a", "b", "c", "e"} and all(-0.5 <= v <= 0.5 for v in pr.values()) and pr["a"] > 0,
              "balance estimates survive huge, infinite and broken values (%s)" % pr)
    except Exception as e:
        check(False, "balance_priors raised %r" % e)
    # Rick's Jinx: damage = floor(256*256*256*64*(EnemyNear,Const(data.defence)/100)*(1/fvar(0))) made eval() build a
    # billion-element tuple (all memory on Windows). The formula reader now only does arithmetic on numbers.
    t0 = time.time()
    check(S.eval_damage("floor( 256*256*256*64*(EnemyNear,Const(data.defence)/100)*(1/fvar(0)) )") is None
          and time.time() - t0 < 1, "Jinx's 'tuple' damage formula is refused at once instead of filling memory")
    check(S.eval_damage("(1,2)*99999999999") is None and S.eval_damage("[1]*999999999") is None
          and S.eval_damage("9**9**9") is None and S.eval_damage("x.__class__") is None, "lists, powers and attributes are refused")
    check(S.eval_damage("(random%8+1)*25") == 200 and S.eval_damage("IfElse(P2Life>210,30,20)*7") == 210
          and S.eval_damage("ceil(ifelse(fvar(11) * 25 < 7, 7, fvar(11) * 25))") == 25, "ordinary formulas still work")
    big = dict(meta=dict(name="X", life=1000, front=16), moves=[], edges=[])
    pf = S.power_features([dict(dmg=10000.0, cat="super"), dict(dmg=0.2, cat="normal", su=5)], [], 1000)
    check(pf["pb"] <= 1.0, "a move's damage counts at most one life bar (%s)" % pf["pb"])
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("%d / %d" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
