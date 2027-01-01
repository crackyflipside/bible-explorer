"""HTTP routes for the Content Library, document ingest and user relationships (GitHub copy).
Separable: server.py only calls handle(handler, method, path, query). Writes are JSON POSTs from the same origin on loopback."""
import json, os, re, shutil, tempfile
from pathlib import Path
from urllib.parse import unquote

import doc_ingest as ING
from library import Library, LibraryError

LIB = None
PRIVATE = None
ONTO = None

def setup(private_dir, bible_db, onto_path):
    global LIB, PRIVATE, ONTO
    import sqlite3
    order = {}
    try:
        d = sqlite3.connect('file:%s?mode=ro' % Path(bible_db).as_posix(), uri=True)
        order = {r[0]: r[1] for r in d.execute('select osis, rowid from verse order by rowid')}
        d.close()
    except Exception:
        order = {}
    PRIVATE = Path(private_dir); ONTO = onto_path
    LIB = Library(private_dir, onto_path, order)
    return LIB

def _json_body(h):
    n = int(h.headers.get('Content-Length') or 0)
    if n > 20 * 1024 * 1024: raise LibraryError('Request too large.')
    raw = h.rfile.read(n) if n else b'{}'
    try: return json.loads(raw.decode('utf-8') or '{}')
    except Exception: raise LibraryError('Body must be JSON.')

def _same_origin(h):
    host = (h.headers.get('Host') or '').lower()
    if not re.match(r'^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$', host): return False
    origin = h.headers.get('Origin')
    if origin and not re.match(r'^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$', origin.lower()): return False
    sfs = h.headers.get('Sec-Fetch-Site')
    if sfs and sfs not in ('same-origin', 'none'): return False
    return True

def _model_caller(backend):
    """Return (caller, backend_name, model). Local Ollama by default; Grok CLI only when the saved backend is grok_cli and backend asks for it."""
    if backend in (None, '', 'none', 'rules'):
        return None, 'rules', None
    if backend == 'ollama':
        import ai as AIMOD
        url = os.environ.get('BIBLE_OLLAMA_HOST') or 'http://127.0.0.1:11434'
        model = os.environ.get('BIBLE_AI_MODEL') or 'qwen3.5:4b'
        try:
            import server as S
            url = S.AI.url() if hasattr(S.AI, 'url') else url
            model = os.environ.get('BIBLE_AI_MODEL') or S.CFG.get('ai', {}).get('planner_model') or model
        except Exception:
            pass
        return ING.ollama_caller(url, model), 'ollama', model
    if backend == 'grok_cli':
        import server as S
        cli = S.CLI
        if cli.backend() != 'grok_cli':
            raise LibraryError('The Grok CLI is only used when you select xAI Grok in AI backend settings.')
        return (lambda prompt: cli.run(prompt)), 'grok_cli', 'grok-cli'
    raise LibraryError('Unknown classifier backend.')

def _import_roots():
    roots = [PRIVATE / 'library-inbox']
    extra = os.environ.get('BIBLE_LIBRARY_IMPORT_DIR')
    if extra: roots.append(Path(extra))
    return [r.resolve() for r in roots]

def _server_side_pdf(name):
    name = os.path.basename(name or '')
    if not name.lower().endswith('.pdf'): raise LibraryError('Only PDF files can be imported.')
    for r in _import_roots():
        p = (r / name).resolve()
        if p.parent == r and p.is_file(): return p
    raise LibraryError('Put the PDF in data-private/library-inbox/ (or BIBLE_LIBRARY_IMPORT_DIR) first.')

def handle(h, method, path, g):
    """Returns True if the route was handled."""
    if not (path.startswith('/api/library') or path.startswith('/api/relations')):
        return False
    try:
        if method == 'POST' and not _same_origin(h):
            h.out(403, {'error': 'cross-site request refused'}); return True
        return _route(h, method, path, g)
    except LibraryError as ex:
        h.out(400, {'error': str(ex)}); return True
    except Exception as ex:
        h.out(500, {'error': 'library error: ' + type(ex).__name__}); return True

def _route(h, method, path, g):
    L = LIB
    if method == 'GET':
        if path == '/api/library/summary': h.out(200, L.summary()); return True
        if path == '/api/library/documents':
            h.out(200, {'documents': L.documents(q=g('q') or None, doc_type=g('type') or None, tag=g('tag') or None, collection=g('collection') or None,
                                                 status=g('status') or None, sort=g('sort') or 'created', desc=g('dir', 'desc') != 'asc'),
                        'collections': L.collections(), 'tags': L.tags(), 'types': list(__import__('library').DOC_TYPES), 'summary': L.summary(),
                        'inbox': [p.name for r in _import_roots() if r.is_dir() for p in sorted(r.glob('*.pdf'))]}); return True
        if path == '/api/library/document':
            d = L.document(g('id', ''))
            if not d: h.out(404, {'error': 'unknown document'}); return True
            ch = L.chunks(d['id'], page=g('page') or None, offset=int(g('offset', 0) or 0), limit=int(g('limit', 50) or 50))
            h.out(200, {'document': d, **ch, 'coverage': L.coverage(d['id'])}); return True
        if path == '/api/library/chunk':
            c = L.chunk(g('id', ''))
            h.out(200, c or {'error': 'unknown chunk'}); return True
        if path == '/api/library/verse':
            osis = g('osis', '')
            h.out(200, {'osis': osis, 'chunks': L.chunks_for_verse(osis), 'links': L.links_for_verse(osis)}); return True
        if path == '/api/library/markers':
            ids = [x for x in (g('osis', '') or '').split(',') if x][:400]
            b, c = g('book'), g('chapter')
            out = {'markers': L.verse_markers(ids)}
            if b: out['rollup'] = L.rollup(b, int(c) if c else None)
            h.out(200, out); return True
        if path == '/api/library/search': h.out(200, {'items': L.search(g('q', ''))}); return True
        if path == '/api/library/coverage': h.out(200, {'coverage': L.coverage(g('doc') or None)}); return True
        if path == '/api/relations/types':
            h.out(200, {'user_types': L.relation_types(), 'builtin': L.builtin_relations(), 'endpoint_kinds': list(__import__('library').ENDPOINT_KINDS)}); return True
        if path == '/api/relations/links':
            kind, oid = g('kind'), g('id')
            items = L.links_for(kind, oid) if kind and oid else L.links(rel_id=g('rel') or None, status=g('status') or None)
            h.out(200, {'links': items}); return True
        if path == '/api/relations/export': h.out(200, L.export_relations()); return True
        h.out(404, {'error': 'unknown library route'}); return True

    if method == 'POST':
        if path == '/api/library/ingest':
            return _ingest(h)
        d = _json_body(h)
        if path == '/api/library/sample':            # BE-50: add the removable public-domain sample
            h.out(200, L.add_sample()); return True
        if path == '/api/library/import-inbox':
            p = _server_side_pdf(d.get('file'))
            caller, backend, model = _model_caller(d.get('classifier'))
            doc = ING.ingest_pdf(L, p, title=d.get('title') or None, doc_type=d.get('doc_type') or 'other', license_=d.get('license') or 'personal use',
                                 call_model=caller, backend=backend, model=model, onto_path=ONTO)
            h.out(200, {'document': doc}); return True
        if path == '/api/library/reingest':
            did = d.get('id'); sp = L.stored_path(did)
            if not sp or not os.path.isfile(sp): raise LibraryError('The stored PDF for this document is missing.')
            caller, backend, model = _model_caller(d.get('classifier'))
            doc = ING.ingest_pdf(L, sp, call_model=caller, backend=backend, model=model, onto_path=ONTO, doc_id=did, copy_file=False)
            h.out(200, {'document': doc}); return True
        if path == '/api/library/update':
            h.out(200, {'document': L.update_document(d.get('id'), d.get('title'), d.get('doc_type'), d.get('license'))}); return True
        if path == '/api/library/delete':
            h.out(200, L.delete_document(d.get('id'), bool(d.get('confirm')))); return True
        if path == '/api/library/tag':
            h.out(200, {'document': L.tag_document(d.get('id'), d.get('tag'), d.get('on', True))}); return True
        if path == '/api/library/collection':
            act = d.get('action') or 'create'
            if act == 'create': h.out(200, {'id': L.add_collection(d.get('name')), 'collections': L.collections()})
            elif act == 'delete': h.out(200, L.delete_collection(d.get('id'), bool(d.get('confirm'))))
            elif act in ('add', 'remove'): h.out(200, {'document': L.set_collection(d.get('doc_id'), d.get('id'), act == 'add')})
            else: raise LibraryError('Unknown collection action.')
            return True
        if path == '/api/library/anchor':
            if d.get('clear'): h.out(200, {'chunk': L.unanchor_chunk(d.get('id'))})
            else: h.out(200, {'chunk': L.anchor_chunk(d.get('id'), d.get('start'), d.get('end'), 'user confirmed suggestion' if d.get('suggestion') else 'user')})
            return True
        if path == '/api/library/suggest':
            c = L.chunk(d.get('id'))
            if not c: raise LibraryError('Unknown chunk.')
            caller, backend, model = _model_caller(d.get('classifier') or 'ollama')
            sugg = None
            try:
                txt = caller('Which Bible verse or range is this passage about? Reply with one reference only, e.g. John 3:16-18.\n' + c['text'][:2000])
                import refs as REFS
                m = re.search(r'(?:[1-3]\s?)?[A-Z][a-z]+\.?\s+\d+(?::\d+)?(?:\s*[-\u2013]\s*\d+(?::\d+)?)?', txt or '')
                if m:
                    rng = ING._osis_range(REFS.parse(m.group(0)))
                    if rng: sugg = {'start': rng[0], 'end': rng[1], 'text': m.group(0), 'backend': backend, 'confirmed': False}
            except LibraryError: raise
            except Exception as ex:
                h.out(200, {'suggestion': None, 'error': 'The local AI did not answer (' + type(ex).__name__ + '). Pick a verse yourself.'}); return True
            L.save_suggestion(c['id'], sugg)
            h.out(200, {'suggestion': sugg}); return True
        if path == '/api/relations/type':
            h.out(200, {'type': L.save_relation_type(d, d.get('id'))}); return True
        if path == '/api/relations/type/delete':
            h.out(200, L.delete_relation_type(d.get('id'), bool(d.get('confirm')))); return True
        if path == '/api/relations/link':
            if d.get('id'):
                h.out(200, {'link': L.update_link(d['id'], d.get('rel_id'), d.get('note'), d.get('anchor'))})
            else:
                src, dst = d.get('src') or {}, d.get('dst') or {}
                h.out(200, {'link': L.add_link(d.get('rel_id'), src.get('kind'), _norm_ep(src), dst.get('kind'), _norm_ep(dst), d.get('note'))})
            return True
        if path == '/api/relations/link/delete':
            h.out(200, L.delete_link(d.get('id'), bool(d.get('confirm')))); return True
        if path == '/api/relations/import':
            h.out(200, L.import_relations(d)); return True
        h.out(404, {'error': 'unknown library route'}); return True
    h.out(405, {'error': 'method not allowed'}); return True

def _norm_ep(ep):
    """Verse endpoints may be typed as 'John 3:16' or 'John 3:16-18'."""
    oid = (ep.get('id') or '').strip()
    if ep.get('kind') in ('verse', 'passage') and oid and not re.match(r'^[1-3]?[A-Za-z]+\.\d', oid):
        import refs as REFS
        rng = ING._osis_range(REFS.parse(oid))
        if not rng: raise LibraryError('Could not read that reference.')
        return rng[0] if rng[0] == rng[1] else rng[0] + '-' + rng[1]
    return oid

def _ingest(h):
    """Multipart-free upload: the raw PDF bytes are the body; metadata in query headers."""
    n = int(h.headers.get('Content-Length') or 0)
    if n <= 0: raise LibraryError('No file received.')
    if n > ING.MAX_PDF_BYTES: raise LibraryError('PDF is too large (limit 200 MB).')
    data = h.rfile.read(n)
    if not data.startswith(b'%PDF-'): raise LibraryError('That file is not a PDF.')
    name = os.path.basename(unquote(h.headers.get('X-File-Name') or 'document.pdf'))
    title = unquote(h.headers.get('X-Doc-Title') or '') or None
    doc_type = unquote(h.headers.get('X-Doc-Type') or 'other')
    lic = unquote(h.headers.get('X-Doc-License') or 'personal use')
    caller, backend, model = _model_caller(h.headers.get('X-Classifier') or 'none')
    tmpd = Path(tempfile.mkdtemp(prefix='be-ingest-'))
    try:
        p = tmpd / (name if name.lower().endswith('.pdf') else 'document.pdf')
        p.write_bytes(data)
        doc = ING.ingest_pdf(LIB, p, title=title, doc_type=doc_type, license_=lic, call_model=caller, backend=backend, model=model, onto_path=ONTO)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    h.out(200, {'document': doc})
    return True
