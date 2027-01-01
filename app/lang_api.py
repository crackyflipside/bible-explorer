"""BE-47: HTTP routes for UI languages, translations tool, command palette data, AIT Bible and commentary translation.
handle(h, method, path, g) returns True if the request was handled. h is the server request handler (h.out, h.body)."""
import json, sqlite3
from pathlib import Path
import i18n as I18NMOD

I18N = None
AIT = None
PACKS = None
ONTO = None


def setup(i18n, ait, onto_db, packs=None):
    global I18N, AIT, ONTO, PACKS
    PACKS = packs
    I18N, AIT, ONTO = i18n, ait, onto_db


def _body(h, max_n=4 * 1024 * 1024):
    try:
        d = json.loads(h.body(max_n=max_n) or b'{}')
    except TypeError:
        d = json.loads(h.body() or b'{}')
    if not isinstance(d, dict): raise ValueError('bad json')
    return d


def ui_index(lang):
    if not ONTO or not Path(ONTO).is_file(): return []
    c = sqlite3.connect('file:%s?mode=ro' % ONTO, uri=True); c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute('select id, kind, label, description, selector, screen, open_steps from ui_node where deprecated_to is null order by kind desc, id')]
    al = {}
    try:
        for r in c.execute('select alias, ui_id from ui_alias'): al.setdefault(r['ui_id'], []).append(r['alias'])
    except sqlite3.Error:
        pass
    c.close()
    cat = I18N.catalog(lang)['strings'] if lang != 'en' else {}
    en = I18N.english()
    for r in rows:
        k = 'ui:' + r['id']
        r['label_en'] = en.get(k, r['label'])
        r['label_localized'] = cat.get(k) or r['label_en']
        r['aliases'] = al.get(r['id'], [])
        r['open_steps'] = json.loads(r['open_steps'] or '[]')
    return rows


def data_labels(lang, q='', limit=200, offset=0, only_missing=False):
    c = sqlite3.connect('file:%s?mode=ro' % ONTO, uri=True); c.row_factory = sqlite3.Row
    types = ('Person', 'Place', 'Event', 'Theme', 'Group', 'DivineName', 'Covenant', 'Prophecy')
    sql = "select id, type, label from object where type in (%s)" % ','.join('?' * len(types))
    args = list(types)
    if q:
        sql += " and label like ?"; args.append('%' + q + '%')
    sql += " order by type, label"
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    loc = I18N.labels(lang); drafts = I18N.label_drafts(lang)
    for r in rows:
        r['localized'] = loc.get(r['id']); r['draft'] = (drafts.get(r['id']) or {}).get('text')
    if only_missing: rows = [r for r in rows if not r['localized']]
    return {'total': len(rows), 'items': rows[offset:offset + limit], 'lang': lang}


def draft_strings(lang, limit=40):
    keys = [k for k in I18N.untranslated(lang) if k not in I18N.drafts(lang)][:limit]
    if not keys: return {'ok': True, 'drafted': 0, 'remaining': 0}
    name = I18N.language_name(lang)
    items = {str(i): k for i, k in enumerate(keys)}
    msgs = [{'role': 'system', 'content': 'You translate user-interface labels of a Bible study app from English into %s (%s). Keep placeholders, symbols and keyboard keys. '
             'Use conventional Bible book names in the target language. Reply with JSON only: an object mapping each number to the translation.' % (name, lang)},
            {'role': 'user', 'content': json.dumps(items, ensure_ascii=False)}]
    txt, model = AIT.call_model(msgs, max_tokens=3000)
    data = AIT.parse_json(txt)
    out = {}
    for i, k in items.items():
        v = data.get(i)
        if isinstance(v, str) and v.strip(): out[k] = v
    n = I18N.save_drafts(lang, out, model)
    return {'ok': True, 'drafted': n, 'model': model, 'remaining': len([k for k in I18N.untranslated(lang) if k not in I18N.drafts(lang)])}


def draft_labels(lang, limit=40):
    rows = data_labels(lang, limit=100000, only_missing=True)['items']
    drafts = I18N.label_drafts(lang)
    rows = [r for r in rows if r['id'] not in drafts][:limit]
    if not rows: return {'ok': True, 'drafted': 0}
    name = I18N.language_name(lang)
    items = {r['id']: r['label'] for r in rows}
    msgs = [{'role': 'system', 'content': 'Give the conventional %s (%s) form of each Bible person, place, event or theme name. Reply with JSON only: an object mapping each id to the name.' % (name, lang)},
            {'role': 'user', 'content': json.dumps(items, ensure_ascii=False)}]
    txt, model = AIT.call_model(msgs, max_tokens=3000)
    data = AIT.parse_json(txt)
    n = 0
    for oid in items:
        v = data.get(oid)
        if isinstance(v, str) and v.strip():
            I18N.set_label(lang, oid, v, status='draft'); n += 1
    return {'ok': True, 'drafted': n, 'model': model}


def handle(h, method, path, g):
    if not (path.startswith('/api/i18n') or path.startswith('/api/ait') or path.startswith('/api/commentary/i18n') or path == '/api/ui/index' or path.startswith('/api/langpacks')):
        return False
    try:
        if method == 'GET':
            if path == '/api/i18n/languages':
                h.out(200, {'languages': I18N.languages(), 'settings': I18N.settings()}); return True
            if path == '/api/i18n/settings':
                h.out(200, I18N.settings()); return True
            if path == '/api/i18n/catalog':
                lang = I18NMOD.norm_code(g('lang', 'en') or 'en')
                c = I18N.catalog(lang)
                c['label_english'] = _label_english() if lang != 'en' else {}
                h.out(200, c); return True
            if path == '/api/i18n/export':
                lang = I18NMOD.norm_code(g('lang', 'en') or 'en')
                h.out(200, I18N.export(lang)); return True
            if path == '/api/i18n/status':
                lang = I18NMOD.norm_code(g('lang', 'es') or 'es')
                en = I18N.english(); cat = I18N.catalog(lang)
                un = I18N.untranslated(lang)
                h.out(200, {'lang': lang, 'total': len(en), 'translated': len(en) - len(un), 'untranslated': un[:2000], 'drafts': len(cat['drafts']),
                            'overrides': len(I18N.overrides(lang))}); return True
            if path == '/api/i18n/labels':
                lang = I18NMOD.norm_code(g('lang', 'es') or 'es')
                h.out(200, data_labels(lang, g('q', '') or '', min(int(g('limit', 200) or 200), 1000), int(g('offset', 0) or 0), g('missing') == '1')); return True
            if path == '/api/ui/index':
                lang = I18NMOD.norm_code(g('lang', I18N.settings()['ui_language']) or 'en')
                h.out(200, {'lang': lang, 'items': ui_index(lang)}); return True
            if path == '/api/ait/chapter':
                lang = I18NMOD.norm_code(g('lang') or I18N.settings()['ui_language'])
                h.out(200, AIT.chapter(lang, g('book', 'John'), int(g('chapter', 1) or 1))); return True
            if path == '/api/ait/verse':
                lang = I18NMOD.norm_code(g('lang') or I18N.settings()['ui_language'])
                h.out(200, AIT.verse_detail(lang, g('osis', ''))); return True
            if path == '/api/ait/profile':
                lang = I18NMOD.norm_code(g('lang') or I18N.settings()['ui_language'])
                h.out(200, AIT.profile(lang)); return True
            if path == '/api/ait/batch':
                h.out(200, AIT.batch_status()); return True
            if path == '/api/langpacks':
                h.out(200, dict(PACKS.installed(), manifest_url=PACKS.manifest_url(), progress=PACKS.progress)); return True
            if path == '/api/langpacks/manifest':
                h.out(200, dict(PACKS.manifest(), **PACKS.installed())); return True
            if path == '/api/commentary/i18n':
                lang = I18NMOD.norm_code(g('lang') or I18N.settings()['ui_language'])
                ids = [int(x) for x in (g('ids', '') or '').split(',') if x.strip().isdigit()][:100]
                h.out(200, {'lang': lang, 'items': {str(k): v for k, v in AIT.commentary_lookup(ids, lang).items()}}); return True
            h.out(404, {'error': 'unknown'}); return True
        # POST
        d = _body(h)
        if path == '/api/i18n/settings':
            h.out(200, I18N.save_settings(d)); return True
        if path == '/api/i18n/language/add':
            h.out(200, I18N.add_language(d.get('code'), d.get('name'), d.get('native_name'))); return True
        if path == '/api/i18n/override':
            h.out(200, I18N.set_override(d.get('lang'), d.get('key'), d.get('value'))); return True
        if path == '/api/i18n/drafts/accept':
            h.out(200, I18N.accept_drafts(d.get('lang'), d.get('keys'))); return True
        if path == '/api/i18n/drafts/discard':
            h.out(200, I18N.discard_drafts(d.get('lang'), d.get('keys'))); return True
        if path == '/api/i18n/draft':
            h.out(200, draft_strings(I18NMOD.norm_code(d.get('lang')), min(int(d.get('limit') or 40), 80))); return True
        if path == '/api/i18n/import':
            h.out(200, I18N.import_catalog(d.get('lang'), d.get('catalog') or {})); return True
        if path == '/api/i18n/labels/set':
            h.out(200, I18N.set_label(d.get('lang'), d.get('id'), d.get('text'), d.get('status', 'accepted'))); return True
        if path == '/api/i18n/labels/draft':
            h.out(200, draft_labels(I18NMOD.norm_code(d.get('lang')), min(int(d.get('limit') or 40), 80))); return True
        if path == '/api/i18n/labels/accept':
            h.out(200, I18N.accept_label_drafts(d.get('lang'), d.get('ids'))); return True
        if path == '/api/ait/generate':
            lang = I18NMOD.norm_code(d.get('lang') or I18N.settings()['ui_language'])
            h.out(200, AIT.generate_chapter(lang, str(d.get('book')), int(d.get('chapter')), bool(d.get('force')))); return True
        if path == '/api/ait/profile':
            h.out(200, AIT.save_profile(I18NMOD.norm_code(d.get('lang')), d.get('style_guide', ''))); return True
        if path == '/api/ait/glossary':
            h.out(200, AIT.set_glossary(I18NMOD.norm_code(d.get('lang')), d.get('strong'), d.get('term'), d.get('locked'), bool(d.get('delete')))); return True
        if path == '/api/ait/batch':
            a = d.get('action', 'start')
            if a == 'start': h.out(200, AIT.start_batch(I18NMOD.norm_code(d.get('lang') or I18N.settings()['ui_language']), d.get('books'), d.get('limit')))
            else: h.out(200, AIT.batch_control(a))
            return True
        if path == '/api/langpacks/manifest-url':
            h.out(200, {'manifest_url': PACKS.set_manifest_url(d.get('url'))}); return True
        if path == '/api/langpacks/install':
            h.out(200, PACKS.install(I18NMOD.norm_code(d.get('lang')))); return True
        if path == '/api/langpacks/uninstall':
            h.out(200, PACKS.uninstall(I18NMOD.norm_code(d.get('lang')))); return True
        if path == '/api/commentary/i18n/translate':
            lang = I18NMOD.norm_code(d.get('lang') or I18N.settings()['ui_language'])
            h.out(200, AIT.translate_commentary([int(x) for x in d.get('ids') or []][:20], lang)); return True
        h.out(404, {'error': 'unknown'}); return True
    except ValueError as ex:
        h.out(400, {'error': str(ex)}); return True


_LABELS = None
def _label_english():
    global _LABELS
    if _LABELS is None:
        _LABELS = {}
        try:
            c = sqlite3.connect('file:%s?mode=ro' % ONTO, uri=True)
            for i, lab in c.execute("select id, label from object where type in ('Person','Place','Event','Theme','Group','DivineName','Covenant','Prophecy')"):
                if lab: _LABELS[i] = lab
            c.close()
        except sqlite3.Error:
            pass
    return _LABELS
