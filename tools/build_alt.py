"""BE-13 phase 2: build data/alt.sqlite (alternate-language texts for the Alternate language pane).
Sources (pinned files under data-src/, sha256 recorded in the source table):
  LXX Greek  : Greek Source Bible (openlxx.org) gsb.sqlite.gz, CC0 1.0 - Swete's Septuagint transcribed from page scans, lemma/Strong's/parsing per word, English concordance glosses.
  Hebrew NT  : eBible.org 'heb' USFM (Franz Delitzsch NT, early-edition lineage, public domain, unpointed).
  Latin      : Clementine Vulgate (scrollmapper VulgClementine JSON, public domain) + Douay-Rheims Challoner (xxruyle/Bible-DouayRheims JSON, public domain) verse English.
Verse keys are the app's OSIS ids (English/KJV numbering). Each row keeps the edition's own reference in src_ref."""
import hashlib, json, re, sqlite3, sys, unicodedata, zipfile, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; S2 = ROOT / 'data-src/be13p2'; S1 = ROOT / 'data-src/be13'
OUT = ROOT / 'data/alt.sqlite'
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
bib = sqlite3.connect(ROOT / 'data/bible.sqlite')
BOOKS = [r[0] for r in bib.execute('select osis from book order by ord')]
VALID = set(r[0] for r in bib.execute('select osis from verse'))
if OUT.exists(): OUT.unlink()
db = sqlite3.connect(OUT)
db.executescript('''
create table source(id text primary key, name text, license text, url text, about text, version text, file text, sha256 text, attribution text);
create table alt_verse(lang text, osis text, src_ref text, ord int, text text, english text, note text, source_id text);
create table alt_word(lang text, osis text, ord int, pos int, surface text, translit text, lemma text, strong text, gloss text, gloss_kind text, morph text, divine int, primary key(lang, osis, ord, pos)) without rowid;
create table textual_note(osis text, lang text, kind text, title text, note text, cites text);
create table meta(k text primary key, v text);
''')
def src(**k): db.execute('insert into source values(:id,:name,:license,:url,:about,:version,:file,:sha256,:attribution)', k)

# ---------- transliteration ----------
def gk_translit(w):
    w = unicodedata.normalize('NFD', w)
    rough = '\u0314' in w
    base = ''.join(ch for ch in w if not unicodedata.combining(ch))
    low = base.lower()
    rep = [('γγ','ng'),('γκ','nk'),('γξ','nx'),('γχ','nch'),('αυ','au'),('ευ','eu'),('ηυ','ēu'),('ου','ou'),('υι','ui'),
           ('θ','th'),('φ','ph'),('χ','ch'),('ψ','ps'),('ξ','x'),('η','ē'),('ω','ō'),('α','a'),('β','b'),('γ','g'),('δ','d'),('ε','e'),('ζ','z'),
           ('ι','i'),('κ','k'),('λ','l'),('μ','m'),('ν','n'),('ο','o'),('π','p'),('ρ','r'),('σ','s'),('ς','s'),('τ','t'),('υ','y'),('’',"'"),('ϲ','s')]
    out = low
    for a, b in rep: out = out.replace(a, b)
    if rough and out:
        out = ('rh' + out[1:]) if out[0] == 'r' else 'h' + out
    if base[:1].isupper() and out: out = out[0].upper() + out[1:]
    return out
HEB = {'א':'ʾ','ב':'b','ג':'g','ד':'d','ה':'h','ו':'w','ז':'z','ח':'ḥ','ט':'ṭ','י':'y','כ':'k','ך':'k','ל':'l','מ':'m','ם':'m','נ':'n','ן':'n','ס':'s','ע':'ʿ','פ':'p','ף':'p','צ':'ṣ','ץ':'ṣ','ק':'q','ר':'r','ש':'š','ת':'t','־':'-','"':'','׳':"'",'״':''}
def he_skel(w): return ''.join(ch for ch in unicodedata.normalize('NFD', w) if '\u05d0' <= ch <= '\u05ea')
def he_translit(w): return ''.join(HEB.get(ch, '') for ch in w if not unicodedata.combining(ch)).strip('-')

# ---------- LXX (Greek Source Bible) ----------
g = sqlite3.connect(S2 / 'gsb.sqlite')
SLUG = {'genesis':'Gen','exodus':'Exod','leviticus':'Lev','numbers':'Num','deuteronomy':'Deut','joshua':'Josh','judges':'Judg','ruth':'Ruth','1-samuel':'1Sam','2-samuel':'2Sam','1-kings':'1Kgs','2-kings':'2Kgs','1-chronicles':'1Chr','2-chronicles':'2Chr','ezra':'Ezra','nehemiah':'Neh','esther':'Esth','job':'Job','psalm':'Ps','proverbs':'Prov','ecclesiastes':'Eccl','song-of-solomon':'Song','isaiah':'Isa','jeremiah':'Jer','lamentations':'Lam','ezekiel':'Ezek','daniel':'Dan','hosea':'Hos','joel':'Joel','amos':'Amos','obadiah':'Obad','jonah':'Jonah','micah':'Mic','nahum':'Nah','habakkuk':'Hab','zephaniah':'Zeph','haggai':'Hag','zechariah':'Zech','malachi':'Mal'}
meta = dict(g.execute('select key, value from meta'))
src(id='src:gsb-lxx', name="Greek Source Bible (openlxx.org): Swete's Septuagint, transcribed from page scans, every word with lemma, Strong's number, parsing and English concordance gloss", license='CC0 1.0 (public domain dedication); Swete (1887-1894) is public domain',
    url='https://openlxx.org/data/', about="Swete, The Old Testament in Greek according to the Septuagint (Cambridge 1887-1894). Transcription, lemmas, Strong's numbers, parsing and the English concordance glosses by the Greek Source Bible project; the English glosses and literal layer are drafts (partly AI-assisted). Not derived from CATSS/CCAT. Verse map: the edition's own english_ref column.",
    version='data as of %s' % meta.get('updated'), file='data-src/be13p2/gsb.sqlite.gz', sha256=sha(S2 / 'gsb.sqlite.gz'), attribution='Greek Source Bible (CC0)')
gloss_sense = {(l, s): gl for l, s, gl in g.execute('select lemma, sense, gloss from glosses')}
gloss_def = {l: gl for l, gl in g.execute('select lemma, gloss from glosses where ord=1')}
lexg = {s: gl for s, gl in g.execute('select strong, gloss from lexicon')}
tw = {}
for ref, n, lem, sense in g.execute("select ref, n, lemma, sense from translation_words where layer='literal' and cont=0"): tw[(ref, n)] = (lem, sense)
spoken = {(ref, n): sp for ref, n, sp in g.execute('select ref, n, spoken from spoken_capitals')}
lit = {ref: t for ref, t in g.execute("select ref, text from translation where layer='literal'")}
DIV_G = {'G2316', 'G2962', 'G3841', 'G5310', 'G1203'}
vrows = g.execute("select v.ref, v.swete_ref, v.english_ref, v.greek, v.id, b.id from verses v join books b on b.id=v.book where b.testament='OT' and b.role='main' order by v.id").fetchall()
words = collections.defaultdict(list)
for ref, n, pre, word, post, lemma, strong, morph, flags in g.execute("select w.ref, w.n, w.pre, w.word, w.post, w.lemma, w.strong, w.morph, w.flags from words w join books b on b.id=w.book where b.testament='OT' order by w.ref, w.n"):
    words[ref].append((n, word, lemma, strong, morph, flags))
BOOKMAP = {b: SLUG.get(sl) for b, sl in g.execute('select id, slug from books')}; BOOKMAP['2esd'] = None
last_osis = None; nlx = 0; unm = 0
for ref, swete_ref, eref, greek, vid, book in vrows:
    osis = None; note = None
    if eref:
        slug, c, v = eref.rsplit('.', 2)
        if slug in SLUG: osis = '%s.%s.%s' % (SLUG[slug], c, v)
    bkey = book
    if osis is None or osis not in VALID:
        # a verse English Bibles do not have (psalm-title verse, Greek additions): attach after the previous mapped verse with a note
        if last_osis and BOOKMAP.get(book) == last_osis.split('.')[0]:
            osis = last_osis; note = 'Greek text with no matching English verse (%s %s in Swete); shown with the verse before it' % (book, swete_ref)
        else:
            unm += 1; continue
    elif swete_ref and '%s:%s' % tuple(osis.split('.')[1:]) != swete_ref:
        note = 'Swete numbers this %s' % swete_ref
    last_osis = osis
    db.execute('insert into alt_verse values(?,?,?,?,?,?,?,?)', ('grc-lxx', osis, ref + (' (Swete %s)' % swete_ref if swete_ref else ''), vid, greek, lit.get(ref), note, 'src:gsb-lxx'))
    for n, word, lemma, strong, morph, flags in words.get(ref, []):
        sp = spoken.get((ref, n)) or word
        lem2, sense = tw.get((ref, n), (lemma, None))
        gl = gloss_sense.get((lem2, sense)) if sense else None; kind = 'c'
        if gl is None: gl = gloss_def.get(lem2 or lemma); kind = 'd'
        if gl is None and strong: gl = lexg.get(strong); kind = 'l'
        if gl is None: kind = None
        db.execute('insert into alt_word values(?,?,?,?,?,?,?,?,?,?,?,?)', ('grc-lxx', osis, vid, n, word, gk_translit(sp), lemma, strong, gl, kind, morph, 1 if strong in DIV_G else 0))
        nlx += 1
print('lxx words', nlx, 'unmapped verses', unm)
# Psalm map (LXX/Vulgate numbering -> English) for the Vulgate
PSMAP = {}
for ref, eref in g.execute("select ref, english_ref from verses where book='ps' and english_ref is not null"):
    _, c, v = ref.split('.'); _, ec, ev = eref.rsplit('.', 2)
    PSMAP[(int(c), v)] = 'Ps.%s.%s' % (ec, ev)

# ---------- Delitzsch Hebrew NT (eBible heb) ----------
src(id='src:delitzsch-ebible', name="Franz Delitzsch, Hebrew New Testament - eBible.org 'heb' (Modern Hebrew Bible) USFM, NT books", license='Public Domain (eBible.org)',
    url='https://ebible.org/find/details.php?id=heb', about="Delitzsch's Hebrew NT (eBible.org dates the text 1877-1902; its wording follows the early editions, e.g. Matt 1:18 'והלדת ישוע המשיח כה היתה'). Unpointed (no vowels). Transliteration is consonantal (letters only). Glosses: only where the same consonantal spelling has one clear meaning in the Hebrew OT (STEPBible TAHOT, CC BY 4.0), marked as a match, not Delitzsch's own gloss. Not the copyrighted 'Streams in the Negev' revision.",
    version='eBible.org heb, USFM zip of 2026-12-07', file='data-src/be13p2/heb_usfm.zip', sha256=sha(S2 / 'heb_usfm.zip'), attribution='eBible.org')
# consonantal skeleton -> meaning from the OT (TAHOT)
sk = collections.defaultdict(collections.Counter); skg = collections.defaultdict(collections.Counter)
for surf, strong, gloss in bib.execute("select surface, strong, gloss from word where lang='hbo'"):
    s = he_skel(surf.replace('/', ''))
    if s and strong: sk[s][strong] += 1; skg[(s, strong)][gloss] += 1
lemg = {r[0]: r[1] for r in bib.execute("select strong, gloss from lemma where lang in ('hbo','heb','H') or strong like 'H%'")}
UB = {'MAT':'Matt','MRK':'Mark','LUK':'Luke','JHN':'John','ACT':'Acts','ROM':'Rom','1CO':'1Cor','2CO':'2Cor','GAL':'Gal','EPH':'Eph','PHP':'Phil','COL':'Col','1TH':'1Thess','2TH':'2Thess','1TI':'1Tim','2TI':'2Tim','TIT':'Titus','PHM':'Phlm','HEB':'Heb','JAS':'Jas','1PE':'1Pet','2PE':'2Pet','1JN':'1John','2JN':'2John','3JN':'3John','JUD':'Jude','REV':'Rev'}
DIV_H = {'יהוה', 'אלהים', 'האלהים', 'אל', 'אדני', 'שדי', 'עליון', 'צבאות', 'יה', 'אלהי', 'ואלהים', 'לאלהים', 'מאלהים', 'באלהים', 'כאלהים'}
z = zipfile.ZipFile(S2 / 'heb_usfm.zip'); nh = 0; ordn = 0; gl_n = 0
for name in sorted(z.namelist()):
    if not name.endswith('.usfm'): continue
    t = z.read(name).decode('utf-8'); m = re.search(r'\\id (\w+)', t)
    if not m or m.group(1) not in UB: continue
    bk = UB[m.group(1)]; ch = 0
    for line in t.splitlines():
        mc = re.match(r'\\c (\d+)', line)
        if mc: ch = int(mc.group(1)); continue
        mv = re.match(r'\\v (\d+)\S* (.*)', line)
        if not mv: continue
        vs = int(mv.group(1)); text = re.sub(r'\\\w+\*?', '', mv.group(2)).strip(); osis = '%s.%d.%d' % (bk, ch, vs); ordn += 1
        db.execute('insert into alt_verse values(?,?,?,?,?,?,?,?)', ('heb-del', osis, '%s %d:%d' % (bk, ch, vs), ordn, text, None, None, 'src:delitzsch-ebible'))
        for i, w in enumerate(re.findall(r'[\u0590-\u05ff"׳״־]+', text), 1):
            w = w.strip('׃'); 
            if not he_skel(w): continue
            c = sk.get(he_skel(w)); gl = strong = None; kind = None
            if c:
                tot = sum(c.values()); st, k = c.most_common(1)[0]; gl0 = skg[(he_skel(w), st)].most_common(1)[0][0]
                if k >= 3 and k / tot >= 0.7: strong, gl, kind = st, gl0, 'm%d/%d' % (k, tot); gl_n += 1
            db.execute('insert into alt_word values(?,?,?,?,?,?,?,?,?,?,?,?)', ('heb-del', osis, ordn, i, w, he_translit(w), None, strong, gl, kind, None, 1 if he_skel(w) in DIV_H else 0))
            nh += 1
print('delitzsch words', nh, 'with OT-match gloss', gl_n)

# ---------- Clementine Vulgate + Douay-Rheims ----------
src(id='src:vulgate-clementine', name='Clementine Vulgate (1592/1598) - scrollmapper/bible_databases VulgClementine (JSON)', license='Public Domain',
    url='https://github.com/scrollmapper/bible_databases', about='Latin text of the Sixto-Clementine Vulgate. Not the Nova Vulgata. Psalms and Daniel 3 are renumbered to the English verse they match (Psalm map from the Greek Source Bible, as the Vulgate Psalter follows the Septuagint numbering).', version='file used in BE-13 phase 1', file='data-src/be13/VC.json', sha256=sha(S1 / 'VC.json'), attribution='')
src(id='src:douay-rheims', name='Douay-Rheims Bible, Challoner revision (1749-1752) - xxruyle/Bible-DouayRheims EntireBible-DR.json', license='Public Domain',
    url='https://github.com/xxruyle/Bible-DouayRheims', about='English translation made from the Latin Vulgate; used as the verse-level English rendering of the Clementine Vulgate (same Vulgate numbering). Footnote asterisks removed.', version='main branch, fetched 2026-12-12', file='data-src/be13p2/EntireBible-DR.json', sha256=sha(S2 / 'EntireBible-DR.json'), attribution='')
VB = {'Genesis':'Gen','Exodus':'Exod','Leviticus':'Lev','Numbers':'Num','Deuteronomy':'Deut','Joshua':'Josh','Judges':'Judg','Ruth':'Ruth','I Samuel':'1Sam','II Samuel':'2Sam','I Kings':'1Kgs','II Kings':'2Kgs','I Chronicles':'1Chr','II Chronicles':'2Chr','Ezra':'Ezra','Nehemiah':'Neh','Esther':'Esth','Job':'Job','Psalms':'Ps','Proverbs':'Prov','Ecclesiastes':'Eccl','Song of Solomon':'Song','Isaiah':'Isa','Jeremiah':'Jer','Lamentations':'Lam','Ezekiel':'Ezek','Daniel':'Dan','Hosea':'Hos','Joel':'Joel','Amos':'Amos','Obadiah':'Obad','Jonah':'Jonah','Micah':'Mic','Nahum':'Nah','Habakkuk':'Hab','Zephaniah':'Zeph','Haggai':'Hag','Zechariah':'Zech','Malachi':'Mal',
 'Matthew':'Matt','Mark':'Mark','Luke':'Luke','John':'John','Acts':'Acts','Romans':'Rom','I Corinthians':'1Cor','II Corinthians':'2Cor','Galatians':'Gal','Ephesians':'Eph','Philippians':'Phil','Colossians':'Col','I Thessalonians':'1Thess','II Thessalonians':'2Thess','I Timothy':'1Tim','II Timothy':'2Tim','Titus':'Titus','Philemon':'Phlm','Hebrews':'Heb','James':'Jas','I Peter':'1Pet','II Peter':'2Pet','I John':'1John','II John':'2John','III John':'3John','Jude':'Jude','Revelation of John':'Rev'}
DRB = {'Joshua':'Josue','I Samuel':'1 Kings','II Samuel':'2 Kings','I Kings':'3 Kings','II Kings':'4 Kings','I Chronicles':'1 Paralipomenon','II Chronicles':'2 Paralipomenon','Ezra':'1 Esdras','Nehemiah':'2 Esdras','Song of Solomon':'Canticles','Isaiah':'Isaias','Jeremiah':'Jeremias','Ezekiel':'Ezechiel','Hosea':'Osee','Obadiah':'Abdias','Jonah':'Jonas','Micah':'Micheas','Zephaniah':'Sophonias','Haggai':'Aggeus','Zechariah':'Zacharias','Malachi':'Malachias','I Corinthians':'1 Corinthians','II Corinthians':'2 Corinthians','I Thessalonians':'1 Thessalonians','II Thessalonians':'2 Thessalonians','I Timothy':'1 Timothy','II Timothy':'2 Timothy','I Peter':'1 Peter','II Peter':'2 Peter','I John':'1 John','II John':'2 John','III John':'3 John','Revelation of John':'Apocalypse'}
dr = json.load(open(S2 / 'EntireBible-DR.json'))
DANMAP = {}
for ref, eref in g.execute("select ref, english_ref from verses where book='dan' and english_ref is not null"):
    _, c, v = ref.split('.'); _, ec, ev = eref.rsplit('.', 2)
    if v.isdigit(): DANMAP[(int(c), int(v))] = 'Dan.%s.%s' % (ec, ev)
DIV_L = re.compile(r'^(Deus|Dei|Deo|Deum|Domin(us|i|o|um|e)|Jesus|Jesu|Jesum|Christus|Christi|Christo|Christum|Spiritus|Altissim\w*|Omnipoten\w*|Pater|Patris|Patri|Patrem)$')
nv = 0; nl = 0; ordn = 0; notes_n = 0
for b in json.load(open(S1 / 'VC.json'))['books']:
    if b['name'] not in VB: continue
    bk = VB[b['name']]; drb = dr.get(DRB.get(b['name'], b['name']), {})
    for chp in b['chapters']:
        for v in chp['verses']:
            c, vs = v['chapter'], v['verse']; note = None; ordn += 1
            osis = '%s.%d.%d' % (bk, c, vs)
            if bk == 'Ps':
                osis = PSMAP.get((c, str(vs))) or osis
                if osis != 'Ps.%d.%d' % (c, vs): note = 'Vulgate numbers this Psalm %d:%d' % (c, vs)
            elif bk == 'Dan' and c == 3 and vs >= 24:
                o2 = DANMAP.get((c, vs))
                if o2: osis = o2; note = 'Vulgate numbers this Daniel 3:%d' % vs
                else: osis = 'Dan.3.23'; note = 'Vulgate Daniel 3:%d (Greek addition, the Song of the Three; no Hebrew or English verse); shown with 3:23' % vs
            elif bk == 'Esth' and (c > 10 or (c == 10 and vs > 3)):
                osis = 'Esth.10.3'; note = 'Vulgate Esther %d:%d (Greek addition); shown with 10:3' % (c, vs)
            if osis not in VALID: continue
            eng = (drb.get(str(c), {}) or {}).get(str(vs))
            if eng: eng = eng.replace('*', '').strip()
            db.execute('insert into alt_verse values(?,?,?,?,?,?,?,?)', ('lat-vul', osis, '%s %d:%d' % (b['name'], c, vs), ordn, v['text'].strip(), eng, note, 'src:vulgate-clementine')); nv += 1
            pass
print('vulgate verses', nv)

# ---------- textual notes (Vulgate vs older manuscripts / critical text) ----------
NOTES = [
 ('1John.5.7', 'Comma Johanneum', "The Clementine Vulgate reads the 'three witnesses in heaven' (Father, Word and Holy Spirit) in 1 John 5:7-8. The words are absent from the Greek manuscripts before the late Middle Ages and from the oldest Vulgate manuscripts (Codex Amiatinus and Codex Fuldensis); modern critical texts leave them out. They appear first in Latin writers of the 4th-5th century.", "Scrivener, A Plain Introduction to the Criticism of the New Testament, 4th ed. (1894), vol. 2, pp. 401-407 (public domain); Wordsworth & White, Novum Testamentum Latine (editio minor, 1911; public domain) apparatus at 1 John 5:7."),
 ('1John.5.8', 'Comma Johanneum (continued)', "The phrase 'in terra' ('on earth') belongs to the same addition as verse 7; the older Greek reads only 'there are three that testify: the Spirit, the water and the blood'.", 'As at 1 John 5:7 (Scrivener 1894; Wordsworth & White 1911).'),
 ('Acts.9.5', 'Added words in Acts 9:5-6', "The Clementine Vulgate adds 'durum est tibi contra stimulum calcitrare' ('it is hard for you to kick against the goad') and the start of verse 6 ('trembling and astonished he said, Lord, what will you have me do?'). No Greek manuscript of Acts 9 has these words here; they are taken from Acts 26:14 and 22:10. Critical texts omit them.", "Scrivener, Plain Introduction (1894); the Greek Source Bible's nt_variants table (Nestle 1904 vs Textus Receptus, CC0) shows the Greek side."),
 ('Mark.16.9', 'Longer ending of Mark (16:9-20)', "The Vulgate, like most later manuscripts, has Mark 16:9-20. Codex Sinaiticus and Codex Vaticanus end at 16:8; critical texts print 9-20 in brackets or with a note.", 'Scrivener, Plain Introduction (1894), vol. 2, pp. 337-344; Westcott & Hort, The New Testament in the Original Greek (1881), notes (public domain).'),
 ('John.8.1', 'The woman taken in adultery (John 7:53-8:11)', "The Vulgate has the passage. It is missing from the earliest Greek manuscripts (P66, P75, Sinaiticus, Vaticanus); critical texts print it in brackets.", 'Westcott & Hort (1881), notes on John 7:53-8:11; Scrivener (1894).'),
 ('Luke.22.43', 'Luke 22:43-44 (the angel and the sweat like drops of blood)', 'The Vulgate has these verses. Some early manuscripts (P75, Vaticanus) lack them; critical texts keep them in double brackets.', 'Westcott & Hort (1881), notes on Luke 22:43-44.'),
 ('1Tim.3.16', '1 Timothy 3:16 (quod / God)', "The Vulgate reads 'quod manifestatum est in carne' ('which was manifested in the flesh'), agreeing with the older Greek 'who' (ὅς); later Greek manuscripts and the Textus Receptus read 'God' (θεός). Here the Vulgate supports the older reading.", 'Scrivener, Plain Introduction (1894), vol. 2, pp. 390-395; Westcott & Hort (1881).'),
 ('Gen.3.15', "Genesis 3:15 'ipsa conteret'", "The Clementine Vulgate reads 'ipsa conteret caput tuum' ('she shall crush your head'). The Hebrew has a masculine pronoun (hu', 'he/it') and the Septuagint αὐτός ('he'); some Latin manuscripts read 'ipse'. Interpretation of the verse differs between traditions.", 'Hebrew text (WLC, public domain) and Swete LXX (Greek Source Bible, CC0) in this app; Clementine Vulgate.'),
 ('Matt.6.13', 'Matthew 6:13 doxology', "The Vulgate ends the Lord's Prayer at 'sed libera nos a malo' without the doxology ('for yours is the kingdom ...'), agreeing with the oldest Greek manuscripts; the Textus Receptus and KJV include it.", 'Westcott & Hort (1881), notes on Matt 6:13.'),
]
for osis, title, note, cites in NOTES:
    db.execute('insert into textual_note values(?,?,?,?,?,?)', (osis, 'lat-vul', 'textual note', title, note, cites))
db.execute("insert into meta values('built', datetime('now'))")
db.execute('create index av on alt_verse(lang, osis, ord)'); db.execute('create index tn on textual_note(osis)')
db.commit(); db.execute('vacuum'); db.close()
print('ok', OUT, OUT.stat().st_size)
