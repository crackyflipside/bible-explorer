"""BE-47: optional downloadable language packs (one zip per language).

Storage layout (one SQLite per language), in <data>/i18n/:
  commentary_<lang>.sqlite   commentary translations: table translation (+ FTS, meta)
  ait_<lang>.sqlite          AIT Bible cache for that language
  installed.json             installed pack records (version, sha256, size, rows, sources, installed_at)
UI catalogs live in app/locale/<lang>.json.

Manifest (manifest.json / language-packs.json): {"packs": [{"lang", "version", "url", "sha256", "size", "sources", "license_notes", "files"}]}.
Default manifest URL: GitHub Releases of the public repository; configurable. A pack is downloaded over HTTPS only when the user presses
Download; its SHA-256 is checked before anything is written. Only rows whose commentary source is Matthew Henry or JFB are imported.
Uninstall deletes that language's commentary pack rows/file. Nothing is downloaded at startup; the base app ships with no packs.
"""
import hashlib, io, json, os, shutil, sqlite3, tempfile, time, urllib.request, zipfile
from pathlib import Path
import ait as AITMOD

DEFAULT_MANIFEST = 'https://github.com/crackyflipside/bible-explorer/releases/latest/download/language-packs.json'
PUBLIC_SOURCES = {'mhc', 'jfb'}
MAX_PACK_BYTES = 400 * 1024 * 1024


def _now(): return time.strftime('%Y-%m-%dT%H:%M:%S')


def safe_lang(lang):
    import re
    lang = str(lang or '')
    if not re.fullmatch(r'[A-Za-z0-9-]{2,35}', lang): raise ValueError('bad language code')
    return lang


class Packs:
    def __init__(self, private_dir, data_dir, commentary_db, allow_http_local=False):
        self.private = Path(private_dir)
        self.dir = Path(data_dir) / 'i18n'
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cfg_path = self.private / 'i18n' / 'packs.json'
        self.commentary_db = Path(commentary_db)
        self.allow_http_local = allow_http_local or os.environ.get('BIBLE_PACKS_ALLOW_LOCAL_HTTP') == '1'   # tests only (loopback)
        self.progress = {}

    def comm_path(self, lang): return self.dir / ('commentary_%s.sqlite' % safe_lang(lang))
    def ait_path(self, lang): return self.dir / ('ait_%s.sqlite' % safe_lang(lang))

    def _records(self):
        try: return json.loads((self.dir / 'installed.json').read_text(encoding='utf-8'))
        except (OSError, ValueError): return {}

    def _save_records(self, r):
        (self.dir / 'installed.json').write_text(json.dumps(r, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')

    def manifest_url(self):
        try: return json.loads(self.cfg_path.read_text()).get('manifest_url') or DEFAULT_MANIFEST
        except (OSError, ValueError): return DEFAULT_MANIFEST

    def set_manifest_url(self, url):
        url = str(url or '').strip() or DEFAULT_MANIFEST
        self._check_url(url)
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text(json.dumps({'manifest_url': url}))
        return self.manifest_url()

    def _check_url(self, url):
        from urllib.parse import urlparse
        u = urlparse(url)
        if u.scheme == 'https': return
        if self.allow_http_local and u.scheme == 'http' and u.hostname in ('127.0.0.1', 'localhost'): return
        raise ValueError('Only HTTPS addresses are allowed for language packs.')

    def _fetch(self, url, limit):
        self._check_url(url)
        req = urllib.request.Request(url, headers={'User-Agent': 'BibleExplorer-language-packs'})
        with urllib.request.urlopen(req, timeout=120) as r:
            self._check_url(r.geturl())
            data = r.read(limit + 1)
        if len(data) > limit: raise ValueError('The download is larger than allowed.')
        return data

    def manifest(self):
        url = self.manifest_url()
        try:
            d = json.loads(self._fetch(url, 2 * 1024 * 1024).decode('utf-8'))
        except ValueError as ex:
            return {'url': url, 'packs': [], 'error': str(ex)}
        except Exception as ex:
            return {'url': url, 'packs': [], 'error': 'Could not read the manifest (%s).' % type(ex).__name__}
        packs = []
        for p in d.get('packs') or []:
            if not isinstance(p, dict) or not p.get('lang') or not p.get('url') or not p.get('sha256'): continue
            packs.append({k: p.get(k) for k in ('lang', 'version', 'url', 'sha256', 'size', 'sources', 'license_notes', 'name', 'files')})
        return {'url': url, 'packs': packs}

    def installed(self):
        recs = self._records()
        rows = []
        for f in sorted(self.dir.glob('commentary_*.sqlite')):
            lang = f.stem[len('commentary_'):]
            rec = dict(recs.get(lang) or {})
            try:
                c = sqlite3.connect('file:%s?mode=ro' % f, uri=True)
                n = c.execute("select count(*) from translation where pack='pack'").fetchone()[0]
                c.close()
            except sqlite3.Error:
                n = 0
            if not rec and not n: continue
            rec.update(lang=lang, rows=n, bytes=f.stat().st_size)
            rows.append(rec)
        total = sum(f.stat().st_size for f in self.dir.glob('*.sqlite'))
        return {'installed': rows, 'store_bytes': total, 'dir': 'data/i18n'}

    def _source_of(self):
        if not self.commentary_db.is_file(): return {}
        c = sqlite3.connect('file:%s?mode=ro' % self.commentary_db, uri=True)
        m = {r[0]: r[1] for r in c.execute('select id, source_id from comment')}
        c.close(); return m

    @staticmethod
    def read_pack(data, lang):
        """A pack zip holds commentary_<lang>.sqlite (table translation), optionally ait_<lang>.sqlite, locale/<lang>.json and README."""
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError('The pack is not a zip file.')
        names = z.namelist()
        if any(n.startswith('/') or '..' in Path(n).parts for n in names): raise ValueError('The pack has unsafe file names.')
        want = 'commentary_%s.sqlite' % lang
        member = next((n for n in names if Path(n).name == want), None)
        if member is None and 'translations.json' not in names:
            raise ValueError('The pack does not contain %s.' % want)
        out = {'rows': [], 'ait': None, 'locale': None}
        if member:
            with tempfile.TemporaryDirectory() as td:
                fp = Path(td) / 'p.sqlite'; fp.write_bytes(z.read(member))
                c = sqlite3.connect(str(fp)); c.row_factory = sqlite3.Row
                try: out['rows'] = [dict(r) for r in c.execute('select * from translation')]
                except sqlite3.Error: raise ValueError('The pack database has no translation table.')
                c.close()
        else:
            d = json.loads(z.read('translations.json').decode('utf-8'))
            out['rows'] = d.get('rows') if isinstance(d, dict) else d
        ait_member = next((n for n in names if Path(n).name == 'ait_%s.sqlite' % lang), None)
        if ait_member: out['ait'] = z.read(ait_member)
        loc = next((n for n in names if n.endswith('locale/%s.json' % lang) or n == '%s.json' % lang), None)
        if loc: out['locale'] = z.read(loc)
        return out

    def install_bytes(self, data, lang, sha256, version=None, sources=None, license_notes=None):
        lang = safe_lang(lang)
        got = hashlib.sha256(data).hexdigest()
        if got.lower() != str(sha256 or '').lower():
            raise ValueError('Checksum mismatch: the download was rejected and nothing was imported.')
        pack = self.read_pack(data, lang)
        src = self._source_of()
        ok, skipped = [], 0
        for r in pack['rows'] or []:
            try: cid = int(r['comment_id'])
            except Exception: skipped += 1; continue
            s = src.get(cid)
            if s not in PUBLIC_SOURCES or (r.get('source_id') and r.get('source_id') not in PUBLIC_SOURCES) or not str(r.get('text') or '').strip():
                skipped += 1; continue
            if r.get('lang') and r['lang'] != lang: skipped += 1; continue
            ok.append((cid, lang, r['text'], r.get('model'), r.get('profile_version'), r.get('source_hash'), r.get('created_at') or _now(), r.get('engine'), r.get('label') or 'machine translation (AI)'))
        p = self.comm_path(lang)
        c = sqlite3.connect(str(p)); c.executescript(AITMOD.COMM_SCHEMA)
        c.execute("delete from translation where lang=? and pack='pack'", (lang,))
        c.executemany("insert or replace into translation(comment_id, lang, text, model, profile_version, source_hash, created_at, engine, label, pack) values (?,?,?,?,?,?,?,?,?,'pack')", ok)
        for k, v in {'lang': lang, 'pack_version': version or '', 'pack_sha256': got, 'sources': json.dumps(sources or sorted(PUBLIC_SOURCES)),
                     'license_notes': license_notes or '', 'installed_at': _now(), 'disclaimer': 'machine translation (AI)'}.items():
            c.execute('insert or replace into meta(k, v) values (?,?)', (k, str(v)))
        c.commit(); c.close()
        if pack['ait'] and not self.ait_path(lang).exists():
            self.ait_path(lang).write_bytes(pack['ait'])
        recs = self._records()
        recs[lang] = {'version': version, 'sha256': got, 'size': len(data), 'imported': len(ok), 'skipped': skipped, 'sources': sources or sorted(PUBLIC_SOURCES),
                      'license_notes': license_notes, 'installed_at': _now()}
        self._save_records(recs)
        return {'ok': True, 'lang': lang, 'imported': len(ok), 'skipped': skipped, 'file': p.name}

    def install(self, lang):
        lang = safe_lang(lang)
        man = self.manifest()
        p = next((x for x in man['packs'] if x['lang'] == lang), None)
        if not p: raise ValueError(man.get('error') or ('No pack for %s in the manifest.' % lang))
        self.progress[lang] = {'state': 'downloading'}
        try:
            data = self._fetch(p['url'], MAX_PACK_BYTES)
            self.progress[lang] = {'state': 'verifying'}
            r = self.install_bytes(data, lang, p['sha256'], p.get('version'), p.get('sources'), p.get('license_notes'))
        except Exception as ex:
            self.progress[lang] = {'state': 'failed', 'error': str(ex)}
            raise
        self.progress[lang] = {'state': 'installed', **r}
        return r

    def uninstall(self, lang):
        """Delete that language's pack file (commentary_<lang>.sqlite) if it only holds pack rows; otherwise remove only pack rows."""
        lang = safe_lang(lang)
        p = self.comm_path(lang); removed = 0
        if p.exists():
            c = sqlite3.connect(str(p))
            try:
                removed = c.execute("select count(*) from translation where pack='pack'").fetchone()[0]
                local = c.execute("select count(*) from translation where pack is null or pack!='pack'").fetchone()[0]
            except sqlite3.Error:
                local = 0
            if local:
                c.execute("delete from translation where pack='pack'"); c.commit(); c.close()
            else:
                c.close(); p.unlink()
                for suf in ('-wal', '-shm', '-journal'):
                    q = Path(str(p) + suf)
                    if q.exists(): q.unlink()
        recs = self._records(); recs.pop(lang, None); self._save_records(recs)
        self.progress.pop(lang, None)
        return {'ok': True, 'lang': lang, 'removed': removed}
