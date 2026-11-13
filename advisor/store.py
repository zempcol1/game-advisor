"""Local storage. Everything personal lives in data/, which is never committed."""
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
    return _read_json(LIBRARY, {"synced_at": None, "games": []})


def save_library(games: list[dict]) -> dict:
    data = {"synced_at": now(), "games": games}
    _write(LIBRARY, json.dumps(data, ensure_ascii=False, indent=1))
    _reattach_notes(games)
    return data


def _reattach_notes(games: list[dict]) -> None:
    """If a game's id changed between syncs, move its note over by matching the title."""
    notes = load_notes()
    ids = {g["id"] for g in games}
    by_title = {_norm(g["title"]): g["id"] for g in games}
    moved = False
    for old_id in [i for i in notes if i not in ids]:
        new_id = by_title.get(_norm(notes[old_id]["title"]))
        if new_id and new_id not in notes:
            notes[new_id] = notes.pop(old_id)
            moved = True
    if moved:
        _write(NOTES, json.dumps(notes, ensure_ascii=False, indent=1))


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
