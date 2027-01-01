"""Content Library store (GitHub copy). Separable module: no import of server.py.

Holds the user's own ingested documents, their chunks, collections, tags, anchors, user-defined
relationship types and user links. Everything lives in ONE private file in the user's private layer:
    <private_dir>/library.sqlite          (gitignored, never committed)

Schema pattern: the same object / edge / source tables as the ontology (ontology/build_open.py DDL),
plus small library tables for document metadata, collections, tags and the user relation vocabulary.
Object types added (0 shipped instances): LibraryDocument, LibraryChunk, Collection.
Governing rule: every chunk and every user link resolves to the canonical Bible structure
(book / chapter / verse OSIS ranges), directly or through its endpoints' anchors. Otherwise it is
flagged "unanchored" until the user anchors it.
"""
import json, os, re, sqlite3, threading, time, uuid
from datetime import datetime, timezone
from pathlib import Path

LIB_TYPES = ('study Bible', 'commentary', 'article', 'book', 'other')
DOC_TYPES = LIB_TYPES
BUILTIN_RELS_FALLBACK = ['about', 'alludes_to', 'cites', 'cross_references', 'depicts', 'fulfills', 'mentions',
                         'parallel_to', 'part_of', 'prefigures', 'quotes']
ENDPOINT_KINDS = ('chunk', 'document', 'verse', 'passage', 'entity', 'collection', 'link')
COLOR_TOKENS = ('accent', 'link', 'ok', 'warn', 'bad', 'fg-dim')
OSIS_RE = re.compile(r'^[1-3]?[A-Za-z]+\.\d{1,3}(\.\d{1,3})?$')

DDL = '''
create table if not exists meta(k text primary key, v text);
create table if not exists source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
create table if not exists object_type(type text primary key, id_pattern text);
create table if not exists relation(rel text primary key, domain text, range text, inverse text, meaning text);
create table if not exists object(id text primary key, type text not null, label text, subtype text, props text, source_id text, method text, confidence real, version text);
create table if not exists alias(object_id text, name text, source_id text);
create table if not exists external_id(object_id text, scheme text, value text);
create table if not exists edge(id text primary key, src text not null, rel text not null, dst text not null, ref_start text, ref_end text,
  source_id text, method text, confidence real, version text, attribution text, note text, props text);
create table if not exists library_document(id text primary key, title text not null, doc_type text not null, license text not null,
  file_name text, file_sha256 text, stored_path text, page_count int, chunk_count int, anchor_count int, status text,
  ingest_backend text, ingest_model text, created text, updated text, error text);
create table if not exists library_chunk(id text primary key, doc_id text not null, seq int not null, page int, text text not null,
  kind text, start_osis text, end_osis text, anchor_method text, anchor_status text not null default 'unanchored',
  suggestion text, entities text, provenance text);
create index if not exists library_chunk_doc on library_chunk(doc_id, seq);
create index if not exists library_chunk_anchor on library_chunk(start_osis);
create virtual table if not exists library_chunk_fts using fts5(text, chunk_id unindexed, doc_id unindexed, tokenize='porter unicode61');
create table if not exists library_collection(id text primary key, name text not null unique, created text);
create table if not exists library_doc_collection(doc_id text not null, collection_id text not null, primary key(doc_id, collection_id));
create table if not exists library_tag(id text primary key, name text not null unique);
create table if not exists library_doc_tag(doc_id text not null, tag_id text not null, primary key(doc_id, tag_id));
create table if not exists user_relation_type(id text primary key, name text not null unique, inverse_name text, description text,
  directed int not null default 1, src_types text, dst_types text, color_token text, maps_to text,
  created_by text not null default 'user', created text, updated text);
create table if not exists user_link(id text primary key, rel_id text not null, src_kind text not null, src_id text not null,
  dst_kind text not null, dst_id text not null, note text, anchor_start text, anchor_end text, anchor_status text,
  created_by text not null default 'user', created text, updated text);
'''

def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')

def nid(prefix):
    return prefix + ':' + uuid.uuid4().hex[:12]

class LibraryError(ValueError):
    pass


class Library:
    def __init__(self, private_dir, onto_path=None, verse_order=None):
        self.dir = Path(private_dir)
        self.path = self.dir / 'library.sqlite'
        self.onto_path = str(onto_path) if onto_path else None
        self.verse_order = verse_order or {}     # osis -> ordinal on the KJV spine
        self.lock = threading.RLock()
        self._ready = False

    # ---------- connection ----------
    def db(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        d = sqlite3.connect(str(self.path), timeout=5, check_same_thread=False)
        d.row_factory = sqlite3.Row
        d.execute('pragma foreign_keys=on')
        if not self._ready:
            d.executescript(DDL)
            d.execute("insert or ignore into meta values('schema', 'library-1.0 (object/edge pattern of the ontology)')")
            for t, pat in (('LibraryDocument', 'libdoc:<id>'), ('LibraryChunk', 'libchunk:<id>'), ('Collection', 'collection:<id>')):
                d.execute('insert or ignore into object_type values(?, ?)', (t, pat))
            d.commit()
            self._ready = True
        return d

    def q(self, sql, *a):
        with self.lock:
            d = self.db()
            try:
                return [dict(r) for r in d.execute(sql, a)]
            finally:
                d.close()

    def x(self, sql, *a):
        with self.lock:
            d = self.db()
            try:
                cur = d.execute(sql, a); d.commit(); return cur.rowcount
            finally:
                d.close()

    # ---------- canonical structure ----------
    def norm_anchor(self, start, end=None):
        """Validate an OSIS verse/chapter anchor against the KJV spine. Returns (start, end) or raises."""
        start = (start or '').strip()
        end = (end or '').strip() or start
        if not start:
            raise LibraryError('Pick a verse or range.')
        for o in (start, end):
            if not OSIS_RE.match(o):
                raise LibraryError('Anchor must be an OSIS reference such as John.3.16 or John.3.')
        if self.verse_order:
            def ok(o):
                if o in self.verse_order: return True
                return any(k.startswith(o + '.') for k in self.verse_order) if o.count('.') == 1 else False
            if not ok(start) or not ok(end):
                raise LibraryError('That reference is not in the Bible text.')
            so = self._ord(start); eo = self._ord(end, last=True)
            if so is not None and eo is not None and eo < so:
                start, end = end, start
        return start, end

    def _ord(self, o, last=False):
        if not self.verse_order: return None
        if o in self.verse_order: return self.verse_order[o]
        vals = [v for k, v in self.verse_order.items() if k.startswith(o + '.')]
        if not vals: return None
        return max(vals) if last else min(vals)

    def builtin_relations(self):
        if self.onto_path and os.path.isfile(self.onto_path):
            try:
                d = sqlite3.connect('file:%s?mode=ro' % Path(self.onto_path).as_posix(), uri=True)
                rows = [dict(zip(('rel', 'inverse', 'meaning'), r)) for r in d.execute('select rel, inverse, meaning from relation order by rel')]
                d.close()
                if rows: return rows
            except sqlite3.Error:
                pass
        return [{'rel': r, 'inverse': None, 'meaning': None} for r in BUILTIN_RELS_FALLBACK]

    # ---------- documents ----------
    def add_document(self, title, doc_type, license_, file_name, sha, stored_path, page_count, backend, model):
        did = nid('libdoc')
        t = now()
        dt = doc_type if doc_type in DOC_TYPES else 'other'
        self.x('''insert into library_document(id,title,doc_type,license,file_name,file_sha256,stored_path,page_count,chunk_count,anchor_count,status,ingest_backend,ingest_model,created,updated)
                  values(?,?,?,?,?,?,?,?,0,0,'ingesting',?,?,?,?)''', did, title, dt, license_ or 'personal use', file_name, sha, stored_path, page_count, backend, model, t, t)
        self.x("insert or replace into source values(?,?,?,?,?,?,?,?,?)", 'src:' + did, title, license_ or 'personal use', None,
               'User document imported by the document ingest agent', None, file_name, sha, title + ' (' + (license_ or 'personal use') + ')')
        self.x("insert or replace into object(id,type,label,subtype,props,source_id,method,confidence,version) values(?,?,?,?,?,?,?,?,?)",
               did, 'LibraryDocument', title, dt, json.dumps({'license': license_ or 'personal use', 'file': file_name}), 'src:' + did, 'user import', 1.0, 'library-1.0')
        return did

    def set_status(self, did, status, error=None):
        self.x('update library_document set status=?, error=?, updated=? where id=?', status, error, now(), did)

    def add_chunks(self, did, chunks):
        with self.lock:
            d = self.db()
            try:
                for c in chunks:
                    cid = nid('libchunk')
                    anchored = bool(c.get('start_osis'))
                    d.execute('''insert into library_chunk(id,doc_id,seq,page,text,kind,start_osis,end_osis,anchor_method,anchor_status,entities,provenance)
                                 values(?,?,?,?,?,?,?,?,?,?,?,?)''',
                              (cid, did, c['seq'], c.get('page'), c['text'], c.get('kind') or 'note', c.get('start_osis'), c.get('end_osis'),
                               c.get('anchor_method'), 'anchored' if anchored else 'unanchored',
                               json.dumps(c.get('entities') or []), json.dumps(c.get('provenance') or {})))
                    d.execute('insert into library_chunk_fts(text, chunk_id, doc_id) values(?,?,?)', (c['text'], cid, did))
                    d.execute("insert or replace into object(id,type,label,subtype,props,source_id,method,confidence,version) values(?,?,?,?,?,?,?,?,?)",
                              (cid, 'LibraryChunk', (c['text'][:80]), c.get('kind') or 'note',
                               json.dumps({'doc': did, 'page': c.get('page'), 'start': c.get('start_osis'), 'end': c.get('end_osis')}), 'src:' + did,
                               c.get('anchor_method') or 'none', 1.0, 'library-1.0'))
                    d.execute("insert into edge(id,src,rel,dst,source_id,method,version) values(?,?,?,?,?,?,?)",
                              (nid('e'), cid, 'part_of', did, 'src:' + did, 'user import', 'library-1.0'))
                    if anchored:
                        d.execute("insert into edge(id,src,rel,dst,ref_start,ref_end,source_id,method,version,attribution) values(?,?,?,?,?,?,?,?,?,?)",
                                  (nid('e'), cid, 'about', 'verse:' + c['start_osis'], c['start_osis'], c.get('end_osis') or c['start_osis'], 'src:' + did,
                                   c.get('anchor_method') or 'reference in text', 'library-1.0', 'your library'))
                    for ent in c.get('entities') or []:
                        if ent.get('id'):
                            d.execute("insert into edge(id,src,rel,dst,source_id,method,version,attribution) values(?,?,?,?,?,?,?,?)",
                                      (nid('e'), cid, 'mentions', ent['id'], 'src:' + did, ent.get('method') or 'local AI', 'library-1.0', 'your library'))
                d.commit()
            finally:
                d.close()
        self.refresh_counts(did)

    # ---------- BE-50: optional public-domain sample ----------
    SAMPLE_KEY = 'sample:easton-bethlehem'
    SAMPLE_TITLE = "Sample: Easton's Bible Dictionary, 'Bethlehem' (1897, public domain)"
    SAMPLE_CHUNKS = [
        ('Bethlehem. House of bread. (1.) A city in the "hill country" of Judah. It was originally called Ephrath (Gen. 35:16, 19; 48:7; Ruth 4:11). It was also called Beth-lehem Ephratah (Micah 5:2), Beth-lehem-judah (1 Sam. 17:12), and "the city of David" (Luke 2:4).',
         'Gen.35.16', 'Gen.35.19'),
        ('It is first noticed in Scripture as the place where Rachel died and was buried "by the wayside," directly to the north of the city (Gen. 48:7). The valley to the east was the scene of the story of Ruth the Moabitess. There are the fields in which she gleaned, and the path by which she and Naomi returned to the town.',
         'Gen.48.7', 'Gen.48.7'),
        ("Here was David's birth-place, and here also, in after years, he was anointed as king by Samuel (1 Sam. 16:4-13); and it was from the well of Bethlehem that three of his heroes brought water for him at the risk of their lives when he was in the cave of Adullam (2 Sam. 23:13-17).",
         '1Sam.16.4', '1Sam.16.13'),
        ('But it was distinguished above every other city as the birth-place of "Him whose goings forth have been of old" (Matt. 2:6; comp. Micah 5:2).',
         'Matt.2.6', 'Matt.2.6'),
        ("Source note: excerpt from Easton's Bible Dictionary (M. G. Easton, 1897), public domain. This paragraph has no verse reference, so it stays unanchored until you anchor it.",
         None, None),
    ]

    def sample_document(self):
        r = self.q('select id from library_document where file_name=?', self.SAMPLE_KEY)
        return r[0]['id'] if r else None

    def add_sample(self):
        """Add the small public-domain sample (idempotent). The user can remove it like any document."""
        did = self.sample_document()
        if did: return {'document': self.document(did), 'added': False}
        did = self.add_document(self.SAMPLE_TITLE, 'article', 'Public domain (Easton, 1897)', self.SAMPLE_KEY, None, None, 1, 'sample', None)
        chunks = []
        for i, (text, a, b) in enumerate(self.SAMPLE_CHUNKS, 1):
            chunks.append({'seq': i, 'page': 1, 'text': text, 'kind': 'note', 'start_osis': a, 'end_osis': b,
                           'anchor_method': 'reference in text' if a else None,
                           'provenance': {'source': "Easton's Bible Dictionary (1897)", 'license': 'Public domain', 'sample': True}})
        self.add_chunks(did, chunks)
        self.set_status(did, 'ready')
        self.tag_document(did, 'sample', True)
        return {'document': self.document(did), 'added': True}

    def refresh_counts(self, did):
        r = self.q('select count(*) n, sum(case when anchor_status=\'anchored\' then 1 else 0 end) a from library_chunk where doc_id=?', did)[0]
        self.x('update library_document set chunk_count=?, anchor_count=?, updated=? where id=?', r['n'] or 0, r['a'] or 0, now(), did)

    def documents(self, q=None, doc_type=None, tag=None, collection=None, status=None, sort='created', desc=True):
        sql = 'select * from library_document d where 1=1'; a = []
        if doc_type: sql += ' and d.doc_type=?'; a.append(doc_type)
        if status: sql += ' and d.status=?'; a.append(status)
        if tag: sql += ' and exists (select 1 from library_doc_tag dt join library_tag t on t.id=dt.tag_id where dt.doc_id=d.id and t.name=?)'; a.append(tag)
        if collection: sql += ' and exists (select 1 from library_doc_collection dc where dc.doc_id=d.id and dc.collection_id=?)'; a.append(collection)
        if q:
            sql += ' and (d.title like ? or exists (select 1 from library_chunk_fts f where f.doc_id=d.id and library_chunk_fts match ?))'
            a += ['%' + q + '%', '"' + q.replace('"', ' ') + '"']
        col = {'title': 'd.title', 'type': 'd.doc_type', 'created': 'd.created', 'pages': 'd.page_count', 'chunks': 'd.chunk_count'}.get(sort, 'd.created')
        sql += ' order by %s %s' % (col, 'desc' if desc else 'asc')
        docs = self.q(sql, *a)
        for d in docs:
            d['tags'] = [r['name'] for r in self.q('select t.name from library_doc_tag dt join library_tag t on t.id=dt.tag_id where dt.doc_id=? order by t.name', d['id'])]
            d['collections'] = [r['collection_id'] for r in self.q('select collection_id from library_doc_collection where doc_id=?', d['id'])]
            d['unanchored'] = (d['chunk_count'] or 0) - (d['anchor_count'] or 0)
            d['anchored_pct'] = round(100.0 * (d['anchor_count'] or 0) / d['chunk_count'], 1) if d['chunk_count'] else 0.0
            d.pop('stored_path', None)
        return docs

    def document(self, did):
        r = self.q('select * from library_document where id=?', did)
        if not r: return None
        d = r[0]
        d['tags'] = [x['name'] for x in self.q('select t.name from library_doc_tag dt join library_tag t on t.id=dt.tag_id where dt.doc_id=? order by t.name', did)]
        d['collections'] = [x['collection_id'] for x in self.q('select collection_id from library_doc_collection where doc_id=?', did)]
        d['stored_path_present'] = bool(d.get('stored_path') and os.path.isfile(d['stored_path']))
        d.pop('stored_path', None)
        return d

    def stored_path(self, did):
        r = self.q('select stored_path from library_document where id=?', did)
        return r[0]['stored_path'] if r else None

    def update_document(self, did, title=None, doc_type=None, license_=None):
        if not self.document(did): raise LibraryError('Unknown document.')
        if title is not None:
            title = title.strip()[:300]
            if not title: raise LibraryError('Title cannot be empty.')
            self.x('update library_document set title=?, updated=? where id=?', title, now(), did)
            self.x('update object set label=? where id=?', title, did)
        if doc_type is not None:
            if doc_type not in DOC_TYPES: raise LibraryError('Type must be one of: ' + ', '.join(DOC_TYPES))
            self.x('update library_document set doc_type=?, updated=? where id=?', doc_type, now(), did)
        if license_ is not None:
            self.x('update library_document set license=?, updated=? where id=?', (license_.strip() or 'personal use')[:200], now(), did)
        return self.document(did)

    def clear_chunks(self, did):
        with self.lock:
            d = self.db()
            try:
                ids = [r[0] for r in d.execute('select id from library_chunk where doc_id=?', (did,))]
                d.execute('delete from library_chunk where doc_id=?', (did,))
                d.execute('delete from library_chunk_fts where doc_id=?', (did,))
                for cid in ids:
                    d.execute('delete from object where id=?', (cid,))
                    d.execute('delete from edge where src=? or dst=?', (cid, cid))
                d.commit()
            finally:
                d.close()

    def delete_document(self, did, confirm=False):
        if not confirm: raise LibraryError('Confirm deletion first.')
        doc = self.q('select * from library_document where id=?', did)
        if not doc: raise LibraryError('Unknown document.')
        chunks = [r['id'] for r in self.q('select id from library_chunk where doc_id=?', did)]
        self.clear_chunks(did)
        with self.lock:
            d = self.db()
            try:
                ids = chunks + [did]
                ph = ','.join('?' * len(ids))
                links = d.execute('select count(*) from user_link where src_id in (%s) or dst_id in (%s)' % (ph, ph), ids + ids).fetchone()[0]
                d.execute('delete from user_link where src_id in (%s) or dst_id in (%s)' % (ph, ph), ids + ids)
                d.execute('delete from library_doc_tag where doc_id=?', (did,))
                d.execute('delete from library_doc_collection where doc_id=?', (did,))
                d.execute('delete from object where id=?', (did,))
                d.execute('delete from edge where src=? or dst=?', (did, did))
                d.execute('delete from source where id=?', ('src:' + did,))
                d.execute('delete from library_document where id=?', (did,))
                d.commit()
            finally:
                d.close()
        sp = doc[0].get('stored_path')
        if sp:
            try:
                if os.path.isfile(sp) and Path(sp).resolve().parent == (self.dir / 'library-files').resolve(): os.remove(sp)
            except OSError: pass
        return {'deleted': did, 'chunks': len(chunks), 'links': links}

    # ---------- chunks ----------
    def chunks(self, did, page=None, offset=0, limit=50):
        sql = 'select * from library_chunk where doc_id=?'; a = [did]
        if page: sql += ' and page=?'; a.append(int(page))
        sql += ' order by seq limit ? offset ?'; a += [int(limit), int(offset)]
        rows = self.q(sql, *a)
        for r in rows:
            r['entities'] = json.loads(r['entities'] or '[]'); r['provenance'] = json.loads(r['provenance'] or '{}')
            r['suggestion'] = json.loads(r['suggestion']) if r['suggestion'] else None
        pages = [r['page'] for r in self.q('select distinct page from library_chunk where doc_id=? order by page', did)]
        return {'chunks': rows, 'pages': pages}

    def chunk(self, cid):
        r = self.q('select c.*, d.title doc_title from library_chunk c join library_document d on d.id=c.doc_id where c.id=?', cid)
        if not r: return None
        c = r[0]; c['entities'] = json.loads(c['entities'] or '[]'); c['provenance'] = json.loads(c['provenance'] or '{}')
        c['suggestion'] = json.loads(c['suggestion']) if c['suggestion'] else None
        c['links'] = self.links_for('chunk', cid)
        return c

    def chunks_for_verse(self, osis):
        """Library chunks anchored to a verse (range overlap on the KJV spine)."""
        o = self._ord(osis)
        out = []
        for c in self.q("select c.*, d.title doc_title, d.doc_type from library_chunk c join library_document d on d.id=c.doc_id where c.anchor_status='anchored'"):
            so = self._ord(c['start_osis']); eo = self._ord(c['end_osis'] or c['start_osis'], last=True)
            if o is not None and so is not None and eo is not None and so <= o <= eo:
                c['entities'] = json.loads(c['entities'] or '[]'); c['provenance'] = json.loads(c['provenance'] or '{}')
                out.append(c)
        return out

    def anchor_chunk(self, cid, start, end=None, method='user'):
        c = self.q('select doc_id from library_chunk where id=?', cid)
        if not c: raise LibraryError('Unknown chunk.')
        start, end = self.norm_anchor(start, end)
        self.x("update library_chunk set start_osis=?, end_osis=?, anchor_method=?, anchor_status='anchored', suggestion=null where id=?", start, end, method, cid)
        self.x("delete from edge where src=? and rel='about'", cid)
        self.x("insert into edge(id,src,rel,dst,ref_start,ref_end,source_id,method,version,attribution) select ?, ?, 'about', ?, ?, ?, 'src:' || doc_id, ?, 'library-1.0', 'your library' from library_chunk where id=?",
               nid('e'), cid, 'verse:' + start, start, end, method, cid)
        self.refresh_counts(c[0]['doc_id'])
        self.recompute_links()
        return self.chunk(cid)

    def unanchor_chunk(self, cid):
        c = self.q('select doc_id from library_chunk where id=?', cid)
        if not c: raise LibraryError('Unknown chunk.')
        self.x("update library_chunk set start_osis=null, end_osis=null, anchor_method=null, anchor_status='unanchored' where id=?", cid)
        self.x("delete from edge where src=? and rel='about'", cid)
        self.refresh_counts(c[0]['doc_id'])
        self.recompute_links()
        return self.chunk(cid)

    def save_suggestion(self, cid, sugg):
        self.x('update library_chunk set suggestion=? where id=?', json.dumps(sugg) if sugg else None, cid)

    def search(self, q, limit=50):
        q = (q or '').strip()
        if not q: return []
        try:
            rows = self.q('''select c.*, d.title doc_title from library_chunk_fts f join library_chunk c on c.id=f.chunk_id join library_document d on d.id=c.doc_id
                             where library_chunk_fts match ? order by bm25(library_chunk_fts) limit ?''', '"' + q.replace('"', ' ') + '"', int(limit))
        except sqlite3.Error:
            rows = []
        if not rows:
            rows = self.q('''select c.*, d.title doc_title from library_chunk c join library_document d on d.id=c.doc_id where c.text like ? order by c.doc_id, c.seq limit ?''', '%' + q + '%', int(limit))
        for c in rows:
            c['entities'] = json.loads(c['entities'] or '[]'); c['provenance'] = json.loads(c['provenance'] or '{}')
        return rows

    def coverage(self, did=None):
        """Anchor coverage per document and the books/chapters each document touches."""
        docs = self.q('select id, title from library_document' + (' where id=?' if did else ''), *([did] if did else []))
        out = []
        for d in docs:
            ch = self.q('select anchor_status, start_osis, end_osis from library_chunk where doc_id=?', d['id'])
            anchored = [c for c in ch if c['anchor_status'] == 'anchored']
            books = {}
            for c in anchored:
                b, chap = c['start_osis'].split('.')[0], int(c['start_osis'].split('.')[1])
                eb = (c['end_osis'] or c['start_osis']).split('.')
                books.setdefault(b, set()).add(chap)
                if eb[0] == b: books[b].add(int(eb[1]))
            out.append({'doc_id': d['id'], 'title': d['title'], 'chunks': len(ch), 'anchored': len(anchored), 'unanchored': len(ch) - len(anchored),
                        'anchored_pct': round(100.0 * len(anchored) / len(ch), 1) if ch else 0.0,
                        'books': {b: sorted(v) for b, v in sorted(books.items())}})
        return out

    # ---------- collections and tags ----------
    def collections(self):
        return self.q('select c.*, (select count(*) from library_doc_collection dc where dc.collection_id=c.id) docs from library_collection c order by c.name')

    def add_collection(self, name):
        name = (name or '').strip()[:120]
        if not name: raise LibraryError('Collection name cannot be empty.')
        r = self.q('select id from library_collection where name=?', name)
        if r: return r[0]['id']
        cid = nid('collection')
        self.x('insert into library_collection values(?,?,?)', cid, name, now())
        self.x("insert or replace into object(id,type,label,source_id,method,confidence,version) values(?,?,?,?,?,?,?)", cid, 'Collection', name, 'src:user-library', 'user', 1.0, 'library-1.0')
        return cid

    def delete_collection(self, cid, confirm=False):
        if not confirm: raise LibraryError('Confirm deletion first.')
        self.x('delete from library_doc_collection where collection_id=?', cid)
        self.x('delete from library_collection where id=?', cid)
        self.x('delete from object where id=?', cid)
        return {'deleted': cid}

    def set_collection(self, did, cid, member=True):
        if member: self.x('insert or ignore into library_doc_collection values(?,?)', did, cid)
        else: self.x('delete from library_doc_collection where doc_id=? and collection_id=?', did, cid)
        if member:
            self.x("insert into edge(id,src,rel,dst,source_id,method,version) values(?,?,?,?,?,?,?)", nid('e'), did, 'member_of', cid, 'src:user-library', 'user', 'library-1.0')
        else:
            self.x("delete from edge where src=? and rel='member_of' and dst=?", did, cid)
        return self.document(did)

    def tags(self):
        return self.q('select t.*, (select count(*) from library_doc_tag dt where dt.tag_id=t.id) docs from library_tag t order by t.name')

    def tag_document(self, did, name, on=True):
        name = (name or '').strip()[:60]
        if not name: raise LibraryError('Tag cannot be empty.')
        r = self.q('select id from library_tag where name=?', name)
        tid = r[0]['id'] if r else nid('tag')
        if not r: self.x('insert into library_tag values(?,?)', tid, name)
        if on: self.x('insert or ignore into library_doc_tag values(?,?)', did, tid)
        else: self.x('delete from library_doc_tag where doc_id=? and tag_id=?', did, tid)
        return self.document(did)

    # ---------- user relationship types ----------
    def relation_types(self):
        rows = self.q('select * from user_relation_type order by name')
        for r in rows:
            r['src_types'] = json.loads(r['src_types'] or '[]'); r['dst_types'] = json.loads(r['dst_types'] or '[]')
            r['directed'] = bool(r['directed'])
            r['in_use'] = self.q('select count(*) n from user_link where rel_id=?', r['id'])[0]['n']
        return rows

    def save_relation_type(self, d, rid=None):
        name = (d.get('name') or '').strip()[:80]
        if not name: raise LibraryError('Relation name cannot be empty.')
        if name in {b['rel'] for b in self.builtin_relations()}:
            raise LibraryError('That name is a built-in relation. Built-in relations cannot be changed; choose another name.')
        maps_to = (d.get('maps_to') or '').strip() or None
        if maps_to and maps_to not in {b['rel'] for b in self.builtin_relations()}:
            raise LibraryError('maps_to must be a built-in relation type.')
        color = d.get('color_token') or None
        if color and color not in COLOR_TOKENS: raise LibraryError('Unknown color token.')
        src_types = [t for t in (d.get('src_types') or []) if t in ENDPOINT_KINDS]
        dst_types = [t for t in (d.get('dst_types') or []) if t in ENDPOINT_KINDS]
        directed = 1 if d.get('directed', True) else 0
        dup = self.q('select id from user_relation_type where name=? and id<>?', name, rid or '')
        if dup: raise LibraryError('A relation type with that name already exists.')
        if rid:
            if not self.q('select 1 from user_relation_type where id=?', rid): raise LibraryError('Unknown relation type.')
            self.x('update user_relation_type set name=?, inverse_name=?, description=?, directed=?, src_types=?, dst_types=?, color_token=?, maps_to=?, updated=? where id=?',
                   name, (d.get('inverse_name') or '').strip()[:80] or None, (d.get('description') or '').strip()[:500] or None, directed,
                   json.dumps(src_types), json.dumps(dst_types), color, maps_to, now(), rid)
        else:
            rid = nid('urel')
            self.x('''insert into user_relation_type(id,name,inverse_name,description,directed,src_types,dst_types,color_token,maps_to,created_by,created,updated)
                      values(?,?,?,?,?,?,?,?,?,'user',?,?)''', rid, name, (d.get('inverse_name') or '').strip()[:80] or None,
                   (d.get('description') or '').strip()[:500] or None, directed, json.dumps(src_types), json.dumps(dst_types), color, maps_to, now(), now())
        return [r for r in self.relation_types() if r['id'] == rid][0]

    def delete_relation_type(self, rid, confirm=False):
        n = self.q('select count(*) n from user_link where rel_id=?', rid)[0]['n']
        if n and not confirm:
            raise LibraryError('This relation type is used by %d link(s). Confirm to delete the type and its links.' % n)
        if not n and not confirm:
            raise LibraryError('Confirm deletion first.')
        self.x('delete from user_link where rel_id=?', rid)
        self.x("delete from edge where rel=?", rid)
        self.x('delete from user_relation_type where id=?', rid)
        return {'deleted': rid, 'links_deleted': n}

    # ---------- user links ----------
    def _endpoint_anchor(self, kind, oid):
        """Resolve an endpoint to canonical verse anchors. Returns list of (start, end)."""
        if kind in ('verse', 'passage'):
            try:
                if '-' in oid:
                    a, b = oid.split('-', 1); return [self.norm_anchor(a, b)]
                return [self.norm_anchor(oid)]
            except LibraryError:
                return []
        if kind == 'chunk':
            r = self.q('select start_osis, end_osis, anchor_status from library_chunk where id=?', oid)
            if r and r[0]['anchor_status'] == 'anchored': return [(r[0]['start_osis'], r[0]['end_osis'] or r[0]['start_osis'])]
            return []
        if kind == 'document':
            return [(r['start_osis'], r['end_osis'] or r['start_osis']) for r in
                    self.q("select start_osis, end_osis from library_chunk where doc_id=? and anchor_status='anchored'", oid)]
        if kind == 'collection':
            out = []
            for r in self.q('select doc_id from library_doc_collection where collection_id=?', oid):
                out += self._endpoint_anchor('document', r['doc_id'])
            return out
        if kind == 'entity':
            if self.onto_path and os.path.isfile(self.onto_path):
                try:
                    d = sqlite3.connect('file:%s?mode=ro' % Path(self.onto_path).as_posix(), uri=True)
                    rows = d.execute("select ref_start, ref_end from edge where (src=? or dst=?) and ref_start is not null limit 200", (oid, oid)).fetchall()
                    if not rows and oid.startswith('verse:'):
                        rows = [(oid[6:], oid[6:])]
                    d.close()
                    return [(a, b or a) for a, b in rows if a]
                except sqlite3.Error:
                    return []
            return []
        if kind == 'link':
            r = self.q('select anchor_start, anchor_end, anchor_status from user_link where id=?', oid)
            if r and r[0]['anchor_status'] == 'anchored': return [(r[0]['anchor_start'], r[0]['anchor_end'])]
        return []

    def _endpoint_exists(self, kind, oid):
        if kind not in ENDPOINT_KINDS: return False
        if kind in ('verse', 'passage'): return bool(self._endpoint_anchor(kind, oid))
        if kind == 'chunk': return bool(self.q('select 1 from library_chunk where id=?', oid))
        if kind == 'document': return bool(self.q('select 1 from library_document where id=?', oid))
        if kind == 'collection': return bool(self.q('select 1 from library_collection where id=?', oid))
        if kind == 'link': return bool(self.q('select 1 from user_link where id=?', oid))
        return bool(oid)

    def _rel_ok(self, rel_id):
        if rel_id.startswith('builtin:'):
            return rel_id[8:] in {b['rel'] for b in self.builtin_relations()}
        return bool(self.q('select 1 from user_relation_type where id=?', rel_id))

    def add_link(self, rel_id, src_kind, src_id, dst_kind, dst_id, note=None):
        if not self._rel_ok(rel_id): raise LibraryError('Unknown relation type.')
        if not self._endpoint_exists(src_kind, src_id) or not self._endpoint_exists(dst_kind, dst_id):
            raise LibraryError('Both ends of a link must exist.')
        if not rel_id.startswith('builtin:'):
            t = self.q('select src_types, dst_types from user_relation_type where id=?', rel_id)[0]
            st, dt = json.loads(t['src_types'] or '[]'), json.loads(t['dst_types'] or '[]')
            if st and src_kind not in st: raise LibraryError('This relation type does not allow that source kind.')
            if dt and dst_kind not in dt: raise LibraryError('This relation type does not allow that target kind.')
        lid = nid('ulink')
        self.x('''insert into user_link(id,rel_id,src_kind,src_id,dst_kind,dst_id,note,created_by,created,updated) values(?,?,?,?,?,?,?,'user',?,?)''',
               lid, rel_id, src_kind, src_id, dst_kind, dst_id, (note or '').strip()[:1000] or None, now(), now())
        self.recompute_links(lid)
        return self.link(lid)

    def update_link(self, lid, rel_id=None, note=None, anchor=None):
        if not self.q('select 1 from user_link where id=?', lid): raise LibraryError('Unknown link.')
        if rel_id:
            if not self._rel_ok(rel_id): raise LibraryError('Unknown relation type.')
            self.x('update user_link set rel_id=?, updated=? where id=?', rel_id, now(), lid)
        if note is not None:
            self.x('update user_link set note=?, updated=? where id=?', note.strip()[:1000] or None, now(), lid)
        if anchor:
            a, b = self.norm_anchor(anchor[0], anchor[1] if len(anchor) > 1 else None)
            self.x("update user_link set anchor_start=?, anchor_end=?, anchor_status='anchored', updated=? where id=?", a, b, now(), lid)
        else:
            self.recompute_links(lid)
        return self.link(lid)

    def delete_link(self, lid, confirm=False):
        if not confirm: raise LibraryError('Confirm deletion first.')
        self.x('delete from user_link where id=?', lid)
        self.x('delete from edge where id=?', 'ue:' + lid)
        return {'deleted': lid}

    def recompute_links(self, lid=None):
        rows = self.q('select * from user_link' + (' where id=?' if lid else ''), *([lid] if lid else []))
        for l in rows:
            if l['anchor_status'] == 'anchored' and l['anchor_start'] and self._manual_anchor(l):
                continue
            a = self._endpoint_anchor(l['src_kind'], l['src_id'])
            b = self._endpoint_anchor(l['dst_kind'], l['dst_id'])
            if a and b:
                starts = [x[0] for x in a + b]; ends = [x[1] for x in a + b]
                if self.verse_order:
                    s = min(starts, key=lambda o: self._ord(o) or 0); e = max(ends, key=lambda o: self._ord(o, last=True) or 0)
                else:
                    s, e = starts[0], ends[-1]
                self.x("update user_link set anchor_start=?, anchor_end=?, anchor_status='anchored' where id=?", s, e, l['id'])
            else:
                self.x("update user_link set anchor_start=null, anchor_end=null, anchor_status='unanchored' where id=?", l['id'])

    def _manual_anchor(self, l):
        return False

    def _decorate_link(self, l):
        if l['rel_id'].startswith('builtin:'):
            l['rel_name'] = l['rel_id'][8:]; l['rel_origin'] = 'built-in'; l['maps_to'] = l['rel_id'][8:]
        else:
            t = self.q('select name, inverse_name, maps_to, directed, color_token from user_relation_type where id=?', l['rel_id'])
            l['rel_name'] = t[0]['name'] if t else '(deleted type)'; l['rel_origin'] = 'user'
            l['maps_to'] = t[0]['maps_to'] if t else None
            l['inverse_name'] = t[0]['inverse_name'] if t else None
            l['color_token'] = t[0]['color_token'] if t else None
        l['label'] = 'your link'
        l['src_label'] = self._label(l['src_kind'], l['src_id'])
        l['dst_label'] = self._label(l['dst_kind'], l['dst_id'])
        return l

    def _label(self, kind, oid):
        if kind == 'chunk':
            r = self.q('select text, page, doc_id from library_chunk where id=?', oid)
            return ('chunk p.%s: %s' % (r[0]['page'], r[0]['text'][:60])) if r else oid
        if kind == 'document':
            r = self.q('select title from library_document where id=?', oid); return r[0]['title'] if r else oid
        if kind == 'collection':
            r = self.q('select name from library_collection where id=?', oid); return r[0]['name'] if r else oid
        return oid

    def link(self, lid):
        r = self.q('select * from user_link where id=?', lid)
        return self._decorate_link(r[0]) if r else None

    def links(self, rel_id=None, status=None):
        sql = 'select * from user_link where 1=1'; a = []
        if rel_id: sql += ' and rel_id=?'; a.append(rel_id)
        if status: sql += ' and anchor_status=?'; a.append(status)
        return [self._decorate_link(r) for r in self.q(sql + ' order by created', *a)]

    def links_for(self, kind, oid):
        rows = self.q('select * from user_link where (src_kind=? and src_id=?) or (dst_kind=? and dst_id=?) order by created', kind, oid, kind, oid)
        return [self._decorate_link(r) for r in rows]

    def link_ranges(self, l):
        """Verse ranges where a user link attaches. A link attaches at its endpoints' anchors, not across the span between them.
        A manually anchored link uses its stored range."""
        if l['anchor_status'] != 'anchored':
            return []
        if self._manual_anchor(l):
            return [(l['anchor_start'], l['anchor_end'] or l['anchor_start'])]
        out = []
        for kind, oid in ((l['src_kind'], l['src_id']), (l['dst_kind'], l['dst_id'])):
            if kind == 'link':
                r = self.q('select * from user_link where id=?', oid)
                if r: out.extend(self.link_ranges(r[0]))
            else:
                out.extend(self._endpoint_anchor(kind, oid))
        if not out and l['anchor_start']:
            out = [(l['anchor_start'], l['anchor_end'] or l['anchor_start'])]
        return out

    def _in_ranges(self, osis, ranges):
        o = self._ord(osis)
        if o is None: return False
        for a, b in ranges:
            so = self._ord(a); eo = self._ord(b or a, last=True)
            if so is not None and eo is not None and so <= o <= eo:
                return True
        return False

    def links_for_verse(self, osis):
        o = self._ord(osis)
        out = []
        for l in self.q("select * from user_link where anchor_status='anchored'"):
            direct = osis in (l['src_id'], l['dst_id'])
            if direct or self._in_ranges(osis, self.link_ranges(l)):
                out.append(self._decorate_link(l))
        return out

    def verse_markers(self, osis_list):
        """Per-verse roll-up counts of library chunks and user links anchored to each verse."""
        out = {}
        chunks = self.q("select start_osis, end_osis from library_chunk where anchor_status='anchored'")
        links = self.q("select * from user_link where anchor_status='anchored'")
        link_ranges = [(l, self.link_ranges(l)) for l in links]
        for osis in osis_list:
            o = self._ord(osis); nc = nl = 0
            for c in chunks:
                so = self._ord(c['start_osis']); eo = self._ord(c['end_osis'] or c['start_osis'], last=True)
                if o is not None and so is not None and eo is not None and so <= o <= eo: nc += 1
            for l, ranges in link_ranges:
                if osis in (l['src_id'], l['dst_id']) or self._in_ranges(osis, ranges): nl += 1
            if nc or nl: out[osis] = {'chunks': nc, 'links': nl, 'total': nc + nl}
        return out

    def rollup(self, book, chapter=None):
        """How the user's material attaches to a book or chapter, grouped by relation (user types rolled up to mapped built-in types)."""
        prefix = book + '.' + (str(chapter) + '.' if chapter else '')
        res = {'book': book, 'chapter': chapter, 'chunks': 0, 'links': 0, 'by_relation': {}, 'by_mapped_relation': {}}
        for c in self.q("select start_osis from library_chunk where anchor_status='anchored'"):
            if c['start_osis'].startswith(prefix): res['chunks'] += 1
        for l in self.links():
            if l['anchor_status'] == 'anchored' and any((a or '').startswith(prefix) or (b or '').startswith(prefix) for a, b in self.link_ranges(l)):
                res['links'] += 1
                res['by_relation'][l['rel_name']] = res['by_relation'].get(l['rel_name'], 0) + 1
                m = l.get('maps_to') or '(unmapped user relation)'
                res['by_mapped_relation'][m] = res['by_mapped_relation'].get(m, 0) + 1
        return res

    # ---------- export / import (no copyrighted document text) ----------
    def export_relations(self):
        types = self.relation_types()
        links = self.links()
        def ep(kind, oid):
            # library endpoints are exported by id plus a label; chunk text itself is not exported
            return {'kind': kind, 'id': oid}
        return {'format': 'bible-explorer-user-relations', 'version': 1, 'exported': now(),
                'relation_types': [{k: t[k] for k in ('id', 'name', 'inverse_name', 'description', 'directed', 'src_types', 'dst_types', 'color_token', 'maps_to', 'created_by', 'created')} for t in types],
                'links': [{'id': l['id'], 'rel_id': l['rel_id'], 'src': ep(l['src_kind'], l['src_id']), 'dst': ep(l['dst_kind'], l['dst_id']),
                           'note': l['note'], 'anchor_start': l['anchor_start'], 'anchor_end': l['anchor_end'], 'anchor_status': l['anchor_status'],
                           'created_by': l['created_by'], 'created': l['created']} for l in links]}

    def import_relations(self, data):
        if not isinstance(data, dict) or data.get('format') != 'bible-explorer-user-relations':
            raise LibraryError('Not a Bible Explorer user-relations file.')
        added_t = added_l = skipped = 0
        idmap = {}
        for t in data.get('relation_types') or []:
            ex = self.q('select id from user_relation_type where name=?', (t.get('name') or '').strip())
            if ex:
                idmap[t.get('id')] = ex[0]['id']; continue
            try:
                nt = self.save_relation_type(t)
                idmap[t.get('id')] = nt['id']; added_t += 1
            except LibraryError:
                skipped += 1
        for l in data.get('links') or []:
            rel = l.get('rel_id') or ''
            rel = rel if rel.startswith('builtin:') else idmap.get(rel, rel)
            src, dst = l.get('src') or {}, l.get('dst') or {}
            try:
                if not self._rel_ok(rel): skipped += 1; continue
                if not self._endpoint_exists(src.get('kind'), src.get('id')) or not self._endpoint_exists(dst.get('kind'), dst.get('id')):
                    skipped += 1; continue
                if self.q('select 1 from user_link where rel_id=? and src_id=? and dst_id=?', rel, src.get('id'), dst.get('id')):
                    continue
                nl = self.add_link(rel, src['kind'], src['id'], dst['kind'], dst['id'], l.get('note'))
                added_l += 1
            except LibraryError:
                skipped += 1
        return {'relation_types_added': added_t, 'links_added': added_l, 'skipped': skipped}

    def summary(self):
        self.db().close()
        return {'documents': self.q('select count(*) n from library_document')[0]['n'],
                'chunks': self.q('select count(*) n from library_chunk')[0]['n'],
                'unanchored_chunks': self.q("select count(*) n from library_chunk where anchor_status<>'anchored'")[0]['n'],
                'collections': self.q('select count(*) n from library_collection')[0]['n'],
                'relation_types': self.q('select count(*) n from user_relation_type')[0]['n'],
                'links': self.q('select count(*) n from user_link')[0]['n'],
                'unanchored_links': self.q("select count(*) n from user_link where anchor_status<>'anchored'")[0]['n']}
