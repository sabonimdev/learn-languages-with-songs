# -*- coding: utf-8 -*-
r"""
Инструменты для наполнения songs.js: поиск видео на YouTube, поиск текстов, проверка списка.
Только стандартная библиотека Python 3.9+, ничего ставить не нужно.

Запуск ТОЛЬКО из папки сайта (там, где songs.js): cd "C:\music" (если python открывает Магазин - пиши py -3 вместо python):
  python -X utf8 tools/music_tools.py yt "Take On Me" "a-ha"          найти и проверить видео
  python -X utf8 tools/music_tools.py yt "Air" "Bach" --long           то же для длинных треков (классика, медитации: до 90 мин)
  python -X utf8 tools/music_tools.py ytcheck QcIy9NiNbmo              проверить одно видео
  python -X utf8 tools/music_tools.py lyrics "Take On Me" "a-ha"       найти текст (lyrsense, amalgama, lrclib)
  python -X utf8 tools/music_tools.py lyrics "Кукушка" "Кино" --ru     явно сказать, что песня русская (--en: иностранная)
  python -X utf8 tools/music_tools.py ss "Не надо"                     все записи песни на песни-ссср.рф: номер | исполнители
  python -X utf8 tools/music_tools.py check                            проверить songs.js без интернета
  python -X utf8 tools/music_tools.py check --online                   то же + в интернете: видео (yt), страницы lyrsense (ly) и amalgama (am), id lrclib (lr), номер песни-ссср (ss)
  python -X utf8 tools/music_tools.py check --online --only "Hello | Adele" --only "Кукушка | Кино"
                                                                       в интернете проверить только эти песни ("название | исполнитель")

Из своего скрипта:
  import sys; sys.path.insert(0, 'tools'); import music_tools as mt
  mt.yt_pick('Take On Me', 'a-ha', max_minutes=15)  ->  {'yt': 'djV11Xbc914', 'title': ..., 'channel': ..., 'views': ..., 'why': ...} или None
  mt.find_lyrics('Take On Me', 'a-ha', russian=False)  ->  {'ly': 'aha/take_on_me'} / {'am': ...} / {'lr': 123} / {'ss': 476} / {}

Правила, которые здесь зашиты, взяты из ошибок прошлого сайта; не ослабляй их без причины.
"""
import json, re, sys, time, unicodedata, urllib.request, urllib.parse, urllib.error, os

for _st in (sys.stdout, sys.stderr):   # кириллица в консоли Windows и без -X utf8
    try:
        _st.reconfigure(encoding='utf-8')
    except Exception:
        pass

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # папка сайта (родитель tools/)
SONGS = os.path.join(KIT, 'songs.js')

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36'
PAUSE = 1.2          # секунд между запросами к одному сайту; меньше не ставь
_last = {}


class SearchUnreadable(Exception):
    """Страница поиска пришла пустой или не той: это НЕ значит «видео нет». Проверь интернет и повтори позже."""


class RateLimited(Exception):
    """YouTube или сайт попросил остановиться (429 / страница google.com/sorry). Жди 30-60 минут, НЕ обходи."""


def get(url, enc='utf-8', tries=2):
    """Скачать страницу. Возвращает (код, текст). Сам делает паузу между запросами к одному хосту."""
    host = urllib.parse.urlsplit(url).netloc
    wait = PAUSE - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ru,en;q=0.8'})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                _last[host] = time.time()
                if 'google.com/sorry' in r.geturl():
                    raise RateLimited(url)
                raw = r.read()
                if enc is None:   # a-pesni: новые страницы utf-8, старые windows-1251
                    try:
                        return r.status, raw.decode('utf-8')
                    except UnicodeDecodeError:
                        return r.status, raw.decode('cp1251')
                return r.status, raw.decode(enc, 'replace')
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


# ---------------- сравнение названий ----------------

def norm(s):
    """Для сравнения: нижний регистр, ё=е, без знаков препинания и диакритики, & = and."""
    # диакритика убирается (é = e); й при этом становится и — с обеих сторон сравнения одинаково, это нормально
    s = unicodedata.normalize('NFKD', s.lower().replace('ё', 'е'))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.replace('&', ' and ').replace('’', "'").replace("'", '')
    s = re.sub(r'[^\w]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def strip_parens(s):
    return re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', s).strip()


def main_artist(a):
    """'Taylor Swift ft. Kendrick Lamar' -> 'Taylor Swift'."""
    # режем только по гостям: 'Simon & Garfunkel' и 'Earth, Wind & Fire' остаются целыми
    return re.split(r'\s+(?:ft\.?|feat\.?|featuring|vs\.?|при участии)\s+|\s*\(feat', a, flags=re.I)[0].strip()


STOP = {'the', 'and', 'a', 'an', 'of', 'и', 'в', 'feat', 'ft', 'группа', 'band'}


def has_phrase(phrase, text):
    """phrase стоит в text целыми словами (оба уже после norm): 'hello' не находится в 'othello'."""
    return bool(phrase) and re.search(r'(^| )' + re.escape(phrase) + r'( |$)', text) is not None


# слова в скобках, после которых это уже другая запись с другим текстом: «Despacito (Remix)» не равно «Despacito»
VARIANT = re.compile(r'\b(remix\w*|rmx|mix|live|acoustic|unplugged|instrumental|cover|karaoke|reprise|mashup|'
                     r'ремикс\w*|кавер\w*|акустик\w*|минус\w*|концерт\w*|живое)\b')


def title_rank(found, wanted, artist=''):
    """Насколько найденное название подходит к нужному, меньше = лучше:
    0 то же название (а если в artist есть гость, «Taylor Swift ft. Kendrick Lamar», то версия с этим гостем),
    1 отличие только в гостях (feat. + имена из artist) или точное название без нужного гостя,
    2 другая пометка в скобках (Radio Edit, Taylor's Version),
    None не та песня или другая запись (Remix, Live)."""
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
    """[(значение, найденное название)] -> значения подходящих, лучшие (точные) первыми."""
    ranked = [(title_rank(text, title, artist), i, v) for i, (v, text) in enumerate(pairs)]
    return [x[2] for x in sorted(x for x in ranked if x[0] is not None)]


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
    """Результаты поиска YouTube: [{id, title, channel, views, seconds}]."""
    code, html = get('https://www.youtube.com/results?search_query=' + urllib.parse.quote(query) + '&hl=en')
    m = re.search(r'var ytInitialData = (\{.*?\});</script>', html, re.S)
    if not m:
        raise SearchUnreadable(f'страница поиска YouTube не прочиталась (код {code}): нет интернета/YouTube медленный/страница согласия cookies')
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
    """(True, oembed_title, channel) если видео можно встроить И оно играет без входа в аккаунт; иначе (False, причина, '').
    Ошибка сети (нет ответа, 5xx, страница без playabilityStatus, например согласие cookies) -> SearchUnreadable:
    это НЕ значит, что видео не работает."""
    code, body = get('https://www.youtube.com/oembed?url=' + urllib.parse.quote('https://www.youtube.com/watch?v=' + vid) + '&format=json')
    if code == 0 or code >= 500:
        raise SearchUnreadable(f'oEmbed для {vid} не ответил (код {code}): нет интернета или YouTube недоступен')
    if code != 200:
        return False, f'oEmbed {code} (401/403 = владелец запретил встраивание, 404 = видео нет)', ''
    try:
        meta = json.loads(body)
    except ValueError:
        raise SearchUnreadable(f'oEmbed для {vid} ответил не JSON: страница не та (прокси, согласие cookies)')
    code, html = get('https://www.youtube.com/watch?v=' + vid + '&hl=ru')
    m = re.search(r'"playabilityStatus":\{"status":"([A-Z_]+)"', html)
    if not m:
        raise SearchUnreadable(f'страница видео {vid} не прочиталась (код {code}): нет интернета/страница согласия cookies')
    st = m.group(1)
    if st != 'OK':
        return False, f'playabilityStatus {st} (LOGIN_REQUIRED = 18+, в плеере будет «видео недоступно»)', ''
    return True, meta.get('title', ''), meta.get('author_name', '')


BAD = re.compile(r'karaoke|караоке|кавер|\bcover\b|nightcore|\b8d\b|sped ?up|slowed|reverb|\bминус|instrumental|инструментал|'
                 r'reaction|реакция|tutorial|урок|разбор|\bobzor|обзор|full album|альбом целиком|сборник|'
                 r'\b\d+\s*(hours?|час|часа|часов)\b|playlist|плейлист|teaser|тизер|trailer|трейлер|shorts', re.I)
LIVE = re.compile(r'\blive\b|\bconcert|концерт|\bживьем|\bживой звук', re.I)
REMIX = re.compile(r'remix|ремикс|bootleg|rework|\bvip\b', re.I)   # (Radio Edit) и (Album Version) можно
# «mix» обычно сборник («80s Mix»), но у официального канала это сама песня: «Imagine (Ultimate Mix)» на канале John Lennon
MIX = re.compile(r'\bmix\b|\bмикс', re.I)


def yt_pick(title, artist, extra_query='', max_minutes=15):
    """Лучшее рабочее видео для песни или None. Печатает, почему выбрано, чтобы человек/нейросеть могли перепроверить.
    Правила:
      - название песни должно быть в названии ролика (без скобок тоже засчитывается);
      - фамилия/имя основного исполнителя — в названии ролика или в названии канала;
      - караоке, каверы, nightcore, обзоры, сборники, часовые миксы — нет («Mix» можно только у официального канала);
      - нет ни одного официального ролика — второй поиск со словом topic (канал «Исполнитель - Topic»);
      - live и remix — только если они есть в самом названии песни;
      - сначала официальные: канал «<исполнитель> - Topic», VEVO, канал = исполнитель; потом по просмотрам;
      - победитель обязан пройти yt_check (oEmbed 200 + playabilityStatus OK).
    Ошибка сети при поиске или проверке -> SearchUnreadable (не None): None значит только «подходящего рабочего видео нет»."""
    a_main = main_artist(artist)
    a_full = norm(a_main)
    a_words = [w for w in a_full.split() if w not in STOP and len(w) > 2]
    t_n, t_short = norm(title), norm(strip_parens(title))
    cands, seen = [], set()
    # второй запрос со словом topic — только если в первом нет ни одного официального ролика
    for q in (f'{a_main} {title} {extra_query}', f'{a_main} {title} topic'):
        # у классики и медитаций (--long) «своего» канала нет: Topic там любой исполнитель, второй поиск не нужен
        if q.endswith(' topic') and (max_minutes > 15 or any(c[0] == 0 for c in cands)):
            break
        for v in yt_search(q.strip()):
            if v['id'] in seen:
                continue
            seen.add(v['id'])
            vt, ch = norm(v['title']), norm(v['channel'])
            if not (has_phrase(t_short, vt) or has_phrase(t_n, vt)):
                continue
            # исполнитель целиком, либо любое его значимое слово целиком (Taylor Swift -> 'swift')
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
            # канал может быть записан слитно: «johnlennon», «JohnLennonOfficial»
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
                    'why': ('официальный канал' if official == 0 else 'самый популярный подходящий')}
    return None


# ---------------- тексты ----------------

def slug_lyrsense(artist):
    """'The Beach Boys' -> 'beach_boys_the', 'Adele' -> 'adele'. Если не нашлось - открой lyrsense.com и найди адрес исполнителя руками."""
    a = norm(main_artist(artist))
    if a.startswith('the '):
        a = a[4:] + ' the'
    return re.sub(r'[^a-z0-9]+', '_', a.replace('-', '')).strip('_')


def find_lyrsense(title, artist):
    """Путь 'artist_slug/song_slug' на lyrsense.com (оригинал + русский перевод) или None."""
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
    """Путь 'w/wanted/could_this_be_love' на amalgama-lab.com (оригинал + перевод) или None."""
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


def _page_title(html, patterns):
    """Первое непустое совпадение из patterns, без тегов и html-сущностей, или ''."""
    import html as _html
    for p in patterns:
        m = re.search(p, html, re.S | re.I)
        if m:
            t = _html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))
            t = re.sub(r'\s+', ' ', t).strip()
            if t:
                return t
    return ''


def title_lyrsense(html):
    """Название песни на странице lyrsense: 'Despacito (Remix)'."""
    return _page_title(html, [r'<span class="songFlexTitle">(.*?)</span>', r'<h2 id="fr_title">(.*?)</h2>',
                              r'<title>(.*?)\s+—\s+перевод'])


def title_amalgama(html):
    """Название песни на странице amalgama: 'Could This Be Love'."""
    return _page_title(html, [r'<h2[^>]*class="original"[^>]*>(.*?)<span', r'перевод песни (.*?), текст песни',
                              r'Перевод текста песни (.*?) исполнителя'])


# Cloudflare и похожие защиты: страница проверки вместо песни. Не обходим, только сообщаем.
BLOCKED = re.compile(r'Just a moment|cf-challenge|challenge-platform|Attention Required|captcha', re.I)


def check_lyrics_page(kind, path, title, artist):
    """Проверить страницу ly (lyrsense) или am (amalgama) в интернете.
    Возвращает ('ok', '') / ('bad', текст ошибки) / ('warn', текст предупреждения)."""
    if kind == 'ly':
        name, url, enc, has_tr, page_title = ('lyrsense', 'https://lyrsense.com/' + path, 'utf-8',
                                              lambda h: 'songTextLine__translation' in h, title_lyrsense)
    else:
        name, url, enc, has_tr, page_title = ('amalgama', f'https://www.amalgama-lab.com/songs/{path}.html', 'cp1251',
                                              lambda h: 'string_container' in h and 'class="translate"' in h, title_amalgama)
    code, html = get(url, enc=enc)
    if code == 0:
        return 'bad', f'{name} {path} НЕ ПРОВЕРЕН, ошибка сети — это не значит, что страницы нет'
    if code in (403, 503) or (code == 200 and not has_tr(html) and BLOCKED.search(html)):
        return 'warn', f'{name} {path}: сайт не дал проверить (код {code}, защита от роботов) — открой страницу в браузере'
    if code != 200:
        return 'bad', f'{name} {path} не найден (код {code})'
    if not has_tr(html):
        return 'bad', f'{name} {path}: на странице нет перевода'
    found = page_title(html)
    if not found:
        return 'warn', f'{name} {path}: не нашёл на странице название песни — проверь глазами'
    if title_rank(found, title, artist) is None:
        return 'warn', f'{name} {path} это «{found}», а не «{title}» (ремикс, live или другая песня) — найди страницу оригинала'
    return 'ok', ''


def find_lrclib(title, artist):
    """id песни на LRCLIB (только оригинал, без перевода) или None. Название И исполнитель должны совпасть."""
    q = urllib.parse.urlencode({'track_name': strip_parens(title), 'artist_name': main_artist(artist)})
    code, body = get('https://lrclib.net/api/search?' + q)
    if code != 200:
        return None
    a_n = norm(main_artist(artist))
    best = None   # (насколько похоже название, -длина текста, запись): точное название важнее длины текста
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


SS_HOST = 'https://xn----itbjtikddaa.xn--p1ai/'   # песни-ссср.рф («Антология советской песни»)


def ss_versions(title):
    """Все записи песни на песни-ссср.рф: [(songId, название, [исполнители])]. Только кириллические названия."""
    import html as _html
    # «Не надо», "Не надо" и „Не надо“ тоже русские: кавычки в начале не считаются
    first = (title.strip().lstrip('«»"\'„“”‘’ ')[:1] or ' ').upper()
    if not re.match('[А-ЯЁ]', first):
        return []
    out = []
    for ch in dict.fromkeys([first, 'Е' if first == 'Ё' else first]):
        code, s = get(SS_HOST + 'songs.aspx?mode=0&firstCharId=%d' % ord(ch))
        if code != 200:
            continue
        for nid, t in re.findall(r'songs\.aspx\?songNameId=(\d+)"[^>]*>(.*?)</a>', s, re.S):
            t = _html.unescape(re.sub('<[^>]+>', '', t)).strip().rstrip('…').strip()
            if not same_title(t, title):
                continue
            code2, p = get(SS_HOST + 'songs.aspx?songNameId=' + nid)
            ids = []   # ссылка на текст вида lyrics.aspx?songId=476#fio; у каждой записи (АСП №) она одна
            for m in re.finditer(r'lyrics\.aspx\?songId=(\d+)', p):
                if not ids or ids[-1][1] != m.group(1):
                    ids.append((m.start(), m.group(1)))
            for i, (pos, sid) in enumerate(ids):
                block = p[pos:ids[i + 1][0] if i + 1 < len(ids) else len(p)]
                text = _html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', block)))
                perf = [x.strip() for x in re.findall(r'Исполнитель:\s*(.*?)\s*\.(?:\s|$)', text)]
                out.append((int(sid), t, perf))
    return out


def find_ss(title, artist):
    """Номер песни на песни-ссср.рф или None. Нужно совпадение названия И исполнителя (один из исполнителей записи)."""
    def parts(s):
        # 'Крис Кельми и «Рок-Ателье»' -> ['крис кельми', 'рок ателье']; совместные записи сравниваются по участникам.
        # Короткие куски (одно слово короче 6 букв) не считаются: иначе 'Маша' совпала бы с любой Машей
        s = norm(re.sub(r'(^|\s)(ВИА|группа|ансамбль)\s+', ' ', s, flags=re.I))
        ps = {x.strip() for x in re.split(r' и |,', s)} - {s}
        return {s} | {x for x in ps if x and (' ' in x or len(x) >= 6)}
    a_p = parts(strip_parens(main_artist(artist)))
    for sid, _t, perf in ss_versions(title):
        for p in perf:
            if any(has_phrase(a, b) or has_phrase(b, a) for a in a_p for b in parts(p)):
                return sid
    return None


def find_lyrics(title, artist, russian):
    """Порядок: иностранная песня -> lyrsense, amalgama (там есть русский перевод), потом lrclib (только оригинал).
    Русская песня -> lrclib, потом песни-ссср.рф (советские песни 1917-1991).
    Романсы и мультфильмы ищутся вручную на a-pesni.org / detskie-pesni.com (см. ПЛАН.md)."""
    if not russian:
        p = find_lyrsense(title, artist)
        if p:
            return {'ly': p}
        p = find_amalgama(title, artist)
        if p:
            return {'am': p}
    i = find_lrclib(title, artist)
    if i:
        return {'lr': i}
    if russian:
        i = find_ss(title, artist)
        if i:
            return {'ss': i}
    return {}


# ---------------- проверка songs.js ----------------

LYR_KEYS = ('ly', 'am', 'lr', 'ss', 'gn', 'ap', 'dp', 'tx')
PATH_RE = {   # те же правила, что в server.ps1: путь не по правилу сервер не загрузит
    'ly': r'^[A-Za-z0-9_\-]+/[A-Za-z0-9_\-]+$',
    'am': r'^[a-z0-9]/[a-z0-9_]+/[a-z0-9_]+$',
    'gn': r'^[A-Za-z0-9\-]+-lyrics$',
    'dp': r'^[a-z0-9\-]+/[a-z0-9\-]+/\d+-[a-z0-9\-]+\.html$',
    'ap': r'^[a-z0-9\-]+(/[A-Za-z0-9_\-]+)*\.(php|htm)$',
}


def load_songs(path=None):
    """Прочитать songs.js. По умолчанию songs.js в папке сайта (родитель tools/), откуда бы ни запустили."""
    s = open(path or SONGS, encoding='utf-8-sig').read().strip()
    assert s.startswith('const SECTIONS = ') and s.endswith(';'), 'songs.js должен быть ровно: const SECTIONS = [...];'
    return json.loads(s[len('const SECTIONS = '):-1])


def save_songs(sections, path=None):
    """Единственный правильный способ записать songs.js: весь файл целиком, одной строкой JSON.
    Сначала validate(): если есть ошибки (дубль, формат, образцы вместе с песнями пользователя), ничего не пишет
    и падает с ValueError со списком ошибок."""
    path = path or SONGS
    errs, _warns = validate(sections)
    if errs:
        raise ValueError('songs.js НЕ записан, ошибок %d:\n' % len(errs) + '\n'.join('  ' + e for e in errs))
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('const SECTIONS = ' + json.dumps(sections, ensure_ascii=False) + ';\n')
    load_songs(tmp)  # перечитать: если сломано, упадёт здесь, а старый файл цел
    for n in range(5):   # Windows: пока server.ps1 читает songs.js, подмена может не пройти
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if n == 4:
                raise
            time.sleep(0.2)


def dup_key(t, a):
    """Ключ для поиска дублей: norm(), а у исполнителя ещё feat./featuring = ft и без 'the ' в начале."""
    a = re.sub(r'(^| )(featuring|feat)( |$)', r'\1ft\3', norm(a))
    if a.startswith('the '):
        a = a[4:]
    return norm(t), a


def find_dup(S, t, a):
    """Есть ли уже песня с тем же названием и исполнителем (в любой вкладке): (id вкладки, номер в вкладке, песня) или None."""
    k = dup_key(t, a)
    for sec in S:
        if not isinstance(sec, dict) or not isinstance(sec.get('songs'), list):
            continue
        for i, s in enumerate(sec['songs']):
            if isinstance(s, dict) and isinstance(s.get('t'), str) and isinstance(s.get('a'), str) and dup_key(s['t'], s['a']) == k:
                return sec.get('id'), i, s
    return None


def _tx_ok(tx):
    """tx как ждёт index.html: [[строка, перевод], null, ...]; null = пустая строка между куплетами."""
    return isinstance(tx, list) and bool(tx) and all(
        x is None or (isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)) for x in tx)


def validate(S):
    """Проверить список вкладок без интернета. Возвращает (ошибки, предупреждения) — два списка строк."""
    errs, warn = [], []
    if not isinstance(S, list):
        return ['SECTIONS должен быть списком вкладок'], []
    ids, seen_song, seen_yt = set(), {}, {}
    n_demo = n_user = n_tx = 0
    for sec in S:
        if not isinstance(sec, dict):
            errs.append(f'вкладка не объект: {sec}')
            continue
        extra_sec = set(sec) - {'id', 'name', 'songs', 'lyr', 'nolyr'}
        if extra_sec:
            errs.append(f'вкладка {sec.get("id")}: лишние поля {extra_sec}')
        if 'lyr' in sec and sec['lyr'] != 'ya':
            errs.append(f'вкладка {sec.get("id")}: lyr может быть только "ya"')
        if 'nolyr' in sec and sec['nolyr'] is not True:
            errs.append(f'вкладка {sec.get("id")}: nolyr может быть только true')
        for k in ('id', 'name', 'songs'):
            if k not in sec:
                errs.append(f'вкладка без поля {k}: {sec.get("id", sec.get("name"))}')
        sid = sec.get('id')
        if not isinstance(sid, str) or not re.fullmatch(r'[a-z0-9_-]+', sid):
            errs.append(f'id вкладки только латиница/цифры: {sid}')
        if sid in ids:
            errs.append(f'два раза id вкладки {sid}')
        if isinstance(sid, (str, int)):
            ids.add(sid)
        songs = sec.get('songs', [])
        if not isinstance(songs, list):
            errs.append(f'вкладка {sid}: songs должен быть списком')
            continue
        if not songs and 'songs' in sec:
            warn.append(f'вкладка {sid} ({sec.get("name")}) пустая')
        for s in songs:
            if not isinstance(s, dict):
                errs.append(f'[{sid}] песня не объект: {s}')
                continue
            where = f'[{sid}] {s.get("t")} — {s.get("a")}'
            if not isinstance(s.get('t'), str) or not isinstance(s.get('a'), str) or not s['t'].strip() or not s['a'].strip():
                errs.append(f'{where}: нужны t и a (строки)')
                continue
            if s['t'] != s['t'].strip() or s['a'] != s['a'].strip():
                errs.append(f'{where}: пробелы по краям')
            if re.search(r'\b(feat|featuring)\b', s['a'], re.I):
                warn.append(f'{where}: гостей пиши через «ft.», не feat/featuring (ПЛАН, раздел 3)')
            k = dup_key(s['t'], s['a'])
            if k in seen_song:
                errs.append(f'{where}: ДУБЛЬ (уже есть в {seen_song[k]})')
            seen_song[k] = sid
            if 'yt' in s:
                if not isinstance(s['yt'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}', s['yt']):
                    errs.append(f'{where}: yt должен быть 11 символов id, не ссылка')
                elif s['yt'] in seen_yt:
                    warn.append(f'{where}: то же видео, что у {seen_yt[s["yt"]]} — почти всегда ошибка')
                if isinstance(s['yt'], str):
                    seen_yt[s['yt']] = where
            else:
                warn.append(f'{where}: нет видео (будет кнопка «Найти на YouTube»)')
            src = [x for x in LYR_KEYS if x in s]
            if len(src) > 1:
                errs.append(f'{where}: больше одного источника текста {src}')
            for x in src:
                if x in ('lr', 'ss') and not (isinstance(s[x], int) and not isinstance(s[x], bool) and s[x] > 0):
                    errs.append(f'{where}: {x} — число')
                if x in PATH_RE and not (isinstance(s[x], str) and re.fullmatch(PATH_RE[x], s[x])):
                    errs.append(f'{where}: {x}="{s[x]}" не по формату, сервер его не загрузит')
            if 'gn' in s:
                warn.append(f'{where}: gn (Genius) не используй — Genius отвечает 403, текст не загрузится (ПЛАН, раздел 3)')
            if 'tx' in s:
                n_tx += 1
                if not _tx_ok(s['tx']):
                    errs.append(f'{where}: tx должен быть [["строка","перевод"], null, ...] — пары строк или null')
                elif len(s['tx']) > 40:
                    warn.append(f'{where}: tx длиной {len(s["tx"])} строк (больше 40) — точно ли это мантра/текст от пользователя?')
            if 'demo' in s and s['demo'] is not True:
                errs.append(f'{where}: demo — только true')
            if s.get('demo') is True:
                n_demo += 1
            else:
                n_user += 1
            extra = set(s) - {'t', 'a', 'yt', 'demo', *LYR_KEYS}
            if extra:
                errs.append(f'{where}: лишние поля {extra}')
    if n_demo and n_user:
        errs.append(f'песни-образцы (demo: {n_demo}) лежат вместе с песнями пользователя ({n_user}): '
                    f'удали образцы в той же записи, что и первую пачку (ПЛАН, раздел 4.5)')
    elif n_demo:
        warn.append(f'песен-образцов (demo): {n_demo}. Удали их, когда добавишь первые песни пользователя (ПЛАН, раздел 4.5)')
    if n_tx:
        warn.append(f'песен с текстом в файле (tx): {n_tx}. Убедись, что каждый прислал сам пользователь или он общественное достояние '
                    f'(народные мантры); тексты с сайтов и под авторским правом в tx нельзя')
    return errs, warn


def _only_keys(only):
    """['Hello | Adele', ...] -> множество ключей dup_key."""
    out = set()
    for x in only or []:
        t, _, a = x.partition('|')
        out.add(dup_key(t.strip(), a.strip()))
    return out


def check(path=None, online=False, only=None):
    """Проверка songs.js. Без интернета — validate(). С online=True ещё в интернете: каждое yt (yt_check), страницы
    lyrsense (ly) и amalgama (am) (страница есть, на ней перевод, название не ремикс и не чужое), id lrclib
    (название и исполнитель совпадают) и номер песни-ссср (текст есть). Источники ap, dp в интернете не проверяются.
    only=['название | исполнитель', ...] — в интернете проверить только эти песни. Ошибки интернета печатаются сразу,
    чтобы при остановке (RateLimited) отчёт не пропал."""
    S = load_songs(path)
    errs, warn = validate(S)
    n = sum(len(x['songs']) for x in S if isinstance(x, dict) and isinstance(x.get('songs'), list)) if isinstance(S, list) else 0
    print(f'Вкладок: {len(S)}, песен: {n}')
    for w in warn:
        print('ВНИМАНИЕ', w)
    for e in errs:
        print('ОШИБКА  ', e)
    n_err = len(errs)
    if online:
        keys = _only_keys(only)
        found = set()

        def bad(msg):
            nonlocal n_err
            n_err += 1
            print('ОШИБКА  ', msg, flush=True)

        for sec in S:
            if not isinstance(sec, dict) or not isinstance(sec.get('songs'), list):
                continue   # уже в ошибках выше
            for s in sec['songs']:
                if not (isinstance(s, dict) and isinstance(s.get('t'), str) and isinstance(s.get('a'), str)):
                    continue
                k = dup_key(s['t'], s['a'])
                if keys and k not in keys:
                    continue
                found.add(k)
                where = f'[{sec.get("id")}] {s["t"]} — {s["a"]}'
                if s.get('yt'):
                    try:
                        ok, info, ch = yt_check(s['yt'])
                    except SearchUnreadable as e:
                        bad(f'{where}: видео {s["yt"]} НЕ ПРОВЕРЕНО, ошибка сети ({e}) — это не значит, что видео не работает')
                    else:
                        if not ok:
                            bad(f'{where}: видео {s["yt"]} не играет: {info}')
                        elif not has_phrase(norm(strip_parens(s['t'])), norm(info)):
                            print('ВНИМАНИЕ', f'{where}: в названии ролика нет названия песни: «{info}» ({ch}) — проверь глазами', flush=True)
                for kind in ('ly', 'am'):
                    if isinstance(s.get(kind), str) and re.match(PATH_RE[kind], s[kind]):   # кривой путь уже в ошибках выше
                        res, msg = check_lyrics_page(kind, s[kind], s['t'], s['a'])
                        if res == 'bad':
                            bad(f'{where}: {msg}')
                        elif res == 'warn':
                            print('ВНИМАНИЕ', f'{where}: {msg}', flush=True)
                if s.get('lr'):
                    code, body = get(f'https://lrclib.net/api/get/{s["lr"]}')
                    if code == 0:
                        bad(f'{where}: lrclib {s["lr"]} НЕ ПРОВЕРЕН, ошибка сети')
                    elif code != 200:
                        bad(f'{where}: lrclib {s["lr"]} не найден (код {code})')
                    else:
                        r = json.loads(body or '{}')
                        a_n, ra = norm(main_artist(s['a'])), norm(r.get('artistName') or '')
                        if not same_title(r.get('trackName') or '', s['t']) or not ra or not (has_phrase(a_n, ra) or has_phrase(ra, a_n)):
                            print('ВНИМАНИЕ', f'{where}: lrclib {s["lr"]} это «{r.get("trackName")}» — {r.get("artistName")}', flush=True)
                if s.get('ss'):
                    code, body = get(SS_HOST + 'lyricstxt/%04d.txt' % s['ss'])
                    if code == 0:
                        bad(f'{where}: песни-ссср.рф №{s["ss"]} НЕ ПРОВЕРЕН, ошибка сети')
                    elif code != 200 or not body.strip():
                        bad(f'{where}: на песни-ссср.рф нет текста №{s["ss"]}')
        for k in keys - found:
            bad(f'--only: песни «{k[0]} | {k[1]}» в songs.js нет')
    print('ИТОГ:', 'ошибок нет' if not n_err else f'ошибок {n_err} — исправь и запусти снова')
    return not n_err


USAGE = {
    'yt': 'yt "Название" "Исполнитель" [уточнение] [--long]',
    'ytcheck': 'ytcheck ID_видео',
    'lyrics': 'lyrics "Название" "Исполнитель" [--ru|--en]',
    'ss': 'ss "Название"',
}


if __name__ == '__main__':
    a = sys.argv[1:]
    need = {'yt': 2, 'ytcheck': 1, 'lyrics': 2, 'ss': 1}
    if a[:1] and a[0] in need and len([x for x in a[1:] if not x.startswith('--')]) < need[a[0]]:
        print('Нужно: python -X utf8 tools/music_tools.py ' + USAGE[a[0]])
        sys.exit(1)
    try:
        if a[:1] == ['yt']:
            rest = [x for x in a[3:] if x != '--long']
            r = yt_pick(a[1], a[2], ' '.join(rest), max_minutes=90 if '--long' in a else 15)
            print(json.dumps(r, ensure_ascii=False, indent=1) if r else 'Подходящего рабочего видео нет')
        elif a[:1] == ['ytcheck']:
            print(yt_check(a[1]))
        elif a[:1] == ['lyrics']:
            ru = '--ru' in a or ('--en' not in a and bool(re.search('[а-яё]', a[1] + a[2], re.I)))
            print(find_lyrics(a[1], a[2], ru) or 'Текст не найден')
        elif a[:1] == ['ss']:
            vs = ss_versions(a[1])
            for sid, t, perf in vs:
                print(sid, t, '|', ', '.join(perf) or 'исполнитель не указан')
            if not vs:
                print('На песни-ссср.рф такого названия нет')
        elif a[:1] == ['check']:
            only = [a[i + 1] for i, x in enumerate(a[:-1]) if x == '--only']
            if '--only' in a and '--online' not in a:
                print('--only работает только вместе с --online')
                sys.exit(1)
            sys.exit(0 if check(online='--online' in a, only=only) else 1)
        else:
            print(__doc__)
    except SearchUnreadable as e:
        print('ОШИБКА СЕТИ:', e, '- это не значит, что видео нет. Повтори позже.')
        sys.exit(3)
    except RateLimited as e:
        print('YouTube/сайт просит остановиться (слишком много запросов). Подожди 30-60 минут и запусти снова. Не обходи это.')
        sys.exit(2)
