#!/usr/bin/env python3
"""BE-9: add new encyclopedias/dictionaries to data/reference.sqlite ADDITIVELY (inserts only; never rebuilds; keeps BE-10 tables).
Sources: tyndale (Tyndale Open Bible Dictionary 2023, CC BY-SA 4.0), cathen (Catholic Encyclopedia 1913, Wikisource, public domain; Bible-relevant subset),
schaffd (Schaff, A Dictionary of the Bible, 1880, public domain), amtract (American Tract Society Bible Dictionary, 1859, public domain).
Usage:
  python3 ontology/be9/import_be9.py --db PATH [--sources tyndale,cathen,schaffd,amtract] [--dry]
--dry builds the parsed entries/links in memory and reports counts without writing. Raw downloads are pinned in data-src/ref/be9/SHA256SUMS."""
import argparse, collections, hashlib, json, re, sqlite3, sys, time, zlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; sys.path.insert(0, str(HERE))
import parse_tyndale, parse_ce, parse_schaff, parse_amtract, textrefs, ce_refs
from linker import Linker, guess_type, book_person_fix
VERSION = 'be9-1.1.0'

def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
PINS = dict(line.split()[::-1] for line in open(ROOT / 'data-src/ref/be9/SHA256SUMS') if line.strip())

SOURCES = {
 'tyndale': dict(name='Tyndale Open Bible Dictionary (Tyndale House Publishers, 2023)', kind='encyclopedia', author='Tyndale House Publishers', year=2023,
    license='CC BY-SA 4.0 (Creative Commons Attribution-ShareAlike 4.0 International), Copyright (C) 2023 Tyndale House Publishers. Modified: markup converted to the app\'s HTML subset; text boxes and charts inlined; picture/map includes replaced by captions (images not included in the download); verse links mapped to OSIS codes; "*" markers on titles removed.',
    url='https://tyndaleopenresources.com/wp-content/themes/tyndale-openresources/files/TyndaleOpenBibleDictionary.zip',
    about='Modern evangelical Bible dictionary, release 1.6 (2023). Adapted from Tyndale Open Bible Dictionary. The original work by Tyndale House Publishers is available for free at http://www.tyndaleopenresources.com. Bible quotations marked "nlt" are from the New Living Translation, not the ESV.',
    version='release 1.6', file='be9/TyndaleOpenBibleDictionary.zip',
    attribution='Adapted from Tyndale Open Bible Dictionary. The original work by Tyndale House Publishers is available for free at http://www.tyndaleopenresources.com. CC BY-SA 4.0.',
    label='A modern reference work (2023, evangelical). Its statements are the authors\' views, not settled fact; read them as interpretation. Quotations marked "nlt" are NLT.'),
 'cathen': dict(name='Catholic Encyclopedia (Robert Appleton Company, 1907-1913), Bible-relevant articles', kind='encyclopedia', author='Various contributors (named in each article)', year=1913,
    license='Public domain (published 1907-1913). Wikisource transcription (CC BY-SA 4.0 for Wikisource formatting); modified: wikitext converted to the app\'s HTML subset, navigation header removed (contributor kept).',
    url='https://en.wikisource.org/wiki/Catholic_Encyclopedia_(1913)',
    about='Catholic perspective, early 20th century. Only Bible-relevant articles are imported (title matches an ontology entity, or the article cites scripture often); see ontology/be9/ce_selection.json. Taken from the English Wikisource dump of 1 Dec 2026 by HTTP range requests.',
    version='Wikisource dump 2026-12-01', file='be9/wikisource_catholic_encyclopedia_1913_pages.xml',
    attribution='Catholic Encyclopedia (1907-1913), public domain; transcription from Wikisource, https://en.wikisource.org/wiki/Catholic_Encyclopedia_(1913).',
    label='Catholic Encyclopedia, 1913: a Catholic perspective from the early 20th century. Dated scholarship and the authors\' views; read as interpretation.'),
 'schaffd': dict(name="Schaff's Dictionary of the Bible (Philip Schaff, ed., 3rd ed., American Sunday-School Union, 1880)", kind='dictionary', author='Philip Schaff (ed.)', year=1880,
    license='Public domain (DC.Rights: Public Domain in the CCEL ThML header). Dataset packaging by NEUU: CC BY 4.0. Modified: ThML converted to the app\'s HTML subset; images, front matter and indexes left out.',
    url='https://github.com/neuu-org/bible-dictionary-dataset (file named hastings_dict_bible.xml; its header shows Schaff 1880)',
    about='19th-century Protestant Bible dictionary (biography, natural history, geography, archaeology).',
    version='CCEL ThML via neuu-org', file='be9/schaff_dictionary_of_the_bible_1880.xml',
    attribution="Schaff's Dictionary of the Bible (Philip Schaff, ed., 1880), public domain; CCEL electronic edition.",
    label='A 19th-century reference work (1880). Its statements are the author\'s views and dated scholarship, not settled fact; read them as interpretation.'),
 'amtract': dict(name='American Tract Society Bible Dictionary (W. W. Rand, ed., 1859)', kind='dictionary', author='W. W. Rand (ed.)', year=1859,
    license='Public domain (CrossWire SWORD module AmTract 1.1: DistributionLicense=Public Domain). Modified: markup converted; plain-text verse references linked.',
    url='https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=AmTract',
    about='19th-century evangelical Protestant Bible dictionary.',
    version='1.1', file='be9/AmTract.zip',
    attribution='American Tract Society Bible Dictionary (1859), public domain; digitised for the CrossWire Bible Society SWORD Project.',
    label='A 19th-century reference work (1859). Its statements are the author\'s views and dated scholarship, not settled fact; read them as interpretation.'),
}

def check_pins():
    for f, h in PINS.items():
        p = ROOT / 'data-src/ref/be9' / f
        got = sha(p)
        if got != h: raise SystemExit('checksum mismatch for %s: %s != %s' % (f, got, h))

def load_source(sid):
    if sid == 'tyndale':
        es, st = parse_tyndale.load(); return es
    if sid == 'amtract':
        es = parse_amtract.load()
        for e in es:
            h, refs = textrefs.link_text_refs(e['html']); e['html'] = h; e['refs'] = [(b, c, v) for b, c, v in refs]
        return es
    if sid == 'schaffd':
        es, st = parse_schaff.load(); return es
    if sid == 'cathen':
        sel = json.load(open(HERE / 'ce_selection.json'))
        es, st, redir = parse_ce.load(select=set(sel))
        for e in es:
            h, refs = ce_refs.link_ce_refs(e['html']); e['html'] = h
            e['refs'] = [tuple([o.split('.')[0], int(o.split('.')[1]), int(o.split('.')[2])]) for o in refs]
            if e.get('contributor'):
                e['html'] = e['html'] + '<p class="tcontrib"><i>Catholic Encyclopedia (1913), vol. %s; article by %s.</i></p>' % (e.get('volume') or '?', e['contributor'])
        return es
    raise SystemExit('unknown source ' + sid)

def to_osis(refs):
    out = []
    for r in refs:
        if isinstance(r, str):
            b, c, v = r.split('.'); out.append('%s.%d.%d' % (b, int(c), int(v)))
        else:
            b, c, v = r; out.append('%s.%d.%d' % (b, int(c), int(v)))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--db', required=True); ap.add_argument('--sources', default='tyndale,cathen,schaffd,amtract'); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args(); check_pins()
    lk = Linker(); report = {}
    db = None if a.dry else sqlite3.connect(a.db, timeout=120)
    if db: db.execute('pragma busy_timeout=120000')
    for sid in a.sources.split(','):
        es = load_source(sid); S = SOURCES[sid]
        if db:
            have = db.execute('select count(*) from entry where source_id=?', (sid,)).fetchone()[0]
            if have: raise SystemExit('%s already imported (%d entries); refusing to duplicate' % (sid, have))
        n_refs = 0; nlinked_entries = 0; ents = set(); conf_c = collections.Counter(); all_links = []
        eid = (db.execute('select coalesce(max(id),0) from entry').fetchone()[0] if db else 0)
        for e in es:
            eid += 1
            g = guess_type(e['text'])
            refs = list(dict.fromkeys(to_osis(e['refs'])))
            n_refs += len(refs)
            links = book_person_fix(lk, sid, e, lk.link(sid, e))
            if links: nlinked_entries += 1
            for oid, method, cf, ev in links: ents.add(oid); conf_c[cf] += 1; all_links.append((sid, e['key'], e['title'], oid, method, cf, ev))
            if db:
                db.execute('insert into entry(id,source_id,key,title,html,n_refs,guess) values (?,?,?,?,?,?,?)', (eid, sid, e['key'], e['title'], zlib.compress(e['html'].encode('utf-8'), 9), len(refs), g))
                db.execute('insert into entry_fts(rowid,title,text) values (?,?,?)', (eid, e['title'], e['text']))
                for o in refs:
                    b, c, v = o.split('.'); db.execute('insert into entry_ref values (?,?,?,?,?)', (eid, o, b, int(c), int(v)))
                for oid, method, cf, ev in links:
                    db.execute('insert into entry_link values (?,?,?,?,?)', (eid, oid, method, cf, ev))
        if db:
            db.execute('insert or replace into source(id,name,kind,author,year,license,url,about,version,file,sha256,attribution,label,n_entries,n_refs,n_linked_entities) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (sid, S['name'], S['kind'], S['author'], S['year'], S['license'], S['url'], S['about'], S['version'], S['file'], sha(ROOT / 'data-src/ref' / S['file']), S['attribution'], S['label'], len(es), n_refs, len(ents)))
            for oid in ents:
                if not db.execute('select 1 from entity where id=?', (oid,)).fetchone():
                    t, l = lk.objs[oid]; db.execute('insert into entity values (?,?,?,?)', (oid, t, l, lk.cnt[oid]))
            db.commit()
        report[sid] = {'entries': len(es), 'entries_linked': nlinked_entries, 'links': len(all_links), 'entities_linked': len(ents), 'refs': n_refs, 'confidence': {str(k): v for k, v in sorted(conf_c.items())}}
        json.dump(all_links, open(HERE / ('links_%s.json' % sid), 'w'), indent=0, ensure_ascii=False)
    if db: db.close()
    print(json.dumps(report, indent=1))
if __name__ == '__main__':
    main()
