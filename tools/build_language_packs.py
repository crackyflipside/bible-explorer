#!/usr/bin/env python3
# BE-47: build downloadable language packs, one zip per language.
#
# Each pack zip contains:
#   commentary_<lang>.sqlite   translations of public-domain commentary only (Matthew Henry = mhc, JFB = jfb)
#   locale/<lang>.json         the UI catalog for that language, if one exists
#   manifest.json              the per-language manifest entry
#   README.md                  short per-language README
# Gill translations are never included (Gill is excluded from translation entirely). No ESV text is included.
#
# Usage:
#   build_language_packs.py --source FILE.sqlite [--source ...] --commentary data/commentary.sqlite --out DIR [--version V] [--base-url URL]
# Sources may be data/i18n/commentary_<lang>.sqlite files or a bundle with a translation table (comment_id, lang, text, ...).
# Writes DIR/language-pack-<lang>-<version>.zip for each language and DIR/language-packs.json (the manifest).
import argparse, hashlib, json, sqlite3, tempfile, time, zipfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app'))
import ait as AITMOD

PUBLIC = {'mhc', 'jfb'}
LICENSE = 'Matthew Henry (mhc) and Jamieson, Fausset and Brown (jfb): public domain. Translations are machine translation (AI). Gill is excluded.'

README = """# Language pack: {lang}

This pack adds machine translations (AI) of public-domain Bible commentary to Bible Explorer.

Files
- commentary_{lang}.sqlite: table translation (comment_id, lang, text, model, profile_version, source_hash, created_at, engine, label),
  full-text index translation_fts (trigram tokenizer, works for Chinese, Japanese and Korean), and meta (provenance).
- locale/{lang}.json: interface strings for this language, if included.

Sources: Matthew Henry's Commentary (mhc) and Jamieson, Fausset and Brown (jfb), both public domain.
Gill's exposition is excluded from translation. No ESV or other copyrighted text is included.

The translations are machine translation (AI) and interpretation, not Scripture. The original English commentary stays available in the app.

Install: in Bible Explorer open Language packs, press "Check for packs", then Download next to this language.
The app checks the SHA-256 checksum before importing. Manual install: unzip commentary_{lang}.sqlite into the app's data/i18n/ folder.
Uninstall: press Uninstall for this language on the Language packs screen, or delete data/i18n/commentary_{lang}.sqlite.
"""


def rows_from(path):
    c = sqlite3.connect('file:%s?mode=ro' % path, uri=True); c.row_factory = sqlite3.Row
    names = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
    table = next((t for t in ('translation', 'commentary_i18n', 'comment_i18n') if t in names), None)
    if not table: c.close(); return []
    rows = [dict(r) for r in c.execute('select * from %s' % table)]
    c.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', action='append', default=[], help='a translation store (repeatable)')
    ap.add_argument('--source-dir', help='folder of per-language files, e.g. data/i18n (reads commentary_<lang>.sqlite)')
    ap.add_argument('--commentary', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--version', default=time.strftime('%Y.%m.%d'))
    ap.add_argument('--base-url', default='https://github.com/crackyflipside/bible-explorer/releases/latest/download')
    ap.add_argument('--locale-dir', default=str(Path(__file__).resolve().parent.parent / 'app' / 'locale'))
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cc = sqlite3.connect('file:%s?mode=ro' % a.commentary, uri=True)
    src_of = {r[0]: r[1] for r in cc.execute('select id, source_id from comment')}
    cc.close()
    by_lang = {}
    stats = {}
    sources = list(a.source)
    if a.source_dir: sources += sorted(str(x) for x in Path(a.source_dir).glob('commentary_*.sqlite'))
    if not sources: ap.error('give --source or --source-dir')
    for s in sources:
        for r in rows_from(s):
            lang = r.get('lang'); cid = r.get('comment_id')
            if not lang or cid is None: continue
            st = stats.setdefault(lang, {'kept': 0, 'excluded': 0})
            if src_of.get(int(cid)) not in PUBLIC or not str(r.get('text') or '').strip():
                st['excluded'] += 1; continue
            by_lang.setdefault(lang, {})[int(cid)] = r
            st['kept'] += 1
    manifest = {'format': 'bible-explorer-language-packs-1', 'generated': time.strftime('%Y-%m-%dT%H:%M:%S'), 'packs': []}
    for lang in sorted(by_lang):
        with tempfile.TemporaryDirectory() as td:
            dbp = Path(td) / ('commentary_%s.sqlite' % lang)
            c = sqlite3.connect(str(dbp)); c.executescript(AITMOD.COMM_SCHEMA)
            for cid, r in sorted(by_lang[lang].items()):
                c.execute("insert or replace into translation(comment_id, lang, text, model, profile_version, source_hash, created_at, engine, label, pack) values (?,?,?,?,?,?,?,?,?, 'pack')",
                          (cid, lang, r['text'], r.get('model'), r.get('profile_version'), r.get('source_hash'), r.get('created_at'), r.get('engine'), r.get('label') or 'machine translation (AI)'))
            for k, v in {'lang': lang, 'version': a.version, 'sources': json.dumps(sorted(PUBLIC)), 'license_notes': LICENSE, 'disclaimer': 'machine translation (AI)'}.items():
                c.execute('insert or replace into meta(k, v) values (?,?)', (k, v))
            c.commit(); c.close()
            files = ['commentary_%s.sqlite' % lang]
            loc = Path(a.locale_dir) / ('%s.json' % lang)
            name = 'language-pack-%s-%s.zip' % (lang, a.version)
            zp = out / name
            entry = {'lang': lang, 'version': a.version, 'sources': sorted(PUBLIC), 'license_notes': LICENSE}
            with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
                z.write(dbp, 'commentary_%s.sqlite' % lang)
                if loc.is_file():
                    z.write(loc, 'locale/%s.json' % lang); files.append('locale/%s.json' % lang)
                z.writestr('README.md', README.format(lang=lang))
                files.append('README.md')
                entry['files'] = files
                z.writestr('manifest.json', json.dumps(entry, ensure_ascii=False, indent=1))
        data = zp.read_bytes()
        entry.update(url=a.base_url.rstrip('/') + '/' + name, sha256=hashlib.sha256(data).hexdigest(), size=len(data), file=name)
        manifest['packs'].append(entry)
        print(lang, 'kept', stats[lang]['kept'], 'excluded', stats[lang]['excluded'], name, entry['sha256'][:16])
    (out / 'language-packs.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    print('manifest', out / 'language-packs.json', 'packs', len(manifest['packs']))


if __name__ == '__main__':
    main()
