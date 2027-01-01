"""BE-9: parse the American Tract Society Bible Dictionary (W. W. Rand ed., 1859; public domain) from the pinned CrossWire SWORD module
data-src/ref/be9/AmTract.zip (rawld driver). Uses ref_dicts.clean() for the HTML subset. Drops the module's title/letter-header records."""
import re, sys, zipfile, tempfile, html
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'ontology'))
import ref_dicts as D
ZIP = ROOT / 'data-src' / 'ref' / 'be9' / 'AmTract.zip'
def read_rawld_cp1252(base):
    """rawld reader that decodes each record as Windows-1252 (the module's encoding), keeping the byte offsets of the index valid."""
    import struct
    idx = open(base + '.idx', 'rb').read(); dat = open(base + '.dat', 'rb').read(); out = []
    for i in range(len(idx) // 6):
        o, s = struct.unpack('<IH', idx[i * 6:i * 6 + 6]); r = dat[o:o + s].decode('cp1252', 'replace').replace('\x00', '')
        k, _, v = r.partition('\n'); out.append((k.strip(), v))
    return out
def load():
    tmp = Path(tempfile.mkdtemp(prefix='be9-amtract-'))
    zipfile.ZipFile(ZIP).extractall(tmp)
    base = [str(p)[:-4] for p in tmp.rglob('*.idx')][0]
    rows = read_rawld_cp1252(base)
    out = []
    for key, raw in rows:
        if not key or not raw.strip(): continue
        if key.upper() == 'AMERICAN TRACT SOCIETY BIBLE DICTIONARY' or re.fullmatch(r'[A-Z]', key.strip()): continue
        keys = []
        def mk(m):
            keys.append(m.group(1)); return '\ue000%d\ue001%s\ue002' % (len(keys) - 1, m.group(2))
        raw = re.sub(r'<sync type="Dict" value="([^"]*)">(.*?)</sync>', mk, raw, flags=re.S)   # private-use markers survive D.clean, restored below
        h, text, refs = D.clean(raw, 'dictionary')
        h = re.sub('\ue000(\d+)\ue001(.*?)\ue002', lambda m: '<a class="xref" data-key="%s">%s</a>' % (html.escape(keys[int(m.group(1))], quote=True), m.group(2)), h, flags=re.S)
        text = re.sub('[\ue000\ue001\ue002]', '', re.sub('\ue000\d+\ue001', '', text))
        h = re.sub(r'\s*\n\s*', ' ', h).strip()
        if not text: continue
        t = ' '.join(w.capitalize() if w.lower() not in ('of', 'the', 'in', 'and', 'to', 'from', 'on', 'a') or i == 0 else w.lower() for i, w in enumerate(key.split(' '))) if key.isupper() else key
        t = re.sub(r"'S\b", "'s", t)
        out.append({'key': key, 'title': t.strip(), 'html': h, 'text': text, 'refs': refs})
    return out
if __name__ == '__main__':
    es = load(); print(len(es), sum(len(e['refs']) for e in es))
    e = [x for x in es if x['key'] == 'AARON'][0]; print(e['title']); print(e['html'][:700])
