#!/usr/bin/env python3
"""Update Adaptive AI from its GitHub repository (the latest code on the main branch).

    python tools/aai_update.py "C:/Games/Ikemen_GO" --check     is there anything new?
    python tools/aai_update.py "C:/Games/Ikemen_GO"             download and install it
    python tools/aai_update.py "C:/Games/Ikemen_GO" --force     reinstall even if nothing changed

What an update does:
  1. asks GitHub for the newest commit on main of OBAOLADE123/ikemen-adaptive-ai
  2. if it differs from the one installed last time, downloads that exact commit as a zip (HTTPS, from github.com only)
  3. unpacks it into a temporary folder and checks that it really is the pack
  4. backs up the installed files to save/adaptive_ai_backup_<date>.zip
  5. runs the downloaded installer, which keeps your adaptive_ai.cfg values, per-character settings, learned profiles,
     scans and taught examples (new settings are added, as with a manual install)
  6. remembers the installed commit in save/adaptive_ai_update.json
Close Ikemen GO before updating. Only the Python standard library is used.
"""
import argparse
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = "OBAOLADE123/ikemen-adaptive-ai"
BRANCH = "main"
API_COMMIT = "https://api.github.com/repos/%s/commits/%s"
ZIP_URL = "https://codeload.github.com/%s/zip/%s"
VERSION_URL = "https://raw.githubusercontent.com/%s/%s/adaptive_ai.version"
STATE_FILE = "adaptive_ai_update.json"
MAX_ZIP = 80 * 1024 * 1024           # the pack is well under 1 MB without the preview GIFs
# files whose presence proves the download is the pack
MUST_HAVE = ("tools/install.py", "external/adaptive_ai/brain.lua", "external/mods/adaptive_ai.lua", "adaptive_ai.default.cfg")
# what a backup holds (paths in the Ikemen GO folder)
BACKUP = ("external/adaptive_ai", "external/mods/adaptive_ai.lua", "data/adaptive_ai.zss", "data/adaptive_ai_native.zss",
          "adaptive_ai.cfg", "adaptive_ai.default.cfg", "adaptive_ai.version", "tools")
HERE = os.path.dirname(os.path.abspath(__file__))


class UpdateError(Exception):
    pass


def http_get(url, timeout=30, limit=MAX_ZIP):
    """bytes of a URL (GitHub only); raises UpdateError with a readable message"""
    import urllib.request
    import urllib.error
    if not (url.startswith("https://api.github.com/") or url.startswith("https://codeload.github.com/")
            or url.startswith("https://raw.githubusercontent.com/")):
        raise UpdateError("refusing to download from %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "adaptive-ai-updater", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(limit + 1)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise UpdateError("GitHub refused the request (HTTP 403): its limit of 60 checks an hour may be used up; "
                              "try again later")
        raise UpdateError("GitHub answered HTTP %d for %s" % (e.code, url))
    except Exception as e:                                   # no network, DNS, TLS, timeout
        raise UpdateError("could not reach GitHub (%s). Check your internet connection." % e)
    if len(data) > limit:
        raise UpdateError("the download is larger than expected; stopped")
    return data


def read_state(ikemen_dir):
    p = os.path.join(ikemen_dir, "save", STATE_FILE)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write_state(ikemen_dir, **kv):
    st = read_state(ikemen_dir)
    st.update(kv)
    os.makedirs(os.path.join(ikemen_dir, "save"), exist_ok=True)
    with open(os.path.join(ikemen_dir, "save", STATE_FILE), "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def installed_version(ikemen_dir):
    for p in (os.path.join(ikemen_dir, "adaptive_ai.version"), os.path.join(os.path.dirname(HERE), "adaptive_ai.version")):
        try:
            with open(p, encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            pass
    return None


def latest(fetch=None):
    """newest commit on main: dict(sha, date, message, version)"""
    fetch = fetch or http_get
    try:
        info = json.loads(fetch(API_COMMIT % (REPO, BRANCH), 20, 2 * 1024 * 1024).decode("utf-8"))
        sha = info["sha"]
        com = info.get("commit", {})
        date = (com.get("committer") or com.get("author") or {}).get("date", "")
        msg = (com.get("message") or "").strip().splitlines()[0] if com.get("message") else ""
    except UpdateError:
        raise
    except Exception:
        raise UpdateError("GitHub's answer could not be read")
    ver = None
    try:
        ver = fetch(VERSION_URL % (REPO, sha), 15, 4096).decode("utf-8").strip() or None
    except UpdateError:
        pass                                                  # repos from before v3.13 have no version file
    return dict(sha=sha, date=date, message=msg, version=ver)


def check(ikemen_dir, fetch=None):
    """-> dict(latest=..., installed_sha, installed_version, available: True / False)"""
    fetch = fetch or http_get
    lt = latest(fetch)
    st = read_state(ikemen_dir)
    write_state(ikemen_dir, last_check=datetime.datetime.now().isoformat(timespec="seconds"))
    return dict(latest=lt, installed_sha=st.get("sha"), installed_version=installed_version(ikemen_dir),
                available=st.get("sha") != lt["sha"])


def describe(res):
    lt = res["latest"]
    when = lt["date"][:10] if lt["date"] else "?"
    new = "%s (commit %s, %s)" % (lt["version"] or "newest code", lt["sha"][:7], when)
    if not res["available"]:
        return "Up to date: %s." % new
    if not res["installed_sha"]:
        return ("GitHub has %s. The installed copy (%s) was not installed by the updater, so it cannot tell whether it "
                "is older: updating installs the newest code." % (new, res["installed_version"] or "version unknown"))
    return "Update available: %s%s. Installed: %s (commit %s)." % (
        new, (" - " + lt["message"]) if lt["message"] else "", res["installed_version"] or "?", res["installed_sha"][:7])


def unpack(data, dest):
    """unzip a GitHub branch zip into dest; returns the pack's root folder. Rejects anything that is not the pack."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise UpdateError("the download is not a zip file")
    root_real = os.path.realpath(dest)
    total = 0
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        out = os.path.realpath(os.path.join(dest, name))
        if not (out == root_real or out.startswith(root_real + os.sep)) or name.startswith("/") or ".." in name.split("/"):
            raise UpdateError("the download contains an unsafe path (%s); stopped" % name)
        total += info.file_size
        if total > 4 * MAX_ZIP:
            raise UpdateError("the download unpacks to more than expected; stopped")
    zf.extractall(dest)
    # GitHub puts everything in one folder named <repo>-<sha or branch>; the pack may also sit one level deeper
    for base, dirs, files in os.walk(dest):
        if all(os.path.isfile(os.path.join(base, m)) for m in MUST_HAVE):
            return base
        if base.count(os.sep) - dest.count(os.sep) >= 2:
            dirs[:] = []
    raise UpdateError("the download does not contain the Adaptive AI pack (%s missing)" % ", ".join(MUST_HAVE))


def backup(ikemen_dir):
    """zip the installed files to save/adaptive_ai_backup_<date>.zip (profiles and scans are not touched by an update)"""
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(ikemen_dir, "save", "adaptive_ai_backup_%s.zip" % stamp)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = 0
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in BACKUP:
            p = os.path.join(ikemen_dir, rel)
            if os.path.isfile(p):
                z.write(p, rel)
                n += 1
            elif os.path.isdir(p):
                for base, _d, files in os.walk(p):
                    for fn in files:
                        if rel == "tools" and not (fn.startswith("aai_") or fn in ("adaptive_ai_gui.py", "install.py",
                                                                                     "train.py", "simulate.py")):
                            continue
                        full = os.path.join(base, fn)
                        z.write(full, os.path.relpath(full, ikemen_dir))
                        n += 1
    # keep the five newest backups
    olds = sorted(f for f in os.listdir(os.path.dirname(path)) if f.startswith("adaptive_ai_backup_") and f.endswith(".zip"))
    for f in olds[:-5]:
        try:
            os.remove(os.path.join(os.path.dirname(path), f))
        except OSError:
            pass
    return path, n


def update(ikemen_dir, force=False, fetch=None, log=print, extra_args=()):
    """check, download, back up, install. Returns True if something was installed."""
    fetch = fetch or http_get
    ikemen_dir = os.path.abspath(ikemen_dir)
    if not os.path.isdir(os.path.join(ikemen_dir, "external")):
        raise UpdateError("'%s' does not look like an Ikemen GO folder (no 'external' directory)" % ikemen_dir)
    res = check(ikemen_dir, fetch)
    log(describe(res))
    if not res["available"] and not force:
        return False
    lt = res["latest"]
    log("Downloading commit %s ..." % lt["sha"][:7])
    data = fetch(ZIP_URL % (REPO, lt["sha"]), 120, MAX_ZIP)
    tmp = tempfile.mkdtemp(prefix="aai_update_")
    try:
        root = unpack(data, tmp)
        bpath, n = backup(ikemen_dir)
        log("Backed up %d installed file(s) to %s" % (n, os.path.relpath(bpath, ikemen_dir)))
        # the downloaded installer does the install, so files added in the new version are included
        cmd = [sys.executable, os.path.join(root, "tools", "install.py"), ikemen_dir] + list(extra_args)
        p = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        log(p.stdout.strip())
        if p.returncode != 0:
            raise UpdateError("the installer stopped with an error (your files are in %s)" % os.path.relpath(bpath, ikemen_dir))
        write_state(ikemen_dir, sha=lt["sha"], date=lt["date"], version=lt["version"],
                    installed=datetime.datetime.now().isoformat(timespec="seconds"))
        log("Updated to %s (commit %s). Restart the GUI to use its new version; rescan characters if the changelog "
            "says so." % (lt["version"] or "the newest code", lt["sha"][:7]))
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Update Adaptive AI from GitHub (%s, branch %s)" % (REPO, BRANCH))
    ap.add_argument("ikemen_dir")
    ap.add_argument("--check", action="store_true", help="only say whether an update is available")
    ap.add_argument("--force", action="store_true", help="reinstall the newest code even if it is already installed")
    ap.add_argument("--no-native-flags", action="store_true", help="passed on to the installer")
    a = ap.parse_args()
    try:
        if a.check:
            print(describe(check(os.path.abspath(a.ikemen_dir))))
        else:
            update(a.ikemen_dir, force=a.force, extra_args=["--no-native-flags"] if a.no_native_flags else [])
    except UpdateError as e:
        sys.exit("Update failed: %s" % e)


if __name__ == "__main__":
    main()
