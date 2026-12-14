# Instructions for an AI assistant

This is the site “Learn languages with songs”: a personal player with song lyrics and their translation, which the user fills with song lists.

**Before doing anything, read [PLAN.md](PLAN.md) in full and follow it strictly.**

The most important points from it:

- The page code (`index.html`, `server.ps1`, `server.py`, `Start music.bat`, `Start music.command`) is ready and tested. Do not rewrite it.
- Your job is the file `songs.js`. Change it only through `save_songs()` from `tools/music_tools.py`.
- Do not copy song lyrics into files, keep only paths and ids.
- After every change run `python -X utf8 tools/music_tools.py check`.
- `notes.json`, `tags.json`, `hidden.json` are the user's data: do not delete them and do not overwrite them whole.
- `README.md`, `LICENSE`, `CONTRIBUTING.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` describe the project for people. Do not change them unless the user asks.
