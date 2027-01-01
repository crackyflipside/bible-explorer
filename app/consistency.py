#!/usr/bin/env python3
"""BE-36 background consistency checker (Bible Explorer).
Data checks: set-based SQL over the verse spine, texts, words, cross references, ontology (open + private), study notes, note links,
media, articles, reference, commentary, places and alternate-language tables. Read-only; reports ids/refs only, never ESV or Study Bible text.
Runtime checks: the browser reports panel/passage disagreements here; they are logged and shown in the status bar.
Runs in a daemon thread at low priority: once shortly after start, then only when a data file changed, otherwise a cheap re-check every 6 hours.
CLI: python3 app/consistency.py [root] [--json out.json] [--all]"""
import sqlite3, sys, json, time, os, re, threading

def run_audit(ROOT):
    t0 = time.time(); R = []
    def ro(p): return sqlite3.connect('file:' + os.path.join(ROOT, p) + '?mode=ro', uri=True)
    c = ro('data/bible.sqlite')
    c.execute("attach ? as onto", ('file:' + os.path.join(ROOT, 'data/ontology.sqlite') + '?mode=ro',))
    priv = os.path.join(ROOT, 'data-private/ontology-esv.sqlite')
    if not os.path.exists(priv): priv = os.path.join(ROOT, 'data-private/esv.sqlite')
    HAS_PRIV = os.path.exists(priv)
    if HAS_PRIV: c.execute("attach ? as pv", ('file:' + priv + '?mode=ro',))
    for db, p in (('alt', 'data/alt.sqlite'), ('geo', 'data/geo.sqlite'), ('ref', 'data/reference.sqlite'), ('com', 'data/commentary.sqlite')):
        if os.path.exists(os.path.join(ROOT, p)): c.execute('attach ? as ' + db, ('file:' + os.path.join(ROOT, p) + '?mode=ro',))
    R = []
    def chk(cid, what, sql, severity='error', example_sql=None):
        try:
            tt = time.time(); n = c.execute(sql).fetchone()[0]
            dt = time.time() - tt
            if dt > 2: print('SLOW', cid, round(dt, 1), flush=True)
            ex = [tuple(r) for r in c.execute(example_sql or sql.replace('count(*)', '*', 1) + ' limit 4').fetchall()] if n else []
        except Exception as e:
            n, ex = -1, [str(e)]
        R.append({'id': cid, 'check': what, 'count': n, 'severity': severity if n else 'ok', 'examples': ex})
    BK = {b: '%02d' % o for b, o in c.execute('select osis, ord from book')}
    # ---- identity / spine
    chk('V1', 'verse rows whose book/chapter/verse columns disagree with the osis id', "select count(*) from verse where osis <> book || '.' || chapter || '.' || verse")
    chk('V2', 'verse rows whose book id is not in book', "select count(*) from verse v left join book b on b.osis=v.book where b.osis is null")
    chk('V3', 'book table ids not OSIS-like or duplicated names', "select count(*) from (select name from book group by name having count(*)>1)")
    chk('V4', 'verse ord not strictly increasing in canonical order', "select count(*) from (select ord, lag(ord) over (order by rowid) p from verse) where p is not null and ord <= p", 'warn')
    for t in ('KJV', 'WEB', 'ASV'):
        chk('T_' + t, f'{t} verse_text rows pointing to a missing verse', f"select count(*) from verse_text t left join verse v on v.osis=t.osis where t.translation='{t}' and v.osis is null")
    chk('T_src', 'verse_text rows without a source_id', "select count(*) from verse_text where source_id is null or source_id=''")
    chk('T_src2', 'verse_text source_id not in source', "select count(*) from verse_text t left join source s on s.id=t.source_id where s.id is null")
    chk('KJV_missing', 'verses flagged kjv=1 without KJV text (or kjv=0 with KJV text)', "select count(*) from verse v left join verse_text t on t.osis=v.osis and t.translation='KJV' where (v.kjv=1 and t.osis is null) or (v.kjv=0 and t.osis is not null)", 'warn')
    # ---- words / lemmas
    chk('W1', 'original-language word rows on a missing verse (excluding Psalm superscriptions Ps.N.0)', "select count(*) from word w left join verse v on v.osis=w.osis where v.osis is null and w.osis not like '%.0'")
    chk('W1t', 'Psalm superscription word rows stored as verse 0 (Ps.N.0: Hebrew titles, a verse id class the spine does not define)', "select count(*) from word w where w.osis like '%.0'", 'info')
    chk('W2', 'word rows whose book id is not a book', "select count(*) from word w left join book b on b.osis = substr(w.osis, 1, instr(w.osis, '.')-1) where b.osis is null")
    chk('W3', 'Hebrew word in NT or Greek word in OT', "select count(*) from word w join book b on b.osis = substr(w.osis, 1, instr(w.osis, '.')-1) where (b.testament='OT' and w.lang='grc') or (b.testament='NT' and w.lang='hbo')")
    chk('W4', 'word Strong number with no lemma row', "select count(*) from word w left join lemma l on l.strong=w.strong where w.strong is not null and w.strong<>'' and l.strong is null", 'warn')
    chk('W5', 'word rows without source_id', "select count(*) from word where source_id is null or source_id=''")
    chk('W6', 'verses with no original-language words', "select count(*) from verse v where not exists (select 1 from word w where w.osis=v.osis)", 'info')
    chk('W7', 'duplicate word positions in one verse', "select count(*) from (select osis, pos from word group by osis, pos having count(*)>1)", 'warn')
    # ---- cross references (OpenBible)
    chk('X1', 'OpenBible xref rows whose from verse is missing (not counting the ESV/WEB-only 3 John 1:15)', "select count(*) from xref x left join verse v on v.osis=x.from_osis where v.osis is null and x.from_osis not in ('3John.1.15')")
    chk('X2', 'OpenBible xref rows whose target start is missing', "select count(*) from xref x left join verse v on v.osis=x.to_start where v.osis is null")
    chk('X3', 'OpenBible xref rows whose target end is missing', "select count(*) from xref x left join verse v on v.osis=x.to_end where x.to_end is not null and v.osis is null")
    chk('X4', 'OpenBible xref ranges that run backwards', "select count(*) from xref x join verse a on a.osis=x.to_start join verse b on b.osis=x.to_end where b.ord < a.ord")
    chk('X5', 'duplicate OpenBible xrefs (same from/to)', "select count(*) from (select from_osis, to_start, to_end from xref group by 1,2,3 having count(*)>1)", 'warn')
    chk('X6', 'OpenBible xref rows without source_id', "select count(*) from xref where source_id is null or source_id=''")
    # ---- ontology open layer
    chk('O1', 'open ontology objects with unknown type (not in object_type)', "select count(*) from onto.object o left join onto.object_type t on t.type=o.type where t.type is null")
    chk('O2', 'open ontology objects without source_id', "select count(*) from onto.object where source_id is null or source_id=''")
    chk('O3', 'open ontology objects whose source_id is not in source', "select count(*) from onto.object o left join onto.source s on s.id=o.source_id where s.id is null")
    chk('O4', 'open ontology objects without method', "select count(*) from onto.object where method is null or method=''")
    chk('O5', 'open ontology edges with a relation not in the closed vocabulary', "select count(*) from onto.edge e left join onto.relation r on r.rel=e.rel where r.rel is null")
    chk('O6', 'open ontology edges without source_id / method', "select count(*) from onto.edge where source_id is null or source_id='' or method is null or method=''")
    chk('O7', 'open ontology edges whose src object is missing', "select count(*) from onto.edge e left join onto.object o on o.id=e.src where o.id is null")
    chk('O8', 'open ontology edges whose dst object is missing', "select count(*) from onto.edge e left join onto.object o on o.id=e.dst where o.id is null", 'warn', "select e.rel, e.dst, count(*) from onto.edge e left join onto.object o on o.id=e.dst where o.id is null group by 1,2 limit 6")
    chk('O9', 'open ontology Verse objects that are not verses in the spine (3 John 1:15 is declared there as non-kjv-numbering)', "select count(*) from onto.object o where o.type='Verse' and not exists (select 1 from verse v where v.osis = substr(o.id, 7)) and coalesce(o.subtype,'') <> 'non-kjv-numbering'")
    chk('O10', 'spine verses missing a Verse object in the ontology', "select count(*) from verse v where not exists (select 1 from onto.object o where o.id = 'verse:' || v.osis)", 'warn')
    chk('O11', 'ontology Chapter objects whose book id is not a book', "select count(*) from onto.object o left join book b on b.osis = substr(substr(o.id,9), 1, instr(substr(o.id,9), '.')-1) where o.type='Chapter' and b.osis is null")
    chk('O12', 'edge ref_start / ref_end pointing to a missing verse (not counting the ESV/WEB-only 3 John 1:15)', "select count(*) from onto.edge e where (e.ref_start is not null and e.ref_start<>'' and not exists (select 1 from verse v where v.osis=e.ref_start) and e.ref_start not in ('3John.1.15')) or (e.ref_end is not null and e.ref_end<>'' and not exists (select 1 from verse v where v.osis=e.ref_end) and e.ref_end not in ('3John.1.15'))")
    chk('O13', 'occurs_in edges whose verse target differs from ref_start (link and provenance disagree)', "select count(*) from onto.edge where rel='occurs_in' and ref_start is not null and dst like 'verse:%' and 'verse:'||ref_start <> dst", 'warn')
    chk('O14', 'lemma_verse rows whose lemma has no Lemma object', "select count(*) from onto.lemma_verse lv left join onto.object o on o.id=lv.lemma_id where o.id is null")
    chk('O14t', 'lemma_verse rows on Psalm superscriptions (Ps.N.0, Hebrew titles; verse id class not on the spine)', "select count(*) from onto.lemma_verse lv left join verse v on v.osis=lv.osis where v.osis is null and lv.osis like '%.0'", 'info')
    chk('O14v', 'lemma_verse rows on a missing verse other than a Psalm superscription', "select count(*) from onto.lemma_verse lv left join verse v on v.osis=lv.osis where v.osis is null and lv.osis not like '%.0'")
    chk('O15', 'alias / external_id rows on a missing object', "select (select count(*) from onto.alias a left join onto.object o on o.id=a.object_id where o.id is null) + (select count(*) from onto.external_id a left join onto.object o on o.id=a.object_id where o.id is null)")
    chk('O16', 'duplicate objects: same type and label', "select count(*) from (select type, lower(label) from onto.object where type in ('Person','Place','Event','Group','Theme') group by 1,2 having count(*)>1)", 'info', "select type, lower(label), count(*) from onto.object where type in ('Person','Place','Event','Group','Theme') group by 1,2 having count(*)>1 limit 6")
    chk('O17', 'cross_references edges in the ontology vs xref table rows', "select abs((select count(*) from onto.edge where rel='cross_references') - (select count(*) from xref))", 'info')
    chk('O18', 'symmetric relations stored twice (a->b and b->a)', "select count(*) from onto.edge a join onto.edge b on a.rel=b.rel and a.src=b.dst and a.dst=b.src and a.id<b.id where a.rel in ('spouse_of','sibling_of','parallel_to','same_as')", 'warn')
    # ---- places / geo / reference / commentary
    chk('P1', 'place_verse (bible.sqlite) rows on a missing verse or place', "select count(*) from place_verse pv left join verse v on v.osis=pv.osis left join place p on p.id=pv.place_id where v.osis is null or p.id is null")
    chk('P2', 'geo place_verse rows on a missing verse', "select count(*) from geo.place_verse pv left join verse v on v.osis=pv.osis where v.osis is null")
    chk('P3', 'geo place_verse book/chapter/verse columns disagreeing with osis', "select count(*) from geo.place_verse where osis <> book || '.' || chapter || '.' || verse")
    chk('P4', 'geo places not present as Place objects in the ontology', "select count(*) from geo.place g left join onto.object o on o.id=g.id where o.id is null", 'info')
    chk('R1', 'reference entry_ref rows on a missing verse', "select count(*) from ref.entry_ref r left join verse v on v.osis=r.osis where v.osis is null", 'warn')
    chk('R2', 'reference entry_ref book column disagreeing with osis', "select count(*) from ref.entry_ref where book <> substr(osis, 1, instr(osis, '.')-1)")
    chk('R3', 'reference entry_link to a missing ontology object', "select count(*) from ref.entry_link l left join onto.object o on o.id=l.object_id where o.id is null", 'warn')
    chk('C1', 'commentary rows whose start or end verse is missing', "select count(*) from com.comment m where not exists (select 1 from verse v where v.osis=m.start_osis) or not exists (select 1 from verse v where v.osis=m.end_osis)", 'warn')
    chk('C2', 'commentary book column disagreeing with start_osis', "select count(*) from com.comment where book <> substr(start_osis, 1, instr(start_osis, '.')-1)")
    # ---- alternate language texts and versification
    chk('A1', 'alt_verse rows on a verse id missing from the spine', "select count(*) from alt.alt_verse a left join verse v on v.osis=a.osis where v.osis is null", 'info', "select lang, osis, src_ref from alt.alt_verse a left join verse v on v.osis=a.osis where v.osis is null limit 6")
    chk('A2', 'alt_word rows on a verse id missing from the spine', "select count(*) from alt.alt_word a left join verse v on v.osis=a.osis where v.osis is null", 'info')
    chk('A3', 'alt rows where the source edition ref differs from the stored (KJV) ref', "select count(*) from alt.alt_verse where src_ref is not null and src_ref<>'' and replace(src_ref, ':', '.') <> osis", 'info', "select lang, osis, src_ref from alt.alt_verse where src_ref is not null and src_ref<>'' and replace(src_ref, ':', '.') <> osis limit 6")
    if HAS_PRIV:
        chk('E1', 'ESV verses whose id is not in the KJV spine', "select count(*) from pv.esv_verse e left join verse v on v.osis=e.osis where v.osis is null", 'info', "select e.osis from pv.esv_verse e left join verse v on v.osis=e.osis where v.osis is null limit 8")
        chk('E2', 'spine verses missing from the ESV text (ESV omits some verses)', "select count(*) from verse v left join pv.esv_verse e on e.osis=v.osis where e.osis is null", 'info', "select v.osis from verse v left join pv.esv_verse e on e.osis=v.osis where e.osis is null limit 8")
        chk('E3', 'ESV verse book/chapter/verse columns disagreeing with osis', "select count(*) from pv.esv_verse where osis <> book || '.' || chapter || '.' || verse")
        chk('N1', 'study notes whose start verse is missing (not counting the ESV-only 3 John 1:15)', "select count(*) from pv.study_note n left join verse v on v.osis=n.start_osis where v.osis is null and n.start_osis not in ('3John.1.15')", 'error', "select n.id, n.start_osis, n.end_osis from pv.study_note n left join verse v on v.osis=n.start_osis where v.osis is null limit 6")
        chk('N2', 'study notes whose end verse is missing (not counting the ESV-only 3 John 1:15)', "select count(*) from pv.study_note n left join verse v on v.osis=n.end_osis where v.osis is null and n.end_osis not in ('3John.1.15')", 'error', "select n.id, n.start_osis, n.end_osis from pv.study_note n left join verse v on v.osis=n.end_osis where v.osis is null limit 6")
        chk('N3', 'study notes whose range runs backwards', "select count(*) from pv.study_note n join verse a on a.osis=n.start_osis join verse b on b.osis=n.end_osis where b.ord < a.ord")
        chk('N4', 'study notes whose book column differs from the book of start_osis', "select count(*) from pv.study_note n where n.book <> substr(n.start_osis, 1, instr(n.start_osis, '.')-1)", 'warn', "select n.id, n.book, n.start_osis from pv.study_note n where n.book <> substr(n.start_osis, 1, instr(n.start_osis, '.')-1) limit 6")
        chk('N5', 'study notes whose range crosses into another book', "select count(*) from pv.study_note n where substr(n.start_osis, 1, instr(n.start_osis, '.')-1) <> substr(n.end_osis, 1, instr(n.end_osis, '.')-1)", 'info', "select n.id, n.start_osis, n.end_osis from pv.study_note n where substr(n.start_osis, 1, instr(n.start_osis, '.')-1) <> substr(n.end_osis, 1, instr(n.end_osis, '.')-1) limit 6")
        chk('N6', 'study notes with an unknown kind', "select count(*) from pv.study_note where kind not in ('study','outline','history_of_salvation')")
        chk('N7', 'study notes with empty text', "select count(*) from pv.study_note where text is null or trim(text)=''", 'warn')
        chk('N8', 'duplicate study notes (same range, kind and text)', "select count(*) from (select start_osis, end_osis, kind, text from pv.study_note group by 1,2,3,4 having count(*)>1)", 'warn')
        bad = []
        for nid, st, en in c.execute("select id, start_osis, end_osis from pv.study_note"):
            m = re.match(r'^note:(hs)?(\d{2})(\d{3})(\d{3})(?:-(\d{2})(\d{3})(\d{3}))?$', nid)
            b, ch, v = st.split('.')
            ok = bool(m) and m.group(2) == BK.get(b) and int(m.group(3)) == int(ch) and int(m.group(4)) == int(v)
            if ok and m.group(5):
                b2, ch2, v2 = en.split('.')
                ok = m.group(5) == BK.get(b2) and int(m.group(6)) == int(ch2) and int(m.group(7)) == int(v2)
            if not ok: bad.append((nid, st, en))
        R.append({'id': 'N9', 'check': 'study note ids that do not encode their own start/end verse (note:<BBCCCVVV>[-<BBCCCVVV>], BB = book order)', 'count': len(bad), 'severity': 'warn' if bad else 'ok', 'examples': bad[:6]})
        chk('N10', 'study notes missing a StudyNote object in the private ontology', "select count(*) from pv.study_note n left join pv.object o on o.id=n.id where o.id is null", 'warn')
        chk('N11', 'StudyNote objects with no study_note row', "select count(*) from pv.object o left join pv.study_note n on n.id=o.id where o.type='StudyNote' and n.id is null", 'warn')
        chk('N12', 'note scripture links (note_link) to a missing note', "select count(*) from pv.note_link l left join pv.study_note n on n.id=l.note_id where n.id is null")
        chk('N13', 'note scripture links whose target start verse is missing', "select count(*) from pv.note_link l left join verse v on v.osis=l.to_start where v.osis is null", 'warn', "select l.note_id, l.to_start, l.to_end from pv.note_link l left join verse v on v.osis=l.to_start where v.osis is null limit 6")
        chk('N14', 'note scripture links whose target end verse is missing', "select count(*) from pv.note_link l left join verse v on v.osis=l.to_end where l.to_end is not null and v.osis is null", 'warn')
        import bisect
        ords = [r[0] for r in c.execute('select ord from verse order by ord')]
        diff = [0] * (len(ords) + 2)
        for so, eo in c.execute('select a.ord, b.ord from pv.study_note n join verse a on a.osis=n.start_osis join verse b on b.osis=n.end_osis'):
            diff[bisect.bisect_left(ords, so)] += 1; diff[bisect.bisect_right(ords, eo)] -= 1
        run = 0; unc = []
        vos = [r[0] for r in c.execute('select osis from verse order by ord')]
        for i in range(len(ords)):
            run += diff[i]
            if run == 0: unc.append(vos[i])
        R.append({'id': 'N15', 'check': 'verses covered by no study note at all (incl. outline notes)', 'count': len(unc), 'severity': 'info', 'examples': unc[:8]})
        chk('N16', 'ESV cross references whose from verse is missing (not counting the ESV-only 3 John 1:15)', "select count(*) from pv.esv_xref x left join verse v on v.osis=x.from_osis where v.osis is null and x.from_osis not in ('3John.1.15')")
        chk('N17', 'ESV cross references whose target start is missing', "select count(*) from pv.esv_xref x left join verse v on v.osis=x.to_start where v.osis is null", 'warn', "select x.from_osis, x.to_start from pv.esv_xref x left join verse v on v.osis=x.to_start where v.osis is null limit 6")
        chk('M1', 'media rows whose anchor verse is missing', "select count(*) from pv.media m left join verse v on v.osis=m.anchor_osis where m.anchor_osis is not null and v.osis is null", 'warn', "select m.id, m.kind, m.anchor_osis from pv.media m left join verse v on v.osis=m.anchor_osis where m.anchor_osis is not null and v.osis is null limit 6")
        chk('M2', 'media rows with no anchor verse', "select count(*) from pv.media where anchor_osis is null or anchor_osis=''", 'info')
        chk('M3', 'media links to a missing media row or missing verse', "select count(*) from pv.media_link l left join pv.media m on m.id=l.media_id left join verse v on v.osis=l.to_start where m.id is null or v.osis is null", 'warn')
        chk('M4', 'media book column differing from anchor book', "select count(*) from pv.media m where m.book is not null and m.anchor_osis is not null and m.book <> substr(m.anchor_osis, 1, instr(m.anchor_osis, '.')-1)", 'warn', "select m.id, m.book, m.anchor_osis from pv.media m where m.book is not null and m.anchor_osis is not null and m.book <> substr(m.anchor_osis, 1, instr(m.anchor_osis, '.')-1) limit 6")
        chk('AR1', 'article sections without their article', "select count(*) from pv.article_section s left join pv.article a on a.id=s.article_id where a.id is null")
        chk('AR2', 'article links to a missing section or verse', "select count(*) from pv.article_link l left join pv.article_section s on s.id=l.section_id left join verse v on v.osis=l.to_start where s.id is null or v.osis is null", 'warn')
        chk('AR3', 'articles whose book column is not a book id', "select count(*) from pv.article a left join book b on b.osis=a.book where a.book is not null and a.book<>'' and b.osis is null", 'warn', "select a.id, a.kind, a.book from pv.article a left join book b on b.osis=a.book where a.book is not null and a.book<>'' and b.osis is null limit 6")
        chk('PO1', 'private ontology objects with an empty type or type not in the vocabulary', "select count(*) from pv.object where type not in ('Book','Chapter','Verse','Passage','Person','Place','Event','Group','Theme','Lemma','DivineName','Covenant','Prophecy','CrossReference','StudyNote','Media','Article','Source')")
        chk('PO2', 'private ontology object_type / relation tables empty while the private layer holds objects (vocabulary not copied to the private layer)', "select case when (select count(*) from pv.object)=0 and (select count(*) from pv.edge)=0 then 0 else (case when (select count(*) from pv.object_type)=0 then 1 else 0 end + case when (select count(*) from pv.relation)=0 then 1 else 0 end) end", 'warn', "select 'object_type rows', count(*) from pv.object_type")   # BE-50: an empty private layer (public copy) has nothing to declare
        chk('PO3', 'private ontology edges with a relation outside the closed vocabulary', "select count(*) from pv.edge e left join onto.relation r on r.rel=e.rel where r.rel is null")
        chk('PO4', 'private ontology edges without provenance', "select count(*) from pv.edge where source_id is null or source_id='' or method is null or method=''")
        chk('PO5', 'private ontology edges whose src is missing in both layers', "select count(*) from pv.edge e left join pv.object o on o.id=e.src left join onto.object p on p.id=e.src where o.id is null and p.id is null", 'warn', "select e.rel, e.src, count(*) from pv.edge e left join pv.object o on o.id=e.src left join onto.object p on p.id=e.src where o.id is null and p.id is null group by 1,2 limit 6")
        chk('PO6', 'private ontology edges whose dst is missing in both layers', "select count(*) from pv.edge e left join pv.object o on o.id=e.dst left join onto.object p on p.id=e.dst where o.id is null and p.id is null", 'warn', "select e.rel, e.dst, count(*) from pv.edge e left join pv.object o on o.id=e.dst left join onto.object p on p.id=e.dst where o.id is null and p.id is null group by 1,2 limit 6")
        chk('PO7', 'private about/cites edges whose verse target is missing (not counting the ESV-only 3 John 1:15)', "select count(*) from pv.edge e where e.rel in ('about','cites') and e.dst like 'verse:%' and not exists (select 1 from verse v where v.osis = substr(e.dst, 7)) and e.dst <> 'verse:3John.1.15'", 'warn')
        badp = []
        VS = {r[0] for r in c.execute('select osis from verse')}
        for (pid,) in c.execute("select id from pv.object where type='Passage'"):
            parts = pid[len('passage:'):].split('-')
            if len(parts) != 2 or parts[0] not in VS or parts[1] not in VS: badp.append(pid)
        R.append({'id': 'PO8', 'check': 'Passage ids (passage:<start>-<end>) whose start or end verse is missing or malformed', 'count': len(badp), 'severity': 'warn' if badp else 'ok', 'examples': badp[:6]})
        chk('PO9', 'private ids that collide with open-layer ids but have a different type', "select count(*) from pv.object a join onto.object b on a.id=b.id where a.type<>b.type")
    # BE-50: W4 / O14 rows whose Strong number is a base or another lettered form of a lexicon entry are resolved by the
    # word lookup (BE-36 lemma_variant), so they are recorded as info; only rows with no usable lexicon entry stay warnings/errors.
    try:
        lem = {r[0] for r in c.execute('select strong from lemma') if r[0]}
        def _resolves(st):
            st = str(st or '')
            if not st: return False
            if any(x.startswith(st) and len(x) > len(st) for x in lem): return True
            if st[-1].isalpha():
                b = st[:-1]
                return b in lem or any(x.startswith(b) and len(x) > len(b) for x in lem)
            return False
        byid = {r['id']: r for r in R}
        if 'W4' in byid and byid['W4']['count'] > 0:
            rows = c.execute("select w.strong, count(*) from word w left join lemma l on l.strong=w.strong where w.strong is not null and w.strong<>'' and l.strong is null group by 1").fetchall()
            res = sum(n for st, n in rows if _resolves(st)); unres = [(st, n) for st, n in rows if not _resolves(st)]
            byid['W4']['count'] = sum(n for _, n in unres); byid['W4']['examples'] = [list(x) for x in unres[:6]]
            byid['W4']['check'] = 'word Strong number with no lemma row and no base or lettered form the word lookup could use'
            R.append({'id': 'W4r', 'check': 'word Strong number with no lemma row, but a base or lettered form that the word lookup uses (BE-36 fallback)', 'count': res, 'severity': 'info', 'examples': []})
        if 'O14' in byid and byid['O14']['count'] > 0:
            rows = c.execute("select lv.lemma_id, count(*) from onto.lemma_verse lv left join onto.object o on o.id=lv.lemma_id where o.id is null group by 1").fetchall()
            res = sum(n for lid, n in rows if lid != 'lemma:' and _resolves(str(lid)[6:])); unres = [(lid, n) for lid, n in rows if not (lid != 'lemma:' and _resolves(str(lid)[6:]))]
            byid['O14']['count'] = sum(n for _, n in unres); byid['O14']['examples'] = [list(x) for x in unres[:6]]
            byid['O14']['check'] = 'lemma_verse rows whose lemma has no Lemma object and no base or lettered form (including empty lemma ids)'
            R.append({'id': 'O14r', 'check': 'lemma_verse rows whose lemma id is a base or lettered Strong form of a Lemma object (same word, different disambiguation letter)', 'count': res, 'severity': 'info', 'examples': []})
    except Exception as e:
        print('lemma fallback split failed', type(e).__name__, flush=True)
    elapsed = time.time() - t0
    try: c.close()
    except Exception: pass
    return {'private_layer': HAS_PRIV, 'checks': R, 'n_checks': len(R), 'seconds': round(elapsed, 2),
            'errors': sum(r['count'] for r in R if r['severity'] == 'error' and r['count'] > 0),
            'warnings': sum(r['count'] for r in R if r['severity'] == 'warn' and r['count'] > 0),
            'check_failures': sum(1 for r in R if r['count'] == -1), 'at': time.strftime('%Y-%m-%d %H:%M:%S')}

class Checker:
    """Background thread. Low cost: looks at data file sizes/mtimes every minute and re-runs the SQL audit only when something changed
    (or every 6 hours). Runs below normal priority where the OS allows it."""
    def __init__(self, root, log_dir, files, findings_path=None):
        self.root, self.log_dir, self.files = str(root), str(log_dir), [str(f) for f in files]
        self.findings = None
        if findings_path:   # BE-36: classified findings + tickets in a separate writable private store
            try:
                import findings as FMOD
                self.findings = FMOD.Findings(findings_path)
            except Exception as e: self.log('findings store unavailable: %s' % type(e).__name__)
        self.lock = threading.Lock(); self.data = None; self.sig = None; self.runtime = []; self.runtime_total = 0; self.runs = 0
    def signature(self):
        out = []
        for f in self.files:
            try: st = os.stat(f); out.append((f, st.st_size, int(st.st_mtime)))
            except OSError: out.append((f, None, None))
        return out
    def log(self, msg):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            with open(os.path.join(self.log_dir, 'consistency.log'), 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')
        except OSError: pass
    def run_once(self, why):
        c0 = time.thread_time() if hasattr(time, 'thread_time') else 0
        sig = self.signature()
        try: res = run_audit(self.root)
        except Exception as e:
            res = {'error': 'audit failed: %s' % type(e).__name__, 'checks': [], 'errors': -1, 'warnings': 0, 'at': time.strftime('%Y-%m-%d %H:%M:%S')}
        res['cpu_seconds'] = round((time.thread_time() if hasattr(time, 'thread_time') else 0) - c0, 2)
        with self.lock:
            self.data, self.sig, self.runs = res, sig, self.runs + 1
        probs = [r for r in res.get('checks', []) if r['count'] and r['severity'] in ('error', 'warn')]
        self.log('data audit (%s): %s checks in %ss (cpu %ss); %s error rows, %s warning rows%s' % (why, res.get('n_checks', 0), res.get('seconds', 0), res['cpu_seconds'], res.get('errors'), res.get('warnings'),
                 ('; ' + ', '.join('%s=%s' % (r['id'], r['count']) for r in probs)) if probs else ''))
        if self.findings is not None and not res.get('error'):
            try: self.findings.record_audit(res)
            except Exception as e: self.log('findings write failed: %s' % type(e).__name__)
        return res
    def loop(self, first_delay=8, poll=60, max_age=6 * 3600):
        try:
            if hasattr(os, 'nice'): os.nice(10)
        except Exception: pass
        try:
            import ctypes   # Windows: THREAD_MODE_BACKGROUND_BEGIN (lower CPU and I/O priority)
            if os.name == 'nt': ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), 0x00010000)
        except Exception: pass
        time.sleep(first_delay); last = 0
        while True:
            try:
                sig = self.signature()
                if self.sig is None: self.run_once('startup'); last = time.time()
                elif sig != self.sig: self.run_once('data files changed'); last = time.time()
                elif time.time() - last > max_age: self.run_once('periodic'); last = time.time()
            except Exception as e: self.log('checker error: %s' % type(e).__name__)
            time.sleep(poll)
    def start(self):
        th = threading.Thread(target=self.loop, name='be-consistency', daemon=True); th.start(); return th
    def report_runtime(self, d):
        items = d.get('issues') if isinstance(d, dict) else None
        if not isinstance(items, list): return False
        clean = []
        for it in items[:20]:
            if isinstance(it, dict): clean.append({k: str(it.get(k, ''))[:80] for k in ('panel', 'shows', 'expected', 'ref', 'sel', 'path')})
        with self.lock:
            self.runtime_total += len(clean)
            self.runtime = (self.runtime + [dict(c, at=time.strftime('%Y-%m-%d %H:%M:%S')) for c in clean])[-50:]
        if clean and self.findings is not None:
            try: self.findings.record_runtime(clean)
            except Exception as e: self.log('findings write failed: %s' % type(e).__name__)
        if clean: self.log('runtime panel mismatch: ' + '; '.join('%s shows %s, expected %s (open %s)' % (c['panel'], c['shows'], c['expected'], c['ref']) for c in clean))
        return True
    def status(self):
        with self.lock:
            d = self.data; rt = list(self.runtime[-10:]); rtot = self.runtime_total; runs = self.runs
        if d is None: return {'state': 'pending', 'runs': runs, 'runtime_recent': rt, 'runtime_total': rtot}
        probs = [{k: r[k] for k in ('id', 'check', 'count', 'severity', 'examples')} for r in d.get('checks', []) if r['count'] and r['severity'] in ('error', 'warn')]
        info = [{k: r[k] for k in ('id', 'check', 'count')} for r in d.get('checks', []) if r['count'] and r['severity'] == 'info']
        fs = None
        if self.findings is not None:
            try: fs = self.findings.summary()   # BE-36: counts by finding status (open vs classified)
            except Exception: fs = None
        if fs is not None:
            state = 'error' if fs['open_errors'] or fs['runtime_open'] else ('warn' if fs['open_warnings'] else 'ok')
        else:
            state = 'error' if (d.get('errors') or 0) != 0 or rtot else ('warn' if (d.get('warnings') or 0) > 0 else 'ok')
        return {'state': state, 'at': d.get('at'), 'seconds': d.get('seconds'), 'cpu_seconds': d.get('cpu_seconds'), 'n_checks': d.get('n_checks'), 'errors': d.get('errors'), 'warnings': d.get('warnings'),
                'problems': probs, 'info': info, 'runs': runs, 'runtime_recent': rt, 'runtime_total': rtot, 'audit_error': d.get('error'), 'finding_summary': fs}

if __name__ == '__main__':
    root = next((a for a in sys.argv[1:] if not a.startswith('--')), os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    res = run_audit(root)
    if '--json' in sys.argv: json.dump(res, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
    for r in res['checks']:
        if '--all' in sys.argv or r['count']:
            print(f"{r['severity']:5} {r['id']:11} {r['count']:>8}  {r['check']}" + (f"  e.g. {r['examples']}" if r['examples'] else ''))
    print(f"{res['n_checks']} checks in {res['seconds']}s; error rows {res['errors']}, warning rows {res['warnings']}")
