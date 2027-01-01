"""Document ingest agent (GitHub copy). Separable module: depends only on library.py, refs.py and the stdlib.

Generalized from the private app's existing import tooling:
  - importers/esvsb_epub.py  (study-Bible import: verse anchors, notes keyed to verse ranges, provenance per row)
  - ontology/esv_parse.py    (headings, notes, articles -> private-layer tables)
  - ontology/grok_load.py    (extraction batches loaded through validation gates)
Those importers read one specific ePub layout. This agent takes any user-supplied PDF instead:
  1. extract text page by page with poppler's pdftotext (local binary, argument list, no shell)
  2. chunk the text (paragraphs, merged to a target size)
  3. anchor each chunk to verse references found in the chunk (refs.find_refs), carrying the last seen reference forward
  4. optionally classify chunks with the local AI (Ollama by default; the optional Grok CLI only if the user picked it)
     into the existing schema kinds (note, article, commentary) and entity mentions
  5. write into the user's private layer (library.sqlite, plus StudyNote / Article objects in the object/edge pattern)
Local only. Output goes to <private_dir>/ which is gitignored. Personal use: only import documents you own or may use.
"""
import hashlib, json, os, re, shutil, subprocess, urllib.request
from pathlib import Path

import refs as REFS
from library import LibraryError, now

KINDS = ('note', 'article', 'commentary', 'verse-text', 'other')
MAX_PDF_BYTES = 200 * 1024 * 1024
TARGET_CHARS = 160   # merge only tiny fragments (headings, reference lines) into the following paragraph
MAX_CHARS = 1800


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def pdf_pages(path, timeout=120):
    """Text of each page via pdftotext. Returns list of strings (index 0 = page 1)."""
    exe = shutil.which('pdftotext')
    if not exe:
        raise LibraryError('pdftotext (poppler-utils) is not installed.')
    path = str(path)
    with open(path, 'rb') as f:
        if f.read(5) != b'%PDF-':
            raise LibraryError('That file is not a PDF.')
    if os.path.getsize(path) > MAX_PDF_BYTES:
        raise LibraryError('PDF is too large (limit 200 MB).')
    try:
        r = subprocess.run([exe, '-enc', 'UTF-8', '-nopgbrk' if False else '-layout', path, '-'], shell=False,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise LibraryError('pdftotext timed out.')
    if r.returncode != 0:
        raise LibraryError('pdftotext failed: ' + r.stderr.decode('utf-8', 'replace')[:200])
    text = r.stdout.decode('utf-8', 'replace')
    pages = text.split('\f')
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def chunk_pages(pages):
    """Split pages into paragraph chunks, merging short paragraphs up to TARGET_CHARS."""
    out = []
    seq = 0
    for pno, ptext in enumerate(pages, start=1):
        paras = [re.sub(r'[ \t]+', ' ', p).strip() for p in re.split(r'\n\s*\n', ptext or '')]
        paras = [re.sub(r'\s*\n\s*', ' ', p) for p in paras if p.strip()]
        buf = ''
        merged = []
        for p in paras:
            if len(p) > MAX_CHARS:
                if buf: merged.append(buf); buf = ''
                for i in range(0, len(p), MAX_CHARS):
                    merged.append(p[i:i + MAX_CHARS])
                continue
            if buf and len(buf) + len(p) + 1 > TARGET_CHARS:
                merged.append(buf); buf = p
            else:
                buf = (buf + ' ' + p).strip()
        if buf: merged.append(buf)
        for m in merged:
            seq += 1
            out.append({'seq': seq, 'page': pno, 'text': m})
    return out


def _osis_range(r):
    """refs.parse result (book, c1, v1, c2, v2) -> (start_osis, end_osis) or None."""
    try:
        if isinstance(r, (list, tuple)) and len(r) >= 3 and isinstance(r[0], str):
            b, c1, v1 = r[0], r[1], r[2]
            c2 = r[3] if len(r) > 3 and r[3] else c1
            v2 = r[4] if len(r) > 4 and r[4] else v1
            if v1:
                start = '%s.%d.%d' % (b, int(c1), int(v1))
                end = '%s.%d.%d' % (b, int(c2), int(v2)) if v2 else start
            else:
                start = '%s.%d' % (b, int(c1)); end = '%s.%d' % (b, int(c2))
            return start, end
    except Exception:
        return None
    return None


def anchor_chunks(chunks, carry=True):
    """Anchor chunks by references in their text. Optionally carry the last reference forward within the document."""
    last = None
    last_page = None
    for c in chunks:
        if c.get('page') != last_page:
            last = None; last_page = c.get('page')
        found = []
        try:
            found = REFS.find_refs(c['text'], limit=12) or []
        except Exception:
            found = []
        rng = None
        for f in found:
            rng = _osis_range(f)
            if rng: break
        if rng:
            c['start_osis'], c['end_osis'] = rng
            c['anchor_method'] = 'reference in text'
            last = rng
        elif carry and last:
            c['start_osis'], c['end_osis'] = last
            c['anchor_method'] = 'carried from previous reference'
        else:
            c['start_osis'] = c['end_osis'] = None
            c['anchor_method'] = None
    return chunks


CLASSIFY_PROMPT = (
    "You classify one chunk of a Bible study document. Reply with JSON only: "
    '{"kind": "note|article|commentary|verse-text|other", "entities": ["names of people, places, events or themes mentioned"], '
    '"refs": ["verse references the chunk is about, e.g. John 3:16"]}. Chunk:\n')


def classify_with_model(chunks, call_model, max_chunks=400):
    """call_model(prompt) -> text. Failures leave the rule-based result in place."""
    done = 0
    for c in chunks[:max_chunks]:
        try:
            txt = call_model(CLASSIFY_PROMPT + c['text'][:3000])
            m = re.search(r'\{.*\}', txt or '', re.S)
            obj = json.loads(m.group(0)) if m else {}
        except Exception:
            continue
        k = str(obj.get('kind') or '').strip().lower()
        if k in KINDS: c['kind'] = k
        ents = obj.get('entities') if isinstance(obj.get('entities'), list) else []
        c['entity_names'] = [str(e)[:80] for e in ents[:12]]
        if not c.get('start_osis'):
            for rf in (obj.get('refs') or [])[:3]:
                try:
                    rng = _osis_range(REFS.parse(str(rf)))
                except Exception:
                    rng = None
                if rng:
                    c['start_osis'], c['end_osis'] = rng
                    c['anchor_method'] = 'local AI suggestion confirmed by ingest'
                    break
        done += 1
    return done


def ollama_caller(url, model, timeout=120):
    def call(prompt):
        body = json.dumps({'model': model, 'stream': False, 'messages': [{'role': 'user', 'content': prompt}], 'options': {'temperature': 0}}).encode()
        req = urllib.request.Request(url.rstrip('/') + '/api/chat', data=body, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8', 'replace')).get('message', {}).get('content', '')
    return call


def resolve_entities(onto_path, names):
    """Map entity names to ontology ids by exact label/alias match (read-only)."""
    out = []
    if not onto_path or not os.path.isfile(onto_path) or not names:
        return out
    import sqlite3
    d = sqlite3.connect('file:%s?mode=ro' % Path(onto_path).as_posix(), uri=True)
    try:
        for n in names:
            r = d.execute("select id, type, label from object where lower(label)=lower(?) and type in ('Person','Place','Event','Group','Theme','DivineName') limit 1", (n,)).fetchone()
            if not r:
                r = d.execute("select o.id, o.type, o.label from alias a join object o on o.id=a.object_id where lower(a.name)=lower(?) limit 1", (n,)).fetchone()
            if r: out.append({'id': r[0], 'type': r[1], 'label': r[2], 'method': 'local AI + name match'})
            else: out.append({'name': n, 'method': 'local AI (unresolved)'})
    finally:
        d.close()
    return out


def ingest_pdf(library, pdf_path, title=None, doc_type='other', license_='personal use', call_model=None, backend='none',
               model=None, onto_path=None, copy_file=True, doc_id=None):
    """Ingest one PDF into the library. If doc_id is given, re-run ingest on that document (chunks replaced)."""
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file():
        raise LibraryError('PDF not found.')
    pages = pdf_pages(pdf_path)
    chunks = anchor_chunks(chunk_pages(pages))
    if call_model:
        classify_with_model(chunks, call_model)
    for c in chunks:
        c['entities'] = resolve_entities(onto_path, c.pop('entity_names', []))
        c.setdefault('kind', 'note')
    sha = sha256_file(pdf_path)
    stored = None
    if copy_file:
        fdir = library.dir / 'library-files'
        fdir.mkdir(parents=True, exist_ok=True)
        stored = fdir / (sha[:16] + '.pdf')
        if pdf_path.resolve() != stored.resolve():
            shutil.copyfile(pdf_path, stored)
        stored = str(stored)
    if doc_id:
        if not library.document(doc_id): raise LibraryError('Unknown document.')
        library.clear_chunks(doc_id)
        did = doc_id
    else:
        did = library.add_document(title or pdf_path.stem, doc_type, license_, pdf_path.name, sha, stored, len(pages), backend, model)
    for c in chunks:
        c['provenance'] = {'file': pdf_path.name, 'sha256': sha, 'page': c['page'], 'license': license_ or 'personal use',
                           'ingested': now(), 'classifier': backend}
    library.add_chunks(did, chunks)
    library.set_status(did, 'ready')
    doc = library.document(did)
    doc['pages_extracted'] = len(pages)
    return doc
