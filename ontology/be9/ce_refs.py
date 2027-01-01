"""BE-9: link Catholic Encyclopedia scripture citations written with Roman-numeral chapters and Catholic (Douay) book names,
e.g. "Ex., vii, 7", "I Kings, xvi, 8" (= 1 Samuel), "I Par., ii, 13" (= 1 Chronicles), "III K., ii", "Apoc., xii, 1".
Numbered Catholic books are mapped to the app's OSIS codes. Only citations with an explicit verse ("book, chapter, verse") are linked, so
regnal/papal numbers ("Pope John II") and plain prose are not turned into links. Continuation lists ("I Par., ii, iii, x-xxix") stay plain text."""
import re
import textrefs as R

ROM = {'i': 1, 'v': 5, 'x': 10, 'l': 50, 'c': 100, 'd': 500, 'm': 1000}
def roman(s):
    s = s.lower(); tot = 0; prev = 0
    for ch in reversed(s):
        v = ROM[ch]; tot += -v if v < prev else v; prev = max(prev, v)
    return tot
BK = {
 'gen': 'Gen', 'genesis': 'Gen', 'ex': 'Exod', 'exod': 'Exod', 'exodus': 'Exod', 'lev': 'Lev', 'leviticus': 'Lev', 'num': 'Num', 'numbers': 'Num', 'deut': 'Deut', 'deuteronomy': 'Deut',
 'jos': 'Josh', 'josue': 'Josh', 'joshua': 'Josh', 'judg': 'Judg', 'judges': 'Judg', 'ruth': 'Ruth', 'esdras': 'Ezra', 'nehemias': 'Neh', 'esther': 'Esth', 'job': 'Job',
 'ps': 'Ps', 'psalm': 'Ps', 'psalms': 'Ps', 'prov': 'Prov', 'proverbs': 'Prov', 'eccl': 'Eccl', 'ecclesiastes': 'Eccl', 'canticle of canticles': 'Song', 'cant': 'Song',
 'isaias': 'Isa', 'isa': 'Isa', 'isaiah': 'Isa', 'jeremias': 'Jer', 'jer': 'Jer', 'jeremiah': 'Jer', 'lam': 'Lam', 'lamentations': 'Lam', 'ezechiel': 'Ezek', 'ezekiel': 'Ezek', 'ezek': 'Ezek', 'dan': 'Dan', 'daniel': 'Dan',
 'osee': 'Hos', 'joel': 'Joel', 'amos': 'Amos', 'abdias': 'Obad', 'jonas': 'Jonah', 'micheas': 'Mic', 'nahum': 'Nah', 'habacuc': 'Hab', 'sophonias': 'Zeph', 'aggeus': 'Hag', 'zacharias': 'Zech', 'malachias': 'Mal',
 'matt': 'Matt', 'matthew': 'Matt', 'mark': 'Mark', 'luke': 'Luke', 'john': 'John', 'acts': 'Acts', 'rom': 'Rom', 'romans': 'Rom', 'gal': 'Gal', 'galatians': 'Gal', 'eph': 'Eph', 'ephesians': 'Eph',
 'phil': 'Phil', 'philippians': 'Phil', 'col': 'Col', 'colossians': 'Col', 'titus': 'Titus', 'philemon': 'Phlm', 'heb': 'Heb', 'hebrews': 'Heb', 'james': 'Jas', 'jude': 'Jude', 'apoc': 'Rev', 'apocalypse': 'Rev'}
NUMB = {'kings': {'1': '1Sam', '2': '2Sam', '3': '1Kgs', '4': '2Kgs'}, 'k': {'1': '1Sam', '2': '2Sam', '3': '1Kgs', '4': '2Kgs'},
        'par': {'1': '1Chr', '2': '2Chr'}, 'paralipomenon': {'1': '1Chr', '2': '2Chr'}, 'paralip': {'1': '1Chr', '2': '2Chr'},
        'cor': {'1': '1Cor', '2': '2Cor'}, 'corinthians': {'1': '1Cor', '2': '2Cor'}, 'thess': {'1': '1Thess', '2': '2Thess'}, 'thessalonians': {'1': '1Thess', '2': '2Thess'},
        'tim': {'1': '1Tim', '2': '2Tim'}, 'timothy': {'1': '1Tim', '2': '2Tim'}, 'peter': {'1': '1Pet', '2': '2Pet'}, 'pet': {'1': '1Pet', '2': '2Pet'}}
BKW = r"(?:(?:[IVX]+|[1-4])\s+)?[A-Z][a-z]+\.?(?:\s+of\s+Canticles)?"
PAT = re.compile(r"(?<![\w])(" + BKW + r"),?\s+([ivxlcdm]+|\d+)\s*,\s*(\d+)(?![\d:])")

def book(w):
    w = w.strip()
    m = re.match(r'^([IVX]+|[1-4])\s+(.+)$', w)
    if m:
        rest = m.group(2).strip().rstrip('.').lower()
        if rest in NUMB:
            pre = m.group(1).lower(); pre = str(roman(pre)) if re.fullmatch(r'[ivx]+', pre) else pre
            return NUMB[rest].get(pre)
        return None
    k = w.rstrip('.').lower()
    return BK.get(k)

def link_ce_refs(h):
    parts = re.split(r'(<a\b[^>]*>.*?</a>|<[^>]+>)', h, flags=re.S); refs = []
    for i, p in enumerate(parts):
        if p.startswith('<'): continue
        def rep(m):
            b = book(m.group(1))
            if not b: return m.group(0)
            ch = m.group(2); ch = roman(ch) if re.fullmatch(r'[ivxlcdm]+', ch) else int(ch)
            v = int(m.group(3))
            if (b, ch) not in R.MAXV or v > R.MAXV[(b, ch)] or v < 1: return m.group(0)
            osis = '%s.%d.%d' % (b, ch, v); refs.append(osis)
            return '<a class="bref" data-osis="%s">%s</a>' % (osis, m.group(0))
        parts[i] = PAT.sub(rep, p)
    return ''.join(parts), refs

if __name__ == '__main__':
    for s in ['(Ruth, iv, 18 sqq.). Isai, or Jesse (I Kings, xvi, 8; cf. I Par., ii, 13)', 'viz., I K., xvi; III K., ii; I Par., ii, iii, x-xxix; Ruth, iv, 18-22', 'In Ex., ii, 10, and (Acts, vii, 22).',
              'In the twelfth century, B. C. Pope John, II, 3. Mark, Antony did it. Job was patient.', 'the Fourth Council, IV, 3', 'Apoc., xii, 1; St. John, iii, 16']:
        h, r = link_ce_refs('<p>' + s + '</p>'); print(h); print(r)
