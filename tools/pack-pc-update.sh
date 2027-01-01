#!/usr/bin/env bash
# Build ONE signed update package for the owner's PC install:  handoff/Bible-Explorer-update.zip
# Pattern borrowed from the UAP explorer: one zip dropped into <install>\updates\, installed by the launcher on the next launch.
# Contents: manifest.json (app, version, build time, key id, sha256 + size of every file, files to retire, protected user-data paths),
#           manifest.sig (detached RSA-3072 PKCS#1 v1.5 SHA-256 signature of manifest.json, made with keys-private/update-signing.pem),
#           and the files: app/ code, pc/ launcher scripts, Start/Stop .cmd, data dbs + open embeddings, private dbs + private embeddings.
# Never included: keys-private/, data-private/conversations.sqlite (user data), esv-cache, the ePub, logs, pid files, __pycache__.
#   tools/pack-pc-update.sh [--out FILE] [--version X.Y.Z.W] [--code-only] [--with-bible] [--root DIR] [--delta-from BASE.zip]
# Delta: --delta-from is the full package of the version installed on the PC. Only files that are new or changed compared with that package are put in the zip;
#   the manifest gets package_kind=delta and base_version=<that package's version>. The launcher refuses a delta unless exactly that version is installed.
# Prints the sha256 of the whole zip. Tested by tools/test-pc-update.sh with a fake install folder.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 - "$@" <<'PY'
import hashlib, json, os, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
a = sys.argv[1:]
def opt(k, d=None): return a[a.index(k) + 1] if k in a else d
ROOT = Path(opt('--root', '.')).resolve()
OUT = Path(opt('--out', ROOT / 'handoff' / 'Bible-Explorer-update.zip'))
KEY = ROOT / 'keys-private' / 'update-signing.pem'
VERSION = opt('--version') or time.strftime('%Y.%m.%d.%H%M').replace('.0', '.')   # e.g. 2026.12.8.1430: newer builds compare higher
PROTECTED = ['data-private/conversations.sqlite', 'data-private/conversations.sqlite-journal', 'data-private/conversations.sqlite-wal', 'data-private/esv-cache.sqlite', 'data-private/tile-cache.sqlite', 'data-private/tile-cache.sqlite-journal', 'data-private/tile-cache.sqlite-wal',
             'data-private/wiki-cache.sqlite', 'data-private/wiki-cache.sqlite-journal', 'data-private/wiki-cache.sqlite-wal', 'data-private/view-state.json',
             'user/', 'run/', 'logs/', 'backups/', 'updates/', 'keys-private/', 'VERSION.json']
files = []                               # (path in zip / install-relative, source path)
def sha_pre(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
def add(rel, src=None):
    src = Path(src or ROOT / rel)
    if src.is_file(): files.append((rel.replace('\\', '/'), src))
for p in sorted((ROOT / 'app').rglob('*')):
    rel = p.relative_to(ROOT).as_posix()
    if p.is_file() and '__pycache__' not in rel and not rel.endswith(('.log', '.pid', '.pyc')) and not rel.startswith('app/tests/recall-'): add(rel, p)
for n in ('BibleExplorer.ps1', 'Make-Shortcut.ps1', 'update-signing.pub.pem', 'update-signing.pub.txt', 'BibleExplorer.ico'): add('pc/' + n)
add('pc/Make-HD-Images.ps1')   # BE-33/BE-36: image vector + upscale batch script
add('Start-BibleExplorer.cmd', ROOT / 'pc' / 'Start-BibleExplorer.cmd'); add('Stop-BibleExplorer.cmd', ROOT / 'pc' / 'Stop-BibleExplorer.cmd')
add('Bible Explorer.exe', ROOT / 'exe-release' / 'Bible Explorer.exe')   # BE-18: portable launcher (built by tools/exe-build/build.sh, unsigned exe; the update package itself is signed)
add('importers/esvsb_epub.py'); add('pipeline/merge_esv.py')
add('tools/run_ai_eval.py')            # AI answer test set runner (stdlib only): lets the owner test the 9b model on the PC; questions are in app/tests/ai_eval/
for n in ('README.md', 'LICENSES.md', 'SCHEMA.md', 'PLAN.md'): add(n)
if '--code-only' not in a:
    add('data/ontology.sqlite')
    add('data/geo.sqlite')                 # map gazetteer (ontology/geo_build.py; open data only, no ESV)
    add('data/reference.sqlite')           # reference reader: public-domain dictionaries + Wikipedia titles (no article text)
    add('data/summaries.sqlite')           # BE-10: reference Summary tab (hand-written + automatic summaries of dictionary entries; open data, no ESV)
    add('data/theme_seeds.json'); add('data/speakers.json'); add('data/timeline_ranges.json'); add('data/commentary.sqlite')   # BE-26b: Matthew Henry + JFB (public domain, CrossWire)           # BE-23: hand-curated theme seed verses (retrieval candidates only)
    add('data/divine_equivalents.json')    # BE-13: Greek (Swete LXX) + Latin (Clementine Vulgate) equivalents of the divine names (open data, no ESV)
    add('data/alt.sqlite')   # BE-13p2: Septuagint, Delitzsch Hebrew NT, Clementine Vulgate
    if '--with-bible' in a: add('data/bible.sqlite')
    for p in sorted(x for x in (ROOT / 'data' / 'embed').glob('*') if not x.name.endswith('.part')): add(p.relative_to(ROOT).as_posix(), p)
    esv, oesv = ROOT / 'data-private' / 'esv.sqlite', ROOT / 'data-private' / 'ontology-esv.sqlite'
    if oesv.is_file() and esv.is_file() and esv.stat().st_mtime < oesv.stat().st_mtime:
        sys.exit('data-private/esv.sqlite is older than ontology-esv.sqlite: run python3 pipeline/merge_esv.py first (one merged private db)')
    add('data-private/esv.sqlite')
    for p in sorted(x for x in (ROOT / 'data-private' / 'embed').glob('*') if not x.name.endswith('.part')): add(p.relative_to(ROOT).as_posix(), p)
DELTA_BASE = opt('--delta-from')
delta_info = None
if DELTA_BASE:
    with zipfile.ZipFile(DELTA_BASE) as bz:
        bm = json.loads(bz.read('manifest.json'))
    if bm.get('package_kind') == 'delta': sys.exit('--delta-from must be a full package, not a delta')
    base = {f['path']: f['sha256'] for f in bm['files']}
    keep = [(rel, src) for rel, src in files if base.get(rel) != sha_pre(src)]
    delta_info = {'base_version': bm['version'], 'unchanged': len(files) - len(keep), 'base_package': Path(DELTA_BASE).name}
    files = keep
    if not files: sys.exit('nothing changed compared with the base package')
for rel, _ in files:
    if any(rel == x or (x.endswith('/') and rel.startswith(x)) for x in PROTECTED): sys.exit('refusing to package protected path ' + rel)
    if rel.startswith('/') or '..' in rel.split('/') or ':' in rel: sys.exit('bad path ' + rel)
for sfx in ('-journal', '-wal'):
    for rel, src in files:
        if rel.endswith('.sqlite') and Path(str(src) + sfx).exists(): sys.exit('%s has a live %s file: a writer is still busy; try again when it is done' % (rel, sfx))
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
pub = (ROOT / 'pc' / 'update-signing.pub.txt').read_text()
key_id = [l.split('=', 1)[1] for l in pub.splitlines() if l.startswith('key_id=')][0]
manifest = {'app': 'Bible Explorer', 'format': 1, 'version': VERSION, 'built_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'key_id': key_id,
            'files': [{'path': rel, 'sha256': sha(src), 'size': src.stat().st_size} for rel, src in files],
            'retire': ['data-private/ontology-esv.sqlite'] if any(r == 'data-private/esv.sqlite' for r, _ in files) else [],
            'protected': PROTECTED,
            'notes': 'Merged private ESV db (esvsb-2.0) replaces data-private/ontology-esv.sqlite, which is moved into the backup.'}
if delta_info: manifest.update({'package_kind': 'delta', 'base_version': delta_info['base_version'], 'delta_note': 'Only new/changed files; install only on version %s, otherwise use the full package.' % delta_info['base_version']})
mj = json.dumps(manifest, indent=1, sort_keys=True).encode()
with tempfile.TemporaryDirectory() as td:
    mp = Path(td) / 'manifest.json'; mp.write_bytes(mj)
    subprocess.run(['openssl', 'dgst', '-sha256', '-sign', str(KEY), '-out', str(Path(td) / 'manifest.sig'), str(mp)], check=True)
    sig = (Path(td) / 'manifest.sig').read_bytes()
    subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(ROOT / 'pc' / 'update-signing.pub.pem'), '-signature', str(Path(td) / 'manifest.sig'), str(mp)], check=True, capture_output=True)
OUT.parent.mkdir(parents=True, exist_ok=True); tmp = OUT.with_suffix('.zip.part')
with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    z.writestr('manifest.json', mj); z.writestr('manifest.sig', sig)
    for rel, src in files: z.write(src, rel)
os.replace(tmp, OUT)
print('package  %s' % OUT); print('version  %s   files %d   size %.1f MB' % (VERSION, len(files), OUT.stat().st_size / 1e6))
print('sha256   %s' % sha(OUT))
if delta_info: print('delta    against %s (%s): %d files unchanged and left out' % (delta_info['base_version'], delta_info['base_package'], delta_info['unchanged']))
PY
