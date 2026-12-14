#!/usr/bin/env python3
"""The local server of the song shelf for macOS and Linux. Does the same as server.ps1 does on Windows.

    python3 server.py               start and open the browser
    python3 server.py --no-browser  start without opening a browser tab (for tests)

Needs Python 3.9 or newer and nothing else. Listens only on this computer (127.0.0.1).
Keep the two servers in step: a change in the answers of one must be made in the other too.
"""
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
SELF = os.path.abspath(__file__)
NO_BROWSER = '--no-browser' in sys.argv[1:]
with open(SELF, 'rb') as _f:
    VER = hashlib.sha256(_f.read()).hexdigest().upper()
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36'
LIMIT = 1000000

# Lyrics pages fetched for the page's own lyrics block; only song paths of the known sites.
# src: '' = lyrsense artist/song, am = amalgama-lab l/artist/song, gn = Genius Artist-song-lyrics,
# dp = detskie-pesni.com section/sub/id-name.html, ap = a-pesni.org section/page.php,
# ss = song number on xn----itbjtikddaa.xn--p1ai (Soviet song anthology), plain-text file lyricstxt/0939.txt
# Each entry: path rule, address, encoding of the site (None: UTF-8, and windows-1251 if that fails).
# The rules are the same as in server.ps1.
SOURCES = {
    '': (r'[A-Za-z0-9_\-]+/[A-Za-z0-9_\-]+', 'https://lyrsense.com/{}', 'utf-8'),
    'am': (r'[a-z0-9]/[a-z0-9_]+/[a-z0-9_]+', 'https://www.amalgama-lab.com/songs/{}.html', 'cp1251'),
    'gn': (r'[A-Za-z0-9\-]+-lyrics', 'https://genius.com/{}', 'utf-8'),
    'dp': (r'[a-z0-9\-]+/[a-z0-9\-]+/\d+-[a-z0-9\-]+\.html', 'https://detskie-pesni.com/{}', 'utf-8'),
    'ap': (r'[a-z0-9\-]+(/[A-Za-z0-9_\-]+)*\.(php|htm)', 'http://a-pesni.org/{}', None),
    'ss': (r'\d{1,5}', 'https://xn----itbjtikddaa.xn--p1ai/lyricstxt/{}.txt', 'utf-8'),
}


def address(src, q):
    rule = SOURCES.get(src)
    # ASCII: only plain digits and letters; IGNORECASE: server.ps1 compares without case
    if rule and re.fullmatch(rule[0], q, re.ASCII | re.IGNORECASE):
        if src == 'ss':
            q = q.rjust(4, '0')
        return rule[1].format(q), rule[2]
    return None, None


def certifi_context():
    # Python from python.org on a Mac may come without root certificates; the certifi package has them.
    # ALPN is set the way Python sets it itself, otherwise some sites refuse the connection.
    import ssl
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.set_alpn_protocols(['http/1.1'])
    return ctx


def fetch(url, enc):
    rq = urllib.request.Request(url, headers={'User-Agent': UA})
    # one request at a time is served, so a hanging lyrics site must not hold the notes and tags saves for long
    try:
        with urllib.request.urlopen(rq, timeout=10) as rs:
            raw = rs.read()
    except urllib.error.URLError as e:
        if 'CERTIFICATE_VERIFY_FAILED' not in str(e):
            raise
        with urllib.request.urlopen(rq, timeout=10, context=certifi_context()) as rs:
            raw = rs.read()
    if enc is None:
        # a-pesni: newer pages are UTF-8, some old ones windows-1251
        try:
            return raw.decode('utf-8').encode('utf-8')
        except UnicodeDecodeError:
            enc = 'cp1251'
    return raw.decode(enc, errors='replace').encode('utf-8')


def ask(url, what):
    try:
        with urllib.request.urlopen(url + what, timeout=2) as r:
            return r.read().decode('ascii', errors='replace')
    except Exception:
        return None


def stop_old_copies():
    """Stops a server started from an older copy of this script. Only this very file (its full path),
    never another project's server.py."""
    if os.name == 'nt':
        return
    try:
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return
    for line in out.splitlines():
        pid, _, cmd = line.strip().partition(' ')
        if pid.isdigit() and int(pid) != os.getpid() and SELF in cmd:
            try:
                os.kill(int(pid), signal.SIGTERM)
            except OSError:
                pass


class Shelf(BaseHTTPRequestHandler):
    timeout = 10          # a stalled connection must not hold the only worker
    origin = ''           # http://localhost:PORT, set at start

    def log_message(self, format, *args):
        pass

    def answer(self, code=200, body=b'', ctype=None):
        self.send_response(code)
        # never cached: a new songs.js or page must show on the next reload
        self.send_header('Cache-Control', 'no-store')
        if ctype:
            self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def file(self, name, ctype):
        with open(os.path.join(ROOT, name), 'rb') as f:
            self.answer(200, f.read(), ctype)

    def handle_any(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception:
            try:
                self.answer(500)
            except Exception:
                pass

    do_GET = do_POST = do_HEAD = handle_any

    def route(self):
        u = urllib.parse.urlsplit(self.path)
        p = u.path
        if p == '/':
            self.file('index.html', 'text/html; charset=utf-8')
        elif p == '/songs.js':
            # the song list (const SECTIONS), kept apart from the page code
            self.file('songs.js', 'application/javascript; charset=utf-8')
        elif p in ('/hidden', '/notes', '/tags'):
            # songs hidden with the cross button, the notes typed in the fields and the tags made from them;
            # saved next to the page, so they survive a restart even when the server comes up on another port
            self.data(os.path.join(ROOT, p[1:] + '.json'))
        elif p == '/lyr':
            qs = urllib.parse.parse_qs(u.query, keep_blank_values=True)
            q = qs.get('p', [''])[0]
            src = qs.get('src', [''])[0]
            url, enc = address(src, q)
            if url is None:
                # a path in songs.js the site does not have this form
                self.answer(400, b'bad-id')
                return
            try:
                body = fetch(url, enc)
            except Exception:
                self.answer(502)
                return
            self.answer(200, body, 'text/html; charset=utf-8')
        elif p == '/version':
            self.answer(200, VER.encode('ascii'), 'text/plain')
        elif p == '/ping':
            self.answer(200, b'music-shelf', 'text/plain')
        else:
            self.answer(404)

    def data(self, path):
        if self.command != 'POST':
            if os.path.isfile(path):
                with open(path, 'rb') as f:
                    body = f.read()
            else:
                body = b'{}'
            self.answer(200, body, 'application/json; charset=utf-8')
            return
        # only the shelf page itself may save: another site open in the browser could otherwise send a POST here
        # and wipe the notes (a browser always sends Origin with a POST from a page)
        if self.headers.get('Origin') != self.origin:
            self.answer(403)
            return
        try:
            size = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            size = 0
        if size >= LIMIT:
            # the rest of the body is read and dropped, so the browser gets the answer and not a broken connection
            left = min(size, 50 * LIMIT)
            while left > 0:
                part = self.rfile.read(min(left, 65536))
                if not part:
                    break
                left -= len(part)
            self.answer(413)
            return
        text = self.rfile.read(size).decode('utf-8', errors='replace')
        # only a JSON object is kept, so a broken save never replaces good data
        try:
            ok = text.lstrip().startswith('{') and isinstance(json.loads(text), dict)
        except ValueError:
            ok = False
        if not ok:
            self.answer(400)
            return
        # written to a temp file first, so closing the window mid-save never leaves a cut-off file;
        # a refused, failed or too large save answers an error, so the page knows it was not kept
        try:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
            os.replace(tmp, path)
        except OSError:
            self.answer(500)
            return
        self.answer(200)


class Server(HTTPServer):
    # Windows lets a second program take a busy port with this option, macOS and Linux do not
    allow_reuse_address = os.name != 'nt'


def main():
    server = None
    url = ''
    for port in range(47811, 47831):
        url = 'http://localhost:%d/' % port
        if ask(url, 'ping') == 'music-shelf':
            if ask(url, 'version') == VER:
                # the same server is already running: one more browser tab is enough
                if not NO_BROWSER:
                    webbrowser.open(url)
                return
            stop_old_copies()
            time.sleep(1)
        try:
            server = Server(('127.0.0.1', port), Shelf)
            break
        except OSError:
            continue
    if not server:
        print('  Не удалось запустить. Перезагрузите компьютер и попробуйте ещё раз.')
        try:
            input()
        except EOFError:
            pass
        return
    Shelf.origin = url.rstrip('/')
    if not NO_BROWSER:
        webbrowser.open(url)
    print()
    print('  Музыка открыта в браузере: ' + url)
    print('  Не закрывайте это окно, пока слушаете. Закроете окно - плеер остановится.')
    print()
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
