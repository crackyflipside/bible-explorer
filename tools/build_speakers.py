r"""BE-25: verse-level speaker tags. Jesus: WEB \wj words-of-Christ markup (public domain, eBible.org eng-web USFM).
Others: rule-based pass over WEB speech introductions + quotation marks, every span marked provisional. Writes data/speakers.json."""
import re, json, glob, sqlite3, collections
U2O = dict(zip('GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV'.split(),
 'Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev'.split()))
PAT = [  # (category, regex on the text just before an opening quote); first match wins
 ('angel_lord', re.compile(r"(angel of (Yahweh|the Lord|God)|(Yahweh|God)’s angel)\b[^“]{0,80}$")),
 ('satan', re.compile(r"\b(Satan|the devil|devil|the serpent|serpent|tempter|demons?|unclean spirits?|evil spirits?|Legion|the accuser)\b[^“]{0,120}\b(said|says|answered|cried|begged|asked|shouted)\b[^“]{0,40}$", re.I)),
 ('angel', re.compile(r"\b(angels?|Gabriel|Michael)\b[^“]{0,70}\b(said|says|answered|called|cried|spoke|told|asked)\b[^“]{0,40}$")),
 ('god', re.compile(r"(\b(Yahweh|God|Lord Yahweh|Yahweh God)\b[^“.]{0,30}\b(said|spoke|answered|called|commanded|replied)\b[^“]{0,50}|\bvoice (out of|from) (the )?(heaven|heavens|cloud)[^“]{0,40}|\bsays Yahweh\b[^“]{0,10})$")),
]
CRY = re.compile(r'(cried out|crying out|shouted|shouting|cries out)[^“]{0,70}$', re.I)
DEMON = re.compile(r'unclean spirit|demon|evil spirit|devil', re.I)
def clean(t):
    t = re.sub(r'\\\+?w\s+([^|\\]*)\|[^\\]*\\\+?w\*', r'\1', t)
    t = re.sub(r'\\f .*?\\f\*|\\x .*?\\x\*', '', t)
    return t
out = {}; stat = collections.Counter()
for f in sorted(glob.glob('data-src/web-usfm/x/*.usfm')):
    code = re.search(r'\d\d-(\w{3})', f).group(1)
    if code not in U2O: continue
    b = U2O[code]; ch = 0; cur = None; text = clean(open(f, encoding='utf-8').read())
    verses = []  # (osis, segment text, has_wj)
    for tok in re.split(r'(\\c \d+|\\v \d+[-\d]*)', text):
        m = re.match(r'\\c (\d+)', tok)
        if m: ch = int(m.group(1)); continue
        m = re.match(r'\\v (\d+)', tok)
        if m: cur = '%s.%d.%s' % (b, ch, m.group(1)); verses.append([cur, '', False]); continue
        if verses: verses[-1][1] += tok; verses[-1][2] |= '\\wj' in tok
    open_cat, depth, span, prev_ch = None, 0, 0, None; hist = []
    for osis, seg, wj in verses:
        chn = osis.rsplit('.', 1)[0]
        if chn != prev_ch: open_cat, depth, prev_ch = None, 0, chn
        tags = set()
        if wj: tags.add(('jesus', 'markup'))
        if open_cat: tags.add((open_cat, 'rule'))
        plain = re.sub(r'\\\w+\*?', ' ', seg); ctx = ' '.join(hist[-6:]); tail = hist[-1][-90:] if hist else ''; hist.append(plain)
        for i, c in enumerate(plain):
            if c == '“':
                if depth == 0:
                    before = plain[max(0, i - 160):i]
                    if open_cat is None:
                        for cat, rx in PAT:
                            if rx.search(before): open_cat = cat; span = 0; tags.add((cat, 'rule')); break
                        else:   # BE-26b2: a bare "cried out ... said" right after a demon/unclean spirit was named in this or the two verses before (Mark 1:24, 5:7, Luke 8:28)
                            if CRY.search((tail + ' ' + before) if len(before.strip()) < 30 else before) and DEMON.search(ctx + plain[:i]): open_cat = 'satan'; span = 0; tags.add(('satan', 'rule'))
                    depth = 1
                # a paragraph-continuation open quote while already open keeps depth 1
            elif c == '”' and depth:
                depth = 0
                if open_cat: open_cat = None
        if open_cat:
            span += 1
            if span > 40: open_cat, depth = None, 0
        tags = [t for t in tags if not (t[0] != 'jesus' and wj and t[0] in ('god',))] if False else list(tags)
        if tags:
            out[osis] = sorted(set(c for c, _ in tags))
            for c, mth in set(tags): stat[c] += 1
con = sqlite3.connect('data/bible.sqlite'); total = con.execute('select count(*) from verse').fetchone()[0]
meta = {'version': 1, 'built': '2026-12-12', 'granularity': 'verse (a tag means the verse contains speech by that speaker, not that every word is theirs)',
 'sources': {'jesus': 'World English Bible USFM words-of-Christ (\\wj) markup, eBible.org eng-web_usfm.zip sha256 984d0b408d89bad316f591e10f333b6f8184462fba6e57cd9de557970c7c5fc1, public domain (\u201cWorld English Bible\u201d is an eBible.org trademark). Editorial markup by the WEB editors.',
             'others': 'Rule-based pass by this app over WEB speech introductions (e.g. "Yahweh said", "God said", "the angel said", "Satan said", "the serpent said", "the angel of Yahweh") followed to the closing quotation mark. Provisional: not checked verse by verse.'},
 'provisional': ['god', 'angel', 'angel_lord', 'satan'], 'coverage': {k: stat[k] for k in ('jesus', 'god', 'angel', 'angel_lord', 'satan')}, 'total_verses': total,
 'tagged_verses': len(out)}
json.dump({'meta': meta, 'v': out}, open('data/speakers.json', 'w'), separators=(',', ':'))
print(json.dumps(meta['coverage']), len(out), total)
