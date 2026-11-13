"""One sync: GOG Galaxy for the library, the Steam client for fresh Steam playtime."""
from __future__ import annotations

from datetime import datetime

from . import galaxy, steam, store


def _steam_only_game(key: str, minutes: int, when: str | None, info: dict, names: dict) -> dict | None:
    appid = key.split("_", 1)[1]
    name = info.get("name") or names.get(appid)
    if not name or info.get("type") not in (None, "game"):
        return None  # tools, soundtracks, servers and unknown ids
    return {
        "id": key, "keys": [key], "title": name, "platforms": ["Steam"], "minutes": minutes,
        "minutes_by_platform": {"Steam": minutes} if minutes else {},
        "last_played": when[:10] if when else None, "added": None,
        "genres": info.get("genres") or [], "themes": [], "score": info.get("score"), "year": info.get("year"),
        "developers": [], "cover": info.get("cover"), "summary": "", "achievements": None, "hidden": False,
    }


def run(db: str | None = None, log=print) -> dict:
    """Read everything, save data/library.json and return it with a short report."""
    report = []
    st = None
    try:
        st = steam.read_playtime()
    except (OSError, ValueError) as e:
        report.append(f"Steam skipped: {e}")
    overrides = st["apps"] if st else {}

    games = galaxy.read_library(db, overrides)
    report.append(f"GOG Galaxy: {len(games)} games")

    if st:
        missing = sorted(galaxy.unresolved_keys())
        details = steam.app_details([k.split("_", 1)[1] for k in missing], log=log) if missing else {}
        added = [g for g in (_steam_only_game(k, *overrides[k], details.get(k.split("_", 1)[1]) or {}, st["names"])
                             for k in missing) if g]
        games += added
        games.sort(key=lambda g: g["title"].lower())
        fresh = datetime.fromtimestamp(st["updated"]).strftime("%Y-%m-%d %H:%M")
        report.append(f"Steam: playtime for {len(overrides)} apps (as of {fresh}), "
                      f"{len(added)} games Galaxy didn't list")

    data = store.save_library(games)
    data["report"] = report
    return data
