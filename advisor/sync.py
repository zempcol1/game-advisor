"""One sync: GOG Galaxy for the library, the Steam client for fresh Steam playtime."""
from __future__ import annotations

from datetime import datetime

import re

from . import galaxy, steam, store

# Steam's store names some genres differently from Galaxy; one spelling keeps the filters whole.
GENRE_NAMES = {"Simulation": "Simulator", "RPG": "Role-playing (RPG)", "Sports": "Sport"}

# Playtests, demos, trials and test servers are not games to recommend or count.
_TEST_BUILD = re.compile(
    r"\bplaytest\b|\btest server\b|\btesting grounds\b|\bstress test\b|\b(closed|open|final|technical) (alpha|beta)\b"
    r"|\((trial|demo|beta)\)|[\s:–-](demo|beta|trial)$", re.I)


def is_test_build(title: str) -> bool:
    return bool(_TEST_BUILD.search(title.strip()))


def _steam_only_game(key: str, minutes: int, when: str | None, info: dict, names: dict) -> dict | None:
    appid = key.split("_", 1)[1]
    name = info.get("name") or names.get(appid)
    if not name or info.get("type") not in (None, "game"):
        return None  # tools, soundtracks, servers and unknown ids
    genres = []
    for x in info.get("genres") or []:
        x = GENRE_NAMES.get(x, x)
        if x not in genres:
            genres.append(x)
    return {
        "id": key, "keys": [key], "title": name, "platforms": ["Steam"], "minutes": minutes,
        "minutes_by_platform": {"Steam": minutes} if minutes else {},
        "last_played": when[:10] if when else None, "added": None,
        "genres": genres, "themes": [], "score": info.get("score"), "year": info.get("year"),
        "developers": [], "cover": info.get("cover"), "summary": "", "achievements": None, "hidden": False,
    }


def run(db: str | None = None, log=print) -> dict:
    """Read everything the settings allow, save data/library.json and return it with a short report."""
    cfg = store.load_settings()
    report = []
    st = None
    if cfg["steam_playtime"]:
        try:
            st = steam.read_playtime(cfg["steam_dir"] or None)
            if not st:
                report.append("Steam client: not found on this PC")
        except (OSError, ValueError) as e:
            report.append(f"Steam skipped: {e}")
    else:
        report.append("Steam client: not read (off in Settings)")
    overrides = st["apps"] if st else {}

    skip = set(cfg["skip_platforms"])
    games = galaxy.read_library(db or cfg["galaxy_db"] or None, overrides, skip, cfg["steam_add_missing"])
    report.append(f"GOG Galaxy: {len(games)} games" + (f" (without {', '.join(sorted(skip))})" if skip else ""))

    if st:
        line = (f"Steam: playtime for {len(overrides)} apps "
                f"(as of {datetime.fromtimestamp(st['updated']).strftime('%Y-%m-%d %H:%M')})")
        if cfg["steam_add_missing"]:
            missing = sorted(galaxy.unresolved_keys())
            details = steam.app_details([k.split("_", 1)[1] for k in missing], log=log) if missing else {}
            added = [g for g in (_steam_only_game(k, *overrides[k], details.get(k.split("_", 1)[1]) or {}, st["names"])
                                 for k in missing) if g]
            before = len(games) + len(added)
            games = galaxy.merge_same_titles(games + added)
            games.sort(key=lambda g: g["title"].lower())
            merged = before - len(games)
            line += (f", {len(added)} games Galaxy didn't list"
                     + (f" ({merged} of them joined with a game Galaxy has under another store)" if merged else ""))
        report.append(line)

    if cfg["hide_test_builds"]:
        tests = [g for g in games if not g["hidden"] and is_test_build(g["title"])]
        for g in tests:
            g["hidden"] = True
        if tests:
            report.append(f"Hidden as demos, trials or test builds: {len(tests)}")

    data = store.save_library(games)
    data["report"] = report
    return data
