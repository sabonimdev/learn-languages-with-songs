"""Collects both builds into this repository folder and makes the archives for a release.

    python -X utf8 build.py

Sources (edit the songs shelf there, not here):
    ..\\music-kit      ->  ru\\   ->  dist\\music-kit-ru.zip
    ..\\music-kit-en   ->  en\\   ->  dist\\music-kit-en.zip

The folders ru\\ and en\\ are rewritten whole on every run. Personal files (notes, tags, hidden songs)
and temporary files never get into them.
"""
import fnmatch
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDS = {'ru': HERE.parent / 'music-kit', 'en': HERE.parent / 'music-kit-en'}
SKIP_NAMES = {'notes.json', 'tags.json', 'hidden.json', '__pycache__', '.git', 'Thumbs.db', 'desktop.ini'}
SKIP_GLOBS = ('*.pyc', '*.tmp', 'found_*.json')
NEEDED = ('index.html', 'server.ps1', 'server.py', 'songs.js', 'README.md', 'tools/music_tools.py')
MAC = ('server.py', '*.command')   # run on a Mac: LF line ends, executable in the archive


def skipped(name):
    return name in SKIP_NAMES or any(fnmatch.fnmatch(name, g) for g in SKIP_GLOBS)


def files_of(src):
    for p in sorted(src.rglob('*')):
        rel = p.relative_to(src)
        if p.is_file() and not any(skipped(part) for part in rel.parts):
            yield rel


def main():
    dist = HERE / 'dist'
    dist.mkdir(exist_ok=True)
    for key, src in BUILDS.items():
        if not src.is_dir():
            sys.exit(f'ERROR: no folder {src}')
        missing = [n for n in NEEDED if not (src / n).is_file()]
        if missing:
            sys.exit(f'ERROR: {src} has no {", ".join(missing)}')
        if (src / 'server.ps1').read_bytes()[:3] != b'\xef\xbb\xbf':
            sys.exit(f'ERROR: {src / "server.ps1"} lost its UTF-8 BOM, PowerShell 5.1 will not read it')
        rels = list(files_of(src))
        mac = [r for r in rels if len(r.parts) == 1 and any(fnmatch.fnmatch(r.name, g) for g in MAC)]
        if not any(r.suffix == '.command' for r in mac):
            sys.exit(f'ERROR: {src} has no .command file to start on a Mac')
        for r in mac:
            if b'\r' in (src / r).read_bytes():
                sys.exit(f'ERROR: {src / r} has CRLF line ends, a Mac will not run it')
        dst = HERE / key
        if dst.exists():
            shutil.rmtree(dst)
        for rel in rels:
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, dst / rel)
        name = f'music-kit-{key}'
        archive = dist / f'{name}.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for rel in rels:
                if rel in mac:
                    # a zip made on Windows carries no Unix rights: mark the file executable by hand
                    info = zipfile.ZipInfo.from_file(src / rel, f'{name}/{rel.as_posix()}')
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 3
                    info.external_attr = 0o100755 << 16
                    z.writestr(info, (src / rel).read_bytes())
                else:
                    z.write(src / rel, f'{name}/{rel.as_posix()}')
        print(f'{key}: {len(rels)} files -> {dst.name}\\ and dist\\{archive.name} ({archive.stat().st_size // 1024} KB)')
    print('Done. Attach the two archives from dist\\ to the release on GitHub.')


if __name__ == '__main__':
    main()
