"""Game Advisor: your multi-platform game library from GOG Galaxy, with stats and a Claude prompt.

  python -m advisor                    start the web app (http://127.0.0.1:4871)
  python -m advisor sync               read the library from GOG Galaxy again
  python -m advisor stats              print a short summary
  python -m advisor find [text]        search the library (--tag --about --untouched --genre --platform
                                       --status --played --min-score)
  python -m advisor show <title>       everything known about one game
  python -m advisor note <title> ...   record a status / verdict (--status --verdict --hours, --clear)
  python -m advisor tag <title> a b    add your own tags to a game (--remove, --clear)
  python -m advisor tags               your tags with counts (--untagged lists games to tag, --apply file)
  python -m advisor context [question] build the Claude prompt (--out file, --focused)
  python -m advisor export             write data/library.csv
  python -m advisor profile            print your taste profile
  python -m advisor notes              print all your statuses and verdicts
  python -m advisor where              where your data is stored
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
            store.STATUSES.get(n.get("status"), "") if n else "",
            f"[{', '.join(g['tags'])}]" if g["tags"] else ""]
    return " | ".join(b for b in bits if b)


def _about(g: dict) -> str:
    """Everything searchable about a game, for `find --about`."""
    return " ".join([g["title"], g["summary"], *g["genres"], *g["themes"], *g["tags"], *g["developers"]]).lower()


def _apply_tags(games: list[dict], path: str, replace: bool) -> None:
    """Bulk tagging: one game per line, '<id or exact title><TAB>tag, tag, tag'."""
    by_id = {g["id"]: g for g in games}
    changes, problems = {}, []
    with open(path, encoding="utf-8-sig") as f:
        for no, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, _, tags = line.partition("\t")
            key = key.strip()
            hits = [by_id[key]] if key in by_id else [g for g in games if store._norm(g["title"]) == store._norm(key)]
            if len(hits) != 1 or not tags.strip():
                problems.append(f"  line {no}: {'no tags' if len(hits) == 1 else f'{len(hits)} games match'}: {key}")
                continue
            g = hits[0]
            new = store.clean_tags(tags.split(","))
            changes[g["id"]] = (g["title"], new if replace else store.clean_tags(g["tags"] + new))
    store.update_tags(changes)
    print(f"Tagged {len(changes)} games from {path}." + (f" Skipped {len(problems)}:" if problems else ""))
    print("\n".join(problems[:30]))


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
    p.add_argument("--played", action="store_true", help="only games with playtime")
    p.add_argument("--tag", action="append", default=[], help="has this tag of yours; repeat to require several")
    p.add_argument("--about", help="this text appears in the title, summary, genres, themes, tags or developer")
    p.add_argument("--genre", help="genre or theme contains this text")
    p.add_argument("--platform", help="owned on this platform, e.g. Steam, Epic, GOG")
    p.add_argument("--status", choices=list(store.STATUSES), help="has this status in your notes")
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

    p = sub.add_parser("tag", help="add your own tags to a game")
    p.add_argument("title")
    p.add_argument("tags", nargs="*", help="tags to add, e.g. solo automation short")
    p.add_argument("--remove", nargs="+", default=[], metavar="TAG", help="tags to take off")
    p.add_argument("--clear", action="store_true", help="remove all tags from the game")

    p = sub.add_parser("tags", help="list your tags, or tag many games at once")
    p.add_argument("--untagged", action="store_true", help="list games without tags, most played and best rated first")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--apply", metavar="FILE", help="tag many games: one '<id or exact title><TAB>tag, tag' per line")
    p.add_argument("--replace", action="store_true", help="with --apply: replace a game's tags instead of adding to them")

    p = sub.add_parser("context", help="build the Claude prompt")
    p.add_argument("question", nargs="?", default="")
    p.add_argument("--out", help="write to this file instead of printing")
    p.add_argument("--focused", action="store_true", help="leave out untouched games scored under 75")

    p = sub.add_parser("export", help="write the library as CSV")
    p.add_argument("--out", default=str(store.DATA_DIR / "library.csv"))

    sub.add_parser("profile", help="print your taste profile")
    sub.add_parser("notes", help="print all your statuses and verdicts")
    sub.add_parser("where", help="show where your data is stored")

    args = ap.parse_args()
    cmd = args.cmd or "serve"

    if cmd == "where":
        print(store.DATA_DIR)
        if store.DATA_DIR.is_dir():
            print("\n".join(f"  {p.name}" for p in sorted(store.DATA_DIR.iterdir()) if p.is_file()))
        return

    if cmd == "profile":
        print(store.load_profile() if store.profile_exists() else
              f"(no profile yet; write one in {store.PROFILE} or in the app's Profile tab)")
        return

    if cmd == "notes":
        notes = store.load_notes()
        order = list(store.STATUSES)
        for n in sorted(notes.values(), key=lambda n: (order.index(n["status"]) if n.get("status") in order else 99, n["title"].lower())):
            bits = [store.STATUSES.get(n.get("status"), "Note"), n["title"],
                    f"really {n['hours']:g} h" if n.get("hours") is not None else "", n.get("verdict") or ""]
            print(" | ".join(b for b in bits if b))
        print(f"({len(notes)} notes)")
        return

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
              f"({s['gems']} of them scored 85+). Last played {s['last_played']}. "
              f"Synced {(store.load_library()['synced_at'] or 'never')[:10]}.")
        print("Platforms:", ", ".join(f"{r['label']} {r['value']}" for r in s["platform_games"]))
        print("Most played:", "; ".join(f"{r['title']} {r['hours']:.0f} h" for r in s["top"][:8]))
        print("Recently played:", "; ".join(f"{r['title']} ({r['last_played']})" for r in s["recent"][:8]))

    elif cmd == "find":
        q = store._norm(args.text)
        want = store.clean_tags(args.tag)
        hits = [g for g in games if not g["hidden"]
                and (not q or q in store._norm(g["title"]))
                and (not args.untouched or stats.is_untouched(g, notes))
                and (not args.played or g["minutes"])
                and all(t in g["tags"] for t in want)
                and (not args.about or args.about.lower() in _about(g))
                and (not args.genre or any(args.genre.lower() in t.lower() for t in g["genres"] + g["themes"]))
                and (not args.platform or any(args.platform.lower() == p.lower() for p in g["platforms"]))
                and (not args.status or (notes.get(g["id"]) or {}).get("status") == args.status)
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

    elif cmd == "tag":
        g = _one(games, args.title)
        drop = store.clean_tags(args.remove)
        tags = [] if args.clear else [t for t in store.clean_tags(g["tags"] + args.tags) if t not in drop]
        print(f"{g['title']}: {', '.join(store.set_tags(g['id'], g['title'], tags)) or 'no tags'}")

    elif cmd == "tags":
        visible = [g for g in games if not g["hidden"]]
        if args.apply:
            _apply_tags(games, args.apply, args.replace)
        elif args.untagged:
            todo = sorted((g for g in visible if not g["tags"]),
                          key=lambda g: (-g["minutes"], -(g["score"] or 0), g["title"].lower()))
            for g in todo[:args.limit]:
                print("\t".join([g["id"], g["title"], "/".join(g["genres"] + g["themes"]), str(g["year"] or ""),
                                 g["summary"][:140].replace("\n", " ")]))
            print(f"({len(todo)} games without tags{'' if len(todo) <= args.limit else f', showing {args.limit}'})")
        else:
            counts: dict[str, int] = {}
            for g in visible:
                for t in g["tags"]:
                    counts[t] = counts.get(t, 0) + 1
            print(", ".join(f"{t} {n}" for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))) or "No tags yet.")
            print(f"({sum(1 for g in visible if g['tags'])} of {len(visible)} games tagged)")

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
                "developers", "status", "verdict", "tags"]
        with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for g in games:
                n = notes.get(g["id"]) or {}
                w.writerow([g["title"], ", ".join(g["platforms"]), round(g["minutes"] / 60, 1), g["last_played"] or "",
                            g["added"] or "", g["score"] or "", g["year"] or "", ", ".join(g["genres"]),
                            ", ".join(g["themes"]), ", ".join(g["developers"]), n.get("status") or "", n.get("verdict") or "",
                            ", ".join(g["tags"])])
        print(f"Wrote {len(games)} games to {args.out}")


if __name__ == "__main__":
    main()
