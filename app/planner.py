"""Evidence planner (rules first; the small model is optional and only used when rules find nothing).
plan(question, store) -> {'mode', 'refs': [(start_osis, end_osis, label)], 'strongs': [ids], 'entities': [{id,label,type}], 'books': [osis],
                          'keywords': [...], 'why': [...]}
Book names are never keywords: "Hebrews" is a book scope, not the word "Hebrew"; "Acts 13-14" is a full range, not the word "acts"."""
import re, threading, unicodedata
import refs
from books import ALIASES, BY_OSIS
from store import STOP

MODES = ('word_study', 'passage', 'topical', 'compare', 'harmony', 'timeline')
# common transliterations -> extended Strong's ids (STEPBible numbering, 4 digits)
TRANSLIT = {
    'hesed': ['H2617A'], 'chesed': ['H2617A'], 'checed': ['H2617A'], 'shalom': ['H7965'], 'ruach': ['H7307'], 'ruah': ['H7307'], 'nephesh': ['H5315'], 'nefesh': ['H5315'],
    'torah': ['H8451'], 'emunah': ['H0530'], 'tsedaqah': ['H6666'], 'tzedakah': ['H6666'], 'tsedeq': ['H6664'], 'mishpat': ['H4941'], 'kabod': ['H3519'], 'kavod': ['H3519'],
    'berith': ['H1285'], 'berit': ['H1285'], 'goel': ['H1350'], 'qadosh': ['H6918'], 'kadosh': ['H6918'], 'ahavah': ['H0160'], 'aheb': ['H0157'], 'ahav': ['H0157'],
    'emet': ['H0571'], 'emeth': ['H0571'], 'yada': ['H3045'], 'shema': ['H8085'], 'teshuvah': ['H8666'], 'shub': ['H7725'], 'shuv': ['H7725'], 'kipper': ['H3722'],
    'hineni': ['H2009'], 'selah': ['H5542'], 'elohim': ['H0430G'], 'adonai': ['H0136'], 'shaddai': ['H7706'], 'elyon': ['H5945B'], 'yhwh': ['H3068G'], 'yahweh': ['H3068G'],
    'agape': ['G0026'], 'agapao': ['G0025'], 'agapan': ['G0025'], 'phileo': ['G5368'], 'philia': ['G5373'], 'philos': ['G5384'], 'storge': ['G5388'], 'eros': [],
    'logos': ['G3056'], 'rhema': ['G4487'], 'charis': ['G5485'], 'pistis': ['G4102'], 'pisteuo': ['G4100'], 'dikaiosyne': ['G1343'], 'dikaiosune': ['G1343'],
    'dikaioo': ['G1344'], 'ekklesia': ['G1577'], 'ecclesia': ['G1577'], 'parakletos': ['G3875'], 'paraclete': ['G3875'], 'kyrios': ['G2962'], 'kurios': ['G2962'],
    'sarx': ['G4561'], 'pneuma': ['G4151'], 'psyche': ['G5590'], 'hilasterion': ['G2435'], 'hilasmos': ['G2434'], 'koinonia': ['G2842'], 'metanoia': ['G3341'],
    'metanoeo': ['G3340'], 'euangelion': ['G2098'], 'evangelion': ['G2098'], 'soteria': ['G4991'], 'sozo': ['G4982'], 'apostolos': ['G0652'], 'doulos': ['G1401'],
    'kenosis': ['G2758'], 'kenoo': ['G2758'], 'parousia': ['G3952'], 'basileia': ['G0932'], 'hagios': ['G0040'], 'aion': ['G0165'], 'aionios': ['G0166'],
    'zoe': ['G2222'], 'bios': ['G0979'], 'eirene': ['G1515'], 'elpis': ['G1680'], 'doxa': ['G1391'], 'hamartia': ['G0266'], 'nomos': ['G3551'], 'telos': ['G5056'],
    'abba': ['G0005'], 'amen': ['G0281'], 'maranatha': ['G3134'], 'hosanna': ['G5614'], 'theos': ['G2316'], 'christos': ['G5547'], 'mysterion': ['G3466'],
    'paraklesis': ['G3874'], 'makarios': ['G3107'], 'propitiation': [], 'agapē': ['G0026'],
}
PAIRS = {('agape', 'phileo'): ['G0025', 'G0026', 'G5368']}
CUES = {
    'word_study': r"\bword stud(?:y|ies)\b|\b(?:hebrew|greek|aramaic|original)\s+(?:word|term|lemma)s?\b|\bstrong'?s\b|\blemma\b|\bwhat does the (?:hebrew|greek)\b|\b[HG]\d{1,4}[A-Z]?\b|\bword\b.*\bmean",
    'compare': r'\bcompare (?:the )?translations?\b|\btranslations?\b|\b(?:kjv|esv|web|asv)\b.*\b(?:kjv|esv|web|asv|translate|render)|\brender(?:s|ed|ing)?\b|\btranslated?\b',
    'harmony': r'\bharmon(?:y|ize|ise)\b|\bparallel(?:s| accounts?)?\b|\bsynoptic\b|\b(?:each|all four|four|the) gospels?\b|\baccounts?\b.*\b(?:compare|differ|agree)|\bcompare\b.*\baccounts?\b',
    'timeline': r'\btimeline\b|\bitinerar(?:y|ies)\b|\bjourneys?\b|\btravel(?:s|ed|led)?\b|\broute\b|\bchronolog|\bin what order\b|\bsequence\b|\bwhere did\b.*\bgo\b|\bstops?\b',
}
XSTOP = set('were been being has have had him her his hers she he they them their its who whom whose was were also other others some any all each every one two three four many much more most very just only like did does done made make makes trace give tell show find according about bible scripture'.split())
TITLES = set('king lord god son father christ prophet priest queen prince the'.split())
QWORDS = set('word study hebrew greek aramaic original term lemma strong strongs compare translation translations render rendered rendering translated harmony harmonize parallel parallels synoptic gospel gospels account accounts timeline itinerary journey journeys travel route chronology order sequence explain exegesis passage chapter verse verses mean meaning difference between versus vs used use uses kjv esv web asv nt ot new old testament quote quotes quoted quotation quotations show list give summarize summary teach teaches teaching'.split())

def norm_translit(s):
    s = unicodedata.normalize('NFKD', s.lower()); s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", '', s)

class Planner:
    def __init__(self, store):
        self.s = store; self.lock = threading.Lock(); self._ents = None; self._translit = None; self._sig = None
    # ---- lookup tables (built once per ontology file version)
    def _tables(self):
        sig = self.s._sig()
        if self._ents is not None and sig == self._sig: return
        with self.lock:
            ents, counts = {}, {}
            if self.s.onto_ok():
                for r in self.s.q("select src, count(*) n from onto.edge where rel in ('occurs_in','described_in') and src not like 'lemma:%' group by src"): counts[r['src']] = r['n']
                types = ('Person', 'Place', 'Event', 'Group', 'Theme', 'DivineName', 'Covenant', 'Prophecy')
                rows = self.s.q("select id, type, label from onto.object where type in (%s)" % ','.join('?' * len(types)), *types)
                lab = {r['id']: r for r in rows}
                names = [(r['label'], r['id']) for r in rows] + [(a['name'], a['object_id']) for a in self.s.q('select name, object_id from onto.alias') if a['object_id'] in lab]
                for name, oid in names:
                    for k in {name.lower().strip(), re.sub(r'\s*\(.*?\)\s*', ' ', name).lower().strip()}:
                        if len(k) < 3: continue
                        ents.setdefault(k, set()).add(oid)
                self._lab = lab
            self._counts = counts; self._ents = ents
            tl = {}
            for r in self.s.q('select strong, translit from lemma where translit is not null'):
                k = norm_translit(r['translit'])
                if len(k) >= 4: tl.setdefault(k, []).append(r['strong'])
            self._translit = tl; self._sig = sig
    def expand(self, strongs):
        """'H7965' -> the extended ids actually used in the text (H7965G, ...) when the bare number is not used"""
        out = []
        for s in strongs:
            if self.lemma_counts([s]): out.append(s); continue
            ext = [r['strong'] for r in self.s.q("select strong, count(*) n from word where strong like ? group by strong order by n desc", s + '%') if re.fullmatch(re.escape(s) + '[A-Z]?', r['strong'])]
            out += ext[:3] or [s]
        return list(dict.fromkeys(out))
    def lemma_counts(self, strongs):
        if not strongs: return {}
        return {r['strong']: r['n'] for r in self.s.q('select strong, count(*) n from word where strong in (%s) group by strong' % ','.join('?' * len(strongs)), *strongs)}
    # ---- the plan
    def plan(self, question, context_ids=None):
        self._tables(); q = question.strip(); ql = q.lower(); why = []
        # 1. references (full ranges, never cut)
        rlist, spans = [], []
        for b, c1, v1, c2, v2 in refs.find_refs(q, 12):
            if b not in BY_OSIS: continue
            try: ids = self.s.resolve((b, c1, v1, c2, v2))
            except ValueError: continue
            if ids: rlist.append((ids[0], ids[-1], refs.span_label(ids[0], ids[-1]), len(ids)))
        for m in re.finditer(r'\b((?:[1-3]\s?)?[A-Za-z]+(?:\s(?:of\s)?[A-Za-z]+)?)\.?\s+(\d{1,3})\s*[-–]\s*(\d{1,3})\b(?!\s*:)', q):
            b = refs.book_of(m.group(1)) or refs.book_of(m.group(1).split()[-1])
            if not b or ':' in q[m.end():m.end() + 1]: continue
            try: ids = self.s.resolve((b, int(m.group(2)), None, int(m.group(3)), None))
            except ValueError: continue
            if ids:
                rlist = [r for r in rlist if not (r[0].split('.')[0] == b and r[0].split('.')[1] == m.group(2))]
                rlist.append((ids[0], ids[-1], refs.span_label(ids[0], ids[-1]), len(ids)))
        for m in refs.REF_RE.finditer(q): spans.append((m.start(), m.end()))
        for m in refs.OSIS_RE.finditer(q): spans.append((m.start(), m.end()))
        # 2. Strong's numbers and transliterated lemmas
        strongs, words = [], re.findall(r"[A-Za-zāēīōūĀĒĪŌŪ']+", q)
        for m in re.finditer(r'\b([HG])(\d{1,4})([A-Z]?)\b', q): strongs.append('%s%04d%s' % (m.group(1), int(m.group(2)), m.group(3)))
        for w in words:
            k = norm_translit(w)
            if k in ALIASES and w[0].isupper(): continue
            if k in TRANSLIT: strongs += TRANSLIT[k]; why.append('"%s" is a transliterated %s word' % (w, 'Hebrew' if (TRANSLIT[k] or ['H'])[0][0] == 'H' else 'Greek'))
            elif len(k) >= 5 and k not in STOP and k not in QWORDS and not self._is_english(k):
                for cand in (k, 'c' + k if k.startswith('h') else None):
                    if cand and cand in self._translit:
                        cs = self._translit[cand]; cnt = self.lemma_counts(cs); best = max(cs, key=lambda s: cnt.get(s, 0))
                        if cnt.get(best): strongs.append(best); why.append('"%s" matches the transliteration of %s' % (w, best)); break
        if re.search(r'\bagape\b', ql) and re.search(r'\bphileo\b', ql): strongs += PAIRS[('agape', 'phileo')]
        strongs = self.expand(list(dict.fromkeys(strongs)))
        # 3. books named without a chapter are a scope, never a keyword
        books, booktoks = [], set()
        for m in re.finditer(r'\b((?:[1-3]\s?)?[A-Za-z]+(?:\s(?:of\s)?[A-Za-z]+)?)\b', q):
            pass
        toks = re.findall(r"(?:[1-3]\s)?[A-Za-z]+", q)
        for i, t in enumerate(toks):
            key = t.replace(' ', '').lower()
            if key in ALIASES and (t[0].isupper() or t[0].isdigit()) and len(key) >= 3 and (key in {k.lower().replace(' ', '') for v in BY_OSIS.values() for k in (v[1], v[2])} | {'psalm'}):
                b = ALIASES[key]
                if not any(s <= q.find(t) < e for s, e in spans): books.append(b)
                booktoks.add(t.lower()); booktoks.update(t.lower().split())
        for r in rlist: booktoks.update(refs.label(r[0]).rsplit(' ', 1)[0].lower().split())
        books = list(dict.fromkeys(books))
        # 4. entities (longest n-gram first; a bare lowercase word only matches a Theme)
        entities, used = [], set()
        wtoks = re.findall(r"[A-Za-z][A-Za-z'’-]*", re.sub(r"['’]s\b", '', q))
        for n in (4, 3, 2, 1):
            for i in range(len(wtoks) - n + 1):
                if any(j in used for j in range(i, i + n)): continue
                gram = ' '.join(wtoks[i:i + n]); g = gram.lower()
                if g in STOP or g in XSTOP or g in QWORDS or g not in self._ents: continue
                if n == 1 and g in TITLES: continue
                if g in booktoks and (any(s <= q.find(gram) < e for s, e in spans) or not any(c.startswith('person:') for c in self._ents[g])): continue
                cands = self._ents[g]
                if n == 1 and not gram[0].isupper():
                    cands = {c for c in cands if c.startswith(('theme:', 'covenant:', 'divine:'))}
                    if not cands: continue
                best = sorted(cands, key=lambda c: -self._counts.get(c, 0))
                if not best: continue
                top = best[0]
                if i > 0 and wtoks[i - 1].lower() in ('the', 'of') and gram.lower() in ('word', 'lord') : continue
                entities.append({'id': top, 'label': self._lab[top]['label'], 'type': self._lab[top]['type'], 'alts': best[1:4], 'gram': gram})
                used.update(range(i, i + n))
        ent_words = {w.lower() for e in entities for w in e['gram'].split()}
        # 5. keywords: what is left after removing stop words, cue words, book names, refs and entity names
        kw = []
        for t in re.findall(r"[A-Za-z]{3,}", re.sub(r"['’]s\b", '', refs.REF_RE.sub(' ', q))):
            tl = t.lower()
            if tl in STOP or tl in XSTOP or tl in QWORDS or tl in booktoks or tl.replace(' ', '') in ALIASES and t[0].isupper() or norm_translit(t) in TRANSLIT: continue
            if tl in ent_words: continue
            kw.append(tl)
        kw = list(dict.fromkeys(kw))
        # 6. mode
        mode = None
        for m in ('word_study', 'harmony', 'timeline', 'compare'):
            if re.search(CUES[m], q, re.I): mode = m; break
        if mode == 'compare' and strongs: mode = 'word_study'
        if mode is None and strongs and (len(re.findall(r'\w+', q)) <= 12 or re.search(r'\b(?:mean|meaning|used|use)\b', ql)): mode = 'word_study'
        if mode is None and rlist and not entities and len(kw) <= 6: mode = 'passage'
        if mode is None and rlist and re.search(r'\b(?:explain|exegesis|meaning|mean|argument|teach|say|says|context|structure|summar)', ql): mode = 'passage'
        if mode is None: mode = 'topical'
        if mode == 'timeline' and not rlist and not entities and not books: mode = 'topical'
        # quote questions ("where does the NT quote Isaiah 53") are topical with quote edges forced on
        quotes = bool(re.search(r'\bquot(?:e|es|ed|ing|ation|ations)\b|\bcites?\b|\bfulfil', ql))
        return {'mode': mode, 'refs': rlist, 'strongs': strongs, 'entities': entities, 'books': books, 'keywords': kw, 'quotes': quotes,
                'nt_only': bool(re.search(r'\b(?:new testament|nt)\b', ql)), 'ot_only': bool(re.search(r'\b(?:old testament|ot)\b', ql) and not re.search(r'\b(?:new testament|nt)\b', ql)),
                'why': why}
    _eng = {}
    def _is_english(self, w):
        if w in self._eng: return self._eng[w]
        try: n = self.s.q("select count(*) n from verse_fts where verse_fts match ? and translation in ('KJV','WEB')", '"%s"' % w)[0]['n']
        except Exception: n = 1
        self._eng[w] = n > 0; return n > 0
