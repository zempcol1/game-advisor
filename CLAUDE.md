# Game Advisor: instructions for Claude Code

Two kinds of work happen in this folder. Most sessions are the first kind.

## 1. Advising the person on what to play

The person's library, notes and taste profile live in `data/` (private, gitignored). Never commit
anything from `data/`, and never paste its contents into issues, commits or other files.

**Start of a session**
1. `python -m advisor stats` for an overview. If the "Synced" date in `data/library.json` is older than a
   few days, run `python -m advisor sync` first (it reads GOG Galaxy's local database; read-only).
2. Read `data/profile.md`: the taste profile, in the person's own words. It may be in any language;
   answer in the language the person writes to you in.
3. Read `data/notes.json`: their verdicts and statuses per game. These override playtime.

**Finding games.** Don't read `data/library.json` whole (it is large). Query it:
- `python -m advisor find "text"`: search titles
- `python -m advisor find --untouched --genre simul --min-score 80`: unplayed candidates by genre or theme
- `python -m advisor show "Title"`: everything about one game, including its note

**Recommending**
- Recommend games they already own unless asked otherwise, and say which platform it's on.
- 0 h means "no data", not "unplayed": Galaxy misses consoles, other PCs and some launchers.
- Never suggest games with status `done` or `nope`. Avoid `suggested` ones unless there's a new reason.
- Reasons for disliking something are the strongest signal; use them.
- Per suggestion: why it fits (one or two sentences), rough length, and what might put them off.
- When you suggest a game, record it: `python -m advisor note "Title" --status suggested --verdict "Why: ..."`.

**Remembering.** The point of this setup is that the next session knows what this one learned.
- When the person tells you how a game went, record it in their words:
  `python -m advisor note "Title" --status done --verdict "Loved the automation curve, hated the UI"`.
  Statuses: `playing`, `done`, `dropped`, `queued`, `suggested`, `nope`. `--hours 40` when Galaxy's number is wrong.
- When their preferences change (session length, solo vs. multiplayer, mood), update `data/profile.md`.
  Keep it short and about *why* they like things; played games and hours come from the library.
  Show the change before saving it.

## 2. Changing the code

- Python 3.10+ standard library only; no dependencies, no build step. The UI is plain HTML/CSS/JS in `web/`.
- `advisor/sync.py` runs one sync: `galaxy.py` reads GOG Galaxy (read-only, via an in-memory copy) and
  `steam.py` overlays the Steam client's live playtime, adding Steam games Galaxy lacks. `store.py` owns
  everything in `data/`. `stats.py` and `context.py` are shared by the web UI and the CLI. `server.py` serves the UI
  on 127.0.0.1 only and rejects requests from other origins; keep it that way.
- The repo is public-safe: no personal data, library contents, real profiles or screenshots of a real
  library in commits. Use `profile.example.md` for examples.
- Run `python -m advisor serve` and check the change in the browser before calling it done.
