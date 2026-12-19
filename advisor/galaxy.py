"""Read the game library from GOG Galaxy 2.0's local database.

Galaxy keeps every connected platform (GOG, Steam, Epic, Ubisoft, Xbox, EA, Battle.net...)
in one SQLite file. We open it read-only, copy it into memory, and never write to it.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"

PLATFORMS = {
    "gog": "GOG", "steam": "Steam", "epic": "Epic", "uplay": "Ubisoft", "xboxone": "Xbox",
    "origin": "EA", "battlenet": "Battle.net", "psn": "PlayStation", "amazon": "Amazon",
    "humble": "Humble", "itch": "itch.io", "rockstar": "Rockstar", "bethesda": "Bethesda",
    "nswitch": "Switch", "generic": "Other",
}

PIECES = ("title", "originalTitle", "meta", "originalMeta", "originalImages", "summary", "myAchievementsCount")
_unresolved: set[str] = set()


def unresolved_keys() -> set[str]:
    """Override keys from the last read_library() that Galaxy has no title for."""
    return set(_unresolved)


class GalaxyError(Exception):
    pass


def find_db(path: str | None = None) -> Path:
    p = Path(path or os.environ.get("GALAXY_DB") or DEFAULT_DB)
    if not p.is_file():
        raise GalaxyError(
            f"GOG Galaxy database not found at {p}. Install GOG Galaxy 2.0, connect your platforms "
            "and let it sync once, or pass --db <path to galaxy-2.0.db>."
        )
    return p


def _snapshot(path: Path) -> sqlite3.Connection:
    """Copy the database into memory so Galaxy is never blocked or modified."""
    src = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)
    mem = sqlite3.connect(":memory:")
    try:
        src.backup(mem)
    except sqlite3.Error as e:
        raise GalaxyError(f"Could not read the Galaxy database ({e}). Close GOG Galaxy and try again.")
    finally:
        src.close()
    return mem


def _platform(release_key: str) -> str:
    prefix = release_key.split("_", 1)[0]
    return PLATFORMS.get(prefix, prefix.capitalize())


def _date(value: str | None) -> str | None:
    return value[:10] if value else None


def _local(utc: str | None) -> str | None:
    """Galaxy stores UTC ('YYYY-MM-DD HH:MM:SS'); return local time as 'YYYY-MM-DD HH:MM'."""
    if not utc:
        return None
    try:
        dt = datetime.strptime(utc[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return utc[:16]
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def _cover(images: dict) -> str | None:
    url = images.get("verticalCover") or images.get("squareIcon")
    if not url:
        return None
    return url.replace("{formatter}", "").replace("{ext}", "webp")


def status(path: str | None = None) -> dict:
    """What Galaxy's database holds per platform and how fresh it is, for the settings page."""
    try:
        db = find_db(path)
        con = _snapshot(db)
    except GalaxyError as e:
        return {"path": str(path or os.environ.get("GALAXY_DB") or DEFAULT_DB), "found": False, "error": str(e), "platforms": []}
    try:
        q = lambda sql: con.execute(sql).fetchall()
        connected = dict(q("SELECT platform, connectionState FROM PlatformConnections"))
        newest = dict(q("SELECT gameReleaseKey, COALESCE(addedDate, purchaseDate) FROM ProductPurchaseDates"))
        rows: dict[str, dict] = {}
        for (key,) in q("SELECT DISTINCT releaseKey FROM LibraryReleases"):
            prefix = key.split("_", 1)[0]
            row = rows.setdefault(_platform(key), {"name": _platform(key), "releases": 0, "newest": None,
                                                   "connection": "built in" if prefix == "gog" else connected.get(prefix)})
            row["releases"] += 1
            if newest.get(key) and newest[key] > (row["newest"] or ""):
                row["newest"] = newest[key]
        for row in rows.values():
            row["newest"] = _date(row["newest"])
        return {"path": str(db), "found": True, "error": None,
                "platforms": sorted(rows.values(), key=lambda r: -r["releases"])}
    except sqlite3.Error as e:
        return {"path": str(db), "found": False, "error": f"Could not read the Galaxy database ({e}).", "platforms": []}
    finally:
        con.close()


def read_library(path: str | None = None, overrides: dict | None = None, skip=(), add_unknown: bool = True) -> list[dict]:
    """Return one record per game, with releases on several platforms merged.

    overrides: {release_key: (minutes, 'YYYY-MM-DD HH:MM' local)} from a fresher source (Steam).
    The higher playtime and the later date win. Keys Galaxy's library lacks are added when
    Galaxy has metadata for them (unless add_unknown is off); `unresolved_keys()` lists the rest.
    skip: platform names ("Epic", "Xbox") whose releases are left out.
    """
    overrides = overrides or {}
    con = _snapshot(find_db(path))
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    try:
        keys = [r[0] for r in q("SELECT DISTINCT releaseKey FROM LibraryReleases")]
        if not keys:
            raise GalaxyError("The Galaxy library is empty. Open GOG Galaxy and let it sync first.")
        keys = [k for k in keys if _platform(k) not in skip]
        if not add_unknown:
            overrides = {k: v for k, v in overrides.items() if k in set(keys)}

        props = {k: (dlc, vis, gid) for k, dlc, vis, gid in
                 q("SELECT releaseKey, isDlc, isVisibleInLibrary, gameId FROM ReleaseProperties")}
        hidden = {k for (k,) in q("SELECT releaseKey FROM UserReleaseProperties WHERE isHidden = 1")}
        minutes = {k: m or 0 for k, m in q("SELECT releaseKey, minutesInGame FROM GameTimes")}
        played = {k: _local(d) for k, d in q("SELECT gameReleaseKey, lastPlayedDate FROM LastPlayedDates")}
        bought = {k: p or a for k, p, a in q("SELECT gameReleaseKey, purchaseDate, addedDate FROM ProductPurchaseDates")}

        known = set(keys)
        keys += [k for k in overrides if k not in known]
        wanted = set(keys)
        pieces: dict[str, dict] = {}
        marks = ",".join("?" * len(PIECES))
        for key, kind, value in q(
            f"SELECT gp.releaseKey, t.type, gp.value FROM GamePieces gp "
            f"JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId WHERE t.type IN ({marks})", *PIECES):
            if key not in wanted:
                continue
            try:
                pieces.setdefault(key, {})[kind] = json.loads(value) if value else {}
            except json.JSONDecodeError:
                continue
    finally:
        con.close()

    for k, (mins, when) in overrides.items():
        minutes[k] = max(minutes.get(k, 0), mins)
        if when and when > (played.get(k) or ""):
            played[k] = when
    _unresolved.clear()
    _unresolved.update(k for k in overrides if k not in known and not (
        (pieces.get(k, {}).get("title") or {}).get("title") or (pieces.get(k, {}).get("originalTitle") or {}).get("title")))

    groups: dict[str, list[str]] = {}
    for key in keys:
        dlc, visible, gid = props.get(key, (0, 1, None))
        if dlc or visible == 0:
            continue
        groups.setdefault(str(gid or key), []).append(key)

    games = []
    for gid, rels in groups.items():
        rels.sort(key=lambda k: -minutes.get(k, 0))
        p = {}
        for k in reversed(rels):  # the most-played release wins on conflicts
            for kind, v in pieces.get(k, {}).items():
                if v:
                    p[kind] = v
        title = (p.get("title") or {}).get("title") or (p.get("originalTitle") or {}).get("title")
        if not title:
            continue
        meta = p.get("meta") or p.get("originalMeta") or {}
        score = meta.get("criticsScore")
        released = meta.get("releaseDate")
        ach = p.get("myAchievementsCount") or {}
        per_platform: dict[str, int] = {}
        for k in rels:
            per_platform[_platform(k)] = per_platform.get(_platform(k), 0) + minutes.get(k, 0)
        last = max((played[k] for k in rels if played.get(k)), default=None)
        firsts = [bought[k] for k in rels if bought.get(k)]
        summary = ((p.get("summary") or {}).get("summary") or "").strip()
        games.append({
            "id": gid,
            "keys": rels,
            "title": title.strip(),
            "platforms": sorted(per_platform, key=lambda x: -per_platform[x]),
            "minutes": sum(per_platform.values()),
            "minutes_by_platform": {k: v for k, v in per_platform.items() if v},
            "last_played": _date(last),
            "added": _date(min(firsts)) if firsts else None,
            "genres": meta.get("genres") or [],
            "themes": meta.get("themes") or [],
            "score": round(score) if isinstance(score, (int, float)) and score > 0 else None,
            "year": datetime.fromtimestamp(released, timezone.utc).year if isinstance(released, (int, float)) and released > 0 else None,
            "developers": meta.get("developers") or [],
            "cover": _cover(p.get("originalImages") or {}),
            "summary": summary[:600] + ("…" if len(summary) > 600 else ""),
            "achievements": [ach.get("unlocked", 0), ach.get("all", 0)] if ach.get("all") else None,
            "hidden": all(k in hidden for k in rels),
        })
    games = merge_same_titles(games)
    games.sort(key=lambda g: g["title"].lower())
    return games


def title_key(title: str) -> str:
    return "".join(ch for ch in title.lower() if ch.isalnum())


def merge_same_titles(games: list[dict]) -> list[dict]:
    """One record per title. Galaxy sometimes keeps one game under two ids (e.g. a colon in one
    store's title), and a game owned on Epic can have its playtime under a Steam id Galaxy lacks."""
    by_key: dict[str, list[dict]] = {}
    for g in games:
        by_key.setdefault(title_key(g["title"]), []).append(g)
    out = []
    for group in by_key.values():
        if len(group) == 1:
            out.append(group[0])
            continue
        # Galaxy's record leads (richer genres, themes and summary), then the most played one
        group.sort(key=lambda g: (g["id"].startswith("steam_"), -g["minutes"]))
        base = dict(group[0])
        base["id"] = min(g["id"] for g in group)  # stable, so notes keep pointing at it
        mins: dict[str, int] = {}
        for g in group:
            for p, m in g["minutes_by_platform"].items():
                mins[p] = mins.get(p, 0) + m
            for k in ("score", "year", "cover", "summary", "achievements"):
                base[k] = base[k] or g[k]
            for k in ("genres", "themes", "developers"):
                base[k] = base[k] or g[k]
        plats = {p for g in group for p in g["platforms"]}
        base["keys"] = [k for g in group for k in g["keys"]]
        base["minutes_by_platform"] = mins
        base["minutes"] = sum(mins.values())
        base["platforms"] = sorted(plats, key=lambda p: -mins.get(p, 0))
        base["last_played"] = max((g["last_played"] for g in group if g["last_played"]), default=None)
        base["added"] = min((g["added"] for g in group if g["added"]), default=None)
        base["hidden"] = all(g["hidden"] for g in group)
        out.append(base)
    return out
