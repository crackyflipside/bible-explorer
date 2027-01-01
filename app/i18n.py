"""BE-47: interface languages, UI string catalogs, user overrides, data display names, AI output language.

Files
  app/locale/languages.json      curated language list (code, English name, native name, dir)
  app/locale/en.json             English catalog: every UI string keyed by its English source text, plus "ui:<ui id>" keys
                                 for the UI index labels (screens and controls)
  app/locale/<lang>.json         shipped translations (es is the first full translation)
  app/locale/books.<lang>.json   book display names for UI labels only (verse text is never changed)
  app/locale/labels.<lang>.json  shipped localized display names for ontology objects (people, places, events, themes ...)
  <private>/i18n/settings.json   {"ui_language": "en", "output_language": "same"}
  <private>/i18n/custom/<lang>.json     user-made catalogs (copy of English, then edited)
  <private>/i18n/overrides/<lang>.json  user overrides on top of a shipped catalog
  <private>/i18n/drafts/<lang>.json     machine drafts not yet accepted: {key: {"text": ..., "model": ..., "at": ...}}
  <private>/i18n/labels/<lang>.json     user display-name overrides/drafts for ontology objects

No Bible text is stored in catalogs. ESV text never goes into catalogs, drafts or exports.
"""
import json, os, re, threading, time
from pathlib import Path

APP = Path(__file__).resolve().parent
LOCALE = APP / 'locale'
BCP47 = re.compile(r'^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$')
RTL_BASE = {'ar', 'he', 'fa', 'ur', 'ps', 'yi', 'dv', 'ckb', 'sd', 'ug'}
_lock = threading.RLock()


def _read(p, default):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _write(p, data):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')
    os.replace(tmp, p)


def norm_code(code):
    code = str(code or '').strip()
    if not BCP47.match(code) or len(code) > 35:
        raise ValueError('Not a valid language code (use a BCP-47 code such as "es", "pt-BR" or "zh-Hant").')
    parts = code.split('-')
    out = [parts[0].lower()]
    for x in parts[1:]:
        out.append(x.title() if len(x) == 4 and x.isalpha() else (x.upper() if len(x) == 2 and x.isalpha() else x.lower()))
    return '-'.join(out)


def is_rtl(code):
    return str(code or '').split('-')[0].lower() in RTL_BASE


class I18N:
    def __init__(self, private_dir, ontology_db=None):
        self.dir = Path(private_dir) / 'i18n'
        self.onto = ontology_db

    # ---------- languages ----------
    def languages(self):
        langs = _read(LOCALE / 'languages.json', [])
        known = {l['code'] for l in langs}
        out = [dict(l) for l in langs]
        for sub, kind in (('custom', 'custom'),):
            d = self.dir / sub
            if d.is_dir():
                for f in sorted(d.glob('*.json')):
                    code = f.stem
                    if code in known: continue
                    meta = _read(f, {}).get('meta', {})
                    out.append({'code': code, 'name': meta.get('name') or code, 'native_name': meta.get('native_name') or code,
                                'dir': 'rtl' if is_rtl(code) else 'ltr', 'custom': True})
                    known.add(code)
        for l in out:
            l['dir'] = 'rtl' if is_rtl(l['code']) else l.get('dir', 'ltr')
            l['has_catalog'] = (LOCALE / (l['code'] + '.json')).is_file() or (self.dir / 'custom' / (l['code'] + '.json')).is_file()
        return out

    def language_name(self, code):
        for l in self.languages():
            if l['code'] == code: return l['name']
        return code

    # ---------- settings ----------
    def settings(self):
        s = _read(self.dir / 'settings.json', {})
        ui = s.get('ui_language') or 'en'
        out = s.get('output_language') or 'same'
        return {'ui_language': ui, 'output_language': out, 'effective_output_language': ui if out == 'same' else out,
                'dir': 'rtl' if is_rtl(ui) else 'ltr'}

    def save_settings(self, patch):
        with _lock:
            s = self.settings()
            if 'ui_language' in patch:
                s['ui_language'] = norm_code(patch['ui_language'])
            if 'output_language' in patch:
                v = patch['output_language']
                s['output_language'] = 'same' if v in (None, '', 'same') else norm_code(v)
            _write(self.dir / 'settings.json', {'ui_language': s['ui_language'], 'output_language': s['output_language']})
        return self.settings()

    # ---------- catalogs ----------
    def english(self):
        return _read(LOCALE / 'en.json', {'strings': {}}).get('strings', {})

    def shipped(self, lang):
        return _read(LOCALE / (lang + '.json'), {}).get('strings', {})

    def custom(self, lang):
        return _read(self.dir / 'custom' / (lang + '.json'), {}).get('strings', {})

    def overrides(self, lang):
        return _read(self.dir / 'overrides' / (lang + '.json'), {})

    def drafts(self, lang):
        return _read(self.dir / 'drafts' / (lang + '.json'), {})

    def catalog(self, lang):
        """Effective catalog for a language: English base < shipped/custom translation < user overrides. Drafts are NOT applied."""
        lang = norm_code(lang)
        en = self.english()
        strings = dict(en)
        translated = set(en) if lang == 'en' else set()
        if lang != 'en':
            for src in (self.shipped(lang), self.custom(lang)):
                for k, v in src.items():
                    if k in en and isinstance(v, str) and v.strip():
                        strings[k] = v; translated.add(k)
            for k, v in self.overrides(lang).items():
                if k in en and isinstance(v, str) and v.strip():
                    strings[k] = v; translated.add(k)
        drafts = {k: v for k, v in self.drafts(lang).items() if k in en and k not in translated} if lang != 'en' else {}
        return {'lang': lang, 'dir': 'rtl' if is_rtl(lang) else 'ltr', 'strings': strings, 'translated': sorted(translated),
                'drafts': drafts, 'books': self.books(lang), 'labels': self.labels(lang)}

    def books(self, lang):
        base = lang.split('-')[0]
        for c in (lang, base):
            b = _read(LOCALE / ('books.%s.json' % c), None)
            if b: return b
        return {}

    def labels(self, lang):
        base = lang.split('-')[0]
        out = {}
        for c in (base, lang):
            out.update(_read(LOCALE / ('labels.%s.json' % c), {}))
        user = _read(self.dir / 'labels' / (lang + '.json'), {})
        for k, v in user.items():
            if isinstance(v, dict):
                if v.get('status') == 'accepted' and v.get('text'): out[k] = v['text']
            elif isinstance(v, str) and v.strip():
                out[k] = v
        return out

    def label_drafts(self, lang):
        user = _read(self.dir / 'labels' / (lang + '.json'), {})
        return {k: v for k, v in user.items() if isinstance(v, dict) and v.get('status') == 'draft'}

    # ---------- editing ----------
    def _check_lang(self, lang):
        lang = norm_code(lang)
        if lang == 'en': raise ValueError('English is the source catalog and is not edited here.')
        return lang

    def add_language(self, code, name=None, native=None):
        lang = self._check_lang(code)
        p = self.dir / 'custom' / (lang + '.json')
        if p.exists() or (LOCALE / (lang + '.json')).is_file():
            return {'ok': True, 'lang': lang, 'existed': True}
        _write(p, {'meta': {'code': lang, 'name': name or self.language_name(lang), 'native_name': native or name or lang,
                            'dir': 'rtl' if is_rtl(lang) else 'ltr', 'created': time.strftime('%Y-%m-%dT%H:%M:%S')},
                   'strings': dict(self.english())})
        return {'ok': True, 'lang': lang, 'existed': False}

    def set_override(self, lang, key, value):
        lang = self._check_lang(lang)
        if key not in self.english(): raise ValueError('Unknown string key.')
        with _lock:
            ov = self.overrides(lang)
            if value is None or not str(value).strip(): ov.pop(key, None)
            else: ov[key] = str(value)
            _write(self.dir / 'overrides' / (lang + '.json'), ov)
            dr = self.drafts(lang)
            if key in dr:
                dr.pop(key); _write(self.dir / 'drafts' / (lang + '.json'), dr)
        return {'ok': True}

    def accept_drafts(self, lang, keys=None):
        lang = self._check_lang(lang)
        with _lock:
            dr = self.drafts(lang); ov = self.overrides(lang)
            todo = [k for k in (keys if keys is not None else list(dr)) if k in dr]
            for k in todo:
                ov[k] = dr[k]['text'] if isinstance(dr[k], dict) else str(dr[k]); dr.pop(k)
            _write(self.dir / 'overrides' / (lang + '.json'), ov)
            _write(self.dir / 'drafts' / (lang + '.json'), dr)
        return {'ok': True, 'accepted': len(todo)}

    def discard_drafts(self, lang, keys=None):
        lang = self._check_lang(lang)
        with _lock:
            dr = self.drafts(lang)
            todo = [k for k in (keys if keys is not None else list(dr)) if k in dr]
            for k in todo: dr.pop(k)
            _write(self.dir / 'drafts' / (lang + '.json'), dr)
        return {'ok': True, 'discarded': len(todo)}

    def save_drafts(self, lang, items, model):
        lang = self._check_lang(lang)
        en = self.english()
        with _lock:
            dr = self.drafts(lang)
            n = 0
            for k, v in items.items():
                if k in en and isinstance(v, str) and v.strip():
                    dr[k] = {'text': v.strip(), 'model': model, 'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'status': 'machine draft'}
                    n += 1
            _write(self.dir / 'drafts' / (lang + '.json'), dr)
        return n

    def untranslated(self, lang):
        cat = self.catalog(lang)
        tr = set(cat['translated'])
        return [k for k in self.english() if k not in tr]

    def export(self, lang):
        lang = norm_code(lang)
        cat = self.catalog(lang)
        return {'meta': {'code': lang, 'name': self.language_name(lang), 'format': 'bible-explorer-ui-catalog-1'},
                'strings': {k: v for k, v in cat['strings'].items()}}

    def import_catalog(self, lang, data):
        lang = self._check_lang(lang)
        strings = data.get('strings') if isinstance(data, dict) else None
        if not isinstance(strings, dict): raise ValueError('Expected {"strings": {"English text": "translation", ...}}.')
        en = self.english()
        with _lock:
            ov = self.overrides(lang); n = 0; skipped = 0
            for k, v in strings.items():
                if k in en and isinstance(v, str) and v.strip() and v != en[k]:
                    ov[k] = v; n += 1
                elif k not in en: skipped += 1
            _write(self.dir / 'overrides' / (lang + '.json'), ov)
        return {'ok': True, 'imported': n, 'unknown_keys': skipped}

    # ---------- data display names (ontology objects) ----------
    def set_label(self, lang, oid, text, status='accepted'):
        lang = self._check_lang(lang)
        with _lock:
            p = self.dir / 'labels' / (lang + '.json')
            d = _read(p, {})
            if text is None or not str(text).strip(): d.pop(oid, None)
            else: d[oid] = {'text': str(text).strip(), 'status': 'draft' if status == 'draft' else 'accepted'}
            _write(p, d)
        return {'ok': True}

    def accept_label_drafts(self, lang, ids=None):
        lang = self._check_lang(lang)
        with _lock:
            p = self.dir / 'labels' / (lang + '.json')
            d = _read(p, {}); n = 0
            for k, v in d.items():
                if isinstance(v, dict) and v.get('status') == 'draft' and (ids is None or k in ids):
                    v['status'] = 'accepted'; n += 1
            _write(p, d)
        return {'ok': True, 'accepted': n}

    # ---------- AI output language ----------
    def output_instruction(self, lang=None):
        """Instruction appended to user-facing AI prompts. Empty for English."""
        if lang is None: lang = self.settings()['effective_output_language']
        if not lang or lang == 'en' or lang.split('-')[0] == 'en': return ''
        name = self.language_name(lang)
        return ('OUTPUT LANGUAGE: Write your answer in %s (%s). '
                'Keep every verse reference exactly as it is labelled in Sources (do not translate book names inside citations or brackets). '
                'When you quote Bible text, quote it exactly as the source translation gives it, in that translation\'s own language, '
                'and name the translation (for example (KJV)). Never translate or paraphrase quoted scripture into another language. '
                'Keep citations in square brackets unchanged.') % (name, lang)
