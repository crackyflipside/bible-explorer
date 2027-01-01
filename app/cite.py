"""Strict citation check for AI answers. check(text, pack, store) -> {'text', 'dropped': [{'sentence','reason'}], 'flagged': [...], 'cited': [osis]}
Rules (per sentence, line structure and markdown kept):
1. Every [ref] must parse. Accepted: [John 3:16], [John 3:16-18], [Acts 13:52-14:3] (cross-chapter), [Acts 13:52–Acts 14:3], [Rom 9:6; 9:11], [John 21:15, 17].
   A single verse must be in Sources; a range is accepted when every verse is in Sources, or when it has 3+ verses, both ends and at least 60% are in Sources.
   Any citation outside Sources -> the sentence is dropped.
2. Quoted words ("..." / “...”, 3+ words) must appear in the cited verses (any translation) or, for note claims, in the notes given; otherwise dropped.
3. Sentences that attribute a claim to the ESV Study Bible / a study note / an article must match a NOTE or ARTICLE in Sources
   (covering a cited verse when one is cited) with real word overlap; otherwise dropped.
4. Factual sentences with no citation (and no citation elsewhere on the same line/bullet) are kept but flagged.
5. Pseudo-citations ([PLACE DATA], [DATA], [NOTE], [ARTICLE]...) are rewritten: a place fact gets the verses that name the place plus "(app place data)";
   note/article tags become "(ESV Study Bible)" and then face rule 3; anything else becomes "(app data)".
6. Distances (km/miles) must be numbers the app computed (geo facts); otherwise dropped.
7. "X is also called / known as Y": X and Y must appear together in one source given (a verse, note, or app fact); otherwise dropped.
8. Relevance: in a sentence with several citations, a cited verse that shares no content word with the sentence is removed (listed);
   if it is the only citation, the sentence is flagged."""
import re, unicodedata
import refs

BR = re.compile(r'\[([^\[\]]{3,120})\]')
WORKS = re.compile(r"\b(?:ESV Study Bible|ESVSB|study notes?|note (?:on|for)|Easton'?s?|ISBE|International Standard Bible|Nave'?s?|Torrey'?s?|Smith'?s|Tyndale|Schaff'?s?|Catholic Encyclopedia|American Tract)\b", re.I)   # BE-23
SIM_ABS = 0.80   # BE-23b: keep a no-shared-words citation when its embedding similarity to the sentence is at least this (calibrated: unrelated pairs scored <= 0.76, close paraphrases >= 0.82)
# BE-23b: concept bridges. Words in one group count as shared meaning (e.g. "snatched" ~ "separate", "election" ~ "predestinate").
CONCEPTS = [g.split() for g in '''elect election chosen choose chose predestined predestinate predestination foreknew foreknow foreknowledge calling called
snatch snatched pluck separate separated perish taken
saved salvation save saves savior saviour redeem redeemed redemption deliver delivered justified justify rescue
assurance assured sure certain confident confidence persuaded know knowing
eternal everlasting forever endless
love loved loves loving charity
faith believe believes believed believing believer believers trust trusted
grace gift gifts favor favour freely
sin sins sinned sinner sinners iniquity iniquities transgression transgressions trespass trespasses
forgive forgiven forgiveness pardon pardoned remission
holy holiness sanctify sanctified sanctification
resurrection raised rise risen arose
death died dead die dying
glory glorified glorify
spirit ghost
power powers principalities might
good goodness purpose purposes
new regeneration regenerate born birth renewed renewal'''.split(chr(10))]
CONCEPT_OF = {w[:5]: i for i, g in enumerate(CONCEPTS) for w in g if len(w) >= 4}
def bridged(st): return st | {'#%d' % CONCEPT_OF[w] for w in st if w in CONCEPT_OF}
SUGGEST = re.compile(r'suggested verses', re.I)   # BE-23: "Suggested verses to check" list (references only, not citations)
PLAINREF = re.compile(r'((?:[1-3] ?)?[A-Z][a-z]+\.? \d{1,3}:\d{1,3}(?:\s?[-\u2013]\s?\d{1,3})?)')
NOTE_CLAIM = re.compile(r'\b(?:ESV Study Bible|study notes?|the note|notes? (?:on|for|says|suggests|explains)|ESVSB|Crossway|the article|ESV SB)\b', re.I)
QUOTE = re.compile(r'[“"](?!\s)([^”"]{8,400}?)(?<!\s)[”"]')   # a real quotation does not start or end with a space
META = re.compile(r'^(?:in summary|overall|to summarize|summary|one reading|many christians|some interpreters|interpreters|the sources? (?:do|does|provided)|these (?:verses|sources)|'
                  r'i |this answer|note:|please|if you|you can|let me)', re.I)
PSEUDO = re.compile(r'\[\s*(PLACE DATA|MAP DATA|PLACE|DATA|NOTE|ARTICLE|WORD|FACT|SOURCES?)\b[^\[\]]{0,60}\]', re.I)
ALIAS = re.compile(r'\b(?:also (?:called|known as|named|referred to as)|(?:is|was|were) (?:also )?(?:called|known as|named)|otherwise called|a\.k\.a\.?|same (?:place|island|city|town) as)\b', re.I)
DIST = re.compile(r'(\d+(?:[.,]\d+)?)\s*(?:km|kilomet\w*|mi\b|miles?)', re.I)
NAMESKIP = set('The A An And But In On At Of To For With From By As It He She They This That These Those His Her Their God Lord Jesus Christ Paul ESV KJV WEB ASV Bible Study Note Sources Data App Place'.split())
STARTERS = set('after before during while when then later finally first next event here there both each all some according based although because since once soon today'.split())
STOPW = set('the a an and or of to in on for with that this these those is are was were be been by as at from it its his her their they he she him them which who whom what when where how why not no but so then than also into about upon unto shall will would could should may might can said says say does did do has have had there here very more most such only one two'.split())

def norm(s):
    s = unicodedata.normalize('NFKD', s or ''); s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r'(?<=[a-z])-(?=[a-z])', '', s)                 # Beth-lehem = Bethlehem
    s = s.replace('’', "'").replace('‘', "'").replace('—', ' ').replace('–', ' ')
    return re.sub(r'\s+', ' ', re.sub(r"[^a-z0-9' ]", ' ', s)).strip()

def parse_cites(inner, store):
    """'Acts 13:52-14:3; 15:1' -> list of (label, [osis...]) ; raises ValueError on junk"""
    out, last_book, last_ch = [], None, None
    for part in re.split(r'\s*[;,]\s*', inner.strip()):
        if not part: continue
        part = part.replace('–', '-').replace('—', '-')
        m = re.fullmatch(r'(.+?)\s*-\s*((?:[1-3]\s?)?[A-Za-z][A-Za-z ]*?)\s+(\d{1,3}):(\d{1,3})', part)    # "Acts 13:52-Acts 14:3"
        if m:
            a = refs.parse(m.group(1)); b = refs.book_of(m.group(2))
            if not b or b != a[0]: raise ValueError('bad range')
            spec = (a[0], a[1], a[2], int(m.group(3)), int(m.group(4)))
        elif re.fullmatch(r'\d{1,3}:\d{1,3}(?:-\d{1,3}(?::\d{1,3})?)?', part) and last_book:
            spec = refs.parse('%s %s' % (last_book, part))
        elif re.fullmatch(r'\d{1,3}(?:-\d{1,3})?', part) and last_book and last_ch:
            spec = refs.parse('%s %d:%s' % (last_book, last_ch, part))
        else:
            spec = refs.parse(part)
        b, c1, v1, c2, v2 = spec
        if v1 is None: raise ValueError('chapter-only citation')
        ids = store.resolve(spec); last_book, last_ch = refs.label('%s.1.1' % b).rsplit(' ', 1)[0], c2
        if not ids: raise ValueError('no such verse')
        out.append((part, ids))
    if not out: raise ValueError('empty')
    return out

def looks_like_ref(inner): return bool(re.search(r'\d{1,3}:\d{1,3}', inner))

def split_sentences(line):
    return [s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z"“(\*])|(?<=\])\s+(?=[A-Z"“])', line) if s.strip()]

def stems(s): return {w[:5] for w in norm(s).split() if len(w) >= 4 and w not in STOPW}

def place_cites(facts):
    """geo fact lines -> {place label: '[Ref], [Ref]'} from 'PLACE X: ... Named in [Ref], [Ref].'"""
    out = {}
    for f in facts or []:
        m = re.match(r'PLACE (.+?): .*?Named in (.+?)\.?\s*(?:DISPUTED|$)', f)
        if m and '[' in m.group(2): out[m.group(1).strip()] = ', '.join(re.findall(r'\[[^\]]+\]', m.group(2))[:2])
        for j in re.finditer(r'([A-Z][\w\' -]+?) \[([^\]]+)\]', f if f.startswith('JOURNEY') else ''):
            out.setdefault(j.group(1).strip(), '[%s]' % j.group(2))
    return out

def fix_pseudo(s, pcites):
    """Rewrite [PLACE DATA]-style tags into verse citations (place facts) or plain attributions."""
    def rep(m):
        kind = m.group(1).upper()
        if kind in ('NOTE', 'ARTICLE'): return '(ESV Study Bible)'
        hits = [lab for lab in pcites if re.search(r'\b%s\b' % re.escape(lab), s, re.I)]
        if hits and kind in ('PLACE DATA', 'MAP DATA', 'PLACE', 'DATA', 'FACT'):
            return ' '.join(dict.fromkeys(pcites[h] for h in hits[:2])) + ' (app place data)'
        return '(app data)'
    return PSEUDO.sub(rep, s)

PAREN = re.compile(r'\((?:see |cf\.? )?((?:[1-3] ?)?[A-Z][a-z]+\.? \d{1,3}:\d{1,3}(?:\s?[–—-]\s?\d{1,3}(?::\d{1,3})?)?(?:\s?[;,]\s?(?:(?:[1-3] ?)?[A-Z][a-z]+\.? )?\d{1,3}(?::\d{1,3})?(?:[–—-]\d{1,3})?)*)\)')
def bracket_parens(text, store):
    """'(Romans 9:7-10)' -> '[Romans 9:7-10]' when it is a readable reference, so it is checked and clickable like any citation."""
    def rep(m):
        try: parse_cites(m.group(1), store); return '[%s]' % m.group(1)
        except Exception: return m.group(0)
    return PAREN.sub(rep, text)

OPP = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east'}
DIRX = re.compile(r'DISTANCE (.+?) to (.+?): .*?straight line, ([a-z]+(?:-[a-z]+)*)')
def flip(d): return '-'.join(OPP.get(x, x) for x in d.split('-'))
def spell_direction(f):
    """'DISTANCE A to B: ... straight line, north (...)' -> adds '(B lies north of A; A lies south of B)' so the model cannot invert it."""
    m = DIRX.match(f)
    if not m: return f
    a, b, d = m.group(1), m.group(2), m.group(3)
    return f.rstrip() + ' So %s lies %s of %s, and %s lies %s of %s.' % (b, d, a, a, flip(d), b)
def direction_errors(s, facts):
    """'A ... <dir> of B' that contradicts a DISTANCE fact -> reason"""
    for f in facts or []:
        m = DIRX.match(f)
        if not m: continue
        a, b, d = m.group(1), m.group(2), m.group(3)
        main = d.split('-')[0]
        for x, y, right in ((a, b, flip(main)), (b, a, main)):           # x lies <right> of y
            wrong = OPP.get(right)
            if wrong and re.search(r'\b%s\b[^;]*?\b%s(?:\w*)\b[^;]*?\b(?:of|from)\s+%s\b' % (re.escape(x), wrong, re.escape(y)), s, re.I):
                return 'says %s is %s of %s, but the app\'s place data puts it %s' % (x, wrong, y, right)
    return None

def default_lookup(store):
    """BE-23: verse texts (KJV, WEB and the private ESV when present) for verses the model cited but was not given."""
    def f(ids):
        out = {}
        try:
            for v in store.verses(ids, ['KJV', 'WEB']): out[v['osis']] = {'kind': 'verse', 'id': v['osis'], 'ref': v['ref'], **{k: (t or '').lstrip('\u00b6 ') for k, t in v['text'].items()}}
            if store.has_esv():
                for o, t in (store.esv_text(ids) or {}).items():
                    if o in out and t: out[o]['ESV'] = t
        except Exception: pass
        return out
    return f


# BE-47: small local models sometimes translate book names inside citations (e.g. [Deuteronomio 7:9]).
# Map those back to the English source labels so citations stay intact and can be checked.
_LOC_BOOKS = None
def _fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).lower().replace('.', '').strip()
def _loc_books():
    global _LOC_BOOKS
    if _LOC_BOOKS is not None: return _LOC_BOOKS
    import json
    from pathlib import Path
    from books import BY_OSIS
    m = {}
    loc = Path(__file__).resolve().parent / 'locale'
    for f in sorted(loc.glob('books.*.json')):
        try: d = json.loads(f.read_text(encoding='utf-8'))
        except Exception: continue
        for osis, name in (d.items() if isinstance(d, dict) else []):
            if osis in BY_OSIS and isinstance(name, str):
                eng = BY_OSIS[osis][2]
                k = _fold(name)
                if k: m.setdefault(k, eng)
    for extra, osis in (('salmo', 'Ps'), ('cantar de los cantares', 'Song'), ('genesis', 'Gen')):
        if osis in BY_OSIS: m.setdefault(extra, BY_OSIS[osis][2])
    _LOC_BOOKS = m
    return m
def restore_citation_books(text):
    """Rewrite localized book names inside [bracketed citations] to the English labels."""
    m = _loc_books()
    if not m or not text: return text
    names = sorted(m, key=len, reverse=True)
    def fix(mm):
        inner = mm.group(1)
        if not re.search(r'\d{1,3}:\d{1,3}', inner): return mm.group(0)
        folded = _fold(inner)
        for k in names:
            if folded.startswith(k) and (len(folded) == len(k) or not folded[len(k)].isalpha()):
                # replace the leading book name, keeping the chapter:verse part
                rest = re.sub(r'^\s*(?:[1-3]\s*)?[^\d]+', '', inner, count=1)
                num = re.match(r'^\s*([1-3])\s', inner)
                lead = ''
                return '[%s%s %s]' % (lead, m[k], rest.strip())
        return mm.group(0)
    return re.sub(r'\[([^\[\]]+)\]', fix, text)

def check(text, pack, store, facts=None, relevance=True, lookup=None, sim=None):
    text = restore_citation_books(text)
    if lookup is None: lookup = default_lookup(store)
    added = []
    verses = {i['id']: i for i in pack if i.get('kind', 'verse') == 'verse' and not i.get('note')}
    notes = [i for i in pack if i.get('kind') in ('note', 'article') or i.get('note')]
    vtext = {o: norm(' '.join(str(i.get(t) or '') for t in ('ESV', 'KJV', 'ASV', 'WEB'))) for o, i in verses.items()}
    ntext = [(n, norm(n.get('text'))) for n in notes]
    other = norm(' '.join(str(i.get('text') or '') for i in pack if i.get('kind') in ('fact', 'word')))
    facts = list(facts or []); pcites = {}
    for lab, cs in place_cites(facts).items():
        ok = []
        for c in re.findall(r'\[([^\]]+)\]', cs):
            try:
                if all(o in verses for _, ids in parse_cites(c, store) for o in ids): ok.append('[%s]' % c)
            except ValueError: pass
        if ok: pcites[lab] = ', '.join(ok)
    ftext = norm(' '.join(facts)); fraw = ' '.join(facts)
    units = [t for t in vtext.values()] + [t for _, t in ntext] + [norm(str(i.get('text') or '')) for i in pack if i.get('kind') in ('fact', 'word')] + [norm(f) for f in facts]
    def note_covers(n, ids):
        if n.get('kind') == 'article' or not ids: return True
        lo, hi = store._ord(n.get('start') or ''), store._ord(n.get('end') or '')
        if lo is None or hi is None: return True
        return any(lo <= (store._ord(o) or -1) <= hi for o in ids)
    out_lines, dropped, flagged, cited = [], [], [], []
    # BE-26b2: a commentary cited the way the pack labels it ("[COMMENTARY by John Gill on Romans 8:28]", "[Gill on Romans 8:28]") becomes the plain verse citation,
    # but only when that commentator's excerpt was actually given; the attribution stays in the sentence's own words.
    cm_names = {w.lower() for i in pack if i.get('kind') == 'commentary' for w in re.findall(r"[A-Za-z]{4,}", str(i.get('author') or ''))}
    def _cm(m):
        who = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", m.group(1))}
        return '[%s]' % m.group(2).strip() if who & cm_names else m.group(0)
    text = re.sub(r"\[(?:COMMENTARY\s+)?(?:by\s+)?((?:Matthew Henry|John Gill|Gill|Henry|Jamieson[^\]]{0,40}?|Fausset[^\]]{0,30}?|JFB)(?:'s)?(?:\s*\(Commentary\))?)\s*(?:on|,|:|-)\s*([^\]]+)\]", _cm, text)
    text = bracket_parens(text, store)
    merged = []
    for ln in text.split('\n'):
        if re.match(r'^\s*(?:[-*•]\s+)?(?:\*\*)?(?:Citations?|Source|Reference)s?:?(?:\*\*)?:?\s*(\[[^\]]+\][\s,;]*)+$', ln, re.I) and merged:
            k = len(merged) - 1
            while k >= 0 and not merged[k].strip(): k -= 1
            if k >= 0: merged[k] = merged[k].rstrip() + ' ' + ' '.join(BR.findall(ln) and ['[%s]' % x for x in BR.findall(ln)]); continue
        merged.append(ln)
    text = '\n'.join(merged)
    otherw = set(w for w in other.split() if len(w) >= 4)
    in_suggest = False
    for line in text.split('\n'):
        if not line.strip(): out_lines.append(line); continue
        if SUGGEST.search(line) and len(line) < 80: in_suggest = True; out_lines.append(line); continue
        if in_suggest:                                   # BE-23: references the model knows but was not given; shown as plain text, checked only to be real verses
            if re.match(r'^\s*(?:#|\*\*[^*]+\*\*\s*$)', line): in_suggest = False
            else:
                plain_l = BR.sub(lambda mm: mm.group(1), line); good = []
                for rf in PLAINREF.findall(plain_l):
                    try: parse_cites(rf, store); good.append(rf)
                    except Exception: pass
                if good: out_lines.append(plain_l)
                continue
        m = re.match(r'^(\s*(?:[-*•]\s+|\d+[.)]\s+|#+\s+)?)(.*)$', line); prefix, body = m.group(1), m.group(2)
        sents = split_sentences(body); kept = []
        line_has_cite = any(looks_like_ref(x) for x in BR.findall(body))
        sents = [fix_pseudo(x, pcites) for x in sents]
        line_has_cite = line_has_cite or any(looks_like_ref(x) for x in BR.findall(' '.join(sents)))
        for s in sents:
            reason, ids_here, parts_here = None, [], []
            note_src = False
            for inner in BR.findall(s):                     # BE-23: [ESV Study Bible note on Eph 2:8], [Easton: Grace] -> an attribution, checked as a note/reference-work claim
                if WORKS.search(inner): s = s.replace('[%s]' % inner, '(%s)' % inner, 1); note_src = True
            for inner in BR.findall(s):
                if not looks_like_ref(inner): continue
                clean_inner = re.sub(r'\s*\([^)]*\)', '', inner).strip()
                if clean_inner != inner: s = s.replace('[%s]' % inner, '[%s]' % clean_inner, 1); inner = clean_inner
                try: parts = parse_cites(inner, store)
                except ValueError: reason = 'citation [%s] could not be read' % inner; break
                for lab, ids in parts:
                    inn = [o for o in ids if o in verses]
                    ok = len(inn) == len(ids) or (len(ids) >= 3 and ids[0] in verses and ids[-1] in verses and len(inn) >= 0.6 * len(ids))
                    if not ok:                              # BE-23: look the verse up and recheck support instead of cutting automatically
                        miss = [o for o in ids if o not in verses]
                        got = lookup(miss) if lookup else {}
                        sw0 = stems(BR.sub(' ', s))
                        vw0 = set()
                        for o in miss: vw0 |= stems(' '.join(str((got.get(o) or {}).get(t) or '') for t in ('ESV', 'KJV', 'ASV', 'WEB')))
                        need = 1 if len(sw0) <= 5 else 2
                        quotes_ok = True
                        for qm in QUOTE.finditer(s):
                            qn = norm(qm.group(1))
                            if len(qn.split()) >= 3 and not any(qn in norm(' '.join(str(v.get(t) or '') for t in ('ESV', 'KJV', 'ASV', 'WEB'))) for v in list(got.values()) + [verses[o] for o in inn]): quotes_ok = False
                        if got and all(o in got for o in miss) and len(sw0 & vw0) >= need and quotes_ok:
                            for o in miss:
                                verses[o] = got[o]; vtext[o] = norm(' '.join(str(got[o].get(t) or '') for t in ('ESV', 'KJV', 'ASV', 'WEB'))); added.append(o)
                            flagged.append({'sentence': s.strip(), 'reason': 'verse added by check: %s was not in the Sources given to the model; it was looked up and its wording supports this sentence' % lab})
                            inn = list(ids)
                        else:
                            reason = 'cites %s, which is not in the Sources given to the model, and its text does not support the sentence' % lab; break
                    ids_here += inn; parts_here.append((inner, lab, inn))
                if reason: break
            if not reason:
                for qm in QUOTE.finditer(s):
                    qn = norm(qm.group(1))
                    if len(qn.split()) < 3: continue
                    pieces = [p.strip() for p in re.split(r'\s*(?:\.\.\.|…)\s*', qm.group(1)) if len(p.strip()) > 3]
                    pool = [vtext.get(o, '') for o in ids_here] if ids_here else list(vtext.values())
                    pool += [t for _, t in ntext] + [other]
                    if not all(any(norm(p) in t for t in pool) for p in pieces):
                        reason = 'quoted words "%s" were not found in the cited source' % qm.group(1)[:80]; break
            if not reason and DIST.search(s):
                for dm in DIST.finditer(s):
                    num = dm.group(1).replace(',', '')
                    if not facts or not re.search(r'(?<![\d.])%s(?![\d])' % re.escape(num), fraw):
                        reason = 'distance %s is not one the app computed (place data)' % dm.group(0); break
            if not reason and facts: reason = direction_errors(s, facts)
            if not reason and ALIAS.search(s):
                plain0 = re.sub(r'^\W*\*\*[^*]{1,60}\*\*:?\s*', '', BR.sub(' ', s)).strip()
                fw = re.match(r'^\W*(\w+)', plain0)
                if fw and (fw.group(1).lower() in STOPW or fw.group(1).lower() in STARTERS): plain0 = plain0[fw.end():]   # a capitalized sentence opener is not a name
                names = [n for n in re.findall(r"\b[A-Z][a-z'\-]+(?:\s[A-Z][a-z'\-]+)?", plain0) if n.split()[0] not in NAMESKIP]
                names = list(dict.fromkeys(norm(n) for n in names if norm(n)))
                if len(names) >= 2 and not any(all(re.search(r'\b%s\b' % re.escape(n), u) for n in names) for u in units):
                    reason = 'says %s are the same, but no source given links these names' % ' / '.join(names[:3])
            if relevance and not reason and len(parts_here) >= 1 and '(app place data)' not in s:
                sw = stems(BR.sub(' ', s)); rel = []; swb = bridged(sw)
                for inner, lab, inn in parts_here:
                    vw = set().union(*[set(w[:5] for w in vtext.get(o, '').split() if len(w) >= 4 and w not in STOPW) for o in inn]) if inn else set()
                    rel.append(bool(swb & bridged(vw)))     # shared words, or words in one concept group (BE-23b)
                if sim and not all(rel):                  # BE-23b: no shared words is not proof of no support: an embedding check rescues verses very close in meaning
                    try:
                        miss_ids = [o for (inner, lab, inn), ok in zip(parts_here, rel) if not ok for o in inn]
                        scores = sim(BR.sub(' ', s), miss_ids)
                        for j, ((inner, lab, inn), ok) in enumerate(zip(parts_here, rel)):
                            if ok or not inn: continue
                            best = max(scores.get(o, 0) for o in inn)
                            if best >= SIM_ABS:
                                rel[j] = True
                                flagged.append({'sentence': s.strip(), 'reason': 'citation %s kept by the meaning check: no shared words, but its meaning is close to the sentence (similarity %.2f)' % (lab, best)})
                    except Exception: pass
                if len(parts_here) >= 2 and any(rel) and not all(rel):
                    for (inner, lab, inn), ok in zip(parts_here, rel):
                        if ok: continue
                        dropped.append({'sentence': '[%s]' % (refs.label(inn[0]) + ('-' + refs.label(inn[-1]).split(' ')[-1] if len(inn) > 1 else '') if inn else lab),
                                        'reason': 'citation removed: it shares nothing with the sentence "%s"' % re.sub(r'\s+([.,;])', r'\1', BR.sub('', s)).strip()[:90]})
                        bad = set(inn); ids_here = [o for o in ids_here if o not in bad]
                        rest = [p for p in re.split(r'\s*;\s*', inner) if p.strip() and p.strip() != lab]
                        s = s.replace('[%s]' % inner, ('[%s]' % '; '.join(rest)) if rest and len(re.split(r'\s*;\s*', inner)) > 1 else '', 1)
                    s = re.sub(r'\s+([.,;])', r'\1', re.sub(r'\s{2,}', ' ', s)); s = re.sub(r'\b(in|at|see)\s+and\s+', r'\1 ', s)
                elif parts_here and not any(rel) and sw:
                    flagged.append({'sentence': s.strip(), 'reason': 'the cited verse may not support this sentence (no shared words)'})
            if not reason and NOTE_CLAIM.search(s):
                cand = [(n, t) for n, t in ntext if note_covers(n, ids_here)]
                words = {w for w in norm(BR.sub(' ', NOTE_CLAIM.sub(' ', s))).split() if len(w) >= 5 and w not in STOPW}
                best = max((len(words & set(t.split())) / max(1, len(words)) for _, t in cand), default=0)
                if WORKS.search(s) and not re.search(r'ESV Study Bible|ESVSB|study note|note (?:on|for)|\bnotes?\b', s, re.I): cand = []   # a dictionary attribution: checked below
                if not cand and re.search(r'ESV Study Bible|ESVSB|study note', s, re.I): reason = 'attributed to the ESV Study Bible, but no note on that passage was in Sources'
                elif cand and words and best < 0.3: reason = 'attributed to the ESV Study Bible, but the notes given do not say this'
                elif cand: note_src = True
            if not reason and WORKS.search(s) and not note_src:          # BE-23: a reference work shown in Sources (DATA lines) counts as the source
                wk = WORKS.search(s).group(0).split("'")[0].lower()
                if wk in other or any(wk in norm(str(i.get('why') or '') + ' ' + str(i.get('ref') or '')) for i in pack if i.get('kind') == 'fact'): note_src = True
            if reason: dropped.append({'sentence': s.strip(), 'reason': reason}); continue
            cited += [o for o in ids_here if o not in cited]
            plain = BR.sub('', s).strip()
            pw = [w for w in norm(plain).split() if len(w) >= 4 and w not in STOPW]
            from_data = bool(pw) and sum(w in otherw for w in pw) >= 0.6 * len(pw)      # restates a WORD/DATA line (lexicon, extracted facts)
            if not ids_here and not line_has_cite and not from_data and not note_src and not META.match(plain) and not plain.endswith(':') and len(plain.split()) >= 8 and \
               (re.search(r'\d', plain) or re.search(r'\b(?:says?|said|writes?|wrote|records?|tells?|calls?|names?|commands?|promises?|declares?)\b', plain, re.I) or re.search(r'(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}', plain[1:])):
                flagged.append({'sentence': s.strip(), 'reason': 'factual statement without a citation'})
            kept.append(s.strip())
        if kept: out_lines.append(prefix + ' '.join(kept))
        elif not sents: out_lines.append(line)
    txt = re.sub(r'\n{3,}', '\n\n', '\n'.join(out_lines)).strip()
    return {'text': txt, 'dropped': dropped, 'flagged': flagged, 'cited': cited, 'added': added}

ECHO = [re.compile(p) for p in (r'(?im)^\s*(?:NOTE|ARTICLE|DATA|WORD)\s*(?:\[[^\]]*\])?\s*\((?:ESV Study Bible|ontology|Strong)[^\n]*$',
                                r'\s*NOTE \(ESV Study Bible[^\n]*', r'(?i)\s*(?:The reader currently has this open|Open in the reader|Prefer these verses)[^.\n]*\.',
                                r'(?im)^\s*(?:Sources?|Answer mode)\s*:.*$', r'(?im)^\s*(?:a )?one[- ]sentence (?:direct )?answer\s*:\s*')]
def strip_echo(text):
    text = re.sub(r'(?s)<think>.*?</think>', '', text)
    for r in ECHO: text = r.sub('', text)
    return text.strip()
