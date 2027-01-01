"""Step A of the one-time build: open-data layer -> data/ontology.sqlite (no ESV content here)."""
import json, sqlite3
from collections import defaultdict, Counter
from common import *
from vocab import TYPES, RELS

TG = SRC / 'theographic-bible-metadata-4886c5adb73e2237463cc35d3e97cb4a8614fabd' / 'json'
OBG = SRC / 'Bible-Geocoding-Data-7eb18a5ee62f27b9b93bd6689ea272d76dd23b8f' / 'data'
DDL = '''
create table meta(k text primary key, v text);
create table source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
create table object_type(type text primary key, id_pattern text);
create table relation(rel text primary key, domain text, range text, inverse text, meaning text);
create table object(id text primary key, type text not null, label text, subtype text, props text, source_id text, method text, confidence real, version text);
create table alias(object_id text, name text, source_id text);
create table external_id(object_id text, scheme text, value text);
create table edge(id text primary key, src text not null, rel text not null, dst text not null, ref_start text, ref_end text,
  source_id text, method text, confidence real, version text, attribution text, note text, props text);
create table lemma_verse(lemma_id text, osis text, n int, primary key(lemma_id, osis)) without rowid;
create table run(id text primary key, kind text, books text, items_in int, items_ok int, items_rejected int, prompt_file text, output_file text, created text);
'''
class W:
    def __init__(s, db): s.db = db; s.ec = Counter(); s.seen = set()
    def obj(s, id, type, label, subtype=None, props=None, source='src:theographic', method='open-data import', conf=1.0):
        s.db.execute('insert or replace into object values(?,?,?,?,?,?,?,?,?)', (id, type, label, subtype, json.dumps(props, ensure_ascii=False) if props else None, source, method, conf, BUILD_VERSION))
    def edge(s, src, rel, dst, source, method='open-data import', conf=1.0, ref=None, ref_end=None, attribution=None, note=None, props=None, id=None):
        assert rel in RELS, rel
        id = id or 'e:' + h(src, rel, dst, source, ref or '', n=14)
        if id in s.seen: return
        s.seen.add(id); s.ec[rel] += 1
        s.db.execute('insert into edge values(?,?,?,?,?,?,?,?,?,?,?,?,?)', (id, src, rel, dst, ref, ref_end or ref, source, method, conf, BUILD_VERSION, attribution, note, json.dumps(props) if props else None))

def main():
    if ONTO_DB.exists(): ONTO_DB.unlink()
    db = connect(ONTO_DB); db.executescript(DDL); w = W(db)
    bib = sqlite3.connect(BIBLE_DB)
    db.executemany('insert into meta values(?,?)', [('build', BUILD_VERSION), ('built', '2026-12-08'), ('note', 'Open-data layer. No ESV text. ESV-derived objects live in data-private/ontology-esv.sqlite.')])
    for r in bib.execute('select * from source'): db.execute('insert into source values(?,?,?,?,?,?,?,?,?)', r)
    db.executemany('insert into source values(?,?,?,?,?,?,?,?,?)', [
      ('src:onto-rules', 'Bible Explorer ontology rules (deterministic)', 'project-internal', None, 'ontology/*.py rules over the open sources', BUILD_VERSION, None, None, 'Derived by rule; see ontology/README.md'),
      ('src:grok-extraction', 'Grok extraction (Bible Explorer one-time build)', 'project-internal', None, 'Structured items authored by Grok in batches; prompts and outputs in ontology/runs/', BUILD_VERSION, None, None, 'Machine extraction (Grok); interpretation-level, check against the verse text'),
    ])
    db.executemany('insert into object_type values(?,?)', TYPES.items())
    db.executemany('insert into relation values(?,?,?,?,?)', [(k,) + v for k, v in RELS.items()])
    # ---- Books, chapters, verses
    for osis, ord_, name, test, nch, nv in bib.execute('select osis, ord, name, testament, chapters, verses from book order by ord'):
        w.obj('book:' + osis, 'Book', name, test, {'ord': ord_, 'chapters': nch, 'verses': nv}, source='src:kjv-ebible')
    chap = set()
    for osis, book, c, v, ordn, kjv in bib.execute('select osis, book, chapter, verse, ord, kjv from verse order by ord'):
        ch = 'chapter:%s.%d' % (book, c)
        if ch not in chap:
            chap.add(ch); w.obj(ch, 'Chapter', '%s %d' % (BY_OSIS[book][2], c), None, {'book': book, 'chapter': c}, source='src:kjv-ebible')
            w.edge(ch, 'part_of', 'book:' + book, 'src:kjv-ebible')
        w.obj('verse:' + osis, 'Verse', '%s %d:%d' % (BY_OSIS[book][2], c, v), None if kjv else 'non-kjv-numbering', {'ord': ordn}, source='src:kjv-ebible')
    w.obj('verse:3John.1.15', 'Verse', '3 John 1:15', 'non-kjv-numbering', {'note': 'WEB/ESV split KJV 3 John 1:14 into 14-15'}, source='src:web-ebible')
    # chapter-level passages in the open layer (pericopes from ESV headings live in the private db)
    # ---- Lemmas + lemma_verse (materialised occurs_in for Lemma)
    for id_, strong, lang, lemma, tr, morph, gloss, df, sid in bib.execute('select * from lemma'):
        w.obj('lemma:' + strong, 'Lemma', '%s %s (%s)' % (strong, lemma, gloss), lang, {'lemma': lemma, 'translit': tr, 'morph': morph, 'gloss': gloss}, source=sid)
    db.executemany('insert into lemma_verse values(?,?,?)', (('lemma:' + s, o, n) for s, o, n in bib.execute('select strong, osis, count(*) from word where strong is not null group by strong, osis')))
    # ---- Cross references (reified, OpenBible)
    for i, f, a, b, votes, sid in bib.execute('select * from xref'):
        db.execute('insert into edge values(?,?,?,?,?,?,?,?,?,?,?,?,?)', ('xref:ob:%d' % i, 'verse:' + f, 'cross_references', 'verse:' + a, f, f, sid, 'open-data import', round(min(1.0, max(0.05, (votes or 0) / 50)), 3), BUILD_VERSION, 'OpenBible.info (CC BY)', None, json.dumps({'to_end': b, 'votes': votes})))
        w.ec['cross_references'] += 1
    # ---- Theographic
    vrec = {r['id']: r['fields']['osisRef'] for r in json.load(open(TG / 'verses.json'))}
    people = json.load(open(TG / 'people.json')); places = json.load(open(TG / 'places.json'))
    events = json.load(open(TG / 'events.json')); groups = json.load(open(TG / 'peopleGroups.json'))
    rid = {}
    def assign(recs, prefix, title_key, num_key):
        cnt = Counter(slug(r['fields'][title_key]) for r in recs)
        for r in recs:
            s = slug(r['fields'][title_key]) or 'x'
            rid[r['id']] = '%s:%s' % (prefix, s if cnt[s] == 1 else '%s-%s' % (s, r['fields'][num_key]))
    assign(people, 'person', 'displayTitle', 'personID'); assign(places, 'place', 'displayTitle', 'placeID')
    assign(events, 'event', 'title', 'eventID')
    for g in groups: rid[g['id']] = 'group:' + slug(g['fields']['groupName'])
    for r in people:
        f = r['fields']; i = rid[r['id']]
        props = {k: f.get(k) for k in ('gender', 'birthYear', 'deathYear', 'minYear', 'maxYear', 'surname', 'isProperName') if f.get(k) is not None}
        if f.get('birthYear') or f.get('deathYear'): props['dates_note'] = 'Theographic chronology (one reconstruction; not a consensus date)'
        w.obj(i, 'Person', f['displayTitle'], f.get('gender'), props)
        db.execute('insert into external_id values(?,?,?)', (i, 'theographic', f['slug']))
        for al in (f.get('alsoCalled') or '').split(','):
            if al.strip(): db.execute('insert into alias values(?,?,?)', (i, al.strip(), 'src:theographic'))
        db.execute('insert into alias values(?,?,?)', (i, f['name'], 'src:theographic'))
        for k in ('father', 'mother'):
            for p in f.get(k, []): w.edge(rid[p], 'parent_of', i, 'src:theographic', props={'role': k})
        for p in f.get('partners', []): a, b = sorted([i, rid[p]]); w.edge(a, 'spouse_of', b, 'src:theographic')
        for k in ('siblings', 'halfSiblingsSameMother', 'halfSiblingsSameFather'):
            for p in f.get(k, []): a, b = sorted([i, rid[p]]); w.edge(a, 'sibling_of', b, 'src:theographic', props=None if k == 'siblings' else {'half': k})
        for g in f.get('memberOf', []): w.edge(i, 'member_of', rid[g], 'src:theographic')
        for p in f.get('birthPlace', []): w.edge(i, 'born_at', rid[p], 'src:theographic')
        for p in f.get('deathPlace', []): w.edge(i, 'died_at', rid[p], 'src:theographic')
        for v in f.get('verses', []): w.edge(i, 'occurs_in', 'verse:' + vrec[v], 'src:theographic', ref=vrec[v])
    chapid = {r['id']: r['fields']['osisRef'] for r in json.load(open(TG / 'chapters.json'))}
    for r in people:
        for c in r['fields'].get('chaptersWritten', []): w.edge(rid[r['id']], 'author_of', 'chapter:' + chapid[c], 'src:theographic', conf=0.7, note='traditional attribution per Theographic')
    # ---- OpenBible geocoding (ancient places), merged with Theographic places
    anc = {}
    for l in open(OBG / 'ancient.jsonl'):
        a = json.loads(l); anc[a['id']] = a
    tg_by_ob = {}
    for r in places:
        u = r['fields'].get('openBibleUri') or ''
        if '/ancient/' in u: tg_by_ob.setdefault(u.rsplit('/', 1)[1], []).append(r)
    for r in places:
        f = r['fields']; i = rid[r['id']]
        props = {k: f.get(k) for k in ('featureType', 'featureSubType', 'latitude', 'longitude', 'precision', 'comment', 'kjvName', 'esvName') if f.get(k)}
        ob = (f.get('openBibleUri') or '').rsplit('/', 1)[-1] if '/ancient/' in (f.get('openBibleUri') or '') else None
        if ob and ob in anc:
            a = anc[ob]; best = (a.get('identifications') or [{}])[0]; res = (best.get('resolutions') or [{}])[0]
            props['openbible'] = {'id': ob, 'best_identification': re.sub('<[^>]+>', '', best.get('description', '')), 'lonlat': res.get('lonlat'),
                                  'confidence_score': (best.get('score') or {}).get('time_total'), 'types': a.get('types')}
            db.execute('insert into external_id values(?,?,?)', (i, 'openbible', ob))
        w.obj(i, 'Place', f['displayTitle'], f.get('featureType'), props)
        db.execute('insert into external_id values(?,?,?)', (i, 'theographic', f['slug']))
        for v in f.get('verses', []): w.edge(i, 'occurs_in', 'verse:' + vrec[v], 'src:theographic', ref=vrec[v])
        for p in f.get('partOf', []): w.edge(i, 'part_of', rid[p], 'src:theographic')
        for p in f.get('canonicalPlace', []) if isinstance(f.get('canonicalPlace'), list) else []:
            if rid[p] != i: w.edge(i, 'same_as', rid[p], 'src:theographic', conf=0.9, note='Theographic canonicalPlace', props={'reversible': True})
        for p in f.get('near', []) or []: w.edge(i, 'located_at', rid[p], 'src:theographic', conf=0.6, note='near')
    taken = set(rid.values())
    for ob, a in anc.items():
        osises = [v['osis'] for v in a.get('verses', [])]
        if ob in tg_by_ob:
            pid = rid[tg_by_ob[ob][0]['id']]
            for o in osises: w.edge(pid, 'occurs_in', 'verse:' + o, 'src:openbible-geo', ref=o)
            continue
        s = 'place:' + slug(a['friendly_id']); pid = s if s not in taken else s + '-' + ob
        taken.add(pid); best = (a.get('identifications') or [{}])[0]; res = (best.get('resolutions') or [{}])[0]
        w.obj(pid, 'Place', a['friendly_id'], ','.join(a.get('types') or []), {'openbible': {'id': ob, 'best_identification': re.sub('<[^>]+>', '', best.get('description', '')), 'lonlat': res.get('lonlat'), 'confidence_score': (best.get('score') or {}).get('time_total')}}, source='src:openbible-geo')
        db.execute('insert into external_id values(?,?,?)', (pid, 'openbible', ob))
        for o in osises: w.edge(pid, 'occurs_in', 'verse:' + o, 'src:openbible-geo', ref=o)
    # ---- Groups and events
    for g in groups:
        f = g['fields']; i = rid[g['id']]
        w.obj(i, 'Group', f['groupName'], None, None)
        for m in f.get('members', []): w.edge(rid[m], 'member_of', i, 'src:theographic')
        for p in f.get('partOf', []): w.edge(i, 'part_of', rid[p], 'src:theographic')
    for e in events:
        f = e['fields']; i = rid[e['id']]
        vs = sorted((vrec[v] for v in f.get('verses', [])), key=lambda o: 0)
        props = {'startDate': f.get('startDate'), 'duration': f.get('duration'), 'dates_note': 'Theographic chronology (one reconstruction)', 'notes': f.get('notes')}
        w.obj(i, 'Event', f['title'], None, {k: v for k, v in props.items() if v})
        db.execute('insert into external_id values(?,?,?)', (i, 'theographic', str(f['eventID'])))
        for v in vs: w.edge(i, 'described_in', 'verse:' + v, 'src:theographic', ref=v)
        for p in f.get('participants', []): w.edge(rid[p], 'participant_in', i, 'src:theographic')
        for p in f.get('groups', []) or []:
            if p in rid: w.edge(rid[p], 'participant_in', i, 'src:theographic')
        for p in f.get('locations', []): w.edge(i, 'occurred_at', rid[p], 'src:theographic')
        for p in f.get('predecessor', []): w.edge(i, 'follows', rid[p], 'src:theographic')
        for p in f.get('partOf', []): w.edge(i, 'part_of', rid[p], 'src:theographic')
    db.commit()
    print('objects', db.execute('select type, count(*) from object group by type').fetchall())
    print('edges', dict(w.ec))

if __name__ == '__main__': main()
