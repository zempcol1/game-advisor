# Game Advisor

Your whole PC game library in one place, with stats and an easy way to ask Claude what to play next.

It reads the library from **GOG Galaxy 2.0**, which already merges GOG, Steam, Epic, Ubisoft, Xbox, EA and
Battle.net, so a game you own on three stores shows up once, with its playtime added up. Galaxy's Steam data
often lags months behind, so playtime and last-played times for Steam games come straight from the Steam
client's files on your PC instead, and Steam games Galaxy doesn't list are added.

- **Library:** search and filter by platform, genre, critics score, played or untouched, and your own status.
- **Tags:** your own labels per game, such as `solo`, `short`, `automation` or `job-sim`. Store genres are too coarse
  to find "a solo game for one evening where I build a machine"; tags are not. Click several to combine them.
  Claude Code can tag the whole library for you (see below).
- **Stats:** where your hours go by genre, theme and platform, your most played games, what you played recently,
  and the highly rated games you have never started.
- **Notes:** record what you thought of a game ("loved the crafting, hated the combat"). Claude uses these
  in every recommendation, so suggestions get better over time.
- **Ask Claude:** builds a prompt with your library, taste profile and notes. Copy it into claude.ai with one
  click, or chat with Claude Code in this folder (see below). No API key needed.

## Requirements

- Windows with **GOG Galaxy 2.0**, your platforms connected, and one completed sync
- Python 3.10 or newer. Nothing else to install: only the standard library is used.

## Run it

Double-click **`run.bat`**, or:

```
python -m advisor
```

This opens `http://127.0.0.1:4871`. Press **Sync** to read your library. Sync again whenever you've
played or bought something. Steam playtime is always current; for other platforms, open GOG Galaxy first so it
can catch up.

## Chat about your library

**On claude.ai:** open **Ask Claude**, pick a preset or type a question, and press **Copy prompt & open claude.ai**.
Paste into the new chat. The prompt holds your whole library (around 8,000 tokens for 500 games, about 13,000 once
they are tagged, or half that with the smaller option), so you can keep asking follow-up questions in the same
conversation.

**With Claude Code:** open a terminal in this folder and run `claude`. [`CLAUDE.md`](CLAUDE.md) tells it how to
search your library, and to save your verdicts and new preferences as you talk, so it remembers next time.

## Tags

Open a game and type tags separated by commas, or let Claude Code do it: ask it to "tag my library" and it works
through `python -m advisor tags --untagged`, tagging each game by who it is for (`solo`, `coop`, `pvp`), how big it
is (`short`, `medium`, `long`, `endless`) and what you do in it. After that the tag bar in the Library tab, the
`find --tag` command and the Claude prompt all use them. Tags never mark a game as played.

## Your taste profile

Open **Profile** and describe, in your own words and any language, what you enjoy and what puts you off.
[`profile.example.md`](profile.example.md) is the starting template. Describe *why* you like things; which games you
played and for how long comes from the library automatically.

## Settings

Open **Settings** to decide what a sync reads:

- **GOG Galaxy:** tick the platforms to take from Galaxy. The table shows how many games Galaxy holds per platform
  and the date of its newest entry, so you can see which integration has gone stale. A platform you untick
  disappears from the library at the next sync. The database file can be set if Galaxy lives elsewhere.
- **Steam client:** whether to read live playtime from Steam's own files, whether to add played Steam games that
  Galaxy doesn't list, and the Steam folder if it isn't found automatically.
- **Clean-up:** whether demos, trials, playtests and test servers are hidden.

## Command line

```
python -m advisor sync                                   read the library from GOG Galaxy
python -m advisor stats                                  short summary
python -m advisor find "witcher"                         search titles
python -m advisor find --untouched --genre puzzle --min-score 80
python -m advisor find --untouched --tag solo --tag short    by your own tags (all must match)
python -m advisor find --about "conveyor"                text in title, summary, genres, tags, developer
python -m advisor show "Hades"                           everything about one game
python -m advisor note "Hades" --status done --verdict "Great runs, too much grinding later"
python -m advisor tag "Hades" solo endless roguelike     add tags (--remove, --clear)
python -m advisor tags                                   your tags with counts (--untagged, --apply FILE)
python -m advisor context "What should I play tonight?" --out prompt.md
python -m advisor export                                 data/library.csv
python -m advisor profile                                print your taste profile
python -m advisor notes                                  print all your statuses and verdicts
python -m advisor where                                  where your data is stored
```

Statuses: `playing`, `done`, `dropped`, `queued`, `suggested`, `nope`. Use `--hours` when Galaxy's playtime is wrong.

## Privacy

Everything stays on your PC, in `data/` inside the app's folder. Git ignores that folder, so it is never
committed or pushed, even if you fork or publish the app. `python -m advisor where` and the Settings tab show
it; set the `ADVISOR_DATA` environment variable to keep it somewhere else.

| File | What it holds |
|---|---|
| `library.json` | Your games, as read from Galaxy |
| `notes.json` | Your statuses and verdicts |
| `tags.json` | Your tags per game |
| `settings.json` | Which sources a sync reads |
| `profile.md` | Your taste profile |
| `steam_apps.json` | Cached names and genres of Steam games that Galaxy doesn't know |

- GOG Galaxy's database is opened **read-only** and copied into memory; it is never changed.
- From Steam, only `userdata/<account>/config/localconfig.vdf` and the installed games' manifests are read.
  Steam is never logged into, automated or changed.
- For Steam games Galaxy doesn't know, the name and genres come from Steam's public store API. Only the game's
  app id is sent, at most 60 lookups per sync, and the answers are cached.
- The web server only listens on `127.0.0.1` and refuses requests from other websites.
- Cover images load from GOG's image server (`images.gog.com`), the same images Galaxy shows.
- Nothing is sent to Claude unless you paste the prompt yourself or use Claude Code.

## Good to know

- **0 hours doesn't mean unplayed.** Galaxy can't see time played on consoles, other PCs or in some launchers.
  Add a note with `--hours` or a status, and recommendations will respect it.
- Critics scores, genres and themes come from GOG's game database, and some games have none.
- A game you own in one store and played in another shows up once. Demos, trials, playtests and test servers are
  hidden; tick **Hidden** in the Library tab to see them.
- Different editions (a remaster next to the original) stay separate games.
- "In library since" is when Galaxy first saw the game, which for many games is when you connected the platform.

Not affiliated with GOG, Valve, Epic or Anthropic.
