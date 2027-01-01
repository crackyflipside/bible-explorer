#!/usr/bin/env python3
"""Bible Explorer server: Python stdlib only (login, CSP, NDJSON AI streams, static files only).
Env: BIBLE_HOST / BIBLE_PORT / BIBLE_CONFIG, BIBLE_PASSWORD (optional login; required for any non-loopback host), ESV_API_KEY (optional, ESV column),
BIBLE_OLLAMA_HOST (optional, default config ai.ollama_url), BIBLE_AI_MODEL (optional override). Secrets are never logged, written, or sent to the browser."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from pathlib import Path
import collections, hmac, json, re, mimetypes, os, secrets, sys, threading, time
APP = Path(__file__).resolve().parent; sys.path.insert(0, str(APP))
import tts as TTSMOD   # BE-32
import voicepacks as VPMOD   # BE-50: optional downloadable voice pack
VPMOD.PACKS = VPMOD.VoicePacks()
import store as STOREMOD, esv as ESVMOD, ai as AIMOD, conv as CONVMOD, grok_bridge as GROKMOD, grok_cli as CLIMOD   # BE-43
import consistency as CONSISTMOD   # BE-36: background consistency checker
import i18n as I18NMOD, ait as AITMOD, lang_api as LANGAPI, langpacks as PACKMOD   # BE-47: UI languages, AIT Bible, commentary translation
import library_api as LIBAPI   # GitHub copy: Content Library, document ingest, user relationships (separable modules)

def load_cfg():
    p = Path(os.environ.get('BIBLE_CONFIG', APP / 'config.json')); cfg = json.loads(p.read_text(encoding='utf-8'))
    cfg['host'] = os.environ.get('BIBLE_HOST', cfg.get('host', '127.0.0.1')); cfg['port'] = int(os.environ.get('BIBLE_PORT', cfg.get('port', 8796)))
    for k in ('data_db', 'private_dir'):
        v = os.environ.get('BIBLE_' + k.upper(), cfg[k]); cfg[k] = str(v if os.path.isabs(v) else (APP / v).resolve())
    return cfg
CFG = load_cfg()
ESV_DB = os.environ.get('BIBLE_ESV_DB') or str(Path(CFG['private_dir']) / 'esv.sqlite')          # private ESV Study Bible import (PC only)
MEDIA_DIR = (Path(CFG['private_dir']) / 'esvsb-media').resolve()
import mediahd as MEDIAHD   # BE-33: vector / 4x versions of study-Bible images
ONTO_DB = os.environ.get('BIBLE_ONTOLOGY_DB') or str(Path(CFG['data_db']).parent / 'ontology.sqlite')
ONTO_ESV_DB = os.environ.get('BIBLE_ONTOLOGY_ESV_DB') or str(Path(CFG['private_dir']) / 'ontology-esv.sqlite')   # private ESV-derived ontology (PC only)
if not os.path.isfile(ONTO_ESV_DB) and os.path.isfile(ESV_DB): ONTO_ESV_DB = ESV_DB     # merged private db (esvsb-2.0) also holds the ESV-derived ontology tables
STORE = STOREMOD.Store(CFG['data_db'], ESV_DB, ONTO_DB, ONTO_ESV_DB)
MEDIAHD.setup(CFG['private_dir'], MEDIA_DIR, STORE)   # BE-33
BOOKS = {b['osis']: b for b in STORE.books()}
ESV = ESVMOD.ESV(Path(CFG['private_dir']) / 'esv-cache.sqlite', {k: v['verses'] for k, v in BOOKS.items()})
AI = AIMOD.AI(STORE, CFG)
GROK = GROKMOD.GrokGuard()
CLI = CLIMOD.GrokCliBackend(CFG['private_dir'], audit=GROK)   # BE-43: optional Grok Build CLI backend (never run at startup)
AI.grok_cli = CLI
CONV = CONVMOD.Conversations(Path(CFG['private_dir']) / 'conversations.sqlite')   # saved Ask chats (private, local)
AI.conv = CONV
# --- map (app/geo.py, map work): data/geo.sqlite + tile proxy; optional, never blocks startup ---
try:
    import geo as GEOMOD
    GEO = GEOMOD.Geo(Path(CFG['data_db']).parent / 'geo.sqlite', APP / 'geo_config.json', CFG['private_dir'], STORE, ONTO_ESV_DB); AI.geo = GEO
except Exception as _ex: GEO = None; print('map off:', repr(_ex), flush=True)
# --- reference reader (app/ref.py): public-domain dictionaries (data/reference.sqlite) + on-demand Wikipedia (cached in data-private/wiki-cache.sqlite) ---
try:
    import ref as REFMOD
    REF = REFMOD.Ref(Path(CFG['data_db']).parent / 'reference.sqlite', CFG['private_dir'], APP / 'ref_config.json', Path(CFG['data_db']).parent / 'geo.sqlite'); AI.ref = REF
except Exception as _ex: REF = None; print('reference reader off:', repr(_ex), flush=True)
try:   # BE-27: graphics views data (read-only, open data only)
    import viz as VIZ
except Exception as _ex: VIZ = None; print('viz off:', repr(_ex), flush=True)
# --- contested readings (app/interp.py): interpretations that differ, attributed, with source checks (accuracy review 2026-12-08); inert without onto.interp_index ---
try:
    import interp as INTERPMOD
    AI.interp = INTERPMOD.Interp(STORE)
except Exception as _ex: print('interpretations off:', repr(_ex), flush=True)
I18N = I18NMOD.I18N(CFG['private_dir'], ONTO_DB)
AIT = AITMOD.AIT(CFG['private_dir'], CFG['data_db'], Path(CFG['data_db']).parent / 'commentary.sqlite', Path(CFG['data_db']).parent / 'commentary_i18n.sqlite', AI, I18N)
PACKS = PACKMOD.Packs(CFG['private_dir'], Path(CFG['data_db']).parent, Path(CFG['data_db']).parent / 'commentary.sqlite')
LANGAPI.setup(I18N, AIT, ONTO_DB, PACKS)
AI.i18n = I18N
AI_LOCK = threading.Lock()                    # one local-AI request at a time (10 GB GPU)
LIBAPI.setup(CFG['private_dir'], CFG['data_db'], ONTO_DB)
PASSWORD = os.environ.get('BIBLE_PASSWORD') or ''
SECRET = secrets.token_bytes(32); SESSIONS = {}; ATTEMPTS = collections.defaultdict(collections.deque); ALL_ATTEMPTS = collections.deque()
COOKIE = 'bible_session'; LOGIN_OK = {'/login', '/login.css', '/theme.css'}
CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"

def mint():
    t = secrets.token_urlsafe(24); SESSIONS[t] = time.time() + 12 * 3600
    return t + '.' + hmac.new(SECRET, t.encode(), 'sha256').hexdigest()[:32]
def valid(c):
    t, _, sig = c.partition('.')
    return bool(sig) and hmac.compare_digest(hmac.new(SECRET, t.encode(), 'sha256').hexdigest()[:32], sig) and SESSIONS.get(t, 0) > time.time()

_SPK = {}
def speakers_chapter(book, ch):
    """BE-25b: data/speakers.json -> tags for one chapter, plus sources/coverage metadata."""
    if 'd' not in _SPK:
        import json as _j
        f = Path(__file__).resolve().parent.parent / 'data' / 'speakers.json'
        try: _SPK['d'] = _j.loads(f.read_text(encoding='utf-8'))
        except Exception: _SPK['d'] = None
    d = _SPK['d']
    if not d: return {'available': False, 'v': {}}
    pre = '%s.%d.' % (book, ch)
    return {'available': True, 'meta': d['meta'], 'v': {k: v for k, v in d['v'].items() if k.startswith(pre)}}

class H(BaseHTTPRequestHandler):
    server_version = 'BibleExplorer'; sys_version = ''; protocol_version = 'HTTP/1.1'
    def log_message(self, fmt, *a): sys.stdout.write('%s %s %s\n' % (time.strftime('%H:%M:%S'), self.command, self.path.split('?')[0])); sys.stdout.flush()
    def ip(self):
        peer = self.client_address[0]
        return (self.headers.get('CF-Connecting-IP') or peer).strip()[:64] if peer in ('127.0.0.1', '::1') else peer
    def hdrs(self, api):
        for k, v in (('X-Frame-Options', 'DENY'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', CSP), ('Cache-Control', 'no-store' if api else 'no-cache')): self.send_header(k, v)
    def out(self, code, body, ctype='application/json', api=True, extra=()):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header('Content-Type', ctype + ('; charset=utf-8' if ctype.startswith('text') or 'json' in ctype or 'javascript' in ctype else ''))
        self.send_header('Content-Length', str(len(body))); self.hdrs(api)
        for k, v in extra: self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(body)
    def authed(self):
        if not PASSWORD: return True
        for part in (self.headers.get('Cookie') or '').split(';'):
            k, _, v = part.strip().partition('=')
            if k == COOKIE and valid(v): return True
        return False
    def same_origin(self):
        o = self.headers.get('Origin'); return not o or urlparse(o).netloc == (self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or '')
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        u = urlparse(self.path); p = u.path; q = parse_qs(u.query); g = lambda k, d=None: (q.get(k) or [d])[0]
        if PASSWORD and p not in LOGIN_OK and not self.authed():
            return self.out(401, {'error': 'login required'}) if p.startswith('/api/') else self.out(303, b'', 'text/plain', extra=(('Location', '/login'),))
        try:
            if GEO and (p.startswith('/api/geo/') or p.startswith('/geo/')): return GEO.handle(self, p, g)   # map (app/geo.py)
            if REF and (p.startswith('/api/ref/') or p.startswith('/api/wiki/')): return REF.handle(self, p, g)   # reference reader (app/ref.py)
            if (p.startswith('/api/library') or p.startswith('/api/relations')) and LIBAPI.handle(self, 'GET', p, g): return
            if p.startswith('/api/') and LANGAPI.handle(self, 'GET', p, g): return   # BE-47
            if p == '/api/launcher/browser':
                import launcher_api
                return launcher_api.handle(self, 'GET')
            if p.startswith('/api/'): return self.api(p, g)
            if p.startswith('/media/'): return self.media(p[len('/media/'):])
            if p.startswith('/media-hd/') and MEDIAHD.handle(self, p, g): return   # BE-33
        except ValueError as ex: return self.out(400, {'error': str(ex)})
        except Exception as ex: sys.stdout.write('ERR %s %s\n' % (p, type(ex).__name__)); return self.out(500, {'error': 'server error (%s)' % type(ex).__name__})
        if p in ('/', '/index.html'): return self.static('index.html')
        if p == '/login': return self.static('login.html')
        return self.static(p.lstrip('/'))
    def static(self, rel):
        base = (APP / 'static').resolve(); f = (base / rel).resolve()
        if base not in f.parents and f != base or not f.is_file(): return self.out(404, {'error': 'not found'})
        self.out(200, f.read_bytes(), mimetypes.guess_type(str(f))[0] or 'application/octet-stream', api=False)
    def media(self, mid):
        from urllib.parse import unquote
        f = STORE.media_file(unquote(mid))
        if not f: return self.out(404, {'error': 'not found'})
        fp = (MEDIA_DIR / f).resolve()
        if MEDIA_DIR not in fp.parents or not fp.is_file(): return self.out(404, {'error': 'not found'})
        self.out(200, fp.read_bytes(), mimetypes.guess_type(str(fp))[0] or 'application/octet-stream', api=True)
    def api(self, p, g):
        if p == '/api/meta':
            m = STORE.meta(); m.update({'title': CFG.get('title'), 'esv': ESV.status(), 'esv_local': STORE.esv_meta(), 'ontology': STORE.onto_meta(), 'ontology_private': STORE.has_oesv(), 'default_translations': CFG.get('default_translations'), 'auth': bool(PASSWORD)}); return self.out(200, m)
        if p == '/api/books': return self.out(200, {'books': list(BOOKS.values())})
        if p == '/api/sources': return self.out(200, {'sources': STORE.sources()})
        if p == '/api/passage':
            ids = STORE.resolve(g('ref', ''))
            if not ids: raise ValueError('No verses found for "%s".' % g('ref', ''))
            cap = int(CFG.get('max_verses_per_page', 200)); trunc = len(ids) > cap; ids = ids[:cap]
            trs = [t for t in (g('tr') or ('ESV' if STORE.esv_content_loaded() else 'KJV')).split(',') if t in ('KJV', 'ASV', 'WEB', 'ESV', 'AIT')][:5]   # BE-8: ESV default
            vs = STORE.verses(ids, [t for t in trs if t != 'ESV']); esv = {'requested': 'ESV' in trs}
            titles = {}
            if 'ESV' in trs and STORE.esv_content_loaded():                     # primary: the owner's own ESV Study Bible import (local, private)
                et = STORE.esv_text(ids); titles = STORE.esv_titles(ids)
                for v in vs: v['text']['ESV'] = et.get(v['osis'])
                em = STORE.esv_meta(); esv.update({'ok': True, 'local': True, 'source': em['source'], 'notice': em['notice']})
            elif 'ESV' in trs:                                         # fallback: ESV API slot (capped, needs ESV_API_KEY)
                try:
                    et = ESV.get(ids)
                    for v in vs: v['text']['ESV'] = et.get(v['osis'])
                    esv['ok'] = True
                except ValueError as ex: esv['error'] = str(ex)
            if not esv.get('local'): esv.update({k: ESV.status()[k] for k in ('enabled', 'notice', 'link', 'why_off', 'cached_verses', 'cache_cap')})
            else: esv.update({'enabled': True, 'link': ESVMOD.LINK})
            ait = None
            if 'AIT' in trs:                                     # BE-47: AI Translation, cached per (language = interface language, verse)
                try:
                    lang_ = I18NMOD.norm_code(g('ait_lang') or I18N.settings()['ui_language'])
                    b_, c_ = ids[0].split('.')[0], int(ids[0].split('.')[1])
                    chd = AIT.chapter(lang_, b_, c_)
                    by = {x['osis']: x for x in chd['verses']}
                    for v in vs: v['text']['AIT'] = (by.get(v['osis']) or {}).get('text')
                    ait = {'lang': lang_, 'missing': chd['missing'], 'complete': chd['complete'], 'headings': chd['headings'], 'label': chd['label'], 'book': b_, 'chapter': c_}
                except Exception as ex:
                    ait = {'error': str(ex)}
            names = STORE.divine_names(ids) if g('names') == '1' else None
            b = ids[0].split('.')[0]
            return self.out(200, {'ref': g('ref'), 'book': BOOKS[b], 'verses': vs, 'translations': trs, 'truncated': trunc, 'esv': esv, 'names': names, 'names_source': 'src:stepbible-tahot' if names is not None else None, 'titles': titles, 'ait': ait,
                    'names_eq_sources': (lambda e: {'sources': e.get('sources', {}), 'psalm_numbering_note': e.get('psalm_numbering_note', '')})(STORE.divine_equivalents()) if names is not None else None})   # BE-13
        if p == '/api/notes': return self.out(200, {'osis': g('osis', ''), 'notes': STORE.notes_for(g('osis', '')), 'label': "ESV Study Bible note: Crossway's interpretation", 'available': STORE.esv_content_loaded()})
        if p == '/api/media':
            ids = STORE.resolve(g('ref', '')) if g('ref') else [g('osis', '')]
            return self.out(200, {'items': STORE.media_for(ids), 'available': STORE.esv_content_loaded()})
        if p == '/api/media/hd': return MEDIAHD.handle(self, p, g)   # BE-33
        if p == '/api/media/search': return self.out(200, {'items': STORE.media_search(g('q', ''), g('kind') or None, min(int(g('limit', 60)), 400)), 'available': STORE.esv_content_loaded()})
        if p == '/api/ontology/passage':
            ids = STORE.resolve(g('ref', '')) if g('ref') else [g('osis', '')]
            return self.out(200, dict(STORE.onto_passage(ids[:60]), label='Entities are from open data (Theographic, OpenBible) and Grok extraction; study-Bible passages are Crossway outline headings. Interpretation, not Scripture.'))
        if p == '/api/interp':                       # one tagged object/edge/verse: status, readings (tradition, position, key verses), sources with checked state
            d = STORE.interp_detail(g('id', '')); return self.out(200 if d else 404, d or {'error': 'not tagged'})
        if p == '/api/interp/passage':               # tagged verses of a passage, for the reader badges
            ids = STORE.resolve(g('ref', '')) if g('ref') else [g('osis', '')]
            return self.out(200, STORE.interp_passage(ids[:200]))
        if p == '/api/ontology/object':
            o = STORE.onto_object(g('id', '')); return self.out(200 if o else 404, o or {'error': 'unknown id'})
        if p == '/api/consistency': return self.out(200, CONSIST.status())   # BE-36
        if p == '/api/consistency/findings':         # BE-36: classified findings + fix tickets, grouped
            if not CONSIST.findings: return self.out(200, {'error': 'findings store unavailable'})
            return self.out(200, CONSIST.findings.view(g('group', 'error_class')))
        if p == '/api/update-status':                  # written by pc\BibleExplorer.ps1 when it installs or rejects a signed update
            f = APP.parent / 'logs' / 'update-status.json'; v = APP.parent / 'VERSION.json'
            st = json.loads(f.read_text(encoding='utf-8-sig')) if f.is_file() else None
            ver = json.loads(v.read_text(encoding='utf-8-sig')) if v.is_file() else None
            return self.out(200, {'status': st, 'installed': ver})
        if p == '/api/articles': return self.out(200, {'items': STORE.articles(g('book')), 'available': STORE.esv_content_loaded(), 'label': "ESV Study Bible article: Crossway's interpretation"})
        if p == '/api/article':
            a = STORE.article(g('id', ''))
            if not a: return self.out(404, {'error': 'not found'})
            return self.out(200, {'article': a, 'label': "ESV Study Bible article: Crossway's interpretation"})
        if p == '/api/articles/search': return self.out(200, {'items': STORE.article_search(g('q', ''))})
        if p == '/api/conversations': return self.out(200, {'items': CONV.list()})
        if p == '/api/ai/scope/options':             # + Context picker: quick picks for the open chapter, groups, book list
            op = g('open') or ''
            try: picks = AI.scopes.quick_picks(op)
            except Exception as ex: picks = []
            return self.out(200, {'picks': picks, 'books': [{'osis': b['osis'], 'name': b['name'], 'chapters': b['chapters'], 'testament': b['testament']} for b in STORE.books()]})
        if p == '/api/ai/scope/resolve':             # typed refs -> chips ({spec,label,verses}); ?refs=Romans 9-11;Hebrews&open=Rom.9
            raw = [x for x in re.split(r'[;]', g('refs', '')) if x.strip()]
            sc = AI.scopes.build({'items': raw, 'mode': g('mode', 'add')}, g('open') or None) or {'items': [], 'errors': []}
            return self.out(200, {'items': sc['items'], 'errors': sc.get('errors') or [], 'notes': sc.get('notes') or [], 'verses': len(sc.get('ids') or [])})
        if p == '/api/conversation':
            c = CONV.get(g('id', '')); return self.out(200 if c else 404, c or {'error': 'unknown conversation'})
        if p == '/api/ontology/meta': return self.out(200, {'ontology': STORE.onto_meta()})
        if p == '/api/ontology/rows': return self.out(200, {'rows': STORE.onto_rows(g('table', ''), g('limit', 50), g('offset', 0))})
        if p == '/api/xrefs': return self.out(200, STORE.xrefs(g('osis', ''), int(g('min_votes', 0)), min(int(g('limit', 40)), 200), g('tr') if g('tr') in ('KJV', 'WEB', 'ASV', 'ESV') else None))   # BE-8: ESV default, KJV fallback
        if p == '/api/words': return self.out(200, STORE.words(g('osis', '')))
        if p == '/api/persons':                      # BE-26e: person lookup for the family graph
            q = (g('q', '') or '').strip()
            rows = STORE.q("select id, label from onto.object where type='Person' and label like ? order by length(label) limit 30", q + '%') if q and STORE.has_onto() else []
            return self.out(200, {'items': [dict(r) for r in rows]})
        if p == '/api/commentary': return self.out(200, STORE.commentary(g('osis', ''), source_id=g('source', ''), book=g('book', ''), chapter=int(g('chapter', '0') or 0)))   # BE-26b / BE-45
        if p == '/api/commentary/search': return self.out(200, {'items': STORE.commentary_search(g('q', ''))})   # BE-26b
        if p == '/api/map/verses':                   # BE-29: verses (osis, comma list or refs) -> osis ids, for map filters from scopes/search results
            out = []
            for part in [x.strip() for x in (g('refs', '') or '').split(';') if x.strip()]:
                if re.fullmatch(r'[1-3A-Za-z]+\.\d+\.\d+', part) and STORE.q('select 1 from verse where osis=?', part): out.append(part); continue   # osis id
                try: out += STORE.resolve(part)
                except Exception: pass
            ids = list(dict.fromkeys(out)); places = []; geo = globals().get('GEO')
            if ids and geo is not None:
                for i in range(0, len(ids), 800):
                    ch = ids[i:i + 800]
                    places += [r['place_id'] for r in geo.q('select distinct place_id from place_verse where osis in (%s)' % ','.join('?' * len(ch)), *ch)]
            return self.out(200, {'ids': ids, 'places': list(dict.fromkeys(places))})
        if p.startswith('/api/viz/') and VIZ: st_, d_ = VIZ.handle(p, g); return self.out(st_, d_)   # BE-27 graphics views (app/viz.py)
        if p == '/api/timeline': return self.out(200, STORE.timeline())   # BE-26d
        if p == '/api/timeline/passage': return self.out(200, STORE.timeline_passage(g('book', ''), int(g('chapter', '1') or 1)))   # BE-45 Bridge 6
        if p == '/api/family': return self.out(200, STORE.family(g('id', '')))   # BE-26e
        if p == '/api/notes/search': return self.out(200, {'items': STORE.note_search(g('q', '')), 'label': 'ESV Study Bible notes (private copy)'})   # BE-26c
        if p == '/api/speakers': return self.out(200, speakers_chapter(g('book', ''), int(g('chapter', '1') or 1)))   # BE-25b: speaker tags (WEB wj markup + provisional rule pass)
        if p == '/api/variants': return self.out(200, STORE.variants(g('osis', '')))   # BE-24
        if p == '/api/variants/chapter': return self.out(200, STORE.variants_chapter(g('book', ''), int(g('chapter', '1') or 1)))   # BE-24
        if p == '/api/tts/status': return self.out(200, TTSMOD.engines())   # BE-32: optional bundled voices
        if p == '/api/tts/pack':   # BE-50: optional downloadable voice pack
            import voicepacks as VPMOD
            return self.out(200, VPMOD.PACKS.status())
        if p == '/api/tts/speak':                    # BE-32: alternate-language text -> wav (local only)
            lang = g('lang', ''); text = g('text', '')
            try: speed = float(g('speed', '0.85'))
            except ValueError: speed = 0.85
            data, eng = TTSMOD.synth(lang, text, speed)
            if data is None: return self.out(404, {'error': eng})
            return self.out(200, data, 'audio/wav', extra=(('X-TTS-Engine', eng),))
        if p == '/api/alt': return self.out(200, STORE.alt(g('osis', ''), g('lang', '')))   # BE-13p2: Alternate language pane
        if p == '/api/alt/notes': return self.out(200, {'notes': STORE.alt_notes(g('book', ''), g('chapter', '0') or 0)})
        if p == '/api/vtext':                          # BE-8: verse text for hover previews (ESV, KJV fallback); one verse or a short range
            ids = STORE.resolve(g('osis', ''))[:6]
            pt = STORE.preferred_texts(ids) if g('tr') not in ('KJV', 'WEB', 'ASV') else {v['osis']: (v['text'].get(g('tr'), ''), g('tr')) for v in STORE.verses(ids, [g('tr')])}
            return self.out(200, {'items': [{'osis': o, 'ref': STOREMOD.refs.label(o), 'text': pt[o][0], 'translation': pt[o][1]} for o in ids if o in pt]})
        if p == '/api/search':                       # BE-25: Hebrew/Greek script, transliteration (tr:...) or Strong's number
            oh, om = STORE.orig_search(g('q', ''), min(int(g('limit', 30)), 200))
            if oh is not None: return self.out(200, {'hits': oh, 'orig': om})
        if p == '/api/search' and g('tr', 'ESV' if STORE.esv_content_loaded() else 'KJV') == 'ESV' and STORE.esv_content_loaded(): return self.out(200, {'hits': STORE.esv_search(g('q', ''), min(int(g('limit', 30)), 100))})   # BE-8: ESV default
        if p == '/api/search': return self.out(200, {'hits': STORE.search(g('q', ''), g('tr', 'KJV') if g('tr') in ('KJV', 'WEB', 'ASV') else 'KJV', min(int(g('limit', 30)), 100))})
        if p == '/api/ai/status': return self.out(200, dict(AI.status(), esv=ESV.status()['enabled']))
        if p == '/api/grok/session':
            try: return self.out(200, GROK.issue_session(self.headers, client_ip=self.client_address[0]))
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
        if p == '/api/grok/status':
            try:
                GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=False)
                return self.out(200, dict(CLI.status(), invariants={
                    'loopback_only': True, 'zero_inbound_tunnels': True, 'ephemeral_256bit_session_token': True,
                    'browser_memory_only_token': True, 'single_use_turn_nonce': True, 'no_api_key': True,
                    'shell_false_argument_list': True, 'never_always_approve': True, 'hard_timeout': True,
                    'in_memory_audit_ring_buffer': True}, audit_cap=GROKMOD.AUDIT_CAP))
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
        if p == '/api/ai/backend':                   # BE-43: backend setting + CLI file-existence status (never runs the CLI)
            try:
                GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=False)
                return self.out(200, CLI.status())
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
        if p == '/api/grok/audit':
            try:
                GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=True)
                return self.out(200, GROK.audit_entries(limit=int(g('limit', '100') or 100)))
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
        if p == '/api/esv-extras': return self.out(200, STORE.esv_extras(g('book', ''), int(g('chapter', '1') or 1)))   # BE-25 (private ESV headings/footnotes/xref markers)
        if p == '/api/study': return self.out(200, study_read())   # BE-25: personal notes, highlights, bookmarks, tags, history (data-private/study.json)
        if p == '/api/concordance': return self.out(200, STORE.concordance(g('strong', ''), int(g('limit', '400') or 400)))   # BE-25
        if p == '/api/view-state': return self.out(200, view_state_read())   # BE-22: last view, saved on the drive (data-private/view-state.json)
        if p == '/api/ai/ps': return self.out(200, AI.ps_payload())   # BE-21: read-only view of Ollama /api/ps (which models are loaded, GPU/CPU split)
        if p == '/api/ai/models': return self.out(200, AI.models_payload())   # BE-16: installed chat models + per-surface defaults, for the model dropdowns
        return self.out(404, {'error': 'unknown api'})
    def body(self, max_n=64 * 1024):
        n = int(self.headers.get('Content-Length') or 0)
        if n > max_n: raise ValueError('request too large')
        return self.rfile.read(n)
    def do_POST(self):
        p = urlparse(self.path).path
        if not self.same_origin(): return self.out(403, {'error': 'cross-origin'})
        if p == '/login': return self.login()
        if PASSWORD and not self.authed(): return self.out(401, {'error': 'login required'})
        if p == '/logout': return self.out(303, b'', 'text/plain', extra=(('Location', '/login'), ('Set-Cookie', COOKIE + '=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict')))
        if p.startswith('/api/library') or p.startswith('/api/relations'):
            u_ = urlparse(self.path); q_ = parse_qs(u_.query)
            if LIBAPI.handle(self, 'POST', p, lambda k, dd=None: (q_.get(k) or [dd])[0]): return
        if p == '/api/study':                        # BE-25
            try: d = json.loads(self.body(max_n=2 * 1024 * 1024) or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            if not isinstance(d, dict): return self.out(400, {'error': 'bad study data'})
            return self.out(200, {'ok': study_write(d)})
        if p.startswith('/api/tts/pack/'):           # BE-50: voice pack download (on click) / local zip install / remove
            import voicepacks as VPMOD
            try:
                if p == '/api/tts/pack/install':
                    d = json.loads(self.body() or b'{}')
                    return self.out(200, VPMOD.PACKS.install(d.get('id') if isinstance(d, dict) else None))
                if p == '/api/tts/pack/install-file':
                    return self.out(200, VPMOD.PACKS.install_bytes(self.body(max_n=VPMOD.MAX_PACK_BYTES)))
                if p == '/api/tts/pack/remove':
                    return self.out(200, VPMOD.PACKS.remove())
                return self.out(404, {'error': 'unknown voice pack route'})
            except ValueError as ex:
                return self.out(400, {'error': str(ex)})
            except Exception as ex:
                return self.out(500, {'error': 'voice pack failed (%s)' % type(ex).__name__})
        if p == '/api/launcher/browser':             # browser choice of the Windows launcher
            import launcher_api
            return launcher_api.handle(self, 'POST')
        if p.startswith('/api/i18n') or p.startswith('/api/ait') or p.startswith('/api/commentary/i18n') or p.startswith('/api/langpacks'):   # BE-47
            return LANGAPI.handle(self, 'POST', p, lambda k, d=None: d)
        if p == '/api/consistency/runtime':          # BE-36: the page reports panel/passage disagreements
            try: d = json.loads(self.body(max_n=16 * 1024) or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            return self.out(200, {'ok': CONSIST.report_runtime(d)})
        if p == '/api/view-state':                   # BE-22
            try: d = json.loads(self.body(max_n=64 * 1024) or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            if not isinstance(d, dict): return self.out(400, {'error': 'bad state'})
            return self.out(200, {'ok': view_state_write(d)})
        if p == '/api/conversations/scope':          # save the context filter for a conversation (conversations.sqlite, private)
            try: d = json.loads(self.body() or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            cid = str(d.get('id') or '')
            if not CONV.exists(cid): return self.out(404, {'error': 'unknown conversation'})
            CONV.set_scope(cid, AI.scopes.normalize(d.get('scope'))); return self.out(200, {'ok': True, 'scope': CONV.get_scope(cid)})
        if p == '/api/conversations/delete':
            try: d = json.loads(self.body() or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            CONV.delete(str(d.get('id') or '')); return self.out(200, {'ok': True})
        if p == '/api/ai/backend':                   # BE-43: save backend (local | grok_cli) and CLI path; session token required
            try: GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=True)
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
            try: d = json.loads(self.body(max_n=4096) or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            if not isinstance(d, dict): return self.out(400, {'error': 'bad settings'})
            try: CLI.save_settings(d)
            except ValueError as ex: return self.out(400, {'error': str(ex)})
            return self.out(200, dict(CLI.status(), ok=True))
        if p == '/api/ai/backend/test':              # BE-43: Test button -> exactly one tiny CLI request; session token + single-use nonce
            try:
                GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=True)
                GROK.consume_turn_nonce(self.headers.get('X-BE-Turn-Nonce'))
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
            return self.out(200, CLI.test())
        if p == '/api/grok/turn-nonce':
            try: return self.out(200, GROK.issue_turn_nonce(self.headers, client_ip=self.client_address[0]))
            except GROKMOD.GrokSecurityError as ex: return self.out(ex.status_code, {'error': str(ex)})
        if p in ('/api/ai/ask', '/api/ai/help'):
            try: d = json.loads(self.body() or b'{}')
            except ValueError: return self.out(400, {'error': 'bad json'})
            if CLI.backend() == 'grok_cli':          # BE-43: Grok CLI turns are user-initiated: session token + single-use nonce
                try:
                    GROK.check_request_guards(self.headers, client_ip=self.client_address[0], require_session=True)
                    _nonce = self.headers.get('X-BE-Turn-Nonce') or (d.get('turn_nonce') if isinstance(d, dict) else None)
                    GROK.consume_turn_nonce(_nonce)
                except GROKMOD.GrokSecurityError as ex:
                    return self.out(ex.status_code, {'error': str(ex)})
            return self.stream(d, AI.ask if p.endswith('ask') else AI.help)
        return self.out(404, {'error': 'unknown'})
    def stream(self, d, fn):
        self.send_response(200); self.send_header('Content-Type', 'application/x-ndjson; charset=utf-8'); self.hdrs(True); self.send_header('Connection', 'close'); self.end_headers()
        gone = [False]
        def emit(ev):
            if gone[0]: return
            try: self.wfile.write((json.dumps(ev, ensure_ascii=False) + '\n').encode()); self.wfile.flush()
            except OSError: gone[0] = True
        if not AI_LOCK.acquire(timeout=120): emit({'t': 'error', 'error': 'Another local-AI request is still running. Try again shortly.'}); return
        try: fn(d, emit, lambda: gone[0])
        except ValueError as ex: emit({'t': 'error', 'error': str(ex)})
        except Exception as ex: emit({'t': 'error', 'error': 'AI failed (%s). Is Ollama running?' % type(ex).__name__})
        finally: AI_LOCK.release(); self.close_connection = True
    def login(self):
        now = time.time(); ip = self.ip(); a = ATTEMPTS[ip]
        while a and now - a[0] > 60: a.popleft()
        while ALL_ATTEMPTS and now - ALL_ATTEMPTS[0] > 60: ALL_ATTEMPTS.popleft()
        if len(a) >= int(CFG.get('login_per_ip_per_min', 5)) or len(ALL_ATTEMPTS) >= int(CFG.get('login_global_per_min', 30)): return self.out(429, 'Too many tries; wait a minute.', 'text/plain')
        a.append(now); ALL_ATTEMPTS.append(now)
        pw = parse_qs(self.body(4096).decode('utf-8', 'replace')).get('password', [''])[0]
        if PASSWORD and hmac.compare_digest(pw.encode(), PASSWORD.encode()):
            sec = '; Secure' if self.headers.get('X-Forwarded-Proto') == 'https' else ''
            return self.out(303, b'', 'text/plain', extra=(('Location', '/'), ('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200%s' % (COOKIE, mint(), sec))))
        return self.out(303, b'', 'text/plain', extra=(('Location', '/login?bad=1'),))

# ---- BE-22: last-view state (small JSON in data-private, which stays on the drive and is protected from updates)
VIEW_STATE = Path(CFG['private_dir']) / 'view-state.json'
VIEW_LOCK = threading.Lock()
def view_state_read():
    try:
        d = json.loads(VIEW_STATE.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception: return {}
def view_state_write(d):
    try:
        with VIEW_LOCK:
            VIEW_STATE.parent.mkdir(parents=True, exist_ok=True)
            tmp = VIEW_STATE.with_suffix('.json.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, VIEW_STATE)
        return True
    except Exception: return False

# ---- BE-25: personal study data (verse notes, highlights, bookmarks, tagged lists, recent passages). Private JSON in data-private (protected from updates, part of backups).
STUDY = Path(CFG['private_dir']) / 'study.json'
def study_read():
    try:
        d = json.loads(STUDY.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception: return {}
def study_write(d):
    keep = {k: d[k] for k in ('notes', 'highlights', 'bookmarks', 'tags', 'history', 'layouts', 'prefs', 'version') if k in d}
    try:
        with VIEW_LOCK:
            STUDY.parent.mkdir(parents=True, exist_ok=True)
            if STUDY.is_file(): os.replace(STUDY, STUDY.with_suffix('.json.bak'))
            tmp = STUDY.with_suffix('.json.tmp'); tmp.write_text(json.dumps(keep, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, STUDY)
        return True
    except Exception: return False

def main():
    if CFG['host'] not in ('127.0.0.1', 'localhost', '::1') and not PASSWORD: sys.exit('Refusing to listen on %s without BIBLE_PASSWORD.' % CFG['host'])
    s = ThreadingHTTPServer((CFG['host'], CFG['port']), H); s.daemon_threads = True
    print('Bible Explorer on http://%s:%d  (auth %s, ESV %s, ESV Study Bible db %s, ontology db %s, AI %s model %s)' % (CFG['host'], CFG['port'], 'on' if PASSWORD else 'off (loopback only)', 'on' if ESV.enabled() else 'off', 'loaded' if STORE.has_esv() else 'none', 'loaded' if STORE.has_onto() else 'none', AI.url(), AI.model()), flush=True)
    s.serve_forever()
# --- BE-36: background consistency checker (data links + runtime panel agreement). Low priority daemon thread; logs/consistency.log ---
CONSIST = CONSISTMOD.Checker(APP.parent, APP.parent / 'logs', [CFG['data_db'], Path(CFG['data_db']).parent / 'ontology.sqlite', ESV_DB, ONTO_ESV_DB,
           Path(CFG['data_db']).parent / 'alt.sqlite', Path(CFG['data_db']).parent / 'reference.sqlite', Path(CFG['data_db']).parent / 'geo.sqlite', Path(CFG['data_db']).parent / 'commentary.sqlite'],
           findings_path=Path(CFG['private_dir']) / 'findings.sqlite')
if os.environ.get('BIBLE_CONSISTENCY', '1') != '0': CONSIST.start()

if __name__ == '__main__': main()
