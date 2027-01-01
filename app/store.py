"""Read-only access to data/bible.sqlite (open-licensed data), plus two optional files attached read-only when present:
- data-private/esv.sqlite   the owner's private ESV text + ESV Study Bible notes/media (built on his PC by importers/esvsb_epub.py; never shared)
- data/ontology.sqlite      the study-Bible ontology db (built separately; any tables), exposed read-only via onto_* methods"""
import json, re, sqlite3, threading, time
from pathlib import Path
import refs
from refs import BY_OSIS

STOP = set('a an and are as at be by can do does did for from how i if in is it its me my of on or so that the then this to was what when where which who whom why will with you your about into there their them they we should would could please tell say says said mean means meaning verse verses bible scripture explain'.split())

# Divine-name layer: Hebrew names/titles of God found by STEPBible extended Strong's senses (TAHOT, CC BY). Open data, not the Names of God Bible text.
DIVINE = {'H3068G': 'YHWH', 'H3068H': 'YHWH', 'H3068I': 'YHWH', 'H3069': 'YHWH', 'H3050': 'Yah', 'H0430G': 'Elohim', 'H0136': 'Adonai',
          'H7706': 'Shaddai', 'H0410G': 'El', 'H5945B': 'Elyon', 'H6635B': 'Sabaoth'}

# Shown for the ESV in /api/meta (replaces the old "ESV API terms" text stored in data/bible.sqlite, which is not shipped in updates).
ESV_LICENSE = ("Copyright Crossway. This computer holds a private, personal-use copy imported from the owner's own ESV Study Bible ePub (data-private/ only; "
               "never public, never in templates or shared files). The optional live ESV API slot follows Crossway's ESV API terms and is separate.")

def stem_q(terms):
    """BE-25 fuzzy search: 'prayer' also finds 'pray', 'prayed', 'praying' (suffix stripped, then an FTS prefix query)."""
    out = []
    for t in terms:
        w = t.lower()
        for suf in ('ings', 'ing', 'ers', 'er', 'ed', 'es', 'ion', 'ness', 'ful', 's'):
            if w.endswith(suf) and len(w) - len(suf) >= 3: w = w[:-len(suf)]; break
        out.append(w + '*')
    return out
GRK_HEB = re.compile(r'[\u0370-\u03FF\u1F00-\u1FFF\u0590-\u05FF]')
def strip_marks(t):
    import unicodedata
    t = unicodedata.normalize('NFD', t or '')
    t = ''.join(ch for ch in t if not unicodedata.combining(ch) and not ('\u0591' <= ch <= '\u05C7'))
    return re.sub(r'[^\w]', '', t.replace('ς', 'σ')).lower()

class Store:
    def __init__(self, path, esv_path=None, onto_path=None, oesv_path=None):
        self.oesv_path = str(oesv_path) if oesv_path else None
        self.path = str(path); self.local = threading.local(); self.esv_path = str(esv_path) if esv_path else None; self.onto_path = str(onto_path) if onto_path else None
    def has_esv(self): return bool(self.esv_path and Path(self.esv_path).is_file())
    def has_oesv(self): return bool(self.oesv_path and Path(self.oesv_path).is_file())
    def has_onto(self): return bool(self.onto_path and Path(self.onto_path).is_file())
    def _sig(self):
        out = []
        for p in (self.path, self.esv_path, self.onto_path, self.oesv_path):
            try: st = Path(p).stat(); out.append((p, st.st_mtime_ns, st.st_size))
            except Exception: out.append((p, None, None))
        return tuple(out)
    def db(self):
        d = getattr(self.local, 'db', None)
        sig = self._sig()
        missing = getattr(self.local, 'missing', set())
        retry = bool(missing) and (time.monotonic() - getattr(self.local, 'retry_at', 0) > 5)   # an ontology db was locked/mid-write: retry attaching every 5 s
        if d is not None and (sig != getattr(self.local, 'sig', None) or retry):      # a db file was swapped (e.g. corrected ontology) or became readable: reconnect
            try: d.close()
            except Exception: pass
            d = None
        if d is None:
            self.local.sig = sig; missing = set()
            d = sqlite3.connect('file:%s?mode=ro' % self.path, uri=True, check_same_thread=False, timeout=1); d.row_factory = sqlite3.Row
            if self.has_esv(): d.execute('attach database ? as esv', ('file:%s?mode=ro' % Path(self.esv_path).as_posix(),))
            for name, path, has in (('onto', self.onto_path, self.has_onto()), ('oesv', self.oesv_path, self.has_oesv())):
                if not has: continue
                try: d.execute('attach database ? as %s' % name, ('file:%s?mode=ro' % Path(path).as_posix(),)); d.execute('select count(*) from %s.sqlite_master' % name).fetchone()
                except sqlite3.Error: missing.add(name)
            self.local.missing = missing; self.local.retry_at = time.monotonic()
            self.local.db = d
        return d
    def onto_ok(self): self.db(); return self.has_onto() and 'onto' not in self.local.missing
    def oesv_ok(self): self.db(); return self.has_oesv() and 'oesv' not in self.local.missing
    def q(self, sql, *a): return [dict(r) for r in self.db().execute(sql, a)]
    def meta(self):
        m = {r['k']: r['v'] for r in self.q('select k, v from meta')}
        return {'schema_version': m.get('schema_version'), 'built_at': m.get('built_at'),
                'translations': [dict(t, license=ESV_LICENSE) if t['id'] == 'ESV' else t for t in self.q('select id, name, license, source_id, copyrighted from translation order by copyrighted desc, id')],
                'counts': {'verses': self.q("select count(*) n from verse_text where translation='KJV'")[0]['n'], 'xrefs': self.q('select count(*) n from xref')[0]['n'],
                           'words': self.q('select count(*) n from word')[0]['n']}}
    def q_order(self): return [r['osis'] for r in self.q('select osis from verse order by ord')]
    def books(self): return self.q('select osis, ord, name, testament, chapters, verses from book order by ord')
    def sources(self): return self.q('select * from source order by id') + self.alt_sources()   # BE-13p2: alternate-language sources from data/alt.sqlite
    # ---- references
    def resolve(self, ref):
        """'John 3:16-18' -> ordered list of osis ids that exist (KJV versification + WEB extras)."""
        b, c1, v1, c2, v2 = refs.parse(ref) if isinstance(ref, str) else ref
        if b not in BY_OSIS: raise ValueError('unknown book')
        lo = (c1, v1 or 0); hi = (c2, v2 if v2 is not None else 999)
        rows = self.q('select osis, chapter, verse from verse where book=? and chapter between ? and ? order by ord', b, c1, c2)
        out = [(r['chapter'], r['verse'], r['osis']) for r in rows]
        out += [(ch, v, o) for o, ch, v in self.extra_esv_verses(b, c1, c2)]   # BE-36: ESV-only verses (3 John 1:15) were never shown
        out.sort(key=lambda x: (x[0], x[1]))
        return [o for ch, v, o in out if lo <= (ch, v) <= hi]
    def verses(self, osis_ids, translations):
        if not osis_ids: return []
        ph = ','.join('?' * len(osis_ids)); tp = ','.join('?' * len(translations))
        txt = {}
        for r in self.q('select translation, osis, text from verse_text where osis in (%s) and translation in (%s)' % (ph, tp), *osis_ids, *translations):
            txt.setdefault(r['osis'], {})[r['translation']] = r['text']
        xc = {r['from_osis']: r['n'] for r in self.q('select from_osis, count(*) n from xref where from_osis in (%s) group by from_osis' % ph, *osis_ids)}
        return [{'osis': o, 'ref': refs.label(o), 'text': txt.get(o, {}), 'xrefs': xc.get(o, 0)} for o in osis_ids]
    def range_ids(self, start, end, cap=12):
        """osis ids from start..end (inclusive, canonical order), capped."""
        r = self.q('select ord from verse where osis in (?, ?)', start, end)
        if not r: return [start]
        lo, hi = min(x['ord'] for x in r), max(x['ord'] for x in r)
        return [x['osis'] for x in self.q('select osis from verse where ord between ? and ? order by ord limit ?', lo, hi, cap)]
    def xrefs(self, osis, min_votes=0, limit=40, translation=None):
        """translation=None (BE-8): ESV text, KJV only where ESV is missing. An explicit KJV/WEB/ASV is honoured."""
        rows = self.q('select to_start, to_end, votes, source_id from xref where from_osis=? and votes>=? order by votes desc limit ?', osis, int(min_votes), int(limit))
        total = self.q('select count(*) n from xref where from_osis=?', osis)[0]['n']
        out = []
        for r in rows:
            ids = self.range_ids(r['to_start'], r['to_end'], 6)
            if translation in ('KJV', 'WEB', 'ASV'):
                pt = {x['osis']: (x['text'], translation) for x in self.q('select osis, text from verse_text where translation=? and osis in (%s)' % ','.join('?' * len(ids)), translation, *ids)}
            else: pt = self.preferred_texts(ids)
            t = {o: x[0] for o, x in pt.items()}
            used = []
            for i in ids:
                if i in pt and pt[i][1] not in used: used.append(pt[i][1])
            lab = refs.span_label(r['to_start'], r['to_end'])
            out.append({'to': r['to_start'], 'to_end': r['to_end'], 'ref': lab, 'votes': r['votes'], 'text': ' '.join(t.get(i, '') for i in ids), 'translation': '+'.join(used) or (translation or 'ESV'),
                        'truncated': len(ids) >= 6 and r['to_end'] != ids[-1], 'source_id': r['source_id']})
        allt = []
        for x in out:
            for t in x['translation'].split('+'):
                if t not in allt: allt.append(t)
        curated = []
        if self.has_onto():
            vid = 'verse:' + osis
            crows = self.q("""select e.src, e.rel, e.dst, e.ref_start, e.source_id, e.method, e.attribution, e.note, o.label dst_label
                from onto.edge e left join onto.object o on o.id = (case when e.src=? then e.dst else e.src end)
                where e.rel in ('quotes','fulfills','parallel_to','alludes_to') and (e.src=? or e.dst=?) limit 40""", vid, vid, vid)
            for cr in crows:
                other = cr['dst'] if cr['src'] == vid else cr['src']
                to_osis = other[6:] if other.startswith('verse:') else (cr['ref_start'] or '')
                lab = refs.label(to_osis) if to_osis and '.' in to_osis else (cr['dst_label'] or other)
                txt = ''
                if to_osis and '.' in to_osis:
                    if translation in ('KJV', 'WEB', 'ASV'):
                        pt = {x['osis']: (x['text'], translation) for x in self.q('select osis, text from verse_text where translation=? and osis=?', translation, to_osis)}
                    else:
                        pt = self.preferred_texts([to_osis])
                    if to_osis in pt: txt = pt[to_osis][0]
                curated.append({'rel': cr['rel'], 'to': to_osis or other, 'object_id': other, 'ref': lab, 'text': txt,
                                'source_id': cr['source_id'] or '', 'method': cr['method'] or '', 'attribution': cr['attribution'] or '', 'note': cr['note'] or ''})
        return {'from': osis, 'ref': refs.label(osis), 'total': total, 'shown': len(out), 'items': out, 'curated': curated,
                'source_id': 'src:openbible-xref', 'translation': '+'.join(allt) or (translation or ('ESV' if self.has_esv() else 'KJV'))}
    # ---- BE-13 phase 2: alternate-language texts (data/alt.sqlite: LXX Greek, Delitzsch Hebrew NT, Clementine Vulgate + Douay-Rheims)
    ALT_LANGS = {'grc-lxx': 'Greek (Septuagint, Swete)', 'heb-del': 'Hebrew (Delitzsch NT)', 'lat-vul': 'Latin (Clementine Vulgate)'}
    GLOSS_KIND = {'c': 'Greek Source Bible concordance gloss for this word in context (draft)', 'd': "Greek Source Bible concordance gloss, the lemma's default sense", 'l': "Dodson lexicon gloss for the Strong's number"}
    def alt_db(self):
        d = getattr(self.local, 'alt', None)
        if d is None:
            p = Path(self.path).with_name('alt.sqlite')
            if not p.is_file(): return None
            d = sqlite3.connect('file:%s?mode=ro' % p.as_posix(), uri=True, check_same_thread=False, timeout=1); d.row_factory = sqlite3.Row; self.local.alt = d
        return d
    def alt(self, osis, lang):
        d = self.alt_db()
        if d is None or lang not in self.ALT_LANGS: return {'osis': osis, 'lang': lang, 'verses': [], 'words': [], 'notes': [], 'missing': d is None}
        vs = [dict(r) for r in d.execute('select src_ref, text, english, note, source_id from alt_verse where lang=? and osis=? order by ord', (lang, osis))]
        ws = []
        for r in d.execute('select w.*, v.src_ref from alt_word w join alt_verse v on v.lang=w.lang and v.osis=w.osis and v.ord=w.ord where w.lang=? and w.osis=? order by w.ord, w.pos', (lang, osis)):
            x = dict(r); k = x.pop('gloss_kind') or ''
            if k.startswith('m'):
                a, b = k[1:].split('/'); x['gloss_note'] = 'Possible meaning only: this consonant spelling has this meaning in %s of %s places in the Hebrew Old Testament (STEPBible TAHOT). Not Delitzsch’s own gloss.' % (a, b)
            else: x['gloss_note'] = self.GLOSS_KIND.get(k, '')
            ws.append(x)
        notes = [dict(r) for r in d.execute('select * from textual_note where osis=?', (osis,))]
        src = [dict(r) for r in d.execute('select * from source where id in (select distinct source_id from alt_verse where lang=?) or (?=\'lat-vul\' and id=\'src:douay-rheims\')', (lang, lang))]
        return {'osis': osis, 'lang': lang, 'label': self.ALT_LANGS[lang], 'verses': vs, 'words': ws, 'notes': notes, 'sources': src}
    def alt_notes(self, book, chapter):
        d = self.alt_db()
        if d is None: return []
        return [dict(r) for r in d.execute("select osis, title from textual_note where osis like ?", ('%s.%d.%%' % (book, int(chapter)),))]
    def alt_sources(self):
        d = self.alt_db()
        return [dict(r) for r in d.execute('select * from source order by id')] if d else []
    # ---- BE-24: textual variants from STEPBible TAGNT edition tags (which printed Greek editions include each word)
    EDITIONS = {'NA28': 'Nestle-Aland 28th ed.', 'NA27': 'Nestle-Aland 27th ed.', 'Tyn': 'Tyndale House GNT', 'SBL': 'SBL Greek NT', 'WH': 'Westcott-Hort 1881',
                'Treg': 'Tregelles', 'TR': 'Textus Receptus', 'Byz': 'Byzantine text (Robinson-Pierpont)'}
    @staticmethod
    def _eds(e):
        base, moved = set(), set()
        for x in (e or '').split('+'):
            m = re.match(r'^([A-Za-z0-9]+)([«»]\d+)?', x)
            if not m or m.group(1) == 'KJV': continue
            base.add(m.group(1))
            if m.group(2): moved.add(m.group(1))
        return base, moved
    def variants(self, osis):
        ws = self.q("select pos, surface, translit, gloss, editions from word where osis=? and lang='grc' order by pos", osis)
        ALL = set(self.EDITIONS); groups = []
        for w in ws:
            base, moved = self._eds(w['editions'])
            key = (tuple(sorted(base)), tuple(sorted(moved)))
            if base == ALL and not moved: continue
            if groups and groups[-1]['key'] == key and groups[-1]['last'] == w['pos'] - 1:
                g = groups[-1]
            else:
                g = {'key': key, 'greek': [], 'translit': [], 'english': [], 'in': sorted(base), 'not_in': sorted(ALL - base), 'order_differs_in': sorted(moved)}; groups.append(g)
            g['greek'].append(w['surface']); g['translit'].append(w['translit'] or ''); g['english'].append(re.sub(r'[<>]', '', w['gloss'] or '')); g['last'] = w['pos']
        out = []
        for g in groups:
            kind = 'order' if not g['not_in'] else ('added' if len(g['in']) <= 4 else 'omitted')
            out.append({'greek': ' '.join(g['greek']), 'translit': ' '.join(g['translit']), 'english': ' '.join(x for x in g['english'] if x),
                        'in': g['in'], 'not_in': g['not_in'], 'order_differs_in': g['order_differs_in'], 'kind': kind})
        return {'osis': osis, 'variants': out, 'editions': self.EDITIONS,
                'source': 'STEPBible TAGNT edition tags (Tyndale House Cambridge, CC BY 4.0, STEPBible.org). Lists which printed editions include each word; it does not judge which reading is original.'}
    def variants_chapter(self, book, chapter):
        rows = self.q("select osis, editions from word where lang='grc' and osis like ? ", '%s.%d.%%' % (book, int(chapter)))
        ALL = set(self.EDITIONS); n = {}
        for r in rows:
            base, moved = self._eds(r['editions'])
            if base != ALL: n[r['osis']] = n.get(r['osis'], 0) + 1
        return {'verses': [{'osis': o, 'words': c} for o, c in sorted(n.items(), key=lambda x: self._ord(x[0]) or 0)]}
    def esv_extras(self, book, chapter):
        """BE-25: the private ESV's own section headings, footnotes and cross-reference markers for one chapter (PC only; never shared)."""
        if not self.has_esv(): return {'enabled': False}
        like = '%s.%d.%%' % (book, int(chapter)); out = {'enabled': True, 'headings': {}, 'footnotes': {}, 'xrefs': {}}
        try:
            for r in self.q("select osis, text from esv.esv_heading where osis like ? order by seq", like): out['headings'].setdefault(r['osis'], []).append(r['text'])
            for r in self.q("select osis, text from esv.esv_footnote where osis like ? order by id", like): out['footnotes'].setdefault(r['osis'], []).append(r['text'])
            for r in self.q("select from_osis, label from esv.esv_xref where from_osis like ?", like): out['xrefs'].setdefault(r['from_osis'], []).append(r['label'])
        except Exception as ex: out['error'] = type(ex).__name__
        return out
    def orig_search(self, q, limit=50):
        """BE-25: search the Hebrew/Greek words by Strong's number (H7965, G26), by script with or without vowel points/accents, or by transliteration (prefix 'tr:')."""
        q = (q or '').strip()
        if re.fullmatch(r'[HhGg]\d{1,5}[A-Za-z]?', q):
            c = self.concordance(q, limit)
            return [{'osis': v['osis'], 'ref': v['ref'], 'text': '%s %s "%s"%s' % (c['strong'], v['surface'], v['gloss'], ' (x%d)' % v['n'] if v['n'] > 1 else ''), 'translation': c['strong']} for v in c['verses']], {'kind': 'strong', 'total_verses': c['verse_count'], 'occurrences': c['occurrences']}
        if GRK_HEB.search(q): key, col, kind = strip_marks(q), 'surface', 'script'
        elif q.lower().startswith('tr:'): key, col, kind = re.sub(r'[^a-z]', '', strip_marks(q[3:])), 'translit', 'transliteration'
        else: return None, None
        if not key: return [], {'kind': kind}
        hits, seen, n = [], set(), 0
        for r in self.db().execute('select osis, surface, translit, gloss, strong from word'):
            v = r[1] if col == 'surface' else r[2]
            k = strip_marks(v) if col == 'surface' else re.sub(r'[^a-z]', '', strip_marks(v or ''))
            if not k: continue
            if col == 'surface': k = k.replace('/', '')
            if k == key or (len(key) >= 3 and k.startswith(key)):
                n += 1
                if r[0] in seen or len(hits) >= limit: continue
                seen.add(r[0]); hits.append({'osis': r[0], 'ref': refs.label(r[0]), 'text': '%s (%s) "%s" %s' % (r[1].replace('/', ''), r[2], r[3], r[4] or ''), 'translation': kind})
        hits.sort(key=lambda h: self._ord(h['osis']) or 0)
        return hits, {'kind': kind, 'occurrences': n}
    def concordance(self, strong, limit=400):
        """BE-25: every verse containing a Strong's number (STEPBible TAHOT/TAGNT tags), with counts by book."""
        st = re.sub(r'[^A-Za-z0-9]', '', strong or '').upper()
        if not re.fullmatch(r'[HG]\d{1,5}[A-Z]?', st): return {'strong': st, 'error': 'not a Strong\'s number', 'verses': []}
        base = st[0] + st[1:].rstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ').zfill(4)
        rows = self.q("select w.osis, w.surface, w.gloss, v.ord from word w join verse v on v.osis = w.osis where w.strong = ? or w.strong like ? order by v.ord", base, base + '%')
        verses, byb, occ = [], {}, 0
        for r in rows:
            occ += 1
            if verses and verses[-1]['osis'] == r['osis']: verses[-1]['n'] += 1; continue
            verses.append({'osis': r['osis'], 'ref': refs.label(r['osis']), 'surface': r['surface'], 'gloss': r['gloss'], 'n': 1})
            b = r['osis'].split('.')[0]; byb[b] = byb.get(b, 0) + 1
        lem = self.q('select lemma, translit, gloss, definition, source_id from lemma where strong = ?', base)
        if not lem:   # BE-36: lexicon lists only lettered forms of this Strong number
            lem = self.q('select lemma, translit, gloss, definition, source_id from lemma where strong like ? order by length(strong), strong limit 1', base + '_')
        return {'strong': base, 'lemma': lem[0] if lem else None, 'occurrences': occ, 'verse_count': len(verses), 'by_book': byb, 'verses': verses[:int(limit)],
                'truncated': len(verses) > int(limit), 'source': 'STEPBible TAHOT/TAGNT Strong\'s tags (CC BY 4.0)'}
    def words(self, osis):
        ws = [dict(x) for x in self.q('select w.*, l.lemma, l.gloss lex_gloss from word w left join lemma l on l.strong = w.strong where w.osis=? order by w.pos', osis)]
        for w in ws:   # BE-36: a base Strong number (G2453) or another lettered form (G3700H) -> the lexicon's lettered entry (G2453G)
            if w['lemma'] is None and w['strong']:
                m = self.lemma_variant(w['strong'])
                if m: w['lemma'], w['lex_gloss'], w['lemma_strong'] = m['lemma'], m['gloss'], m['strong']
        return {'osis': osis, 'words': ws}
    def lemma_variant(self, strong):
        st = str(strong or '')
        r = self.q('select strong, lemma, gloss from lemma where strong like ? order by length(strong), strong limit 1', st + '_')
        if not r and st[-1:].isalpha():
            r = self.q('select strong, lemma, gloss from lemma where strong = ? or strong like ? order by length(strong), strong limit 1', st[:-1], st[:-1] + '_')
        return r[0] if r else None
    def search(self, q, translation='KJV', limit=20):
        terms = [t for t in re.findall(r"[A-Za-z]{2,}", re.sub(r"'s\b", '', q or '')) if t.lower() not in STOP][:12]
        if not terms: return []
        rows, seen = [], set()
        for fq in ('"%s"' % ' '.join(terms), ' AND '.join(terms), ' AND '.join(stem_q(terms)), ' OR '.join(terms), ' OR '.join(stem_q(terms))):      # phrase first, then all words, then any word
            try: got = self.q("select f.osis, f.text, bm25(verse_fts) s from verse_fts f where verse_fts match ? and f.translation=? order by s limit ?", fq, translation, int(limit))
            except sqlite3.OperationalError: continue
            for r in got:
                if r['osis'] not in seen and len(rows) < int(limit): seen.add(r['osis']); rows.append(r)
            if len(rows) >= int(limit): break
        return [{'osis': r['osis'], 'ref': refs.label(r['osis']), 'text': r['text'], 'translation': translation, 'score': round(-r['s'], 3)} for r in rows]
    def divine_names(self, osis_ids):
        if not osis_ids: return {}
        ph = ','.join('?' * len(osis_ids)); out = {}
        eq = self.divine_equivalents()
        chips = eq.get('chips', {})
        by_id = eq.get('by_id', {})
        items = []          # (osis, pos, chip)
        for r in self.q("select osis, pos, surface, translit, strong, gloss from word where osis in (%s) and strong in (%s) order by osis, pos" % (ph, ','.join('?' * len(DIVINE))), *osis_ids, *DIVINE):
            d = {'name': DIVINE[r['strong']], 'hebrew': r['surface'], 'translit': r['translit'], 'strong': r['strong'], 'gloss': r['gloss'], 'origin': 'OT'}
            if d['name'] in chips: d['eq'] = chips[d['name']]          # BE-13: Greek (Swete LXX) + Latin (Clementine) equivalents
            items.append((r['osis'], r['pos'], d))
        items += self._nt_divine_names(osis_ids, by_id)               # BE-13b: Greek NT divine names (TAGNT Strong's)
        items.sort(key=lambda x: (osis_ids.index(x[0]) if x[0] in osis_ids else 0, x[1]))
        for o, _, d in items: out.setdefault(o, []).append(d)
        return out
    # BE-13b: NT divine-name word layer. Greek Strong's numbers (STEPBible TAGNT) -> ontology DivineName id.
    # Labelled word layer, not an interpretation. Sense filters use STEPBible's own gloss/morphology (documented in ontology/runs/be13-progress.md).
    DIVINE_NT = {'G2316': 'divine:theos', 'G2962G': 'divine:kyrios', 'G2962H': 'divine:kyrios', 'G3962': 'divine:pater', 'G0005': 'divine:abba',
                 'G3841': 'divine:pantokrator', 'G5310': 'divine:hypsistos', 'G1203': 'divine:despotes'}
    NT_CAVEAT = {
        'divine:theos': 'All occurrences of G2316 are tagged, including a few where it means a god or goddess (e.g. Acts 19:37).',
        'divine:kyrios': 'Lord; context decides whether it is God, Jesus, or a human master. Both STEPBible senses are tagged: G2962G (gloss "Lord") and G2962H (gloss "master", "sir").',
        'divine:pater': 'Father; tagged only where STEPBible\'s gloss has a capital "Father" in the singular (its way of marking God the Father). Lowercase "father" and plural "fathers" (ancestors) are not tagged.',
        'divine:hypsistos': '"Most High"; the plural "in the highest" (en hypsistois) is not tagged.',
        'divine:despotes': 'Master, Sovereign Lord; context decides whether it is God or a human master (e.g. masters of slaves in 1 Tim 6:1).',
        'divine:abba': 'Aramaic "Abba", always followed by ho patēr (Father).',
        'divine:pantokrator': 'The Almighty.',
        'divine:alpha-omega': 'Alpha and Omega, the first and the last.',
    }
    NT_BOOKS = set('Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev'.split())
    def _nt_divine_names(self, osis_ids, by_id):
        nt = [o for o in osis_ids if o.split('.')[0] in self.NT_BOOKS]
        if not nt: return []
        ph = ','.join('?' * len(nt))
        rows = self.q("select osis, pos, surface, translit, strong, gloss, morph from word where osis in (%s) order by osis, pos" % ph, *nt)
        by_v = {}
        for r in rows: by_v.setdefault(r['osis'], []).append(r)
        out = []
        for o, ws in by_v.items():
            skip = set()
            for i, r in enumerate(ws):
                if i in skip: continue
                st = r['strong'] or ''
                # Alpha and Omega: alpha (G0001G, or the letter Α in Rev 1:11) ... omega (G5598, or Ω) within the next 4 words
                if st.startswith('G0001') or (r['surface'] or '').strip(',.;·') in ('Α', 'A'):
                    j = next((k for k in range(i + 1, min(i + 5, len(ws))) if (ws[k]['strong'] or '') == 'G5598' or (ws[k]['surface'] or '').strip(',.;·') in ('Ω', 'ὦ', 'ω')), None)
                    if j is not None:
                        surf = ' '.join(w['surface'] for w in ws[i:j + 1])
                        e = by_id.get('divine:alpha-omega')
                        out.append((o, r['pos'], {'name': 'Alpha kai Ō', 'greek': self._clean_grk(surf), 'translit': 'alpha kai ō', 'strong': 'G0001 + G5598',
                                                  'gloss': 'Alpha and Omega', 'origin': 'NT', 'eq': e, 'caveat': self.NT_CAVEAT['divine:alpha-omega']}))
                        skip.update(range(i, j + 1)); continue
                did = self.DIVINE_NT.get(st)
                if not did: continue
                g = (r['gloss'] or '')
                if st == 'G3962' and not (re.search(r'(^|[\s\[])Father\b', g) and 'P' not in (r['morph'] or '').split('-')[1:2]): continue
                if st == 'G5310' and 'highest' in g.lower(): continue
                e = by_id.get(did)
                name = {'divine:theos': 'Theos', 'divine:kyrios': 'Kyrios', 'divine:pater': 'Pater', 'divine:abba': 'Abba', 'divine:pantokrator': 'Pantokratōr',
                        'divine:hypsistos': 'Hypsistos', 'divine:despotes': 'Despotēs'}[did]
                out.append((o, r['pos'], {'name': name, 'greek': self._clean_grk(r['surface']), 'translit': r['translit'], 'strong': st, 'gloss': g,
                                          'origin': 'NT', 'eq': e, 'caveat': self.NT_CAVEAT.get(did, '')}))
        return out
    @staticmethod
    def _clean_grk(s):
        return re.sub(r'[\s,.;·;·:\u0387¶]+$', '', s or '').strip()
    # ---- BE-13: Greek (Septuagint, Swete) and Latin (Clementine Vulgate) equivalents of the divine names; Hebrew (Delitzsch) for NT-origin names.
    # data/divine_equivalents.json sits next to bible.sqlite. Hand-built lookup; no build script regenerates it.
    def divine_equivalents(self):
        f = Path(self.path).parent / 'divine_equivalents.json'
        try: sig = f.stat().st_mtime_ns
        except OSError: return {}
        c = getattr(self, '_dn_eq', None)
        if c and c[0] == sig: return c[1]
        try: d = json.loads(f.read_text(encoding='utf-8'))
        except Exception: return {}
        names = d.get('names', [])
        res = {'chips': {n['chip']: n for n in names if n.get('chip')}, 'by_id': {n['id']: n for n in names},
               'sources': d.get('sources', {}), 'psalm_numbering_note': d.get('psalm_numbering_note', ''), 'version': d.get('version')}
        self._dn_eq = (sig, res)
        return res
    # ---- private ESV Study Bible (attached as "esv" when data-private/esv.sqlite exists)
    def esv_content_loaded(self):
        """True only when the private layer holds licensed content (verses, notes, study notes, articles or media).
        The GitHub copy ships the private databases empty (schema only), so this is False until the user loads their own licensed data."""
        if not self.has_esv(): return False
        sig = self._sig()
        c = getattr(self, '_esv_loaded', None)
        if c and c[0] == sig: return c[1]
        loaded = False
        for t in ('esv_verse', 'esv_note', 'study_note', 'article', 'esv_media', 'media'):
            try:
                if self.esv_has(t) and self.q('select 1 from esv.%s limit 1' % t): loaded = True; break
            except Exception: pass
        self._esv_loaded = (sig, loaded)
        return loaded
    def esv_meta(self):
        if not self.has_esv() or not self.esv_content_loaded(): return None
        m = {r['k']: r['v'] for r in self.q('select k, v from esv.meta')}
        return {'source': m.get('source'), 'notice': m.get('notice'), 'schema_version': m.get('schema_version'), 'imported_at': m.get('imported_at'),
                'verses': self.q('select count(*) n from esv.esv_verse')[0]['n'], 'notes': self.q('select count(*) n from esv.esv_note')[0]['n'],
                'media': self.q('select count(*) n from esv.esv_media')[0]['n']}
    def esv_text(self, osis_ids):
        if not self.has_esv() or not osis_ids: return {}
        return {r['osis']: r['text'] for r in self.q('select osis, text from esv.esv_verse where osis in (%s)' % ','.join('?' * len(osis_ids)), *osis_ids)}
    def preferred_texts(self, osis_ids):
        """BE-8: ESV is the primary text wherever verse text is shown. Returns {osis: (text, 'ESV'|'KJV'|'WEB'|'ASV')}:
        the private ESV when it has the verse, else KJV (then WEB, ASV) as fallback."""
        osis_ids = list(osis_ids or [])
        if not osis_ids: return {}
        esv = self.esv_text(osis_ids)
        out = {o: (t, 'ESV') for o, t in esv.items() if t}
        miss = [o for o in osis_ids if o not in out]
        if miss:
            for v in self.verses(miss, ['KJV', 'WEB', 'ASV']):
                for t in ('KJV', 'WEB', 'ASV'):
                    if v['text'].get(t): out[v['osis']] = (v['text'][t], t); break
        return out
    def esv_titles(self, osis_ids):
        if not self.has_esv() or not osis_ids: return {}
        return {r['osis']: r['text'] for r in self.q('select osis, text from esv.esv_title where osis in (%s)' % ','.join('?' * len(osis_ids)), *osis_ids)}
    def _ord(self, osis):
        r = self.q('select ord from verse where osis=?', osis); return r[0]['ord'] if r else None
    # ---- BE-36: versification. The spine is KJV numbering; a few ESV/WEB ids are not in it (3 John 1:15 = part of KJV 3 John 1:14).
    # A note or link endpoint that is not on the spine is mapped to the spine verse that carries its text, so the note still shows.
    def spine_osis(self, osis):
        if not osis or self._ord(osis) is not None: return osis
        try: b, ch, v = osis.split('.'); ch, v = int(ch), int(v)
        except Exception: return osis
        if v >= 999:   # chapter-range end marker written by the Study Bible links (e.g. Gen.11.999 = end of Genesis 11)
            r = self.q('select osis from verse where book=? and chapter=? order by verse desc limit 1', b, ch)
            return r[0]['osis'] if r else osis
        r = self.q('select osis from verse where book=? and chapter=? and verse<=? and verse>0 order by verse desc limit 1', b, ch, v)
        if not r: r = self.q('select osis from verse where book=? and chapter=? order by verse limit 1', b, ch)
        return r[0]['osis'] if r else osis
    def link_end(self, start, end):
        """BE-36: Study Bible links store 'end of chapter' as <book>.<chapter>.999 and a chapter range 'ch. A-B' as <book>.A.<B>.
        Return the spine verse that ends such a link (otherwise the spine verse for end)."""
        if not end or self._ord(end) is not None: return end
        try:
            eb, ech, ev = end.split('.'); sb, sch, sv = str(start or '').split('.')
            ech, ev, sch, sv = int(ech), int(ev), int(sch), int(sv)
        except Exception: return self.spine_osis(end)
        if ev < 999 and sv == 1 and eb == sb and ech == sch and ev >= sch:
            r = self.q('select osis from verse where book=? and chapter=? order by verse desc limit 1', eb, ev)
            if r: return r[0]['osis']
        return self.spine_osis(end)
    def extra_esv_verses(self, book, c1, c2):
        """ESV verse ids inside these chapters that the KJV spine lacks (shown when the private ESV is present)."""
        if not self.has_esv(): return []
        try: rows = self.q('select osis, chapter, verse from esv.esv_verse where book=? and chapter between ? and ?', book, int(c1), int(c2))
        except Exception: return []
        return [(r['osis'], r['chapter'], r['verse']) for r in rows if self._ord(r['osis']) is None]
    def notes_for(self, osis, limit=20):
        """ESV Study Bible notes whose verse range covers this verse, most specific first."""
        if not self.has_esv(): return []
        o = self._ord(self.spine_osis(osis))
        if o is None: return []
        if self.esv_has('study_note'):      # merged private db (esvsb-2.0): all 17,764 notes incl. outline and History of Salvation notes
            rows = self.q("""select n.id, n.start_osis, n.end_osis, case n.kind when 'study' then 'study-note' when 'outline' then 'outline-' || coalesce(n.level, 1) else n.kind end kind,
                             n.text, 'ESV Study Bible (Crossway 2016)' source, s.ord so, e.ord eo from esv.study_note n
                             join verse s on s.osis = coalesce((select osis from verse where osis = n.start_osis), (select osis from verse where book = substr(n.start_osis, 1, instr(n.start_osis, '.') - 1) and chapter = cast(substr(substr(n.start_osis, instr(n.start_osis, '.') + 1), 1, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') - 1) as integer) and verse <= max(cast(substr(n.start_osis, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') + instr(n.start_osis, '.') + 1) as integer), 1) order by verse desc limit 1), (select osis from verse where book = substr(n.start_osis, 1, instr(n.start_osis, '.') - 1) and chapter = cast(substr(substr(n.start_osis, instr(n.start_osis, '.') + 1), 1, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') - 1) as integer) order by verse desc limit 1)) join verse e on e.osis = coalesce((select osis from verse where osis = n.end_osis), (select osis from verse where book = substr(n.end_osis, 1, instr(n.end_osis, '.') - 1) and chapter = cast(substr(substr(n.end_osis, instr(n.end_osis, '.') + 1), 1, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') - 1) as integer) and verse <= max(cast(substr(n.end_osis, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') + instr(n.end_osis, '.') + 1) as integer), 1) order by verse desc limit 1), (select osis from verse where book = substr(n.end_osis, 1, instr(n.end_osis, '.') - 1) and chapter = cast(substr(substr(n.end_osis, instr(n.end_osis, '.') + 1), 1, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') - 1) as integer) order by verse desc limit 1)) where s.ord <= ? and e.ord >= ? order by (e.ord - s.ord), n.kind = 'outline', n.id limit ?""", o, o, int(limit))
        else:
            rows = self.q("""select n.id, n.start_osis, n.end_osis, n.kind, n.text, n.source, s.ord so, e.ord eo from esv.esv_note n
                         join verse s on s.osis = coalesce((select osis from verse where osis = n.start_osis), (select osis from verse where book = substr(n.start_osis, 1, instr(n.start_osis, '.') - 1) and chapter = cast(substr(substr(n.start_osis, instr(n.start_osis, '.') + 1), 1, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') - 1) as integer) and verse <= max(cast(substr(n.start_osis, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') + instr(n.start_osis, '.') + 1) as integer), 1) order by verse desc limit 1), (select osis from verse where book = substr(n.start_osis, 1, instr(n.start_osis, '.') - 1) and chapter = cast(substr(substr(n.start_osis, instr(n.start_osis, '.') + 1), 1, instr(substr(n.start_osis, instr(n.start_osis, '.') + 1), '.') - 1) as integer) order by verse desc limit 1)) join verse e on e.osis = coalesce((select osis from verse where osis = n.end_osis), (select osis from verse where book = substr(n.end_osis, 1, instr(n.end_osis, '.') - 1) and chapter = cast(substr(substr(n.end_osis, instr(n.end_osis, '.') + 1), 1, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') - 1) as integer) and verse <= max(cast(substr(n.end_osis, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') + instr(n.end_osis, '.') + 1) as integer), 1) order by verse desc limit 1), (select osis from verse where book = substr(n.end_osis, 1, instr(n.end_osis, '.') - 1) and chapter = cast(substr(substr(n.end_osis, instr(n.end_osis, '.') + 1), 1, instr(substr(n.end_osis, instr(n.end_osis, '.') + 1), '.') - 1) as integer) order by verse desc limit 1)) where s.ord <= ? and e.ord >= ? order by (e.ord - s.ord), n.id limit ?""", o, o, int(limit))
        for r in rows: r['range'] = refs.span_label(r['start_osis'], r['end_osis']); r.pop('so'); r.pop('eo')
        return rows
    def esv_has(self, table):
        if not self.has_esv(): return False
        k = ('esv_has', table, self._sig())
        c = getattr(self, '_esv_has', {})
        if k not in c:
            try: c[k] = bool(self.q("select 1 from esv.sqlite_master where name=?", table))
            except Exception: c[k] = False
            self._esv_has = c
        return c[k]
    # ---- ESV Study Bible articles (merged private db only)
    def articles(self, book=None):
        if not self.esv_has('article'): return []
        rows = self.q("""select a.id, a.kind, a.book, a.title, count(s.id) sections from esv.article a left join esv.article_section s on s.article_id = a.id
                         group by a.id order by case when a.book = ? then 0 else 1 end, a.kind, a.rowid""", book or '')
        return rows
    def article(self, aid):
        if not self.esv_has('article'): return None
        a = self.q('select id, kind, book, title from esv.article where id=?', aid)
        if not a: return None
        a = a[0]; a['sections'] = self.q('select id, seq, title, text from esv.article_section where article_id=? order by seq', aid)
        for s in a['sections']:
            s['links'] = self.q('select to_start, to_end, label from esv.article_link where section_id=? limit 60', s['id'])
        return a
    def article_search(self, q, limit=30):
        if not self.esv_has('article_fts'): return []
        terms = [t for t in re.findall(r"[A-Za-z]{2,}", re.sub(r"'s\b", '', q or '')) if t.lower() not in STOP][:10]
        rows, seen = [], set()
        for fq in ('"%s"' % ' '.join(terms), ' AND '.join(terms), ' AND '.join(stem_q(terms)), ' OR '.join(terms), ' OR '.join(stem_q(terms))) if terms else ():
            try: got = self.q("select id, article_id, title, snippet(article_fts, 1, '[', ']', ' … ', 24) snip from esv.article_fts where article_fts match ? order by bm25(article_fts, 4.0, 1.0) limit ?", fq, int(limit))
            except sqlite3.OperationalError: continue
            for r in got:
                if r['id'] not in seen and len(rows) < limit: seen.add(r['id']); rows.append(r)
            if len(rows) >= limit: break
        return rows
    def media_for(self, osis_ids, limit=40):
        if not self.has_esv() or not osis_ids: return []
        lo, hi = self._ord(osis_ids[0]), self._ord(osis_ids[-1])
        if lo is None or hi is None: return []
        rows = self.q("""select m.id, m.file, m.kind, m.title, m.caption, m.era, m.credit, m.start_osis, m.end_osis, m.width, m.height, m.source from esv.esv_media m
                         join verse s on s.osis = m.start_osis left join verse e on e.osis = m.end_osis
                         where s.ord <= ? and coalesce(e.ord, s.ord) >= ? order by s.ord limit ?""", hi, lo, int(limit))
        return self._media_rows(rows)
    HEAD_CLS = re.compile(r'\b(h[1-6]|caption|era|added|intro-heading)\b')
    def _media_index(self):
        """In-memory gallery search index, rebuilt whenever one of the db files changes (size/mtime). Read-only on every db."""
        self.db(); sig = self._sig(); idx = getattr(self, '_midx', None)
        if idx is not None and idx['sig'] == sig: return idx
        rows = self.q('select id, file, kind, title, caption, era, credit, start_osis, end_osis, width, height, source, context_json from esv.esv_media')
        items = {}
        for r in rows:
            stem = re.sub(r'\.(jpe?g|png|gif|svg)$', '', (r['file'] or '').rsplit('/', 1)[-1], flags=re.I).lower()
            cj = {}
            try: cj = json.loads(r.pop('context_json') or '{}')
            except ValueError: r.pop('context_json', None)
            heads = []
            for k in ('before', 'after'):
                for x in cj.get(k, []) or []:
                    if self.HEAD_CLS.search(x.get('cls') or '') and x.get('text'): heads.append(x['text'].strip())
            ranges = [(r['start_osis'], r['end_osis'] or r['start_osis'])] if r['start_osis'] else []
            items[r['id']] = {'row': r, 'stem': stem, 'ont': None, 'fields': {'title': [r['title'] or ''], 'caption': [r['caption'] or ''], 'heading': heads,
                              'linked': [], 'passages': []}, 'ranges': ranges, 'books': set(), 'links': []}
        by_stem = {}
        for it in items.values(): by_stem.setdefault(it['stem'], []).append(it)
        if self.oesv_ok():
            try:
                for m in self.q("select id, title, caption, image from oesv.media where image is not null and image != ''"):
                    stem = re.sub(r'\.(jpe?g|png|gif|svg)$', '', m['image'].rsplit('/', 1)[-1], flags=re.I).lower()
                    for it in by_stem.get(stem, [])[:1]:
                        if it['ont'] is None:
                            it['ont'] = m['id']
                            if m['title']: it['fields']['title'].append(m['title'])
                            if m['caption']: it['fields']['caption'].append(m['caption'])
                ont2it = {it['ont']: it for it in items.values() if it['ont']}
                if ont2it:
                    for l in self.q('select media_id, to_start, to_end from oesv.media_link'):
                        it = ont2it.get(l['media_id'])
                        if it and l['to_start']: it['ranges'].append((l['to_start'], l['to_end'] or l['to_start']))
                    for l in self.q("select src, rel, dst, source_id, method from oesv.edge where src like 'media:%' and (rel = 'depicts' or (rel = 'about' and dst like 'book:%'))"):
                        it = ont2it.get(l['src'])
                        if not it: continue
                        if l['rel'] == 'about': it['books'].add(l['dst'][5:]); continue
                        lab = None
                        for db in ('onto', 'oesv'):
                            if (db == 'onto' and not self.onto_ok()) : continue
                            rr = self.q('select label, type from %s.object where id=?' % db, l['dst'])
                            if rr: lab = rr[0]['label']; break
                        names = [lab] if lab else [l['dst'].split(':', 1)[-1].replace('-', ' ')]
                        if self.has_onto() and l['dst'].startswith('person:'):
                            names += [a['name'] for a in self.q('select name from onto.alias where object_id=?', l['dst'])]
                        names = list(dict.fromkeys(n for n in names if n))
                        it['fields']['linked'] += names
                        it['links'].append({'id': l['dst'], 'names': names, 'method': l['method'], 'source_id': l['source_id']})
            except sqlite3.Error:
                pass
        if self.onto_ok():
            try:
                for it in items.values():
                    for b in it['books']:
                        rr = self.q("select label from onto.object where id=?", 'book:' + b)
                        if rr: it['fields']['linked'].append(rr[0]['label'])
            except sqlite3.Error: pass
        ords = {r['osis']: r['ord'] for r in self.q('select osis, ord from verse')}
        for it in items.values():
            rr = []
            for a, z in it['ranges']:
                if a in ords: rr.append((ords[a], ords[z] if z in ords else ords.get(self.link_end(a, z), ords[a])))   # BE-36: '.999' and chapter-range ends
                for o in (a, z):
                    b = o.split('.')[0] if o else ''
                    if b in BY_OSIS: it['books'].add(b)
            it['ords'] = [(min(x, y), max(x, y)) for x, y in rr]
            labs = []
            for a, z in it['ranges']:
                try: labs.append(refs.span_label(a, z))
                except Exception: pass
            labs += [BY_OSIS[b][2] for b in it['books'] if b in BY_OSIS]
            it['fields']['passages'] = list(dict.fromkeys(labs))
            it['norm'] = {k: [self._norm(t) for t in v] for k, v in it['fields'].items()}
        idx = {'sig': sig, 'items': items, 'ords': ords, 'complete': (self.oesv_ok() or not self.has_oesv()) and (self.onto_ok() or not self.has_onto())}
        if idx['complete']: self._midx = idx          # don't cache an index built while an ontology db was locked
        return idx
    @staticmethod
    def _norm(t):
        t = (t or '').lower().replace('\u2019', "'")
        t = re.sub(r"'s\b", '', t).replace("'", '')          # possessive: Abraham's -> abraham, so "Abraham" matches it as a whole word
        return ' ' + re.sub(r"[^a-z0-9]+", ' ', t) + ' '
    FIELD_W = (('title', 10), ('caption', 6), ('heading', 5), ('linked', 5), ('passages', 4))
    def media_search(self, q, kind=None, limit=60):
        if not self.has_esv(): return []
        idx = self._media_index(); raw = (q or '').strip()
        if not raw:
            rows = [dict(it['row']) for it in idx['items'].values() if not kind or it['row']['kind'] == kind][:int(limit)]
            return self._media_rows(sorted(rows, key=lambda r: r['id']))
        scored = {}
        # 1) a Bible reference in the query -> images whose passage range overlaps it
        try:
            pr = refs.parse(raw); ids = self.resolve(pr) if pr else []
        except Exception: ids = []
        if ids:
            lo, hi = idx['ords'].get(ids[0]), idx['ords'].get(ids[-1])
            for mid, it in idx['items'].items():
                if lo is not None and any(a <= hi and b >= lo for a, b in it['ords']):
                    scored.setdefault(mid, {'score': 0, 'why': []}); scored[mid]['score'] += 12; scored[mid]['why'].append('passage ' + raw)
        terms = [] if ids else [self._norm(t).strip() for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9'\u2019]*", raw)]   # a plain reference ("Gen 12") matches by passage only
        terms = [t for t in terms if len(t) >= 2 and t not in STOP][:8]
        if terms:
            for mid, it in idx['items'].items():
                hit_all, sc, why = True, 0, []
                for t in terms:
                    best = 0; bw = None
                    for f, w in self.FIELD_W:
                        for txt in it['norm'][f]:
                            if (' ' + t + ' ') in txt: best, bw = w, f; break
                            if best == 0 and len(t) >= 5 and (' ' + t) in txt: best, bw = w * 0.5, f + ' (word starts with it)'
                        if best >= w: break
                    if best == 0: hit_all = False; break
                    sc += best
                    if bw and bw not in why: why.append(bw)
                if hit_all and sc:
                    scored.setdefault(mid, {'score': 0, 'why': []}); scored[mid]['score'] += sc; scored[mid]['why'] += [w for w in why if w not in scored[mid]['why']]
        out = []
        for mid, d in scored.items():
            it = idx['items'][mid]
            if kind and it['row']['kind'] != kind: continue
            r = dict(it['row']); r['score'] = round(d['score'], 1); r['matched'] = d['why']
            if not r.get('title'):
                r['title'] = next((t for t in it['fields']['title'] if t), None) or next((t for t in it['fields']['heading'] if t and len(t) < 120), None) or r.get('caption')
            r['linked_names'] = list(dict.fromkeys(it['fields']['linked']))[:12]; out.append(r)
        out.sort(key=lambda r: (-r['score'], r['id']))
        return self._media_rows(out[:int(limit)])
    def _media_rows(self, rows):
        for r in rows:
            r['range'] = refs.span_label(r['start_osis'], r['end_osis'] or r['start_osis']) if r.get('start_osis') and r['start_osis'].split('.')[0] in BY_OSIS else None
            r['places'] = self.q('select place_id, name from esv.esv_media_place where media_id=?', r['id'])
        return rows
    def media_file(self, mid):
        if not self.has_esv(): return None
        r = self.q('select file from esv.esv_media where id=?', mid)
        if not r:   # BE-8: ontology 'depicts' edges use the media: ids of the esv.media table (esvsb: ids in esv_media)
            alt = 'esvsb:' + mid.split(':', 1)[1] if mid.startswith('media:') else 'media:' + mid.split(':', 1)[-1]
            r = self.q('select file from esv.esv_media where id=?', alt)
        if not r:
            try: r = self.q("select image as file from esv.media where id in (?, ?) and image is not null and image <> ''", mid, 'media:' + mid.split(':', 1)[-1])
            except sqlite3.Error: r = []
        return r[0]['file'] if r else None
    def esv_search(self, q, limit=20):
        if not self.has_esv(): return []
        terms = [t for t in re.findall(r"[A-Za-z]{2,}", re.sub(r"'s\b", '', q or '')) if t.lower() not in STOP][:12]
        rows, seen = [], set()
        for fq in ('"%s"' % ' '.join(terms), ' AND '.join(terms), ' OR '.join(terms)) if terms else ():
            try: got = self.q('select f.osis, f.text from esv.esv_fts f where esv_fts match ? order by bm25(esv_fts) limit ?', fq, int(limit))
            except sqlite3.OperationalError: continue
            for r in got:
                if r['osis'] not in seen and len(rows) < limit: seen.add(r['osis']); rows.append(r)
            if len(rows) >= limit: break
        return [{'osis': r['osis'], 'ref': refs.label(r['osis']) if r['osis'].split('.')[0] in BY_OSIS else r['osis'], 'text': r['text'], 'translation': 'ESV'} for r in rows]
    # ---- optional ontology db (attached as "onto" when data/ontology.sqlite exists)
    def onto_meta(self):
        if not self.onto_ok(): return None
        tabs = [r['name'] for r in self.q("select name from onto.sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name")]
        return {'file': Path(self.onto_path).name, 'tables': {t: self.q('select count(*) n from onto."%s"' % t.replace('"', ''))[0]['n'] for t in tabs[:200]}}
    def onto_rows(self, table, limit=50, offset=0):
        meta = self.onto_meta()
        if not meta or table not in meta['tables']: raise ValueError('unknown ontology table')
        return self.q('select * from onto."%s" limit ? offset ?' % table.replace('"', ''), min(int(limit), 500), int(offset))

    # ---- ontology views for a passage (open layer `onto` + private ESV-derived layer `oesv`; both read-only, either may be absent)
    ENT_TYPES = ('person', 'place', 'event', 'group', 'theme', 'divine', 'covenant', 'prophecy')
    def onto_passage(self, osis_ids, per_type=25):
        out = {'entities': {}, 'passages': [], 'tables': [], 'layers': {'open': self.has_onto(), 'private': self.has_oesv()}}
        if not osis_ids: return out
        ph = ','.join('?' * len(osis_ids)); vids = ['verse:' + o for o in osis_ids]
        lo, hi = self._ord(osis_ids[0]), self._ord(osis_ids[-1])
        if self.has_onto():
            rows = self.q("""select e.src id, o.type, o.label, o.subtype, count(distinct e.dst) n, min(e.source_id) source_id, min(e.method) method, %s interp from onto.edge e join onto.object o on o.id = e.src
                             where e.dst in (%s) and e.rel in ('occurs_in','described_in') group by e.src order by n desc""" % (self._interp_col('e.src'), ph), *vids)
            rows += self.q("""select e.dst id, o.type, o.label, o.subtype, count(distinct e.src) n, min(e.source_id) source_id, min(e.method) method, %s interp from onto.edge e join onto.object o on o.id = e.dst
                              where e.src in (%s) and e.rel in ('has_theme','uses_divine_name') group by e.dst order by n desc""" % (self._interp_col('e.dst'), ph), *vids)
            for r in rows:
                t = r['type'].lower()
                if t in self.ENT_TYPES and len(out['entities'].setdefault(t, [])) < per_type: out['entities'][t].append(r)
        if self.has_oesv() and lo is not None:
            out['passages'] = self.q("""select o.id, o.subtype, o.label, json_extract(o.props,'$.start') s, json_extract(o.props,'$.end') e from oesv.object o
                join verse a on a.osis = json_extract(o.props,'$.start') join verse b on b.osis = json_extract(o.props,'$.end')
                where o.type='Passage' and a.ord <= ? and b.ord >= ? order by (b.ord - a.ord) limit 12""", hi, lo)
            out['tables'] = self.q("""select m.id, m.kind, m.title, m.era, m.table_text, m.anchor_osis from oesv.media m join oesv.edge e on e.src = m.id and e.rel = 'about'
                where e.dst in (%s) and m.table_text is not null and m.table_text != '' group by m.id limit 12""" % ph, *vids)
        return out
    def _cdb(self):
        f = Path(__file__).resolve().parent.parent / 'data' / 'commentary.sqlite'
        if not f.is_file(): return None
        c = sqlite3.connect('file:%s?mode=ro' % f, uri=True, check_same_thread=False); c.row_factory = sqlite3.Row; return c
    def commentary(self, osis='', limit_chars=6000, source_id='', book='', chapter=0):
        """BE-26b / BE-45: public-domain commentaries covering one verse or chapter (attributed interpretation)."""
        c = self._cdb()
        if not c: return {'available': False, 'items': [], 'sources': []}
        srcs = [dict(r) for r in c.execute('select id, name, author, license, attribution from source order by id').fetchall()]
        params = []
        if osis:
            try: b, ch, v = osis.split('.'); ch, v = int(ch), int(v)
            except ValueError: c.close(); return {'available': True, 'items': [], 'sources': srcs}
            sql = 'select c.id, c.source_id, c.start_osis, c.end_osis, c.v1, c.v2, c.text, s.name, s.author, s.license, s.attribution from comment c join source s on s.id=c.source_id where c.book=? and c.chapter=? and c.v1<=? and c.v2>=?'
            params = [b, ch, v, v]
        elif book and int(chapter or 0) > 0:
            sql = 'select c.id, c.source_id, c.start_osis, c.end_osis, c.v1, c.v2, c.text, s.name, s.author, s.license, s.attribution from comment c join source s on s.id=c.source_id where c.book=? and c.chapter=?'
            params = [book, int(chapter)]
        else:
            c.close(); return {'available': True, 'items': [], 'sources': srcs}
        if source_id:
            sql += ' and c.source_id=?'
            params.append(source_id)
        sql += ' order by c.v1, c.source_id limit 60'
        rows = c.execute(sql, tuple(params)).fetchall()
        c.close()
        return {'available': True, 'sources': srcs, 'items': [dict(r, text=r['text'][:limit_chars], truncated=len(r['text']) > limit_chars) for r in rows]}
    def commentary_search(self, q, limit=30):
        c = self._cdb()
        if not c: return []
        terms = [t for t in re.findall(r"[A-Za-z]{2,}", q or '') if t.lower() not in STOP][:8]
        out = []
        for fq in ((' AND '.join(terms), ' OR '.join(terms)) if terms else ()):
            try: out = c.execute("select c.source_id, c.start_osis, c.end_osis, s.name, snippet(comment_fts, 0, '', '', ' … ', 24) snip from comment_fts f join comment c on c.id=f.rowid join source s on s.id=c.source_id where comment_fts match ? order by bm25(comment_fts) limit ?", (fq, int(limit))).fetchall()
            except sqlite3.OperationalError: out = []
            if out: break
        c.close(); return [dict(r) for r in out]
    # ---- BE-26c/d/e: study-note search, timeline, family graph
    def note_search(self, q, limit=30):
        if not self.esv_has('study_note_fts'): return []
        terms = [t for t in re.findall(r"[A-Za-z]{2,}", q or '') if t.lower() not in STOP][:8]
        if not terms: return []
        for fq in (' AND '.join(terms), ' OR '.join(terms)):
            try: rows = self.q("select n.id, n.start_osis, n.end_osis, n.title, substr(n.text, 1, 400) snip from esv.study_note_fts f join esv.study_note n on n.rowid=f.rowid where study_note_fts match ? order by bm25(study_note_fts) limit ?", fq, int(limit))
            except sqlite3.OperationalError: rows = []
            if rows: return rows
        return []
    def timeline(self):
        import json as _j
        if not self.has_onto(): return {'items': []}
        try: rng = _j.loads((Path(__file__).resolve().parent.parent / 'data' / 'timeline_ranges.json').read_text(encoding='utf-8'))['events']
        except Exception: rng = []
        refs_, ppl = {}, {}
        for r in self.q("select src, min(ref_start) r from onto.edge where rel='described_in' and src like 'event:%' group by src"): refs_[r['src']] = r['r']
        for r in self.q("select e.dst ev, o.id pid, o.label from onto.edge e join onto.object o on o.id=e.src where e.rel='participant_in' and o.type='Person'"): ppl.setdefault(r['ev'], []).append([r['pid'], r['label']])
        out = []
        for r in self.q("select id, label, props, source_id, method from onto.object where type='Event'"):
            d = _j.loads(r['props'] or '{}'); y = d.get('startDate')
            try: y = int(str(y).split('-')[0] if str(y).count('-') > 1 and not str(y).startswith('-') else y)
            except Exception: continue
            it = {'id': r['id'], 'label': r['label'], 'year': y, 'ref': refs_.get(r['id']), 'book': (refs_.get(r['id']) or '').split('.')[0], 'people': ppl.get(r['id'], [])[:8],
                  'source_id': r['source_id'] or '', 'method': r['method'] or '',
                  'note': d.get('dates_note') or 'Theographic chronology (one reconstruction; not a consensus date)', 'duration': d.get('duration'), 'debated': d.get('interpretive_status') or ''}
            for g in rng:
                if g['match'] in r['label'].lower(): it.update({'from': g['from'], 'to': g['to'], 'views': g['views']}); break
            out.append(it)
        out.sort(key=lambda t: t['year'])
        return {'items': out, 'source': 'Theographic Bible Metadata (CC BY-SA 4.0) dates: one reconstruction, not consensus. Ranges for debated dates: data/timeline_ranges.json (views attributed).'}
    def timeline_passage(self, book, chapter):
        """BE-45 Bridge 6: historical Events linked to verses in one chapter."""
        import json as _j
        if not self.has_onto() or not book: return {'book': book, 'chapter': int(chapter or 0), 'events_by_osis': {}}
        pref = 'verse:%s.%d.%%' % (book, int(chapter or 1))
        rows = self.q("""select e.dst vid, o.id eid, o.label, o.props, o.source_id, o.method
            from onto.edge e join onto.object o on o.id=e.src
            where e.rel='described_in' and e.src like 'event:%%' and e.dst like ?
            order by e.dst, o.id""", pref)
        by_osis = {}
        for r in rows:
            osis = r['vid'][6:] if r['vid'].startswith('verse:') else r['vid']
            d = _j.loads(r['props'] or '{}'); y = d.get('startDate')
            try: y = int(str(y).split('-')[0] if str(y).count('-') > 1 and not str(y).startswith('-') else y)
            except Exception: y = None
            lst = by_osis.setdefault(osis, [])
            if not any(x['id'] == r['eid'] for x in lst):
                lst.append({'id': r['eid'], 'label': r['label'], 'year': y, 'source_id': r['source_id'] or '', 'method': r['method'] or ''})
        return {'book': book, 'chapter': int(chapter or 1), 'events_by_osis': by_osis}
    def family(self, oid):
        import json as _j
        if not self.has_onto(): return {'error': 'no ontology'}
        me = self.q("select id, label, props from onto.object where id=? and type='Person'", oid)
        if not me: return {'error': 'unknown person'}
        def P(pid):
            r = self.q("select id, label, props from onto.object where id=?", pid)
            if not r: return None
            pr = r[0]['props'] or ''; unc = bool(re.search(r'uncertain|possibly|probably|identif', pr, re.I))
            return {'id': pid, 'label': r[0]['label'], 'uncertain': unc, 'years': (lambda d: (d.get('birthYear'), d.get('deathYear')))(_j.loads(pr or '{}'))}
        rel = {'parents': [], 'children': [], 'spouses': [], 'siblings': []}
        for e in self.q("select src, rel, dst, confidence, method, note, source_id from onto.edge where rel in ('parent_of','spouse_of','sibling_of') and (src=? or dst=?)", oid, oid):
            other = e['dst'] if e['src'] == oid else e['src']
            k = 'siblings' if e['rel'] == 'sibling_of' else 'spouses' if e['rel'] == 'spouse_of' else ('children' if e['src'] == oid else 'parents')
            p = P(other)
            if not p or any(x['id'] == other for x in rel[k]): continue
            p.update({'confidence': e['confidence'], 'method': e['method'], 'note': e['note'], 'source': e['source_id']}); rel[k].append(p)
        same = [dict(r) for r in self.q("select dst id, note from onto.edge where rel='same_as' and src=?", oid)]
        return dict(person=P(oid), same_as=same, source='Theographic Bible Metadata family links (CC BY-SA 4.0) and app ontology edges; dashed = confidence below 1 or an uncertain identification.', **rel)

    def onto_object(self, oid, limit=40):
        db = 'onto'
        r = self.q('select * from onto.object where id=?', oid) if self.has_onto() else []
        if not r and self.has_oesv(): r = self.q('select * from oesv.object where id=?', oid); db = 'oesv'
        if not r: return None
        o = r[0]; res = {'object': o, 'aliases': [], 'out': [], 'in': [], 'layer': 'open' if db == 'onto' else 'private (ESV Study Bible derived)'}
        if oid.startswith('divine:'):                                   # BE-13: Greek / Latin equivalents on Names-of-God entries
            eq = self.divine_equivalents()
            if oid in eq.get('by_id', {}):
                res['divine_equivalents'] = dict(eq['by_id'][oid], sources=eq['sources'], psalm_numbering_note=eq['psalm_numbering_note'])
        if db == 'onto':
            res['aliases'] = [a['name'] for a in self.q('select name from onto.alias where object_id=? limit 30', oid)]
            for k, w, f in (('out', 'e.src', 'e.dst'), ('in', 'e.dst', 'e.src')):
                res[k] = self.q("""select e.rel, e.%s other, o2.label, o2.type, count(*) n, min(e.ref_start) ref_start, min(e.source_id) source_id, min(e.method) method,
                                   sum(case when e.props like '%%"mention_kind": "interpretive"%%' then 1 else 0 end) n_interpretive, min(json_extract(e.props,'$.interpretive_status')) interp_status from onto.edge e left join onto.object o2 on o2.id = e.%s
                                   where %s = ? and e.rel not in ('cross_references') group by e.rel, e.%s order by n desc limit ?""" % (f[2:], f[2:], w, f[2:]), oid, limit)
            if self.interp_ok():
                res['interp'] = self.interp_detail(oid)
                res['interpretive_links'] = [r['ref_start'] for r in self.q('''select ref_start from onto.edge where src=? and props like '%"mention_kind": "interpretive"%' limit 80''', oid)]
        return res
    # ---- contested readings (interp-1.0.0, accuracy review 2026-12-08): props.interpretive_status + props.interpretations, indexed in onto.interp_index
    STATUS_LABEL = {'contested': 'Interpretations differ', 'multiple_traditional_readings': 'Interpretations differ', 'ambiguous': 'Uncertain: several proposals', 'textual_variant': 'Text varies',
                    'canon_dispute': 'Canon disputed', 'historicity_debated': 'Historicity debated'}
    def interp_ok(self):
        if not self.onto_ok(): return False
        k = ('interp_ok', self._sig()); c = getattr(self, '_interp_ok', {})
        if k not in c:
            try: c[k] = bool(self.q("select 1 from onto.sqlite_master where name='interp_index'"))
            except Exception: c[k] = False
            self._interp_ok = c
        return c[k]
    def _interp_col(self, expr):
        return "(select status from onto.interp_index ii where ii.id = %s)" % expr if self.interp_ok() else "null"
    def interp_lookup(self, ids):
        if not ids or not self.interp_ok(): return {}
        return {r['id']: r for r in self.q('select id, kind, type, label, status, n_readings, textual_variant, inherited_from from onto.interp_index where id in (%s)' % ','.join('?' * len(ids)), *ids)}
    def interp_detail(self, oid):
        """Full tag for one object or edge id (an inherited tag is resolved to its source); None if the id is not tagged."""
        if not self.interp_ok(): return None
        ix = self.q('select * from onto.interp_index where id=?', oid)
        if not ix: return None
        ix = ix[0]; tbl = 'edge' if ix['kind'] == 'edge' else 'object'
        r = self.q('select props from onto.%s where id=?' % tbl, oid)
        pr = json.loads(r[0]['props']) if r and r[0]['props'] else {}
        it = pr.get('interpretations') or {}
        out = {'id': oid, 'label': ix['label'], 'type': ix['type'], 'status': pr.get('interpretive_status') or ix['status'], 'inherited_from': it.get('inherited_from')}
        out['status_label'] = self.STATUS_LABEL.get(out['status'], 'Interpretations differ')
        if it.get('inherited_from'):
            base = self.interp_detail(it['inherited_from'])
            if base: out.update({k: base.get(k) for k in ('summary', 'dimensions', 'readings', 'key_texts', 'confidence', 'provenance', 'note', 'related_ids', 'source_counts')}); out['inherited_label'] = base['label']
            else: out.update({'summary': it.get('summary'), 'readings': []})
        else:
            out.update({k: it.get(k) for k in ('summary', 'dimensions', 'readings', 'key_texts', 'confidence', 'provenance', 'note', 'related_ids', 'source_counts', 'rule')})
        out['n_readings'] = len(out.get('readings') or [])
        # BE-30: source-check flags from tags v2 (red = unverifiable/wrong source, yellow = partly supported), computed from the readings shown
        fl = [x for rd in (out.get('readings') or []) for x in (rd.get('sources') or []) if isinstance(x, dict) and x.get('flag') in ('red', 'yellow')]
        out['has_red_flag'] = any(x['flag'] == 'red' for x in fl); out['n_red'] = sum(x['flag'] == 'red' for x in fl); out['n_yellow'] = sum(x['flag'] == 'yellow' for x in fl)
        out['rule'] = 'Attributed interpretations, not data: the point is disputed; no reading is presented as plain fact.'
        return out
    def interp_red_verses(self):
        """BE-30: set of verse osis ids whose contested-readings tag has a red-flag source (cached by db signature)"""
        k = ('interp_red', self._sig()); c = getattr(self, '_interp_red', {})
        if k not in c:
            red = set()
            try:
                for row in self.q("select o.id, o.props from onto.object o join onto.interp_index ii on ii.id = o.id where o.id like 'verse:%'"):
                    oid, props = row['id'], row['props']
                    it = (json.loads(props) if props else {}).get('interpretations') or {}
                    if it.get('inherited_from'):
                        b = self.interp_detail(it['inherited_from']); it = b or {}
                    if it.get('has_red_flag') or any(x.get('flag') == 'red' for rd in it.get('readings') or [] for x in rd.get('sources') or [] if isinstance(x, dict)): red.add(oid[6:])
            except Exception: red = set()
            c = {k: red}; self._interp_red = c
        return c[k]
    def interp_passage(self, osis_ids):
        """tagged verses of a passage (reader badges) and how many tagged entities/places the passage links to"""
        if not osis_ids or not self.interp_ok(): return {'verses': {}, 'available': False}
        got = self.interp_lookup(['verse:' + o for o in osis_ids])
        return {'available': True, 'verses': {k[6:]: {'status': v['status'], 'label': v['label'], 'status_label': self.STATUS_LABEL.get(v['status'], 'Interpretations differ'), 'textual_variant': v['textual_variant'], 'has_red_flag': k[6:] in self.interp_red_verses()} for k, v in got.items()}}
    def _has_col(self, schema, table, col): return any(r['name'] == col for r in self.q('pragma %s.table_info(%s)' % (schema, table)))
