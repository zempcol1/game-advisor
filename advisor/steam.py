"""Live playtime from the Steam client's own files on this PC.

GOG Galaxy's Steam data often lags months behind and misses new games. The Steam client keeps
per-account playtime and last-played times in userdata/<account>/config/localconfig.vdf, updated
as you play. We only read these files; Steam is never contacted or changed.

For Steam games that Galaxy doesn't know, names and genres come from Steam's public store API
(only the game's app id is sent), cached in data/steam_apps.json.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from . import store

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')
STORE_API = "https://store.steampowered.com/api/appdetails?appids={}&l=english"
CACHE = store.DATA_DIR / "steam_apps.json"
LOOKUPS_PER_SYNC = 60


def parse_vdf(text: str) -> dict:
    """Parse Valve's text KeyValues format into nested dicts."""
    stack: list[dict] = [{}]
    key = None
    for m in _TOKEN.finditer(text):
        s, brace = m.group(1), m.group(2)
        if brace == "{":
            child: dict = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
        elif key is None:
            key = s
        else:
            stack[-1][key] = s.replace('\\"', '"').replace("\\\\", "\\")
            key = None
    return stack[0]


def _ci(d: dict, *path: str) -> dict:
    """Walk nested dicts with case-insensitive keys (Steam isn't consistent)."""
    for p in path:
        d = next((v for k, v in d.items() if k.lower() == p.lower() and isinstance(v, dict)), {})
    return d


def steam_dir(path: str | None = None) -> Path | None:
    candidates = []
    if path:
        candidates.append(path)
    elif os.environ.get("STEAM_DIR"):
        candidates.append(os.environ["STEAM_DIR"])
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            candidates.append(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        pass
    candidates += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    for c in candidates:
        p = Path(c)
        if (p / "userdata").is_dir():
            return p
    return None


def _localconfig(root: Path) -> Path | None:
    """The localconfig of the account that played most recently on this PC."""
    files = [p for p in (root / "userdata").glob("*/config/localconfig.vdf") if p.parent.parent.name != "0"]
    return max(files, key=lambda p: p.stat().st_mtime, default=None)


def _installed_names(root: Path) -> dict[str, str]:
    """App names from the manifests of installed games, across all Steam library folders."""
    folders = {root}
    try:
        lf = parse_vdf((root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))
        for v in _ci(lf, "libraryfolders").values():
            if isinstance(v, dict) and v.get("path"):
                folders.add(Path(v["path"]))
    except OSError:
        pass
    names = {}
    for folder in folders:
        for acf in (folder / "steamapps").glob("appmanifest_*.acf"):
            try:
                st = _ci(parse_vdf(acf.read_text(encoding="utf-8", errors="replace")), "AppState")
            except OSError:
                continue
            if st.get("appid") and st.get("name"):
                names[st["appid"]] = st["name"]
    return names


def status(path: str | None = None) -> dict:
    """Where Steam is and how fresh its playtime file is, for the settings page."""
    root = steam_dir(path)
    cfg = _localconfig(root) if root else None
    return {"dir": str(root) if root else None, "found": bool(cfg),
            "updated": datetime.fromtimestamp(cfg.stat().st_mtime).strftime("%Y-%m-%d %H:%M") if cfg else None}


def read_playtime(path: str | None = None) -> dict | None:
    """{'steam_<appid>': (minutes, 'YYYY-MM-DD HH:MM' local time or None)} for every app with activity."""
    root = steam_dir(path)
    cfg = _localconfig(root) if root else None
    if not cfg:
        return None
    data = parse_vdf(cfg.read_text(encoding="utf-8", errors="replace"))
    apps = _ci(data, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
    out = {}
    for appid, v in apps.items():
        if not (isinstance(v, dict) and appid.isdigit()):
            continue
        minutes = int(v.get("Playtime") or 0)
        last = int(v.get("LastPlayed") or 0)
        if minutes or last:
            when = datetime.fromtimestamp(last).strftime("%Y-%m-%d %H:%M") if last > 0 else None
            out[f"steam_{appid}"] = (minutes, when)
    return {"apps": out, "names": _installed_names(root), "updated": cfg.stat().st_mtime}


# --- names and genres for games Galaxy doesn't know ------------------------------------

def _load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def app_details(appids: list[str], log=print) -> dict:
    """Cached store info per app id: {'name', 'type', 'genres', 'score', 'year', 'cover'} or {'missing': True}."""
    cache = _load_cache()
    todo = [a for a in appids if a not in cache][:LOOKUPS_PER_SYNC]
    for i, appid in enumerate(todo):
        try:
            req = urllib.request.Request(STORE_API.format(appid), headers={"User-Agent": "game-advisor"})
            with urllib.request.urlopen(req, timeout=10) as r:
                body = json.loads(r.read().decode("utf-8")).get(appid) or {}
        except (OSError, ValueError) as e:
            log(f"Steam store lookup stopped ({e}); the rest is tried next sync.")
            break
        d = body.get("data") if body.get("success") else None
        if d:
            year = re.search(r"\d{4}", (d.get("release_date") or {}).get("date") or "")
            cache[appid] = {
                "name": d.get("name"), "type": d.get("type"),
                "genres": [g["description"] for g in d.get("genres") or [] if g.get("description")],
                "score": (d.get("metacritic") or {}).get("score"),
                "year": int(year.group()) if year else None,
                "cover": f"https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
            }
        else:
            cache[appid] = {"missing": True}
        if i % 10 == 9:
            time.sleep(1)  # be gentle with the store API
    if todo:
        store._write(CACHE, json.dumps(cache, ensure_ascii=False, indent=1))
    return cache
