"""Builds the prompt that gives Claude your library, profile and verdicts.

Used by the web UI ("Ask Claude": copy and paste into claude.ai) and by
`python -m advisor context` (for Claude Code or any other assistant).
"""
from __future__ import annotations

from datetime import date

from . import stats as st
from .store import STATUSES

INSTRUCTIONS = """\
You are my personal game advisor. Below is my game library (read from GOG Galaxy, which merges
Steam, Epic, GOG, Ubisoft, Xbox, EA and Battle.net), my taste profile and my own verdicts on games.

How to read it:
- Recommend games I already own unless I ask for something new. Name the platform I own it on.
- 0 h of playtime means "no data", not "never played": Galaxy cannot see time played on consoles,
  other PCs or in some launchers. My verdicts and statuses always win over playtime.
- Do not suggest anything marked "Finished" or "Not for me", and avoid repeating games marked
  "Suggested" unless you have a new reason.
- My reasons for disliking something are the strongest signal. Use them.
- For each suggestion: why it fits me in one or two sentences, a rough length, and what might
  put me off. Ask one short question if my request is too vague to answer well.
"""


def _h(minutes: int) -> str:
    h = minutes / 60
    return f"{h:.0f} h" if h >= 10 else f"{h:.1f} h"


def _tags(g: dict, n: int = 3) -> str:
    return "/".join((g["genres"] + g["themes"])[:n])


MY_TAGS = """\
- Words in [brackets] are my own tags and say more than the store genres: who it is for (solo, coop,
  pvp), how big it is (short = under 10 h, medium = 10 to 30 h, long = 30 h and more, endless = no
  end) and what you actually do in it. Trust them over genres when picking candidates.
"""


def _line(g: dict, extra: str = "") -> str:
    own = g.get("tags") or []
    bits = [g["title"], _tags(g, 2) + f" [{', '.join(own)}]" if own else _tags(g)]
    if g["score"]:
        bits.append(str(g["score"]))
    if g["year"]:
        bits.append(str(g["year"]))
    bits.append(",".join(g["platforms"]))
    if extra:
        bits.append(extra)
    return " | ".join(b for b in bits if b)


def build(games: list[dict], notes: dict, profile: str, question: str = "", scope: str = "all",
          min_score: int = 0) -> str:
    """scope: 'all' lists every owned game; 'focused' drops untouched games under min_score (default 75)."""
    games = [g for g in games if not g["hidden"]]
    s = st.compute(games, notes)
    by_id = {g["id"]: g for g in games}
    out = [INSTRUCTIONS + (MY_TAGS if s["tagged"] else "")]

    out.append(f"## My taste profile\n\n{profile.strip() or '(no profile yet)'}\n")

    if notes:
        out.append("## My verdicts and statuses (these override playtime)\n")
        order = list(STATUSES)
        for gid, n in sorted(notes.items(), key=lambda kv: (order.index(kv[1]["status"]) if kv[1].get("status") in order else 99, kv[1]["title"])):
            g = by_id.get(gid)
            label = STATUSES.get(n.get("status"), "Note")
            parts = [f"- {n['title']}: {label}"]
            if n.get("hours") is not None:
                parts.append(f"really about {n['hours']:g} h")
            if g:
                parts.append(",".join(g["platforms"]))
            line = ", ".join(parts)
            if n.get("verdict"):
                line += f". {n['verdict']}"
            out.append(line)
        out.append("")

    out.append(
        f"## Library in numbers (as of {date.today().isoformat()})\n\n"
        f"{s['games']} games, {s['played']} with recorded playtime, {s['hours']:.0f} h in total. "
        f"Top 10 games = {s['top10_share']} % of all time. Last played: {s['last_played'] or 'unknown'}.\n"
        f"Hours by genre: " + ", ".join(f"{r['label']} {r['value']:.0f}" for r in s["genre_hours"][:8]) + ".\n"
        f"Hours by theme: " + ", ".join(f"{r['label']} {r['value']:.0f}" for r in s["theme_hours"][:8]) + ".\n"
    )

    recent = sorted((g for g in games if g["last_played"]), key=lambda g: g["last_played"], reverse=True)[:12]
    if recent:
        out.append("## Played recently (newest first)\n")
        out += [f"- {g['last_played']}: {g['title']} ({_h(g['minutes'])} in total)" for g in recent]
        out.append("")

    played = sorted((g for g in games if g["minutes"] or g["last_played"]), key=lambda g: -g["minutes"])
    out.append("## Games I have played (title | genres/themes | critics score | year | platforms | hours, last played)\n")
    out += [_line(g, f"{_h(g['minutes'])}, {g['last_played'] or 'never launched'}") for g in played]
    out.append("")

    rest = [g for g in games if not (g["minutes"] or g["last_played"]) and g["id"] not in notes]
    if scope == "focused":
        floor = min_score or 75
        dropped = sum(1 for g in rest if (g["score"] or 0) < floor)
        rest = [g for g in rest if (g["score"] or 0) >= floor]
        head = f"## Games I own with no recorded playtime, critics score {floor}+ ({dropped} lower or unscored ones left out)\n"
    else:
        head = "## Games I own with no recorded playtime (title | genres/themes | critics score | year | platforms)\n"
    rest.sort(key=lambda g: (-(g["score"] or 0), g["title"].lower()))
    out.append(head)
    out += [_line(g) for g in rest]
    out.append("")

    out.append("## My question\n\n" + (question.strip() or "What should I play next? Give me three options from my library."))
    return "\n".join(out) + "\n"
