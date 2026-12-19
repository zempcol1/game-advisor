"""Statistics over the library, shared by the web UI and the Claude prompt."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta


def hours(minutes: int) -> float:
    return round(minutes / 60, 1)


def is_untouched(g: dict, notes: dict) -> bool:
    """No playtime, never launched and no note. Galaxy can miss time from other devices."""
    return not g["minutes"] and not g["last_played"] and g["id"] not in notes


def compute(games: list[dict], notes: dict) -> dict:
    games = [g for g in games if not g["hidden"]]
    played = [g for g in games if g["minutes"]]
    total = sum(g["minutes"] for g in games) or 1

    by_platform_games = Counter(p for g in games for p in g["platforms"])
    by_platform_min: Counter = Counter()
    by_genre_min: Counter = Counter()
    by_theme_min: Counter = Counter()
    for g in games:
        for p, m in g["minutes_by_platform"].items():
            by_platform_min[p] += m
        for x in g["genres"]:
            by_genre_min[x] += g["minutes"]
        for x in g["themes"]:
            by_theme_min[x] += g["minutes"]

    top = sorted(played, key=lambda g: -g["minutes"])
    top10_share = sum(g["minutes"] for g in top[:10]) / total

    cutoff = (date.today() - timedelta(days=180)).isoformat()
    recent = sorted((g for g in games if (g["last_played"] or "") >= cutoff),
                    key=lambda g: g["last_played"], reverse=True)

    untouched = [g for g in games if is_untouched(g, notes)]
    gems = sorted((g for g in untouched if (g["score"] or 0) >= 85), key=lambda g: -(g["score"] or 0))
    backlog_genres = Counter(x for g in untouched for x in g["genres"])

    by_tag_min: Counter = Counter()
    for g in games:
        for x in g.get("tags") or []:
            by_tag_min[x] += g["minutes"]
    backlog_tags = Counter(x for g in untouched for x in g.get("tags") or [])

    def rows(counter, fn=lambda v: v, n=None):
        return [{"label": k, "value": fn(v)} for k, v in counter.most_common(n)]

    return {
        "games": len(games),
        "played": len(played),
        "hours": hours(sum(g["minutes"] for g in games)),
        "untouched": len(untouched),
        "gems": len(gems),
        "multi_platform": sum(1 for g in games if len(g["platforms"]) > 1),
        "top10_share": round(top10_share * 100),
        "last_played": max((g["last_played"] for g in games if g["last_played"]), default=None),
        "platform_games": rows(by_platform_games),
        "platform_hours": rows(by_platform_min, hours),
        "genre_hours": rows(by_genre_min, hours, 12),
        "theme_hours": rows(by_theme_min, hours, 12),
        "backlog_genres": rows(backlog_genres, n=12),
        "tagged": sum(1 for g in games if g.get("tags")),
        "tag_hours": [r for r in rows(by_tag_min, hours, 14) if r["value"]],
        "backlog_tags": rows(backlog_tags, n=14),
        "top": [{"id": g["id"], "title": g["title"], "hours": hours(g["minutes"]), "last_played": g["last_played"]} for g in top[:15]],
        "recent": [{"id": g["id"], "title": g["title"], "hours": hours(g["minutes"]), "last_played": g["last_played"]} for g in recent[:12]],
        "gem_list": [{"id": g["id"], "title": g["title"], "score": g["score"], "genres": g["genres"]} for g in gems[:15]],
    }
