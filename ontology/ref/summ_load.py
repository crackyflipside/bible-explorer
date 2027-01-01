#!/usr/bin/env python3
"""BE-10: summaries table in data/summaries.sqlite (open data, no ESV; separate file because data/reference.sqlite is rebuilt wholesale by ontology/ref_build.py and would drop it). Commands:
  summ_load.py init          create table (idempotent)
  summ_load.py load          validate + upsert ontology/ref/summ/batch-*.jsonl (method grok_summary; hand-written by Grok on the test machine)
  summ_load.py extractive    fill every other linked entity with an assembled, verbatim-lead summary (method extractive_lead)
  summ_load.py check         re-validate every stored row, write ontology/ref/summ/validation.json
Row: object_id, method, text, meaning (Hitchcock, verbatim), verses json (osis starts, all verified), sources json (tags), entry_ids json, caveat, built, version."""
import sys, re, json, sqlite3, datetime, glob
import summ_lib as L
from pathlib import Path
SDIR = L.R / 'ontology/ref/summ'
TAGRE = re.compile(r'\(((?:%s)(?:\s*[;,]\s*(?:%s))*)\)' % (L.TAG_ALT, L.TAG_ALT))
VERSION = 'summ-1.0.0'
STOP = set('the a an and of in to is was were are he she it his her their its this that these those from by for with as at on or but not also who which whom'.split())

def rw():
    c = sqlite3.connect(L.SUMM_DB, timeout=60); c.execute('pragma busy_timeout=60000'); return c
def init():
    c = rw()
    c.execute('''create table if not exists summaries(object_id text primary key, method text, text text, meaning text, verses text, sources text, entry_ids text, caveat text, built text, version text, n_sentences int, grounded real, entry_keys text)''')
    try: c.execute('alter table summaries add column entry_keys text')
    except sqlite3.OperationalError: pass
    c.execute('create table if not exists summary_source(id text primary key, tag text, ord int, style text, name text, year int)')
    c.commit(); c.close()
    write_sources()

def write_sources():
    c = rw(); c.execute('create table if not exists summary_source(id text primary key, tag text, ord int, style text, name text, year int)'); c.execute('delete from summary_source')
    for sid in L.ORDER: v = L.SOURCES[sid]; c.execute('insert into summary_source values(?,?,?,?,?,?)', (sid, v['tag'], L.src_index(sid) + 1, v['style'], v['name'], v['year']))
    c.commit(); c.close()

def meaning_of(links):
    for eid, src, title, conf, txt in links:
        if L.SOURCES.get(src, {}).get('style') == 'names' and conf >= L.MIN_CONF: return re.sub(r'\s+', ' ', txt).strip()
    return None

def validate(db, oid, text, links, label, strict_tags=True):
    """-> (errors[], warnings[], verses[osis], tags[]) ."""
    err, warn = [], []; srcs = {s for _, s, *_ in links}
    sents = L.sentences(text); tags = []
    if not sents: err.append('empty')
    for s in sents:
        m = TAGRE.search(s)
        if not m: err.append('unattributed sentence: ' + s[:80]); continue
        for t in re.split(r'\s*[;,]\s*', m.group(1)):
            tags.append(t)
            if L.TAG_SRC[t] not in srcs: err.append('tag (%s) has no linked entry for this entity' % t)
    verses = []
    for r in L.find_ref_strings(text):
        ok, osis = db.ref_ok(r)
        if not ok: err.append('verse does not exist or unreadable: ' + r)
        elif osis not in verses: verses.append(osis)
    import refs as REFS
    for b, c1, v1, c2, v2 in REFS.find_refs(text, limit=40):
        o = '%s.%d.%d' % (b, c1, v1 or 1)
        if db.verse_ok(o) and o not in verses: verses.append(o)
    for m in L.ABBR_PAT.finditer(text):
        if not any(m.group(1).startswith(n) for n in L.BOOKNAMES): warn.append('abbreviated ref (write the book out): ' + m.group(1))
    # grounding: capitalised mid-sentence words and numbers must occur in the full text of the cited entries (or the label)
    full = ' '.join(t for _, s, _, _, t in links if (s in {L.TAG_SRC[x] for x in tags})).lower() + ' ' + (label or '').lower()
    full = full.replace('’', "'")
    plain = TAGRE.sub(' ', text); plain = L.REF_PAT.sub(' ', plain)
    miss = []
    for sent in L.sentences(plain):
        toks = re.findall(r"[A-Za-z][A-Za-z'’\-]+|\d+", sent)
        for i, w in enumerate(toks):
            lw = w.lower().replace('’', "'")
            if lw in STOP or w in L.TAG_SRC or lw in TAGWORDS or lw in ('bc', 'ad', 'english', 'bible', 'scripture', 'old', 'new', 'testament') or (w[0].isupper() is False and not w.isdigit()): continue
            if i == 0 and not w.isdigit(): continue
            if re.search(r'\b%s' % re.escape(lw.rstrip("'s")[:max(4, len(lw) - 2)] if len(lw) > 5 else lw), full): continue
            miss.append(w)
    if miss: warn.append('not found in cited entries: ' + ', '.join(sorted(set(miss))[:12]))
    return err, warn, verses, tags, (1 - len(miss) / max(1, sum(len(re.findall(r"[A-Z0-9][\w'’\-]*", x)) for x in L.sentences(plain))))

TAGWORDS = {w.lower() for t in L.TAG_SRC for w in t.split()}
def upsert(c, oid, method, text, meaning, verses, tags, links, caveat, grounded):
    used = [l for l in links if L.SRC_TAG[l[1]] in tags] or links; eids = [l[0] for l in used]; ekeys = ['%s|%s' % (l[1], l[2]) for l in used]
    c.append((oid, method, text, meaning, json.dumps(verses), json.dumps(sorted(set(tags), key=lambda t: L.ORDER.index(L.TAG_SRC[t]))), json.dumps(eids), caveat,
              datetime.date.today().isoformat(), VERSION, len(L.sentences(text)), round(grounded, 3), json.dumps(ekeys)))

CAVEAT_LOW = 'These entries were matched to this name only (not confirmed as the same person or place), so they may concern someone else.'

def load():
    init(); db = L.DB(); c = []; ok = bad = 0; report = []
    ents = {e[0]: e for e in db.entities()}
    for f in sorted(glob.glob(str(SDIR / 'batch-*.jsonl'))):
        for ln in open(f):
            ln = ln.strip()
            if not ln: continue
            d = json.loads(ln); oid = d['id']
            if oid not in ents: report.append((oid, ['unknown entity'], [])); bad += 1; continue
            links, low = db.links(oid)
            err, warn, verses, tags, g = validate(db, oid, d['text'], links, ents[oid][2])
            if err: report.append((oid, err, warn)); bad += 1; continue
            if warn: report.append((oid, [], warn))
            upsert(c, oid, 'grok_summary', d['text'].strip(), meaning_of(links), verses, tags, links, CAVEAT_LOW if low else None, g); ok += 1
    w = rw(); w.executemany('insert or replace into summaries values(?,?,?,?,?,?,?,?,?,?,?,?,?)', c); w.commit(); w.close()
    for oid, e, w in report: print(oid, 'ERR' if e else 'warn', '; '.join(e + w)[:400])
    print('loaded %d, rejected %d' % (ok, bad))

PRON = re.compile(r"[a-z]{1,8}['`]?-[a-z'`\-]{1,12}|`[a-z]")
def strip_pron(t):
    """ISBE entries open with a pronunciation/transliteration preamble ("ka-per'-na-um (Kapernaoum (Textus Receptus), ...):"). Drop it: up to the first colon outside brackets, only when it looks like one."""
    head = t[:60]; depth = 0
    first_line = t.split('\n')[0]
    if not PRON.search(head): return t
    if first_line.rstrip().endswith(':') and len(first_line) < 420: return '\n'.join(t.split('\n')[1:]).strip()
    for i, ch in enumerate(first_line[:420]):
        if ch in '([': depth += 1
        elif ch in ')]': depth = max(0, depth - 1)
        elif ch == ':' and depth == 0 and (i + 1 == len(first_line) or first_line[i + 1] == ' '):
            rest = first_line[i + 1:].strip()
            return (rest + '\n' + '\n'.join(t.split('\n')[1:])).strip() if rest else '\n'.join(t.split('\n')[1:]).strip()
    m = re.match(r"^[a-z][a-z'`\-]*(?:,\s*[a-z][a-z'`\-]*)*\s*(?:\([^\n]*\))?\s*$", first_line)   # a preamble line with no colon at all
    return '\n'.join(t.split('\n')[1:]).strip() if m else t

def lead_sentences(src, txt, n):
    t = txt.strip()
    if L.SOURCES.get(src, {}).get('style') == 'body':
        t = strip_pron(t)
    lines = [x for x in t.split('\n') if len(x) > 50 and not re.match(r'^\d+\.\s*[^.]{0,60}:?$', x)]
    out = []
    for ln in lines[:3]:
        for s in L.sentences(ln):
            s = s.strip()
            if len(s) >= 35 and not re.match(r'^(?:\d+\.|[IVX]+\.)\s*\S+:?$', s):
                if re.search(r'Codex (?:Vaticanus|Alexandrinus|Sinaiticus)|\bB Q margin|\bQ margin', s): continue   # manuscript-variant apparatus, not a description
                if len(s) > 320: s = s[:320].rsplit(' ', 1)[0].rstrip(',;:') + ' …'
                out.append(s)
            if len(out) >= n: return out
    if not out:
        q = re.sub(r'\s+', ' ', t.replace('\n', ' ')).strip()
        m = re.search(r'\bSee\s+(.{2,60}?)\.?\s*$', q)
        if m and len(q) <= 220: out.append('This is a cross-reference entry that sends the reader to “%s”' % m.group(1).strip(' .[]').replace('. ', ' / '))
        elif 3 <= len(q) <= 220: out.append('The entry is short and reads: “%s”' % q.rstrip('.').replace('. ', ' / '))
    return out

def nave_topics(txt):
    first = txt.split('\n')[0]; m = re.match(r'^→\s*\(([^)]{3,160})\)', first)
    desc = m.group(1) if m else None; topics = []
    for ln in txt.split('\n')[1 if m else 0:]:
        x = re.sub(r'^(?:→|\d+\.)\s*', '', ln); cut = re.search(r'\s(?:[1-3]?[A-Z][a-z]{0,3}\.?)\s?\d', x)
        x = (x[:cut.start()] if cut else x).strip(' ,;:')
        if 2 < len(x) < 70: topics.append(x)
    return desc, topics

def short_name(sid):
    n = L.SOURCES[sid]['name'] or sid; return re.sub(r'\s*\(.*$', '', n).strip()

def assemble(db, oid, label, links):
    """Verbatim-lead summary assembled from the linked entries, driven by source style (body / topical / names) so new sources plug in without code changes."""
    by = {}
    for l in links: by.setdefault(l[1], l)
    parts = []
    body = [s for s in L.ORDER if s in by and L.SOURCES[s]['style'] == 'body']
    for s in body:
        k = L.SOURCES[s].get('lead', 1) if len(body) > 1 else 2
        for sent in lead_sentences(s, by[s][4], k): parts.append(sent.rstrip('.') + ' (%s).' % L.SRC_TAG[s])
    for s in [x for x in L.ORDER if x in by and L.SOURCES[x]['style'] == 'topical']:
        desc, topics = nave_topics(by[s][4]); nm = short_name(s)
        if not desc and not parts and topics: parts.append('%s gives these headings for this name: %s (%s).' % (nm, '; '.join('“%s”' % t for t in topics[:4]), L.SRC_TAG[s])); continue
        if desc and not parts: parts.append('%s describes this entry as: “%s” (%s).' % (nm, desc, L.SRC_TAG[s]))
        if topics: parts.append('%s lists verse groups for this name under topics such as %s (%s).' % (nm, '; '.join('“%s”' % t for t in topics[:4]), L.SRC_TAG[s]))
        elif not parts: parts.append('%s has a topical entry under this name, made up of lists of verses (%s).' % (nm, L.SRC_TAG[s]))
    if not parts:
        for s in [x for x in L.ORDER if x in by and L.SOURCES[x]['style'] == 'names']:
            parts.append('%s gives the meaning of the name but no further description (%s).' % (short_name(s), L.SRC_TAG[s])); break
    return parts[:5]

def extractive():
    init(); db = L.DB(); c = []; w0 = rw(); have = {r[0] for r in w0.execute("select object_id from summaries where method='grok_summary'")}; w0.close()
    n = bad = 0
    for oid, typ, label, men in db.entities():
        if oid in have: continue
        links, low = db.links(oid); parts = assemble(db, oid, label, links)
        if not parts: continue
        text = ' '.join(parts); err, warn, verses, tags, g = validate(db, oid, text, links, label)
        if err:
            bad += 1; keep = [p for p in parts if not validate(db, oid, p, links, label)[0]]
            if not keep: continue
            text = ' '.join(keep); err, warn, verses, tags, g = validate(db, oid, text, links, label)
            if err: continue
        upsert(c, oid, 'extractive_lead', text, meaning_of(links), verses, tags, links, CAVEAT_LOW if low else None, 1.0); n += 1
    w = rw(); w.execute("delete from summaries where method='extractive_lead'"); w.executemany('insert or replace into summaries values(?,?,?,?,?,?,?,?,?,?,?,?,?)', c); w.commit(); w.close()
    print('extractive rows: %d (rows that needed a sentence dropped: %d)' % (n, bad))

def check():
    db = L.DB(); c = sqlite3.connect('file:%s?mode=ro' % L.SUMM_DB, uri=True); ents = {e[0]: e for e in db.entities()}
    stats = {'rows': 0, 'by_method': {}, 'errors': [], 'warn_rows': 0, 'unattributed': 0, 'bad_verse': 0, 'bad_tag': 0}
    for oid, method, text, meaning in c.execute('select object_id,method,text,meaning from summaries'):
        links, low = db.links(oid); stats['rows'] += 1; stats['by_method'][method] = stats['by_method'].get(method, 0) + 1
        err, warn, verses, tags, g = validate(db, oid, text, links, ents[oid][2] if oid in ents else '')
        if warn and method == 'grok_summary': stats['warn_rows'] += 1
        for e in err:
            stats['errors'].append([oid, e]); stats['unattributed'] += e.startswith('unattr'); stats['bad_verse'] += e.startswith('verse'); stats['bad_tag'] += e.startswith('tag')
    stats['entities_linked'] = len(ents); stats['covered'] = stats['rows']
    json.dump(stats, open(SDIR / 'validation.json', 'w'), indent=1); print({k: v for k, v in stats.items() if k != 'errors'}, 'errors:', len(stats['errors']))
if __name__ == '__main__':
    {'init': init, 'load': load, 'extractive': extractive, 'check': check}[sys.argv[1]]()
