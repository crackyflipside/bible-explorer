"""One-time corrections from the accuracy reviewer audit (audit/audit-report.md, sample.csv; 2026-12-08).
Runs after grok_load.py and before eval.py. Edits data/ontology.sqlite and data-private/ontology-esv.sqlite in ONE transaction.
Every change -> ontology/fixes/changelog.jsonl (audit_ref, category, action, db, old, new, method=correction). No ESV text is logged:
private rows carry only ids, refs, relation names, confidences and attributions.  Usage: python3 fixes/apply_fixes.py [--dry]"""
import sys, json, re, sqlite3, bisect, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
from common import *
from vocab import RELS
FIXV = 'fix-1.0.0'
SRC = 'src:accuracy-audit'
DRY = '--dry' in sys.argv
COLS = ('id', 'src', 'rel', 'dst', 'ref_start', 'ref_end', 'source_id', 'method', 'confidence', 'version', 'attribution', 'note', 'props')
o = sqlite3.connect(ONTO_DB); o.execute('pragma journal_mode=delete'); o.execute('pragma synchronous=normal')   # NOT common.connect: journal_mode=off cannot roll back
o.execute('attach ? as p', (str(ESV_DB),)); o.execute('pragma p.journal_mode=delete')
o.isolation_level = None; o.execute('begin')
META_K = [r[1] for r in o.execute('pragma main.table_info(meta)')][0]
if o.execute('select 1 from main.meta where %s=?' % META_K, ('fixes',)).fetchone(): sys.exit('fixes already applied: rebuild first (see ontology/README.md)')
LOG = []; CNT = collections.Counter()
def log(ref, cat, action, db, old, new, note=''):
    LOG.append({'audit_ref': ref, 'category': cat, 'action': action, 'db': 'open' if db == 'main' else 'private', 'old': old, 'new': new, 'method': 'correction', 'note': note, 'fix_version': FIXV})
    CNT[(cat, action)] += 1
def row(db, id):
    r = o.execute('select * from %s.edge where id=?' % db, (id,)).fetchone()
    return dict(zip(COLS, r)) if r else None
def P(d): return json.loads(d['props']) if d.get('props') else {}
def dele(db, id, ref, cat, note=''):
    old = row(db, id)
    if not old: return False
    o.execute('delete from %s.edge where id=?' % db, (id,)); log(ref, cat, 'delete', db, old, None, note); return True
def upd(db, id, ref, cat, note='', props=None, **chg):
    old = row(db, id)
    if not old: return False
    new = dict(old); new.update(chg)
    pr = P(old); pr.setdefault('orig_method', old['method']); pr.update(props or {}); new['props'] = json.dumps(pr, ensure_ascii=False)
    new['method'] = 'correction'; new['version'] = BUILD_VERSION + '+' + FIXV
    if any(k in chg for k in ('src', 'rel', 'dst', 'ref_start')):
        dup = o.execute('select id from %s.edge where src=? and rel=? and dst=? and coalesce(ref_start,"")=coalesce(?,"") and id<>?' % db, (new['src'], new['rel'], new['dst'], new['ref_start'], id)).fetchone()
        if dup:
            o.execute('delete from %s.edge where id=?' % db, (id,)); log(ref, cat, 'delete-duplicate-after-repoint', db, old, {'kept': dup[0]}, note); return True
    o.execute('update %s.edge set %s where id=?' % (db, ','.join('%s=?' % c for c in COLS[1:])), [new[c] for c in COLS[1:]] + [id])
    log(ref, cat, 'update', db, old, new, note); return True
def add(db, src, rel, dst, ref, cat, conf, ref_start=None, ref_end=None, attribution=None, note=None, props=None, source=SRC):
    assert rel in RELS, rel
    id = 'e:' + h(src, rel, dst, source, ref_start or '', 'fix', n=14)
    if o.execute('select 1 from %s.edge where id=? or (src=? and rel=? and dst=? and coalesce(ref_start,"")=coalesce(?,""))' % db, (id, src, rel, dst, ref_start)).fetchone(): return None
    pr = dict(props or {}); pr['orig_method'] = None
    new = dict(zip(COLS, (id, src, rel, dst, ref_start, ref_end or ref_start, source, 'correction', conf, BUILD_VERSION + '+' + FIXV, attribution, note, json.dumps(pr, ensure_ascii=False))))
    o.execute('insert into %s.edge values(%s)' % (db, ','.join('?' * 13)), [new[c] for c in COLS]); log(ref, cat, 'add', db, None, new); return id
def add_obj(id, typ, label, ref, cat, subtype=None, props=None, aliases=()):
    if o.execute('select 1 from main.object where id=?', (id,)).fetchone(): return False
    o.execute('insert into main.object values(?,?,?,?,?,?,?,?,?)', (id, typ, label, subtype, json.dumps(props or {}, ensure_ascii=False), SRC, 'correction', 0.9, BUILD_VERSION + '+' + FIXV))
    for a in aliases: o.execute('insert into main.alias values(?,?,?)', (id, a, SRC))
    log(ref, cat, 'add-object', 'main', None, {'id': id, 'type': typ, 'label': label, 'subtype': subtype, 'props': props, 'aliases': list(aliases)}); return True

# ---------- shared lookups
B = sqlite3.connect(BIBLE_DB)
vord = {r[0]: r[1] for r in B.execute('select osis, ord from verse')}; ordv = {v: k for k, v in vord.items()}
KJV = {r[0]: r[1] for r in B.execute("select osis, text from verse_text where translation='KJV'")}
def V(x): return vord.get((x or '').replace('verse:', ''))
def bk(x): return x.split('.')[0]
def ch(x): return int(x.split('.')[1])
def within(x, rng):  # rng 'Book.c.v-Book.c.v' or 'Book.c.v' or 'Book.c'
    a, _, b = rng.partition('-')
    def lo(r): return V(r) if r.count('.') == 2 else V(r + '.1')
    def hi(r):
        if r.count('.') == 2: return V(r)
        n = 1
        while V('%s.%d' % (r, n + 1)): n += 1
        return V('%s.%d' % (r, n))
    b = b or a
    if '.' not in b: b = '.'.join(a.split('.')[:-1] + [b]) if a.count('.') == 2 else a.split('.')[0] + '.' + b
    x = V(x); return x is not None and lo(a) <= x <= hi(b)
o.execute("insert or ignore into main.source values(?,?,?,?,?,?,?,?,?)", (SRC, 'accuracy reviewer audit of onto-1.0.0 (2026-12-08); corrections applied by Bible Explorer', 'internal QA record (no third-party text)', None, 'audit/audit-report.md + sample.csv', '2026-12-08', 'audit-report.md', None, 'Corrections from the independent audit; see ontology/fixes/changelog.jsonl'))
o.execute("insert or ignore into p.source values(?,?,?,?,?,?,?,?,?)", (SRC, 'accuracy reviewer audit of onto-1.0.0 (2026-12-08)', 'internal QA record', None, 'audit/audit-report.md', '2026-12-08', 'audit-report.md', None, 'Corrections from the independent audit'))
o.execute("update main.relation set domain=? where rel='mentions'", (RELS['mentions'][0],))

# =====================================================================================================================
# S1  specific wrong facts (audit section 3 and 4a/4e)
C1 = 'specific'
dele('main', 'e:3485fa98b99ce6', '#54 e:3485fa98b99ce6', C1, 'direction and relation wrong: John cannot prefigure Elijah')
add('main', 'person:elijah-1131', 'prefigures', 'person:john-the-baptist', '#54', C1, 0.8, 'Matt.17.12', 'Matt.17.13',
    attribution='Typology stated by Jesus: John is the Elijah who was to come (Matt.11.14; Matt.17.12-13; cf. Luke.1.17; Mal.4.5-6) (interpretation)',
    note='replaces reversed e:3485fa98b99ce6; John fulfils prophecy:elijah-will-come via Matt.11.14 / Matt.17.10 / Luke.1.17 (existing fulfills edges)')
dele('main', 'e:e7675076319d7a', '#59 e:e7675076319d7a', C1, 'John.8.56 is anticipation, not typology; the Isaac type (Heb.11.17-19) already exists as its own edge')
if upd('main', 'e:7fa5be506aa262', '#77 e:7fa5be506aa262', C1, 'Peter only named as a faction slogan (1Cor.1.12)', rel='mentions', src='event:chloes-report', dst='person:simon-peter', ref_start='1Cor.1.12', ref_end='1Cor.1.12',
       props={'was': 'person:simon-peter participant_in event:chloes-report'}): pass
# Melchizedek duplicate
m1, m2 = row('main', 'e:741514ad181e87'), row('main', 'e:7fde06dabd5b66')
if m1 and m2:
    upd('main', 'e:741514ad181e87', '4e.2 Melchizedek duplicate', C1, 'merged duplicate prefigures edge', props={'also_ref': 'Heb.7.15-17'})
    dele('main', 'e:7fde06dabd5b66', '4e.2 Melchizedek duplicate', C1, 'duplicate of e:741514ad181e87 (Heb.7.15-17 kept in props.also_ref)')

# =====================================================================================================================
# S2  tribes / kingdoms vs patriarchs (audit 4c)
C2 = 'tribe-split'
for gid, lab, kind, al, partof in [('group:tribe-of-ephraim', 'Tribe of Ephraim', 'tribe', ['Ephraim', 'Ephraimites'], 'group:tribe-of-joseph'),
                                   ('group:tribe-of-manasseh', 'Tribe of Manasseh', 'tribe', ['Manasseh', 'Manassites'], 'group:tribe-of-joseph'),
                                   ('group:kingdom-of-israel', 'Kingdom of Israel (northern kingdom; also called Ephraim)', 'kingdom', ['Israel', 'Ephraim', 'Northern kingdom'], None),
                                   ('group:kingdom-of-judah', 'Kingdom of Judah (southern kingdom)', 'kingdom', ['Judah', 'Southern kingdom'], None)]:
    add_obj(gid, 'Group', lab, '4c', C2, kind, {'kind': kind, 'note': 'added by audit fix: tribes/kingdoms kept apart from the patriarch persons'}, al)
    if partof: add('main', gid, 'part_of', partof, '4c', C2, 0.9, note='Joseph tribe divided into Ephraim and Manasseh (Gen.48.5; Josh.14.4)')
for gid in ['group:tribe-of-%s' % t for t in 'reuben simeon levi judah dan naphtali gad asher issachar zebulun joseph benjamin'.split()]:
    nm = gid.split('-of-')[1].capitalize()
    if not o.execute('select 1 from main.alias where object_id=? and name=?', (gid, nm)).fetchone():
        o.execute('insert into main.alias values(?,?,?)', (gid, nm, SRC)); log('4c', C2, 'add-alias', 'main', None, {'object_id': gid, 'name': nm})
if not o.execute("select 1 from main.alias where object_id='group:nation-of-israel' and name='Israel'").fetchone():
    o.execute("insert into main.alias values('group:nation-of-israel','Israel',?)", (SRC,)); log('4c', C2, 'add-alias', 'main', None, {'object_id': 'group:nation-of-israel', 'name': 'Israel'})
PATR = {'person:reuben': 'reuben', 'person:simeon-2741': 'simeon', 'person:levi-patriarch': 'levi', 'person:judah-patriarch': 'judah', 'person:dan': 'dan', 'person:naphtali': 'naphtali',
        'person:gad-1262': 'gad', 'person:asher': 'asher', 'person:issachar-645': 'issachar', 'person:zebulun': 'zebulun', 'person:joseph-son-of-jacob': 'joseph',
        'person:benjamin-patriarch': 'benjamin', 'person:ephraim': 'ephraim', 'person:manasseh-son-of-joseph': 'manasseh', 'person:jacob-israel': 'israel'}
KEEP_ALL = ['Exod.1.1-6', 'Exod.6.14-16', '1Chr.2.1-4', 'Matt.1.2-3', 'Luke.3.23-38', 'Acts.7.8-16', 'Heb.11.20-22', 'Ruth.4.12', 'John.4.5-6', 'John.4.12', 'Josh.24.32',
            'Exod.13.19', '1Chr.5.1-3', '1Chr.7.14-23', 'Heb.7.9-10', 'Rom.9.10-13', 'Mal.1.2-3', 'Hos.12.2-4', 'Hos.12.12', 'Num.26.59', 'Exod.2.1', '1Chr.1.34', 'Ps.105.17-23']
KEEP_RE = {'israel': r"\bAbraham\b|\bIsaac\b|\bEsau\b|\bLaban\b|\bRachel\b|\bLeah\b|father Jacob|Jacob our father|Jacob's|Jacob’s|God of Jacob|Jacob (?:his|my) (?:son|father)|Jacob begat",
           'judah': r"\bTamar\b|\bOnan\b|\bShelah\b|\bPharez\b|\bPerez\b|\bZarah\b|\bZerah\b|Judah begat", 'joseph': r"Joseph's bones|bones of Joseph|Joseph’s|Joseph's|\bPharaoh\b|was sold"}
DIVIDED = ['1Kgs.12-2Kgs.25', '2Chr.10-2Chr.36']
PROPH = {'Isa', 'Jer', 'Lam', 'Ezek', 'Hos', 'Joel', 'Amos', 'Obad', 'Mic', 'Nah', 'Hab', 'Zeph', 'Zech'}
def in_divided(x):
    b, c = bk(x), ch(x)
    return (b == '1Kgs' and c >= 12) or b == '2Kgs' or (b == '2Chr' and c >= 10)
JOSEPH_TRIBE_BOOKS = {'Num', 'Deut', 'Josh', 'Judg', 'Ezek', 'Amos', 'Obad', 'Zech', 'Rev', '1Kgs'}
def tribe_target(pid, ref, text):
    """-> (target id or None to keep the patriarch, why)"""
    t = PATR[pid]
    if not ref or bk(ref) == 'Gen': return None, 'patriarch narrative (Genesis)'
    if any(within(ref, k) for k in KEEP_ALL): return None, 'patriarch named (genealogy / retrospective list)'
    if t in KEEP_RE and re.search(KEEP_RE[t], text or ''): return None, 'patriarch named (context words)'
    tribal = re.search(r'tribes? of|children of|sons of|house of|families of|half', text or '', re.I)
    if t == 'israel':
        if re.search(r'kings? of Israel', text or '') and in_divided(ref): return 'group:kingdom-of-israel', 'Israel = northern kingdom (divided monarchy)'
        return 'group:nation-of-israel', 'Israel/Jacob = the people'
    if t == 'judah':
        if re.search(r'tribe of Judah', text or ''): return 'group:tribe-of-judah', 'tribe of Judah'
        if in_divided(ref) or bk(ref) in PROPH or re.search(r'kings? of Judah', text or ''): return 'group:kingdom-of-judah', 'Judah = southern kingdom'
        return 'group:tribe-of-judah', 'Judah = tribe'
    if t == 'ephraim':
        if re.search(r'mount Ephraim', text or ''): return 'place:mount-ephraim', 'hill country of Ephraim (place)'
        if re.search(r'wood of Ephraim', text or ''): return 'place:forest-of-ephraim', 'forest of Ephraim (place)'
        if not re.search(r'tribe of', text or '') and (bk(ref) in PROPH or in_divided(ref)): return 'group:kingdom-of-israel', 'Ephraim = northern kingdom'
        return 'group:tribe-of-ephraim', 'Ephraim = tribe'
    if t == 'manasseh': return 'group:tribe-of-manasseh', 'Manasseh = tribe'
    if t == 'joseph':
        if bk(ref) in JOSEPH_TRIBE_BOOKS and not within(ref, 'Josh.24.32') or re.search(r'house of Joseph|tribe of Joseph|children of Joseph', text or '') or any(within(ref, k) for k in ['Ps.77.15', 'Ps.78.67', 'Ps.80.1', 'Ps.81.5', '1Chr.7.29', '2Sam.19.20']):
            return 'group:tribe-of-joseph', 'Joseph = tribe (Ephraim+Manasseh)'
        return None, 'Joseph the patriarch'
    return 'group:tribe-of-' + t, '%s = tribe' % t.capitalize()
tri = collections.Counter()
for id, src, ref in o.execute("select id, src, ref_start from main.edge where rel='occurs_in' and src in (%s)" % ','.join('?' * len(PATR)), list(PATR)).fetchall():
    tgt, why = tribe_target(src, ref, KJV.get(ref, ''))
    if tgt:
        if o.execute("select 1 from main.edge where rel='occurs_in' and src=? and ref_start=?", (tgt, ref)).fetchone():
            dele('main', id, '4c', C2, 'verse already tagged with %s (%s)' % (tgt, why))
        else: upd('main', id, '4c', C2, why, src=tgt, props={'was': src, 'sense': why})
        tri['open occurs_in ' + ('israel' if src == 'person:jacob-israel' else 'tribes')] += 1
# private note mentions / media depicts (classify with the note's own range + text; text is not logged)
NT = {r[0]: r[1] for r in o.execute('select id, text from p.study_note')}
MT = {r[0]: (r[1] or '') + ' ' + (r[2] or '') for r in o.execute('select id, title, caption from p.media')}
for id, src, rel, dst, ref, note in o.execute("select id, src, rel, dst, ref_start, note from p.edge where rel in ('mentions','depicts') and dst in (%s)" % ','.join('?' * len(PATR)), list(PATR)).fetchall():
    nm = re.search(r'name "([^"]+)"', note or ''); nm = nm.group(1) if nm else ''
    if dst == 'person:jacob-israel' and nm == 'Jacob' and bk(ref or 'Gen') not in PROPH and bk(ref or 'Gen') != 'Ps': continue
    text = NT.get(src) or MT.get(src) or ''
    tgt, why = tribe_target(dst, ref, text)
    if tgt:
        if o.execute('select 1 from p.edge where src=? and rel=? and dst=?', (src, rel, tgt)).fetchone(): dele('p', id, '4c', C2, 'already linked to %s (%s)' % (tgt, why))
        else: upd('p', id, '4c', C2, why, dst=tgt, props={'was': dst, 'sense': why})
        tri['private %s %s' % (rel, 'israel' if dst == 'person:jacob-israel' else 'tribes')] += 1
print('S2 tribes', dict(tri))

# =====================================================================================================================
# S3  disputed namesake merges -> separate objects + same_as candidates labelled disputed (audit 4d)
C3 = 'disputed-merge'
for id, ref in o.execute("select id, ref_start from main.edge where src='person:caleb-537' and rel='occurs_in' and ref_start like '1Chr.2.%'").fetchall():
    upd('main', id, '4d Caleb', C3, 'Caleb son of Hezron line (1Chr.2.18-50), kept apart from Caleb son of Jephunneh', src='person:caleb-538', props={'was': 'person:caleb-537'})
for id, ref in o.execute("select id, ref_start from p.edge where dst='person:caleb-537' and ref_start like '1Chr.2.%'").fetchall():
    upd('p', id, '4d Caleb', C3, 'note on the Hezron line', dst='person:caleb-538', props={'was': 'person:caleb-537'})
add('main', 'person:caleb-538', 'same_as', 'person:caleb-537', '4d Caleb', C3, 0.4, attribution='Identification disputed: some read 1Chr.2.49 (Achsah daughter of Caleb, cf. Josh.15.16) as linking Caleb son of Hezron with Caleb son of Jephunneh; others see two men (interpretation)',
    props={'reversible': True, 'status': 'disputed', 'candidate': True})
add_obj('person:james-the-less', 'Person', 'James the Less (son of Mary)', '4d James', C3, None, {'note': 'Mark.15.40 "James the less", son of a Mary (Matt.27.56; Mark.16.1; Luke.24.10); split from person:james-brother-of-jesus by audit fix', 'isProperName': True}, ['James', 'James the less'])
for v in ['Matt.27.56', 'Mark.15.40', 'Mark.16.1', 'Luke.24.10']:
    for id, in o.execute("select id from main.edge where src='person:james-brother-of-jesus' and rel='occurs_in' and ref_start=?", (v,)).fetchall():
        upd('main', id, '4d James', C3, 'James son of Mary ("the less"), identity with the Lord\'s brother disputed', src='person:james-the-less', props={'was': 'person:james-brother-of-jesus'})
    for id, in o.execute("select id from p.edge where dst='person:james-brother-of-jesus' and ref_start=?", (v,)).fetchall():
        upd('p', id, '4d James', C3, 'note on James son of Mary', dst='person:james-the-less', props={'was': 'person:james-brother-of-jesus'})
add('main', 'person:james-the-less', 'same_as', 'person:james-brother-of-jesus', '4d James', C3, 0.4, attribution='Traditional identification (e.g. Jerome) of James the Less with James the brother of the Lord; disputed (interpretation)', props={'reversible': True, 'status': 'disputed', 'candidate': True})
add('main', 'person:james-the-less', 'same_as', 'person:james-son-of-alphaeus', '4d James', C3, 0.4, attribution='Traditional identification of James the Less with the apostle James son of Alphaeus; disputed (interpretation)', props={'reversible': True, 'status': 'disputed', 'candidate': True})
for id, in o.execute("select id from main.edge where src='person:james-brother-of-jesus' and rel='member_of' and dst in ('group:apostles','group:apostles-the-eleven') and method='open-data import'").fetchall():
    upd('main', id, '4d James', C3, 'membership of the Twelve rests on identifying the Lord\'s brother with James son of Alphaeus', confidence=0.4,
        attribution='Theographic follows the identification of James the Lord\'s brother with the apostle James son of Alphaeus; disputed (interpretation)', props={'status': 'disputed'})

# =====================================================================================================================
# S4  context-aware re-resolution of every name the Grok batches gave (audit 4a, 5.1)
C4 = 'resolver'
from resolver import Ctx2
from grok_load import RUNS, VARIANTS
class _DB:  # Ctx reads main tables through the shared connection
    pass
ctx = Ctx2(o)
NAMES = collections.defaultdict(set)
for oid, lab in o.execute('select id, label from main.object'):
    b = re.sub(r'\s*\(.*\)$', '', lab or '').strip().lower()
    if b: NAMES[oid].add(b); NAMES[oid].add(re.sub(r'[^a-z]', '', b))
for oid, nm in o.execute('select object_id, name from main.alias'): NAMES[oid].add(nm.lower()); NAMES[oid].add(re.sub(r'[^a-z]', '', nm.lower()))
def name_ok(x, name):
    n = VARIANTS.get(name.lower(), name.lower()); ns = NAMES.get(x, set())
    return n in ns or re.sub(r'[^a-z]', '', n) in ns or any(z.startswith(n + ' ') or z.endswith(' ' + n) or z == 'mount ' + n or z == 'valley of ' + n for z in ns)
KINGS = {r[0] for r in o.execute("select src from main.edge where rel='member_of' and dst in ('group:kings-of-judah','group:kings-of-israel-north','group:kings-of-israel-united')")}
res = collections.Counter()
def find_old(rel, ref, fixed_end, fixed_id, name):
    """existing Grok edge(s) for this item: rel, ref_start, the known endpoint, and the other endpoint name-matched"""
    col_f, col_o = ('dst', 'src') if fixed_end == 'dst' else ('src', 'dst')
    q = "select id, %s from main.edge where rel=? and source_id='src:grok-extraction' and %s=?" % (col_o, col_f) + (' and ref_start=?' if ref else ' and ref_start is null')
    rows = o.execute(q, (rel, fixed_id, ref) if ref else (rel, fixed_id)).fetchall()
    return [(i, x) for i, x in rows if name_ok(x, name)]
def apply(rel, ref, fixed_end, fixed_id, name, new, conf, item, gate=True):
    olds = find_old(rel, ref, fixed_end, fixed_id, name)
    if not olds: return
    for eid, old in olds:
        if ':' in name: continue
        res['checked'] += 1
        king = rel in ('succeeded_by', 'rules_over') or old in KINGS or (new in KINGS if new else False)
        if new is None:
            if row('main', eid)['confidence'] > 0.4:
                upd('main', eid, '4a resolver', C4, 'context resolver finds no unique candidate for "%s" (%s)' % (name, item), confidence=0.4, props={'resolution': 'ambiguous'})
                res['ambiguous'] += 1; res['ambiguous_king_or_succession'] += king
        elif new != old:
            if not gate: upd('main', eid, '4a resolver', C4, 'new candidate fails the in-range check for "%s"' % name, confidence=0.4, props={'resolution': 'ambiguous'}); res['ambiguous'] += 1; continue
            upd('main', eid, '4a resolver', C4, 'context resolver: "%s" (%s)' % (name, item), **({'src': new} if fixed_end == 'dst' else {'dst': new}), confidence=round(min(conf, 0.9), 2), props={'resolved_from': old})
            res['changed'] += 1; res['changed_king_or_succession'] += king
lines = []
for bdir in sorted(p for p in RUNS.iterdir() if (p / 'output.txt').exists()):
    for i, raw in enumerate((bdir / 'output.txt').read_text().splitlines()):
        raw = raw.strip()
        if raw and not raw.startswith('#'): lines.append(('%s:%d' % (bdir.name, i + 1), [x.strip() for x in raw.split('|')]))
def ev_id(sl):
    return 'event:' + sl + '-g' if o.execute("select 1 from main.object where id=? and method='grok extraction'", ('event:' + sl + '-g',)).fetchone() else 'event:' + sl
for item, f in lines:
    k = f[0]
    try:
        if k == 'G':
            _, sl, lab, kind, anchors, members, partof = (f + [''] * 7)[:7]
            rs = [ctx.rng(x) for x in anchors.split(';') if x.strip()]
            if not rs or None in rs: continue
            gid = 'group:' + sl; ms = [x for x in members.split(',') if x.strip()]
            for m in ms:
                e_, c = ctx.resolve(m, rs[0], ('Person', 'Group'), window=20)
                apply('member_of', rs[0][0], 'dst', gid, m, e_, c, item)
        elif k == 'C':
            _, sl, lab, anchors, parties, sign, desc = (f + [''] * 7)[:7]
            rs = [ctx.rng(x) for x in anchors.split(';') if x.strip()]
            if not rs or None in rs: continue
            for pn in [x for x in parties.split(',') if x.strip()]:
                e_, c = ctx.resolve(pn, rs[0], ('Person', 'Group', 'DivineName'), window=30)
                apply('party_to', rs[0][0], 'dst', 'covenant:' + sl, pn, e_, c, item)
        elif k == 'E':
            _, sl, title, rr, parts, places, themes = (f + [''] * 7)[:7]
            r = ctx.rng(rr)
            if not r: continue
            eid = ev_id(sl); R = set(ctx.ords(r))
            pl = [ctx.resolve(x, r, ('Place',))[0] for x in places.split(',') if x.strip()]
            pts = [x for x in parts.split(',') if x.strip()]
            first = [ctx.resolve(x, r, ('Person', 'Group', 'DivineName'))[0] for x in pts]
            for pn in pts:
                e_, c = ctx.resolve(pn, r, ('Person', 'Group', 'DivineName'), co=tuple(x for x in pl + first if x))
                gate = bool(e_) and (ctx.text_has(r, pn) or any(x in R or abs(x - min(R)) < 60 for x in ctx.occ.get(e_, [])[:5000]))
                apply('participant_in', r[0], 'dst', eid, pn, e_, c, item, gate)
            for pn in [x for x in places.split(',') if x.strip()]:
                e_, c = ctx.resolve(pn, r, ('Place',), co=tuple(x for x in first if x))
                apply('occurred_at', r[0], 'src', eid, pn, e_, c, item)
        elif k == 'R':
            _, a, rel, b, rr, note = (f + [''] * 6)[:6]
            r = ctx.rng(rr)
            if not r: continue
            T = ('Person', 'Group', 'Place', 'DivineName', 'Event', 'Covenant')
            ea, ca = ctx.resolve(a, r, T, window=10)
            eb, cb = (b, 1.0) if b.startswith(('book:', 'chapter:', 'verse:')) else ctx.resolve(b, r, T, window=10, co=(ea,), pred=ea if rel == 'succeeded_by' else None)
            if rel == 'succeeded_by' and ':' not in a: ea, ca = ctx.resolve(a, r, T, window=10, succ=eb)
            elif ':' not in a and eb: ea, ca = ctx.resolve(a, r, T, window=10, co=(eb,))
            # locate the existing edge by name on both ends
            q = o.execute("select id, src, dst from main.edge where rel=? and source_id='src:grok-extraction' and ref_start=?", (rel, r[0])).fetchall()
            for eid_, s_, d_ in q:
                if not ((s_ == a or name_ok(s_, a)) and (d_ == b or name_ok(d_, b))): continue
                chg = {}
                if ':' not in a:
                    res['checked'] += 1
                    if ea and ea != s_: chg['src'] = ea
                if ':' not in b and not b.startswith(('book:', 'chapter:', 'verse:')):
                    res['checked'] += 1
                    if eb and eb != d_: chg['dst'] = eb
                king = rel in ('succeeded_by', 'rules_over') or s_ in KINGS or d_ in KINGS
                if chg:
                    upd('main', eid_, '4a resolver', C4, 'context resolver (%s %s %s, %s)' % (a, rel, b, item), confidence=round(min(ca, cb, 0.9), 2), props={'resolved_from': [s_, d_]}, **chg)
                    res['changed'] += len(chg); res['changed_king_or_succession'] += len(chg) * king
                elif (':' not in a and not ea) or (':' not in b and not eb and not b.startswith(('book:', 'chapter:', 'verse:'))):
                    upd('main', eid_, '4a resolver', C4, 'no unique candidate (%s)' % item, confidence=0.4, props={'resolution': 'ambiguous'}); res['ambiguous'] += 1; res['ambiguous_king_or_succession'] += king
                if rel in ('succeeded_by', 'rules_over'): res['king_or_succession_edges'] += 1
    except Exception as ex:
        print('S4 error', item, repr(ex))
print('S4 resolver', dict(res))
# audit 4a expectations (forced if the resolver did not reach them)
EXPECT = [('e:c7a88de0ed5f51', 'src', 'person:herod-agrippa-i'), ('e:3599139acbdc0c', 'dst', 'person:ahaziah-120'), ('e:e17b9253526a1c', 'dst', 'person:jehoram-803'),
          ('e:45ea24ad195b2d', 'dst', 'person:jehoahaz-784'), ('e:2cacf59be1d731', 'src', 'person:pharaoh-2330')]
for eid, end, want in EXPECT:
    r_ = row('main', eid)
    if r_ is None: print('S4 note: edge merged away', eid); continue
    if r_[end] != want: upd('main', eid, '4a ' + eid, C1, 'audit-specified id', **{end: want}); print('S4 forced', eid)

# =====================================================================================================================
# S5  group-membership evidence verses must name the member (audit 4g)
C5 = 'membership-evidence'
GK = {'israelites': r'Israel|Hebrew', 'nation-of-israel': r'Israel|Hebrew', 'the-twelve-apostles': r'twelve|apostle|disciple', 'apostles': r'apostle|twelve|disciple', 'apostles-the-eleven': r'eleven|apostle|disciple',
      'apostles-post-ascension': r'apostle', 'pharisees': r'Pharisee', 'priests-aaronic': r'priest', 'judges-of-israel': r'judge', 'kings-of-israel-united': r'king|reign', 'kings-of-judah': r'king|reign',
      'kings-of-israel-north': r'king|reign', 'writing-prophets': r'prophet|word of the LORD|vision|burden', 'moabites': r'Moab', 'edomites': r'Edom', 'babylonians': r'Babylon|Chalde', 'persians': r'Persia|Mede|Median',
      'romans': r'Roman|Rome|Caesar|governor|centurion', 'seven-deacons': r'seven|chose|deacon', 'church-in-jerusalem': r'church|elders|apostles|brethren|Jerusalem', 'genealogy-of-jesus': r'begat|son of|which was the son',
      'disciples-of-john': r'disciple', 'scribes': r'scribe', 'sadducees': r'Sadducee', 'chief-priests': r'priest', 'herodians': r'Herodian', 'samaritans': r'Samaria', 'levites': r'Levi', 'line-of-cain': r'Cain|begat',
      'egyptians': r'Egypt', 'philistines': r'Philistin', 'canaanites': r'Canaan', 'amalekites': r'Amale', 'ammonites': r'Ammon', 'assyrians': r'Assyria', 'gentiles': r'Gentile|Greek|nations', 'magi': r'wise men'}
def gk(g):
    s = g.split(':')[1]
    if s.startswith('tribe-of-'): t = s[9:].capitalize(); return {'Levi': r'Levi', 'Joseph': r'Joseph|Ephraim|Manasseh'}.get(t, t + '|' + t + 'ite')
    return GK.get(s)
def nm_re(x):
    ns = sorted({n for n in NAMES.get(x, ()) if ' ' not in n and len(n) > 2} | {re.sub(r'\s*\(.*\)$', '', (o.execute('select label from main.object where id=?', (x,)).fetchone() or [''])[0]).split(' ')[0].lower()})
    ns = [n for n in ns if n]
    return re.compile(r'\b(%s)\b' % '|'.join(re.escape(n) for n in ns), re.I) if ns else None
mem = collections.Counter()
for id, src, dst, rs, re_, meth in o.execute("select id, src, dst, ref_start, ref_end, method from main.edge where rel='member_of'").fetchall():
    kw = gk(dst); nr = nm_re(src)
    if not kw or not nr: mem['no-keyword-rule'] += 1; continue
    lim = {'group:genealogy-of-jesus': ['Matt.1.1-17', 'Luke.3.23-38']}.get(dst)
    def good(v): t = KJV.get(v, ''); return bool(nr.search(t) and re.search(kw, t)) and (not lim or any(within(v, l) for l in lim))
    if rs:
        span = [ordv[x] for x in range(V(rs), (V(re_) or V(rs)) + 1)]
        if any(good(v) for v in span): mem['ok-as-is'] += 1; continue
    occ = sorted(ctx.occ.get(src, []), key=lambda x: abs(x - (V(rs) or x)))
    hit = next((ordv[x] for x in occ if good(ordv[x])), None)
    if hit:
        upd('main', id, '4g', C5, 'evidence verse names the member and the group', ref_start=hit, ref_end=hit, props={'evidence': 'member-named', 'anchor_was': [rs, re_]}); mem['re-pointed'] += 1
    else:
        upd('main', id, '4g', C5, 'no verse found that names the member with the group', props={'evidence': 'anchor-only' if rs else 'unreferenced'}); mem['anchor-only' if rs else 'unreferenced'] += 1
# Darius the Mede is not one of the Persians of Ezra (audit 4g)
for id, in o.execute("select id from main.edge where src='person:darius-980' and dst='group:persians' and rel='member_of'").fetchall():
    upd('main', id, '4g darius-980', C1, 'Darius the Mede (Dan.5.31); group is "Persians and Medes"', ref_start='Dan.5.31', ref_end='Dan.5.31', props={'evidence': 'member-named'})
print('S5 membership', dict(mem))

# =====================================================================================================================
# S6  divine-name sense filter (audit 4b)
C6 = 'divine-names'
WG = collections.defaultdict(list)
for osis, strong, gloss in B.execute("select osis, strong, gloss from word where strong in ('G3962','G2316','G2962G','G2962H','H0430G','H0430H','H0430I')"):
    if osis not in vord and osis.endswith('.0'): osis = osis[:-1] + '1'
    WG[(osis, strong[:5] if strong.startswith('G') else 'H0430')].append(gloss or '')
def initial(text, word):
    """True if every capitalised occurrence of word starts a sentence or a speech ('saying, Father ...')"""
    occ = [m.start() for m in re.finditer(r'\b%s\b' % word, text)]
    if not occ: return None
    return all(re.search(r'(^|[.;:?!]\s*|,\s*|\(\s*|¶\s*)$', text[:i]) and not re.search(r'(Abba,|O)\s*$', text[:i]) for i in occ)
dn = collections.Counter()
MANUAL_EXCL = {('Phil.3.19', 'divine:theos'): 'figurative: "whose God is their belly"', ('1Kgs.11.33', 'divine:elohim'): 'pagan gods (Ashtoreth, Chemosh, Milcom)'}
for id, v, dst in o.execute("select id, ref_start, dst from main.edge where rel='uses_divine_name' and dst in ('divine:pater','divine:theos','divine:elohim')").fetchall():
    t = KJV.get(v, '')
    if (v, dst) in MANUAL_EXCL: dele('main', id, '4b %s %s' % (v, dst), C6, MANUAL_EXCL[(v, dst)]); dn[dst + ' removed'] += 1; continue
    if dst == 'divine:pater':   # KJV capitalises Father for God; a capital that only starts a sentence/speech is a vocative -> unclear
        ini = initial(t, 'Father')
        if re.search(r'Abba', t) or ini is False: verdict = 'god'
        elif ini is True: verdict = 'ambiguous'
        else: verdict = 'human'
    else:                        # remove only when BOTH the STEPBible gloss and the KJV are lower-case god/gods/goddess
        gl = WG.get((v, 'G2316' if dst == 'divine:theos' else 'H0430'), [])
        if re.search(r'\bGod\b', t) or any(re.search(r'\bGod\b|Elohe', g) for g in gl) and not re.search(r'\bgod(s|dess)?\b', t): verdict = 'god'
        elif any(re.search(r'\bgod(s|dess)?\b', g) for g in gl) or re.search(r'\bgod(s|dess)?\b', t): verdict = 'other'
        else: verdict = 'ambiguous'
    if verdict in ('human', 'other'):
        dele('main', id, '4b sense filter', C6, '%s: %s' % (dst, 'human father' if verdict == 'human' else 'pagan/false god (lower-case gloss)')); dn[dst + ' removed'] += 1
    elif verdict == 'ambiguous':
        upd('main', id, '4b sense filter', C6, 'referent unclear (vocative or no divine gloss)', confidence=0.4, props={'sense': 'ambiguous'}); dn[dst + ' ambiguous'] += 1
    else:
        upd('main', id, '4b sense filter', C6, 'referent is God (STEPBible gloss + KJV)', props={'sense': 'God'}); dn[dst + ' kept'] += 1
if o.execute("select 1 from main.object where id='divine:kyrios'").fetchone():
    for v in sorted({k[0] for k in WG if k[1] == 'G2962'}, key=lambda x: vord.get(x, 0)):
        gG = [g for g in WG.get((v, 'G2962'), [])] if False else None
    KG = collections.defaultdict(list)
    for osis, strong, gloss in B.execute("select osis, strong, gloss from word where strong in ('G2962G','G2962H')"): KG[osis].append((strong, gloss or ''))
    for v, ws in sorted(KG.items(), key=lambda x: vord.get(x[0], 0)):
        if v not in vord: continue
        g = [gl for s_, gl in ws if s_ == 'G2962G']
        if not g: continue   # G2962H = human master / "sir": never tagged
        if any(re.search(r'\bLord\b', x) for x in g):
            voc = all(re.search(r'^Lord[,!]?$|^\[?O\]? ?Lord,$', x.strip()) for x in g if 'Lord' in x)
            add('main', 'verse:' + v, 'uses_divine_name', 'divine:kyrios', '4b kyrios', C6, 0.75 if voc else 0.85, v, v, note="STEPBible G2962G (lord: God/Christ) + capitalised gloss", props={'sense': 'God or Christ', 'vocative_only': voc}); dn['divine:kyrios added'] += 1
        else:
            add('main', 'verse:' + v, 'uses_divine_name', 'divine:kyrios', '4b kyrios', C6, 0.4, v, v, note='STEPBible G2962G but gloss lower-case', props={'sense': 'ambiguous'}); dn['divine:kyrios ambiguous'] += 1
print('S6 divine names', dict(dn))

# =====================================================================================================================
# S7  typology: ESV History-of-Salvation links -> prefigures only when the note asserts typology/fulfilment (audit #83, #85, 4e.3); attributions (4e.2)
C7 = 'typology'
TYP = re.compile(r'prefigur|foreshadow|anticipat|points? (forward|ahead|to)|\btypes?\b|typolog|fulfil|shadow|pattern|picture|culminat|ultimate|climax', re.I)
CON = re.compile(r'contrast|unlike|inferior|rather than|instead|cannot|could not|\bfail|surpass|superior|better than|greater than', re.I)
STRONG = re.compile(r'prefigur|foreshadow|typolog|\btypes? of', re.I)
LABELS = collections.defaultdict(list)
for nid, a, b, lab in o.execute('select note_id, to_start, to_end, label from p.note_link'): LABELS[(nid, a)].append(lab)
ty = collections.Counter()
for id, src, dst, rs, re_, note in o.execute("select id, src, dst, ref_start, ref_end, note from p.edge where rel='prefigures'").fetchall():
    text = NT.get(note, ''); a = dst.replace('verse:', ''); kind = None
    labs = LABELS.get((note, a), [])
    pos = -1
    for l in labs:
        for cand in (l, l.split(' ')[-1] if ' ' in l else l):
            for m_ in re.finditer(re.escape(cand), text):
                if m_.start() >= 0 and (pos < 0): pos = m_.start()
            if pos >= 0: break
        if pos >= 0: break
    if pos >= 0:
        # sentence boundaries only at paren depth 0 (book abbreviations like "Eph. 4:1" sit inside parentheses)
        depth = 0; bounds = [0]
        for i_, ch_ in enumerate(text):
            depth += (ch_ == '(') - (ch_ == ')')
            if depth == 0 and ch_ in '.?!' and text[i_ + 1:i_ + 2] == ' ': bounds.append(i_ + 1)
        bounds.append(len(text))
        s0 = max(b_ for b_ in bounds if b_ <= pos); s1 = min(b_ for b_ in bounds if b_ > pos)
        sent = text[s0:s1]
        op = text.rfind('(', s0, pos); op = op if op >= 0 and text.find(')', op, pos) < 0 else pos
        prev = text.rfind(')', s0, op); clause = text[(prev + 1 if prev >= 0 else s0):op]
    else: sent = clause = text
    if STRONG.search(clause): kind = 'typology'
    elif CON.search(sent): kind = 'contrast'
    elif TYP.search(clause): kind = 'typology'
    else: kind = 'link'
    ref = '#83 e:a971a459650bc6' if id == 'e:a971a459650bc6' else '#85 e:970b818481ac77' if id == 'e:970b818481ac77' else '4e.3'
    if kind == 'typology':
        upd('p', id, ref, C7, 'note asserts typology/fulfilment for this reference', attribution='ESV Study Bible (Crossway), History-of-Salvation note on %s, linking it to %s (interpretation)' % (src.replace('verse:', ''), a), props={'hos_kind': 'typology', 'nt_text': a})
    else:
        upd('p', id, ref, C7, 'note %s; not a typology claim' % ('contrasts' if kind == 'contrast' else 'only cross-references'), rel='cross_references',
            attribution='ESV Study Bible (Crossway), History-of-Salvation note on %s (%s, not typology)' % (src.replace('verse:', ''), 'contrast' if kind == 'contrast' else 'link'), props={'hos_kind': kind, 'was_rel': 'prefigures', 'to_end': re_})
    ty['esv ' + kind] += 1
if row('p', 'e:a971a459650bc6') and row('p', 'e:a971a459650bc6')['rel'] == 'prefigures':
    upd('p', 'e:a971a459650bc6', '#83 e:a971a459650bc6', C1, 'contrast note (Deut.24 divorce provision vs creation design)', rel='cross_references', props={'hos_kind': 'contrast', 'was_rel': 'prefigures'}); ty['#83 forced'] += 1
GROK_TYP = {'person:adam': 'Typology stated in Rom.5.14 (Paul: Adam "the figure of him that was to come") (interpretation)',
            'person:melchisedec': 'Typology stated in Heb.7.1-3 and Heb.7.15-17 (Hebrews, reading Ps.110.4) (interpretation)',
            'person:isaac': 'Typology suggested in Heb.11.17-19 (Isaac received back "in a figure"; Gen.22) (interpretation)',
            'person:jonah': 'Typology stated by Jesus in Matt.12.40 (the sign of Jonah) (interpretation)'}
for id, src, att in o.execute("select id, src, attribution from main.edge where rel='prefigures'").fetchall():
    if src in GROK_TYP and att != GROK_TYP[src]: upd('main', id, '4e.2', C7, 'attribution names the NT text', attribution=GROK_TYP[src]); ty['grok attribution'] += 1
print('S7 typology', dict(ty))

# =====================================================================================================================
# S8  authorship = attributed traditional / scholarly views (audit 4e.1)
C8 = 'authorship'
BB = 'Jewish tradition (b. Bava Batra 14b-15a)'; CH = 'early church tradition (Papias, Irenaeus and others)'
UNDISPUTED_PAUL = {'Rom', '1Cor', '2Cor', 'Gal', 'Phil', '1Thess', 'Phlm'}
def authorship(person, book, chap):
    """-> (status, attribution)"""
    sup = 'named in the book\'s superscription/opening'
    if book == 'Heb': return 'disputed', 'Pauline authorship is a later tradition; Hebrews is anonymous and its author is disputed (Origen: "who wrote it, God knows") (interpretation)'
    if book == 'Job': return 'disputed', '%s ascribes Job to Moses; the book is anonymous and its author disputed (interpretation)' % BB
    if book == 'Deut' and chap == 34: return 'disputed', 'Deut 34 narrates Moses\' death; %s assigns the last verses to Joshua (interpretation)' % BB
    if book in ('1Kgs', '2Kgs'): return 'disputed', '%s ascribes Kings to Jeremiah; the books are anonymous (interpretation)' % BB
    if book == 'Josh' and chap == 24: return 'disputed', 'Josh 24 narrates Joshua\'s death (24.29-33); %s assigns the ending to Eleazar and Phinehas (interpretation)' % BB
    if book == '1Sam' and person == 'person:samuel' and chap >= 25: return 'disputed', 'Samuel dies at 1Sam.25.1; %s assigns the rest to Gad and Nathan (interpretation)' % BB
    if person in ('person:gad-1263', 'person:nathan-2153'): return 'traditional', '%s, inferred from 1Chr.29.29 (interpretation)' % BB
    if book in ('Gen', 'Exod', 'Lev', 'Num', 'Deut'): return 'traditional', 'Mosaic authorship: %s and NT usage; disputed in modern critical scholarship (interpretation)' % BB
    if book in ('Josh', 'Judg', 'Ruth', '1Sam', '2Sam', '1Chr', '2Chr', 'Ezra', 'Lam', 'Esth'): return 'traditional', '%s; the book is anonymous (interpretation)' % BB
    if book in ('Matt', 'Mark', 'Luke', 'John', 'Acts'): return 'traditional', 'Gospel/Acts titles and %s; the text is anonymous (interpretation)' % CH
    if book in ('1John', '2John', '3John'): return 'traditional', '%s; 1 John is anonymous, 2-3 John are from "the elder" (interpretation)' % CH
    if book == 'Rev': return 'traditional', 'the author names himself John (Rev.1.1, 1.9); identification with the apostle is %s and disputed (interpretation)' % CH
    if book in UNDISPUTED_PAUL: return 'accepted', 'author named in the letter opening; accepted by most scholars'
    if book in ('Eph', 'Col', '2Thess', '1Tim', '2Tim', 'Titus'): return 'traditional', 'author named in the letter opening; Pauline authorship disputed in modern scholarship (interpretation)'
    if book in ('1Pet', '2Pet'): return 'traditional', 'author named in the letter opening; Petrine authorship disputed in modern scholarship, especially for 2 Peter (interpretation)'
    if book == 'Jas': return 'traditional', 'author named "James" (Jas.1.1); identification with the Lord\'s brother is %s (interpretation)' % CH
    if book == 'Jude': return 'traditional', 'author named "Jude, brother of James" (Jude.1.1); identification is %s (interpretation)' % CH
    if book == 'Ps': return 'traditional', 'Psalm superscription; the sense of "of David/Asaph" (author, dedication or collection) is debated (interpretation)'
    if book in ('Prov',): return 'traditional', 'superscriptions (Prov.1.1; 10.1; 25.1; 30.1; 31.1) (interpretation)'
    if book == 'Eccl': return 'disputed', 'traditional identification of "the Preacher, son of David" (Eccl.1.1) with Solomon; disputed (interpretation)'
    if book == 'Song': return 'traditional', 'superscription "which is Solomon\'s" (Song.1.1), sense debated (interpretation)'
    if book == 'Isa': return ('traditional', 'superscription (Isa.1.1); unity of authorship of Isa 40-66 disputed in modern scholarship (interpretation)') if chap >= 40 else ('accepted', 'named in the superscription (Isa.1.1)')
    if book == 'Dan': return 'traditional', 'first-person visions (Dan.7-12) and tradition; date and authorship disputed in modern scholarship (interpretation)'
    if book == 'Jonah': return 'traditional', 'third-person narrative about Jonah; authorship is tradition (interpretation)'
    if book == 'Neh': return 'accepted', 'first-person memoir ("the words of Nehemiah", Neh.1.1)'
    if book == 'Zech' and chap >= 9: return 'traditional', 'superscription (Zech.1.1); authorship of Zech 9-14 disputed in modern scholarship (interpretation)'
    return 'accepted', sup
au = collections.Counter()
for id, src, dst in o.execute("select id, src, dst from main.edge where rel='author_of' and method='open-data import'").fetchall():
    t = dst.split(':')[1]; b_ = t.split('.')[0]; c_ = int(t.split('.')[1]) if '.' in t else 0
    st, att = authorship(src, b_, c_)
    upd('main', id, '4e.1 author_of', C8, 'authorship labelled as attributed view', attribution='%s; via Theographic' % att, confidence={'accepted': 0.9, 'traditional': 0.6, 'disputed': 0.4}[st], props={'status': st})
    au[st] += 1
print('S8 authorship', dict(au))

# =====================================================================================================================
# S9  ESV SB chart quotes: Masoretic numbering and mis-parsed refs -> KJV/English spine (audit 4f)
C9 = 'chart-versification'
def mt2en(x):
    b, c, v = x.split('.'); c, v = int(c), int(v)
    M = {('Hos', 2): lambda v: (1, v + 9) if v <= 2 else (2, v - 2), ('Hos', 12): lambda v: (11, 12) if v == 1 else (12, v - 1), ('Hos', 14): lambda v: (13, 16) if v == 1 else (14, v - 1),
         ('Jer', 8): lambda v: (9, 1) if v == 23 else (8, v), ('Jer', 9): lambda v: (9, v + 1), ('Joel', 3): lambda v: (2, v + 27), ('Joel', 4): lambda v: (3, v), ('Mal', 3): lambda v: (4, v - 18) if v >= 19 else (3, v),
         ('Isa', 8): lambda v: (9, 1) if v == 23 else (8, v), ('Isa', 9): lambda v: (9, v + 1), ('Isa', 64): lambda v: (64, v + 1), ('Mic', 4): lambda v: (5, 1) if v == 14 else (4, v), ('Mic', 5): lambda v: (5, v + 1),
         ('Zech', 2): lambda v: (1, v + 17) if v <= 4 else (2, v - 4), ('Deut', 23): lambda v: (22, 30) if v == 1 else (23, v - 1), ('Exod', 22): lambda v: (22, v + 1),
         ('Dan', 6): lambda v: (5, 31) if v == 1 else (6, v - 1), ('Jonah', 2): lambda v: (1, 17) if v == 1 else (2, v - 1)}
    f = M.get((b, c))
    if not f: return None
    c2, v2 = f(v); y = '%s.%d.%d' % (b, c2, v2); return y if y in vord else None
LINKED = ctx.linked
def score(nt, ot):
    ev = LINKED(nt, ot)
    if not ev: return 0
    return 10 if ev == 'xref' else len(ev.split(':')[1].split(','))
cq = collections.Counter()
from esv_parse import link_refs
import zipfile
zs = zipfile.ZipFile(PRIV / 'esvsb.epub').read('OEBPS/Text/d282.resources.xhtml').decode()
LAB = {}
for row_ in re.findall(r'<tr[^>]*>(.*?)</tr>', zs, re.S):
    tds = re.findall(r'<td[^>]*>(.*?)</td>', row_, re.S)
    if len(tds) >= 2:
        for ot in link_refs(tds[0]): LAB[ot[0]] = ot[2]
for id, nt0, nt1, dst, props in o.execute("select id, ref_start, ref_end, dst, props from p.edge where rel='quotes'").fetchall():
    pr = json.loads(props or '{}'); s = dst.replace('verse:', ''); e = pr.get('ot_end', s); nt = (nt0, nt1 or nt0)
    newS, newE, why = s, e, None
    if V(e) is None or V(e) < V(s) or bk(e) != bk(s):   # label range given in Hebrew numbering, e.g. "3:1-5" on a link to Joel 2:28
        m = re.search(r'(\d+):(\d+)\s*[–-]\s*(\d+)\s*$', LAB.get(s, ''))
        span = int(m.group(3)) - int(m.group(2)) if m else 0
        newE = ordv.get(V(s) + span, s) if bk(ordv.get(V(s) + span, s)) == bk(s) else s; why = 'range end re-derived from label span (%s)' % (LAB.get(s, '') or 'no label')
    base = score(nt, (newS, newE))
    cands = []
    mapped = mt2en(newS)
    if mapped and mapped != newS:
        me = mt2en(newE) or mapped
        cands.append((score(nt, (mapped, me if V(me) >= V(mapped) else mapped)), 'Masoretic -> English numbering', mapped, me if V(me) >= V(mapped) else mapped))
    if base == 0:
        for d in (1, -1, 2, -2):
            x = ordv.get(V(newS) + d)
            if x and bk(x) == bk(newS): cands.append((score(nt, (x, x)) - abs(d), 'verse off by %+d' % d, x, x))
    best = max(cands, default=(0, None, None, None))
    if best[0] > base and best[0] >= 2 and (best[1].startswith('Masoretic') or best[0] >= 10):
        newS, newE, why = best[2], best[3], (why + '; ' if why else '') + best[1]
    AUD4F = {'e:896e69487a2896': ('Jer.9.24', 'Jer.9.24', 'Jer 9:23 is Masoretic numbering (English 9:24)'), 'e:01498335cd10e6': ('Jer.9.24', 'Jer.9.24', 'Jer 9:23 is Masoretic numbering (English 9:24)'),
             'e:7628a8d256e330': ('Job.5.13', 'Job.5.13', 'quoted line is Job 5:13 (parse slip)')}
    if id in AUD4F and (newS, newE) == (s, e) or id in AUD4F and newS != AUD4F[id][0]: newS, newE, why = AUD4F[id]
    if (newS, newE) != (s, e):
        upd('p', id, '4f chart %s' % id, C9, why, dst='verse:' + newS, props={'ot_end': newE, 'was': [s, e]}); cq[why.split(';')[-1].strip()[:40]] += 1
print('S9 chart', dict(cq))

# =====================================================================================================================
o.execute('insert into main.meta values(?,?)', ('fixes', FIXV + ' (accuracy review audit 2026-12-08; ontology/fixes/changelog.jsonl)'))
pk = [r[1] for r in o.execute('pragma p.table_info(meta)')]
if pk: o.execute('insert or replace into p.meta(%s,%s) values(?,?)' % (pk[0], pk[1]), ('fixes', FIXV))
summary = collections.Counter(); 
for (c, a), n in CNT.items(): summary[c] += n
print('changes by category', dict(summary))
if DRY:
    o.execute('rollback'); print('DRY RUN: rolled back')
    Path('tmp/fixes_dry.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in LOG))
else:
    o.execute('commit')
    (HERE / 'changelog.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in LOG))
    (HERE / 'summary.json').write_text(json.dumps({'fix_version': FIXV, 'by_category': dict(summary), 'by_category_action': {'%s/%s' % k: v for k, v in sorted(CNT.items())},
        'tribes': dict(tri), 'resolver': dict(res), 'membership': dict(mem), 'divine_names': dict(dn), 'typology': dict(ty), 'authorship': dict(au), 'chart': dict(cq)}, indent=1))
    print('committed; changelog lines', len(LOG))
