# How to help the project

Thanks for stopping by! Any help is welcome: an idea, a bug you found or a fix.

## Found a bug or have an idea

Open an issue and write:

- what you did and what you expected to see;
- what happened instead (a screenshot helps a lot);
- your Windows or macOS version, browser and AI assistant.

**Especially welcome:** websites with a line-by-line English translation of songs in German, Italian, Portuguese, French or Russian that let programs read their pages (no Cloudflare check, robots.txt allows the song pages). Section 10 of [PLAN.md](PLAN.md) lists the sites already checked.

## Want to send a fix

1. Fork the repository and make a separate branch.
2. Change the code in small steps. The page and the server were debugged many times; the list of old bugs is in section 10 of [PLAN.md](PLAN.md): do not bring them back.
3. Check before sending:
   - `python -X utf8 tools/music_tools.py check` says “no errors”;
   - the page opens through `Start music.bat`, the video plays, the lyrics and the translation open, tags work;
   - the page looks fine both on a wide screen and on a narrow one (a phone).
4. Do not add song lyrics, your own `notes.json`, `tags.json`, `hidden.json` to the repository.
5. Open a pull request and briefly describe what changed and why.

## Rules

- We do not work around the limits of YouTube and of the lyrics sites.
- We do not copy song lyrics into files, only links and ids.
- We write simply: the project is used by people who do not program.
