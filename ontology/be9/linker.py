"""BE-9: link new encyclopedia/dictionary entries to ontology entities, following the rules of ontology/ref_build.py (copied, not imported:
ref_build rebuilds reference.sqlite when imported). Every link carries method, confidence and evidence.
Title parsing: Tyndale "(Person)"/"(Place)"/"(Tribe)" qualifiers set the type; CE Catholic forms ("King David", "St. Paul", "Epistle to the Romans");
trailing "(2)" numbers are dropped for base-name matching. Source-specific "avoid" words in a title (e.g. CE "(in Liturgy)") block linking."""
import re, json, sqlite3, collections
from pathlib import Path
from namelib import norm, full
ROOT = Path(__file__).resolve().parents[2]
TYPES = ('Person', 'Place', 'Group', 'Theme', 'Event', 'Covenant', 'Prophecy', 'Book')
PERSON = re.compile(r'\b(son of|daughter of|father of|mother of|brother of|wife of|husband of|the son|a son|the daughter|his wife|his son|was born|he was|she was|prophet|priest|king of|apostle|a man|a woman|grandson|descendant|disciple|governor|levite|a levite|minor prophets?|the prophet)\b', re.I)
PLACE = re.compile(r'\b(city|town|village|mountain|mount\b|river|valley|region|district|country|plain|island|sea of|lake|wilderness|desert|a place|situated|miles (north|south|east|west)|province|brook|well of|spring|port|harbour|haven|hill|ridge|fortress|gate of|stronghold)\b', re.I)
BOOK_LEAD = re.compile(r'\b(book|epistle|gospel|prophecy|pentateuch|psalter|apocalypse|letter to|written by)\b', re.I)
TYPE_Q = {'person': 'Person', 'persons': 'Person', 'place': 'Place', 'tribe': 'Group'}
AVOID_Q = re.compile(r'\b(in liturgy|in canon law|in christian art|supplement|biblical commission|in caricature|in the greek church|see of|diocese)\b', re.I)
CE_FORMS = {'King David': 'David', 'St. Paul': 'Paul', 'St. Peter': 'Peter', 'St. John the Apostle': 'John the Apostle', 'St. John the Evangelist': 'John the Apostle',
            'St. James the Greater': 'James', 'St. Mary Magdalen': 'Mary Magdalene', 'Bl. Virgin Mary': 'Mary (Mother of Jesus)'}
def guess_type(text, n=350):
    t = text[:n]; p, q = len(PERSON.findall(t)), len(PLACE.findall(t))
    return 'Person' if p > q else 'Place' if q > p else None

class Linker:
    def __init__(self):
        onto = sqlite3.connect(f'file:{ROOT}/data/ontology.sqlite?mode=ro', uri=True)
        self.cnt = collections.Counter()
        for s, n in onto.execute("select src,count(*) n from edge where rel in ('occurs_in','described_in') group by 1"): self.cnt[s] = n
        self.objs = {r[0]: (r[1], r[2]) for r in onto.execute("select id,type,label from object where type in %s" % (TYPES,))}
        aliases = collections.defaultdict(set)
        for oid, name in onto.execute("select object_id,name from alias"):
            if oid in self.objs: aliases[oid].add(name)
        self.k_base = collections.defaultdict(list); self.k_full = collections.defaultdict(list); self.via_alias = set()
        self._labelcount = collections.Counter((t, l.lower()) for i, (t, l) in self.objs.items())
        for i, (t, l) in self.objs.items():
            if '(' in l or self._labelcount[(t, l.lower())] == 1: self.k_full[full(l)].append(i)   # same rule as ref_build
            self.k_base[norm(re.sub(r'\s+\d+$', '', l))].append(i)
            for a in aliases[i]:
                if norm(a) != norm(l) and i not in self.k_base[norm(a)]:
                    self.k_base[norm(a)].append(i); self.via_alias.add((norm(a), i))
        cur = json.load(open(ROOT / 'ontology' / 'ref' / 'curated_entry_links.json'))
        self.rej = set()
        for src, key, oid in cur['reject']: self.rej.add((src, key.lower() if src == '*' else key, oid))
        self.curated = collections.defaultdict(list)
        cf = Path(__file__).resolve().parent / 'curated_be9.json'
        if cf.exists():
            c2 = json.load(open(cf))
            for src, key, oid, why in c2.get('links', []): self.curated[(src, key)].append((oid, why))
            for src, key, oid in c2.get('reject', []): self.rej.add((src, key.lower() if src == '*' else key, oid))

    def split_title(self, title, sid):
        q = None
        t = title.strip()
        if sid == 'cathen' and t in CE_FORMS: t = CE_FORMS[t]
        m = re.search(r'\s*\(([^)]*)\)\s*$', t)
        if m:
            ql = m.group(1).strip().rstrip('*').lower()
            if ql in TYPE_Q: q = TYPE_Q[ql]; t = t[:m.start()].strip()
            elif ql.isdigit(): t = t[:m.start()].strip()
        return t, q

    def link(self, sid, e):
        """-> list of (object_id, method, confidence, evidence)"""
        out = []
        for oid, why in self.curated.get((sid, e['key']), []):
            if oid in self.objs: out.append((oid, 'grok_match', 0.9, why or 'Checked by hand'))
        if out: return out
        title = e['title']
        if AVOID_Q.search(title): return []
        t, q = self.split_title(title, sid)
        tk = norm(t); fk = full(t)
        g = q or guess_type(e['text'])
        redirect = bool(re.match(r'^\s*(→\s*)?(see|same as|=)\b', e['text'][:30], re.I) or e['text'].lstrip().startswith(('=', '→ See', '→ see')))
        if redirect: return []
        objs = self.objs
        ex = [i for i in self.k_full.get(fk, []) if not (g and objs[i][0] in ('Person', 'Place') and objs[i][0] != g)]
        # BE-9: a title marked "(Person)" or "(Place)" (Tyndale) never links to a Book of the same name
        # (e.g. Tyndale "Joshua (Person)" -> book:Josh). Entries about people whose title is not marked are handled after
        # linking by book_person_fix() below (drop the Book link, add the Person if unambiguous).
        if q in ('Person', 'Place'):
            ex = [i for i in ex if objs[i][0] != 'Book']
        if ex:
            cand = [(i, 'name_match', 0.9 if len(ex) == 1 else 0.7, 'entry title equals the full ontology label "%s"' % objs[i][1] + (' (title marks it as a %s)' % q.lower() if q else '')) for i in ex]
        else:
            bs = self.k_base.get(tk, []); cand = []
            if bs:
                same = [i for i in bs if objs[i][0] == g] if g else bs
                pick = same or ([] if g else bs)
                conf, how = 0.8, 'entry title equals the name' + (' (title marks it as a %s)' % q.lower() if q else (' (type cue: %s)' % g if g else ''))
                types = collections.defaultdict(list)
                for i in pick: types[objs[i][0]].append(i)
                for ty, lst in types.items():
                    lst = [i for i in lst if (tk, i) not in self.via_alias or re.search(r'\b' + re.escape(re.sub(r'\s*\([^)]*\)|\s+\d+$', '', objs[i][1]).strip()) + r'\b', e['text'], re.I)]
                    if not lst: continue
                    c2, h2 = conf, how
                    if all((tk, i) in self.via_alias for i in lst): c2, h2 = min(conf, 0.6), how + '; matched an alternate name of the entity, so the entry may be about someone else'
                    if len(lst) == 1:
                        qual = re.search(r'\(|\s\d+$', objs[lst[0]][1])
                        cand.append((lst[0], 'name_match', c2 if ty not in ('Person', 'Place') or not qual else min(c2, 0.6), h2 + ('; the ontology label has a qualifier, so this may be one of several namesakes' if qual else '')))
                    else:
                        srt = sorted(lst, key=lambda i: -self.cnt[i])
                        if cnt_ok(self.cnt, srt[0], srt[1]): cand.append((srt[0], 'name_match', 0.55, h2 + '; several namesakes: linked to the most-mentioned one (%d vs %d verses)' % (self.cnt[srt[0]], self.cnt[srt[1]])))
        tb = re.sub(r'\s*\(\d+\)$', '', re.sub(r'[;.]\s*$', '', t.strip())).lower()
        return [c for c in cand if (sid, e['key'], c[0]) not in self.rej and ('*', tb, c[0]) not in self.rej]

def cnt_ok(cnt, a, b): return cnt[a] >= 5 * max(cnt[b], 1) and cnt[a] >= 20

BOOK_ABOUT = re.compile(r'\b(?:the|a|an|first|second|third|fourth|fifth)\s+(?:\w+\s+){0,2}(?:book|epistle|gospel)\b|\bepistle to\b|\bbook of\b|\b(?:book|epistle|gospel)\s+(?:of|to|which|that)\b', re.I)

def book_person_fix(lk, sid, e, links):
    """BE-9 post-pass. If an entry is linked to a Book and the entry's lead is about a person of the same name (person cue in the
    lead, and the lead does not say the entry is about the book), drop the Book link. Then add the Person of that name:
      - if exactly one Person has that label, or
      - if several do and one is clearly the most mentioned (cnt_ok: >= 5x the next and >= 20 verses),
    at confidence 0.6 (0.55 for several namesakes). Entries that list several numbered people under one headword get 0.55 too.
    If no Person can be chosen, the entry is left without a link rather than linked to the book. Hand-checked rejects in
    curated_be9.json are applied at the end. Returns new links."""
    objs = lk.objs
    books = [l for l in links if objs[l[0]][0] == 'Book']
    out = list(links)
    if books:
        lead = e['text'][:300]
        if PERSON.search(lead) and not BOOK_ABOUT.search(lead):
            out = [l for l in links if objs[l[0]][0] != 'Book']
            multi = bool(re.search(r'(?:^|\s)(?:1|2)\.\s', lead[:80]))
            for b in books:
                name = objs[b[0]][1]
                ppl = [i for i, (t, l) in objs.items() if t == 'Person' and l.lower() == name.lower()]
                pick = None; cf = 0.6; ev = ''
                if len(ppl) == 1:
                    pick = ppl[0]; ev = 'entry is about a person named "%s" (person cue in the lead), not the book of that name' % name
                elif len(ppl) > 1:
                    srt = sorted(ppl, key=lambda i: -lk.cnt[i])
                    if cnt_ok(lk.cnt, srt[0], srt[1]):
                        pick = srt[0]; cf = 0.55
                        ev = 'entry is about a person named "%s", not the book; several people have this name: linked to the most-mentioned one (%d vs %d verses)' % (name, lk.cnt[srt[0]], lk.cnt[srt[1]])
                if pick and pick not in [l[0] for l in out]:
                    if multi: cf = min(cf, 0.55); ev += '; the entry lists several people with this name'
                    out.append((pick, 'name_match', cf, ev))
    t = e['title']
    tb = re.sub(r'\s*\(\d+\)$', '', re.sub(r'[;.]\s*$', '', t.strip())).lower()
    return [c for c in out if (sid, e['key'], c[0]) not in lk.rej and ('*', tb, c[0]) not in lk.rej]
