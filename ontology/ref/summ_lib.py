"""Shared helpers for the dictionary-summary build (BE-10). Open data only: reads data/reference.sqlite, data/bible.sqlite, data/ontology.sqlite (no ESV text anywhere)."""
import sqlite3, zlib, re, json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'app'))
import refs as REFS
from books import BY_OSIS

REF_DB = R / 'data/reference.sqlite'; SUMM_DB = R / 'data/summaries.sqlite'; BIBLE_DB = R / 'data/bible.sqlite'; ONTO_DB = R / 'data/ontology.sqlite'
CFG_PATH = R / 'ontology/ref/summ/summ_config.json'
KIND_STYLE = {'dictionary': 'body', 'encyclopedia': 'body', 'topical': 'topical', 'topic': 'topical', 'names': 'names'}
def _load_sources():
    """Source order, short tags and style come from summ_config.json, then from data/reference.sqlite's source table, so a newly imported
    encyclopedia (kind dictionary/encyclopedia/topical/names) is picked up with no code change. Unknown sources get a derived tag."""
    cfg = json.load(open(CFG_PATH)) if CFG_PATH.exists() else {}
    spec = dict(cfg.get('sources', {})); rows = []
    try:
        c = sqlite3.connect('file:%s?mode=ro' % REF_DB, uri=True)
        rows = c.execute("select id,name,kind,year from source where kind in ('dictionary','encyclopedia','topical','topic','names')").fetchall(); c.close()
    except Exception: pass
    out = {}
    for i, (sid, name, kind, year) in enumerate(rows):
        sp = spec.get(sid, {})
        tag = sp.get('tag') or re.sub(r"['’]s\b.*$|\s*\(.*$", '', name or sid).strip().split(',')[0] or sid.upper()
        out[sid] = {'tag': tag, 'order': sp.get('order', 100 + i), 'style': sp.get('style') or KIND_STYLE.get(kind, 'body'), 'lead': sp.get('lead', 1), 'name': name, 'year': year}
    seen = {}
    for sid, v in sorted(out.items(), key=lambda kv: kv[1]['order']):     # tags must be unique
        if v['tag'] in seen: v['tag'] = sid.upper()
        seen[v['tag']] = sid
    return out
SOURCES = _load_sources()
SRC_TAG = {k: v['tag'] for k, v in SOURCES.items()}
TAG_SRC = {v: k for k, v in SRC_TAG.items()}
ORDER = [k for k, _ in sorted(SOURCES.items(), key=lambda kv: kv[1]['order'])]
TAG_ALT = '|'.join(re.escape(t) for t in sorted(TAG_SRC, key=len, reverse=True))
def src_index(s): return ORDER.index(s) if s in ORDER else 99
TAGS = re.compile(r'<[^>]+>')
MIN_CONF = 0.8

def ptext(html):
    h = html.replace('<br>', '\n').replace('</p>', '\n').replace('</div>', '\n')
    h = re.sub(r'(?<=\d)\ufffd(?=[A-Za-z])', ' ', h).replace('\ufffd', '’')
    return re.sub(r'[ \t]+', ' ', re.sub(r'\n\s*\n+', '\n', TAGS.sub('', h))).strip()

class DB:
    def __init__(self):
        self.r = sqlite3.connect('file:%s?mode=ro' % REF_DB, uri=True); self.b = sqlite3.connect('file:%s?mode=ro' % BIBLE_DB, uri=True)
        self.o = sqlite3.connect('file:%s?mode=ro' % ONTO_DB, uri=True)
        self._v = {}
    def entities(self):
        return self.r.execute('select id,type,label,mentions from entity where id in (select object_id from entry_link) order by mentions desc, id').fetchall()
    def links(self, oid):
        """[(entry_id, source, title, conf, ptext)] ordered by source order; confident links only unless none are."""
        rows = self.r.execute('select l.entry_id,e.source_id,e.title,l.confidence,e.html from entry_link l join entry e on e.id=l.entry_id where l.object_id=?', (oid,)).fetchall()
        hi = [x for x in rows if x[3] >= MIN_CONF]; low = not hi; use = hi or rows
        use = sorted(use, key=lambda x: (src_index(x[1]), -x[3], x[0]))
        return [(a, b, c, d, ptext(zlib.decompress(h).decode())) for a, b, c, d, h in use], low
    def verse_ok(self, osis):
        if osis not in self._v: self._v[osis] = self.b.execute('select 1 from verse where osis=?', (osis,)).fetchone() is not None
        return self._v[osis]
    def ref_ok(self, text):
        """-> (ok, osis_start, label) for one reference string like 'Matthew 4:13-16': every verse in range must exist"""
        try: b, c1, v1, c2, v2 = REFS.parse(text)
        except ValueError: return False, None
        if v1 is None: return self._ch_ok(b, c1) and (c2 == c1 or self._ch_ok(b, c2)), '%s.%d.1' % (b, c1)
        ok = self.verse_ok('%s.%d.%d' % (b, c1, v1)) and self.verse_ok('%s.%d.%d' % (b, c2, v2 if v2 else v1))
        return ok, '%s.%d.%d' % (b, c1, v1)
    def _ch_ok(self, b, c): return self.verse_ok('%s.%d.1' % (b, c))
    def onto_props(self, oid):
        r = self.o.execute('select label,type from object where id=?', (oid,)).fetchone(); return r

BOOKNAMES = sorted({v[2] for v in BY_OSIS.values()} | {'Psalm', 'Song of Songs'}, key=len, reverse=True)
REF_PAT = re.compile(r'(?<![\w])((?:%s)\.?\s+\d{1,3}(?::\d{1,3}(?:\s*[-–]\s*\d{1,3}(?::\d{1,3})?)?)?)' % '|'.join(re.escape(b) for b in BOOKNAMES))
ABBR_PAT = re.compile(r'(?<![\w])((?:[1-3]\s?)?(?:Gen|Ex|Exod|Lev|Num|Deut|Josh|Judg|Sam|Kgs|Chr|Neh|Esth|Ps|Prov|Eccl|Isa|Jer|Lam|Ezek|Dan|Hos|Amos|Obad|Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mt|Mk|Mr|Lk|Lu|Jn|Joh|Acts|Ac|Rom|Cor|Co|Gal|Eph|Phil|Col|Thess|Tim|Tit|Heb|Jas|Pet|Rev|Re)\.?\s+\d{1,3}:\d{1,3}(?:\s*[-–]\s*\d{1,3}(?::\d{1,3})?)?)')

def find_ref_strings(text):
    out = [m.group(1) for m in REF_PAT.finditer(text)]
    return out

def sentences(text):
    """Split on sentence ends, not inside abbreviations like 'Matt. 4:13'."""
    t = re.sub(r'\s+', ' ', text.strip()); out = []; start = 0
    for m in re.finditer(r'[.!?]["”’)]*\s+(?=(?!\((?:%s)\b)[A-Z“"(])' % TAG_ALT, t):
        w = re.findall(r'(\S+)$', t[start:m.start() + 1])
        last = w[0] if w else ''
        if re.fullmatch(r'(?:[A-Z][a-z]{0,3}|St|Mt|Lu|Mr|Joh|vs|ch|cf|i\.e|e\.g|ver|vv|Rev|Dr)\.?', last.rstrip('.') + '.') and len(last) <= 5 and not last.endswith(('..',)) and re.fullmatch(r'\(?[A-Z][a-z]{0,3}\.', last): continue
        out.append(t[start:m.end()].strip()); start = m.end()
    if t[start:].strip(): out.append(t[start:].strip())
    return out
