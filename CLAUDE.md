# Game Advisor: instructions for Claude Code

Two kinds of work happen in this folder. Most sessions are the first kind.

## 1. Advising the person on what to play

The person's library, notes, tags and taste profile live in `data/` (private, gitignored). This repo is the
general, public app; `data/` is theirs and stays on this PC. Never commit or push anything from `data/`, never
`git add -f` it, and never put its contents, or facts derived from them (game titles, library size, hours,
tastes), into commits, pull requests, issues, the README or code comments. Drafts and scratch files with
their data go into `data/` or outside the repo, never into a tracked folder.

If `python` is not found on Windows, use `py -3 -m advisor ...` instead.

**Start of a session**
1. `python -m advisor stats` for an overview. If the "Synced" date it prints is older than a few days, run
   `python -m advisor sync` first (it reads GOG Galaxy's local database; read-only).
2. `python -m advisor profile`: the taste profile, in the person's own words. It may be in any language;
   answer in the language the person writes to you in.
3. `python -m advisor notes`: their verdicts and statuses per game. These override playtime.

**Finding games.** Don't read `data/library.json` whole (it is large). Query it:
- `python -m advisor find "text"`: search titles
- `python -m advisor find --untouched --tag solo --tag automation`: unplayed candidates by the person's own tags
  (repeat `--tag` to require several). Start here: the tags say who a game is for, how big it is and what you do in it.
- `python -m advisor find --about "conveyor"`: text in the title, summary, genres, themes, tags or developer
- `python -m advisor find --untouched --genre simul --min-score 80`: by store genre or theme; also `--platform`,
  `--status`, `--played`
- `python -m advisor show "Title"`: everything about one game, including its note and tags
- `python -m advisor tags`: every tag in use, with counts

**Tags.** `data/tags.json` holds the person's own tags per game. Keep them complete and consistent:
- Reuse the tags `python -m advisor tags` lists; add a new one only when nothing fits and it would apply to several games.
- Order: who (`solo`, `coop`, `pvp`, `mmo`), size (exactly one of `short` under 10 h, `medium` 10 to 30 h, `long`
  30 h and more, `endless`), optionally `session-friendly` or `live-service`, then one to four tags for what you do
  in it (`automation`, `job-sim`, `management`, `roguelike`, `immersive-sim`, `tactical-shooter`, `story`, ...).
  Settings such as fantasy or sci-fi are not tags; the store themes cover them.
- `python -m advisor tag "Title" solo medium job-sim` adds tags, `--remove` takes some off, `--clear` removes all.
- After a sync, `python -m advisor tags --untagged` lists new games; tag them. For many at once, write
  `<id or exact title><TAB>tag, tag` lines to a file outside the repo and run `python -m advisor tags --apply FILE`.
- When the person says a tag is wrong, fix it. Tags never count as a note: a tagged game is still untouched.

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
  `steam.py` overlays the Steam client's live playtime, adding Steam games Galaxy lacks. Sync then joins
  records with the same title and hides demos, trials and test builds. `data/settings.json` (the Settings tab)
  decides which platforms and sources a sync reads. `store.py` owns everything in `data/` (or wherever
  `ADVISOR_DATA` points);
  `load_library()` attaches the tags from `tags.json` to each game as `g["tags"]`. `stats.py` and `context.py`
  are shared by the web UI and the CLI. `server.py` serves the UI on 127.0.0.1 only and rejects requests from
  other origins; keep it that way.
- The repo is public: no personal data, library contents, real profiles or screenshots of a real library in
  commits, pull request texts or docs. Examples use made-up titles and round numbers; `profile.example.md` is
  the example profile. To test, point `ADVISOR_DATA` at a throwaway folder outside the repo.
- Run `python -m advisor serve` and check the change in the browser before calling it done.
