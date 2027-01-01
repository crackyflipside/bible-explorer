"""Step B of the one-time build: ESV-derived layer -> data-private/ontology-esv.sqlite (PRIVATE; Crossway copyright, personal use).
Adds ontology tables (object, edge) next to the parsed ESV tables. Reads the open layer (data/ontology.sqlite) for entity ids."""
import json, sqlite3, bisect
from collections import defaultdict, Counter
from common import *
from build_open import DDL, W
from vocab import RELS
ATTR = 'ESV Study Bible (Crossway)'
STOP = set('''The And But For Then When Now This That These Those His Her Their There God Lord LORD He She They It In On At Of To As By From With
Also After Before See Here While Though Although If Since Because Yet So Thus Some Many Most Other Others One Two Three Four Five Seven Ten Twelve First Second Third
Such Both Each Every All No Not Or Its Our Your You We I Me My Him Them Who What Which Why How Where Jews Jew Christ Spirit Son Father Holy King Israel Israelites
Christians Christian Gentiles Gentile Old New Testament Hebrew Greek Aramaic Septuagint Note Notes Introduction Chapter Chapters Psalm Psalms Book Books Law Day Days
Lamb Word Light Life Way Truth Man Woman Men Women People Nations Church Temple Sabbath Passover Kingdom Heaven Messiah Gospel Gospels Scripture Scriptures Prophet Prophets
Apostle Apostles Judge Judges Kings Chronicles Samuel Acts Revelation Genesis Exodus Numbers Deuteronomy Leviticus Will Shall May Even Just Only Again Still Rather Indeed Perhaps Branch Star Sun Root Sceptre Wonderful Counsellor Prince Master Saviour Savior Shiloh Immanuel Emmanuel Holy Light Mother Brother Sister'''.split())

def main():
    e = connect(ESV_DB)
    for t in ['object', 'edge', 'alias', 'external_id', 'source', 'relation', 'object_type', 'run', 'lemma_verse']:
        e.execute('drop table if exists ' + t)
    e.executescript(DDL.replace('create table meta(k text primary key, v text);', ''))
    e.execute("insert into source values('src:esvsb','ESV Study Bible (Crossway, 2016 ePub)','Copyright Crossway; personal use, owner''s purchased copy',null,'ePub on the owner''s desktop','2016','esvsb.epub','979f95f69526efd145c30877baabfab22cea31880e1d37549852ea78f2251ca4','ESV Study Bible (Crossway)')")
    w = W(e)
    o = sqlite3.connect(ONTO_DB)
    vord = {r[0]: r[1] for r in sqlite3.connect(BIBLE_DB).execute('select osis, ord from verse')}
    ordv = {v: k for k, v in vord.items()}
    chap_bounds = {}
    for osis, ordn in vord.items():
        b, c, _ = osis.split('.'); k = (b, int(c)); lo, hi = chap_bounds.get(k, (ordn, ordn)); chap_bounds[k] = (min(lo, ordn), max(hi, ordn))
    def ordof(osis, end=False):
        if osis in vord: return vord[osis]
        b, c, v = osis.split('.'); k = (b, int(c))
        return chap_bounds[k][1 if end else 0] if k in chap_bounds else None
    def V(osis): return 'verse:' + osis
    # ---------- Passages: ESV pericope headings + study-note outline sections
    heads = e.execute("select osis, text, seq from esv_heading where kind='heading' order by seq").fetchall()
    bybook = defaultdict(list)
    for osis, t, seq in heads: bybook[osis.split('.')[0]].append((ordof(osis), osis, t))
    book_last = {}
    for osis, ordn in vord.items(): b = osis.split('.')[0]; book_last[b] = max(book_last.get(b, 0), ordn)
    passages = []  # (start_ord, end_ord, id, kind, level)
    for b, lst in bybook.items():
        lst.sort()
        for i, (so, osis, t) in enumerate(lst):
            eo = lst[i + 1][0] - 1 if i + 1 < len(lst) else book_last[b]
            while eo not in ordv: eo -= 1
            pid = 'passage:%s-%s' % (osis, ordv[eo]); passages.append((so, eo, pid, 'pericope', 9))
            w.obj(pid, 'Passage', t, 'pericope', {'start': osis, 'end': ordv[eo]}, source='src:esvsb', method='rule')
            w.edge(pid, 'part_of', 'book:' + b, 'src:esvsb', method='rule', ref=osis, ref_end=ordv[eo])
    for nid, st, en, lvl, title in e.execute("select id, start_osis, end_osis, level, title from study_note where kind='outline'"):
        so, eo = ordof(st), ordof(en, True)
        if so is None or eo is None: continue
        pid = 'passage:%s-%s' % (st, ordv.get(eo, en))
        if pid in {p[2] for p in passages[-50:]}: continue
        passages.append((so, eo, pid, 'outline', lvl))
        w.obj(pid, 'Passage', title or '', 'outline-%d' % lvl, {'start': st, 'end': ordv.get(eo, en), 'from_note': nid}, source='src:esvsb', method='rule')
        w.edge(pid, 'derived_from_note', nid, 'src:esvsb', method='rule', attribution=ATTR)
    # nesting: each passage part_of the smallest strictly larger outline passage containing it
    outl = sorted([p for p in passages if p[3] == 'outline'], key=lambda p: p[1] - p[0])
    for p in passages:
        for q in outl:
            if q[2] != p[2] and q[0] <= p[0] and p[1] <= q[1] and (q[1] - q[0]) > (p[1] - p[0]):
                w.edge(p[2], 'part_of', q[2], 'src:esvsb', method='rule'); break
    # ---------- Study notes, articles, media as objects
    for nid, st, en, kind, lvl, book, title in e.execute('select id, start_osis, end_osis, kind, level, book, title from study_note'):
        w.obj(nid, 'StudyNote', title or ('Note on %s' % st if st == en else 'Note on %s–%s' % (st, en)), kind, {'start': st, 'end': en}, source='src:esvsb', method='open-data import')
        w.edge(nid, 'about', V(st), 'src:esvsb', ref=st, ref_end=en, attribution=ATTR)
    for nid, a, b, lab in e.execute('select * from note_link'):
        w.edge(nid, 'cites', V(a), 'src:esvsb', ref=a, ref_end=b, attribution=ATTR)
    for aid, kind, book, title, f in e.execute('select * from article'):
        w.obj(aid, 'Article', title, kind, {'book': book}, source='src:esvsb')
        if book: w.edge(aid, 'about', 'book:' + book, 'src:esvsb', attribution=ATTR)
    for sid, a, b, lab in e.execute('select * from article_link'):
        w.edge(sid.split('#')[0], 'cites', V(a), 'src:esvsb', ref=a, ref_end=b, attribution=ATTR, note=sid)
    for mid, kind, title, era, cap, tab, img, book, anchor in e.execute('select id, kind, title, era, caption, table_text, image, book, anchor_osis from media'):
        w.obj(mid, 'Media', title, kind, {'image': img, 'era': era, 'book': book, 'anchor': anchor, 'has_table': bool(tab)}, source='src:esvsb')
        if anchor: w.edge(mid, 'about', V(anchor), 'src:esvsb', ref=anchor, attribution=ATTR)
        elif book: w.edge(mid, 'about', 'book:' + book, 'src:esvsb', attribution=ATTR)
    for mid, a, b, lab in e.execute('select * from media_link'):
        w.edge(mid, 'cites', V(a), 'src:esvsb', ref=a, ref_end=b, attribution=ATTR)
    # ---------- ESV cross references (reified)
    for xid, f, a, b, lab in e.execute('select * from esv_xref'):
        w.edge(V(f), 'cross_references', V(a), 'src:esvsb', ref=f, attribution='ESV cross-reference system (Crossway)', props={'to_end': b}, id='xref:esv:%s:%s' % (xid[3:], h(a, b, n=6)))
    # ---------- OT quotations in the NT (ESV SB chart, adapted from NA27/UBS4)
    import re, zipfile
    z = zipfile.ZipFile(PRIV / 'esvsb.epub'); s = z.read('OEBPS/Text/d282.resources.xhtml').decode()
    from esv_parse import link_refs
    nq = 0
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', s, re.S):
        tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
        if len(tds) < 2: continue
        lxx = 'LXX' in tds[0]
        for ot in link_refs(tds[0]):
            for nt in link_refs(tds[1]):
                w.edge(V(nt[0]), 'quotes', V(ot[0]), 'src:esvsb', method='rule', conf=0.95, ref=nt[0], ref_end=nt[1],
                       attribution='ESV Study Bible chart "Old Testament Passages Cited in the New Testament" (adapted from NA27/UBS4)', props={'ot_end': ot[1], 'lxx': lxx}); nq += 1
    # ---------- Entity resolution over notes and captions (gazetteer + verse-range co-occurrence)
    ent_ord = defaultdict(list); names = defaultdict(set); label = {}
    for oid, typ, lab in o.execute("select id, type, label from object where type in ('Person','Place','Group')"):
        label[oid] = lab
        base = re.sub(r'\s*\(.*\)$', '', lab).strip()
        if base: names[base].add(oid)
    for oid, nm in o.execute("select object_id, name from alias"):
        if nm and nm[0].isupper() and len(nm) > 2: names[nm].add(oid)
    for src, ref in o.execute("select src, ref_start from edge where rel in ('occurs_in','described_in') and (src like 'person:%' or src like 'place:%' or src like 'group:%')"):
        if ref in vord: ent_ord[src].append(vord[ref])
    for k in ent_ord: ent_ord[k].sort()
    nm_re = re.compile(r"\b([A-Z][a-z’']+(?:[- ][A-Z][a-z’']+)?)\b")
    FIXED = {'Jesus': 'person:jesus-christ'}   # Theographic lists "Jesus" as a KJV alias of Joshua; in notes it means Christ
    def resolve(name, lo, hi):
        if name in FIXED: return FIXED[name], 0.85
        cands = names.get(name)
        if not cands: return None, 0
        hits = []
        for c in cands:
            lst = ent_ord.get(c, []); i = bisect.bisect_left(lst, lo); n = bisect.bisect_right(lst, hi) - i
            if n: hits.append((n, len(lst), c))
        if not hits: return None, 0
        hits.sort(reverse=True)
        if len(hits) == 1: return hits[0][2], 0.85
        return hits[0][2], 0.6 if hits[0][0] > hits[1][0] else 0
    def mention_pass(rows, rel='mentions'):
        n = 0
        for oid, text, st, en in rows:
            if not text or not st: continue
            lo, hi = ordof(st), ordof(en or st, True)
            if lo is None or hi is None: continue
            b, c = st.split('.')[:2]; lo = min(lo, chap_bounds[(b, int(c))][0]); b2, c2 = (en or st).split('.')[:2]; hi = max(hi, chap_bounds.get((b2, int(c2)), (hi, hi))[1])
            seen = set()
            for m in nm_re.finditer(text):
                nm = m.group(1)
                if nm in STOP or nm in seen: continue
                seen.add(nm)
                ent, conf = resolve(nm, lo, hi)
                if not ent and ' ' in nm or '-' in nm and not ent:
                    for part in re.split(r'[- ]', nm):
                        if part not in STOP and part not in seen:
                            seen.add(part); ent, conf = resolve(part, lo, hi)
                            if ent and conf: w.edge(oid, rel, ent, 'src:esvsb', method='rule', conf=conf, ref=st, ref_end=en, note='name "%s" + verse-range co-occurrence' % part); n += 1
                    continue
                if ent and conf: w.edge(oid, rel, ent, 'src:esvsb', method='rule', conf=conf, ref=st, ref_end=en, note='name "%s" + verse-range co-occurrence' % nm); n += 1
        return n
    nm1 = mention_pass(e.execute('select id, text, start_osis, end_osis from study_note').fetchall())
    mrows = []
    for mid, title, cap, anchor in e.execute('select id, title, caption, anchor_osis from media'):
        links = e.execute('select min(to_start), max(to_end) from media_link where media_id=?', (mid,)).fetchone()
        st = anchor or links[0]; en = links[1] if links[1] and links[0] else st
        if st and en and ordof(st) and ordof(en, True) and ordof(en, True) < ordof(st): en = st
        mrows.append((mid, (title or '') + '. ' + (cap or ''), st, en))
    nm2 = mention_pass([r for r in mrows], rel='depicts')
    # ---------- History-of-Salvation typology candidates (attributed interpretation)
    npre = 0
    for nid, st, text in e.execute("select id, start_osis, text from study_note where kind='history_of_salvation'"):
        if not re.search(r'prefigur|foreshadow|anticipat|points? (forward|ahead)|typ(e|ology)|fulfil', text, re.I): continue
        for (a, b) in e.execute('select to_start, to_end from note_link where note_id=?', (nid,)).fetchall():
            if a.split('.')[0] in OSIS[39:] and st.split('.')[0] in OSIS[:39]:
                w.edge(V(st), 'prefigures', V(a), 'src:esvsb', method='rule', conf=0.5, ref=st, ref_end=b, attribution='ESV Study Bible, "History of Salvation in the Old Testament" notes (interpretation)', note=nid); npre += 1
    e.commit()
    print('objects', e.execute('select type, subtype is not null, count(*) from object group by type').fetchall())
    print('edges', dict(w.ec)); print('note mentions', nm1, 'media depicts', nm2, 'quotes', nq, 'prefigures', npre)

if __name__ == '__main__': main()
