# Game Advisor

Your whole PC game library in one place, with stats and an easy way to ask Claude what to play next.

Games bought on Steam, Epic, GOG and other stores sit in separate launchers, and a long list of titles doesn't say
which one fits tonight. Game Advisor merges them into one library, lets you add your own tags and notes, and hands
all of it to Claude when you want a recommendation.

![Library tab: search box, filters and tag buttons above a grid of game covers, each with hours played, critics score, store, tags and status](docs/library.jpg)

*The Library tab, with made-up sample data.*

## What it does

- **Library:** search and filter by platform, genre, critics score, played or untouched, and your own status.
- **Tags:** your own labels, such as `solo`, `short` or `automation`. Store genres are too coarse to find "a solo game
  for one evening where I build a machine"; tags are not.
- **Stats:** where your hours go, what you played recently, and the highly rated games you have never started.
- **Notes:** what you thought of a game ("loved the crafting, hated the combat"). Claude uses them in every
  recommendation.
- **Ask Claude:** builds a prompt with your library, taste profile and notes. No API key needed.

![Stats tab: totals at the top, then bar charts of hours by genre, theme, platform and tag, and of untouched games by genre](docs/stats.png)

*The Stats tab, with the same sample data.*

## Requirements

- Windows with **GOG Galaxy 2.0**, your platforms connected, and one completed sync. Galaxy supplies the merged
  library; playtime for Steam games comes from the Steam client's files, which are more current.
- Python 3.10 or newer. Nothing else to install: only the standard library is used.

## Run it

Double-click **`run.bat`**, or:

```
python -m advisor
```

This opens `http://127.0.0.1:4871`. Press **Sync** to read your library, and again whenever you've played or bought
something.

## Ask Claude what to play

- **On claude.ai:** open **Ask Claude**, pick a preset or type a question, press **Copy prompt & open claude.ai**, and
  paste into the new chat.
- **With Claude Code:** run `claude` in this folder. [`CLAUDE.md`](CLAUDE.md) tells it how to search and tag your
  library, and to save your verdicts as you talk, so it remembers next time.

Both also read your taste profile, which you write in the **Profile** tab.

## Privacy

- Your library, notes and profile stay on your PC in `data/`, which Git ignores.
- GOG Galaxy's and Steam's files are only read, never changed.
- The web server only listens on `127.0.0.1`.
- Two things load from the internet: cover images, and names and genres of Steam games that Galaxy doesn't know.
- Nothing is sent to Claude unless you paste the prompt yourself or use Claude Code.

## More

[`docs/reference.md`](docs/reference.md) covers the command line, settings, tags, data files and known limits.

Not affiliated with GOG, Valve, Epic or Anthropic.
