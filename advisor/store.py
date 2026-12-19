"""Local storage. Everything personal lives in data/, which git ignores and is never committed."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("ADVISOR_DATA") or ROOT / "data")
LIBRARY = DATA_DIR / "library.json"
NOTES = DATA_DIR / "notes.json"
TAGS = DATA_DIR / "tags.json"
SETTINGS = DATA_DIR / "settings.json"
PROFILE = DATA_DIR / "profile.md"
PROFILE_TEMPLATE = ROOT / "profile.example.md"

STATUSES = {
    "playing": "Playing",
    "done": "Finished",
    "dropped": "Dropped / paused",
    "queued": "Want to play",
    "suggested": "Suggested",
    "nope": "Not for me",
}


def _write(path: Path, text: str) -> None:
    """Write atomically, so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# --- library ---------------------------------------------------------------

def load_library() -> dict:
    """The synced library, with your own tags attached to each game as g['tags']."""
    data = _read_json(LIBRARY, {"synced_at": None, "games": []})
    tags = load_tags()
    for g in data["games"]:
        g["tags"] = list((tags.get(g["id"]) or {}).get("tags") or [])
    return data


def save_library(games: list[dict]) -> dict:
    games = [{k: v for k, v in g.items() if k != "tags"} for g in games]  # tags live in tags.json
    data = {"synced_at": now(), "games": games}
    _write(LIBRARY, json.dumps(data, ensure_ascii=False, indent=1))
    _reattach(NOTES, games)
    _reattach(TAGS, games)
    return data


def _reattach(path: Path, games: list[dict]) -> None:
    """If a game's id changed between syncs, move its note or tags over by matching the title."""
    entries = _read_json(path, {})
    ids = {g["id"] for g in games}
    by_title = {_norm(g["title"]): g["id"] for g in games}
    moved = False
    for old_id in [i for i in entries if i not in ids]:
        new_id = by_title.get(_norm(entries[old_id].get("title") or ""))
        if new_id and new_id not in entries:
            entries[new_id] = entries.pop(old_id)
            moved = True
    if moved:
        _write(path, json.dumps(entries, ensure_ascii=False, indent=1))


# --- notes: your own verdicts, status and corrections, keyed by game id ------

def load_notes() -> dict:
    return _read_json(NOTES, {})


def set_note(game_id: str, title: str, status: str | None = None, verdict: str | None = None,
             hours: float | None = None) -> dict | None:
    """Create, update or (when everything is empty) delete the note for one game."""
    if status and status not in STATUSES:
        raise ValueError(f"unknown status {status!r}; use one of: {', '.join(STATUSES)}")
    notes = load_notes()
    note = {"title": title, "status": status or None, "verdict": (verdict or "").strip() or None,
            "hours": hours if hours not in (None, "") else None, "updated": now()[:10]}
    if not (note["status"] or note["verdict"] or note["hours"] is not None):
        notes.pop(game_id, None)
        note = None
    else:
        notes[game_id] = note
    _write(NOTES, json.dumps(notes, ensure_ascii=False, indent=1))
    return note


# --- tags: your own labels per game ("solo", "automation", "short"), keyed by game id ---
# Kept apart from notes on purpose: a tagged game still counts as untouched.

def clean_tag(tag: str) -> str:
    """'Job Sim' -> 'job-sim'. One spelling per tag keeps filters and searches reliable."""
    return "-".join(str(tag).lower().replace(",", " ").replace("#", " ").split())[:40]


def clean_tags(tags) -> list[str]:
    out: list[str] = []
    for t in tags or []:
        t = clean_tag(t)
        if t and t not in out:
            out.append(t)
    return out


def load_tags() -> dict:
    return _read_json(TAGS, {})


def update_tags(changes: dict[str, tuple[str, list[str]]]) -> None:
    """Set the tags of many games in one write: {game_id: (title, tags)}. No tags removes the entry."""
    entries = load_tags()
    for game_id, (title, tags) in changes.items():
        tags = clean_tags(tags)
        if tags:
            entries[game_id] = {"title": title, "tags": tags}
        else:
            entries.pop(game_id, None)
    _write(TAGS, json.dumps(entries, ensure_ascii=False, indent=1))


def set_tags(game_id: str, title: str, tags) -> list[str]:
    update_tags({game_id: (title, tags)})
    return clean_tags(tags)


# --- settings: which sources a sync reads ---------------------------------------

DEFAULT_SETTINGS = {
    "galaxy_db": "",            # path to galaxy-2.0.db; empty = the standard location
    "skip_platforms": [],       # platforms not to take from Galaxy, e.g. ["Xbox"]
    "steam_playtime": True,     # read live playtime from the Steam client's files
    "steam_add_missing": True,  # add played Steam games Galaxy doesn't list (names come from Steam's store)
    "steam_dir": "",            # Steam folder; empty = find it automatically
    "hide_test_builds": True,   # hide demos, trials, playtests and test servers
}


def load_settings() -> dict:
    saved = _read_json(SETTINGS, {})
    saved = saved if isinstance(saved, dict) else {}
    return {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in DEFAULT_SETTINGS.items()}


def save_settings(changes: dict) -> dict:
    settings = load_settings()
    for key, default in DEFAULT_SETTINGS.items():
        if key in changes:
            if type(changes[key]) is not type(default):
                raise ValueError(f"setting {key!r} has the wrong type")
            settings[key] = changes[key]
    settings["skip_platforms"] = sorted({str(p) for p in settings["skip_platforms"]})
    for key in ("galaxy_db", "steam_dir"):
        settings[key] = settings[key].strip().strip('"')
    _write(SETTINGS, json.dumps(settings, ensure_ascii=False, indent=1))
    return settings


# --- profile: free-text taste profile you (or Claude) keep up to date --------

def load_profile() -> str:
    try:
        return PROFILE.read_text(encoding="utf-8")
    except OSError:
        try:
            return PROFILE_TEMPLATE.read_text(encoding="utf-8")
        except OSError:
            return ""


def profile_exists() -> bool:
    return PROFILE.is_file()


def save_profile(text: str) -> None:
    _write(PROFILE, text.replace("\r\n", "\n"))


# --- lookup ------------------------------------------------------------------

def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def find_game(games: list[dict], query: str) -> list[dict]:
    """Exact id or title first, then titles containing the query."""
    for g in games:
        if g["id"] == query:
            return [g]
    q = _norm(query)
    exact = [g for g in games if _norm(g["title"]) == q]
    if exact:
        return exact
    return [g for g in games if q and q in _norm(g["title"])]
