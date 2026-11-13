"""Game Advisor: your multi-platform game library from GOG Galaxy, with stats and a Claude prompt.

  python -m advisor                    start the web app (http://127.0.0.1:4871)
  python -m advisor sync               read the library from GOG Galaxy again
  python -m advisor stats              print a short summary
  python -m advisor find [text]        search the library (filters: --untouched --genre --min-score)
  python -m advisor show <title>       everything known about one game
  python -m advisor note <title> ...   record a status / verdict (--status --verdict --hours, --clear)
  python -m advisor context [question] build the Claude prompt (--out file, --focused)
  python -m advisor export             write data/library.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys

from . import context, galaxy, stats, store


def _fmt(g: dict, notes: dict) -> str:
    n = notes.get(g["id"]) or {}
    bits = [g["title"], "/".join((g["genres"] + g["themes"])[:3]), f"score {g['score']}" if g["score"] else "",
            str(g["year"] or ""), ",".join(g["platforms"]), f"{g['minutes'] / 60:.1f} h" if g["minutes"] else "",
            f"last {g['last_played']}" if g["last_played"] else "",
            store.STATUSES.get(n.get("status"), "") if n else ""]
    return " | ".join(b for b in bits if b)


def _one(games: list[dict], title: str) -> dict:
    hits = store.find_game(games, title)
    if not hits:
        sys.exit(f"No game matches {title!r}. Try: python -m advisor find {title!r}")
    if len(hits) > 1:
        sys.exit("Several games match; be more specific or use the id:\n" +
                 "\n".join(f"  {g['id']}  {g['title']}" for g in hits[:15]))
    return hits[0]


def _library() -> list[dict]:
    games = store.load_library()["games"]
    if not games:
        sys.exit("No library yet. Run: python -m advisor sync")
    return games


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="advisor", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("serve", help="start the web app")
    p.add_argument("--port", type=int, default=4871)
    p.add_argument("--no-browser", action="store_true")

    p = sub.add_parser("sync", help="read the library from GOG Galaxy")
    p.add_argument("--db", help="path to galaxy-2.0.db (default: the standard Galaxy location)")

    sub.add_parser("stats", help="print a summary")

    p = sub.add_parser("find", help="search the library")
    p.add_argument("text", nargs="?", default="")
    p.add_argument("--untouched", action="store_true", help="only games with no playtime and no note")
    p.add_argument("--genre", help="genre or theme contains this text")
    p.add_argument("--min-score", type=int, default=0)
    p.add_argument("--limit", type=int, default=40)

    p = sub.add_parser("show", help="details for one game")
    p.add_argument("title")

    p = sub.add_parser("note", help="record your status or verdict for a game")
    p.add_argument("title")
    p.add_argument("--status", choices=list(store.STATUSES))
    p.add_argument("--verdict", help="what you liked or didn't, in your own words")
    p.add_argument("--hours", type=float, help="real hours, if Galaxy's number is wrong")
    p.add_argument("--clear", action="store_true", help="delete the note")

    p = sub.add_parser("context", help="build the Claude prompt")
    p.add_argument("question", nargs="?", default="")
    p.add_argument("--out", help="write to this file instead of printing")
    p.add_argument("--focused", action="store_true", help="leave out untouched games scored under 75")

    p = sub.add_parser("export", help="write the library as CSV")
    p.add_argument("--out", default=str(store.DATA_DIR / "library.csv"))

    args = ap.parse_args()
    cmd = args.cmd or "serve"

    if cmd == "serve":
        from .server import serve
        serve(getattr(args, "port", 4871), open_browser=not getattr(args, "no_browser", False))
        return

    if cmd == "sync":
        from .sync import run
        try:
            data = run(args.db)
        except galaxy.GalaxyError as e:
            sys.exit(str(e))
        g = data["games"]
        print("\n".join(data["report"]))
        print(f"Synced {len(g)} games ({sum(1 for x in g if x['minutes'])} with playtime) into {store.LIBRARY}")
        return

    games = _library()
    notes = store.load_notes()

    if cmd == "stats":
        s = stats.compute(games, notes)
        print(f"{s['games']} games, {s['played']} played, {s['hours']:.0f} h, {s['untouched']} untouched "
              f"({s['gems']} of them scored 85+). Last played {s['last_played']}.")
        print("Platforms:", ", ".join(f"{r['label']} {r['value']}" for r in s["platform_games"]))
        print("Most played:", "; ".join(f"{r['title']} {r['hours']:.0f} h" for r in s["top"][:8]))
        print("Recently played:", "; ".join(f"{r['title']} ({r['last_played']})" for r in s["recent"][:8]))

    elif cmd == "find":
        q = store._norm(args.text)
        hits = [g for g in games if not g["hidden"]
                and (not q or q in store._norm(g["title"]))
                and (not args.untouched or stats.is_untouched(g, notes))
                and (not args.genre or any(args.genre.lower() in t.lower() for t in g["genres"] + g["themes"]))
                and (g["score"] or 0) >= args.min_score]
        hits.sort(key=lambda g: (-(g["score"] or 0), g["title"].lower()) if args.min_score or args.untouched else -g["minutes"])
        for g in hits[:args.limit]:
            print(_fmt(g, notes))
        print(f"({len(hits)} matches{'' if len(hits) <= args.limit else f', showing {args.limit}'})")

    elif cmd == "show":
        g = _one(games, args.title)
        print(json.dumps({**g, "note": notes.get(g["id"])}, ensure_ascii=False, indent=1))

    elif cmd == "note":
        g = _one(games, args.title)
        if args.clear:
            store.set_note(g["id"], g["title"])
            print(f"Cleared the note for {g['title']}.")
            return
        old = notes.get(g["id"]) or {}
        note = store.set_note(g["id"], g["title"], args.status or old.get("status"),
                              args.verdict if args.verdict is not None else old.get("verdict"),
                              args.hours if args.hours is not None else old.get("hours"))
        print(f"{g['title']}: {json.dumps(note, ensure_ascii=False)}")

    elif cmd == "context":
        text = context.build(games, notes, store.load_profile(), args.question, "focused" if args.focused else "all")
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"Wrote {len(text):,} characters (about {len(text) // 4:,} tokens) to {args.out}")
        else:
            print(text)

    elif cmd == "export":
        cols = ["title", "platforms", "hours", "last_played", "added", "score", "year", "genres", "themes",
                "developers", "status", "verdict"]
        with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for g in games:
                n = notes.get(g["id"]) or {}
                w.writerow([g["title"], ", ".join(g["platforms"]), round(g["minutes"] / 60, 1), g["last_played"] or "",
                            g["added"] or "", g["score"] or "", g["year"] or "", ", ".join(g["genres"]),
                            ", ".join(g["themes"]), ", ".join(g["developers"]), n.get("status") or "", n.get("verdict") or ""])
        print(f"Wrote {len(games)} games to {args.out}")


if __name__ == "__main__":
    main()
