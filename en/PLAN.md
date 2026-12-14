# Music shelf: build plan for an AI assistant

This is a site that runs on the user's computer, for listening to songs and learning languages through them. The user sends song lists in any form: text, screenshots, links, “artist — album”. You turn them into a page with:

- tabs (sections);
- a YouTube player that moves on to the next song automatically;
- the lyrics right on the page, with an English translation next to the original, line by line;
- a note field for every song; the words in it become tag links, and clicking a tag filters the list;
- a ✕ button, “Remove the song from the shelf” (the song goes to `hidden.json`).

**Read this file in full first. Then follow the steps without skipping any.**

---

## 0. Rule number one: the code is finished and tested

This folder contains a working site that took weeks to debug:

| File | What it is | Can you change it? |
|---|---|---|
| `index.html` | the whole page: player, tabs, lyrics, notes, tags | **No**, unless the user asks for a new feature |
| `songs.js` | the list of tabs and songs (`const SECTIONS = [...]`). It starts with 11 **sample songs** marked `"demo": true`; delete them when you add the user's first songs (section 4.5) | **Yes, this is your main job.** Only through `save_songs()` (section 7) |
| `server.ps1` | a small local server on the built-in Windows PowerShell | **No** |
| `Start music.bat` | double-click to start on Windows | **No** |
| `server.py` | the same server in Python, for macOS and Linux | **No** |
| `Start music.command` | double-click to start on a Mac | **No** |
| `tools/music_tools.py` | finding videos and lyrics, checking songs.js | you may extend it, but never loosen its rules |
| `notes.json`, `tags.json`, `hidden.json` | created automatically: the user's notes, tags and hidden songs | **Never delete them or overwrite them wholesale** |
| `README.md`, `LICENSE`, `CONTRIBUTING.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.gitignore`, `.gitattributes` | the project description for people on GitHub and short pointers for AI assistants | **No**, unless the user asks |

Do not rewrite the site from scratch, and do not “improve” `index.html` or `server.ps1`. Every bug listed in section 10 is already fixed there, and a rewrite brings them back.

If a new feature is needed, change the code in small, careful steps, then run the full check in section 8.

---

## 1. Requirements

- Windows 10 or 11. The server runs on the built-in Windows PowerShell 5.1, so there is nothing to install.
- Or macOS (Linux works too). The server there is `server.py`, it needs Python 3 and no extra libraries. On a Mac type `python3` wherever this guide says `python`, and use Terminal instead of PowerShell.
- Python 3.9 or newer, only for the tools in `tools/`. Check: `python --version`.
  - If the Microsoft Store opens instead of a version number, Python is not installed. Install it from python.org and tick “Add python.exe to PATH”, or type `py -3` instead of `python`.
  - Run every script with `-X utf8`, otherwise Korean, Japanese or accented letters come out garbled in the console.
- **Run every command from the shelf folder** (the one with songs.js): `cd "C:\music"` first. The paths `tools/...` and `songs.js` in the commands are relative.
- If the folder was downloaded as a ZIP, Windows may show a warning the first time the .bat runs. Have the user run this once in PowerShell inside the shelf folder: `Get-ChildItem -Recurse | Unblock-File`.
- YouTube and the lyrics sites must open in an regular browser on this computer. If the user needs a VPN for that, that is fine. The ban in section 5 is only about working around the sites' own limits.
- Chrome, Edge or Firefox.
- A shelf folder, for example `C:\music\`. The path may contain spaces and non-Latin letters.

Starting the site:
- Double-click `Start music.bat`. A black “Music” window opens, along with a browser tab at `http://localhost:47811/`.
- If that port is busy, the server takes the next one, up to 47830.
- Keep the window open while listening.
- If `index.html` is opened directly, without the `.bat`, the page and the player work, but lyrics come only from lrclib (and lyrsense in a frame), and notes and tags are kept only in the browser. Always start the site with the `.bat`.
- On a Mac: double-click `Start music.command`, or run `python3 server.py` in Terminal from the shelf folder. A Terminal window opens instead of the black “Music” window. Everything this guide says about the `.bat` applies to the `.command` file too.
- If macOS refuses to open the downloaded `.command` file, the user right-clicks it and chooses Open. If it opens in a text editor, run `chmod +x "Start music.command"` once.

For your own checks start the server without a browser and **in the background**. Otherwise the command never returns, because the server runs until it is stopped.
`Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"$PWD\server.ps1",'-NoBrowser' -PassThru`
Note the process Id the command prints, and stop it after the check: `Stop-Process -Id <number>`. Stop only your own process.
On a Mac: `python3 server.py --no-browser &`, then `kill <number>` with the number the shell prints.

If the black “Music” window is already open, running the .bat again simply opens another browser tab on the same server.

---

## 2. How the site works

### The server (`server.ps1`; on a Mac `server.py`)

`server.py` answers every address exactly as `server.ps1` does. If the user asks for a change in one of them (a new lyrics site in `/lyr`, for example), make the same change in the other and compare their answers.

| Address | What it does |
|---|---|
| `/` | serves `index.html` |
| `/songs.js` | serves the song list. Caching is off, so after songs.js changes a page reload (F5) is enough |
| `/notes`, `/tags`, `/hidden` | GET reads, POST saves `notes.json`, `tags.json`, `hidden.json` next to the page. Saves go through a temp file, so a file is never left half-written, even if the window is closed mid-save |
| `/lyr?src=..&p=..` | downloads the lyrics page from the source site, because the browser cannot read other sites directly. Only paths of the known sites are allowed (path formats in section 3) |
| `/ping` | answers `music-shelf`; this is how the `.bat` recognises its own server |
| `/version` | hash of server.ps1. If a server from an older version of the script is already running on the port, the new server.ps1 stops it and takes the port |

### Where the user's data lives

- **Song key** for notes and tags: `"Title | Artist"`, that is, the `t` and `a` fields exactly.
- **Hidden song key**: `"tab id | Title | Artist"`.
- The data is kept in two places: in the browser (localStorage) and in the files `notes.json`, `tags.json`, `hidden.json`. The browser stores data separately for each port, which is why the files are needed.
- Which one wins when the page opens:
  - **tags:** the file `tags.json` wins;
  - **notes and hidden songs:** the file and the browser are **merged**. A key you delete from `notes.json` or `hidden.json` comes back from the browser the next time the page opens. So do not delete keys from these two files (see section 9).
- **Important:** if you change a song's `t` or `a`, its notes and tags are lost. Section 9 explains how to rename a song safely.

### Song order on the page

1. Songs with a translation come first (any source except `lr`, and `tx`), then songs with original lyrics only (`lr`), then songs with just a search link. In tabs with `nolyr` the order is exactly as in songs.js.
2. Inside each group the order is the same as in songs.js.
3. The player plays in list order and stops after the last song. There is no shuffle and no repeat, by design.

---

## 3. The `songs.js` format

The file is a single line:

```
const SECTIONS = [ ...JSON... ];
```

A tab:

```json
{"id": "es", "name": "Spanish", "songs": [ ... ]}
```

- `id`: Latin letters, digits, `-` or `_`. It must be unique and must never change once created; otherwise the tab's hidden songs reappear.
- `name`: the tab title as the user sees it.
- `nolyr: true`, optional: this tab has no lyrics button. Use it for instrumental music, classical, meditation, spa sounds.

A song:

```json
{"t": "Rayando el sol", "a": "Maná", "yt": "8lbsQyMhMT8", "sl": "2012/01/28/rayando-el-sol-by-mana"}
```

| Field | Required | What it is |
|---|---|---|
| `t` | yes | the correct official song title, spelled the way the artist writes it in Latin letters on YouTube and streaming services (“Spring Day”, “KICK BACK”, “99 Luftballons”) |
| `a` | yes | the artist. Guests with `ft.`: `Taylor Swift ft. Kendrick Lamar` |
| `yt` | recommended | the YouTube video **id**, exactly 11 characters. Not a link. From `https://www.youtube.com/watch?v=djV11Xbc914&t=30s` and from `https://youtu.be/djV11Xbc914?si=abc` the id is the same: `djV11Xbc914`. Without `yt` the song gets a “Find on YouTube” button |
| lyrics source | at most one | exactly one of the fields below, or none |
| `demo` | no | `true` only for the sample songs that ship in songs.js. **Never** set it on the user's songs (section 4.5) |

Lyrics sources. The text itself never goes into the file, only a path or an id:

| Field | Site | Example value | Direction | Use it for |
|---|---|---|---|---|
| `sl` | songlations.com | `"2012/01/28/rayando-el-sol-by-mana"` | Spanish song → **English** translation | **Spanish** songs (about 340 on the site: classics, salsa, rock en español, Maná, Shakira, Juanes, Natalia Lafourcade…) |
| `cc` | colorcodedlyrics.com | `"2017/02/12/bts-bangtansonyeondan-spring-day-bomnal"` | Korean or Japanese song → **English** | **K-pop and J-pop.** Only pages that have a translation column: many recent posts have none |
| `lc` | lacoccinelle.net | `"242857-the-beatles-let-it-be"` | **English** song → **French** translation | the “English songs → French” tab: someone learning French reads a familiar song with the French under each line |
| `lb` | lyricalbrazil.com | `"2023/09/04/pais-tropical"` | Brazilian (Portuguese) song → **English** | **Brazilian classics**: samba, bossa nova, MPB, Tropicália (Caetano Veloso, Jorge Ben, Chico Buarque, Cartola, Noel Rosa…). Only the posts written line by line, “Portuguese // English”: about 57 songs |
| `da` | deandretranslated.blogspot.com | `"2014/02/volume-iii-canzone-di-marinella"` | Italian song → **English** | **Fabrizio De André** songs only (about 120 with the two columns matching line by line) |
| `vg` | vagalume.com.br | `"adele/hello"` | **English** song → **Portuguese** translation | the “English → Portuguese” tab: someone learning Portuguese reads a familiar song with the Portuguese next to each line. The catalogue is very large |
| `ly` | lyrsense.com | `"taylor_swift/bad_blood_feat_kendrick_lamar"` | English song → **Russian** | the “English songs → Russian” tab, first choice |
| `am` | amalgama-lab.com | `"w/wanted/could_this_be_love"` | English song → **Russian** | the same tab, if lyrsense does not have the song |
| `lr` | lrclib.net | `7588340` (a number) | the original only, **no translation** | any language or song not covered above: German and French songs, Italian songs of other artists, Portuguese songs that Lyrical Brazil does not have… |
| `tx` | lyrics right in the file | `[["line","translation"], null, ...]` (`null` = an empty line between verses) | any | **only** (1) traditional chants and texts free of copyright, or (2) a text that **the user sent** in the chat or as a file for this specific song. Never find and paste in the lyrics of modern songs yourself. If the user sends a text in another language, fill the second column with an English translation |

If there is no source, the button says “genius ↗” (a search in a new tab). The button has a dashed outline, so the user can see where lyrics are still missing.

The lyrics button shows the name of the site (songlations ▾, colorcoded ▾, lacoccinelle ▾, lyricalbrazil ▾, deandre ▾, vagalume ▾, lyrsense ▾, amalgama ▾, lrclib ▾; for `tx` it says “Lyrics ▾”), so the user can see where the lyrics come from.

### Which languages get a translation

The shelf is built around English. Sites with a line-by-line **English** translation that allow programs to read them exist for Spanish, Korean and Japanese songs, plus two small ones for Portuguese (Lyrical Brazil: about 57 Brazilian classics) and Italian (one artist, Fabrizio De André). For French, Portuguese and Russian the shelf works in the **reverse direction**: a well-known English song with a translation into the language being learned. German songs and French songs have no such open site yet, and most Italian and Portuguese songs are not on the two small sites. Those songs get `lr`, the original lyrics with no translation, and you say so in the report. The research behind this (which sites were checked and why they were rejected) is in section 10, “Sites we can't use”.

---

## 4. Workflow: the user sends a list

### 4.1 Turn the list into a table

1. Whatever the format (text, a Spotify or YouTube Music screenshot, links), turn it into a list of “artist — title” pairs.
2. **Correct each title to the official one**: fix typos, wrong word order, and translated titles used in place of the original. Keep a single title, with no “/ second title”.
   - Example: “Lining the sun Mana” → “Rayando el sol”, Maná.
3. Do not drop parts like `(… Remix)`, `(Live)`, `(Acoustic)`, `(Japanese Ver.)`: they mark a different recording.
4. If a screenshot shows only an album or an artist, take the 1–3 best-known songs and say so in the report.
5. If you are not sure which song is meant, do not guess: list it in the report as a question.
6. If no artist is given and there is one well-known song by that title (“La Bamba”), take the best-known original recording (Ritchie Valens) and say in the report which one you chose. If several well-known songs share the title (“Hello”: Adele and Lionel Richie), point 5 applies: ask.
7. Instrumental classical music: put the **composer's** full name in `a` (“Johann Sebastian Bach”), not the performer (orchestra, soloist). Any decent performance works as the video, as long as the composer's surname is in the video title.

### 4.2 Sort into tabs

- You create tabs as you add songs. The site builds the left-hand menu from the tabs in songs.js automatically; no page code changes are needed.
- If the user did not say where songs should go, propose a layout once and ask. Then stick to it.
- **The default layout is by the language being learned**, since the site is for learning languages:
  - songs **sung** in that language: “Spanish” (`id: "es"`), “Korean” (`ko`), “Japanese” (`ja`), “German” (`de`), “Italian” (`it`) and so on;
  - English songs with a translation into that language get their own tab: “English → French” (`en-fr`), “English → Portuguese” (`en-pt`), “English → Russian” (`en-ru`). Ask the user whether they want such a tab: it suits someone who is learning French, Portuguese or Russian and likes English songs.
  - **An English song needs a translation language, and the list does not say which.** If the user gave English songs and did not say which language they are learning or which translation they want, ask once before adding them: French, Portuguese or Russian. Do not guess from the user's name, the language of their message or the other tabs. Remember the answer and use it for later English songs; if songs.js already has exactly one “English → …” tab with the user's own songs, use that direction without asking again.
  - Create a language tab when its first song appears. Do not create empty tabs.
- The user may ask for another layout: by level, by mood, by artist, “for running”. Level and mood often work better as tags (section 12), with the tabs kept by language. Suggest that, but let the user decide.
- Add a new tab only if the user agrees. Put new tabs at the end of the menu, in the order their first songs appear in the user's list.

### 4.3 Remove duplicates

- A duplicate is **the same title AND the same artist**, compared ignoring case, accents and punctuation.
- If that song is already in any tab, do not add it again, and say so in the report.
- Two different songs with the same title, for example “Dreams” by Fleetwood Mac and “Dreams” by The Cranberries, are not duplicates.
- A remix and the original are not duplicates either.

### 4.4 Next, in this order

- find the video: section 5;
- find the lyrics: section 6;
- write songs.js: section 7;
- check: section 8;
- report: section 11.

### 4.5 Sample songs: delete them when you add the first batch

songs.js ships with 11 songs with `"demo": true` in the tabs “Spanish”, “Korean”, “Japanese”, “Portuguese”, “Italian”, “German”, “English → French”, “English → Portuguese” and “English → Russian”. Together they cover every lyrics source (songlations, colorcoded, lyricalbrazil, deandre, lacoccinelle, vagalume, lyrsense, amalgama, lrclib). They are **samples**: they show how a song is recorded for each source and prove that the site works. They are not the user's songs.

- **Until the user sends their own list**, leave the samples alone. While they are there, the site shows the banner “The shelf now holds 11 sample songs…”, and each of them carries a “sample” label. The banner disappears on its own once no `demo` songs are left in songs.js.
- **Before adding the first batch**, tell the user in one sentence: “The shelf currently holds 11 sample songs. I'll remove them when I add yours.” If the user asks to keep some of them, remove the `demo` field from those, and they become regular songs.
- **Delete them in the same save as the first batch**: in one `save_songs()` call remove the songs with `demo: true` from all tabs and add the new ones. Code:
  ```python
  for sec in S:
      sec['songs'] = [s for s in sec['songs'] if not s.get('demo')]
  ```
- Do not delete the sample tabs that end up empty on your own initiative. If the user's layout is different (section 4.2), suggest renaming or removing them, and do it only once they agree.
- If the user's list has a song that matches a sample (for example “Let It Be” by The Beatles), it is **not** a duplicate: the sample is deleted and the user's song is added as an regular one, without `demo`.
  - If it is the same song, keep `t` and `a` **exactly as in the sample** (“Bad Blood” — “Taylor Swift ft. Kendrick Lamar”): notes and tags are kept by the key “title | artist”, so the song keeps whatever the user already wrote about it.
  - If a sample that is not in the user's list has a note or tags, ask: “The sample ‘…’ has a note of yours. Keep it on the shelf?” If you keep it, remove its `demo`.
- Do not touch `hidden.json`, `notes.json` and `tags.json` when deleting the samples. Keys with no matching song are harmless.
- While the samples are there, `check` prints “WARNING sample songs (demo): 11”. After the first batch this line must be gone.

---

## 5. YouTube video

The command for one song:

```
python -X utf8 tools/music_tools.py yt "Take On Me" "a-ha"
```

In your own script `mt.yt_pick(title, artist)` returns `{'yt', 'title', 'channel', 'views', 'why'}` or `None`.

The rules are already built into the tool:

1. The song title must be **in the video title**. The artist must be in the video title **or** the channel name.
2. Skipped: karaoke, covers, nightcore, 8D, sped up, slowed, instrumentals, reviews, reactions, lessons, compilations, mixes (except a video on the official channel: “Imagine (Ultimate Mix)” by John Lennon is the actual song), teasers, videos longer than 15 minutes.
   - For long pieces (classical, meditation, spa, ambient) add `--long` to the command (up to 90 minutes) or call `mt.yt_pick(t, a, max_minutes=90)`.
   - If the tool prints “NETWORK ERROR”, that does **not** mean there is no video. It means the YouTube page was not read. Do not record the song as “no video”; retry later.
3. Live, concert recordings and remixes are accepted only if that is part of the song title itself. (Radio Edit) and (Album Version) are fine.
   - The song title and the artist are matched **as whole words**: “Hello” is not found inside “Othello”.
4. Official channels come first (“Artist - Topic”, VEVO, a channel named like the artist, also written as one word: “johnlennon”), then the rest by views. If the results contain no official video at all, the tool searches again with the word “topic” (except `--long`).
5. **The video must pass both checks** (`yt_check`):
   - oEmbed answers 200. If not, the owner has disabled embedding and the player will show an error;
   - `playabilityStatus` on the video page is `"OK"`. `LOGIN_REQUIRED` means an age-restricted video that does not play without signing in.

What is up to you, not the tool:

- **Read the video title and channel yourself** for every song found. The tool only compares text, so it can get things wrong. Mistakes seen on this shelf:
  - for “Spring Day” by BTS the tool picked a channel named “BTS” with 6,000 views, a re-upload. The official clip is on “HYBE LABELS” (hundreds of millions of views). **A channel named after the artist with very few views is a re-upload:** search again with the label name (`yt "Spring Day" "BTS" HYBE LABELS`);
  - for “Rayando el sol” by Maná the tool picked “(feat. Pablo Alborán)”, a later duet, instead of the original clip;
  - for “KICK BACK” by Kenshi Yonezu it picked a short “ANIME edit”, because the official clip is titled “KICKBACK” in one word.
  - Short or common titles (“Hello”, “Stay”, “Amor”) match almost anything.
- **One video = one song.** `check` warns if a video repeats.
- For short or common titles add a qualifier to the query: `yt "Stay" "BLACKPINK" MV`. If the video title has neither the artist nor the composer, do not use it.
- **The artist in `a` is the singer or the band, not the channel name.** Channels like “Lyrics Vault” or “Music Where” are almost always re-uploaders.
- If nothing reliable turns up, leave `yt` out and write “video not found” in the report.

YouTube rate limits:
- There is a 1.2-second pause between requests, already built in. Do not lower it and do not run several searches in parallel.
- If the tool says “YouTube or a site asks us to stop” (answer 429 or the google.com/sorry page), **stop for 30–60 minutes**. Do not work around it: do not switch proxies or VPNs to get around it, and do not fake a User-Agent. The user's regular VPN, the one YouTube already opens through, does not count as a workaround.
- Search a long list (hundreds of songs) in batches. Save results to a file as you go, for example `tools/found_yt.json` keyed by “title | artist”. That way you can pick up after a pause instead of starting over. The file is temporary: once the batch is in songs.js and `check` has passed, delete it.

---

## 6. Lyrics and translation

The command states the language the song is **sung** in and, for an English song, which translation is needed:

```
python -X utf8 tools/music_tools.py lyrics "Rayando el sol" "Maná" es
python -X utf8 tools/music_tools.py lyrics "Spring Day" "BTS" ko
python -X utf8 tools/music_tools.py lyrics "KICK BACK" "Kenshi Yonezu" ja
python -X utf8 tools/music_tools.py lyrics "País Tropical" "Jorge Ben" pt
python -X utf8 tools/music_tools.py lyrics "La canzone di Marinella" "Fabrizio De André" it
python -X utf8 tools/music_tools.py lyrics "Let It Be" "The Beatles" en fr
python -X utf8 tools/music_tools.py lyrics "Hello" "Adele" en pt
python -X utf8 tools/music_tools.py lyrics "Bad Blood" "Taylor Swift ft. Kendrick Lamar" en ru
python -X utf8 tools/music_tools.py lyrics "99 Luftballons" "Nena" de
```

In a script `mt.find_lyrics(t, a, lang, to=None)` returns `{'sl': ...}`, `{'cc': ...}`, `{'lb': ...}`, `{'da': ...}`, `{'lc': ...}`, `{'vg': ...}`, `{'ly': ...}`, `{'am': ...}`, `{'lr': ...}` or `{}`.

Search order:

- **Spanish song (`es`):** Songlations → lrclib (original only).
- **Korean (`ko`) or Japanese (`ja`) song:** Color Coded Lyrics → lrclib.
- **Portuguese song (`pt`):** Lyrical Brazil → lrclib.
- **Italian song (`it`):** “Fabrizio De André in English” (only if the artist is Fabrizio De André) → lrclib.
- **English song (`en`):** with `fr`, La Coccinelle; with `pt`, Vagalume; with `ru`, lyrsense → amalgama; then lrclib. Without `fr`/`pt`/`ru`, lrclib only.
- **Any other language:** lrclib only. Say in the report that the song has no translation.

How a page is chosen when the site has several versions of the song:
- the exact title first (“Despacito”, not “Despacito (Remix)”);
- Remix, Live, Acoustic, Cover, “Japanese Ver.”, “English Ver.” and other recordings are skipped unless that is part of the song title itself;
- if `a` has a guest (“Taylor Swift ft. Kendrick Lamar”), the version with that guest is chosen; with no guest, the regular one.

Still check the path in the result: if it contains `remix`, `live`, `japanese-ver`, `english-ver` or a different title, find the right page by hand.

Required checks:

1. **The artist must match, not only the title.** The tools read the title and the artist on the page itself (Songlations, Color Coded Lyrics, La Coccinelle, Lyrical Brazil, Vagalume) or take the artist from the page address (lyrsense, amalgama) and from the record (lrclib).
2. **Songlations.** The site has about 340 songs; the tool takes the list from the site map and opens the pages whose address contains the words of the title. The addresses come in several forms (`suavemente_elvis-crespo`, `rayando-el-sol-by-mana`, `selena_el-chico-del-apartamento-512`), so do not build them yourself. Page titles look like ““Rayando el Sol” (Lining the Sun) by Maná”: the part in parentheses is the English title, not part of the song title.
3. **Color Coded Lyrics.** The first search in a run reads about 30 site map files (≈20 000 songs), roughly a minute and a half; later searches in the same script are fast, so search a batch of K-pop/J-pop songs in one script. Only pages with a column of the original script (Korean/Hangul/Kanji/Japanese) **and** a “Translation”/“English” column are accepted. The address starts with the artist in Latin letters, often followed by the name in Korean letters (`bts-bangtansonyeondan-…`, `iu-…`). If the tool finds nothing, open the artist's “Lyrics Index” page on the site (for example “IU (아이유) Lyrics Index”) and find the song there by hand; check that the page has the translation column.
4. **La Coccinelle.** The tool uses the site's own search form. The page title looks like “Paroles et traduction The Beatles : Let It Be - paroles de chanson”; a page that says only “Paroles …” has no translation and is skipped.
5. **lyrsense** (English → Russian): song addresses cannot be guessed (`hello_adele`, `closer_cs`, `cold_water_`). The tool reads the artist page `lyrsense.com/<artist>` and looks for the song by title. The artist address is built like this: `The Beach Boys` → `beach_boys_the`, `a-ha` → `a_ha`, `Adele` → `adele`. If nothing is found, try opening the artist page by hand under a different spelling.
6. **Lyrical Brazil.** A blog of Brazilian classics with commentary. Only the posts where every line is “Portuguese // English” are accepted (about 57 of 189); older posts keep the English and the Portuguese text in separate blocks with different line breaks and cannot be paired. The blog names the **songwriters** and sometimes the singer of the recording, so write in `a` the artist the blog names (for “País Tropical” — Jorge Ben). If the tool finds nothing for a singer who only recorded the song, look the song up on the site; if the post exists, check for yourself that it is the same song and set `lb` by hand.
7. **“Fabrizio De André in English”.** One artist. The Italian text is in the left cell of a table, the English one in the right cell; only pages where both have the same verses with the same number of lines are accepted. Post titles look like “Volume III: La canzone di Marinella - Marinella's Song”: the tool takes the Italian part. Songs in Genoese dialect are there too.
8. **Vagalume.** The tool reads the artist's page (`vagalume.com.br/the-beatles/`), finds the song by title and opens its translation page (`…-traducao.html`); a song without a translation has no such page and is skipped. The site translates songs of **any** language into Portuguese, so use `vg` only for English songs in the “English → Portuguese” tab: a German song with a Portuguese translation is of no use on this shelf.
9. If a song ends up with lrclib only, there will be no translation. Say so in the report.

If nothing is found, leave the source out. The song gets a “genius ↗” search button.

---

## 7. Write `songs.js`

Write the file **only with a Python script**, never by hand and never by find-and-replace:

```python
import sys; sys.path.insert(0, 'tools'); import music_tools as mt
S = mt.load_songs()                       # read the current file again, right before the change
# ... change S: add songs to the right tabs, S[i]['songs'].append({...}) ...
mt.save_songs(S)                          # writes the whole file, first to a temp file, checks it and swaps
```

- Before a big change make a copy: `songs.backup-YYYY-MM-DD.js`.
- Read the file again right before writing. The user or another chat may have changed it while you were searching for videos.
- Add new songs at the end of the tab, unless the user asked for another order.

---

## 8. The check: mandatory, every time

1. Offline check: format, duplicates, repeated videos, lyrics source in the server's format.

```
python -X utf8 tools/music_tools.py check
```

   It must say “RESULT: no errors”. Read every “WARNING” and decide what to do about it.

2. Online check: every video plays (`yt`); every page with a translation (`sl`, `cc`, `lc`, `lb`, `da`, `vg`, `ly`, `am`) exists, has the translation, and its title and artist match this song (not a remix, a live version or a different song); every lrclib id (`lr`) is the right one. “NOT CHECKED, network error” means run it again later; it does not mean the page is missing. “The site did not let us check” means the site has blocked programs: open the page in a browser yourself and do not work around the protection. The check is slow, about 3 seconds per song, so you can limit it to the new songs: add `--only "Title | Artist"` for each (the option can be repeated).

```
python -X utf8 tools/music_tools.py check --online
```

3. In the browser: run the `.bat` or reload the open page and check by hand:
   - [ ] the tabs are visible, and their counters match the number of songs;
   - [ ] the coral ▶ button of a new song: the video plays, its title is under it;
   - [ ] the ⏭ icon under the video (tooltip “Next song”) moves to the next song; after a song ends the next one starts on its own;
   - [ ] the lyrics button of a new song opens the lyrics, a click on the song title opens and closes them too. A song with a translation shows two columns: the original and the translation, line by line. The copy icons in the top right corner of each column work (tooltips “Copy the original…” and “Copy the translation…”); the video changes height when you drag the strip under it;
   - [ ] a note: type “test, check” and press Enter. Tags #test #check appear, clicking a tag leaves only this song in the list. Then remove both tags with the ×;
   - [ ] the browser console (F12 → Console) has no red errors.

If you had to change `index.html` or `server.ps1`, also check:

   - [ ] restart the `.bat`: notes and tags are still there;
   - [ ] two browser tabs with the site: a tag from one does not wipe a tag from the other;
   - [ ] a narrow window of about 375 px, like a phone: nothing overflows the edge;
   - [ ] Windows dark theme.

---

## 9. Handling what the user did on the page

- **✕ “Remove the song from the shelf”** means “delete this song later”. Hidden songs are in `hidden.json`, an object with keys `"tab | title | artist"`, each `{sec, t, a}`.
  - When the user asks, delete these songs from songs.js.
  - **Leave `hidden.json` alone when you do.** A key with no song is harmless, and a deleted key comes back from the browser anyway.
  - If a removed song is later added again to the same tab, it will be hidden. Then add it to another tab or ask the user to press “Undo” right after hiding. Better still, do not re-add songs the user has hidden.
- **Renaming a song** (you fixed `t` or `a`): **copy** its data to the new key, otherwise it is lost:
  - in `notes.json` and `tags.json` add the key `"new t | new a"` with the same value as `"old t | old a"`;
  - in `tags.json` then delete the old key. In `notes.json` you may leave it: the browser brings it back anyway, and it does no harm;
  - if the song is hidden, add the new key to `hidden.json` too (with the tab id in front).
- **Moving a song to another tab:** notes and tags stay, because the key has no tab. If the song was hidden, the key in hidden.json must be rewritten.
- The server may be running and writing these files at the same moment. Change them quickly, in a single script: read, change, write. Then ask the user to reload the page.

---

## 10. Pitfalls: every one of these was a real bug, now fixed. Do not bring them back

**Server (PowerShell 5.1)**

1. `[IO.File]::Replace(tmp, file, $null)`: PowerShell turns `$null` into an empty string, and every save after the first silently fails. Correct: `[NullString]::Value`.
2. server.ps1 must be **UTF-8 with BOM** and CRLF line ends. Without the BOM PowerShell 5.1 reads the file as ANSI. Many file-writing tools drop the BOM. Check after any change: `Format-Hex server.ps1 -Count 3` must show `EF BB BF`. Write it from Python like this: `open('server.ps1','w',encoding='utf-8-sig',newline='\r\n')`.
3. The old server is stopped only by the **full path** of this server.ps1. Otherwise another project's server with the same file name could be closed.
4. Response to a save: 413 if the body is too big, 500 on a write error. Otherwise the page thinks everything was saved.
5. `server.py` and `Start music.command` must keep **LF** line ends, and the `.command` file must stay executable. With CRLF a Mac will not run them.
6. In `server.py` do not pass your own SSL context to `urlopen` without need: without ALPN some lyrics sites answer 403. The built-in default works.
5. amalgama serves pages in windows-1251. The server already handles it.

**Page**

6. localStorage is separate for every port. So the data lives in files, and the file wins over the browser.
7. Two open tabs of the site used to wipe each other's tags. Now only the songs changed in this tab are saved, one save at a time. The file is re-read when you return to the tab.
8. A video that is age-restricted or has embedding disabled shows up as “Video unavailable” in the player. So every video is checked in two ways (section 5).
9. If a video cannot be embedded, the player moves to the next one on its own (`onError`).

**Tags** (details in section 12)

10. Letters that look the same in Latin and Cyrillic (“pок” with a Latin p) created a second tag. Words are now normalised to their main alphabet.
11. “rock–n–roll” with a long dash, “drive_and_power” → one tag `rock-n-roll`, `drive-and-power`.
12. One-letter words (“a”, “n”) do not become tags. Digits and emoji do.
13. Words in Sanskrit and Hindi (शिवाय) are not cut into pieces: the regular expression has `\p{M}`.
14. A note without words (“!!!”) is not erased; it stays with the message “No words for tags here”.
15. A long tag without spaces stretched the page on a phone. Now it wraps.
16. Enter while typing through an IME (Japanese, Chinese, Korean input) must not fire: checks `isComposing` and `keyCode===229`.
17. Clearing the filter in a tab without tags made the page jump to the top. Fixed.
18. If the filter changed while a song outside it was playing, the player continues from the start of the filtered list instead of stopping.

**Data**

19. A YouTube channel name ≠ the artist. A channel named like the artist with very few views is a re-upload (section 5).
20. Matching by title alone finds someone else's song: check the artist.
21. Deduplication that ignored brackets like `(… Remix)` wrongly discarded remixes.
22. “(Japanese Ver.)”, “(English Ver.)” of a K-pop song is another text, not a translation: the tools treat it as another recording.
23. Color Coded Lyrics: many recent posts have only romanization and the original, no translation. The tools skip them; do not set `cc` on such a page.

**Sites we can't use** (checked in December 2026; do not wire them in and do not look for a workaround)

| Site | Why not |
|---|---|
| lyricstranslate.com | Cloudflare check page (403 “Just a moment”) for programs |
| lyricfluent.com | its robots.txt forbids `/lessons/` (the song pages) to all robots |
| letras.com, letras.mus.br | 403 for programs |
| songtexte.com | empty answer 202 with a bot check |
| genius.com, LyricFind | 403 “Request blocked” |
| musica.com, angolotesti.it | the translation is on a separate page from the original, and their verses differ in line count: they cannot be paired line by line |
| letras.com.br | opens and pairs the lines, but it is the same kind of source as Vagalume (any song → Portuguese); one is enough |
| deutschelieder.wordpress.com | essays about German songs written in German, no English translation |
| affenknecht.com | Rammstein only; its security plugin answers 403 to programs on part of the site |
| lieder.net, antiwarsongs.org, mamalisa.com | open, but art songs, protest songs and children's songs, each with its own layout; not connected, could be added if a user needs them |
| italyheritage.com | its robots.txt forbids AI robots |
| rockol.it, paroles-musique.com, cifraclub.com.br, letssingit.com | 403 for programs |
| testitradotti.it | song pages no longer have the lyrics |
| animelyrics.com | Cloudflare check page |
| lyrical-nonsense.com | now redirects to a Japanese-only site |
| russmus.net | the domain no longer belongs to a music site |
| golyr.de, magistrix.de, lyrix.at | no response |

If the user copies a text from such a site themselves and sends it, put it into `tx`.

---

## 11. Report to the user after every batch

Write briefly and plainly, in the language the user writes to you in:

- how many songs were added and to which tabs;
- in the first report: “the sample songs (11) were deleted”, or which of them were kept at the user's request;
- which titles you fixed (before → after);
- which songs were skipped as duplicates and where they already are;
- which songs have no video and which have no lyrics; which have lyrics without a translation (lrclib only);
- what you are unsure about (a video from an uploader channel, an uncertain artist), so the user can check and, if needed, hide the song with ✕;
- what you did **not** check (for example, you did not listen to the videos).

Do not write “checked every video” if you only compared titles. Be accurate: “compared the titles, did not listen to the videos”.

---

## 12. Tags: how they work, so you do not break them

The intended behaviour:

- In a song's “Note” field you type words separated by commas or spaces.
- **Enter in the field** turns this song's words into tag links above the field. The field is cleared, the cursor stays in it.
- The **“Turn notes into tags”** button does the same for every note in every tab in one go.
- Repeats are not added: “Rock”, “rock” and “ROCK” are one tag. Any alphabet works the same. A hyphen and an apostrophe do not break a word: `hip-hop`, `lo-fi`, `rock'n'roll`.
- **Clicking a tag** leaves only the songs with that tag in the tab. The rows look the same as usual.
  - Above the list a line reads “Filter: #tag ✕ clear”; a second click removes the filter.
  - The filter stays when you switch tabs. The tab numbers count only the songs with the tag.
  - The player (“Next” and auto-advance) only goes through the filtered songs, so a tag works as a playlist.
- Above the list sits the tab's **tag cloud**, with counters.
- **×** next to a tag removes it from one song. The removal can be undone with the “Undo” button.
- Search finds songs by tag too; you can type the hash sign: `#evening`.
- “Copy the notes” buttons add the tags to the song line: `Title - Artist (note) #rock #sad`.
- Tags belong to a song (key “title | artist”) whichever tab it is in, and are stored in `tags.json`.

---

## 13. What not to do

- Do not copy song lyrics into files. Only paths and ids. The exception is a text the user sent for a song themselves (the `tx` field, section 3).
- Do not add a song without the duplicate check.
- Do not use a video that failed `yt_check`.
- Do not work around the limits of YouTube and of the lyrics sites. Do not fake headers to get through a site's protection: if a site answers 403, it is simply not used.
- Do not rewrite `notes.json`, `tags.json` or `hidden.json` wholesale, and do not delete them.
- Do not change tab `id`s.
- Do not add shuffle or repeat to the player unless the user asks.
- Do not say “done” until points 1 and 3 of section 8 have passed.
