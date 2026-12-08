"""Updater tests: a fake GitHub serves a zip of this pack; nothing touches the network."""
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PACK, "tools"))
import aai_update  # noqa: E402

passed = 0


def ok(cond, msg):
    global passed
    if not cond:
        raise AssertionError(msg)
    passed += 1


def pack_zip(sha, mutate=None, root=None, extra=()):
    """zip of the pack laid out like GitHub's codeload zip (<repo>-<sha>/...)"""
    root = root if root is not None else "ikemen-adaptive-ai-%s/" % sha
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for base, dirs, files in os.walk(PACK):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "tests")]
            for fn in files:
                if fn.endswith(".gif"):
                    continue
                full = os.path.join(base, fn)
                rel = os.path.relpath(full, PACK).replace(os.sep, "/")
                data = open(full, "rb").read()
                if mutate:
                    data = mutate(rel, data)
                if data is not None:
                    z.writestr(root + rel, data)
        for name, data in extra:
            z.writestr(name, data)
    return buf.getvalue()


class FakeGitHub:
    def __init__(self, sha, zipdata, version="9.99", fail=None):
        self.sha, self.zip, self.version, self.fail, self.urls = sha, zipdata, version, fail, []

    def __call__(self, url, timeout=30, limit=None):
        self.urls.append(url)
        if self.fail:
            raise aai_update.UpdateError(self.fail)
        if url.startswith("https://api.github.com/repos/OBAOLADE123/ikemen-adaptive-ai/commits/main"):
            return json.dumps({"sha": self.sha, "commit": {"message": "v9.99 fixes\n\nbody",
                                                           "committer": {"date": "2026-12-07T10:00:00Z"}}}).encode()
        if url == "https://raw.githubusercontent.com/OBAOLADE123/ikemen-adaptive-ai/%s/adaptive_ai.version" % self.sha:
            if self.version is None:
                raise aai_update.UpdateError("404")
            return (self.version + "\n").encode()
        if url == "https://codeload.github.com/OBAOLADE123/ikemen-adaptive-ai/zip/%s" % self.sha:
            return self.zip
        raise AssertionError("unexpected URL " + url)


def make_ikemen():
    d = tempfile.mkdtemp(prefix="aai_upd_ik_")
    os.makedirs(os.path.join(d, "external", "mods"))
    os.makedirs(os.path.join(d, "save"))
    os.makedirs(os.path.join(d, "chars"))
    open(os.path.join(d, "save", "config.ini"), "w").write("[Common]\nStates = data/action.zss\n")
    return d


def main():
    sha1, sha2 = "a" * 40, "b" * 40
    ik = make_ikemen()
    try:
        # --- first update on a folder without the pack: installs everything
        gh = FakeGitHub(sha1, pack_zip(sha1))
        res = aai_update.check(ik, gh)
        ok(res["available"] and res["installed_sha"] is None, "fresh folder: update available")
        ok("not installed by the updater" in aai_update.describe(res), "describe explains unknown install")
        lines = []
        ok(aai_update.update(ik, fetch=gh, log=lines.append) is True, "update installs")
        ok(os.path.isfile(os.path.join(ik, "external", "adaptive_ai", "brain.lua")), "brain.lua installed")
        ok(os.path.isfile(os.path.join(ik, "tools", "aai_update.py")), "updater installs itself")
        ok(os.path.isfile(os.path.join(ik, "adaptive_ai.version")), "version file installed")
        ok("data/adaptive_ai.zss" in open(os.path.join(ik, "save", "config.ini")).read(), "config.ini registered")
        st = aai_update.read_state(ik)
        ok(st["sha"] == sha1 and st["version"] == "9.99", "state records sha and version")
        ok(any("Backed up" in l for l in lines), "backup logged")
        ok(all(u.startswith("https://") for u in gh.urls), "https only")

        # --- same commit again: nothing to do
        n = len(os.listdir(os.path.join(ik, "save")))
        ok(aai_update.update(ik, fetch=gh, log=lines.append) is False, "no update when sha unchanged")
        ok("Up to date" in aai_update.describe(aai_update.check(ik, gh)), "describe up to date")

        # --- user settings survive an update; new code arrives; new cfg keys are added
        cfg = os.path.join(ik, "adaptive_ai.cfg")
        txt = open(cfg, encoding="utf-8").read()
        import re
        m = re.search(r"^(\s*skill\s*=\s*)(\S+)", txt, re.M)
        ok(m is not None, "cfg has a skill key")
        txt = txt[:m.start(2)] + "0.123" + txt[m.end(2):]
        txt = re.sub(r"^\s*evade_chance\s*=.*\n", "", txt, flags=re.M)        # pretend an old cfg without this key
        open(cfg, "w", encoding="utf-8").write(txt)
        prof = os.path.join(ik, "save", "adaptive_ai_kfm.aai")
        open(prof, "w").write("keep me")
        scan = os.path.join(ik, "save", "adaptive_ai_scan_kfm.txt")
        open(scan, "w").write("scan")

        def mutate(rel, data):
            if rel == "external/adaptive_ai/brain.lua":
                return data + b"\n-- NEW CODE MARKER\n"
            return data
        gh2 = FakeGitHub(sha2, pack_zip(sha2, mutate), version="10.0")
        ok("Update available: 10.0" in aai_update.describe(aai_update.check(ik, gh2)), "describe new version")
        ok(aai_update.update(ik, fetch=gh2, log=lines.append), "second update installs")
        ok("NEW CODE MARKER" in open(os.path.join(ik, "external", "adaptive_ai", "brain.lua")).read(), "new code installed")
        after = open(cfg, encoding="utf-8").read()
        ok(re.search(r"^\s*skill\s*=\s*0\.123", after, re.M), "user setting kept")
        ok(re.search(r"^\s*evade_chance\s*=", after, re.M), "new setting added")
        ok(open(prof).read() == "keep me" and open(scan).read() == "scan", "profiles and scans untouched")
        backups = [f for f in os.listdir(os.path.join(ik, "save")) if f.startswith("adaptive_ai_backup_")]
        ok(backups, "backup zip exists")
        with zipfile.ZipFile(os.path.join(ik, "save", sorted(backups)[-1])) as z:
            names = z.namelist()
        ok("external/adaptive_ai/brain.lua" in names and "adaptive_ai.cfg" in names, "backup holds code and cfg")
        ok(not any(n.startswith("chars/") for n in names), "backup leaves characters alone")
        ok(aai_update.read_state(ik)["sha"] == sha2, "state updated")

        # --- force reinstalls
        ok(aai_update.update(ik, force=True, fetch=gh2, log=lines.append), "force reinstalls")

        # --- repo without a version file still works
        gh3 = FakeGitHub("c" * 40, pack_zip("c" * 40), version=None)
        ok(aai_update.latest(gh3)["version"] is None, "missing version file tolerated")
        ok("newest code" in aai_update.describe(aai_update.check(ik, gh3)), "describe without version")

        # --- bad downloads are refused before anything is touched
        brain = open(os.path.join(ik, "external", "adaptive_ai", "brain.lua")).read()
        sha_before = aai_update.read_state(ik)["sha"]
        bad = [
            ("not a zip", b"<html>rate limited</html>", "not a zip"),
            ("not the pack", pack_zip("d" * 40, lambda r, d: None if r.startswith("external/") else d), "does not contain"),
            ("zip slip", pack_zip("d" * 40, extra=[("ikemen-adaptive-ai-x/../../evil.txt", b"x")]), "unsafe path"),
            ("absolute", pack_zip("d" * 40, extra=[("/evil.txt", b"x")]), "unsafe path"),
        ]
        for name, data, msg in bad:
            gh4 = FakeGitHub("d" * 40, data)
            try:
                aai_update.update(ik, fetch=gh4, log=lambda s: None)
                ok(False, name + ": should fail")
            except aai_update.UpdateError as e:
                ok(msg in str(e), "%s: message (%s)" % (name, e))
            ok(open(os.path.join(ik, "external", "adaptive_ai", "brain.lua")).read() == brain, name + ": nothing changed")
            ok(aai_update.read_state(ik)["sha"] == sha_before, name + ": state unchanged")
        ok(not os.path.exists(os.path.join(os.path.dirname(ik), "evil.txt")), "zip slip wrote nothing outside")

        # --- pack nested one folder deeper is found
        tmp = tempfile.mkdtemp()
        try:
            root = aai_update.unpack(pack_zip("e" * 40, root="repo-main/adaptive_ai_pack/"), tmp)
            ok(root.endswith("adaptive_ai_pack"), "nested pack found")
        finally:
            shutil.rmtree(tmp)

        # --- network trouble is a readable error
        try:
            aai_update.check(ik, FakeGitHub(sha1, b"", fail="could not reach GitHub (offline)"))
            ok(False, "offline should fail")
        except aai_update.UpdateError as e:
            ok("could not reach" in str(e), "offline message")
        try:
            aai_update.http_get("https://example.com/x.zip")
            ok(False, "other hosts refused")
        except aai_update.UpdateError as e:
            ok("refusing" in str(e), "only GitHub hosts")

        # --- not an Ikemen folder
        try:
            aai_update.update(tempfile.gettempdir() + "/nope_aai", fetch=gh)
            ok(False, "bad folder")
        except aai_update.UpdateError as e:
            ok("Ikemen GO folder" in str(e), "bad folder message")

        # --- only five backups kept
        for _ in range(4):
            aai_update.update(ik, force=True, fetch=gh2, log=lambda s: None)
        import time
        bk = [f for f in os.listdir(os.path.join(ik, "save")) if f.startswith("adaptive_ai_backup_")]
        ok(len(bk) <= 5, "at most five backups (%d)" % len(bk))

        # --- the auto-check switch is remembered
        aai_update.write_state(ik, auto_check=False)
        ok(aai_update.read_state(ik)["auto_check"] is False and aai_update.read_state(ik)["sha"], "state merges keys")
    finally:
        shutil.rmtree(ik, ignore_errors=True)
    print("update tests: %d passed" % passed)


if __name__ == "__main__":
    main()
