#!/usr/bin/env python3
"""interp-1.0.0: merge the accuracy reviewer's "contested readings" tags into data/ontology.sqlite (+ data/geo.sqlite) and fix the DB errors it reported.
Runs AFTER grok_load.py + apply_fixes.py (fix-1.0.0) and after geo_build.py. Safe to run again: every row's new props are recomputed and written only if they differ.
  python3 fixes/apply_interp.py [--dry] [--geo-only]
Inputs  : fixes/interp-tags.accuracy-review-v2-2026-12-13.jsonl (copy of audit/contested-tags/tags.v2.jsonl, sha256 recorded in src:accuracy-review). BE-30 (2026-12-13): switched from the v1 copy
          fixes/interp-tags.accuracy-review-2026-12-08.jsonl. In v2 each source is an object {citation, check_status, flag?, flag_reason?, flag_evidence?, note?, original_locator?}; flags (red/yellow) are kept and shown, never dropped.
          --v1 runs the old v1 import instead.
          fixes/interp-source-checks.json (per-citation source_verified results; written by fixes/interp_verify.py; missing = 'unchecked')
Outputs : props.interpretive_status + props.interpretations on tagged rows (open layer only); table interp_index; meta 'interp'; source row src:accuracy-review;
          fixes/changelog-interp.jsonl (one line per changed row; no ESV text); fixes/interp-edge-keys.json (edge ids <-> (src, rel, dst, ref_start) so a rebuild can re-key);
          fixes/interp-ref-report.json (verse-reference + topic checks).
It uses plain sqlite3 with a rollback journal (never common.connect, journal_mode=off cannot roll back). Private layer (data-private/) is NOT touched: the 1,014 prefigures edges are a later pass."""
import sys, json, re, sqlite3, hashlib, collections, time, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
from common import ONTO_DB, BIBLE_DB, ROOT, BOOK_ORD, h
DRY = '--dry' in sys.argv; GEO_ONLY = '--geo-only' in sys.argv
IV = 'interp-1.0.0'; SFX = '+' + IV; PROV = 'accuracy-review-2026-12-08'; RULE_PROV = 'interp-rule-1.0.0'; SRC = 'src:accuracy-review'
V1 = '--v1' in sys.argv
ORIG = Path('audit/contested-tags/tags.jsonl' if V1 else 'audit/contested-tags/tags.v2.jsonl')
TAGS = HERE / ('interp-tags.accuracy-review-2026-12-08.jsonl' if V1 else 'interp-tags.accuracy-review-v2-2026-12-13.jsonl')
CHECKS_F = HERE / 'interp-source-checks.json'; KEYS_F = HERE / 'interp-edge-keys.json'; REPORT_F = HERE / ('interp-ref-report.json' if V1 else 'interp-ref-report-v2.json'); CHANGELOG = HERE / 'changelog-interp.jsonl'
GEO_DB = ROOT / 'data' / 'geo.sqlite'
if not TAGS.exists(): shutil.copy(ORIG, TAGS)
tags_sha = hashlib.sha256(TAGS.read_bytes()).hexdigest()
TAGROWS = [json.loads(l) for l in TAGS.read_text(encoding='utf-8').splitlines() if l.strip()]
CHECKS = json.loads(CHECKS_F.read_text(encoding='utf-8')) if CHECKS_F.exists() else {}
RUN = time.strftime('%Y-%m-%dT%H:%M:%S')
LOG = []; CNT = collections.Counter(); FLAGGED = collections.Counter()
STATUSES = ('contested', 'ambiguous', 'multiple_traditional_readings', 'textual_variant', 'canon_dispute', 'historicity_debated')
CONF = {'high': 0.9, 'medium': 0.7, 'low': 0.5}

def ckey(c): return hashlib.sha1(c.strip().encode()).hexdigest()[:12]
def J(x): return json.dumps(x, ensure_ascii=False, sort_keys=True)
def P(s): return json.loads(s) if s else {}
def vsfx(v):
    v = v or ''
    return v if SFX in v else v + SFX
def log(cat, action, db, id, old, new, note=''):
    LOG.append({'run': RUN, 'category': cat, 'action': action, 'db': db, 'id': id, 'old': old, 'new': new, 'note': note, 'interp_version': IV}); CNT[(cat, action)] += 1

# ----- bible.sqlite (read only): verse existence + KJV/WEB/ASV text for the topic check
B = sqlite3.connect('file:%s?mode=ro' % BIBLE_DB, uri=True)
VORD = {r[0]: r[1] for r in B.execute('select osis, ord from verse')}; ORDV = {v: k for k, v in VORD.items()}
VTEXT = collections.defaultdict(str)
for osis, text in B.execute("select osis, text from verse_text where translation in ('KJV','WEB','ASV')"): VTEXT[osis] += ' ' + text
REF = re.compile(r'^([1-3]?[A-Za-z]+)\.(\d+)(?:\.(\d+))?(?:-(?:(\d+)\.)?(\d+))?$')
def ref_ids(ref):
    """'Heb.7.1-17' -> list of osis ids, or None when the reference does not parse / is outside the 66-book db"""
    m = REF.match(ref.strip())
    if not m: return None
    bk, c1, v1, c2, v2 = m.group(1), int(m.group(2)), m.group(3), m.group(4), m.group(5)
    if v1 is None:
        ids = [k for k, o in sorted(VORD.items(), key=lambda x: x[1]) if k.startswith('%s.%d.' % (bk, c1))]
        return ids or None
    a = '%s.%d.%d' % (bk, c1, int(v1)); z = a if v2 is None else '%s.%d.%d' % (bk, int(c2) if c2 else c1, int(v2))
    if a not in VORD or z not in VORD: return None
    return [ORDV[i] for i in range(VORD[a], VORD[z] + 1)]
STOPW = set('which their there whether about these those other after before being would could should where while with from that this have been were when what into only also than then them they most many some such often read reads reading readings tradition traditions view views text texts verse verses passage passages meaning holds hold taken take takes understood understand later early both either claim claims position positions same because therefore however though although itself himself among within between without through during against around three first second third'.split())
def stems(s): return {w[:5] for w in re.findall(r'[a-z]{4,}', (s or '').lower()) if w not in STOPW}

# ----- open db
o = sqlite3.connect(ONTO_DB); o.execute('pragma journal_mode=delete'); o.execute('pragma synchronous=normal'); o.isolation_level = None
ECOLS = ('id', 'src', 'rel', 'dst', 'ref_start', 'ref_end', 'source_id', 'method', 'confidence', 'version', 'attribution', 'note', 'props')
OCOLS = ('id', 'type', 'label', 'subtype', 'props', 'source_id', 'method', 'confidence', 'version')
def erow(id):
    r = o.execute('select %s from edge where id=?' % ','.join(ECOLS), (id,)).fetchone(); return dict(zip(ECOLS, r)) if r else None
def orow(id):
    r = o.execute('select %s from object where id=?' % ','.join(OCOLS), (id,)).fetchone(); return dict(zip(OCOLS, r)) if r else None
def getrow(id): return (erow(id) if id.startswith('e:') else orow(id))
def write(kind, new, cat, note, old=None):
    """store a changed row (kind 'edge'|'object'); log old/new; returns True when something changed"""
    old = old or getrow(new['id'])
    if old == new: return False
    cols = ECOLS if kind == 'edge' else OCOLS
    if not DRY: o.execute('update %s set %s where id=?' % (kind, ','.join('%s=?' % c for c in cols[1:])), [new[c] for c in cols[1:]] + [new['id']])
    log(cat, 'annotate' if cat == 'interpretation' else 'update', 'open', new['id'], {k: old[k] for k in old if k in ('props', 'version', 'confidence', 'method', 'attribution', 'src', 'dst', 'subtype', 'label')},
        {k: new[k] for k in new if k in ('props', 'version', 'confidence', 'method', 'attribution', 'src', 'dst', 'subtype', 'label')}, note); return True
def set_props(id, add, cat, note, **cols):
    """merge `add` into props (never replace the rest), apply column changes; appends the version suffix"""
    old = getrow(id)
    if not old: return False
    new = dict(old); pr = P(old['props']); pr.update(add); new['props'] = J(pr) if pr else None
    new.update(cols); new['version'] = vsfx(old['version'])
    return write('edge' if id.startswith('e:') else 'object', new, cat, note, old)
def add_object(id, typ, label, subtype, props, aliases, note, source=SRC):
    if o.execute('select 1 from object where id=?', (id,)).fetchone(): return False
    row = {'id': id, 'type': typ, 'label': label, 'subtype': subtype, 'props': J(props), 'source_id': source, 'method': 'correction', 'confidence': 0.9, 'version': 'onto-1.0.0+fix-1.0.0' + SFX}
    if not DRY:
        o.execute('insert into object values(%s)' % ','.join('?' * 9), [row[c] for c in OCOLS])
        for a in aliases: o.execute('insert into alias values(?,?,?)', (id, a, source))
    log('db-error', 'add-object', 'open', id, None, dict(row, aliases=list(aliases)), note); return True
def add_edge(src, rel, dst, ref_start, conf, attribution, props, note, source=SRC):
    id = 'e:' + h(src, rel, dst, source, ref_start or '', 'interp', n=14)
    if o.execute('select 1 from edge where id=? or (src=? and rel=? and dst=? and coalesce(ref_start,"")=coalesce(?,""))', (id, src, rel, dst, ref_start)).fetchone(): return False
    row = {'id': id, 'src': src, 'rel': rel, 'dst': dst, 'ref_start': ref_start, 'ref_end': ref_start, 'source_id': source, 'method': 'correction', 'confidence': conf,
           'version': 'onto-1.0.0+fix-1.0.0' + SFX, 'attribution': attribution, 'note': note, 'props': J(props)}
    if not DRY: o.execute('insert into edge values(%s)' % ','.join('?' * 13), [row[c] for c in ECOLS])
    log('db-error', 'add', 'open', id, None, row, note); return True

if not GEO_ONLY:
    o.execute('begin')
    try:
        # ------------------------------------------------------------------ source row + meta + index table
        src_row = (SRC, 'accuracy reviewer contested/ambiguous readings review (2026-12-08)', 'internal QA record (no third-party text)', None,
                   'Attributed interpretive views (readings[].sources are citations the accuracy reviewer wrote from memory; each is marked source_verified true/false/unchecked by fixes/interp_verify.py). Original: audit/contested-tags/tags.jsonl; merged copy: ontology/fixes/interp-tags.accuracy-review-2026-12-08.jsonl' + ('' if V1 else '. BE-30 2026-12-13: re-imported from tags.v2.jsonl (source check: 10 red-flag and 23 yellow-flag sources, 11 corrected locators; flags shown in the app); merged copy: ontology/fixes/interp-tags.accuracy-review-v2-2026-12-13.jsonl'),
                   PROV, 'ontology/fixes/interp-tags.accuracy-review-2026-12-08.jsonl', tags_sha, 'Attributed interpretive views; see readings[].sources')
        if not DRY:
            o.execute('insert or replace into source values(?,?,?,?,?,?,?,?,?)', src_row)
            o.execute("create table if not exists interp_index(id text primary key, kind text, type text, label text, status text, n_readings int, textual_variant int, source_id text, provenance text, inherited_from text)")
            o.execute("create index if not exists interp_status on interp_index(status)")
        # ------------------------------------------------------------------ PART A: reported DB errors (verified against the data first; see ontology/runs/be7-progress.md)
        CAT = 'db-error'
        # A1 interpretation stored as a plain mention: OT occurs_in for Jesus Christ (22) and the Holy Spirit (35)
        for pid, who in (('person:jesus-christ', 'Jesus Christ'), ('person:holy-spirit', 'the Holy Spirit')):
            for id, ref, conf, meth, props in o.execute("select id, ref_start, confidence, method, props from edge where src=? and rel='occurs_in' and source_id='src:theographic'", (pid,)).fetchall():
                if BOOK_ORD[ref.split('.')[0]] > 39: continue
                pr = P(props)
                if pr.get('mention_kind') == 'interpretive': continue
                att = ('Christian interpretive identification (interpretation): this OT verse does not name %s; Theographic lists it as a mention. '
                       'Jewish readings differ (e.g. Spirit of God = God\'s own spirit/wind; messianic readings are not the same as naming Jesus).' % who) if pid == 'person:jesus-christ' else \
                      ('Christian interpretive identification (interpretation): the verse speaks of the "Spirit of God/of the LORD" or "holy spirit"; reading it as the third person of the Trinity is a later doctrinal identification. Theographic lists it as a mention.')
                set_props(id, {'orig_method': meth, 'orig_confidence': conf, 'mention_kind': 'interpretive', 'interpretive': True}, CAT, 'A1 OT occurs_in for %s re-typed as interpretive (kept, not deleted)' % pid,
                          method='correction', confidence=0.5, attribution=att)
        # A2 Satan in Ps 109:6: Hebrew satan WITHOUT the article = "an accuser" (STEPBible TAHOT gloss; WEB "an adversary")
        for id, props in o.execute("select id, props from edge where src='person:satan' and rel='occurs_in' and ref_start='Ps.109.6'").fetchall():
            set_props(id, {'orig_method': 'open-data import', 'orig_confidence': 1.0, 'mention_kind': 'interpretive', 'interpretive': True, 'identification': 'disputed'}, CAT, 'A2 Ps.109.6 satan: no article, likely a human accuser',
                      method='correction', confidence=0.3, attribution='Hebrew satan has no article here: "an accuser" (STEPBible TAHOT gloss; WEB "an adversary"). Most likely a human accuser, not the devil; identification with Satan is a later reading (interpretation).')
        # A3 authorship status on Grok author_of edges (same convention as fix-1.0.0 section S8)
        BBN = 'Jewish tradition (b. Bava Batra 14b-15a)'; CHN = 'early church tradition (Papias, Irenaeus and others)'; UNP = {'Rom', '1Cor', '2Cor', 'Gal', 'Phil', '1Thess', 'Phlm'}
        def authorship(book, chap):
            if book in ('Gen', 'Exod', 'Lev', 'Num', 'Deut'): return 'traditional', 'Mosaic authorship: %s and NT usage; disputed in modern critical scholarship (interpretation)' % BBN
            if book in ('1Sam', '2Sam'): return 'traditional', '%s; the book is anonymous (interpretation)' % BBN
            if book in ('Matt', 'Mark', 'Luke', 'John', 'Acts'): return 'traditional', 'Gospel/Acts titles and %s; the text is anonymous (interpretation)' % CHN
            if book == '1John': return 'traditional', '%s; 1 John is anonymous (interpretation)' % CHN
            if book == 'Rev': return 'traditional', 'the author names himself John (Rev.1.1, 1.9); identification with the apostle is %s and disputed (interpretation)' % CHN
            if book in UNP: return 'accepted', 'author named in the letter opening; accepted by most scholars'
            if book in ('Eph', 'Col', '2Thess', '1Tim', '2Tim', 'Titus'): return 'traditional', 'author named in the letter opening; Pauline authorship disputed in modern scholarship (interpretation)'
            if book in ('1Pet', '2Pet'): return 'traditional', 'author named in the letter opening; Petrine authorship disputed in modern scholarship, especially for 2 Peter (interpretation)'
            if book == 'Jas': return 'traditional', 'author named "James" (Jas.1.1); identification with the Lord\'s brother is %s (interpretation)' % CHN
            if book == 'Jude': return 'traditional', 'author named "Jude, brother of James" (Jude.1.1); identification is %s (interpretation)' % CHN
            if book == 'Ps': return 'traditional', 'Psalm superscription; the sense of "of David/Asaph/Solomon/Moses" (author, dedication or collection) is debated (interpretation)'
            if book == 'Prov': return 'traditional', 'superscriptions (Prov.1.1; 10.1; 25.1; 30.1; 31.1) (interpretation)'
            if book == 'Eccl': return 'disputed', 'traditional identification of "the Preacher, son of David" (Eccl.1.1) with Solomon; disputed (interpretation)'
            if book == 'Song': return 'traditional', 'superscription "which is Solomon\'s" (Song.1.1), sense debated (interpretation)'
            if book == 'Isa': return 'traditional', 'superscription (Isa.1.1); unity of authorship of Isa 40-66 disputed in modern scholarship (interpretation)'
            if book == 'Zech': return 'traditional', 'superscription (Zech.1.1); authorship of Zech 9-14 disputed in modern scholarship (interpretation)'
            if book == 'Dan': return 'traditional', 'first-person visions (Dan.7-12) and tradition; date and authorship disputed in modern scholarship (interpretation)'
            if book == 'Jonah': return 'traditional', 'third-person narrative about Jonah; authorship is tradition (interpretation)'
            if book == 'Lam': return 'traditional', '%s; the book is anonymous (interpretation)' % BBN
            return 'accepted', 'named in the book\'s superscription/opening'
        CMAP = {'accepted': 0.9, 'traditional': 0.6, 'disputed': 0.4}
        for id, src, dst, conf, props in o.execute("select id, src, dst, confidence, props from edge where rel='author_of' and source_id='src:grok-extraction'").fetchall():
            if P(props).get('status'): continue
            t = dst.split(':')[1]; bk = t.split('.')[0]
            st, att = authorship(bk, int(t.split('.')[1]) if '.' in t else 0)
            set_props(id, {'status': st, 'orig_method': 'grok extraction', 'orig_confidence': conf}, CAT, 'A3 author_of gets props.status (%s)' % st, method='correction', confidence=min(conf or 1, CMAP[st]), attribution='%s; Grok extraction' % att)
        # A4 person:daniel-975 merged Ezekiel's Dan'el (Ezek 14:14, 14:20, 28:3; TAHOT sense H1841H) with Daniel of the book (H1840G)
        if add_object('person:danel-ezekiel', 'Person', "Dan'el (Ezekiel 14, 28)", 'Male',
                      {'note': "Ezek.14.14, 14.20 and 28.3 name a Dan'el (STEPBible extended Strong's H1841H, spelled without the yod; the book of Daniel's Daniel is H1840G). Identification with the Daniel of the book is disputed: "
                               "many scholars think Ezekiel means an ancient righteous or wise figure (cf. Ugaritic Dnil, a king in the Aqhat legend); others identify him with the exile Daniel (interpretation). Split from person:daniel-975 (accuracy review 2026-12-08).",
                       'isProperName': True, 'split_from': 'person:daniel-975', 'strongs': 'H1841H'}, ["Dan'el", 'Daniel (in Ezekiel)'], "A4 Ezekiel's Dan'el split from Daniel of the book"):
            pass
        for ref in ('Ezek.14.14', 'Ezek.14.20', 'Ezek.28.3'):
            for id, in o.execute("select id from edge where src='person:daniel-975' and rel='occurs_in' and ref_start=?", (ref,)).fetchall():
                set_props(id, {'was': 'person:daniel-975'}, CAT, "A4 Ezekiel's Dan'el edge re-pointed to person:danel-ezekiel", src='person:danel-ezekiel')
        add_edge('person:danel-ezekiel', 'same_as', 'person:daniel-975', None, 0.3,
                 "Identification of Ezekiel's Dan'el (Ezek 14:14, 20; 28:3) with Daniel of the book is disputed (interpretation)", {'reversible': True, 'status': 'disputed', 'candidate': True}, "A4 disputed same_as candidate")
        # A5 Golgotha duplicates: ontology keeps the objects (never deleted) but relabels them and marks the merge; geo.sqlite folds them (see geo part below)
        for dup, lab in (('place:place-954', 'Place of a Skull'), ('place:place-1153', 'Place of a Skull'), ('place:skull', 'Skull')):
            r = orow(dup)
            if not r: continue
            set_props(dup, {'merged_into': 'place:golgotha', 'merge_note': 'Same site as Golgotha (Theographic same_as, openbible id a631d35); shown once on the map. Object kept so ids and links stay valid.'}, CAT, 'A5 duplicate Golgotha entry marked merged_into place:golgotha', label=lab)
            for a in ('Place of a Skull', 'Skull', 'Golgotha'):
                if not o.execute('select 1 from alias where object_id=? and name=?', (dup, a)).fetchone() and not DRY: o.execute('insert into alias values(?,?,?)', (dup, a, SRC))
        for a in ('Place of a Skull', 'Skull', 'Calvary'):
            if not o.execute("select 1 from alias where object_id='place:golgotha' and name=?", (a,)).fetchone() and not DRY: o.execute("insert into alias values('place:golgotha',?,?)", (a, SRC)); log(CAT, 'add-alias', 'open', 'place:golgotha', None, {'alias': a}, 'A5')
        # A6 person:lucifer = one Isaiah epithet (Vulgate lucifer for Hebrew helel, Isa 14:12), not a person's name in the Hebrew text
        set_props('person:lucifer', {'epithet': True, 'isProperName': False, 'note': 'Built from one verse. "Lucifer" is the Vulgate rendering (light-bearer) of Hebrew helel ben shachar in Isa 14:12, a taunt addressed to the king of Babylon (Isa 14:4). '
                  'Reading it as the personal name of Satan is a later Christian interpretation (interpretation).'}, CAT, 'A6 person:lucifer is an epithet', subtype='epithet')
        for id, in o.execute("select id from edge where src='person:lucifer' and rel='occurs_in'").fetchall():
            set_props(id, {'orig_confidence': 1.0, 'mention_kind': 'interpretive', 'interpretive': True}, CAT, 'A6 Lucifer mention is an epithet in Isa.14.12', method='correction', confidence=0.5,
                      attribution='Epithet "helel" (Vulgate: lucifer) addressed to the king of Babylon; use as a personal name is a later interpretation (interpretation).')
        add_edge('person:lucifer', 'same_as', 'person:satan', None, 0.3, 'Later Christian tradition (e.g. Origen, Tertullian) reads Isa 14:12 as the fall of Satan; the context (Isa 14:4) addresses the king of Babylon; disputed (interpretation)',
                 {'reversible': True, 'status': 'disputed', 'candidate': True}, 'A6 disputed same_as candidate')
        # A7 duplicate events (Grok vs Theographic): same_as where the Grok anchor verse lies inside the Theographic event's verses (or the same event by title)
        EVP = [('event:transfiguration', 'event:the-transfiguration', 0.8, 'anchor verse Matt.17.1 is inside the Theographic event'), ('event:last-supper', 'event:the-last-supper', 0.8, 'anchor verse Luke.22.7 is inside the Theographic event'),
               ('event:peters-confession', 'event:peters-confession-upon-this-rock', 0.8, 'anchor verse Matt.16.13 is inside the Theographic event'), ('event:pentecost', 'event:the-holy-spirit-comes', 0.8, 'anchor verse Acts.2.1 is inside the Theographic event'),
               ('event:flood-and-ark', 'event:the-great-flood', 0.7, 'same event by title (Gen 6-9); the Grok anchor Gen.6.9 is not in the Theographic verse list'), ('event:visit-of-the-magi', 'event:wise-men-visit-jesus', 0.7, 'same event by title (Matt 2); the Grok anchor Matt.2.1 is not in the Theographic verse list')]
        for a, b, c, why in EVP:
            if orow(a) and orow(b): add_edge(a, 'same_as', b, None, c, None, {'reversible': True}, 'A7 duplicate events: ' + why)
        # A8 -4003 = Ussher (4004 BC; astronomical year numbering)
        for oid in ('person:adam', 'person:eve', 'event:creation-of-all-things', 'event:creation-of-adam-and-eve', 'event:the-fall', 'event:lifetime-of-adam'):
            r = orow(oid)
            if not r: continue
            pr = P(r['props'])
            if not any(str(pr.get(k)) == '-4003' for k in ('startDate', 'birthYear')): continue
            set_props(oid, {'chronology': 'Ussher tradition', 'dates_note': 'Ussher-tradition date: -4003 is astronomical year numbering for 4004 BC, the creation date calculated by James Ussher (Annales Veteris Testamenti, 1650). One reconstruction of a young-earth chronology, not a consensus date and not stated in the text.',
                               'date_status': 'traditional'}, CAT, 'A8 -4003 marked as Ussher-tradition date')
        # ------------------------------------------------------------------ PART B: the accuracy review tags
        KEYS = json.loads(KEYS_F.read_text()) if KEYS_F.exists() else {}
        unresolved, report = [], {'tags': len(TAGROWS), 'refs_checked': 0, 'refs_missing': [], 'refs_not_in_db': [], 'topic_flagged': [], 'related_missing': [], 'edges_rekeyed': [], 'edges_unresolved': []}
        def resolve(t):
            oid = t['object_id']
            if t['object_type'] != 'Edge': return oid if orow(oid) else None
            r = erow(oid)
            k = KEYS.get(oid)
            if r and (not k or [r['src'], r['rel'], r['dst'], r['ref_start']] == k): return oid
            if k:      # id moved in a rebuild: re-key by (src, rel, dst, ref_start)
                q = o.execute('select id from edge where src=? and rel=? and dst=? and coalesce(ref_start,"")=coalesce(?,"")', k).fetchall()
                if len(q) == 1: report['edges_rekeyed'].append({'tag_id': oid, 'new_id': q[0][0]}); return q[0][0]
            return None
        edge_keys_new = dict(KEYS)
        aliases = collections.defaultdict(list)
        for oid, name in o.execute('select object_id, name from alias'): aliases[oid].append(name)
        def build(t, rid):
            readings, srcs_total = [], collections.Counter()
            tok = stems(t['label']) | stems(' '.join(aliases.get(rid, [])[:8])) | stems(t['summary']) | stems(' '.join(r['position'] for r in t['readings']))
            for rd in t['readings']:
                srcl = []
                for s0 in rd['sources']:
                    s = s0['citation'] if isinstance(s0, dict) else s0          # v2 sources are objects; v1 sources are strings
                    v2 = s0 if isinstance(s0, dict) else {}
                    c = CHECKS.get(ckey(s), {}); v = c.get('source_verified', 'unchecked')
                    if v is False: srcs_total['rejected'] += 1; continue          # a citation shown to be wrong is never displayed (kept in rejected_sources)
                    srcs_total[str(v).lower() if v != 'unchecked' else 'unchecked'] += 1
                    e = {'citation': s, 'source_verified': v, 'verified_how': c.get('how'), 'url': c.get('url'), **({'note': c['note']} if c.get('note') else {})}
                    if v2:
                        e['check_status'] = v2.get('check_status', 'unchecked')
                        if v2.get('evidence_url'): e['evidence_url'] = v2['evidence_url']
                        if v2.get('note'): e['check_note'] = v2['note']
                        if v2.get('original_locator'): e['original_locator'] = v2['original_locator']
                        if v2.get('flag') in ('red', 'yellow'):
                            e['flag'] = v2['flag']; e['flag_reason'] = v2.get('flag_reason') or ('unverifiable' if v2['flag'] == 'red' else 'partial support')
                            if v2.get('flag_evidence'): e['flag_evidence'] = v2['flag_evidence']
                            FLAGGED[v2['flag']] += 1
                    srcl.append(e)
                refs_out = []
                for rf in rd.get('key_refs') or []:
                    ids = ref_ids(rf); report['refs_checked'] += 1
                    if ids is None:
                        (report['refs_not_in_db'] if re.match(r'^(Wis|Sir|Tob|Jdt|Bar|1Macc|2Macc|1Esd|2Esd|Add)', rf) else report['refs_missing']).append({'tag': t['object_id'], 'ref': rf})
                        refs_out.append({'ref': rf, 'in_db': False}); continue
                    hit = bool(tok & stems(' '.join(VTEXT[i] for i in ids[:30])))
                    if not hit: report['topic_flagged'].append({'tag': t['object_id'], 'label': t['label'], 'ref': rf, 'where': 'reading:' + rd['tradition']})
                    refs_out.append({'ref': rf, 'in_db': True, 'topic': 'keyword' if hit else 'no keyword overlap (check)'})
                readings.append({'tradition': rd['tradition'], 'position': rd['position'], 'key_refs': [x['ref'] for x in refs_out], 'ref_checks': refs_out, 'sources': srcl})
            kt = []
            for rf in t.get('key_texts') or []:
                ids = ref_ids(rf); report['refs_checked'] += 1
                if ids is None: (report['refs_not_in_db'] if re.match(r'^(Wis|Sir|Tob|Jdt|Bar|1Macc|2Macc)', rf) else report['refs_missing']).append({'tag': t['object_id'], 'ref': rf, 'where': 'key_texts'}); kt.append({'ref': rf, 'in_db': False}); continue
                hit = bool(tok & stems(' '.join(VTEXT[i] for i in ids[:30])))
                if not hit: report['topic_flagged'].append({'tag': t['object_id'], 'label': t['label'], 'ref': rf, 'where': 'key_texts'})
                kt.append({'ref': rf, 'in_db': True, 'topic': 'keyword' if hit else 'no keyword overlap (check)'})
            rel_ok = [x for x in t.get('related_ids') or [] if getrow(x)]
            for x in t.get('related_ids') or []:
                if x not in rel_ok: report['related_missing'].append({'tag': t['object_id'], 'related': x})
            rejected = [(s['citation'] if isinstance(s, dict) else s) for rd in t['readings'] for s in rd['sources'] if CHECKS.get(ckey(s['citation'] if isinstance(s, dict) else s), {}).get('source_verified') is False]
            it = {'dimensions': t['dimensions'], 'summary': t['summary'], 'readings': readings, 'key_texts': [x['ref'] for x in kt], 'key_text_checks': kt,
                  'confidence': t['confidence'], 'confidence_score': CONF.get(t['confidence'], 0.7), 'related_ids': rel_ok, 'provenance': PROV, 'source_id': SRC, 'interp_version': IV,
                  'source_counts': dict(srcs_total), 'display_rule': 'Attributed interpretations: say the point is disputed, give at least two readings with their tradition; never present one as plain fact.'}
            if t.get('note'): it['note'] = t['note']
            if rejected: it['rejected_sources'] = rejected
            fl = [x for rd in readings for x in rd['sources'] if x.get('flag')]
            if fl or 'has_red_flag' in t:
                it['has_red_flag'] = any(x['flag'] == 'red' for x in fl); it['has_yellow_flag'] = any(x['flag'] == 'yellow' for x in fl)
                it['n_red'] = sum(x['flag'] == 'red' for x in fl); it['n_yellow'] = sum(x['flag'] == 'yellow' for x in fl)
                it['tags_version'] = 'v2'; it['source_check'] = t.get('source_check')
                if bool(t.get('has_red_flag')) != it['has_red_flag']: print('WARNING has_red_flag mismatch', t['object_id'])
            return it
        TAGGED = {}
        for t in TAGROWS:
            assert t['interpretive_status'] in STATUSES, t['object_id']
            rid = resolve(t)
            if not rid: report['edges_unresolved'].append({'tag_id': t['object_id'], 'type': t['object_type'], 'label': t['label']}); continue
            row = getrow(rid)
            if t['object_type'] == 'Edge': edge_keys_new[t['object_id']] = [row['src'], row['rel'], row['dst'], row['ref_start']]
            interp = build(t, rid)
            set_props(rid, {'interpretive_status': t['interpretive_status'], 'interpretations': interp}, 'interpretation', 'accuracy review contested-readings tag (%s)' % t['label'])
            TAGGED[rid] = {'status': t['interpretive_status'], 'kind': 'edge' if rid.startswith('e:') else 'object', 'type': t['object_type'], 'label': t['label'], 'n': len(t['readings']),
                           'tv': int(t['interpretive_status'] == 'textual_variant' or 'text-critical' in t['dimensions']), 'summary': t['summary'], 'prov': PROV, 'inh': None}
        # ------------------------------------------------------------------ PART C: rules the accuracy reviewer left
        # C1 fulfills edges inherit the tag of the Prophecy they point at
        for id, dst, props in o.execute("select id, dst, props from edge where rel='fulfills' and dst like 'prophecy:%'").fetchall():
            if dst not in TAGGED: continue
            T = TAGGED[dst]
            set_props(id, {'interpretive_status': T['status'], 'interpretations': {'inherited_from': dst, 'summary': T['summary'], 'provenance': RULE_PROV, 'rule': 'a fulfills edge inherits its Prophecy\'s tag (accuracy review schema-proposal 4.5)', 'source_id': SRC, 'interp_version': IV}},
                      'interpretation-rule', 'C1 fulfills edge inherits prophecy tag %s' % dst)
            TAGGED[id] = {'status': T['status'], 'kind': 'edge', 'type': 'Edge', 'label': 'fulfills ' + dst, 'n': T['n'], 'tv': 0, 'summary': T['summary'], 'prov': RULE_PROV, 'inh': dst}
        # C2 merged Golgotha duplicates show the Golgotha tag
        if 'place:golgotha' in TAGGED:
            for dup in ('place:place-954', 'place:place-1153', 'place:skull'):
                if orow(dup) and dup not in TAGGED:       # the accuracy reviewer also tagged some duplicates directly: keep its own tag
                    T = TAGGED['place:golgotha']
                    set_props(dup, {'interpretive_status': T['status'], 'interpretations': {'inherited_from': 'place:golgotha', 'summary': T['summary'], 'provenance': RULE_PROV, 'rule': 'duplicate of place:golgotha', 'source_id': SRC, 'interp_version': IV}}, 'interpretation-rule', 'C2 duplicate Golgotha inherits tag')
                    TAGGED[dup] = dict(T, kind='object', inh='place:golgotha', prov=RULE_PROV)
        # C3 disputed places in geo.sqlite without a hand tag: ambiguous / location, readings = the candidate sites with their own attribution
        g = sqlite3.connect('file:%s?mode=ro' % GEO_DB, uri=True); g.row_factory = sqlite3.Row
        gp = [dict(r) for r in g.execute("select * from place where disputed=1").fetchall()]
        for pl in gp:
            pid = pl['id']
            if pid in TAGGED or not orow(pid): continue
            cands = [dict(c) for c in g.execute('select * from candidate where place_id=? order by rank limit 6', (pid,))]
            readings = []
            for c in cands:
                att = (c['attribution'] or '').strip()
                trad = (att.split(' \u00b7 ')[0] if att else 'Site proposal (OpenBible.info vote synthesis)')[:200]
                pos = 'Proposed site: %s%s (OpenBible.info score %s)%s.' % (c['label'] or c['modern_name'], '; modern name: ' + c['modern_name'] if c['modern_name'] and c['modern_name'] != c['label'] else '', c['score'], ' - best-ranked' if c['is_best'] else '')
                readings.append({'tradition': trad, 'position': pos, 'key_refs': [], 'ref_checks': [], 'sources': [{'citation': 'OpenBible.info Bible Geocoding Data (CC BY 4.0), data in this app (src:openbible-geo)', 'source_verified': True,
                                 'verified_how': 'dataset shipped in this app with its commit and sha256 recorded in the source table'}]})
            if len(readings) < 2: continue
            interp = {'dimensions': ['location'], 'summary': 'The location of %s is uncertain: %d candidate sites are proposed.' % (pl['label'], pl['n_candidates'] or len(cands)), 'readings': readings, 'key_texts': [], 'key_text_checks': [],
                      'confidence': 'medium', 'confidence_score': 0.7, 'related_ids': [], 'provenance': RULE_PROV, 'source_id': 'src:openbible-geo', 'interp_version': IV, 'source_counts': {'true': len(readings)},
                      'rule': 'geo.sqlite place.disputed=1 -> ambiguous/location; readings from the candidate rows (accuracy review schema-proposal 4.5)',
                      'display_rule': 'Attributed interpretations: say the point is disputed, give at least two readings with their tradition; never present one as plain fact.'}
            set_props(pid, {'interpretive_status': 'ambiguous', 'interpretations': interp}, 'interpretation-rule', 'C3 disputed place %s' % pl['label'])
            TAGGED[pid] = {'status': 'ambiguous', 'kind': 'object', 'type': 'Place', 'label': pl['label'], 'n': len(readings), 'tv': 0, 'summary': interp['summary'], 'prov': RULE_PROV, 'inh': None}
        g.close()
        # ------------------------------------------------------------------ index table + meta
        if not DRY:
            o.execute('delete from interp_index')
            o.executemany('insert into interp_index values(?,?,?,?,?,?,?,?,?,?)', [(i, T['kind'], T['type'], T['label'], T['status'], T['n'], T['tv'], SRC, T['prov'], T['inh']) for i, T in TAGGED.items()])
            o.execute("insert or replace into meta values('interp', ?)", ('%s (contested readings, accuracy review 2026-12-08, tags sha256 %s; ontology/fixes/changelog-interp.jsonl)' % (IV, tags_sha[:12]),))
        report['edges_unresolved_n'] = len(report['edges_unresolved']); report['tagged_total'] = len(TAGGED)
        report['indexed_by_status'] = dict(collections.Counter(T['status'] for T in TAGGED.values()))
        if DRY: o.execute('rollback')
        else:
            o.execute('commit'); KEYS_F.write_text(json.dumps(edge_keys_new, indent=0, sort_keys=True)); REPORT_F.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    except Exception:
        o.execute('rollback'); raise
    print('ontology: %d changed rows this run; tagged objects/edges indexed: %d; unresolved tag ids: %d' % (len(LOG), report['tagged_total'], len(report['edges_unresolved'])))
    for k, v in sorted(CNT.items()): print('  %-34s %d' % ('/'.join(k), v))
    print('v2 flags stored: red %d, yellow %d' % (FLAGGED['red'], FLAGGED['yellow']))
    print('refs checked %d, missing %d, deuterocanon (not in db) %d, topic flagged %d, related ids missing %d, edges re-keyed %d' % (report['refs_checked'], len(report['refs_missing']), len(report['refs_not_in_db']),
          len(report['topic_flagged']), len(report['related_missing']), len(report['edges_rekeyed'])))

# ============================================================================================================================ geo.sqlite
gl = []
gdb = sqlite3.connect(GEO_DB); gdb.execute('pragma journal_mode=delete'); gdb.isolation_level = None
gdb.execute('begin')
try:
    cols = [r[1] for r in gdb.execute('pragma table_info(place)')]
    if 'interpretive_status' not in cols and not DRY: gdb.execute('alter table place add column interpretive_status text')
    if not DRY: gdb.execute('create table if not exists place_merge(dup_id text primary key, into_id text, dup_label text, reason text, merged_at text)')
    # D1: Golgotha duplicates folded into place:golgotha (verses moved, pins removed); the ontology objects stay
    for dup in ('place:place-954', 'place:place-1153', 'place:skull'):
        r = gdb.execute('select label from place where id=?', (dup,)).fetchone()
        if not r or not gdb.execute("select 1 from place where id='place:golgotha'").fetchone(): continue
        n_pv = gdb.execute('select count(*) from place_verse where place_id=?', (dup,)).fetchone()[0]
        gl.append({'run': RUN, 'category': 'db-error', 'action': 'merge-place', 'db': 'geo', 'id': dup, 'into': 'place:golgotha', 'verses_moved': n_pv, 'note': 'A5 duplicate Golgotha pin folded into place:golgotha'})
        if DRY: continue
        have = {x[0] for x in gdb.execute("select osis from place_verse where place_id='place:golgotha'")}
        for row in gdb.execute('select osis, book, chapter, verse, ord from place_verse where place_id=?', (dup,)).fetchall():
            if row[0] not in have: gdb.execute("insert into place_verse values('place:golgotha',?,?,?,?,?)", row); have.add(row[0])
        for t in ('place_verse', 'candidate', 'geometry', 'grok_match'):
            gdb.execute('delete from %s where place_id=?' % t, (dup,))
        gdb.execute('delete from place_link where place_id=? or other_id=?', (dup, dup))
        gdb.execute('delete from place where id=?', (dup,))
        gdb.execute('insert or replace into place_merge values(?,?,?,?,?)', (dup, 'place:golgotha', r[0], 'duplicate Golgotha / place of a skull (Theographic same_as, OpenBible id a631d35)', RUN))
    if not DRY and gdb.execute("select 1 from place where id='place:golgotha'").fetchone():
        gdb.execute("update place set mentions=(select count(distinct osis) from place_verse where place_id='place:golgotha') where id='place:golgotha'")
    # D2: status column for the map/cards: accuracy review tag status when the place is tagged, else 'ambiguous' for every disputed place
    if not DRY:
        oc = sqlite3.connect('file:%s?mode=ro' % ONTO_DB, uri=True)
        tagged = dict(oc.execute("select id, status from interp_index where type='Place' or id like 'place:%'").fetchall()) if oc.execute("select 1 from sqlite_master where name='interp_index'").fetchone() else {}
        before = dict(gdb.execute('select id, interpretive_status from place where interpretive_status is not null').fetchall())
        gdb.execute('update place set interpretive_status=null')
        n = 0
        for (pid, d) in gdb.execute('select id, disputed from place').fetchall():
            st = tagged.get(pid) or ('ambiguous' if d else None)
            if st: gdb.execute('update place set interpretive_status=? where id=?', (st, pid)); n += 1
        after = dict(gdb.execute('select id, interpretive_status from place where interpretive_status is not null').fetchall())
        if before != after: gl.append({'run': RUN, 'category': 'interpretation-rule', 'action': 'status-column', 'db': 'geo', 'id': 'place.interpretive_status', 'note': '%d places carry a status (accuracy review tag, else ambiguous for disputed=1)' % n})
        gdb.execute("insert or replace into meta values('interp', ?)", ('%s: place.interpretive_status + place_merge (Golgotha duplicates folded)' % IV,))
    gdb.execute('rollback' if DRY else 'commit')
except Exception:
    gdb.execute('rollback'); raise
LOG.extend(gl)
print('geo: %s' % ', '.join('%s %s' % (x['action'], x['id']) for x in gl))
if LOG and not DRY:
    with open(CHANGELOG, 'a', encoding='utf-8') as f:
        for l in LOG: f.write(json.dumps(l, ensure_ascii=False) + '\n')
    print('wrote %d changelog lines -> %s' % (len(LOG), CHANGELOG.name))
else: print('no changes to log' if not DRY else 'dry run: nothing written')
