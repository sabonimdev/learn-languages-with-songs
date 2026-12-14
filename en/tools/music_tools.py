# -*- coding: utf-8 -*-
r"""
Tools for filling songs.js: find YouTube videos, find lyrics pages with translations, check the list.
Python 3.9+ standard library only, nothing to install.

Run ONLY from the shelf folder (where songs.js is): cd "C:\music" (if python opens the Microsoft Store, type py -3 instead):
  python -X utf8 tools/music_tools.py yt "Take On Me" "a-ha"                 find and check a video
  python -X utf8 tools/music_tools.py yt "Air" "Bach" --long                  same for long pieces (classical, meditation: up to 90 min)
  python -X utf8 tools/music_tools.py ytcheck QcIy9NiNbmo                     check one video
  python -X utf8 tools/music_tools.py lyrics "Rayando el sol" "Maná" es       find lyrics + English translation of a song sung in Spanish
  python -X utf8 tools/music_tools.py lyrics "Love poem" "IU" ko              ... sung in Korean (ja = Japanese)
  python -X utf8 tools/music_tools.py lyrics "Haiti" "Caetano Veloso" pt      ... sung in Portuguese (Brazilian songs)
  python -X utf8 tools/music_tools.py lyrics "Le nuvole" "Fabrizio De André" it   ... sung in Italian (songs of Fabrizio De André only)
  python -X utf8 tools/music_tools.py lyrics "Let It Be" "The Beatles" en fr  English song with a French translation (en pt = Portuguese, en ru = Russian)
  python -X utf8 tools/music_tools.py lyrics "99 Luftballons" "Nena" de       other languages: original lyrics only (lrclib)
  python -X utf8 tools/music_tools.py check                                   check songs.js offline
  python -X utf8 tools/music_tools.py check --online                          same + online: videos (yt) and every lyrics page
  python -X utf8 tools/music_tools.py check --online --only "Love poem | IU" --only "Let It Be | The Beatles"
                                                                              online check of these songs only ("title | artist")

From your own script:
  import sys; sys.path.insert(0, 'tools'); import music_tools as mt
  mt.yt_pick('Take On Me', 'a-ha', max_minutes=15)  ->  {'yt': 'djV11Xbc914', 'title': ..., 'channel': ..., 'views': ..., 'why': ...} or None
  mt.find_lyrics('Rayando el sol', 'Maná', 'es')    ->  {'sl': '2012/01/28/rayando-el-sol-by-mana'} / {'cc': ...} / {'lc': ...} /
                                                        {'lb': ...} / {'da': ...} / {'vg': ...} / {'ly': ...} / {'am': ...} / {'lr': 123} / {}

The rules built in here come from mistakes made on earlier shelves; do not loosen them without a reason.
"""
import json, re, sys, time, unicodedata, urllib.request, urllib.parse, urllib.error, os
import html as _html

for _st in (sys.stdout, sys.stderr):   # non-Latin letters in the Windows console even without -X utf8
    try:
        _st.reconfigure(encoding='utf-8')
    except Exception:
        pass

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the shelf folder (parent of tools/)
SONGS = os.path.join(KIT, 'songs.js')

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36'
PAUSE = 1.2          # seconds between requests to one site; never lower it
_last = {}


class SearchUnreadable(Exception):
    """The search page came back empty or wrong: this does NOT mean "no video". Check the connection and retry later."""


class RateLimited(Exception):
    """YouTube or a site asked us to stop (429 / google.com/sorry page). Wait 30-60 minutes, do NOT work around it."""


def get(url, enc='utf-8', tries=2, data=None):
    """Download a page. Returns (status, text). Waits between requests to one host by itself.
    data: a dict sent as an ordinary form POST (the La Coccinelle search form)."""
    host = urllib.parse.urlsplit(url).netloc
    wait = PAUSE - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={'User-Agent': UA, 'Accept-Language': 'en,en-US;q=0.8'})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                _last[host] = time.time()
                if 'google.com/sorry' in r.geturl():
                    raise RateLimited(url)
                return r.status, r.read().decode(enc, 'replace')
        except urllib.error.HTTPError as e:
            _last[host] = time.time()
            if e.code == 429:
                raise RateLimited(url)
            return e.code, ''
        except RateLimited:
            raise
        except Exception:
            _last[host] = time.time()
            if n == tries - 1:
                return 0, ''
            time.sleep(3)
    return 0, ''


# ---------------- comparing titles ----------------

def norm(s):
    """For comparing: lower case, no punctuation, no accents (é = e), & = and."""
    s = unicodedata.normalize('NFKD', s.lower().replace('ё', 'е'))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.replace('&', ' and ').replace('’', "'").replace("'", '')
    s = re.sub(r'[^\w]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def strip_parens(s):
    return re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', s).strip()


def main_artist(a):
    """'Taylor Swift ft. Kendrick Lamar' -> 'Taylor Swift'."""
    # split only on guests: 'Simon & Garfunkel' and 'Earth, Wind & Fire' stay whole
    return re.split(r'\s+(?:ft\.?|feat\.?|featuring|vs\.?|with|con|avec|mit)\s+|\s*\(feat', a, flags=re.I)[0].strip()


STOP = {'the', 'and', 'a', 'an', 'of', 'feat', 'ft', 'band', 'los', 'las', 'la', 'el', 'le', 'les', 'die', 'der', 'y'}


def has_phrase(phrase, text):
    """phrase stands in text as whole words (both already norm-ed): 'hello' is not found in 'othello'."""
    return bool(phrase) and re.search(r'(^| )' + re.escape(phrase) + r'( |$)', text) is not None


# words in brackets after which it is another recording with other lyrics: “Despacito (Remix)” is not “Despacito”
VARIANT = re.compile(r'\b(remix\w*|rmx|mix|live|acoustic|acustic\w*|unplugged|instrumental|cover|karaoke|reprise|mashup|'
                     r'en vivo|en directo|version live|ремикс\w*|кавер\w*|'
                     # “Spring Day (Japanese Ver.)” is another text, not a translation of the Korean one
                     r'japanese|korean|english|chinese|spanish|english ver\w*)\b')


def title_rank(found, wanted, artist=''):
    """How well a found title fits the wanted one, lower = better:
    0 the same title (and if artist has a guest, “Taylor Swift ft. Kendrick Lamar”, the version with that guest),
    1 differs only in guests (feat. + names from artist), or the exact title without the wanted guest,
    2 another note in brackets (Radio Edit, Taylor's Version, a translated title),
    None another song or another recording (Remix, Live)."""
    f, w = norm(found), norm(wanted)
    words = set(f.split())
    guests = set(norm(artist).split()) - set(norm(main_artist(artist)).split()) - {'feat', 'ft', 'featuring'}
    with_guest = bool(guests) and guests <= words
    if f == w:
        return 1 if guests and not with_guest else 0
    if norm(strip_parens(found)) != norm(strip_parens(wanted)):
        return None
    extra = words ^ set(w.split())
    if VARIANT.search(' '.join(extra)):
        return None
    if extra <= {'feat', 'ft', 'featuring', 'with'} | set(norm(artist).split()):
        return 0 if with_guest else 1
    return 2


def same_title(a, b):
    return title_rank(a, b) is not None


def best_titles(pairs, title, artist=''):
    """[(value, found title)] -> the values that fit, best (exact) first."""
    ranked = [(title_rank(text, title, artist), i, v) for i, (v, text) in enumerate(pairs)]
    return [x[2] for x in sorted(x for x in ranked if x[0] is not None)]


def same_artist(found, artist):
    """The artist on a lyrics page is the song's artist: the main artist's name stands in it as whole words, or the
    other way round ('Selena' and 'Selena Quintanilla-Perez', 'Juanes and Sebastián Yatra' and 'Juanes ft. Sebastián Yatra')."""
    a, f = norm(main_artist(artist)), norm(found)
    if a.startswith('the '):
        a = a[4:]
    if f.startswith('the '):
        f = f[4:]
    return bool(a and f) and (has_phrase(a, f) or has_phrase(f, a))


# ---------------- YouTube ----------------

def _walk(o, key):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                yield v
            else:
                yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def yt_search(query, limit=12):
    """YouTube search results: [{id, title, channel, views, seconds}]."""
    code, html = get('https://www.youtube.com/results?search_query=' + urllib.parse.quote(query) + '&hl=en')
    m = re.search(r'var ytInitialData = (\{.*?\});</script>', html, re.S)
    if not m:
        raise SearchUnreadable(f'the YouTube search page could not be read (code {code}): no internet / YouTube slow / cookie consent page')
    out = []
    for v in _walk(json.loads(m.group(1)), 'videoRenderer'):
        try:
            vid = v['videoId']
            title = ''.join(r['text'] for r in v['title']['runs'])
            ch = ''.join(r['text'] for r in v.get('ownerText', {}).get('runs', []))
            views = int(re.sub(r'\D', '', v.get('viewCountText', {}).get('simpleText', '') or '0') or 0)
            ln = v.get('lengthText', {}).get('simpleText', '')
            secs = 0
            for part in ln.split(':'):
                secs = secs * 60 + int(part or 0)
            out.append({'id': vid, 'title': title, 'channel': ch, 'views': views, 'seconds': secs})
        except (KeyError, ValueError):
            continue
        if len(out) >= limit:
            break
    return out


def yt_check(vid):
    """(True, oembed_title, channel) if the video may be embedded AND plays without signing in; otherwise (False, reason, '').
    A network error (no answer, 5xx, a page without playabilityStatus such as cookie consent) -> SearchUnreadable:
    that does NOT mean the video is broken."""
    code, body = get('https://www.youtube.com/oembed?url=' + urllib.parse.quote('https://www.youtube.com/watch?v=' + vid) + '&format=json')
    if code == 0 or code >= 500:
        raise SearchUnreadable(f'oEmbed for {vid} did not answer (code {code}): no internet or YouTube unavailable')
    if code != 200:
        return False, f'oEmbed {code} (401/403 = the owner forbids embedding, 404 = no such video)', ''
    try:
        meta = json.loads(body)
    except ValueError:
        raise SearchUnreadable(f'oEmbed for {vid} did not answer JSON: wrong page (proxy, cookie consent)')
    code, html = get('https://www.youtube.com/watch?v=' + vid + '&hl=en')
    m = re.search(r'"playabilityStatus":\{"status":"([A-Z_]+)"', html)
    if not m:
        raise SearchUnreadable(f'the page of video {vid} could not be read (code {code}): no internet / cookie consent page')
    st = m.group(1)
    if st != 'OK':
        return False, f'playabilityStatus {st} (LOGIN_REQUIRED = age-restricted, the player will say "Video unavailable")', ''
    return True, meta.get('title', ''), meta.get('author_name', '')


BAD = re.compile(r'karaoke|караоке|кавер|\bcover\b|nightcore|\b8d\b|sped ?up|slowed|reverb|instrumental|'
                 r'reaction|tutorial|lesson|\bclase\b|\bcours\b|full album|álbum completo|album complet|'
                 r'\b\d+\s*(hours?|horas?|heures?)\b|playlist|teaser|trailer|shorts', re.I)
LIVE = re.compile(r'\blive\b|\bconcert|\ben vivo\b|\ben directo\b|\bconcierto|\bkonzert', re.I)
REMIX = re.compile(r'remix|bootleg|rework|\bvip\b', re.I)   # (Radio Edit) and (Album Version) are fine
# “mix” is usually a compilation (“80s Mix”), but on the official channel it is the song itself: “Imagine (Ultimate Mix)” by John Lennon
MIX = re.compile(r'\bmix\b', re.I)


def yt_pick(title, artist, extra_query='', max_minutes=15):
    """The best working video for a song, or None. Prints why it was chosen, so a person or an AI can double-check.
    Rules:
      - the song title must be in the video title (without brackets counts too);
      - the main artist's name - in the video title or in the channel name;
      - no karaoke, covers, nightcore, reviews, compilations, hour-long mixes (“Mix” only on the official channel);
      - no official video at all -> a second search with the word topic (channel “<artist> - Topic”);
      - live and remix only if they are in the song title itself;
      - official first: channel “<artist> - Topic”, VEVO, channel = artist; then by views;
      - the winner must pass yt_check (oEmbed 200 + playabilityStatus OK).
    A network error while searching or checking -> SearchUnreadable (not None): None only means "no fitting working video"."""
    a_main = main_artist(artist)
    a_full = norm(a_main)
    a_words = [w for w in a_full.split() if w not in STOP and len(w) > 2]
    t_n, t_short = norm(title), norm(strip_parens(title))
    cands, seen = [], set()
    # the second search with the word topic - only if the first one has no official video at all
    for q in (f'{a_main} {title} {extra_query}', f'{a_main} {title} topic'):
        # classical and meditation (--long) have no "own" channel: any performer is a Topic there, no second search
        if q.endswith(' topic') and (max_minutes > 15 or any(c[0] == 0 for c in cands)):
            break
        for v in yt_search(q.strip()):
            if v['id'] in seen:
                continue
            seen.add(v['id'])
            vt, ch = norm(v['title']), norm(v['channel'])
            if not (has_phrase(t_short, vt) or has_phrase(t_n, vt)):
                continue
            # the whole artist name, or any significant word of it as a whole word (Taylor Swift -> 'swift')
            if not (has_phrase(a_full, vt) or has_phrase(a_full, ch) or any(has_phrase(w, vt) or has_phrase(w, ch) for w in a_words)):
                continue
            if BAD.search(v['title']) and not BAD.search(title):
                continue
            if LIVE.search(v['title']) and not LIVE.search(title):
                continue
            if REMIX.search(v['title']) and not REMIX.search(title):
                continue
            if v['seconds'] and v['seconds'] > max_minutes * 60:
                continue
            # the channel may be written as one word: “johnlennon”, “JohnLennonOfficial”
            ch_c, a_c = ch.replace(' ', ''), a_full.replace(' ', '')
            official = (ch.endswith(' topic') or 'vevo' in ch or set(a_full.split()) <= set(ch.split())
                        or ch_c in (a_c, a_c + 'official', 'official' + a_c))
            if MIX.search(v['title']) and not MIX.search(title) and not official:
                continue
            cands.append((0 if official else 1, -v['views'], v))
    cands.sort(key=lambda x: (x[0], x[1]))
    for official, _, v in cands[:5]:
        ok, otitle, ch = yt_check(v['id'])
        if ok:
            return {'yt': v['id'], 'title': otitle, 'channel': ch, 'views': v['views'],
                    'why': ('official channel' if official == 0 else 'the most popular fitting video')}
    return None


# ---------------- lyrics pages ----------------
# Every source below gives the original AND a translation, line against line. The lyrics themselves are never
# stored: songs.js keeps only the page path, and server.ps1 fetches the page when the user opens the lyrics.

# Cloudflare and similar protections: a check page instead of the song. We do not work around it, we only report it.
BLOCKED = re.compile(r'Just a moment|cf-challenge|Attention Required|captcha', re.I)


def _page_title(html, patterns):
    """The first non-empty match from patterns, without tags and html entities, or ''."""
    for p in patterns:
        m = re.search(p, html, re.S | re.I)
        if m:
            t = _html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))
            t = re.sub(r'\s+', ' ', t).strip()
            if t:
                return t
    return ''


def _slug(s, sep='-'):
    """'Rayando el Sol' -> 'rayando-el-sol' (accents dropped), as the sites build their addresses."""
    return re.sub(r'[^a-z0-9]+', sep, norm(s)).strip(sep)


def _best_page(paths, url, page_info, has_tr, title, artist, limit=8):
    """Open the candidate pages (at most limit) and return the one whose title fits best (title_rank), whose artist is
    the song's artist and which has the translation; None if none does. An exact title stops the search at once."""
    best = None
    for path in list(dict.fromkeys(paths))[:limit]:
        code, page = get(url(path))
        if code != 200:
            continue
        t, a = page_info(page)
        r = title_rank(t, title, artist)
        if r is None or not same_artist(a, artist) or not has_tr(page):
            continue
        if best is None or r < best[0]:
            best = (r, path)
        if r == 0:
            break
    return best[1] if best else None


# --- Songlations (songlations.com): Spanish songs -> English. Path '2012/01/28/rayando-el-sol-by-mana' ---
# Addresses come in several forms (title_artist, artist_title, title-by-artist), so candidates are taken from the
# site map by the title's words and then the title and artist are read on the page itself.

SL_HOST = 'https://songlations.com/'
_sl_map = None


def songlations_map():
    """All song pages on Songlations: ['2012/01/28/rayando-el-sol-by-mana', ...] (one request, kept while the script runs)."""
    global _sl_map
    if _sl_map is None:
        code, xml = get(SL_HOST + 'sitemap.xml')
        if code != 200:
            raise SearchUnreadable(f'the Songlations site map could not be read (code {code})')
        _sl_map = re.findall(r'<loc>https?://songlations\.com/(\d{4}/\d{2}/\d{2}/[a-z0-9_\-]+)/?</loc>', xml)
    return _sl_map


def title_songlations(html):
    """(title, artist) on a Songlations page: '“Rayando el Sol” (Lining the Sun) by Maná, English translation' ->
    ('Rayando el Sol', 'Maná')."""
    t = _page_title(html, [r'<title[^>]*>(.*?)</title>'])
    m = re.match(r'[“"](.+?)[”"].*?\bby\s+(.+?)(?:,\s*English|\s+[–-]\s+Songlations|$)', t)
    return (m.group(1).strip(), m.group(2).strip()) if m else ('', '')


def has_songlations_lyrics(html):
    """The page has the lyrics: italic (Spanish) paragraphs, each followed by a plain (English) one."""
    body = html[html.find('entry-content'):]
    return len(re.findall(r'<p[^>]*>\s*<(?:i|em)>', body)) >= 2


def find_songlations(title, artist):
    """Path on songlations.com (Spanish original + English translation) or None."""
    words = _slug(strip_parens(title)).split('-')
    if not words or not words[0]:
        return None
    pat = re.compile(r'(^|[/_\-])' + r'[\-_]'.join(map(re.escape, words)) + r'($|[_\-])')
    paths = [p for p in songlations_map() if pat.search(p.rsplit('/', 1)[1])]
    return _best_page(paths, lambda p: SL_HOST + p + '/', title_songlations, has_songlations_lyrics, title, artist)


# --- Color Coded Lyrics (colorcodedlyrics.com): Korean and Japanese songs -> English. Path '2019/11/02/iu-love-poem' ---
# The page has columns: romanization, the original script, translation. Newer posts often have no translation column:
# those are skipped.

CC_HOST = 'https://colorcodedlyrics.com/'
_cc_map = None


def colorcoded_map():
    """All song pages on Color Coded Lyrics (about 30 site map files, read once while the script runs, ~40 seconds)."""
    global _cc_map
    if _cc_map is None:
        code, idx = get(CC_HOST + 'sitemap_index.xml')
        if code != 200:
            raise SearchUnreadable(f'the Color Coded Lyrics site map could not be read (code {code})')
        paths = []
        for sm in re.findall(r'<loc>(https://colorcodedlyrics\.com/post-sitemap\d*\.xml)</loc>', idx):
            code, xml = get(sm)
            if code != 200:
                raise SearchUnreadable(f'{sm} could not be read (code {code})')
            paths += re.findall(r'<loc>https://colorcodedlyrics\.com/(\d{4}/\d{2}/\d{2}/[a-z0-9\-]+)/?</loc>', xml)
        _cc_map = paths
    return _cc_map


def title_colorcoded(html):
    """(title, artist) on a Color Coded Lyrics page: 'IU (아이유) – Love poem Lyrics ” Color Coded Lyrics' -> ('Love poem', 'IU').
    Brackets with Korean or Japanese script are dropped; brackets in Latin letters ((Feat. IU)) stay."""
    t = _page_title(html, [r'<title[^>]*>(.*?)</title>'])
    t = re.sub(r'\s*”\s*Color Coded Lyrics\s*$', '', t)
    t = re.sub(r'\s+Lyrics\s*$', '', t)
    t = re.sub(r'\s*\([^)]*[^\x00-\u024f][^)]*\)', '', t)   # (아이유), (사람 Pt.2), (夜に駆ける)
    parts = re.split(r'\s+[–-]\s+', t, maxsplit=1)
    return (parts[1].strip(), parts[0].strip()) if len(parts) == 2 else ('', '')


CC_ORIG = r'(?:korean|hangul|kanji|japanese|original|chinese|hanzi)'
CC_TR = r'(?:translation|english)'


def has_colorcoded_translation(html):
    """The page has a column of the original script and an English translation column."""
    heads = [_html.unescape(re.sub(r'<[^>]+>', '', h)).strip().lower()
             for h in re.findall(r'<th[^>]*>(.*?)</th>', html, re.S)
             + re.findall(r'<p[^>]*>\s*<strong>(?:<span[^>]*>)?([^<]{3,30})(?:</span>)?</strong>\s*</p>', html, re.S)]
    return any(re.fullmatch(CC_ORIG, h) for h in heads) and any(re.fullmatch(CC_TR, h) for h in heads)


def find_colorcoded(title, artist):
    """Path on colorcodedlyrics.com (Korean or Japanese original + English translation) or None."""
    a, t = _slug(main_artist(artist)), _slug(strip_parens(title))
    if not a or not t:
        return None
    # the address starts with the artist (often followed by the name in Korean letters) and has the title after it
    pat = re.compile('^' + re.escape(a) + r'(-[a-z0-9]+)*?-' + re.escape(t) + r'(-|$)')
    # the shortest addresses first: 'bts-bangtansonyeondan-spring-day-bomnal' before '...-spring-day-japanese-version'
    paths = sorted((p for p in colorcoded_map() if pat.search(p.rsplit('/', 1)[1])), key=lambda p: len(p.rsplit('/', 1)[1]))
    return _best_page(paths, lambda p: CC_HOST + p + '/', title_colorcoded, has_colorcoded_translation, title, artist)


# --- La Coccinelle (lacoccinelle.net): English songs -> French. Path '1431052-rosa-linn-snap' ---
# Every line: <strong>original</strong><br/><em>French translation</em>. Found with the site's own search form.

LC_HOST = 'https://www.lacoccinelle.net/'


def title_lacoccinelle(html):
    """(title, artist) on a La Coccinelle page: 'Paroles et traduction Rosa Linn : SNAP - paroles de chanson' -> ('SNAP', 'Rosa Linn')."""
    t = _page_title(html, [r'<title[^>]*>(.*?)</title>'])
    m = re.match(r'Paroles(?: et traduction)?\s+(.+?)\s+:\s+(.+?)\s+-\s+paroles', t, re.I)
    return (m.group(2).strip(), m.group(1).strip()) if m else ('', '')


def has_lacoccinelle_translation(html):
    return len(re.findall(r'</strong>\s*<br\s*/?>\s*<em>', html)) >= 4


def find_lacoccinelle(title, artist):
    """Path on lacoccinelle.net (English original + French translation) or None."""
    a, t = _slug(main_artist(artist)), _slug(strip_parens(title))
    if not a or not t:
        return None
    code, html = get(LC_HOST + 's.html', data={'q': f'{main_artist(artist)} {strip_parens(title)}'})
    if code != 200:
        return None
    a2 = a[4:] if a.startswith('the-') else a
    seen = []
    for path in re.findall(r'href="/(\d+-[a-z0-9\-]+)\.html"', html):
        slug = path.split('-', 1)[1]
        if path in seen or not (slug.startswith(a + '-') or slug.startswith(a2 + '-')) or t not in slug:
            continue
        seen.append(path)
    return _best_page(seen, lambda p: LC_HOST + p + '.html', title_lacoccinelle, has_lacoccinelle_translation, title, artist)


# --- Lyrical Brazil (lyricalbrazil.com): Brazilian songs -> English. Path '2023/10/24/haiti' ---
# Only the posts where every line is “Portuguese // English” (about 57 of 189, mostly 2014 and later). Older posts keep
# the English text and the Portuguese one in separate blocks with different line breaks: they cannot be paired.

LB_HOST = 'https://lyricalbrazil.com/'
_lb_map = None


def lyricalbrazil_map():
    """All posts of Lyrical Brazil: ['2023/10/24/haiti', ...] (one request, kept while the script runs)."""
    global _lb_map
    if _lb_map is None:
        code, xml = get(LB_HOST + 'sitemap.xml')
        if code != 200:
            raise SearchUnreadable(f'the Lyrical Brazil site map could not be read (code {code})')
        _lb_map = re.findall(r'<loc>https?://lyricalbrazil\.com/(\d{4}/\d{2}/\d{2}/[a-z0-9\-]+)/?</loc>', xml)
    return _lb_map


def _lb_body(html):
    """The post text of a Lyrical Brazil page, up to the commentary that follows the lyrics."""
    body = html[html.find('entry-content'):]
    end = re.search(r'<p[^>]*>\s*[—–-](?:\s|&nbsp;)*(?:Commentary|Interpretation)|id="jp-post-flair"', body, re.I)
    return body[:end.start()] if end else body


def title_lyricalbrazil(html):
    """(title, names) on a Lyrical Brazil page. The title is the post title: 'Haiti – Lyrical Brazil' -> 'Haiti'. names is the
    first paragraph ('Lyrics from “Haiti” by Caetano Veloso and Gilberto Gil (1993)') plus the post's categories: the blog
    names the songwriters and often the singer of the recording, so the song's artist must stand among them."""
    t = _page_title(html, [r'<title[^>]*>(.*?)</title>'])
    t = re.sub(r'\s+[–-]\s+Lyrical Brazil\s*$', '', t).strip(' “”"')
    first = _page_title(html[html.find('entry-content'):], [r'<p[^>]*>(.*?)</p>'])
    cats = [_html.unescape(c) for c in re.findall(r'rel="category tag">([^<]+)<', html)]
    return t, ' , '.join([first] + cats)


def has_lyricalbrazil_lines(html):
    """The post is of the line-by-line kind: at least 4 lines “Portuguese // English”."""
    text = _html.unescape(re.sub(r'<[^>]+>', '\n', re.sub(r'https?://\S+', '', _lb_body(html))))
    return len(re.findall(r'\S[ \t]*//[ \t]*\S', text)) >= 4


def find_lyricalbrazil(title, artist):
    """Path on lyricalbrazil.com (Brazilian original + English translation, line by line) or None."""
    words = _slug(strip_parens(title)).split('-')
    if not words or not words[0]:
        return None
    pat = re.compile(r'(^|-)' + '-'.join(map(re.escape, words)) + r'($|-)')
    paths = [p for p in lyricalbrazil_map() if pat.search(p.rsplit('/', 1)[1])]
    return _best_page(paths, lambda p: LB_HOST + p + '/', title_lyricalbrazil, has_lyricalbrazil_lines, title, artist)


# --- “Fabrizio De André in English” (deandretranslated.blogspot.com): his Italian songs -> English. Path '2014/11/le-nuvole-nuvole-clouds' ---
# One artist only. A table: the Italian text in the left cell, the English one in the right cell. Only the pages where
# both cells have the same verses with the same number of lines are taken (about 120 of 140 songs).

DA_HOST = 'https://deandretranslated.blogspot.com/'
DA_ARTIST = 'Fabrizio De André'
_da_list = None


def _da_title(raw):
    """The Italian song title from a post title of the blog:
    'Anime salve:&nbsp;&nbsp;&nbsp;&nbsp;Princesa - Princess' -> 'Princesa',
    'Anime salve&nbsp;&nbsp;&nbsp;&nbsp;Le acciughe fanno il pallone&nbsp;&nbsp;&nbsp;&nbsp;The Anchovies Make a Ball' -> 'Le acciughe fanno il pallone'."""
    t = _html.unescape(re.sub(r'<[^>]+>', ' ', raw)).replace('Fabrizio De André in English:', '', 1)
    parts = [x.strip(' :') for x in re.split(r'(?:[ \t]*\xa0){2,}[ \t]*', t) if x.strip(' :\xa0')]
    if len(parts) < 2:
        return ''   # a page of the blog that is not a song (“Search by album”, “About me”)
    return re.split(r'\s+[-–]\s+', parts[1])[0].strip()


def deandre_list():
    """Every post of the blog: [(path, Italian song title)] (one request, kept while the script runs)."""
    global _da_list
    if _da_list is None:
        code, body = get(DA_HOST + 'feeds/posts/summary?alt=json&max-results=500')
        try:
            entries = json.loads(body)['feed']['entry'] if code == 200 else None
        except (ValueError, KeyError):
            entries = None
        if entries is None:
            raise SearchUnreadable(f'the list of posts of “Fabrizio De André in English” could not be read (code {code})')
        out = []
        for e in entries:
            link = next((l['href'] for l in e.get('link', []) if l.get('rel') == 'alternate'), '')
            m = re.search(r'blogspot\.com/(\d{4}/\d{2}/[a-z0-9\-]+)\.html', link)
            t = _da_title(e.get('title', {}).get('$t', ''))
            if m and t:
                out.append((m.group(1), t))
        _da_list = out
    return _da_list


def title_deandre(html):
    """(title, artist) on a page of the blog; the artist is always Fabrizio De André."""
    m = re.search(r'<title[^>]*>(.*?)</title>', html, re.S | re.I)
    return (_da_title(m.group(1)) if m else ''), DA_ARTIST


def _da_verses(cell):
    """The verses of one table cell as lists of lines: the text of the cell's first <span>, lines split by <br>."""
    m = re.search(r'<span\b[^>]*>(.*?)</span>', cell, re.S)
    t = re.sub(r'\s+', ' ', m.group(1) if m else cell)   # line ends of the page source are not line ends of the song
    t = _html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', t)))
    return [[l for l in v.split('\n') if l.strip()] for v in re.split(r'\n\s*\n', t) if v.strip()]


def has_deandre_columns(html):
    """The page has the Italian and the English text in two cells that match verse by verse, line by line."""
    body = html[html.find('post-body entry-content'):]
    cells = re.findall(r'<td\b[^>]*>(.*?)</td>', body, re.S)
    if len(cells) < 2:
        return False
    a, b = _da_verses(cells[0]), _da_verses(cells[1])
    return sum(map(len, a)) >= 4 and [len(v) for v in a] == [len(v) for v in b]


def find_deandre(title, artist):
    """Path on deandretranslated.blogspot.com (Italian original + English translation) or None. Only songs of Fabrizio De André."""
    if not same_artist(DA_ARTIST, artist):
        return None
    paths = best_titles(deandre_list(), title, artist)
    return _best_page(paths, lambda p: DA_HOST + p + '.html', title_deandre, has_deandre_columns, title, artist)


# --- Vagalume (vagalume.com.br): English songs -> Portuguese. Path 'the-beatles/let-it-be' ---
# The translation page <path>-traducao.html has every line twice: a block “orig … lineN” and “trad … lineN”.

VG_HOST = 'https://www.vagalume.com.br/'


def title_vagalume(html):
    """(title, artist) on a Vagalume translation page: 'Yesterday (tradução) - The Beatles - VAGALUME' -> ('Yesterday', 'The Beatles')."""
    t = _page_title(html, [r'<title[^>]*>(.*?)</title>'])
    m = re.match(r'(.+?)\s*\(tradução\)\s+-\s+(.+?)\s+-\s+VAGALUME\s*$', t, re.I)
    return (m.group(1).strip(), m.group(2).strip()) if m else ('', '')


def has_vagalume_translation(html):
    return len(re.findall(r'class="orig pair line\d+"', html)) >= 4 and len(re.findall(r'class="trad pair line\d+"', html)) >= 4


def find_vagalume(title, artist):
    """Path on vagalume.com.br (English original + Portuguese translation) or None."""
    a = _slug(main_artist(artist))
    if not a:
        return None
    code, html = get(VG_HOST + a + '/')
    guesses = []
    if code == 200:
        links = re.findall(r'<a href="?/' + re.escape(a) + r'/([a-z0-9\-]+)\.html"?[^>]*>([^<]+)</a>', html)
        guesses += best_titles([(s, _html.unescape(t)) for s, t in links if not s.endswith('-traducao')], title, artist)
    guesses.append(_slug(strip_parens(title)))
    paths = [a + '/' + g for g in dict.fromkeys(guesses) if g]
    return _best_page(paths, lambda p: VG_HOST + p + '-traducao.html', title_vagalume, has_vagalume_translation, title, artist)


# --- lyrsense.com and amalgama-lab.com: English songs -> Russian (the sources of the Russian edition of the shelf) ---

def slug_lyrsense(artist):
    """'The Beach Boys' -> 'beach_boys_the', 'Adele' -> 'adele'. If nothing is found, open lyrsense.com and find the artist's address by hand."""
    a = norm(main_artist(artist))
    if a.startswith('the '):
        a = a[4:] + ' the'
    return re.sub(r'[^a-z0-9]+', '_', a.replace('-', '')).strip('_')


def find_lyrsense(title, artist):
    """Path 'artist_slug/song_slug' on lyrsense.com (original + Russian translation) or None."""
    slug = slug_lyrsense(artist)
    if not slug:
        return None
    code, html = get('https://lyrsense.com/' + slug)
    if code != 200:
        return None
    links = re.findall(r'href="/' + re.escape(slug) + r'/([a-z0-9_]+)"[^>]*>([^<]+)<', html)
    for href in dict.fromkeys(best_titles(links, title, artist)):
        path = slug + '/' + href
        code, page = get('https://lyrsense.com/' + path)
        if code == 200 and 'songTextLine__translation' in page:
            return path
    return None


def slug_amalgama(s):
    a = norm(s)
    if a.startswith('the '):
        a = a[4:]
    return re.sub(r'[^a-z0-9]+', '_', a).strip('_')


def find_amalgama(title, artist):
    """Path 'w/wanted/could_this_be_love' on amalgama-lab.com (original + Russian translation) or None."""
    a = slug_amalgama(main_artist(artist))
    if not a:
        return None
    base = f'https://www.amalgama-lab.com/songs/{a[0]}/{a}/'
    code, html = get(base, enc='cp1251')
    guesses = []
    if code == 200:
        guesses += best_titles(re.findall(r'<a href="([a-z0-9_]+)\.html"[^>]*>([^<]+)</a>', html), title, artist)
    guesses.append(slug_amalgama(strip_parens(title)))
    for g in dict.fromkeys(guesses):
        code, page = get(base + g + '.html', enc='cp1251')
        if code == 200 and 'string_container' in page and 'class="translate"' in page:
            return f'{a[0]}/{a}/{g}'
    return None


def title_lyrsense(html):
    """Song title on a lyrsense page: 'Despacito (Remix)'."""
    return _page_title(html, [r'<span class="songFlexTitle">(.*?)</span>', r'<h2 id="fr_title">(.*?)</h2>',
                              r'<title>(.*?)\s+—\s+перевод'])


def title_amalgama(html):
    """Song title on an amalgama page: 'Could This Be Love'."""
    return _page_title(html, [r'<h2[^>]*class="original"[^>]*>(.*?)<span', r'перевод песни (.*?), текст песни',
                              r'Перевод текста песни (.*?) исполнителя'])


# --- every source with a translation, as songs.js keys ---
# key: (site name, page address, encoding, "page has the translation", "title (and artist) on the page")
PAGES = {
    'sl': ('songlations', lambda p: SL_HOST + p + '/', 'utf-8', has_songlations_lyrics, title_songlations),
    'cc': ('colorcodedlyrics', lambda p: CC_HOST + p + '/', 'utf-8', has_colorcoded_translation, title_colorcoded),
    'lc': ('lacoccinelle', lambda p: LC_HOST + p + '.html', 'utf-8', has_lacoccinelle_translation, title_lacoccinelle),
    'lb': ('lyricalbrazil', lambda p: LB_HOST + p + '/', 'utf-8', has_lyricalbrazil_lines, title_lyricalbrazil),
    'da': ('deandretranslated', lambda p: DA_HOST + p + '.html', 'utf-8', has_deandre_columns, title_deandre),
    'vg': ('vagalume', lambda p: VG_HOST + p + '-traducao.html', 'utf-8', has_vagalume_translation, title_vagalume),
    'ly': ('lyrsense', lambda p: 'https://lyrsense.com/' + p, 'utf-8', lambda h: 'songTextLine__translation' in h, title_lyrsense),
    'am': ('amalgama', lambda p: f'https://www.amalgama-lab.com/songs/{p}.html', 'cp1251',
           lambda h: 'string_container' in h and 'class="translate"' in h, title_amalgama),
}


def check_lyrics_page(kind, path, title, artist):
    """Check a lyrics page of one of PAGES online.
    Returns ('ok', '') / ('bad', error text) / ('warn', warning text)."""
    name, url, enc, has_tr, page_title = PAGES[kind]
    code, html = get(url(path), enc=enc)
    if code == 0:
        return 'bad', f'{name} {path} NOT CHECKED, network error - this does not mean the page is missing'
    if code in (403, 503) or (code == 200 and not has_tr(html) and BLOCKED.search(html)):
        return 'warn', f'{name} {path}: the site did not let us check (code {code}, robot protection) - open the page in a browser'
    if code != 200:
        return 'bad', f'{name} {path} not found (code {code})'
    if not has_tr(html):
        return 'bad', f'{name} {path}: the page has no translation'
    found = page_title(html)
    found, found_artist = found if isinstance(found, tuple) else (found, '')
    if not found:
        return 'warn', f'{name} {path}: could not read the song title on the page - check it by eye'
    if title_rank(found, title, artist) is None:
        return 'warn', f'{name} {path} is “{found}”, not “{title}” (remix, live or another song) - find the page of the original'
    if found_artist and not same_artist(found_artist, artist):
        return 'warn', f'{name} {path} is by “{found_artist}”, not “{artist}” - check that it is the same song'
    return 'ok', ''


# --- LRCLIB (lrclib.net): original lyrics only, any language ---

def find_lrclib(title, artist):
    """Song id on LRCLIB (original only, no translation) or None. The title AND the artist must match."""
    q = urllib.parse.urlencode({'track_name': strip_parens(title), 'artist_name': main_artist(artist)})
    code, body = get('https://lrclib.net/api/search?' + q)
    if code != 200:
        return None
    a_n = norm(main_artist(artist))
    best = None   # (how close the title is, -lyrics length, record): an exact title matters more than length
    for r in json.loads(body or '[]'):
        if r.get('instrumental') or not (r.get('plainLyrics') or '').strip():
            continue
        rank = title_rank(r.get('trackName', ''), title, artist)
        if rank is None:
            continue
        ra = norm(r.get('artistName', ''))
        if not ra or not (has_phrase(a_n, ra) or has_phrase(ra, a_n)):
            continue
        key = (rank, -len(r['plainLyrics']))
        if best is None or key < best[0]:
            best = (key, r)
    return best[1]['id'] if best else None


LANGS = {'es': 'Spanish', 'ko': 'Korean', 'ja': 'Japanese', 'pt': 'Portuguese', 'it': 'Italian', 'en': 'English'}
EN_TO = ('fr', 'pt', 'ru')   # the translations an English song can get


def find_lyrics(title, artist, lang, to=None):
    """lang: the language the song is SUNG in ('es', 'ko', 'ja', 'pt', 'it', 'en', 'de', 'fr', ...).
    to: only for English songs, the language the learner studies: 'fr', 'pt' or 'ru'.
    Order: Spanish -> Songlations; Korean, Japanese -> Color Coded Lyrics; Portuguese -> Lyrical Brazil; Italian ->
    “Fabrizio De André in English” (his songs only); English -> La Coccinelle (to='fr'), Vagalume (to='pt')
    or lyrsense, amalgama (to='ru'); then always lrclib (original only, no translation)."""
    finders = {'es': [('sl', find_songlations)], 'ko': [('cc', find_colorcoded)], 'ja': [('cc', find_colorcoded)],
               'pt': [('lb', find_lyricalbrazil)], 'it': [('da', find_deandre)]}.get(lang, [])
    if lang == 'en':
        finders = {'fr': [('lc', find_lacoccinelle)], 'pt': [('vg', find_vagalume)],
                   'ru': [('ly', find_lyrsense), ('am', find_amalgama)]}.get(to or '', [])
    for key, f in finders:
        p = f(title, artist)
        if p:
            return {key: p}
    i = find_lrclib(title, artist)
    return {'lr': i} if i else {}


# ---------------- checking songs.js ----------------

LYR_KEYS = ('sl', 'cc', 'lc', 'lb', 'da', 'vg', 'ly', 'am', 'lr', 'tx')
PATH_RE = {   # the same rules as in server.ps1: a path off the rule is not loaded by the server
    'sl': r'^\d{4}/\d{2}/\d{2}/[a-z0-9_\-]+$',
    'cc': r'^\d{4}/\d{2}/\d{2}/[a-z0-9\-]+$',
    'lc': r'^\d+-[a-z0-9\-]+$',
    'lb': r'^\d{4}/\d{2}/\d{2}/[a-z0-9\-]+$',
    'da': r'^\d{4}/\d{2}/[a-z0-9\-]+$',
    'vg': r'^[a-z0-9\-]+/[a-z0-9\-]+$',
    'ly': r'^[A-Za-z0-9_\-]+/[A-Za-z0-9_\-]+$',
    'am': r'^[a-z0-9]/[a-z0-9_]+/[a-z0-9_]+$',
}


def load_songs(path=None):
    """Read songs.js. By default songs.js in the shelf folder (parent of tools/), wherever it is run from."""
    s = open(path or SONGS, encoding='utf-8-sig').read().strip()
    assert s.startswith('const SECTIONS = ') and s.endswith(';'), 'songs.js must be exactly: const SECTIONS = [...];'
    return json.loads(s[len('const SECTIONS = '):-1])


def save_songs(sections, path=None):
    """The only right way to write songs.js: the whole file at once, one line of JSON.
    First validate(): if there are errors (duplicate, format, samples mixed with the user's songs), nothing is written
    and ValueError is raised with the list of errors."""
    path = path or SONGS
    errs, _warns = validate(sections)
    if errs:
        raise ValueError('songs.js NOT written, errors: %d\n' % len(errs) + '\n'.join('  ' + e for e in errs))
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('const SECTIONS = ' + json.dumps(sections, ensure_ascii=False) + ';\n')
    load_songs(tmp)  # read back: if broken, it fails here and the old file is intact
    for n in range(5):   # Windows: while server.ps1 reads songs.js, the swap may fail
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if n == 4:
                raise
            time.sleep(0.2)


def dup_key(t, a):
    """Key for finding duplicates: norm(), and for the artist feat./featuring = ft and no 'the ' at the start."""
    a = re.sub(r'(^| )(featuring|feat)( |$)', r'\1ft\3', norm(a))
    if a.startswith('the '):
        a = a[4:]
    return norm(t), a


def find_dup(S, t, a):
    """Is there already a song with the same title and artist (in any tab): (tab id, index in the tab, song) or None."""
    k = dup_key(t, a)
    for sec in S:
        if not isinstance(sec, dict) or not isinstance(sec.get('songs'), list):
            continue
        for i, s in enumerate(sec['songs']):
            if isinstance(s, dict) and isinstance(s.get('t'), str) and isinstance(s.get('a'), str) and dup_key(s['t'], s['a']) == k:
                return sec.get('id'), i, s
    return None


def _tx_ok(tx):
    """tx as index.html expects it: [[line, translation], null, ...]; null = an empty line between verses."""
    return isinstance(tx, list) and bool(tx) and all(
        x is None or (isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)) for x in tx)


def validate(S):
    """Check the list of tabs offline. Returns (errors, warnings) - two lists of strings."""
    errs, warn = [], []
    if not isinstance(S, list):
        return ['SECTIONS must be a list of tabs'], []
    ids, seen_song, seen_yt = set(), {}, {}
    n_demo = n_user = n_tx = 0
    for sec in S:
        if not isinstance(sec, dict):
            errs.append(f'a tab is not an object: {sec}')
            continue
        extra_sec = set(sec) - {'id', 'name', 'songs', 'nolyr'}
        if extra_sec:
            errs.append(f'tab {sec.get("id")}: extra fields {extra_sec}')
        if 'nolyr' in sec and sec['nolyr'] is not True:
            errs.append(f'tab {sec.get("id")}: nolyr can only be true')
        for k in ('id', 'name', 'songs'):
            if k not in sec:
                errs.append(f'tab without the field {k}: {sec.get("id", sec.get("name"))}')
        sid = sec.get('id')
        if not isinstance(sid, str) or not re.fullmatch(r'[a-z0-9_-]+', sid):
            errs.append(f'tab id: Latin letters, digits, - and _ only: {sid}')
        if sid in ids:
            errs.append(f'tab id {sid} used twice')
        if isinstance(sid, (str, int)):
            ids.add(sid)
        songs = sec.get('songs', [])
        if not isinstance(songs, list):
            errs.append(f'tab {sid}: songs must be a list')
            continue
        if not songs and 'songs' in sec:
            warn.append(f'tab {sid} ({sec.get("name")}) is empty')
        for s in songs:
            if not isinstance(s, dict):
                errs.append(f'[{sid}] a song is not an object: {s}')
                continue
            where = f'[{sid}] {s.get("t")} - {s.get("a")}'
            if not isinstance(s.get('t'), str) or not isinstance(s.get('a'), str) or not s['t'].strip() or not s['a'].strip():
                errs.append(f'{where}: t and a are required (strings)')
                continue
            if s['t'] != s['t'].strip() or s['a'] != s['a'].strip():
                errs.append(f'{where}: spaces at the edges')
            if re.search(r'\b(feat|featuring)\b', s['a'], re.I):
                warn.append(f'{where}: write guests with “ft.”, not feat/featuring (PLAN, section 3)')
            k = dup_key(s['t'], s['a'])
            if k in seen_song:
                errs.append(f'{where}: DUPLICATE (already in {seen_song[k]})')
            seen_song[k] = sid
            if 'yt' in s:
                if not isinstance(s['yt'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}', s['yt']):
                    errs.append(f'{where}: yt must be an 11-character id, not a link')
                elif s['yt'] in seen_yt:
                    warn.append(f'{where}: the same video as {seen_yt[s["yt"]]} - almost always a mistake')
                if isinstance(s['yt'], str):
                    seen_yt[s['yt']] = where
            else:
                warn.append(f'{where}: no video (there will be a “Find on YouTube” button)')
            src = [x for x in LYR_KEYS if x in s]
            if len(src) > 1:
                errs.append(f'{where}: more than one lyrics source {src}')
            for x in src:
                if x == 'lr' and not (isinstance(s[x], int) and not isinstance(s[x], bool) and s[x] > 0):
                    errs.append(f'{where}: {x} must be a number')
                if x in PATH_RE and not (isinstance(s[x], str) and re.fullmatch(PATH_RE[x], s[x])):
                    errs.append(f'{where}: {x}="{s[x]}" has the wrong form, the server will not load it')
            if 'tx' in s:
                n_tx += 1
                if not _tx_ok(s['tx']):
                    errs.append(f'{where}: tx must be [["line","translation"], null, ...] - pairs of lines or null')
                elif len(s['tx']) > 40:
                    warn.append(f'{where}: tx is {len(s["tx"])} lines long (more than 40) - is it really a chant / a text from the user?')
            if 'demo' in s and s['demo'] is not True:
                errs.append(f'{where}: demo can only be true')
            if s.get('demo') is True:
                n_demo += 1
            else:
                n_user += 1
            extra = set(s) - {'t', 'a', 'yt', 'demo', *LYR_KEYS}
            if extra:
                errs.append(f'{where}: extra fields {extra}')
    if n_demo and n_user:
        errs.append(f'sample songs (demo: {n_demo}) are next to the user\'s songs ({n_user}): '
                    f'delete the samples in the same save as the first batch (PLAN, section 4.5)')
    elif n_demo:
        warn.append(f'sample songs (demo): {n_demo}. Delete them when you add the user\'s first songs (PLAN, section 4.5)')
    if n_tx:
        warn.append(f'songs with lyrics in the file (tx): {n_tx}. Make sure each one was sent by the user or is in the public domain '
                    f'(traditional chants); lyrics from websites and under copyright may not go into tx')
    return errs, warn


def _only_keys(only):
    """['Hello | Adele', ...] -> a set of dup_key keys."""
    out = set()
    for x in only or []:
        t, _, a = x.partition('|')
        out.add(dup_key(t.strip(), a.strip()))
    return out


def check(path=None, online=False, only=None):
    """Check songs.js. Offline - validate(). With online=True also online: every yt (yt_check), every lyrics page with
    a translation (sl, cc, lc, lb, da, vg, ly, am: the page exists, has the translation, the title and artist are this song's, not a
    remix) and every lrclib id (title and artist match). only=['title | artist', ...] - check only these songs online.
    Online errors are printed at once, so the report is not lost if we must stop (RateLimited)."""
    S = load_songs(path)
    errs, warn = validate(S)
    n = sum(len(x['songs']) for x in S if isinstance(x, dict) and isinstance(x.get('songs'), list)) if isinstance(S, list) else 0
    print(f'Tabs: {len(S)}, songs: {n}')
    for w in warn:
        print('WARNING', w)
    for e in errs:
        print('ERROR  ', e)
    n_err = len(errs)
    if online:
        keys = _only_keys(only)
        found = set()

        def bad(msg):
            nonlocal n_err
            n_err += 1
            print('ERROR  ', msg, flush=True)

        for sec in S:
            if not isinstance(sec, dict) or not isinstance(sec.get('songs'), list):
                continue   # already in the errors above
            for s in sec['songs']:
                if not (isinstance(s, dict) and isinstance(s.get('t'), str) and isinstance(s.get('a'), str)):
                    continue
                k = dup_key(s['t'], s['a'])
                if keys and k not in keys:
                    continue
                found.add(k)
                where = f'[{sec.get("id")}] {s["t"]} - {s["a"]}'
                if s.get('yt'):
                    try:
                        ok, info, ch = yt_check(s['yt'])
                    except SearchUnreadable as e:
                        bad(f'{where}: video {s["yt"]} NOT CHECKED, network error ({e}) - this does not mean the video is broken')
                    else:
                        if not ok:
                            bad(f'{where}: video {s["yt"]} does not play: {info}')
                        elif not has_phrase(norm(strip_parens(s['t'])), norm(info)):
                            print('WARNING', f'{where}: the video title has no song title in it: “{info}” ({ch}) - check by eye', flush=True)
                for kind in PAGES:
                    if isinstance(s.get(kind), str) and re.match(PATH_RE[kind], s[kind]):   # a bad path is already in the errors
                        res, msg = check_lyrics_page(kind, s[kind], s['t'], s['a'])
                        if res == 'bad':
                            bad(f'{where}: {msg}')
                        elif res == 'warn':
                            print('WARNING', f'{where}: {msg}', flush=True)
                if s.get('lr'):
                    code, body = get(f'https://lrclib.net/api/get/{s["lr"]}')
                    if code == 0:
                        bad(f'{where}: lrclib {s["lr"]} NOT CHECKED, network error')
                    elif code != 200:
                        bad(f'{where}: lrclib {s["lr"]} not found (code {code})')
                    else:
                        r = json.loads(body or '{}')
                        a_n, ra = norm(main_artist(s['a'])), norm(r.get('artistName') or '')
                        if not same_title(r.get('trackName') or '', s['t']) or not ra or not (has_phrase(a_n, ra) or has_phrase(ra, a_n)):
                            print('WARNING', f'{where}: lrclib {s["lr"]} is “{r.get("trackName")}” - {r.get("artistName")}', flush=True)
        for k in keys - found:
            bad(f'--only: there is no song “{k[0]} | {k[1]}” in songs.js')
    print('RESULT:', 'no errors' if not n_err else f'{n_err} errors - fix them and run again')
    return not n_err


USAGE = {
    'yt': 'yt "Title" "Artist" [extra words] [--long]',
    'ytcheck': 'ytcheck VIDEO_ID',
    'lyrics': 'lyrics "Title" "Artist" LANGUAGE_SUNG [fr|pt|ru for English songs]   (es, ko, ja, pt, it, en, de, fr...)',
}


if __name__ == '__main__':
    a = sys.argv[1:]
    need = {'yt': 2, 'ytcheck': 1, 'lyrics': 3}
    if a[:1] and a[0] in need and len([x for x in a[1:] if not x.startswith('--')]) < need[a[0]]:
        print('Usage: python -X utf8 tools/music_tools.py ' + USAGE[a[0]])
        sys.exit(1)
    try:
        if a[:1] == ['yt']:
            rest = [x for x in a[3:] if x != '--long']
            r = yt_pick(a[1], a[2], ' '.join(rest), max_minutes=90 if '--long' in a else 15)
            print(json.dumps(r, ensure_ascii=False, indent=1) if r else 'No fitting working video')
        elif a[:1] == ['ytcheck']:
            print(yt_check(a[1]))
        elif a[:1] == ['lyrics']:
            lang, to = a[3].lower(), (a[4].lower() if len(a) > 4 else None)
            if lang == 'en' and to not in EN_TO:
                print('For an English song say which translation you need: ... en fr,  ... en pt  or  ... en ru. Without it only lrclib is searched.')
            print(find_lyrics(a[1], a[2], lang, to) or 'No lyrics found')
        elif a[:1] == ['check']:
            only = [a[i + 1] for i, x in enumerate(a[:-1]) if x == '--only']
            if '--only' in a and '--online' not in a:
                print('--only works only together with --online')
                sys.exit(1)
            sys.exit(0 if check(online='--online' in a, only=only) else 1)
        else:
            print(__doc__)
    except SearchUnreadable as e:
        print('NETWORK ERROR:', e, '- this does not mean there is nothing. Retry later.')
        sys.exit(3)
    except RateLimited as e:
        print('YouTube or a site asks us to stop (too many requests). Wait 30-60 minutes and run again. Do not work around it.')
        sys.exit(2)
