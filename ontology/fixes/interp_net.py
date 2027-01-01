"""tiny cached HTTP helper for interp_verify.py (polite: 0.4 s between uncached requests; cache in ontology/runs/be7-cache/)"""
import hashlib, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
CACHE = Path(__file__).resolve().parent.parent / 'runs' / 'be7-cache'; CACHE.mkdir(parents=True, exist_ok=True)
UA = 'Mozilla/5.0 (BibleExplorer personal source check; contact: owner)'
_last = [0.0]
def get(url, binary=False, timeout=30, tries=2):
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:20] + '.bin')
    if f.exists(): b = f.read_bytes(); return b if binary else b.decode('utf-8', 'replace')
    for i in range(tries):
        d = 0.4 - (time.time() - _last[0])
        if d > 0: time.sleep(d)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
            with urllib.request.urlopen(req, timeout=timeout) as r: b = r.read()
            f.write_bytes(b); return b if binary else b.decode('utf-8', 'replace')
        except urllib.error.HTTPError as ex:
            if ex.code in (404, 410): f.write_bytes(b''); return b'' if binary else ''
            time.sleep(2)
        except Exception: time.sleep(2)
    return None
