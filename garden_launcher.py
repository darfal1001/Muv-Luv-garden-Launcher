#!/usr/bin/env python3
"""
Garden Launcher - an unofficial update launcher for Muv-Luv Girls Garden X
(EROLABS PC build). Works on Windows (native) and Linux (Wine / Proton via umu).

Pure standard library: Python 3.9+ with Tkinter. No pip packages needed.
(Optional: if Pillow is installed, custom background images are scaled nicely.)

How update detection works
--------------------------
EROLABS does not publish an update API, so the launcher watches the PC
download link itself:

* "direct" mode: you paste the PC download link once. On every check the
  launcher asks the server about that file (HEAD request) and builds a
  fingerprint from the file name, ETag, Last-Modified and size. If the
  fingerprint differs from the one recorded at your last install, an update
  is available.
* "page" mode: for sites where the link changes each version (e.g.
  ...Setup_1.2.3.exe), the launcher downloads a page, finds the installer
  link with a regex, then fingerprints that link.

Downloaded .exe/.msi installers are run (through Wine/Proton on Linux);
.zip archives are extracted over the install folder.

CLI (no GUI):
  garden_launcher.py --check    exit 0 = up to date, 10 = update available, 1 = error
  garden_launcher.py --update   download + install if an update is available
  garden_launcher.py --play     update if needed, then start the game
"""

from __future__ import annotations

import hashlib
import html as htmllib
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
import datetime as dt
import posixpath
from concurrent.futures import ThreadPoolExecutor

APP_NAME = "Garden Launcher"
APP_VERSION = "1.2.0"
GAME_TITLE = "Muv-Luv Girls Garden X"
IS_WIN = os.name == "nt"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# ----------------------------------------------------------------------------
# Paths, config and state
# ----------------------------------------------------------------------------

def config_dir() -> str:
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "GardenLauncher")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "garden-launcher")


def data_dir() -> str:
    if IS_WIN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "GardenLauncher")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "garden-launcher")


CONFIG_PATH = os.path.join(config_dir(), "config.json")
STATE_PATH = os.path.join(config_dir(), "state.json")
DOWNLOAD_DIR = os.path.join(data_dir(), "downloads")
LOG_DIR = os.path.join(data_dir(), "logs")

DEFAULT_CONFIG = {
    # --- update source ---
    "update_mode": "auto",              # "auto", "direct" or "page"
    "download_url": "https://stat-r.nwmtfw.com/exe/1204_2_1_MuvLuvGirlsGardenX.zip",
    "page_url": "",                     # page mode: page that contains the link
    "page_link_regex": r"""https?://[^"'\s<>]+?\.(?:exe|zip|msi)(?:\?[^"'\s<>]*)?""",
    "version_regex": r"(\d+(?:\.\d+){1,3})",
    "game_page_url": "https://www.ero-labs.com/en/game/muv-luv-girls-garden-x",
    "discover_max_days": 120,           # auto mode: how far back to search at most
    # --- game ---
    "install_dir": "",                  # used for .zip builds and exe search
    "game_exe": "",                     # full path to the game .exe
    "game_args": "",
    # --- behaviour ---
    "check_on_start": True,
    "auto_check_minutes": 60,           # 0 disables periodic checks
    "auto_update": False,               # download automatically when found
    "close_on_launch": False,
    "keep_installers": False,
    "background_image": "",
    # --- Linux only ---
    "runner": "auto",                   # auto | umu | wine | custom
    "runner_path": "",
    "wine_prefix": "",                  # default: <data dir>/prefix
    "proton_path": "",                  # umu: PROTONPATH (e.g. GE-Proton)
    "gamemode": False,
    "extra_env": {},
}


def _read_json(path: str, default: dict) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return dict(default)


def _write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


OLD_DEFAULTS = {
    "download_url": ("",),
    "game_page_url": ("", "https://ero-labs.com/en/prereg/muv-luv-girls-garden-x/69"),
    "update_mode": ("",),
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(_read_json(CONFIG_PATH, {}))
    for key, olds in OLD_DEFAULTS.items():        # migrate configs from older versions
        if cfg.get(key) in olds:
            cfg[key] = DEFAULT_CONFIG[key]
    if not cfg.get("wine_prefix"):
        cfg["wine_prefix"] = os.path.join(data_dir(), "prefix")
    if not isinstance(cfg.get("extra_env"), dict):
        cfg["extra_env"] = {}
    return cfg


def save_config(cfg: dict) -> None:
    _write_json(CONFIG_PATH, cfg)


def load_state() -> dict:
    return _read_json(STATE_PATH, {})


def save_state(state: dict) -> None:
    _write_json(STATE_PATH, state)


def resource_path(*parts: str) -> str:
    """Files shipped with the app (works for the script and the PyInstaller .exe)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


DEFAULT_BACKGROUND = resource_path("assets", "background.png")


def default_install_dir() -> str:
    return os.path.join(data_dir(), "game")


def human_size(n) -> str:
    if n is None:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def human_eta(sec) -> str:
    if sec is None or sec < 0 or sec > 360000:
        return "--:--"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class UpdateError(Exception):
    pass


class Cancelled(Exception):
    pass


# ----------------------------------------------------------------------------
# Networking: probe, find link, download
# ----------------------------------------------------------------------------

# Trusted certificate bundles. Standalone builds (PyInstaller) carry their own
# OpenSSL, which looks for certificates where the *build machine* kept them, so on
# Linux we point it at the system bundle (and at certifi when it's bundled).
SYSTEM_CA_FILES = (
    "/etc/ssl/certs/ca-certificates.crt",                 # Debian/Ubuntu/Arch/Gentoo
    "/etc/pki/tls/certs/ca-bundle.crt",                   # Fedora/RHEL
    "/etc/ssl/ca-bundle.pem",                             # openSUSE
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",  # Fedora/RHEL (newer)
    "/etc/ssl/cert.pem",                                  # Alpine/Arch/macOS
)


def _make_ssl_context():
    import ssl
    ctx = ssl.create_default_context()
    loaded = False
    env_file = os.environ.get("SSL_CERT_FILE")
    if env_file and os.path.isfile(env_file):
        return ctx                                   # user's choice, already used
    try:
        import certifi                               # bundled in the release builds
        ctx.load_verify_locations(certifi.where())
        loaded = True
    except Exception:  # noqa: BLE001
        pass
    if not IS_WIN:
        for path in SYSTEM_CA_FILES:                 # system store: includes local/corporate CAs
            if os.path.isfile(path):
                try:
                    ctx.load_verify_locations(path)
                    loaded = True
                    break
                except Exception:  # noqa: BLE001
                    continue
        if os.path.isdir("/etc/ssl/certs"):
            try:
                ctx.load_verify_locations(capath="/etc/ssl/certs")
            except Exception:  # noqa: BLE001
                pass
    _ = loaded
    return ctx


urllib.request.install_opener(
    urllib.request.build_opener(urllib.request.HTTPSHandler(context=_make_ssl_context())))


def http_open(url: str, method: str = "GET", headers: dict | None = None,
              timeout: int = 30):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, method=method, headers=h)
    return urllib.request.urlopen(req, timeout=timeout)


def filename_from(content_disposition: str | None, url: str) -> str:
    if content_disposition:
        m = re.search(r"filename\*\s*=\s*[^']*''([^;]+)", content_disposition, re.I)
        if m:
            return os.path.basename(urllib.parse.unquote(m.group(1).strip().strip('"')))
        m = re.search(r'filename\s*=\s*"?([^";]+)"?', content_disposition, re.I)
        if m:
            return os.path.basename(m.group(1).strip())
    path = urllib.parse.urlparse(url).path
    name = os.path.basename(urllib.parse.unquote(path))
    return name or "update.bin"


def probe(url: str) -> dict:
    """Ask the server about a file without downloading it."""
    try:
        resp = http_open(url, "HEAD")
    except urllib.error.HTTPError as e:
        if e.code in (400, 403, 404, 405, 501):
            # Some CDNs refuse HEAD; ask for the first byte instead.
            resp = http_open(url, "GET", {"Range": "bytes=0-0"})
        else:
            raise
    with resp:
        hdr = resp.headers
        final_url = resp.geturl()
        length = None
        cr = hdr.get("Content-Range")
        if cr and "/" in cr:
            tail = cr.rsplit("/", 1)[1].strip()
            if tail.isdigit():
                length = int(tail)
        if length is None and getattr(resp, "status", 200) != 206:
            cl = hdr.get("Content-Length")
            if cl and cl.isdigit():
                length = int(cl)
        return {
            "url": url,
            "final_url": final_url,
            "filename": filename_from(hdr.get("Content-Disposition"), final_url),
            "etag": (hdr.get("ETag") or "").strip(),
            "last_modified": (hdr.get("Last-Modified") or "").strip(),
            "length": length,
            "content_type": hdr.get("Content-Type") or "",
        }


def find_link_on_page(page_url: str, regex: str) -> tuple[str, str]:
    with http_open(page_url) as resp:
        text = resp.read(8_000_000).decode("utf-8", "replace")
    try:
        pattern = re.compile(regex, re.I)
    except re.error as e:
        raise UpdateError(f"Bad link regex: {e}")
    for m in pattern.finditer(text):
        raw = m.group(1) if m.groups() else m.group(0)
        link = htmllib.unescape(raw).replace("\\/", "/")
        return urllib.parse.urljoin(page_url, link), text
    raise UpdateError("No download link matching the regex was found on the page. "
                      "The page may be rendered by JavaScript; use 'direct' mode.")


def fingerprint(info: dict) -> str:
    parts = [info.get("filename", ""), info.get("etag", ""),
             info.get("last_modified", ""), str(info.get("length") or "")]
    if not any(parts[1:]):
        # Server gave no metadata: fall back to the URL path (works when the
        # file name contains the version).
        parts.append(urllib.parse.urlparse(info.get("final_url", "")).path)
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


# EROLABS CDN names builds like  .../exe/1204_2_1_MuvLuvGirlsGardenX.zip
#                                      MMDD A B  name
EROLABS_NAME = re.compile(r"^(?P<base>.*/)(?P<mmdd>\d{4})_(?P<a>\d+)_(?P<b>\d+)_(?P<name>[^/?#]+)$")


def erolabs_version(text: str) -> str:
    m = EROLABS_NAME.match(text or "")
    if not m:
        m = EROLABS_NAME.match("/" + os.path.basename(text or ""))
    if not m:
        return ""
    return f"{m['a']}.{m['b']} ({m['mmdd'][:2]}-{m['mmdd'][2:]})"


def extract_version(regex: str, *texts: str) -> str:
    for t in texts:
        v = erolabs_version(t)
        if v:
            return v
    try:
        pattern = re.compile(regex)
    except re.error:
        return ""
    for t in texts:
        if not t:
            continue
        m = pattern.search(t)
        if m:
            return m.group(1) if m.groups() else m.group(0)
    return ""


def _url_exists(url: str) -> dict | None:
    """Return probe info if url is a real downloadable file, else None."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        try:
            r = urllib.request.urlopen(req, timeout=12)
        except urllib.error.HTTPError as e:
            if e.code != 405:
                return None
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
            r = urllib.request.urlopen(req, timeout=12)
        with r:
            if r.status not in (200, 206):
                return None
            if "text/html" in (r.headers.get("Content-Type") or "").lower():
                return None                          # soft-404 page
            cl = r.headers.get("Content-Length")
            if r.status == 200 and cl and cl.isdigit() and int(cl) < 1_000_000:
                return None                          # too small to be the game
        return {"url": url}
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _date_from_mmdd(mmdd: str, today: dt.date) -> dt.date | None:
    """Most recent date (not after tomorrow) with this month/day."""
    try:
        month, day = int(mmdd[:2]), int(mmdd[2:])
        for year in (today.year + 1, today.year, today.year - 1):
            try:
                d = dt.date(year, month, day)
            except ValueError:
                continue
            if d <= today + dt.timedelta(days=1):
                return d
    except ValueError:
        pass
    return None


def discover_newer(url: str, state: dict, max_days: int, log) -> str | None:
    """
    Guess the names of newer builds on the EROLABS CDN and return the newest one
    that exists. Builds are named MMDD_A_B_Name.zip; the launcher tries every day
    from the known build up to tomorrow, with nearby A/B numbers.
    """
    m = EROLABS_NAME.match(url.split("?")[0])
    if not m:
        return None
    base, name = m["base"], m["name"]
    a, b = int(m["a"]), int(m["b"])
    today = dt.date.today()
    known = _date_from_mmdd(m["mmdd"], today) or today
    start = max(known, today - dt.timedelta(days=max_days))
    # Days already searched (minus 2 for late uploads) don't need searching again.
    scanned = state.get("discover_scanned", {})
    if scanned.get("url") == url:
        try:
            done = dt.date.fromisoformat(scanned["until"]) - dt.timedelta(days=2)
            start = max(start, done)
        except (KeyError, ValueError):
            pass
    versions = [(a, b), (a, b + 1), (a, b + 2), (a, b + 3), (a + 1, 0), (a + 1, 1), (a + 1, 2)]
    candidates = []
    d = today + dt.timedelta(days=1)
    while d >= start:
        for va, vb in versions:
            if d == known and (va, vb) <= (a, b):
                continue                             # that's the build we have
            candidates.append((d, (va, vb), f"{base}{d:%m%d}_{va}_{vb}_{name}"))
        d -= dt.timedelta(days=1)
    if not candidates:
        return None
    log(f"Searching for newer builds ({len(candidates)} possible names)...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = [c for c, ok in zip(candidates, pool.map(lambda c: _url_exists(c[2]), candidates)) if ok]
    state["discover_scanned"] = {"url": url, "until": today.isoformat()}
    if not found:
        return None
    best = max(found, key=lambda c: (c[0], c[1]))
    return best[2]


def download(url: str, filename: str, expected_len, progress, cancel: threading.Event,
             tag: str = "latest") -> str:
    folder = os.path.join(DOWNLOAD_DIR, tag)     # one folder per remote fingerprint
    os.makedirs(folder, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "_", filename) or "update.bin"
    final = os.path.join(folder, safe)
    part = final + ".part"
    if expected_len and os.path.exists(final) and os.path.getsize(final) == expected_len:
        return final

    for attempt in range(2):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            resp = http_open(url, "GET", headers, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 416 and attempt == 0:      # stale partial file
                os.remove(part)
                continue
            raise
        break

    with resp:
        status = getattr(resp, "status", 200)
        if have and status != 206:
            have = 0                                 # server ignored Range
        cl = resp.headers.get("Content-Length")
        total = expected_len or ((have + int(cl)) if cl and cl.isdigit() else None)
        done = have
        t0 = last = time.monotonic()
        last_done = done
        speed = 0.0
        with open(part, "ab" if have else "wb") as f:
            while True:
                if cancel.is_set():
                    raise Cancelled()
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last >= 0.4:
                    inst = (done - last_done) / (now - last)
                    speed = inst if speed == 0 else speed * 0.7 + inst * 0.3
                    last, last_done = now, done
                    progress(done, total, speed)
        progress(done, total, speed)
        _ = t0

    if total and done < total:
        raise UpdateError(f"Download incomplete ({human_size(done)} of {human_size(total)}). "
                          "Press Resume to continue.")
    os.replace(part, final)
    return final


# ----------------------------------------------------------------------------
# Wine / Proton runner (Linux)
# ----------------------------------------------------------------------------

def build_runner(cfg: dict) -> tuple[list[str], dict]:
    env = os.environ.copy()
    for k, v in (cfg.get("extra_env") or {}).items():
        env[str(k)] = str(v)
    if IS_WIN:
        return [], env
    prefix = os.path.expanduser(cfg.get("wine_prefix") or os.path.join(data_dir(), "prefix"))
    os.makedirs(prefix, exist_ok=True)
    env["WINEPREFIX"] = prefix
    kind = cfg.get("runner", "auto")
    if kind == "auto":
        kind = "umu" if shutil.which("umu-run") else ("wine" if shutil.which("wine") else "")
    exe = None
    if kind == "umu":
        exe = cfg.get("runner_path") or shutil.which("umu-run")
        env.setdefault("GAMEID", "umu-default")
        if cfg.get("proton_path"):
            env["PROTONPATH"] = os.path.expanduser(cfg["proton_path"])
    elif kind == "wine":
        exe = cfg.get("runner_path") or shutil.which("wine")
    elif kind == "custom":
        exe = cfg.get("runner_path")
    if not exe:
        raise UpdateError("No Wine runner found. Install 'umu-launcher' (recommended) or "
                          "'wine', or set a runner path in Settings > Linux.")
    cmd = [os.path.expanduser(exe)]
    if cfg.get("gamemode") and shutil.which("gamemoderun"):
        cmd.insert(0, "gamemoderun")
    return cmd, env


# ----------------------------------------------------------------------------
# Locating the installed game
# ----------------------------------------------------------------------------

NAME_HINTS = ("muv", "luv", "garden", "girls", "mlgg", "girlsgarden")
SKIP_HINTS = ("unins", "crash", "setup", "install", "vc_redist", "vcredist", "dxsetup",
              "dotnet", "7z", "updater", "garden_launcher", "gardenlauncher", "erolabs")


def _score_exe(path: str) -> int:
    low = os.path.basename(path).lower()
    if any(s in low for s in SKIP_HINTS):
        return 0
    score = sum(10 for h in NAME_HINTS if h in low)
    parent = os.path.dirname(path).lower()
    score += sum(3 for h in NAME_HINTS if h in os.path.basename(parent))
    stem = os.path.splitext(os.path.basename(path))[0]
    if os.path.isdir(os.path.join(os.path.dirname(path), stem + "_Data")):
        score += 5                                    # Unity game layout
    return score


def _walk_limited(root: str, max_depth: int):
    root = os.path.abspath(root)
    base_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath.count(os.sep) - base_depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if d.lower() not in
                       ("windows", "$recycle.bin", "temp", "cache", "node_modules")]
        for fn in filenames:
            if fn.lower().endswith(".exe"):
                yield os.path.join(dirpath, fn)


def _registry_install_dirs() -> list[str]:
    out = []
    if not IS_WIN:
        return out
    try:
        import winreg
    except ImportError:
        return out
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, path in keys:
        try:
            with winreg.OpenKey(hive, path) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            name = str(winreg.QueryValueEx(sub, "DisplayName")[0]).lower()
                            if "muv" in name or "girls garden" in name:
                                loc = winreg.QueryValueEx(sub, "InstallLocation")[0]
                                if loc and os.path.isdir(loc):
                                    out.append(loc)
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def find_game_exe(cfg: dict, only: list[str] | None = None) -> str | None:
    roots: list[tuple[str, int]] = []
    if only:
        roots = [(d, 6) for d in only]
    if only:
        pass
    elif cfg.get("install_dir"):
        roots.append((cfg["install_dir"], 5))
    if not only:
        roots.append((default_install_dir(), 5))
    if only:
        pass
    elif IS_WIN:
        for d in _registry_install_dirs():
            roots.append((d, 4))
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA"):
            v = os.environ.get(var)
            if v:
                roots.append((v, 3))
        roots.append(("C:\\Games", 3))
    else:
        drive_c = os.path.join(os.path.expanduser(cfg.get("wine_prefix", "")), "drive_c")
        # Proton (umu) keeps the Windows tree in <prefix>/pfx/drive_c when given a bare dir
        drive_c_pfx = os.path.join(os.path.expanduser(cfg.get("wine_prefix", "")), "pfx", "drive_c")
        for dc in (drive_c, drive_c_pfx):
            for sub in ("Program Files", "Program Files (x86)", "Games"):
                roots.append((os.path.join(dc, sub), 3))
            users = os.path.join(dc, "users")
            if os.path.isdir(users):
                for u in os.listdir(users):
                    roots.append((os.path.join(users, u, "AppData", "Local"), 3))
                    roots.append((os.path.join(users, u, "AppData", "Roaming"), 3))
    best, best_score = None, 0
    seen = set()
    for root, depth in roots:
        if not os.path.isdir(root) or root in seen:
            continue
        seen.add(root)
        for exe in _walk_limited(root, depth):
            s = _score_exe(exe)
            if s > best_score:
                best, best_score = exe, s
    return best if best_score >= 10 else None


# ----------------------------------------------------------------------------
# Installing and launching
# ----------------------------------------------------------------------------

def zip_installer(path: str) -> str | None:
    """If the zip only wraps a setup program, return that member's name."""
    with zipfile.ZipFile(path) as z:
        files = [i for i in z.infolist() if not i.is_dir()]
    exes = [i.filename for i in files if i.filename.lower().endswith((".exe", ".msi"))]
    setups = [e for e in exes if re.search(r"setup|install", posixpath.basename(e), re.I)
              and "unins" not in e.lower()]
    if len(files) == 1 and exes:
        return exes[0]                              # zip holds nothing but one program
    if len(setups) == 1 and len(files) <= 5:
        return setups[0]                            # zip wraps a setup program
    return None


def extract_zip(path: str, dest: str, log, game_exe: str | None = None) -> None:
    """
    Extract a game zip. When the game is already installed, the folder inside the
    zip that holds the game's .exe is mapped onto the installed game folder, so
    the update lands on top of the existing install whatever the zip's layout.
    """
    prefix = ""
    if game_exe and os.path.isfile(game_exe):
        dest = os.path.dirname(game_exe)
        exe_name = os.path.basename(game_exe).lower()
        with zipfile.ZipFile(path) as z:
            hits = sorted((n for n in z.namelist()
                           if posixpath.basename(n).lower() == exe_name), key=len)
        if hits:
            prefix = hits[0][: len(hits[0]) - len(posixpath.basename(hits[0]))]
        else:
            log("The game's .exe isn't in this zip - extracting to the install folder as-is.")
            dest = os.path.dirname(game_exe)
    os.makedirs(dest, exist_ok=True)
    dest_real = os.path.realpath(dest)
    count = 0
    with zipfile.ZipFile(path) as z:
        members = [i for i in z.infolist() if i.filename.startswith(prefix)]
        for member in members:
            rel = member.filename[len(prefix):]
            if not rel:
                continue
            target = os.path.realpath(os.path.join(dest, rel))
            if not (target == dest_real or target.startswith(dest_real + os.sep)):
                raise UpdateError(f"Unsafe path in archive: {member.filename}")
        log(f"Extracting {len(members)} files to {dest}")
        for member in members:
            rel = member.filename[len(prefix):]
            if not rel:
                continue
            target = os.path.join(dest, rel)
            if member.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            tmp = target + ".gltmp"
            with z.open(member) as src, open(tmp, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            os.replace(tmp, target)
            count += 1
    log(f"Extracted {count} files.")


def run_installer(path: str, cfg: dict, log) -> None:
    ext = os.path.splitext(path)[1].lower()
    if IS_WIN:
        cmd = ["msiexec", "/i", path] if ext == ".msi" else [path]
        try:
            rc = subprocess.run(cmd).returncode
        except OSError as e:
            if getattr(e, "winerror", None) == 740:   # needs elevation
                ps = ["powershell", "-NoProfile", "-Command",
                      "Start-Process -FilePath $args[0] -Verb RunAs -Wait", path]
                rc = subprocess.run(ps).returncode
            else:
                raise
    else:
        runner, env = build_runner(cfg)
        cmd = runner + (["msiexec", "/i", path] if ext == ".msi" else [path])
        log("Running installer: " + " ".join(shlex.quote(c) for c in cmd))
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "installer.log"), "ab") as lf:
            rc = subprocess.run(cmd, env=env, stdout=lf, stderr=lf).returncode
    if rc not in (0, None):
        log(f"Installer exited with code {rc}")
        raise UpdateError(f"The installer didn't finish (exit code {rc}). "
                          "If you cancelled it, press Update to try again.")


def launch_game(cfg: dict) -> subprocess.Popen:
    exe = cfg.get("game_exe")
    if not exe or not os.path.isfile(exe):
        raise UpdateError("Game executable not found. Set it in Settings, or use "
                          "'Find installed game'.")
    args = shlex.split(cfg.get("game_args") or "", posix=not IS_WIN)
    cwd = os.path.dirname(exe)
    if IS_WIN:
        flags = 0x00000008 | 0x00000200   # DETACHED_PROCESS | NEW_PROCESS_GROUP
        return subprocess.Popen([exe] + args, cwd=cwd, creationflags=flags, close_fds=True)
    runner, env = build_runner(cfg)
    os.makedirs(LOG_DIR, exist_ok=True)
    lf = open(os.path.join(LOG_DIR, "game.log"), "ab")
    return subprocess.Popen(runner + [exe] + args, cwd=cwd, env=env, stdout=lf, stderr=lf,
                            start_new_session=True)


def open_path(path: str) -> None:
    if not path:
        return
    if IS_WIN:
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def notify(title: str, body: str) -> None:
    try:
        if not IS_WIN and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", APP_NAME, title, body])
    except OSError:
        pass


# ----------------------------------------------------------------------------
# Core: shared by GUI and CLI
# ----------------------------------------------------------------------------

class Core:
    def __init__(self, emit=None):
        self.cfg = load_config()
        self.state = load_state()
        self.emit = emit or (lambda kind, **kw: None)
        self.remote: dict | None = self.state.get("last_remote")
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        if self.cfg.get("game_exe") and not os.path.isfile(self.cfg["game_exe"]):
            self.log(f"Configured game exe is missing: {self.cfg['game_exe']}")

    # -- helpers --
    def log(self, msg: str) -> None:
        line = time.strftime("[%H:%M:%S] ") + msg
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            with open(os.path.join(LOG_DIR, "launcher.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d ") + line + "\n")
        except OSError:
            pass
        self.emit("log", text=msg)

    def installed(self) -> bool:
        exe = self.cfg.get("game_exe")
        return bool(exe) and os.path.isfile(exe)

    def source_configured(self) -> bool:
        if self.cfg.get("update_mode") == "page":
            return bool(self.cfg.get("page_url"))
        return bool(self.cfg.get("download_url"))

    def update_available(self) -> bool:
        if not self.remote:
            return False
        return self.remote.get("fingerprint") != self.state.get("installed_fingerprint")

    def mark_up_to_date(self) -> None:
        if self.remote:
            self.state["installed_fingerprint"] = self.remote["fingerprint"]
            self.state["installed_version"] = self.remote.get("version", "")
            self.state["installed_at"] = time.strftime("%Y-%m-%d %H:%M")
            save_state(self.state)

    def autodetect_exe(self) -> str | None:
        exe = find_game_exe(self.cfg)
        if exe:
            self.cfg["game_exe"] = exe
            save_config(self.cfg)
            self.log(f"Found game: {exe}")
        return exe

    # -- operations --
    def check(self) -> dict:
        if not self.source_configured():
            raise UpdateError("No download link set. Open Settings and paste the "
                              "EROLABS PC download link.")
        self.emit("status", phase="checking")
        page_text = ""
        if self.cfg.get("update_mode") == "page":
            link, page_text = find_link_on_page(self.cfg["page_url"], self.cfg["page_link_regex"])
            self.log(f"Found link on page: {link}")
        else:
            link = self.cfg["download_url"].strip()
            if self.cfg.get("update_mode", "auto") == "auto":
                newer = discover_newer(link, self.state,
                                       int(self.cfg.get("discover_max_days") or 120), self.log)
                if newer and newer != link:
                    self.log(f"Found a newer build: {newer}")
                    link = newer
                    self.cfg["download_url"] = newer      # remember the newest known link
                    save_config(self.cfg)
        info = probe(link)
        if "text/html" in info.get("content_type", "").lower():
            raise UpdateError(
                "That link opens a web page, not the game download. Paste the link "
                "of the PC download itself (it usually ends in .exe or .zip), or "
                "switch Settings > Updates > Mode to 'page'.")
        info["fingerprint"] = fingerprint(info)
        info["version"] = extract_version(self.cfg.get("version_regex", ""),
                                          info["filename"], info["final_url"], page_text)
        info["checked_at"] = time.strftime("%Y-%m-%d %H:%M")
        self.remote = info
        self.state["last_remote"] = info
        self.state["last_check"] = time.time()
        save_state(self.state)
        self.log(f"Remote: {info['filename']} ({human_size(info['length'])})"
                 f"{' v' + info['version'] if info['version'] else ''} "
                 f"-> {'UPDATE AVAILABLE' if self.update_available() else 'up to date'}")
        return info

    def update(self) -> None:
        if not self.lock.acquire(blocking=False):
            return
        try:
            self.cancel.clear()
            info = self.remote
            fresh = time.time() - float(self.state.get("last_check") or 0) < 120
            if not (info and fresh):
                info = self.check()
            self.emit("status", phase="downloading")

            def progress(done, total, speed):
                eta = ((total - done) / speed) if (total and speed) else None
                self.emit("progress", done=done, total=total, speed=speed, eta=eta)

            path = download(info["url"], info["filename"], info.get("length"),
                            progress, self.cancel, tag=info["fingerprint"])
            self.log(f"Downloaded {path}")
            self.emit("status", phase="installing")
            ext = os.path.splitext(path)[1].lower()
            setup = zip_installer(path) if ext == ".zip" else None
            if setup:
                tmpdir = os.path.join(os.path.dirname(path), "setup")
                with zipfile.ZipFile(path) as z:
                    z.extract(setup, tmpdir)
                self.log("Running installer from the zip - follow its window if one appears.")
                run_installer(os.path.join(tmpdir, setup), self.cfg, self.log)
            elif ext == ".zip":
                if self.installed():
                    extract_zip(path, "", self.log, game_exe=self.cfg["game_exe"])
                else:
                    dest = self.cfg.get("install_dir") or default_install_dir()
                    self.cfg["install_dir"] = dest
                    save_config(self.cfg)
                    extract_zip(path, dest, self.log)
            elif ext in (".exe", ".msi"):
                self.log("Running installer - follow its window if one appears.")
                run_installer(path, self.cfg, self.log)
            else:
                raise UpdateError(f"Don't know how to install '{os.path.basename(path)}' "
                                  "(expected .exe, .msi or .zip).")
            self.mark_up_to_date()
            if not self.installed():
                self.autodetect_exe()
            if not self.cfg.get("keep_installers"):
                shutil.rmtree(os.path.dirname(path), ignore_errors=True)
            self.log("Update finished.")
        finally:
            self.lock.release()

    def play(self):
        proc = launch_game(self.cfg)
        self.log(f"Game started (pid {proc.pid}).")
        self.state["last_played"] = time.strftime("%Y-%m-%d %H:%M")
        save_state(self.state)
        return proc


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------

def cli(argv: list[str]) -> int:
    core = Core(emit=lambda kind, **kw: print(kw["text"]) if kind == "log" else None)
    try:
        if "--config" in argv:
            print(CONFIG_PATH)
            return 0
        if "--check" in argv:
            core.check()
            return 10 if core.update_available() else 0
        if "--update" in argv or "--play" in argv:
            if core.source_configured():
                core.check()
                if core.update_available() or not core.installed():
                    last = [0.0]

                    def prog(kind, **kw):
                        if kind == "log":
                            print(kw["text"])
                        elif kind == "progress" and time.monotonic() - last[0] > 2:
                            last[0] = time.monotonic()
                            pct = (kw["done"] / kw["total"] * 100) if kw["total"] else 0
                            print(f"  {pct:5.1f}%  {human_size(kw['done'])}/"
                                  f"{human_size(kw['total'])}  {human_size(kw['speed'])}/s")
                    core.emit = prog
                    core.update()
            if "--play" in argv:
                if not core.installed():
                    core.autodetect_exe()
                core.play()
            return 0
    except (UpdateError, urllib.error.URLError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------

def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    FONT = "Segoe UI" if IS_WIN else "DejaVu Sans"
    ACCENT, ACCENT_HOVER, ACCENT_TEXT = "#f3c84b", "#ffd96b", "#1b1b22"
    DISABLED, PANEL, TEXT, SUBTEXT = "#565a6e", "#0c0f1c", "#f2f3f7", "#9aa0b8"

    def rounded(c, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return c.create_polygon(pts, smooth=True, **kw)

    class App:
        def __init__(self, root: tk.Tk):
            self.root = root
            self.q: queue.Queue = queue.Queue()
            self.core = Core(emit=lambda kind, **kw: self.q.put((kind, kw)))
            self.phase = "idle"          # idle | checking | downloading | installing | paused
            self.error = ""
            self.message = ""
            self.prog = None
            self.hover = None
            self.bg_img = None
            self.bg_src = None

            root.title(f"{APP_NAME} - {GAME_TITLE}")
            root.geometry("1120x630")
            root.minsize(880, 520)
            root.configure(bg=PANEL)
            self.c = tk.Canvas(root, highlightthickness=0, bg=PANEL)
            self.c.pack(fill="both", expand=True)
            self.c.bind("<Configure>", lambda e: self.redraw(full=True))
            self.c.bind("<Motion>", self.on_motion)
            self.c.bind("<Button-1>", self.on_click)
            self.c.bind("<Leave>", lambda e: self.set_hover(None))

            self.menu = tk.Menu(root, tearoff=0)
            self.menu.add_command(label="Settings...", command=self.open_settings)
            self.menu.add_command(label="Check for updates",
                                  command=lambda: self.start_check(manual=True))
            self.menu.add_command(label="Set game folder...", command=self.game_folder_dialog)
            self.menu.add_command(label="Find installed game", command=self.find_game)
            self.menu.add_command(label="Mark current version as installed",
                                  command=self.mark_installed)
            self.menu.add_separator()
            self.menu.add_command(label="Open game folder", command=self.open_game_folder)
            self.menu.add_command(label="Open EROLABS game page",
                                  command=lambda: webbrowser.open(self.core.cfg["game_page_url"]))
            self.menu.add_command(label="Open logs folder",
                                  command=lambda: (os.makedirs(LOG_DIR, exist_ok=True),
                                                   open_path(LOG_DIR)))

            self.load_background()
            root.after(100, self.poll)
            if not self.core.installed():
                threading.Thread(target=self._bg_find, daemon=True).start()
            if self.core.cfg.get("check_on_start") and self.core.source_configured():
                root.after(400, self.start_check)
            elif not self.core.source_configured():
                self.message = "Update checks are off - open the menu (\u2630) > Check for updates to set them up."
            self.schedule_auto_check()

        # ---------- background ----------
        def load_background(self):
            self.bg_src = None
            self._bg_cache_key = None
            path = self.core.cfg.get("background_image") or DEFAULT_BACKGROUND
            if path and os.path.isfile(path):
                try:
                    try:
                        from PIL import Image  # optional
                        self.bg_src = ("pil", Image.open(path).convert("RGB"))
                    except ImportError:
                        self.bg_src = ("tk", tk.PhotoImage(file=path))
                except Exception as e:  # noqa: BLE001
                    self.message = f"Could not load background: {e}"

        def draw_background(self, w, h):
            c = self.c
            if self.bg_src:
                kind, img = self.bg_src
                try:
                    if kind == "pil":
                        # Hand Tk plain PNG data instead of using PIL.ImageTk, which
                        # breaks in some standalone Linux builds.
                        import base64
                        import io
                        from PIL import Image
                        if self._bg_cache_key != (w, h):
                            iw, ih = img.size
                            scale = max(w / iw, h / ih)
                            im = img.resize((max(1, int(iw * scale)), max(1, int(ih * scale))),
                                            Image.LANCZOS)
                            buf = io.BytesIO()
                            im.save(buf, "PNG", compress_level=1)
                            self.bg_img = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
                            self._bg_cache_key = (w, h)
                    else:
                        iw, ih = img.width(), img.height()
                        zoom = max(1, -(-w // iw), -(-h // ih)) if (iw < w or ih < h) else 1
                        self.bg_img = img.zoom(zoom) if zoom > 1 else img
                    c.create_image(w // 2, h // 2, image=self.bg_img, tags="bg")
                    return
                except Exception as e:  # noqa: BLE001
                    self.core.log(f"Background image failed, using the plain one: {e}")
                    self.bg_src = None
            # Built-in gradient backdrop
            top, mid, bot = (0x1d, 0x12, 0x3a), (0x2a, 0x1b, 0x4d), (0x08, 0x14, 0x2b)
            step = 4
            for y in range(0, h, step):
                t = y / max(1, h)
                a, b, tt = (top, mid, t / 0.45) if t < 0.45 else (mid, bot, (t - 0.45) / 0.55)
                col = "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * tt) for i in range(3))
                c.create_rectangle(0, y, w, y + step, fill=col, outline="", tags="bg")
            # soft "garden" motifs
            for i, (cx, cy, r) in enumerate([(w * 0.78, h * 0.32, 220), (w * 0.9, h * 0.6, 140),
                                             (w * 0.62, h * 0.12, 90)]):
                for k in range(6):
                    rr = r - k * 16
                    shade = 0x3a + k * 6
                    c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr,
                                  outline="#%02x%02x%02x" % (shade + 20, shade - 10, shade + 50),
                                  width=1, tags="bg")
            for i in range(60):
                x = (i * 97) % max(1, w)
                y = (i * 53) % max(1, int(h * 0.7))
                c.create_oval(x, y, x + 2, y + 2, fill="#cfc6ff", outline="", tags="bg")
            c.create_text(56, 70, anchor="w", text="MUV-LUV", fill="#ffffff",
                          font=(FONT, 40, "bold"), tags="bg")
            c.create_text(58, 122, anchor="w", text="GIRLS GARDEN  X", fill="#f3c84b",
                          font=(FONT, 26, "bold"), tags="bg")
            c.create_text(60, 158, anchor="w", text="unofficial launcher & updater",
                          fill="#b9b3d9", font=(FONT, 11), tags="bg")

        # ---------- drawing ----------
        def layout(self):
            w, h = self.c.winfo_width(), self.c.winfo_height()
            bw, bh = 250, 62
            bx2, by2 = w - 44, h - 30
            play = (bx2 - bw, by2 - bh, bx2, by2)
            gear = (play[0] - 14 - bh, play[1], play[0] - 14, play[3])
            return w, h, play, gear

        def button_state(self):
            core = self.core
            if self.phase == "checking":
                return "Checking...", False
            if self.phase == "downloading":
                pct = ""
                if self.prog and self.prog.get("total"):
                    pct = f"  {self.prog['done'] / self.prog['total'] * 100:.0f}%"
                return f"Pause{pct}", True
            if self.phase == "installing":
                return "Installing...", False
            if self.phase == "paused":
                return "Resume", True
            if not core.source_configured() and not core.installed():
                return "Set Up", True
            if not core.installed():
                return ("Install Game", True) if core.source_configured() else ("Set Up", True)
            if core.update_available():
                return "Update", True
            return "Start Game", True

        def redraw(self, full=False):
            c = self.c
            w, h, play, gear = self.layout()
            if w < 10:
                return
            if full:
                c.delete("bg")
                self.draw_background(w, h)
            c.delete("dyn")
            # bottom panel
            c.create_rectangle(0, h - 122, w, h, fill=PANEL, outline="", tags="dyn")
            c.create_line(0, h - 122, w, h - 122, fill=ACCENT, width=2, tags="dyn")

            # main button
            label, enabled = self.button_state()
            fill = (ACCENT_HOVER if self.hover == "play" else ACCENT) if enabled else DISABLED
            rounded(c, *play, 14, fill=fill, outline="", tags=("dyn", "play"))
            c.create_text((play[0] + play[2]) / 2, (play[1] + play[3]) / 2, text=label,
                          fill=ACCENT_TEXT if enabled else "#d0d2dc",
                          font=(FONT, 16, "bold"), tags=("dyn", "play"))
            # gear button
            gfill = "#3a4163" if self.hover == "gear" else "#272c45"
            rounded(c, *gear, 12, fill=gfill, outline="", tags=("dyn", "gear"))
            c.create_text((gear[0] + gear[2]) / 2, (gear[1] + gear[3]) / 2, text="\u2630",
                          fill=TEXT, font=(FONT, 18), tags=("dyn", "gear"))

            # status text
            left = 44
            right = gear[0] - 30
            status, sub = self.status_lines()
            c.create_text(left, h - 92, anchor="w", text=status, fill=TEXT,
                          font=(FONT, 13, "bold"), width=right - left, tags="dyn")
            c.create_text(left, h - 66, anchor="w", text=sub, fill=SUBTEXT,
                          font=(FONT, 10), width=right - left, tags="dyn")
            # progress bar
            if self.phase in ("downloading", "installing", "paused", "checking"):
                y = h - 40
                c.create_rectangle(left, y, right, y + 6, fill="#262b42", outline="", tags="dyn")
                frac = 0.0
                if self.prog and self.prog.get("total"):
                    frac = min(1.0, self.prog["done"] / self.prog["total"])
                if self.phase == "installing":
                    frac = 1.0
                if self.phase == "checking":
                    t = (time.monotonic() * 0.8) % 1.0
                    x1 = left + (right - left) * t
                    c.create_rectangle(x1, y, min(right, x1 + 120), y + 6, fill=ACCENT,
                                       outline="", tags="dyn")
                elif frac > 0:
                    c.create_rectangle(left, y, left + (right - left) * frac, y + 6,
                                       fill=ACCENT if self.phase != "paused" else "#8a8fa8",
                                       outline="", tags="dyn")

            # top-right version info
            st = self.core.state
            inst = ("v" + st["installed_version"]) if st.get("installed_version") else ("unknown" if self.core.installed() else "not installed")
            rem = ("v" + self.core.remote["version"]) if (self.core.remote or {}).get("version") else (
                "?" if self.core.remote else "not checked")
            rounded(c, w - 360, 8, w - 10, 54, 10, fill="#0c0f1c", outline="", tags="dyn")
            c.create_text(w - 24, 22, anchor="e", fill="#d6d8e6", font=(FONT, 10),
                          text=f"Installed: {inst}    Latest: {rem}", tags="dyn")
            c.create_text(w - 24, 42, anchor="e", fill="#7d84a3", font=(FONT, 9),
                          text=f"{APP_NAME} {APP_VERSION}", tags="dyn")

        def status_lines(self):
            core = self.core
            r = core.remote or {}
            if self.error:
                return "Something went wrong", self.error
            if self.phase == "checking":
                return "Checking for updates...", "Contacting the download server"
            if self.phase in ("downloading", "paused"):
                p = self.prog or {}
                head = "Downloading update" if core.installed() else "Downloading game"
                if self.phase == "paused":
                    head = "Download paused"
                sub = (f"{human_size(p.get('done'))} / {human_size(p.get('total'))}"
                       f"    {human_size(p.get('speed') or 0)}/s"
                       f"    ETA {human_eta(p.get('eta'))}")
                return head, sub
            if self.phase == "installing":
                return "Installing...", self.message or "Follow the installer window if it opens"
            if not core.source_configured():
                if core.installed():
                    return "Ready to play", self.message or (
                        "Update checks are off - add the EROLABS PC download link "
                        "(menu > Check for updates shows how).")
                return "Welcome!", self.message or "Open the menu and set the download link."
            if not core.installed():
                if r:
                    return "Game not installed", f"{r.get('filename')}  ({human_size(r.get('length'))})"
                return "Game not installed", self.message or "Check for updates to begin."
            if core.update_available():
                sz = human_size(r.get("length"))
                ver = f"v{r['version']}  " if r.get("version") else ""
                return "Update available", f"{ver}{r.get('filename', '')}  ({sz})"
            last = r.get("checked_at", "never")
            return "Ready to play", self.message or f"Up to date - last checked {last}"

        # ---------- events ----------
        def hit(self, x, y):
            _, _, play, gear = self.layout()
            if play[0] <= x <= play[2] and play[1] <= y <= play[3]:
                return "play"
            if gear[0] <= x <= gear[2] and gear[1] <= y <= gear[3]:
                return "gear"
            return None

        def set_hover(self, what):
            if what != self.hover:
                self.hover = what
                self.c.configure(cursor="hand2" if what else "")
                self.redraw()

        def on_motion(self, e):
            self.set_hover(self.hit(e.x, e.y))

        def on_click(self, e):
            what = self.hit(e.x, e.y)
            if what == "gear":
                _, _, _, gear = self.layout()
                self.menu.update_idletasks()
                self.menu.tk_popup(self.c.winfo_rootx() + int(gear[0]),
                                   self.c.winfo_rooty() + int(gear[1])
                                   - self.menu.winfo_reqheight() - 6)
            elif what == "play":
                self.on_main_button()

        def on_main_button(self):
            label, enabled = self.button_state()
            if not enabled:
                return
            if label.startswith("Pause"):
                self.core.cancel.set()
            elif label in ("Resume", "Update", "Install Game"):
                self.start_update()
            elif label == "Set Up":
                self.open_settings()
            elif label == "Start Game":
                self.start_game()

        # ---------- actions ----------
        def run_bg(self, fn, phase):
            self.error = ""
            self.message = ""
            self.phase = phase
            self.redraw()

            def worker():
                try:
                    fn()
                    self.q.put(("done", {}))
                except Cancelled:
                    self.q.put(("paused", {}))
                except Exception as ex:  # noqa: BLE001
                    msg = str(ex)
                    if isinstance(ex, urllib.error.HTTPError):
                        msg = f"Server answered HTTP {ex.code} {ex.reason}. The link may have expired - copy a fresh one."
                    elif isinstance(ex, urllib.error.URLError):
                        msg = f"Network error: {ex.reason}"
                    self.q.put(("error", {"text": msg}))
            threading.Thread(target=worker, daemon=True).start()

        def start_check(self, manual=False):
            if not self.core.source_configured():
                if manual and messagebox.askyesno(
                        APP_NAME,
                        "Update checks aren't set up yet.\n\n"
                        "The launcher needs the EROLABS PC download link to know when a "
                        "new version is out.\n\n"
                        "1. Log in at ero-labs.com and open the Muv-Luv Girls Garden X page\n"
                        "2. Right-click the PC download button > Copy link address\n"
                        "   (or start the download, copy the link from your browser's\n"
                        "   Downloads page with Ctrl+J, then cancel it)\n"
                        "3. Paste it under Settings > Updates > PC download link\n\n"
                        "Open the EROLABS page and Settings now?"):
                    webbrowser.open(self.core.cfg["game_page_url"])
                    self.open_settings()
                return
            if self.phase not in ("idle", "paused"):
                if manual:
                    messagebox.showinfo(APP_NAME, "Already busy - please wait a moment.")
                return
            self._manual = manual
            self.run_bg(self.core.check, "checking")

        def start_update(self):
            self._manual = False
            if self.phase in ("idle", "paused"):
                self.run_bg(self.core.update, "checking")

        def start_game(self):
            try:
                self.core.play()
                self.message = "Game launched. Have fun, Commander!"
                self.redraw()
                if self.core.cfg.get("close_on_launch"):
                    self.root.after(1500, self.root.destroy)
            except Exception as ex:  # noqa: BLE001
                self.error = str(ex)
                self.redraw()

        def _bg_find(self):
            exe = self.core.autodetect_exe()
            self.q.put(("found" if exe else "notfound", {"exe": exe}))

        def first_run_done(self):
            self.core.state["setup_prompted"] = True
            save_state(self.core.state)

        def confirm_found(self, exe):
            """First start, game found automatically: confirm it's the right one."""
            if self.core.state.get("setup_prompted"):
                return
            self.first_run_done()
            if not messagebox.askyesno(
                    APP_NAME, f"Found {GAME_TITLE} here:\n\n{os.path.dirname(exe)}\n\n"
                              "Is this your game folder?"):
                self.game_folder_dialog()

        def game_folder_dialog(self):
            """Ask where the game is (or where to install it)."""
            self.first_run_done()
            win = tk.Toplevel(self.root)
            win.title("Game folder")
            win.configure(bg=PANEL)
            win.resizable(False, False)
            win.transient(self.root)
            frm = tk.Frame(win, bg=PANEL, padx=28, pady=22)
            frm.pack(fill="both", expand=True)
            tk.Label(frm, text=f"Where is {GAME_TITLE}?", bg=PANEL, fg=TEXT,
                     font=(FONT, 15, "bold")).pack(anchor="w")
            msg = ("The launcher couldn't find the game on this computer." if not self.core.installed()
                   else f"Current game:\n{self.core.cfg.get('game_exe')}")
            tk.Label(frm, text=msg, bg=PANEL, fg=SUBTEXT, font=(FONT, 10), justify="left",
                     wraplength=440).pack(anchor="w", pady=(6, 16))

            def big(text, sub, cmd, primary=False):
                b = tk.Button(frm, text=f"{text}\n{sub}", command=cmd, justify="left", anchor="w",
                              font=(FONT, 11, "bold" if primary else "normal"), padx=14, pady=8,
                              relief="flat", cursor="hand2",
                              bg=ACCENT if primary else "#272c45",
                              fg=ACCENT_TEXT if primary else TEXT,
                              activebackground=ACCENT_HOVER if primary else "#3a4163",
                              activeforeground=ACCENT_TEXT if primary else TEXT)
                b.pack(fill="x", pady=4)

            def have_it():
                d = filedialog.askdirectory(parent=win, title="Select the game folder",
                                            mustexist=True)
                if not d:
                    return
                exe = find_game_exe(self.core.cfg, only=[d])
                if not exe:
                    if not messagebox.askyesno(APP_NAME, "No game .exe was found in that folder.\n"
                                                         "Pick the game's .exe file yourself?",
                                               parent=win):
                        return
                    exe = filedialog.askopenfilename(
                        parent=win, initialdir=d, title="Select the game .exe",
                        filetypes=[("Windows program", "*.exe"), ("All files", "*")])
                    if not exe:
                        return
                self.core.cfg["game_exe"] = exe
                self.core.cfg["install_dir"] = d
                save_config(self.core.cfg)
                self.core.log(f"Game folder set: {exe}")
                win.destroy()
                self.message = "Game folder set."
                self.redraw()
                if self.core.source_configured():
                    self.root.after(300, lambda: self.start_check(manual=True))

            def install_here():
                d = filedialog.askdirectory(parent=win, title="Choose where to install the game")
                if not d:
                    return
                self.core.cfg["install_dir"] = d
                self.core.cfg["game_exe"] = ""
                save_config(self.core.cfg)
                win.destroy()
                self.message = f"The game will be installed to {d}"
                self.redraw()
                if messagebox.askyesno(APP_NAME, f"Install {GAME_TITLE} to:\n{d}\n\nStart the download now?"):
                    self.start_update()

            big("I have the game", "Choose the folder it's installed in", have_it, primary=True)
            big("Install the game", "Choose a folder to download and install it to", install_here)
            big("Not now", "You can do this later from the \u2630 menu > Set game folder", win.destroy)
            win.update_idletasks()
            x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 3
            win.geometry(f"+{max(0, x)}+{max(0, y)}")
            win.grab_set()

        def find_game(self):
            exe = self.core.autodetect_exe()
            if exe:
                messagebox.showinfo(APP_NAME, f"Found the game:\n{exe}")
            else:
                if messagebox.askyesno(APP_NAME, "Couldn't find the game automatically.\n"
                                                 "Pick the game .exe yourself?"):
                    p = filedialog.askopenfilename(
                        title="Select the game executable",
                        filetypes=[("Windows executable", "*.exe"), ("All files", "*")])
                    if p:
                        self.core.cfg["game_exe"] = p
                        save_config(self.core.cfg)
            self.redraw()

        def mark_installed(self):
            if not self.core.remote:
                messagebox.showinfo(APP_NAME, "Check for updates first.")
                return
            self.core.mark_up_to_date()
            self.message = "Marked as up to date."
            self.redraw()

        def open_game_folder(self):
            exe = self.core.cfg.get("game_exe")
            d = os.path.dirname(exe) if exe else self.core.cfg.get("install_dir")
            if d and os.path.isdir(d):
                open_path(d)
            else:
                messagebox.showinfo(APP_NAME, "Game folder not known yet.")

        def schedule_auto_check(self):
            mins = int(self.core.cfg.get("auto_check_minutes") or 0)
            if mins > 0:
                self.root.after(mins * 60_000, self._auto_check)

        def _auto_check(self):
            if self.phase == "idle" and self.core.source_configured():
                self._auto = True
                self.run_bg(self.core.check, "checking")
            self.schedule_auto_check()

        # ---------- queue pump ----------
        def poll(self):
            changed = False
            try:
                while True:
                    kind, kw = self.q.get_nowait()
                    changed = True
                    if kind == "status":
                        self.phase = kw["phase"]
                    elif kind == "progress":
                        self.prog = kw
                    elif kind == "log":
                        if self.phase == "installing":
                            self.message = kw["text"][:160]
                    elif kind == "done":
                        self.phase = "idle"
                        self.prog = None
                        self.after_check()
                    elif kind == "paused":
                        self.phase = "paused"
                    elif kind == "error":
                        self.phase = "paused" if self.prog else "idle"
                        self.error = kw["text"]
                        if getattr(self, "_manual", False):
                            self._manual = False
                            self.root.after(50, lambda t=kw["text"]: messagebox.showerror(
                                APP_NAME, "Update check failed:\n\n" + t))
                    elif kind == "found":
                        self.root.after(300, lambda e=kw["exe"]: self.confirm_found(e))
                    elif kind == "notfound":
                        if not self.core.state.get("setup_prompted"):
                            self.root.after(300, self.game_folder_dialog)
            except queue.Empty:
                pass
            if changed or self.phase == "checking":
                self.redraw()
            self.root.after(100 if self.phase != "idle" else 250, self.poll)

        def after_check(self):
            auto = getattr(self, "_auto", False)
            self._auto = False
            manual = getattr(self, "_manual", False)
            self._manual = False
            if manual:
                self.root.after(50, self.report_check)
            if self.core.update_available() and self.core.installed():
                self.root.title(f"[Update available] {APP_NAME} - {GAME_TITLE}")
                if auto:
                    notify(GAME_TITLE, "A new update is available.")
                    self.root.bell()
                    if self.core.cfg.get("auto_update"):
                        self.root.after(500, self.start_update)
            else:
                self.root.title(f"{APP_NAME} - {GAME_TITLE}")

        def report_check(self):
            r = self.core.remote or {}
            ver = f" (v{r['version']})" if r.get("version") else ""
            name = r.get("filename", "?")
            if not self.core.installed():
                messagebox.showinfo(APP_NAME, f"Latest build: {name}{ver}\n\n"
                                    "The game isn't installed (or wasn't found). Click "
                                    "'Install Game', or use 'Find installed game'.")
            elif not self.core.state.get("installed_fingerprint"):
                if messagebox.askyesno(
                        APP_NAME,
                        f"Latest build on EROLABS: {name}{ver}\n\n"
                        "The launcher doesn't know which version you have yet, because "
                        "the game was installed without it.\n\n"
                        "Is your installed game already this latest version?\n"
                        "Yes = remember it as installed.   No = show the Update button."):
                    self.core.mark_up_to_date()
                    self.message = "Marked as up to date."
                    self.redraw()
            elif self.core.update_available():
                messagebox.showinfo(APP_NAME, f"Update available: {name}{ver}\n\n"
                                    "Click 'Update' to download and install it.")
            else:
                messagebox.showinfo(APP_NAME, f"You're up to date{ver}.")

        # ---------- settings dialog ----------
        def open_settings(self):
            cfg = self.core.cfg
            win = tk.Toplevel(self.root)
            win.title("Settings")
            win.geometry("720x560")
            win.transient(self.root)
            win.grab_set()
            nb = ttk.Notebook(win)
            nb.pack(fill="both", expand=True, padx=10, pady=10)
            vars_: dict[str, tk.Variable] = {}

            def row(parent, r, label, key, browse=None, kind="entry", values=None, hint=None):
                ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=6, pady=4)
                if kind == "bool":
                    v = tk.BooleanVar(value=bool(cfg.get(key)))
                    ttk.Checkbutton(parent, variable=v).grid(row=r, column=1, sticky="w")
                elif kind == "combo":
                    v = tk.StringVar(value=str(cfg.get(key, "")))
                    ttk.Combobox(parent, textvariable=v, values=values, state="readonly",
                                 width=20).grid(row=r, column=1, sticky="w", padx=6)
                else:
                    v = tk.StringVar(value=str(cfg.get(key, "")))
                    ttk.Entry(parent, textvariable=v, width=62).grid(row=r, column=1,
                                                                     sticky="we", padx=6)
                if browse:
                    def pick(v=v, browse=browse):
                        if browse == "dir":
                            p = filedialog.askdirectory(parent=win)
                        else:
                            p = filedialog.askopenfilename(parent=win)
                        if p:
                            v.set(p)
                    ttk.Button(parent, text="Browse", command=pick).grid(row=r, column=2, padx=4)
                if hint:
                    ttk.Label(parent, text=hint, foreground="#777", wraplength=520).grid(
                        row=r + 1, column=1, columnspan=2, sticky="w", padx=6)
                vars_[key] = v

            g = ttk.Frame(nb)
            nb.add(g, text="Updates")
            g.columnconfigure(1, weight=1)
            row(g, 0, "Mode", "update_mode", kind="combo", values=["auto", "direct", "page"])
            row(g, 1, "PC download link", "download_url",
                hint="auto = also searches the EROLABS server for newer builds. Paste a new "
                     "link here anytime (EROLABS game page > PC download > copy link).")
            row(g, 3, "Page URL (page mode)", "page_url")
            row(g, 4, "Link regex (page mode)", "page_link_regex")
            row(g, 5, "Version regex", "version_regex")
            row(g, 6, "Check on start", "check_on_start", kind="bool")
            row(g, 7, "Auto-check (minutes)", "auto_check_minutes",
                hint="0 = off. The launcher must stay open for this.")
            row(g, 9, "Auto-download updates", "auto_update", kind="bool")
            row(g, 10, "Keep installers", "keep_installers", kind="bool")

            gm = ttk.Frame(nb)
            nb.add(gm, text="Game")
            gm.columnconfigure(1, weight=1)
            row(gm, 0, "Game executable", "game_exe", browse="file")
            row(gm, 1, "Install folder (.zip)", "install_dir", browse="dir",
                hint="Only used if the download is a .zip. Leave empty for the default.")
            row(gm, 3, "Launch arguments", "game_args")
            row(gm, 4, "Close launcher on start", "close_on_launch", kind="bool")
            row(gm, 5, "Background image", "background_image", browse="file",
                hint="Leave empty for the default artwork. PNG/GIF (JPG etc. need Pillow).")
            row(gm, 7, "EROLABS game page", "game_page_url")

            lx = ttk.Frame(nb)
            nb.add(lx, text="Linux")
            lx.columnconfigure(1, weight=1)
            row(lx, 0, "Runner", "runner", kind="combo", values=["auto", "umu", "wine", "custom"],
                hint="auto = umu-run (Proton) if installed, otherwise wine.")
            row(lx, 2, "Runner path", "runner_path", browse="file")
            row(lx, 3, "Wine prefix", "wine_prefix", browse="dir")
            row(lx, 4, "Proton path (umu)", "proton_path", browse="dir",
                hint="Optional. e.g. ~/.steam/root/compatibilitytools.d/GE-Proton9-20. "
                     "Empty = umu picks the latest UMU-Proton.")
            row(lx, 6, "Use gamemode", "gamemode", kind="bool")
            ttk.Label(lx, text="Extra env (KEY=VALUE per line)").grid(row=7, column=0,
                                                                      sticky="nw", padx=6)
            env_txt = tk.Text(lx, height=5, width=60)
            env_txt.grid(row=7, column=1, columnspan=2, sticky="we", padx=6, pady=4)
            env_txt.insert("1.0", "\n".join(f"{k}={v}" for k, v in cfg.get("extra_env", {}).items()))
            if IS_WIN:
                ttk.Label(lx, text="(These settings are ignored on Windows.)",
                          foreground="#777").grid(row=8, column=1, sticky="w", padx=6)

            def save():
                for k, v in vars_.items():
                    val = v.get()
                    if isinstance(DEFAULT_CONFIG.get(k), bool):
                        val = bool(val)
                    elif isinstance(DEFAULT_CONFIG.get(k), int):
                        try:
                            val = max(0, int(str(val).strip() or 0))
                        except ValueError:
                            val = DEFAULT_CONFIG[k]
                    else:
                        val = str(val).strip()
                    cfg[k] = val
                env = {}
                for line in env_txt.get("1.0", "end").splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        if k.strip():
                            env[k.strip()] = v.strip()
                cfg["extra_env"] = env
                save_config(cfg)
                self.load_background()
                self.error = ""
                self.message = "Settings saved."
                win.destroy()
                self.redraw(full=True)
                if self.core.source_configured() and self.phase == "idle":
                    self.start_check()

            bar = ttk.Frame(win)
            bar.pack(fill="x", padx=10, pady=(0, 10))
            ttk.Button(bar, text="Open config folder",
                       command=lambda: open_path(config_dir())).pack(side="left")
            ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right")
            ttk.Button(bar, text="Save", command=save).pack(side="right", padx=6)

    root = tk.Tk()
    try:
        if IS_WIN and getattr(sys, "frozen", False):
            root.iconbitmap(default=sys.executable)   # use the .exe's own icon
        elif os.path.isfile(resource_path("assets", "icon.png")):
            root._icon = tk.PhotoImage(file=resource_path("assets", "icon.png"))
            root.iconphoto(True, root._icon)          # window/taskbar icon on Linux
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


def main() -> None:
    if IS_WIN:
        try:  # crisp text on high-DPI Windows displays
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    args = sys.argv[1:]
    if args:
        if "-h" in args or "--help" in args:
            print(__doc__)
            sys.exit(0)
        sys.exit(cli(args))
    try:
        run_gui()
    except ImportError:
        print("Tkinter is missing. On Linux install it with your package manager, e.g.\n"
              "  sudo apt install python3-tk   |   sudo pacman -S tk   |   sudo dnf install python3-tkinter",
              file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
