#!/usr/bin/env python3
"""Build data/reference.sqlite (open data only): public-domain Bible dictionaries (CrossWire SWORD modules, pinned by sha256 in data-src/ref/SHA256SUMS),
links from their entries to ontology entities, and Wikipedia links (ontology/wiki/wiki_links.json from fetch_candidates.py + decide.py).
Every link row carries method, confidence and evidence. Reads data/ontology.sqlite and data/geo.sqlite read-only. No ESV text.
Run: python3 ontology/ref_build.py   (about 1 minute)"""
import collections, zlib, hashlib, json, re, sqlite3, sys, time, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'ontology'))
import ref_dicts as D
VERSION = 'ref-1.0.0'; OUT = ROOT / 'data' / 'reference.sqlite'
LIC = 'Public domain'
SRC_TEXT = {
 'easton': ("Easton's Bible Dictionary (M. G. Easton, Illustrated Bible Dictionary, 3rd ed., Thomas Nelson, 1897)", 'Public domain (1897). CrossWire SWORD module Easton 2.0.1, text source CCEL.', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=Easton'),
 'smith': ("Smith's Bible Dictionary (William Smith, 1884 ed.)", 'Public domain (1863/1884). CrossWire SWORD module Smith 1.3.', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=Smith'),
 'isbe': ('International Standard Bible Encyclopedia (James Orr, ed., 1915)', 'Public domain (1915). CrossWire SWORD module ISBE 2.2.', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=ISBE'),
 'hitchcock': ("Hitchcock's Bible Names Dictionary (Roswell D. Hitchcock, 1869)", 'Public domain (1869). CrossWire SWORD module Hitchcock 2.0, text source CCEL. Name meanings are traditional etymologies, many now doubtful.', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=Hitchcock'),
 'nave': ("Nave's Topical Bible (Orville J. Nave, 1905)", 'Public domain (1905). CrossWire SWORD module Nave 3.0, text source CCEL.', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=Nave'),
 'torrey': ("Torrey's New Topical Textbook (R. A. Torrey, 1897)", 'Public domain (the SWORD module notes that the reprint carries no copyright notice and the original is out of copyright). CrossWire SWORD module Torrey 1.3 (628 topics).', 'https://www.crosswire.org/sword/modules/ModInfo.jsp?modName=Torrey'),
}
def sha(p):
    h = hashlib.sha256(); h.update(open(p, 'rb').read()); return h.hexdigest()
def norm(s):
    s = s.lower().replace("'s ", ' ').replace('’', "'")
    s = re.sub(r'\([^)]*\)', ' ', s); s = re.sub(r'\b(the|a|an)\b', ' ', s); s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
def full(s):    # keep the bracketed qualifier as words: "Mary (Mother of Jesus)" -> "mary mother of jesus"
    s = re.sub(r'\s+\d+$', '', s.lower()); s = re.sub(r'[()]', ' ', s); s = re.sub(r'\b(the|a|an)\b', ' ', s); s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
PERSON = re.compile(r'\b(son of|daughter of|father of|mother of|brother of|wife of|husband of|the son|a son|the daughter|his wife|his son|was born|he was|she was|prophet|priest|king of|apostle|a man|a woman|grandson|descendant|disciple|governor|levite|a levite)\b', re.I)
PLACE = re.compile(r'\b(city|town|village|mountain|mount\b|river|valley|region|district|country|plain|island|sea of|lake|wilderness|desert|a place|situated|miles (north|south|east|west)|province|brook|well of|spring|port|harbour|haven|hill|ridge|fortress|gate of|stronghold)\b', re.I)
def guess_type(text, n=350):
    t = text[:n]; p, q = len(PERSON.findall(t)), len(PLACE.findall(t))
    return 'Person' if p > q else 'Place' if q > p else None
def main():
    t0 = time.time(); onto = sqlite3.connect(f'file:{ROOT}/data/ontology.sqlite?mode=ro', uri=True); onto.row_factory = sqlite3.Row
    cnt = collections.Counter()
    for r in onto.execute("select src,count(*) n from edge where rel in ('occurs_in','described_in') group by 1"): cnt[r['src']] = r['n']
    objs = {r['id']: (r['type'], r['label']) for r in onto.execute("select id,type,label from object where type in ('Person','Place','Group','Theme','Event','Covenant','Prophecy')")}
    aliases = collections.defaultdict(set)
    for r in onto.execute("select object_id,name from alias"):
        if r['object_id'] in objs: aliases[r['object_id']].add(r['name'])
    # key indexes
    k_base = collections.defaultdict(list); k_full = collections.defaultdict(list); via_alias = set()
    for i, (t, l) in objs.items():
        if '(' in l or sum(1 for j, (t2, l2) in objs.items() if t2 == t and l2.lower() == l.lower()) == 1: k_full[full(l)].append(i)
        k_base[norm(re.sub(r'\s+\d+$', '', l))].append(i)
        for a in aliases[i]:
            if norm(a) != norm(l):
                if i not in k_base[norm(a)]: k_base[norm(a)].append(i); via_alias.add((norm(a), i))
    tmp = OUT.with_suffix('.sqlite.part')
    if tmp.exists(): tmp.unlink()
    db = sqlite3.connect(tmp)
    db.executescript('''
      create table meta(k text primary key, v text);
      create table source(id text primary key, name text, kind text, author text, year int, license text, url text, about text, version text, file text, sha256 text, attribution text, label text, n_entries int, n_refs int, n_linked_entities int);
      create table entry(id integer primary key, source_id text, key text, title text, html blob, n_refs int, guess text);
      create table entry_ref(entry_id int, osis text, book text, chapter int, verse int);
      create table entity(id text primary key, type text, label text, mentions int);
      create table entry_link(entry_id int, object_id text, method text, confidence real, evidence text);
      create table wiki_link(object_id text primary key, title text, qid text, url text, kind text, method text, confidence real, source_id text, evidence text, checked text);
      create virtual table entry_fts using fts5(title, text, content='', tokenize='porter unicode61');
    ''')
    ents_linked = set(); links = []; entry_rows = {}
    cur = json.load(open(ROOT / 'ontology' / 'ref' / 'curated_entry_links.json')) if (ROOT / 'ontology' / 'ref' / 'curated_entry_links.json').exists() else {'links': [], 'reject': []}
    cur_map = collections.defaultdict(list); rej = set()
    for src, key, oid, *rest in cur['links']: cur_map[(src, key)].append((oid, rest[0] if rest else ''))
    for src, key, oid in cur['reject']: rej.add((src, key.lower() if src == '*' else key, oid))
    eid = 0; stats = {}
    for mid, (drv, base, kind, name, author, year) in D.MODS.items():
        entries = D.load(mid); n_refs = 0; nlinked = set(); nl_entries = 0
        zp = ROOT / 'data-src' / 'ref' / D.ZIPS[mid]
        conf = (D.X / D.CONF[mid]).read_text(encoding='utf-8', errors='replace'); ver = re.search(r'^Version=(.*)$', conf, re.M).group(1).strip()
        seen_keys = collections.Counter()
        for e in entries:
            eid += 1; seen_keys[e['key']] += 1
            g = guess_type(e['text'], 100 if mid == 'nave' else 350) if (kind in ('dictionary', 'encyclopedia') or mid == 'nave') else None
            db.execute('insert into entry values (?,?,?,?,?,?,?)', (eid, mid, e['key'], e['title'], zlib.compress(e['html'].encode('utf-8'), 9), len(e['refs']), g))
            db.execute('insert into entry_fts(rowid,title,text) values (?,?,?)', (eid, e['title'], e['text']))
            seen = set()
            for b, c, v in e['refs']:
                if (b, c, v) in seen: continue
                seen.add((b, c, v)); db.execute('insert into entry_ref values (?,?,?,?,?)', (eid, '%s.%d.%d' % (b, c, v), b, c, v))
            n_refs += len(seen)
            # ---- link to ontology entities
            cand = []     # (object_id, method, confidence, evidence)
            for oid, why in cur_map.get((mid, e['key']), []):
                if oid in objs: cand.append((oid, 'grok_match', 0.9, why or 'Checked by hand: the entry is about this person/place/group, not a namesake'))
            if not cand:
                tk = norm(e['title'] if mid != 'smith' else e['title']); fk = full(e['title'])
                redirect = kind != 'names' and bool(re.match(r'^\s*(→\s*)?(see|same as|=)\b', e['text'][:30], re.I) or e['text'].lstrip().startswith(('=', '→ See', '→ see')))
                ex = [i for i in k_full.get(fk, []) if not (g and objs[i][0] in ('Person', 'Place') and objs[i][0] != g)]
                if redirect: ex = []
                if kind == 'names' and re.search(r"\((?:[^)]*\b(?:daughter|son|wife|father|brother|sister|king|priest|mother)\b[^)]*)\)\s*$", e['text'].strip()): ex = []; redirect = True   # a homograph (e.g. Noah, Zelophehad's daughter): not the entity of the same label
                if ex: cand = [(i, 'name_match', 0.9 if len(ex) == 1 else 0.7, 'entry title equals the full ontology label "%s"' % objs[i][1]) for i in ex]
                else:
                    bs = [] if redirect else k_base.get(tk, [])
                    if kind == 'names': bs = [i for i in bs if (tk, i) not in via_alias]   # a name meaning belongs to that exact name, not to an alternate name of the entity
                    if bs:
                        # filter by the entry kind and type cues
                        if kind == 'names': pick = bs; conf, how = 0.85, 'name meaning applies to the name, whoever bears it'
                        else:
                            tg = g
                            same = [i for i in bs if objs[i][0] == tg] if tg else bs
                            pick = same or ([] if tg else bs)
                            if tg and not same: pick = []
                            conf, how = 0.8, 'entry title equals the name' + (' (type cue: %s)' % tg if tg else '')
                        # a bare name shared by several ontology entities of that type: dictionary entry cannot be tied to one person -> only link when the top namesake dominates
                        types = collections.defaultdict(list)
                        for i in pick: types[objs[i][0]].append(i)
                        for t, lst in types.items():
                            lst = [i for i in lst if (tk, i) not in via_alias or re.search(r'\b' + re.escape(re.sub(r'\s*\([^)]*\)|\s+\d+$', '', objs[i][1]).strip()) + r'\b', e['text'], re.I)]   # an alternate-name match must be confirmed by the entry naming the entity
                            if not lst: continue
                            if all((tk, i) in via_alias for i in lst): conf, how = min(conf, 0.6), how + '; matched an alternate name of the entity, so the entry may be about someone else'
                            if kind == 'names': cand += [(i, 'name_match', conf, how) for i in lst]
                            elif len(lst) == 1: cand.append((lst[0], 'name_match', conf if t not in ('Person', 'Place') or not re.search(r'\(|\s\d+$', objs[lst[0]][1]) else 0.6, how + ('; the ontology label has a qualifier, so this may be one of several namesakes' if re.search(r'\(|\s\d+$', objs[lst[0]][1]) else '')))
                            else:
                                srt = sorted(lst, key=lambda i: -cnt[i])
                                if cnt[srt[0]] >= 5 * max(cnt[srt[1]], 1) and cnt[srt[0]] >= 20: cand.append((srt[0], 'name_match', 0.55, how + '; several namesakes: linked to the most-mentioned one (%d vs %d verses)' % (cnt[srt[0]], cnt[srt[1]])))
            tb = re.sub(r'\s*\(\d+\)$', '', re.sub(r'[;.]\s*$', '', e['title'].strip())).lower()
            if mid == 'torrey': cand = [c for c in cand if c[1] == 'grok_match' or (objs[c[0]][0] != 'Person' and (objs[c[0]][0] != 'Place' or cnt[c[0]] >= 30))]   # Torrey headings are topics and groups, not individuals (e.g. 'Ephod, the' is the garment)
            cand = [c for c in cand if (mid, e['key'], c[0]) not in rej and ('*', tb, c[0]) not in rej]
            for oid, method, cf, ev in cand:
                db.execute('insert into entry_link values (?,?,?,?,?)', (eid, oid, method, cf, ev)); ents_linked.add(oid); nlinked.add(oid)
            if cand: nl_entries += 1
        att = '%s, %s. Public domain; digitised for the CrossWire Bible Society SWORD Project.' % (SRC_TEXT[mid][0], 'text from a 19th/early 20th-century reference work')
        label = 'A %s reference work (%d). Its statements are the author\'s views and dated scholarship, not settled fact; read them as interpretation.' % ('19th-century' if year < 1900 else 'early 20th-century', year)
        db.execute('insert into source values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (mid, SRC_TEXT[mid][0], kind, author, year, LIC, SRC_TEXT[mid][2], SRC_TEXT[mid][1], ver, D.ZIPS[mid], sha(zp), att, label, len(entries), n_refs, len(nlinked)))
        stats[mid] = {'entries': len(entries), 'entries_linked': nl_entries, 'entities_linked': len(nlinked), 'refs': n_refs}
    # ---- Wikipedia links
    wl = json.load(open(ROOT / 'ontology' / 'wiki' / 'wiki_links.json')) if (ROOT / 'ontology' / 'wiki' / 'wiki_links.json').exists() else []
    import urllib.parse
    for w in wl:
        if w['object_id'] not in objs: continue
        url = 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(w['title'].replace(' ', '_'), safe="()_,'!*-.:")
        db.execute('insert or replace into wiki_link values (?,?,?,?,?,?,?,?,?,?)', (w['object_id'], w['title'], w['qid'], url, w['kind'], w['method'], w['confidence'], w['source_id'], w['evidence'], '2026-12-08'))
        ents_linked.add(w['object_id'])
    for i in ents_linked:
        t, l = objs[i]; db.execute('insert into entity values (?,?,?,?)', (i, t, l, cnt[i]))
    db.executescript('''create index er_o on entry_ref(osis); create index er_e on entry_ref(entry_id); create index e_s on entry(source_id, key); create index el_o on entry_link(object_id); create index el_e on entry_link(entry_id);''')
    # sources for links
    db.execute("insert or ignore into source(id,name,kind,license,url,about,version,attribution,label) values ('src:grok-wiki-match','Grok name matching to Wikipedia titles','link','n/a (links only)','','Candidate titles looked up through the Wikipedia/Wikidata APIs (metadata only), checked by the build assistant against the short description and intro, then spot-checked.', '%s','Wikipedia links chosen by Grok name matching (method grok_match, with confidence).','')" % VERSION)
    for sid, nm, lic, url in (('src:wikipedia', 'Wikipedia (English), read on demand in the app', 'CC BY-SA 4.0 (text); fetched one article at a time through the Wikipedia REST API with a descriptive User-Agent; cached locally; no bulk download', 'https://en.wikipedia.org/'), ('src:wikidata', 'Wikidata (QIDs and English sitelinks via OpenBible.info and the Wikidata API)', 'CC0', 'https://www.wikidata.org/')):
        db.execute("insert or ignore into source(id,name,kind,license,url,about,version,attribution,label) values (?,?,?,?,?,?,?,?,?)", (sid, nm, 'link', lic, url, nm, '2026-12-08', nm, ''))
    cov = {'dictionaries': stats, 'wikipedia': {t: sum(1 for w in wl if w['object_type'] == t) for t in sorted({w['object_type'] for w in wl})}, 'wikipedia_total': len(wl),
           'wikipedia_methods': dict(collections.Counter(w['method'] for w in wl))}
    db.execute('insert into meta values (?,?)', ('version', VERSION)); db.execute('insert into meta values (?,?)', ('built', time.strftime('%Y-%m-%dT%H:%M:%S%z')))
    db.execute('insert into meta values (?,?)', ('coverage', json.dumps(cov))); db.execute('insert into meta values (?,?)', ('note', 'Open data only (public-domain dictionaries, Wikipedia titles); no ESV material. Rebuild: python3 ontology/ref_build.py'))
    db.commit(); db.execute('vacuum'); db.close(); os.replace(tmp, OUT)
    (ROOT / 'ontology' / 'ref' / 'coverage.json').write_text(json.dumps(cov, indent=1))
    print(json.dumps(cov, indent=1)); print('built %s in %.0fs, %.1f MB' % (OUT, time.time() - t0, OUT.stat().st_size / 1e6))
main()
