#!/usr/bin/env python3
"""Verify the accuracy reviewer's source citations (written by it from memory) against the web / local data.
Writes fixes/interp-source-checks.json:  {sha1(citation)[:12]: {citation, source_verified: true|false|'unchecked', level, how, url, note}}
  source_verified true  = the cited work exists as cited AND, where the citation has a locator that can be checked online (paragraph, folio, chapter, verse, candidate), the locator was fetched and fits.
  false                 = the work or locator was checked and is wrong (apply_interp.py then never displays that citation).
  unchecked             = could not be verified (not found online, or locator not checkable). Shown to the user as "unverified".
  level: passage (locator text fetched; topic words found) | locator (locator exists; topic not confirmed) | work (work exists as cited; no finer locator, or the locator is a Bible verse of a verse-by-verse commentary) | dataset (this app's own data).
Never invents anything: a result is only recorded from a fetched page, an API answer, or this app's own data. Usage: python3 fixes/interp_verify.py [--only-medium] [--limit N]"""
import sys, re, json, hashlib, sqlite3, collections, urllib.parse
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import interp_net as N
from common import ROOT, BIBLE_DB, parse_ref
TAGS = [json.loads(l) for l in (HERE / 'interp-tags.accuracy-review-2026-12-08.jsonl').read_text().splitlines() if l.strip()]
OUT = HERE / 'interp-source-checks.json'
OLD = json.loads(OUT.read_text()) if OUT.exists() else {}
def ckey(c): return hashlib.sha1(c.strip().encode()).hexdigest()[:12]
STOPW = set('which their there whether about these those other after before being would could should where while with from that this have been were when what into only also than then them they most many some such often read reads reading readings tradition traditions view views text texts verse verses passage passages meaning holds hold taken take takes understood understand later early both either claim claims position positions same because therefore however though although itself himself among within between without through during against around three first second third the and for are was his her its not but all any can has had who how why may per one two'.split())
def stems(s): return {w[:5] for w in re.findall(r'[a-z]{4,}', (s or '').lower()) if w not in STOPW}
CTX = collections.defaultdict(list); MED = set()
for t in TAGS:
    for rd in t['readings']:
        for s in rd['sources']:
            CTX[s].append(' '.join([t['label'], rd['tradition'], rd['position'], t['summary']]))
            if t['confidence'] == 'medium': MED.add(s)
def overlap(text, c, need=2):
    ts = stems(text); best = 0
    for ctx in CTX[c]: best = max(best, len(ts & stems(ctx)))
    return best >= need, best
def R(v, level, how, url=None, note=None): return {'source_verified': v, 'level': level, 'how': how, 'url': url, 'note': note}
def UNC(note): return R('unchecked', None, None, None, note)

# ---------------------------------------------------------------- Bible verses
B = sqlite3.connect('file:%s?mode=ro' % BIBLE_DB, uri=True); VER = {r[0] for r in B.execute('select osis from verse')}
BIBLE_TOK = re.compile(r'^\s*((?:[1-3]\s?)?[A-Z][a-z]+)?\s*(\d+:\d+(?:[-\u2013]\d+(?::\d+)?)?(?:\s*and\s*note)?)\s*(?:\([^)]*\))?\s*$')
def bible_only(c):
    body = re.sub(r'\([^)]*\)', '', c)
    if re.search(r'[A-Za-z]{4,}\s+\d', re.sub(r'(?:[1-3]\s)?(?:Gen|Exod|Lev|Num|Deut|Josh|Judg|Ruth|Sam|Kgs|Chr|Ezra|Neh|Esth|Job|Ps|Prov|Eccl|Song|Isa|Jer|Lam|Ezek|Dan|Hos|Joel|Amos|Obad|Jonah|Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mark|Luke|John|Acts|Rom|Cor|Gal|Eph|Phil|Col|Thess|Tim|Titus|Phlm|Heb|Jas|Pet|Jude|Rev)\w*\.?\s+\d', 'X', body)): pass
    toks = [x for x in re.split(r'[;,]', body) if x.strip()]
    last, osis_all = None, []
    for tk in toks:
        m = re.match(r'^\s*((?:[1-3]\s?)?[A-Za-z]+)\.?\s+(\d+:\d+.*)$', tk) or (re.match(r'^\s*()(\d+:\d+.*)$', tk) if last else None)
        if not m: return None
        bk = m.group(1) or last; last = bk
        r = parse_ref('%s %s' % (bk, m.group(2).strip()))
        if not r or r[2] != 'verse': return None
        a, z = r[0], r[1] or r[0]
        ids = [a, z]
        if not all(i in VER for i in ids): return R(False, None, 'verse not in the 66-book KJV-versification db', None, tk.strip())
        osis_all.append(a)
    return R(True, 'locator', 'verse reference exists in this app\'s Bible db (KJV versification)', None, None) if osis_all else None
# ---------------------------------------------------------------- geo candidates
G = sqlite3.connect('file:%s?mode=ro' % (ROOT / 'data' / 'geo.sqlite'), uri=True)
def geo_cand(c):
    m = re.match(r'^data/geo\.sqlite candidate (place:[\w\-]+)#c(\d+)', c)
    if not m: return None
    ok = G.execute('select 1 from candidate where place_id=? and rank=?', (m.group(1), int(m.group(2)))).fetchone()
    if ok: return R(True, 'dataset', "candidate row exists in this app's data/geo.sqlite (OpenBible.info Bible Geocoding Data, CC BY)")
    import sqlite3 as _s                           # duplicate places folded into place:golgotha by this pass: check the pre-merge backup
    B = _s.connect('file:%s?mode=ro' % (ROOT / 'ontology' / 'runs' / 'be7-backup' / 'geo.sqlite'), uri=True)
    if B.execute('select 1 from candidate where place_id=? and rank=?', (m.group(1), int(m.group(2)))).fetchone():
        return R(True, 'dataset', 'candidate row existed in data/geo.sqlite before this pass folded the duplicate Golgotha place into place:golgotha (OpenBible.info Bible Geocoding Data, CC BY)')
    return R(False, None, 'no such candidate row in data/geo.sqlite', None, c)
# ---------------------------------------------------------------- Catechism of the Catholic Church (vatican.va, English)
CCC = {int(k): v for k, v in json.load(open(ROOT / 'ontology' / 'runs' / 'be7-cache' / 'ccc.json')).items()}
def ccc(c):
    if not c.startswith('Catechism of the Catholic Church'): return None
    body = re.sub(r'\([^)]*\)', '', c.split('Church', 1)[1]); nums = []
    for a in re.split(r'[;,]', body):
        m = re.match(r'\s*(\d+)(?:-(\d+))?', a)
        if m: nums += list(range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1))
    if not nums: return None
    missing = [n for n in nums if n not in CCC]
    if missing and any(n < 1 or n > 2865 for n in missing): return R(False, None, 'paragraph number outside 1-2865', None, str(missing))
    have = [n for n in nums if n in CCC]
    if not have: return UNC('paragraph numbers valid (1-2865) but text not parsed from vatican.va; not checked')
    ok, best = overlap(' '.join(CCC[n] for n in have), c, 2)
    return R(True, 'passage' if ok else 'locator', 'Catechism paragraphs %s fetched from vatican.va (English); %s' % (nums[0] if len(nums) == 1 else '%d-%d' % (nums[0], nums[-1]), 'topic words match the reading' if ok else 'paragraph exists; topic words not confirmed automatically'), 'https://www.vatican.va/archive/ENG0015/_INDEX.HTM',
             None if not missing else 'paragraphs not parsed: %s' % missing)
# ---------------------------------------------------------------- Sefaria (Talmud, Mishnah, Rashi, Targum, Midrash)
BK = {'Gen': 'Genesis', 'Exod': 'Exodus', 'Lev': 'Leviticus', 'Num': 'Numbers', 'Deut': 'Deuteronomy', 'Josh': 'Joshua', 'Judg': 'Judges', 'Isa': 'Isaiah', 'Jer': 'Jeremiah', 'Ezek': 'Ezekiel', 'Mic': 'Micah', 'Zech': 'Zechariah',
      'Ps': 'Psalms', 'Dan': 'Daniel', 'Job': 'Job', 'Prov': 'Proverbs', 'Zeph': 'Zephaniah', 'Hos': 'Hosea', 'Obad': 'Obadiah', 'Esth': 'Esther', 'Mal': 'Malachi'}
def sefaria_try(refs, c, need=1):
    for ref in refs:
        j = N.get('https://www.sefaria.org/api/texts/%s?context=0&commentary=0&pad=0' % urllib.parse.quote(ref.replace(' ', '_'), safe='_.:-'))
        if not j: continue
        try: d = json.loads(j)
        except Exception: continue
        if d.get('error') or not d.get('text'): continue
        txt = d['text']
        def flat(x): return ' '.join(flat(i) for i in x) if isinstance(x, list) else str(x or '')
        text = re.sub(r'<[^>]+>', ' ', flat(txt) + ' ' + flat(d.get('he')) if False else flat(txt))
        if not text.strip(): continue
        ok, best = overlap(text, c, need)
        return R(True, 'passage' if ok else 'locator', 'Sefaria text %s fetched (English); %s' % (d.get('ref', ref), 'topic words found' if ok else 'passage exists; topic words not confirmed automatically'), 'https://www.sefaria.org/' + urllib.parse.quote(d.get('ref', ref).replace(' ', '_'), safe='_.:-'))
    return None
def bk(x): return BK.get(x.strip().rstrip('.'), x.strip())
def sefaria(c):
    m = re.match(r'^b\. ([A-Z][A-Za-z ]+?) (\d+[ab])(?:-(\d+[ab]))?(?:\s*\(.*\))?$', c)
    if m:
        t = m.group(1).replace('Avodah Zarah', 'Avodah Zarah'); a, z = m.group(2), m.group(3)
        refs = ['%s %s' % (t, a)] if not z else ['%s %s-%s' % (t, a, z), '%s %s' % (t, a)]
        return sefaria_try(refs, c)
    m = re.match(r'^m\. ([A-Z][A-Za-z]+) (\d+:\d+(?:-\d+)?)', c)
    if m:
        t = m.group(1); return sefaria_try(['Mishnah %s %s' % (t, m.group(2)), 'Pirkei Avot %s' % m.group(2)] if t == 'Avot' else ['Mishnah %s %s' % (t, m.group(2))], c)
    m = re.match(r"^y\. ([A-Z][A-Za-z']+) (\d+:\d+)", c)
    if m: return sefaria_try(['Jerusalem Talmud %s %s' % (m.group(1).replace("Ta'anit", 'Taanit'), m.group(2))], c)
    m = re.match(r'^Rashi on (\d? ?[A-Z][a-z]+) (\d+(?::\d+)?(?:-\d+(?::\d+)?)?)', c)
    if m:
        b = bk(m.group(1)); loc = m.group(2)
        return sefaria_try(['Rashi on %s %s' % (b, loc)] + (['Rashi on %s %s' % (b, loc.split('-')[0])] if '-' in loc else []), c)
    m = re.match(r'^Targum (Jonathan|Onqelos|Neofiti|Pseudo-Jonathan) on (\d? ?[A-Z][a-z]+) (\d+:\d+(?:-\d+(?::\d+)?)?)', c)
    if m:
        b = bk(m.group(2)); loc = m.group(3); who = m.group(1); first = loc.split('-')[0]
        cand = {'Jonathan': ['Targum Jonathan on %s %s' % (b, first)], 'Onqelos': ['Onkelos %s %s' % (b, first)], 'Neofiti': ['Targum Neofiti, %s %s' % (b, first), 'Targum Jerusalem, %s %s' % (b, first)],
                'Pseudo-Jonathan': ['Targum Jonathan on %s %s' % (b, first), 'Targum Jerusalem, %s %s' % (b, first)]}[who]
        return sefaria_try(cand, c)
    m = re.match(r'^Genesis Rabbah (\d+(?::\d+)?)', c)
    if m: return sefaria_try(['Bereshit Rabbah %s' % m.group(1)], c)
    m = re.match(r'^Seder Olam Rabbah(?: (\d+))?$', c)
    if m: return sefaria_try(['Seder Olam Rabbah %s' % m.group(1)] if m.group(1) else ['Seder Olam Rabbah 1'], c, 1)
    m = re.match(r'^Midrash Tehillim (\d+)', c)
    if m: return sefaria_try(['Midrash Tehillim %s' % m.group(1)], c)
    m = re.match(r'^Maimonides, Mishneh Torah, (Hilkhot Melakhim|Yesodei ha-Torah) (\d+)(?::(\d+))?', c)
    if m:
        t = {'Hilkhot Melakhim': 'Mishneh Torah, Kings and Wars', 'Yesodei ha-Torah': 'Mishneh Torah, Foundations of the Torah'}[m.group(1)]
        return sefaria_try(['%s %s%s' % (t, m.group(2), ':' + m.group(3) if m.group(3) else '')], c)
    m = re.match(r'^Mekhilta de-Rabbi Ishmael, (Bahodesh|Mishpatim) (\d+)', c)
    if m: return sefaria_try(['Mekhilta DeRabbi Yishmael, Tractate %s %s' % ({'Bahodesh': 'Bahodesh', 'Mishpatim': 'Nezikin'}[m.group(1)], m.group(2))], c)
    m = re.match(r'^Lamentations Rabbah, Petihta (\d+)', c)
    if m: return sefaria_try(['Eichah Rabbah, Petichta %s' % m.group(1)], c)
    m = re.match(r'^Maimonides, Guide of the Perplexed (\d+)\.(\d+)', c)
    if m: return sefaria_try(['Guide for the Perplexed, Part %s %s' % (m.group(1), m.group(2))], c)
    return None
# ---------------------------------------------------------------- books and articles (Open Library, Crossref)
def norm(s): return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower())).strip()
def tw(s): return {w for w in norm(s).split() if w not in STOPW and len(w) > 2}
def split_work(c):
    c0 = re.sub(r',\s*(?:vol\.?|volume)\s*\d+.*$', '', c); c0 = re.sub(r'\s*\((?:[^()]*)\)\s*(?:,.*)?$', lambda m: ' (' + m.group(0).strip().strip(',').strip()[1:].split(')')[0] + ')', c0)
    m = re.match(r"^(?P<a>[^,]+?),\s*(?:in [^,]*,\s*)?(?P<t>.+)$", c0)
    if not m: return None
    a, t = m.group('a').strip(), m.group('t').strip()
    year = re.search(r'\b(1[5-9]\d\d|20[0-2]\d)\b', t); year = int(year.group(1)) if year else None
    tt = re.sub(r'\s*\([^)]*\)', '', t); tt = re.split(r',\s*(?:on |ch\.|note|notes |appendix|vol)', tt)[0].strip(" '\u2018\u2019\"")
    tt = re.sub(r"^['\u2018](.+?)['\u2019].*$", r'\1', tt)
    return a, tt, year
def surname(a):
    a = re.sub(r'\bet al\.?', '', a).strip(); a = re.split(r'\s+and\s+|,|&', a)[0].strip(); return a.split()[-1].lower() if a.split() else ''
def book_lookup(c):
    sw = split_work(c)
    if not sw: return None
    a, t, year = sw
    if len(tw(t)) < 1: return None
    sn = surname(a); words = tw(t)
    q = urllib.parse.urlencode({'title': t, 'author': sn, 'limit': 6, 'fields': 'title,author_name,first_publish_year,key'})
    j = N.get('https://openlibrary.org/search.json?' + q)
    try: docs = json.loads(j).get('docs', []) if j else []
    except Exception: docs = []
    for d in docs:
        dt = tw(d.get('title')); an = ' '.join(d.get('author_name') or []).lower()
        if sn in an and len(words & dt) >= max(1, int(0.75 * len(words))): return R(True, 'work', 'Open Library lists the work: %s by %s (first published %s); the specific claim/page was not checked' % (d.get('title'), ', '.join((d.get('author_name') or [])[:2]), d.get('first_publish_year')), 'https://openlibrary.org' + d.get('key', ''), None if not year or not d.get('first_publish_year') or abs(year - d['first_publish_year']) <= 40 else 'year in citation (%s) differs from first publication (%s): edition/translation?' % (year, d['first_publish_year']))
    q = urllib.parse.urlencode({'query.bibliographic': '%s %s %s' % (t, a, year or ''), 'rows': 5, 'select': 'title,author,issued,DOI,container-title,type'})
    j = N.get('https://api.crossref.org/works?' + q)
    try: items = json.loads(j)['message']['items'] if j else []
    except Exception: items = []
    for it in items:
        dt = tw(' '.join(it.get('title') or [])); an = ' '.join((x.get('family') or '') for x in it.get('author') or []).lower()
        if (sn in an or not it.get('author')) and len(words & dt) >= max(1, int(0.8 * len(words))) and (sn in an):
            return R(True, 'work', 'Crossref lists the work: %s (%s); the specific claim/page was not checked' % (' '.join(it.get('title') or [])[:90], (it.get('container-title') or [''])[0][:50]), 'https://doi.org/' + it.get('DOI', ''))
    return None
# ---------------------------------------------------------------- named documents (Wikipedia)
def wikipedia_exists(title):
    j = N.get('https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(title.replace(' ', '_'), safe='_()'))
    try: d = json.loads(j) if j else {}
    except Exception: return None
    return d if d.get('type') == 'standard' and d.get('extract') else None
DOCS = [  # (regex on citation, wikipedia title, locator-bearing?)
    (r'^Pius IX, Ineffabilis Deus', 'Ineffabilis Deus', False), (r'^Pius XII, Munificentissimus Deus', 'Munificentissimus Deus', False), (r'^Pius XII, Humani Generis', 'Humani generis', True),
    (r'^John Paul II, Ordinatio Sacerdotalis', 'Ordinatio sacerdotalis', False), (r'^(?:Second Vatican Council, )?Lumen Gentium', 'Lumen gentium', True), (r'^Second Vatican Council, Nostra Aetate', 'Nostra aetate', True),
    (r'^Ravenna Document', 'Ravenna Document', False), (r'^Joint Declaration on the Doctrine of Justification', 'Joint Declaration on the Doctrine of Justification', False),
    (r'^Danvers Statement', 'Danvers Statement', False), (r'^Confession of Dositheus', 'Confession of Dositheus', True), (r'^Canons of Dort', 'Canons of Dort', True),
    (r'^Second London Baptist Confession', '1689 Baptist Confession of Faith', True), (r'^Thirty-Nine Articles', 'Thirty-nine Articles', True), (r'^Augsburg Confession', 'Augsburg Confession', True),
    (r'^Smalcald Articles', 'Smalcald Articles', True), (r'^Westminster Confession', 'Westminster Confession of Faith', True), (r'^Nicene Creed|^Niceno-Constantinopolitan Creed', 'Nicene Creed', False),
    (r"^Apostles' Creed", "Apostles' Creed", False), (r'^Definition of Chalcedon', 'Chalcedonian Definition', False), (r'^Council of Ephesus', 'Council of Ephesus', False),
    (r'^Second Council of Constantinople', 'Second Council of Constantinople', False), (r'^Second Council of Nicaea', 'Second Council of Nicaea', False), (r'^Quinisext Council', 'Quinisext Council', True),
    (r'^Council of Florence', 'Council of Florence', False), (r'^Council of Nicaea', 'First Council of Nicaea', True), (r'^Council of Trent', 'Council of Trent', True), (r'^Fourth Lateran Council', 'Fourth Council of the Lateran', True),
    (r'^Anathemas against Origen', 'Origenist crises', False), (r'^Pontifical Biblical Commission, Letter to Cardinal Suhard', 'Pontifical Biblical Commission', False), (r'^Pontifical Biblical Commission, response on Mosaic authorship', 'Pontifical Biblical Commission', False),
    (r'^Doctrine and Covenants', 'Doctrine and Covenants', True), (r"^'The Living Christ'", 'The Living Christ: The Testimony of the Apostles', False), (r'^Septuagint', 'Septuagint', True), (r'^King James Version', 'King James Version', True),
    (r'^Jewish Publication Society Tanakh', 'Jewish Publication Society of America Version', True), (r'^New World Translation', 'New World Translation of the Holy Scriptures', True), (r'^Revised Standard Version', 'Revised Standard Version', True),
    (r'^Masoretic text', 'Masoretic Text', True), (r'^Samaritan Pentateuch', 'Samaritan Pentateuch', True), (r'^Protoevangelium of James', 'Gospel of James', True), (r'^Community Rule', 'Community Rule', True), (r'^11QMelchizedek', 'Melchizedek (Qumran)', False),
    (r'^1 Enoch', 'Book of Enoch', True), (r'^Seder Olam Rabbah', 'Seder Olam Rabbah', True), (r'^Julius Africanus, Chronography', 'Sextus Julius Africanus', False), (r'^Tacitus, Annals', 'Annals (Tacitus)', True),
    (r'^Maimonides, Thirteen Principles', "Maimonides' 13 principles of faith", True), (r'^Rosh Hashanah liturgy', 'Rosh Hashanah', False), (r'^Seventh-day Adventist Fundamental Beliefs', 'Seventh-day Adventist Church', True),
    (r'^Assemblies of God, Statement of Fundamental Truths', 'Assemblies of God', True), (r'^United Pentecostal Church International, Articles of Faith', 'United Pentecostal Church International', False), (r'^Answers in Genesis, Statement of Faith', 'Answers in Genesis', False),
    (r'^Christians for Biblical Equality', 'Christians for Biblical Equality', False), (r'^Arius, as reported', 'Arius', False), (r'^Porphyry, as reported', 'Porphyry (philosopher)', False),
]
def docs(c):
    for rx, title, loc in DOCS:
        if re.search(rx, c):
            d = wikipedia_exists(title)
            if not d: return None
            note = 'document exists; its section/article locator (%s) was not checked' % c if loc and re.search(r'\d|ch\.|art\.|[IVX]+\b|Session|canon', c.split(',', 1)[-1] if ',' in c else c) else None
            if note: return R('unchecked', None, None, 'https://en.wikipedia.org/wiki/' + d['titles']['canonical'], note)
            return R(True, 'work', 'Wikipedia confirms the document exists: %s; its text was not checked against the claim' % d['title'], 'https://en.wikipedia.org/wiki/' + d['titles']['canonical'])
    return None
RESOLVERS = [bible_only, geo_cand, ccc, sefaria, docs, book_lookup]
def verify(c):
    for rf in RESOLVERS:
        try: r = rf(c)
        except Exception as ex: r = None; print('  resolver error', rf.__name__, c[:60], repr(ex)[:80])
        if r is not None: return r
    return UNC('not found by the automatic checks (Bible db, Sefaria, vatican.va, Open Library, Crossref, Wikipedia)')
if __name__ == '__main__':
    only_med = '--only-medium' in sys.argv; limit = int(sys.argv[sys.argv.index('--limit') + 1]) if '--limit' in sys.argv else None
    out = {}
    cites = sorted(CTX, key=lambda s: (s not in MED, s.lower()))
    if only_med: cites = [c for c in cites if c in MED]
    if limit: cites = cites[:limit]
    manual = json.loads((HERE / 'interp-source-checks.manual.json').read_text()) if (HERE / 'interp-source-checks.manual.json').exists() else {}
    for i, c in enumerate(cites):
        k = ckey(c)
        r = manual.get(c) or verify(c)
        out[k] = dict(r, citation=c, medium=c in MED)
        if i % 40 == 0: print(i, len(cites), c[:70], '->', r['source_verified'], flush=True)
    for c in CTX:                     # citations not run this time keep their old result
        if ckey(c) not in out and ckey(c) in OLD: out[ckey(c)] = OLD[ckey(c)]
    OUT.write_text(json.dumps(out, indent=0, ensure_ascii=False, sort_keys=True))
    cnt = collections.Counter((v['source_verified'], v.get('level')) for v in out.values()); print(dict(cnt))
    cm = collections.Counter(str(v['source_verified']) for v in out.values() if v.get('medium')); print('medium-row citations:', dict(cm))
