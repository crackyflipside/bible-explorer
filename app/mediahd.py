"""BE-33: sharper study-Bible images for deep zoom (private, local only).

Folder: <private_dir>/images-hd/  (written by tools/images-hd/vectorize-box.py on the test machine and pc/Make-HD-Images.ps1 on the PC)
  <stem>.svg       vector version (maps, charts, diagrams, flat plans)
  <stem>@4x.png    4x upscaled version (illustrations, photos)
  classify.json    action per file (vector / upscale / skip), from manifest.csv overrides
Preference: SVG if present (unless the manifest says skip), else the 4x image, else the original.
Routes:  GET /api/media/hd?id=<media id>   -> {variant: vector|hd|original, url, original, width, height, ...}
         GET /media-hd/<media id>          -> the preferred file (falls back to the original)
Read-only. Nothing leaves this computer."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HD_DIR = None          # set by server
MEDIA_DIR = None
STORE = None
EXT_RE = re.compile(r'\.(jpe?g|png|gif|webp)$', re.I)
_cls = {'sig': None, 'items': {}}

def setup(private_dir, media_dir, store):
    global HD_DIR, MEDIA_DIR, STORE
    HD_DIR = Path(private_dir) / 'images-hd'; MEDIA_DIR = Path(media_dir); STORE = store

def _classify():
    f = HD_DIR / 'classify.json'
    try: sig = (f.stat().st_mtime_ns, f.stat().st_size)
    except OSError: return {}
    if sig != _cls['sig']:
        try: _cls['items'] = json.loads(f.read_text(encoding='utf-8')).get('items', {})
        except Exception: _cls['items'] = {}
        _cls['sig'] = sig
    return _cls['items']

def _inside(base, p):
    try: base = base.resolve(); p = p.resolve()
    except OSError: return False
    return base in p.parents and p.is_file()

def resolve(mid):
    """-> dict(variant, path, ctype, original file name, ...) or None if the media id is unknown."""
    if STORE is None or HD_DIR is None: return None
    f = STORE.media_file(mid)
    if not f: return None
    name = str(f).replace('\\', '/').rsplit('/', 1)[-1]
    orig = MEDIA_DIR / name
    if not name or not _inside(MEDIA_DIR, orig): return None
    stem = EXT_RE.sub('', name)
    import mimetypes
    info = {'file': name, 'original': '/media/' + mid}
    action = (_classify().get(name) or {}).get('action')
    svg = HD_DIR / (stem + '.svg'); up = HD_DIR / (stem + '@4x.png')
    if action in (None, 'vector') and _inside(HD_DIR, svg):
        info.update(variant='vector', path=svg, ctype='image/svg+xml'); return info
    if action in (None, 'upscale', 'vector') and _inside(HD_DIR, up):
        info.update(variant='hd', path=up, ctype='image/png'); return info
    info.update(variant='original', path=orig, ctype=mimetypes.guess_type(name)[0] or 'application/octet-stream')
    return info

def status(mid):
    r = resolve(mid)
    if not r: return None
    out = {'variant': r['variant'], 'url': ('media-hd/' if r['variant'] != 'original' else 'media/') + mid, 'original': r['original'], 'label': {'vector': 'vector', 'hd': 'HD', 'original': ''}[r['variant']]}
    try:
        from PIL import Image  # optional: sizes are informational only
    except ImportError:
        Image = None
    if r['variant'] == 'hd' and Image is not None:
        try:
            with Image.open(r['path']) as im: out['width'], out['height'] = im.size
        except Exception: pass
    return out

def handle(h, p, g):
    """Returns True if the request was handled."""
    from urllib.parse import unquote
    if p == '/api/media/hd':
        st = status(g('id', ''))
        h.out(200, st or {'variant': 'original', 'url': None, 'label': ''}); return True
    if p.startswith('/media-hd/'):
        r = resolve(unquote(p[len('/media-hd/'):]))
        if not r: h.out(404, {'error': 'not found'}); return True
        extra = (('X-BE-Image-Variant', r['variant']),)
        if r['variant'] == 'vector':   # an SVG opened directly must not run anything or load anything
            extra += (('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; sandbox"),)
        h.out(200, r['path'].read_bytes(), r['ctype'], api=True, extra=extra); return True
    return False
