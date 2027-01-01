import unicodedata
"""BE-47: AIT, the AI Translation Bible, and machine translation of public-domain commentary.

AIT ("AI Translation (machine, from Hebrew/Greek + KJV)") is generated per chapter, on demand, by the local AI (Ollama by default;
the optional Grok CLI backend only if the user chose it in Settings). Inputs are ONLY:
  - the original-language words already in data/bible.sqlite (STEPBible TAHOT/TAGNT: surface, transliteration, gloss, Strong's, morphology)
  - the KJV verse text (public domain)
ESV and every other copyrighted text are never read as input. Section headings are written by the model in its own words from the
same inputs; ESV headings are never read.

Cache (user data): <private>/ait-cache.sqlite, keyed by (language, book, chapter, verse, model, profile_version, source_hash).
Profiles: per language, a style guide plus a glossary (Strong's -> term) that grows as chapters are translated; entries can be edited and locked.
Commentary translations: <private>/commentary-i18n.sqlite, plus a pre-translated bundle data/commentary_i18n.sqlite if present
(comment_id, lang, text, model, profile_version, source_hash, created_at). Only public-domain sources (Matthew Henry, JFB) are translated.
"""
import hashlib, json, re, sqlite3, threading, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
ALLOWED_COMMENTARY = {'mhc', 'jfb'}          # public domain; Gill (module license unclear) and ESV notes are excluded
FORBIDDEN_INPUT = re.compile(r'\bESV\b|English Standard Version|Study Bible|Crossway', re.I)

AIT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS ait_verse(lang TEXT NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL, osis TEXT NOT NULL,
  model TEXT NOT NULL, profile_version INTEGER NOT NULL, source_hash TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ok',
  inputs TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY(lang, osis, model, profile_version, source_hash));
CREATE INDEX IF NOT EXISTS ait_verse_ch ON ait_verse(lang, book, chapter);
CREATE TABLE IF NOT EXISTS ait_heading(lang TEXT NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL, before_verse INTEGER NOT NULL,
  model TEXT NOT NULL, profile_version INTEGER NOT NULL, source_hash TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY(lang, book, chapter, before_verse, model, profile_version, source_hash));
CREATE TABLE IF NOT EXISTS ait_profile(lang TEXT PRIMARY KEY, style_guide TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ait_glossary(lang TEXT NOT NULL, strong TEXT NOT NULL, lemma TEXT, source_gloss TEXT, term TEXT NOT NULL,
  locked INTEGER NOT NULL DEFAULT 0, origin TEXT NOT NULL DEFAULT 'seed', uses INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
  PRIMARY KEY(lang, strong));
CREATE TABLE IF NOT EXISTS ait_run(id INTEGER PRIMARY KEY, lang TEXT, book TEXT, chapter INTEGER, model TEXT, backend TEXT, status TEXT,
  detail TEXT, started_at TEXT, finished_at TEXT);
'''
COMM_SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS translation(comment_id INTEGER NOT NULL, lang TEXT NOT NULL, text TEXT NOT NULL, model TEXT, profile_version INTEGER,
  source_hash TEXT, created_at TEXT, engine TEXT, label TEXT, pack TEXT, PRIMARY KEY(comment_id, lang));
CREATE VIRTUAL TABLE IF NOT EXISTS translation_fts USING fts5(text, content='translation', content_rowid='rowid', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS translation_ai AFTER INSERT ON translation BEGIN
  INSERT INTO translation_fts(rowid, text) VALUES (new.rowid, new.text); END;
CREATE TRIGGER IF NOT EXISTS translation_ad AFTER DELETE ON translation BEGIN
  INSERT INTO translation_fts(translation_fts, rowid, text) VALUES ('delete', old.rowid, old.text); END;
CREATE TRIGGER IF NOT EXISTS translation_au AFTER UPDATE ON translation BEGIN
  INSERT INTO translation_fts(translation_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
  INSERT INTO translation_fts(rowid, text) VALUES (new.rowid, new.text); END;
'''

DEFAULT_STYLE = {
    'en': 'Clear, dignified modern English. Faithful to the Hebrew/Greek wording; use the KJV as a guide to meaning and verse boundaries. Keep verse boundaries exactly.',
    'es': 'Español claro y digno, fiel al texto hebreo/griego; la KJV sirve de guía para el sentido. Usa los nombres bíblicos tradicionales en español (Dios, Señor, Jesús, Moisés). Tutea a Dios (tú). Conserva exactamente los límites de cada versículo.',
}
DEFAULT_GLOSSARY = {
    'en': {'H3068': 'LORD', 'H0430': 'God', 'H0136': 'Lord', 'G2316': 'God', 'G2962': 'Lord', 'G2424': 'Jesus', 'G5547': 'Christ', 'G4151': 'Spirit', 'H7307': 'spirit', 'G0026': 'love', 'H2617': 'steadfast love', 'G4102': 'faith', 'G5485': 'grace'},
    'es': {'H3068': 'SEÑOR', 'H0430': 'Dios', 'H0136': 'Señor', 'G2316': 'Dios', 'G2962': 'Señor', 'G2424': 'Jesús', 'G5547': 'Cristo', 'G4151': 'Espíritu', 'H7307': 'espíritu', 'G0026': 'amor', 'H2617': 'misericordia', 'G4102': 'fe', 'G5485': 'gracia'},
}


def now(): return time.strftime('%Y-%m-%dT%H:%M:%S')
def sha(s): return hashlib.sha256(s.encode('utf-8')).hexdigest()[:24]


class AIT:
    def __init__(self, private_dir, bible_db, commentary_db, bundle_db, ai, i18n, cli=None):
        self.private = Path(private_dir)
        # BE-47 storage layout: one SQLite per language in <data>/i18n/ (ait_<lang>.sqlite, commentary_<lang>.sqlite)
        self.i18n_dir = Path(bible_db).resolve().parent / 'i18n'
        self.i18n_dir.mkdir(parents=True, exist_ok=True)
        self.bible_db = Path(bible_db); self.commentary_db = Path(commentary_db); self.bundle_db = Path(bundle_db)
        self.ai = ai; self.i18n = i18n; self.cli = cli
        self.batch = {'running': False, 'paused': False, 'stop': False, 'total': 0, 'done': 0, 'failed': 0, 'current': None, 'lang': None, 'log': []}
        self._batch_lock = threading.Lock()
        self.mock = None   # tests inject a callable(messages) -> str
        self._init_db()

    @staticmethod
    def safe_lang(lang):
        lang = str(lang or 'en')
        if not re.fullmatch(r'[A-Za-z0-9-]{2,35}', lang): raise ValueError('bad language code')
        return lang

    def ait_path(self, lang): return self.i18n_dir / ('ait_%s.sqlite' % self.safe_lang(lang))
    def comm_path(self, lang): return self.i18n_dir / ('commentary_%s.sqlite' % self.safe_lang(lang))

    def db(self, lang):
        pth = self.ait_path(lang); new = not pth.exists()
        c = sqlite3.connect(str(pth), timeout=30, check_same_thread=False); c.row_factory = sqlite3.Row
        if new or not c.execute("select 1 from sqlite_master where name='ait_verse'").fetchone():
            c.executescript(AIT_SCHEMA); c.execute("insert or replace into meta(k, v) values ('lang', ?)", (lang,)); c.commit()
        return c

    def cdb(self, lang):
        pth = self.comm_path(lang); new = not pth.exists()
        c = sqlite3.connect(str(pth), timeout=30, check_same_thread=False); c.row_factory = sqlite3.Row
        if new or not c.execute("select 1 from sqlite_master where name='translation'").fetchone():
            c.executescript(COMM_SCHEMA); c.execute("insert or replace into meta(k, v) values ('lang', ?)", (lang,)); c.commit()
        return c

    def _init_db(self):
        pass

    def installed_languages(self):
        out = {'ait': [], 'commentary': []}
        for f in sorted(self.i18n_dir.glob('ait_*.sqlite')): out['ait'].append(f.stem[4:])
        for f in sorted(self.i18n_dir.glob('commentary_*.sqlite')): out['commentary'].append(f.stem[11:])
        return out

    def src(self):
        c = sqlite3.connect('file:%s?mode=ro' % self.bible_db, uri=True); c.row_factory = sqlite3.Row; return c

    # ---------------- profile / glossary ----------------
    def _seed_names(self, c, lang):
        """Add shipped proper-name glossary entries that are not present yet. Never overwrites user or locked entries."""
        p = Path(__file__).resolve().parent / 'locale' / ('glossary_names.%s.json' % lang.split('-')[0])
        if not p.is_file(): return 0
        try: names = json.loads(p.read_text(encoding='utf-8'))
        except ValueError: return 0
        n = 0
        for s, term in names.items():
            cur = c.execute('insert or ignore into ait_glossary(lang, strong, term, locked, origin, updated_at) values (?,?,?,1,?,?)', (lang, s, term, 'seed-name', now()))
            n += cur.rowcount
        return n

    @staticmethod
    def _gloss_for(prof, verses):
        """Glossary entries relevant to this chapter (by Strong number, ignoring the disambiguation letter), plus the core terms."""
        base = lambda s: re.sub(r'[A-Za-z]$', '', s or '')
        here = {base(w.get('strong')) for v in verses for w in v['words']}
        core = {'H3068', 'H0430', 'H0136', 'G2316', 'G2962', 'G2424', 'G5547', 'G4151', 'H7307', 'G0026', 'H2617', 'G4102', 'G5485'}
        seen = {}; out = []
        for g in prof['glossary']:
            b = base(g['strong'])
            if (b in here or b in core) and b not in seen:
                seen[b] = 1
                out.append('%s=%s%s' % (b, g['term'], ' (locked)' if g['locked'] else ''))
        return '; '.join(out)

    def profile(self, lang):
        c = self.db(lang)
        r = c.execute('select * from ait_profile where lang=?', (lang,)).fetchone()
        if not r:
            c.execute('insert into ait_profile(lang, style_guide, version, updated_at) values (?,?,1,?)', (lang, DEFAULT_STYLE.get(lang, DEFAULT_STYLE['en'] + ' Write in the target language.'), now()))
            for s, term in DEFAULT_GLOSSARY.get(lang, {}).items():
                c.execute('insert or ignore into ait_glossary(lang, strong, term, locked, origin, updated_at) values (?,?,?,1,?,?)', (lang, s, term, 'seed', now()))
            c.commit(); r = c.execute('select * from ait_profile where lang=?', (lang,)).fetchone()
        added = self._seed_names(c, lang)   # BE-47: conventional proper-name spellings (e.g. Spanish Filemon)
        if added:
            c.commit()
        g = [dict(x) for x in c.execute('select g.* from ait_glossary g where g.lang=? order by g.strong', (lang,))]
        c.close()
        src = self.src()
        for x in g:
            lm = src.execute("select lemma, gloss from lemma where strong like ? limit 1", (x['strong'] + '%',)).fetchone()
            x['lemma'] = lm['lemma'] if lm else x.get('lemma'); x['source_gloss'] = lm['gloss'] if lm else x.get('source_gloss')
            x.pop('lemma2', None)
        src.close()
        return {'lang': lang, 'style_guide': r['style_guide'], 'version': r['version'], 'glossary': g}

    def save_profile(self, lang, style_guide):
        self.profile(lang)
        c = self.db(lang); c.execute('update ait_profile set style_guide=?, version=version+1, updated_at=? where lang=?', (str(style_guide)[:4000], now(), lang)); c.commit(); c.close()
        return self.profile(lang)

    def set_glossary(self, lang, strong, term=None, locked=None, delete=False):
        self.profile(lang)
        strong = str(strong).strip().upper()
        if not re.fullmatch(r'[HG]\d{4}[A-Z]?', strong): raise ValueError('Strong number like H3068 or G0026 expected.')
        c = self.db(lang)
        if delete:
            c.execute('delete from ait_glossary where lang=? and strong=?', (lang, strong))
        else:
            r = c.execute('select * from ait_glossary where lang=? and strong=?', (lang, strong)).fetchone()
            if r:
                c.execute('update ait_glossary set term=?, locked=?, origin=?, updated_at=? where lang=? and strong=?',
                          (str(term)[:200] if term is not None else r['term'], int(bool(locked)) if locked is not None else r['locked'], 'user', now(), lang, strong))
            else:
                if not term: raise ValueError('A term is required.')
                c.execute('insert into ait_glossary(lang, strong, term, locked, origin, updated_at) values (?,?,?,?,?,?)', (lang, strong, str(term)[:200], int(bool(locked)), 'user', now()))
        c.execute('update ait_profile set version=version+1, updated_at=? where lang=?', (now(), lang)); c.commit(); c.close()
        return self.profile(lang)

    # ---------------- chapter inputs ----------------
    def chapter_input(self, book, chapter):
        """Verses of a chapter with original-language words and KJV text. Never reads ESV."""
        c = self.src()
        verses = [dict(r) for r in c.execute('select osis, verse from verse where book=? and chapter=? order by verse', (book, int(chapter)))]
        out = []
        for v in verses:
            k = c.execute("select text from verse_text where translation='KJV' and osis=?", (v['osis'],)).fetchone()
            words = [dict(w) for w in c.execute('select pos, lang, surface, translit, gloss, strong, morph from word where osis=? order by pos', (v['osis'],))]
            kjv = (k['text'] if k else '') or ''
            kjv = re.sub(r'^¶\s*', '', kjv).strip()
            h = sha(json.dumps([[w['pos'], w['surface'], w['strong'], w['morph']] for w in words], ensure_ascii=False) + '\u0000' + kjv)
            out.append({'osis': v['osis'], 'verse': v['verse'], 'kjv': kjv, 'words': words, 'hash': h})
        c.close()
        return out

    @staticmethod
    def guard_inputs(payload_text):
        """Refuse if a forbidden (copyrighted) source marker appears in the translation inputs."""
        if FORBIDDEN_INPUT.search(payload_text or ''):
            raise ValueError('Refused: translation inputs must be only the original-language text and KJV.')
        return True

    def chapter_hash(self, verses):
        return sha('|'.join(v['hash'] for v in verses))

    # ---------------- model call ----------------
    def model_name(self):
        try: return self.ai.model()
        except Exception: return 'local'

    def call_model(self, messages, max_tokens=3000):
        if self.mock is not None:
            return self.mock(messages), 'mock'
        cli = None
        try: cli = self.ai.cli_backend()
        except Exception: cli = None
        if cli is not None:
            try:
                import grok_cli as CLIMOD
                txt = cli.run(CLIMOD.messages_to_prompt(messages))
                if txt.strip(): return txt, 'Grok Build CLI'
            except Exception:
                pass
        model = self.model_name()
        body = {'model': model, 'messages': messages, 'stream': False, 'think': False, 'format': 'json', 'options': {'temperature': 0.1, 'num_predict': max_tokens, 'num_ctx': 16384}}
        req = urllib.request.Request(self.ai.url().rstrip('/') + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r:
            d = json.loads(r.read().decode())
        return (d.get('message') or {}).get('content', ''), model

    @staticmethod
    def parse_json(txt):
        txt = re.sub(r'<think>.*?</think>', '', txt or '', flags=re.S)
        m = re.search(r'\{.*\}', txt, re.S)
        if not m: raise ValueError('The model did not return JSON.')
        s = m.group(0)
        try: return json.loads(s)
        except ValueError:
            pass
        s2 = re.sub(r',\s*([}\]])', r'\1', s)
        try: return json.loads(s2)
        except ValueError:
            pass
        # salvage: pull out well-formed verse and heading objects even if the whole document is malformed
        def objs(section):
            m2 = re.search(r'"' + section + r'"\s*:\s*\[(.*?)(\]\s*[,}]|\]\s*$)', s, re.S)
            body = m2.group(1) if m2 else s
            out = []
            for o in re.finditer(r'\{[^{}]*\}', body):
                try: out.append(json.loads(o.group(0)))
                except ValueError: continue
            return out
        verses = [o for o in objs('verses') if 'verse' in o and 'text' in o]
        if not verses: raise ValueError('The model did not return usable JSON.')
        return {'verses': verses, 'headings': [o for o in objs('headings') if 'before_verse' in o and 'text' in o], 'salvaged': True}

    # ---------------- alignment ----------------
    @staticmethod
    def check_alignment(expected_verses, items):
        """expected_verses: list of verse numbers. items: list of {verse, text}. Returns (ok, problems, mapping)."""
        problems = []; got = {}
        for it in items or []:
            try: v = int(it.get('verse'))
            except Exception:
                problems.append('an item has no verse number'); continue
            txt = str(it.get('text') or '').strip()
            if v in got: problems.append('verse %d returned twice' % v); continue
            got[v] = txt
        exp = set(int(x) for x in expected_verses)
        missing = sorted(exp - set(got)); extra = sorted(set(got) - exp)
        if missing: problems.append('missing verses: ' + ', '.join(map(str, missing)))
        if extra: problems.append('unexpected verses: ' + ', '.join(map(str, extra)))
        empty = sorted(v for v in exp & set(got) if not got[v])
        if empty: problems.append('empty text for verses: ' + ', '.join(map(str, empty)))
        return (not problems), problems, got

    # ---------------- generation ----------------
    def build_messages(self, lang, book, chapter, verses, prof, lang_name):
        gloss = self._gloss_for(prof, verses)
        lines = []
        for v in verses:
            wl = ' '.join('%s[%s|%s|%s]' % (w['surface'], w['strong'] or '', w['morph'] or '', w['gloss'] or '') for w in v['words'])
            lines.append('VERSE %d\nORIG: %s\nKJV: %s' % (v['verse'], wl or '(no original-language words in the data)', v['kjv'] or '(no KJV text)'))
        sys_p = ('You are a careful Bible translator. Translate each verse into %s (%s) directly from the original-language words (ORIG: surface[Strong|morphology|gloss]), '
                 'using the KJV line only as a guide to meaning. Do not add, drop or merge verses. Write section headings only where the content clearly starts a new section, '
                 'in your own words in the target language. Follow the style guide and glossary exactly. '
                 'Reply with JSON only: {"verses":[{"verse":1,"text":"..."}], "headings":[{"before_verse":1,"text":"..."}], "terms":[{"strong":"H0430","term":"..."}]} '
                 'where terms lists the target-language rendering you chose for important Strong numbers.') % (lang_name, lang)
        user = 'STYLE GUIDE: %s\nGLOSSARY: %s\nBOOK %s CHAPTER %s\n\n%s' % (prof['style_guide'], gloss or '(none)', book, chapter, '\n\n'.join(lines))
        self.guard_inputs(user)
        return [{'role': 'system', 'content': sys_p}, {'role': 'user', 'content': user}]

    def generate_chapter(self, lang, book, chapter, force=False):
        lang = self.i18n and __import__('i18n').norm_code(lang) or lang
        verses = self.chapter_input(book, chapter)
        if not verses: raise ValueError('No verses for %s %s.' % (book, chapter))
        prof = self.profile(lang); pv = prof['version']; model = self.model_name()
        if not force:
            have = self.chapter(lang, book, chapter)
            if have['complete']: return dict(have, generated=False)
        lang_name = self.i18n.language_name(lang) if self.i18n else lang
        msgs = self.build_messages(lang, book, chapter, verses, prof, lang_name)
        c = self.db(lang)
        cur = c.execute('insert into ait_run(lang, book, chapter, model, status, started_at) values (?,?,?,?,?,?)', (lang, book, int(chapter), model, 'running', now())); run_id = cur.lastrowid; c.commit()
        try:
            txt, used_model = self.call_model(msgs, max_tokens=min(6000, 400 + 120 * len(verses)))
            try:
                data = self.parse_json(txt)
            except ValueError:
                txt, used_model = self.call_model(msgs, max_tokens=min(6000, 400 + 120 * len(verses)))   # one retry on unusable output
                data = self.parse_json(txt)
        except Exception as ex:
            c.execute('update ait_run set status=?, detail=?, finished_at=? where id=?', ('error', str(ex)[:500], now(), run_id)); c.commit(); c.close()
            raise ValueError('Translation failed: %s' % ex)
        ok, problems, got = self.check_alignment([v['verse'] for v in verses], data.get('verses'))
        if not ok:
            c.execute('update ait_run set status=?, detail=?, finished_at=? where id=?', ('misaligned', '; '.join(problems)[:500], now(), run_id)); c.commit(); c.close()
            return {'ok': False, 'status': 'misaligned', 'problems': problems, 'lang': lang, 'book': book, 'chapter': int(chapter),
                    'message': 'The model output did not line up with the verses, so nothing was saved. Try Regenerate.'}
        inputs = json.dumps(['original-language words (STEPBible TAHOT/TAGNT)', 'KJV'])
        chash = self.chapter_hash(verses)
        for v in verses:
            c.execute('insert or replace into ait_verse(lang, book, chapter, verse, osis, model, profile_version, source_hash, text, status, inputs, created_at) values (?,?,?,?,?,?,?,?,?,?,?,?)',
                      (lang, book, int(chapter), v['verse'], v['osis'], used_model, pv, v['hash'], got[v['verse']], 'ok', inputs, now()))
        c.execute('delete from ait_heading where lang=? and book=? and chapter=?', (lang, book, int(chapter)))
        vnums = {v['verse'] for v in verses}
        for h in data.get('headings') or []:
            try: bv = int(h.get('before_verse'))
            except Exception: continue
            ht = str(h.get('text') or '').strip()
            if bv in vnums and ht and not FORBIDDEN_INPUT.search(ht):
                c.execute('insert or replace into ait_heading(lang, book, chapter, before_verse, model, profile_version, source_hash, text, created_at) values (?,?,?,?,?,?,?,?,?)',
                          (lang, book, int(chapter), bv, used_model, pv, chash, ht[:300], now()))
        # adaptive glossary: record the model's term choices (never overwrite locked or user entries)
        for t in data.get('terms') or []:
            s = str(t.get('strong') or '').strip().upper(); term = str(t.get('term') or '').strip()
            if not re.fullmatch(r'[HG]\d{4}[A-Z]?', s) or not term or len(term) > 80: continue
            r = c.execute('select locked, origin, term from ait_glossary where lang=? and strong=?', (lang, s)).fetchone()
            if r is None:
                c.execute('insert into ait_glossary(lang, strong, term, locked, origin, uses, updated_at) values (?,?,?,0,?,1,?)', (lang, s, term, 'adapted', now()))
            else:
                c.execute('update ait_glossary set uses=uses+1, updated_at=? where lang=? and strong=?', (now(), lang, s))
                if not r['locked'] and r['origin'] == 'adapted' and r['term'] != term:
                    pass   # keep the first adapted choice for consistency
        c.execute('update ait_run set status=?, model=?, finished_at=? where id=?', ('ok', used_model, now(), run_id)); c.commit(); c.close()
        return dict(self.chapter(lang, book, chapter), generated=True)

    def glossary_misses(self, lang, verses_in, texts):
        """Locked glossary terms whose Strong's number is in the verse but whose spelling is missing from the translation.
        Read-only check: the stored machine translation is not rewritten."""
        c = self.db(lang)
        exact = {}
        by_num = {}
        for r in c.execute('select strong, term from ait_glossary where lang=? and locked=1 and origin="seed-name"', (lang,)):
            exact[(r['strong'] or '').upper()] = r['term']
        c.close()
        out = {}
        if not exact:
            return out
        def fold(s):
            s = unicodedata.normalize('NFKD', s or '')
            return ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()
        for v in verses_in:
            txt = texts.get(v['verse'])
            if not txt:
                continue
            folded = fold(txt)
            misses, seen = [], set()
            for w in v['words']:
                st = (w.get('strong') or '').strip().upper()
                m = re.match(r'([HG]?)0*(\d+)[A-Z]?', st)
                if not m or st in seen:
                    continue
                term = exact.get(st)
                if not term:
                    continue
                seen.add(st)
                if fold(term) and fold(term) not in folded:
                    misses.append({'strong': st, 'term': term})
            if misses:
                out[v['verse']] = misses
        return out

    def chapter(self, lang, book, chapter):
        verses = self.chapter_input(book, chapter)
        prof = self.profile(lang)
        c = self.db(lang)
        out = []; missing = []
        for v in verses:
            r = c.execute('select * from ait_verse where lang=? and osis=? and source_hash=? order by created_at desc limit 1', (lang, v['osis'], v['hash'])).fetchone()
            if r: out.append({'osis': v['osis'], 'verse': v['verse'], 'text': r['text'], 'model': r['model'], 'profile_version': r['profile_version'], 'created_at': r['created_at'],
                              'stale_profile': r['profile_version'] != prof['version'], 'inputs': json.loads(r['inputs'])})
            else: missing.append(v['verse']); out.append({'osis': v['osis'], 'verse': v['verse'], 'text': None})
        texts = {x['verse']: x['text'] for x in out if x.get('text')}
        misses = self.glossary_misses(lang, verses, texts)
        for x in out:
            if x['verse'] in misses:
                x['glossary_misses'] = misses[x['verse']]
        heads = [dict(h) for h in c.execute('select before_verse, text, model, created_at from ait_heading where lang=? and book=? and chapter=? order by before_verse', (lang, book, int(chapter)))]
        runs = [dict(x) for x in c.execute('select status, detail, model, finished_at from ait_run where lang=? and book=? and chapter=? order by id desc limit 3', (lang, book, int(chapter)))]
        c.close()
        return {'ok': True, 'lang': lang, 'book': book, 'chapter': int(chapter), 'verses': out, 'headings': heads, 'missing': missing,
                'complete': not missing and bool(verses), 'profile_version': prof['version'], 'runs': runs,
                'label': 'AI Translation (machine, from Hebrew/Greek + KJV). Machine translation and interpretation, not a published Bible.'}

    def verse_detail(self, lang, osis):
        b, ch, v = osis.split('.')
        verses = [x for x in self.chapter_input(b, ch) if x['osis'] == osis]
        if not verses: raise ValueError('Unknown verse.')
        ch_ = self.chapter(lang, b, ch)
        ait = next((x for x in ch_['verses'] if x['osis'] == osis), None)
        return {'osis': osis, 'lang': lang, 'ait': ait, 'kjv': verses[0]['kjv'], 'words': verses[0]['words'], 'label': ch_['label']}

    # ---------------- batch ----------------
    def start_batch(self, lang, books=None, limit=None):
        with self._batch_lock:
            if self.batch['running']: raise ValueError('A batch is already running.')
            c = self.src()
            rows = [(r['book'], r['chapter']) for r in c.execute('select distinct book, chapter from verse order by (select ord from book b where b.osis=verse.book), chapter')]
            c.close()
            if books: rows = [r for r in rows if r[0] in set(books)]
            todo = [r for r in rows if not self.chapter(lang, r[0], r[1])['complete']]
            if limit: todo = todo[:int(limit)]
            self.batch.update(running=True, paused=False, stop=False, total=len(todo), done=0, failed=0, current=None, lang=lang, log=[])
        threading.Thread(target=self._run_batch, args=(lang, todo), daemon=True).start()
        return self.batch_status()

    def _run_batch(self, lang, todo):
        for b, ch in todo:
            while self.batch['paused'] and not self.batch['stop']: time.sleep(0.5)
            if self.batch['stop']: break
            self.batch['current'] = '%s %s' % (b, ch)
            try:
                r = self.generate_chapter(lang, b, ch)
                if r.get('ok'): self.batch['done'] += 1
                else: self.batch['failed'] += 1; self.batch['log'].append('%s %s: %s' % (b, ch, r.get('status')))
            except Exception as ex:
                self.batch['failed'] += 1; self.batch['log'].append('%s %s: %s' % (b, ch, str(ex)[:160]))
            self.batch['log'] = self.batch['log'][-20:]
        self.batch.update(running=False, current=None)

    def batch_status(self):
        return dict(self.batch)

    def batch_control(self, action):
        if action == 'pause': self.batch['paused'] = True
        elif action == 'resume': self.batch['paused'] = False
        elif action == 'stop': self.batch['stop'] = True; self.batch['paused'] = False
        return self.batch_status()

    # ---------------- commentary ----------------
    def commentary_source_ok(self, source_id):
        return source_id in ALLOWED_COMMENTARY

    def commentary_rows(self, ids):
        if not self.commentary_db.is_file() or not ids: return {}
        c = sqlite3.connect('file:%s?mode=ro' % self.commentary_db, uri=True); c.row_factory = sqlite3.Row
        q = 'select id, source_id, text from comment where id in (%s)' % ','.join('?' * len(ids))
        out = {r['id']: dict(r) for r in c.execute(q, list(ids))}
        c.close(); return out

    def commentary_lookup(self, ids, lang):
        """Translations for comment ids: private cache first, then the pre-translated bundle."""
        res = {}
        if not ids or lang == 'en': return res
        ids = [int(i) for i in ids]
        ph = ','.join('?' * len(ids))
        if self.comm_path(lang).exists():
            c = self.cdb(lang)
            srcs = self.commentary_rows(ids)
            for r in c.execute('select * from translation where lang=? and comment_id in (%s)' % ph, [lang] + ids):
                src = srcs.get(r['comment_id'])
                if src is None or not self.commentary_source_ok(src['source_id']): continue
                res[r['comment_id']] = {'text': r['text'], 'model': r['model'], 'created_at': r['created_at'], 'store': 'pack' if r['pack'] else 'cache', 'label': r['label']}
            c.close()
        if self.bundle_db.is_file():
            try:
                b = sqlite3.connect('file:%s?mode=ro' % self.bundle_db, uri=True); b.row_factory = sqlite3.Row
                names = {x[0] for x in b.execute("select name from sqlite_master where type='table'")}
                table = next((t for t in ('translation', 'commentary_i18n', 'comment_i18n') if t in names), None)
                if table:
                    cols = {x[1] for x in b.execute('pragma table_info(%s)' % table)}
                    srcs = self.commentary_rows(ids)
                    for r in b.execute('select * from %s where lang=? and comment_id in (%s)' % (table, ph), [lang] + ids):
                        cid = r['comment_id']
                        src = srcs.get(cid)
                        # public packs and the bundle hold public-domain sources only; never show a translation of an excluded source
                        if src is None or not self.commentary_source_ok(src['source_id']): continue
                        if cid not in res:
                            res[cid] = {'text': r['text'], 'model': r['model'] if 'model' in cols else None, 'created_at': r['created_at'] if 'created_at' in cols else None,
                                        'store': 'bundle', 'label': (r['label'] if 'label' in cols else None)}
                b.close()
            except sqlite3.Error:
                pass
        return res

    def translate_commentary(self, ids, lang):
        lang = __import__('i18n').norm_code(lang)
        rows = self.commentary_rows(ids)
        have = self.commentary_lookup(list(rows), lang)
        prof = self.profile(lang); lang_name = self.i18n.language_name(lang) if self.i18n else lang
        done, refused = [], []
        for cid, r in rows.items():
            if not self.commentary_source_ok(r['source_id']):
                refused.append(cid); continue
            if cid in have or lang == 'en':
                done.append(cid); continue
            src_hash = sha(r['text'])
            msgs = [{'role': 'system', 'content': 'Translate the Bible commentary passage into %s (%s). Keep verse references exactly as written. Reply with the translation only.' % (lang_name, lang)},
                    {'role': 'user', 'content': r['text'][:6000]}]
            txt, model = self.call_model(msgs, max_tokens=4000)
            txt = re.sub(r'<think>.*?</think>', '', txt or '', flags=re.S).strip()
            if not txt: continue
            c = self.cdb(lang)
            c.execute('insert or replace into translation(comment_id, lang, text, model, profile_version, source_hash, created_at, engine, label, pack) values (?,?,?,?,?,?,?,?,?,?)', (cid, lang, txt, model, prof['version'], src_hash, now(), 'local', 'machine translation', None))
            c.commit(); c.close(); done.append(cid)
        return {'ok': True, 'translated': done, 'refused': refused, 'lang': lang}
