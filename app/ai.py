"""Local AI (Ollama) for the Bible explorer.
Ask = follow-up rewrite (small model) -> evidence planner (planner.py: question type, refs incl. full ranges, Strong's, ontology entities, keywords without book names)
-> answer mode (modes.py: word study, passage, topical, compare translations, harmony, timeline; each with its own evidence recipe and output shape)
-> budgeted evidence pack (retrieve.py: full ranges ranked, Strong's occurrences, ontology edges, OpenBible xrefs, keyword + semantic search (embed.py),
   ESV Study Bible notes and articles when the private db is present) -> streamed answer (answer model, num_ctx 16k, keep_alive, optional Deep = thinking on)
-> strict citation check (cite.py): unknown citations, quotes not in the source, and study-note claims the notes don't make are dropped; uncited facts are flagged.
- Ollama URL: env BIBLE_OLLAMA_HOST else config ai.ollama_url. OLLAMA_HOST (the Ollama program's own variable) is deliberately not read. Loopback only unless ai.allow_remote.
- ESV text and Study Bible notes come only from the owner's private local import (PC); ESV from the API slot is never put in the pack.
- Output is labelled 'AI draft (local model)'; interpretation must be phrased as interpretation. The app never pulls models."""
import json, os, re, time, urllib.request, urllib.parse, urllib.error
import refs, progress as PROGRESS, help_index, planner as PLANNER, retrieve as RETRIEVE, modes as MODES, cite as CITE, embed as EMBED, scope as SCOPEMOD
from pathlib import Path
import entity_ask as ENTASK   # BE-10: entity-scoped ask (Summary tab)
from store import STOP as STORE_STOP
LABEL = 'AI draft (local model) - an interpretation from the verses shown, not an authority'
GROK_CLI_LABEL = 'AI draft (Grok Build CLI, online) - an interpretation from the verses shown, not an authority'
CITE_RE = re.compile(r'\[((?:[1-3]\s)?[A-Z][A-Za-z]+(?:\s(?:of\s)?[A-Z][a-z]+)*\s\d{1,3}:\d{1,3}(?:[-–]\d{1,3})?)\]')

def toks(s): return int(len(str(s)) / 3.6) + 1

class AI:
    SYS = ('You are a careful Bible study assistant inside a personal study app. Answer ONLY from the numbered verses in the Sources block. '
           'After every sentence that relies on a verse, cite it in square brackets exactly as it is labelled in Sources, e.g. [John 3:16]. '
           'Never cite a verse that is not in Sources. Quote short phrases exactly when you quote. '
           'Keep facts (what the text says) separate from interpretation: introduce interpretation with words like "One reading is" or "Many Christians understand this as", '
           'and when traditions disagree, say that they differ instead of choosing a side. Do not attribute a view to a named scholar or tradition unless Sources say so. '
           'Lines starting with NOTE are ESV Study Bible notes: they are Crossway\'s interpretation, not Scripture. When you use one, say so '
           '(e.g. "The ESV Study Bible notes suggest ...") and cite the verse it is about in brackets. '
           'If the Sources do not answer the question, say so plainly. Be concise: at most 8 sentences.')
    def __init__(self, store, cfg):
        self.s = store; self.c = cfg.get('ai') or {}
        # evidence planner + retriever (planner.py, retrieve.py), semantic index (embed.py): open vectors in data/embed, ESV-derived vectors in data-private/embed
        self.planner = PLANNER.Planner(store)
        try: self.sem = EMBED.Semantic(Path(cfg.get('data_db', 'data/bible.sqlite')).parent / 'embed', Path(cfg.get('private_dir', 'data-private')) / 'embed', self.embed_url, self.c)
        except Exception as ex: self.sem = None; print('semantic search off:', repr(ex), flush=True)
        self.retriever = RETRIEVE.Retriever(store, self.sem if self.c.get('semantic', True) else None, self.c)
        self.scopes = SCOPEMOD.Scopes(store)
        self._ea = None
    def _entity_ask(self):
        """BE-10: lazily built so ai.py works without reference data; also gives the context filter its 'entity:<id>' spec."""
        if self._ea is None and getattr(self, 'ref', None):
            self._ea = ENTASK.EntityAsk(self.ref, getattr(self, 'geo', None), self.retriever, self.s, self.c)
            self.scopes.entity_resolver = self._ea.key_verses; self.scopes.entity_label = self._ea.label
        return self._ea
    def _norm_url(self, h):
        h = (h or '').strip()
        if not h: return ''
        if not h.startswith('http'): h = 'http://' + h
        return h.rstrip('/')
    def _primary_url(self):
        return self._norm_url(os.environ.get('BIBLE_OLLAMA_HOST') or self.c.get('ollama_url') or 'http://127.0.0.1:11434')
    def _fallback_url(self):
        fb = self._norm_url(os.environ.get('BIBLE_OLLAMA_FALLBACK_HOST') or self.c.get('ollama_fallback_url') or '')
        if fb: return fb
        p = urllib.parse.urlparse(self._primary_url())
        if (p.hostname or '').lower() in ('127.0.0.1', 'localhost', '::1') and p.port == 11436:
            return 'http://127.0.0.1:11434'
        return ''
    def _probe_ok(self, base_url, timeout=0.8):
        try:
            with urllib.request.urlopen(base_url + '/api/version', timeout=timeout) as r:
                return getattr(r, 'status', 200) == 200
        except Exception:
            return False
    def url(self):
        primary = self._primary_url()
        fallback = self._fallback_url()
        if not fallback or fallback == primary:
            return primary
        now = time.monotonic()
        cache = getattr(self, '_url_probe_cache', None)
        if cache and cache[0] == primary and cache[1] == fallback and (now - cache[2]) < 5.0:
            return primary if cache[3] else fallback
        ok = self._probe_ok(primary)
        self._url_probe_cache = (primary, fallback, now, ok)
        return primary if ok else fallback
    def embed_url(self):
        """Keep embeddings on direct Ollama (11434) when a bridge fallback is configured; Dory never handles embeddings."""
        fb = self._fallback_url()
        return fb if fb else self.url()
    def is_local(self):
        host = urllib.parse.urlparse(self.url()).hostname or ''
        return host in ('127.0.0.1', 'localhost', '::1') or bool(self.c.get('allow_remote'))
    def model(self): return os.environ.get('BIBLE_AI_MODEL') or self.c.get('answer_model', 'qwen3.5:9b')
    def small_model(self):
        """planning, follow-up rewriting and Help: the 4b on the PC (BIBLE_PLANNER_MODEL / BIBLE_AI_MODEL override it on the test machine)"""
        return os.environ.get('BIBLE_PLANNER_MODEL') or os.environ.get('BIBLE_AI_MODEL') or self.c.get('planner_model') or self.c.get('help_model') or self.model()
    # ---- BE-16: model choice per AI chat surface (Ask, Help, entry "Ask local AI")
    EMBED_RE = re.compile(r'embed|bge-|minilm|gte-|e5-', re.I)
    def installed_models(self):
        """Installed Ollama models with their details, or None when Ollama can't be reached (or is not on this computer)."""
        if not self.is_local(): return None
        try: return self._get('/api/tags', timeout=3).get('models', [])
        except Exception: return None
    @classmethod
    def is_chat_model(cls, m):
        caps = m.get('capabilities')
        if isinstance(caps, list) and caps: return 'completion' in caps
        det = m.get('details') or {}
        fam = ' '.join([str(det.get('family') or '')] + [str(x) for x in det.get('families') or []])
        return not (cls.EMBED_RE.search(m.get('name') or '') or re.search(r'bert', fam, re.I))
    def chat_models(self):
        """(list of installed chat models, reachable). Embedding-only models such as nomic-embed-text are left out."""
        ms = self.installed_models()
        if ms is None: return [], False
        out = []
        for m in ms:
            if not self.is_chat_model(m): continue
            det = m.get('details') or {}
            out.append({'name': m.get('name') or m.get('model'), 'parameter_size': det.get('parameter_size') or '', 'size_bytes': m.get('size'),
                        'capabilities': m.get('capabilities') if isinstance(m.get('capabilities'), list) else None, 'context_length': det.get('context_length')})
        out.sort(key=lambda x: x['name'])
        self._mc = {x['name']: x for x in out}
        return out, True
    def is_grok_model(self, name):
        """BE-43: the cloud API model list was removed; no model name selects a cloud API any more."""
        return False
    def cli_backend(self):
        c = getattr(self, 'grok_cli', None)
        return c if (c is not None and c.backend() == 'grok_cli') else None
    def defaults(self):
        """Defaults: Ask and the entry 'Ask local AI' use the answer model; Help uses the small model."""
        return {'ask': self.model(), 'entity': self.model(), 'help': self.small_model()}
    @staticmethod
    def _same(a, b): return a == b or a + ':latest' == b or b + ':latest' == a
    def model_label(self, m, default):
        bits = []
        if self._same(m['name'], default): bits.append('default')
        tag = m['name'].lower().rsplit(':', 1)[-1]
        if re.fullmatch(r'\d+(\.\d+)?b', tag):
            hint = {'9b': 'best', '4b': 'faster', '2b': 'smallest', '0.8b': 'smallest'}.get(tag)
            if hint: bits.append(hint)
            elif m.get('parameter_size'): bits.append(m['parameter_size'])
        elif m.get('parameter_size'): bits.append(m['parameter_size'])
        return m['name'] + (' (' + ', '.join(bits) + ')' if bits else '')
    def models_payload(self):
        models, reachable = self.chat_models(); defs = self.defaults(); surfaces = {}
        for surf, d in defs.items():
            if not reachable:
                surfaces[surf] = [{'name': d, 'label': d + ' (default)'}]; continue
            lst = [{'name': m['name'], 'label': self.model_label(m, d), 'parameter_size': m['parameter_size']} for m in models]
            if not any(self._same(m['name'], d) for m in models): lst.insert(0, {'name': d, 'label': d + ' (default, not installed)'})
            surfaces[surf] = lst
        return {'reachable': reachable, 'defaults': defs, 'surfaces': surfaces, 'installed_chat_models': [m['name'] for m in models]}
    def choose_model(self, requested, default):
        """Only an installed chat model may be chosen; anything else (unknown, embedding model, not a string, Ollama down) falls back to the default.
        Returns (model, note or None)."""
        if requested is None or requested == '' or (isinstance(requested, str) and self._same(requested.strip(), default)): return default, None
        if not isinstance(requested, str) or len(requested) > 120: return default, 'The chosen model was not valid, so the default %s was used.' % default
        req = requested.strip()
        models, reachable = self.chat_models()
        if reachable:
            for m in models:
                if self._same(m['name'], req): return m['name'], None
        return default, 'The chosen model %s is not an installed chat model%s, so the default %s was used.' % (req[:60], '' if reachable else ' (Ollama could not be reached)', default)
    def model_info(self, name):
        mc = getattr(self, '_mc', None)
        if mc is None or not any(self._same(k, name) for k in mc): self.chat_models(); mc = getattr(self, '_mc', {}) or {}
        for k, v in mc.items():
            if self._same(k, name): return v
        return {}
    def _get(self, path, timeout=3):
        with urllib.request.urlopen(self.url() + path, timeout=timeout) as r: return json.loads(r.read())
    def ps_payload(self):
        """BE-21: models loaded in Ollama, from GET /api/ps (read-only)."""
        if not self.is_local(): return {'reachable': False, 'models': []}
        try: ms = self._get('/api/ps', timeout=3).get('models') or []
        except Exception: return {'reachable': False, 'models': []}
        out = []
        for m in ms:
            size, vram = m.get('size') or 0, m.get('size_vram') or 0
            gpu = int(round(100.0 * min(vram, size) / size)) if size else None
            out.append({'name': m.get('name') or m.get('model'), 'size': size, 'size_vram': vram, 'gpu_pct': gpu, 'expires_at': m.get('expires_at')})
        return {'reachable': True, 'models': out}
    def status(self):
        st = {'ollama_url': self.url(), 'primary_url': self._primary_url(), 'bridge_fallback': self.url() != self._primary_url(), 'local': self.is_local(), 'model': self.model(), 'reachable': False, 'installed': [], 'model_installed': False, 'version': None}
        if not st['local']: st['error'] = 'BIBLE_OLLAMA_HOST is not on this computer; set ai.allow_remote in config.json to allow it.'; return st
        try:
            st['version'] = self._get('/api/version').get('version'); st['reachable'] = True
            st['installed'] = sorted(m['name'] for m in self._get('/api/tags').get('models', []))
            st['model_installed'] = self.model() in st['installed'] or (self.model() + ':latest') in st['installed']
            if not st['model_installed']: st['error'] = 'Model %s is not installed. Run: ollama pull %s' % (self.model(), self.model())
            em = self.c.get('embed_model', EMBED.MODEL); st['embed_model'] = em
            st['embed_installed'] = em in st['installed']
            st['semantic'] = self.sem.status() if self.sem else None
            if self.sem and st['semantic']['corpora'] and not st['embed_installed']: st['embed_note'] = 'Semantic search is off until the embedding model is installed. Run once: ollama pull %s' % em
        except Exception as ex: st['error'] = "Can't reach Ollama at %s (%s). Start Ollama, or set BIBLE_OLLAMA_HOST." % (self.url(), type(ex).__name__)
        c = getattr(self, 'grok_cli', None)
        if c is not None: st['backend'] = c.status()   # BE-43: file-existence check only; never runs the CLI
        return st
    # ---- BE-40: model-aware prompt budget (small-context models such as dory2.0:4b have an 8,192-token window)
    def context_window(self, model):
        """Tokens the chosen model can hold for prompt + answer: its own context_length, never more than ai.num_ctx (chat() sends num_ctx capped the same way)."""
        cfg_ctx = int(self.c.get('num_ctx', 16384))
        if self.is_grok_model(model): return cfg_ctx
        try: cl = int((self.model_info(model) or {}).get('context_length') or 0)
        except Exception: cl = 0
        return min(cfg_ctx, cl) if cl > 0 else cfg_ctx
    def context_margin(self, window):
        """Safety margin for toks() being a rough estimate (chars / 3.6) and for chat-template overhead: ~18% of the window, at least 800."""
        return max(int(self.c.get('context_margin_min', 800)), int(window * float(self.c.get('context_margin_frac', 0.18))))
    def evidence_budget(self, model, mode, deep=False, history_tokens=0):
        """Evidence-pack budget for ask(): ai.evidence_tokens (7000), capped so system prompt + history + evidence + the mode's output
        (plus Deep extra) + margin fit the chosen model's context window. Large-context models keep the full 7000."""
        base = int(self.c.get('evidence_tokens', 7000))
        window = self.context_window(model)
        out = MODES.max_tokens(mode, self.c) + (int(self.c.get('deep_extra_tokens', 2500)) if deep else 0)
        try: sys_t = toks(MODES.prompt(mode, deep)) + 8
        except Exception: sys_t = 500
        room = window - out - self.context_margin(window) - sys_t - int(history_tokens or 0) - int(self.c.get('prompt_overhead_tokens', 250))
        return max(int(self.c.get('min_evidence_tokens', 600)), min(base, room))
    def fit_prompt(self, p, build_user, sys_text, model, out_tokens, pinned=()):
        """Pre-send safety trim: while the estimated prompt (system + user) is over window - output - margin, drop the lowest-ranked snippet
        (lowest verse score first among verses; interpretation extras such as commentary/articles/notes before core DATA), rebuild the user
        prompt, and repeat. Keeps at least the top snippets and the question. Returns (user, messages, info)."""
        window = self.context_window(model); margin = self.context_margin(window)
        limit = window - int(out_tokens) - margin
        user = build_user()
        def est(): return toks(sys_text) + toks(user) + 8
        before = est(); dropped = 0
        pinned = set(pinned or ())
        def rank(i, idx):
            k = i.get('kind', 'verse')
            if k == 'verse' and not i.get('note'):
                if i['id'] in pinned: return (9, 1.0, -idx)
                return (3, float(i.get('score') or 0.0), -idx)
            return ({'commentary': 0, 'article': 1, 'note': 2, 'word': 4, 'fact': 5}.get(k, 1), 0.0, -idx)
        while est() > limit and len(p['snippets']) > 3:
            idx = min(range(len(p['snippets'])), key=lambda j: rank(p['snippets'][j], j))
            gone = p['snippets'].pop(idx); dropped += 1
            if p.get('ref_sources'): p['ref_sources'] = [x for x in p['ref_sources'] if x.get('id') != gone.get('id')]
            user = build_user()
        p['tokens'] = sum(toks(self.line(x)) for x in p['snippets'])
        info = {'window': window, 'limit': limit, 'prompt_tokens_est_before': before, 'prompt_tokens_est': est(), 'dropped': dropped, 'fits': est() <= limit}
        msgs = [{'role': 'system', 'content': sys_text}, {'role': 'user', 'content': user}]
        return user, msgs, info
    @staticmethod
    def _unwrap_error(body):
        """Error text + type from an HTTP error body. Ollama: {"error": "..."}; llama-server: {"error": {"message", "type"}};
        the Dory bridge forwards llama-server's JSON body as a STRING inside {"error": "<json>"}, so nested JSON strings are unwrapped."""
        msg, typ = '', ''
        cur = body
        for _ in range(4):
            if isinstance(cur, (bytes, bytearray)): cur = cur.decode('utf-8', 'replace')
            if isinstance(cur, str):
                t = cur.strip()
                try: cur = json.loads(t)
                except Exception: msg = msg or t; break
                continue
            if isinstance(cur, dict):
                e = cur.get('error', cur)
                if isinstance(e, dict):
                    typ = str(e.get('type') or typ or '')
                    m = e.get('message')
                    if isinstance(m, (dict, list)): m = json.dumps(m)
                    if m: msg = str(m)
                    elif e is not cur and not msg: msg = json.dumps(e)
                    if isinstance(m, str) and m.strip().startswith('{'): cur = m; continue
                    break
                if isinstance(e, str): cur = e; continue
                break
            break
        return msg.strip(), typ.strip()
    def http_error_message(self, ex, model):
        """BE-40: show the real reason of an HTTP error from Ollama / the Dory bridge. Suggest 'ollama pull' only for 404 / model not found."""
        try: body = ex.read().decode('utf-8', 'replace')
        except Exception: body = ''
        msg, typ = self._unwrap_error(body)
        low = (msg + ' ' + typ + ' ' + body).lower()
        code = getattr(ex, 'code', None)
        if code == 404 or 'not found' in low and 'model' in low or 'model not found' in low or 'no such model' in low:
            text = 'Model %s was not found (HTTP %s)%s. If the model is missing run: ollama pull %s' % (model, code, (': ' + msg[:300]) if msg else '', model)
            try:   # BE-50: name the chat models that are installed, so a new user can pick one
                names = [m['name'] for m in self.chat_models()[0] if m.get('name') and m['name'] != model]
            except Exception:
                names = []
            if names: text += '. Or choose an installed model in the model list: ' + ', '.join(names[:6])
            return text
        if 'exceed_context_size' in low or 'context size' in low or 'context length' in low or 'exceeds the available context' in low or 'maximum context' in low:
            return 'The prompt was too long for %s: it exceeded the model\'s context window%s. Try a shorter question, turn off Deep, or choose a model with a larger context. (HTTP %s%s)' % (
                model, (' of %s tokens' % self.context_window(model)) if model else '', code, (': ' + msg[:300]) if msg else '')
        return 'The AI server returned HTTP %s for %s%s' % (code, model, (': ' + msg[:400]) if msg else ' (no error details).')
    def book_context(self, ref):
        """BE-40: a bare book name as the open context ('Hosea', '1 John', 'Song of Solomon'): refs.parse needs a chapter, so resolve the whole book here.
        Returns (osis ids of the book, display name) or ([], None)."""
        name = str(ref or '').strip().rstrip('.')
        if not name or re.search(r'\d\s*[:.]\s*\d|\s\d+$|\.\d', name): return [], None
        b = refs.book_of(name)
        if not b: return [], None
        try: ids = self.s.resolve((b, 1, None, 999, None))
        except Exception: return [], None
        return ids, re.sub(r'\s+\d+:\d+$', '', refs.label(ids[0])) if ids else None
    # ---- evidence pack: planner.py + retrieve.py + modes.py (the old keyword-only pack was replaced 2026-12-08)
    def _add_cited(self, p, osis):
        if any(i['id'] == osis for i in p['snippets']): return
        it = self.retriever.texts([osis], p.get('translations') or ['KJV', 'WEB']).get(osis)
        if not it: return
        it['why'] = 'cited earlier in this conversation'
        tk = toks(self.line(it))
        if p['tokens'] + tk <= getattr(self, '_ev_cap', int(self.c.get('evidence_tokens', 7000)) + 600): p['snippets'].append(it); p['tokens'] += tk
    @staticmethod
    def line(i): return RETRIEVE.Retriever.line(i)
    SHORT_V = re.compile(r'\(\s*(?:vv?\.|verses?)\s*(\d{1,3})(?:\s*[-\u2013\u2014]\s*(\d{1,3}))?\s*\)', re.I)
    def expand_short_cites(self, text, plan, chapter_ids):
        """BE-6 fix: small models often cite as "(v. 28)" / "(vv. 4-6)" instead of [Book C:V], so the citation check cannot see the citation.
        When the question (or the open chapter) is about ONE chapter, rewrite those into bracket citations with that book and chapter. With several chapters in play, leave them."""
        chapters = set()
        for r in plan.get('refs') or []:
            a, b = r[0].split('.'), r[1].split('.')
            if a[0] != b[0] or a[1] != b[1]: return text
            chapters.add((a[0], int(a[1])))
        if not chapters and chapter_ids:
            cs = {(o.split('.')[0], int(o.split('.')[1])) for o in chapter_ids}
            if len(cs) == 1: chapters = cs
        if len(chapters) != 1: return text
        book, ch = chapters.pop(); name = refs.label('%s.%d.1' % (book, ch)).rsplit(' ', 1)[0]
        def sub(m):
            v1, v2 = m.group(1), m.group(2)
            try:
                ids = self.s.resolve('%s %d:%s' % (book, ch, v1 + ('-' + v2 if v2 else '')))
            except Exception: return m.group(0)
            if not ids: return m.group(0)
            return '[%s %d:%s]' % (name, ch, v1 + ('-' + v2 if v2 else ''))
        return self.SHORT_V.sub(sub, text)
    # ---- BE-21: live progress (phase, GPU/CPU placement, tokens, ETA) around the answer generation
    def history(self):
        h = getattr(self, '_hist', None)
        if h is None:
            root = Path(__file__).resolve().parent.parent
            h = self._hist = PROGRESS.History(os.environ.get('BIBLE_AI_HISTORY') or (root / 'logs' / 'ai-model-history.json'))
        return h
    def _with_output_language(self, messages):
        """BE-47: append the output-language instruction to the system message of user-facing answers (Ask, Help, entity Ask).
        Verse references and quoted scripture stay exactly as the source translation gives them."""
        i18n = getattr(self, 'i18n', None)
        if not i18n: return messages
        try: ins = i18n.output_instruction()
        except Exception: return messages
        if not ins: return messages
        out = [dict(m) for m in messages]
        # small local models follow a trailing instruction better, so repeat it at the end of the last user message
        for m in reversed(out):
            if m.get('role') == 'user':
                m['content'] = (m.get('content') or '') + chr(10) + chr(10) + ins; break
        for m in out:
            if m.get('role') == 'system':
                m['content'] = (m.get('content') or '') + chr(10) + ins; return out
        return [{'role': 'system', 'content': ins}] + out

    def chat_tracked(self, messages, emit, cancel, max_tokens, model, think=False, num_ctx=None, sources=None, prompt_tokens=None, kind=None):
        messages = self._with_output_language(messages)   # BE-47: AI output language setting
        # BE-43: optional Grok Build CLI backend (only when chosen in Settings). One CLI process per user turn;
        # if it is missing, signed out, errors, returns bad JSON, or times out, answer with the local model and say so.
        cli = self.cli_backend()
        if cli is not None:
            import grok_cli as CLIMOD
            emit({'t': 'status', 's': 'Calling the Grok Build CLI…'})
            try:
                text = cli.run(CLIMOD.messages_to_prompt(messages), cancel=cancel)
                if text.strip():
                    return text, {'model': 'Grok Build CLI', 'backend': 'grok_cli'}
                reason = 'empty answer'
            except CLIMOD.CliError as ex:
                reason = ex.reason
            if cancel and cancel(): return '', {'model': model, 'backend': 'grok_cli'}
            local = model
            notice = 'Grok CLI unavailable (%s) — answered with local model %s' % (reason, local)
            if reason == 'signed out': notice += '. ' + CLIMOD.LOGIN_HINT
            emit({'t': 'status', 's': notice})
            tr = PROGRESS.Tracker(self, local, emit, sources=sources, history=self.history(), max_tokens=max_tokens, kind=kind)
            tr.prompt_tokens_est = prompt_tokens
            tr.start()
            try:
                text, st = self.chat(messages, tr.emit, cancel, max_tokens, local, think=think, num_ctx=num_ctx)
            except urllib.error.HTTPError as ex:
                tr.finish(None, cancelled=True)
                raise ValueError(notice + '. The local model also failed: ' + self.http_error_message(ex, local))
            except OSError as ex:
                tr.finish(None, cancelled=True)
                raise ValueError(notice + ". The local model also failed: can't reach Ollama at %s (%s)." % (self.url(), type(ex).__name__))
            except BaseException:
                tr.finish(None, cancelled=True); raise
            tr.finish(st, cancelled=bool(cancel and cancel()))
            st = dict(st or {}); st['backend_notice'] = notice; st['backend'] = 'grok_cli_fallback'
            return text, st
        # Same as chat(), plus progress events. Tokens and returned text/stats are unchanged; progress events are extra lines of type 'progress'.
        tr = PROGRESS.Tracker(self, model, emit, sources=sources, history=self.history(), max_tokens=max_tokens, kind=kind)
        tr.prompt_tokens_est = prompt_tokens
        tr.start()
        try:
            text, st = self.chat(messages, tr.emit, cancel, max_tokens, model, think=think, num_ctx=num_ctx)
        except BaseException:
            tr.finish(None, cancelled=True); raise
        tr.finish(st, cancelled=bool(cancel and cancel()))
        return text, st

    # ---- streaming chat (Ollama /api/chat, NDJSON)
    def chat(self, messages, emit, cancel, max_tokens=500, model=None, think=False, num_ctx=None):
        use = model or self.model(); info = self.model_info(use)
        nctx = int(num_ctx or self.c.get('num_ctx', 16384))
        if info.get('context_length'): nctx = min(nctx, int(info['context_length']))          # BE-16: never ask for more context than the chosen model has
        body = {'model': use, 'messages': messages, 'stream': True, 'keep_alive': self.c.get('keep_alive', '30m'),
                'options': {'temperature': float(self.c.get('temperature', 0.2)), 'num_ctx': nctx, 'num_predict': max_tokens}}
        caps = info.get('capabilities')
        if caps is None or 'thinking' in caps: body['think'] = bool(think)
        # BE-16: a model known not to support thinking is not sent the think flag; Deep then answers normally
        req = urllib.request.Request(self.url() + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        text, st = '', {}
        with urllib.request.urlopen(req, timeout=int(self.c.get('first_token_timeout_s', 180))) as r:
            for line in r:
                if cancel and cancel(): break
                d = json.loads(line); piece = (d.get('message') or {}).get('content') or ''
                th = (d.get('message') or {}).get('thinking')
                if th and not text: emit({'t': 'thinking', '_n': len(th)})   # BE-21: _n = characters in this piece (progress only; not sent on)
                if piece: text += piece; emit({'t': 'tok', 's': piece, '_n': len(piece)})
                if d.get('done'): st = {'prompt_tokens': d.get('prompt_eval_count'), 'output_tokens': d.get('eval_count'), 'model': d.get('model'), 'done_reason': d.get('done_reason'),
                                        'load_duration': d.get('load_duration'), 'prompt_eval_count': d.get('prompt_eval_count'), 'prompt_eval_duration': d.get('prompt_eval_duration'),
                                        'eval_count': d.get('eval_count'), 'eval_duration': d.get('eval_duration')}   # BE-21: timings for the per-model history
        text = re.sub(r'(?s)<think>.*?</think>', '', text).strip()
        return text, st
    # ---- conversations: follow-ups are rewritten into a standalone question; only the verses cited earlier are carried forward
    CHAPTER_KEEP = 40     # max open-chapter verses offered to the pack (budget then trims further)
    REWRITE_SYS = ('You rewrite a follow-up question from a Bible-study chat into ONE standalone question that can be understood without the earlier turns. '
                   'Resolve pronouns and vague phrases ("he", "that", "this verse", "why?") using the earlier questions and the verses cited earlier. '
                   'Keep the user\'s intent and wording as much as possible. Do not answer the question. Reply with the rewritten question only, nothing else.')
    def prior(self, conv, cid):
        """Earlier user questions (short, for rewriting) and the verses cited by earlier answers."""
        turns = conv.turns(cid) if conv and cid else []
        qs = [t['text'] for t in turns if t['role'] == 'user']
        cited = []
        if conv and cid:
            full = conv.get(cid)
            for t in full['turns']:
                if t['role'] == 'assistant' and t.get('meta'):
                    for o in t['meta'].get('cited') or []:
                        if o not in cited: cited.append(o)
        return qs, cited
    def rewrite(self, q, prev_qs, cited, ctx_label):
        if not prev_qs: return q, False
        lines = ['Earlier questions in this chat:'] + ['- ' + x[:200] for x in prev_qs[-3:]]
        if cited: lines.append('Verses cited in earlier answers: ' + ', '.join(refs.label(o) for o in cited[-12:]))
        if ctx_label: lines.append('Open in the reader now: ' + ctx_label[len('Context: '):])
        lines.append('Follow-up question: ' + q)
        try:
            txt, _ = self.chat([{'role': 'system', 'content': self.REWRITE_SYS}, {'role': 'user', 'content': '\n'.join(lines)}], lambda e: None, None, 80, self.small_model(), num_ctx=4096)
        except Exception: return q, False
        txt = re.sub(r'(?s)<think>.*?</think>', '', txt).strip().strip('"“”').split('\n')[0].strip()
        txt = re.sub(r'^(standalone question|rewritten question)\s*:\s*', '', txt, flags=re.I)
        if not txt or len(txt) > 400 or len(txt) < 4: return q, False
        return txt, txt.lower() != q.lower()
    # ---- open-chapter context: rank the chapter's verses by relevance to the question
    def rank_context(self, question, ids, pinned=()):
        terms = [t.lower() for t in re.findall(r"[A-Za-z]{3,}", re.sub(r"'s\b", '', question or '')) if t.lower() not in STORE_STOP]
        score = {o: 0.0 for o in ids}
        if terms and ids:
            ph = ','.join('?' * len(ids))
            try:
                for r in self.s.q("select f.osis, bm25(verse_fts) s from verse_fts f where verse_fts match ? and f.osis in (%s)" % ph, ' OR '.join(dict.fromkeys(terms)), *ids):
                    score[r['osis']] = score.get(r['osis'], 0) + (-r['s'])
            except Exception: pass
        ranked = sorted(ids, key=lambda o: (-(o in pinned), -score.get(o, 0), ids.index(o)))
        return ranked
    def ask(self, d, emit, cancel=None):
        t0 = time.time(); q = str(d.get('question') or '').strip()[:600]
        if not q: raise ValueError('Ask a question.')
        if not self.is_local(): raise ValueError('BIBLE_OLLAMA_HOST must point to this computer.')
        conv = getattr(self, 'conv', None); cid = d.get('conversation_id')
        if conv and not conv.exists(cid): cid = conv.create(); emit({'t': 'conversation', 'id': cid})
        prev_qs, cited_before = self.prior(conv, cid) if conv and cid else ([], [])
        # passage context: what the reader has open (book/chapter, selected verse, translation); can be switched off for one question
        ctx = d.get('context') or {}
        sel = [o for o in ctx.get('verses') or [] if isinstance(o, str)][:6]
        chapter_ids, ctx_label, book_ctx = [], None, None
        if ctx.get('enabled', True) and (sel or ctx.get('ref')):
            try: chapter_ids = self.s.resolve(str(ctx.get('ref'))) if ctx.get('ref') else list(sel)
            except Exception:
                chapter_ids = list(sel)
                if ctx.get('ref') and not sel: chapter_ids, book_ctx = self.book_context(ctx.get('ref'))   # BE-40: bare book name ('Hosea')
            for o in sel:
                if o not in chapter_ids: chapter_ids.append(o)
            if chapter_ids or sel:
                tr = str(ctx.get('translation') or '').upper()
                if sel: span = refs.span_label(sel[0], sel[-1]) if len(sel) > 1 else refs.label(sel[0])
                elif book_ctx: span = book_ctx
                else:
                    first, last = chapter_ids[0], chapter_ids[-1]
                    span = refs.label(first).rsplit(':', 1)[0] if first.split('.')[:2] == last.split('.')[:2] else refs.span_label(first, last)
                ctx_label = 'Context: %s%s' % (span, ' (%s)' % tr if tr else '')
        standalone, rewritten = self.rewrite(q, prev_qs, cited_before, ctx_label)
        if rewritten: emit({'t': 'rewrite', 'standalone': standalone})
        # --- ENTITY HOOK (BE-10): the Summary tab's "Ask local AI" names one person/place/group; everything below is then scoped to it
        ea = self._entity_ask() if d.get('entity') else None
        ent = None
        if d.get('entity'):
            ent = ea.resolve(d['entity']) if ea else None
            if not ent: raise ValueError('That person, place or group is not in the reference data, so it cannot be asked about this way.')
        # focus = selected verses first, then the open chapter ranked by relevance to the standalone question
        # relevance decides WHICH chapter verses survive when the budget is tight; the Sources list itself stays in Bible order
        ranked = self.rank_context(standalone, chapter_ids, pinned=set(sel)) if chapter_ids else []
        chosen = set(ranked[:self.CHAPTER_KEEP]) | set(sel)
        focus = [o for o in ranked if o in chosen]          # relevance order: if the budget trims, the least relevant chapter verses go first
        for o in sel:
            if o in focus: focus.remove(o)
            focus.insert(0, o)
        # context filter: extra passages chosen by the user (+ Context). Saved per conversation unless the request sends its own.
        scope, scope_saved = None, False
        raw_scope = d.get('scope', None)
        if ent and raw_scope is None: raw_scope = {'mode': 'add', 'items': ['entity:' + ent['id']]}   # ENTITY HOOK: the entity's key verses join as candidate evidence
        if raw_scope is None and conv and cid and hasattr(conv, 'get_scope'):
            raw_scope = conv.get_scope(cid); scope_saved = raw_scope is not None
        open_ref = (ctx.get('ref') or (chapter_ids[0] if chapter_ids else None) or (sel[0] if sel else None))
        if raw_scope and getattr(self, 'scopes', None):
            try: scope = self.scopes.build(raw_scope, open_ref)
            except Exception as ex: scope = None; print('scope failed:', repr(ex), flush=True)
        if scope and scope.get('empty'): scope = None
        if conv and cid and hasattr(conv, 'set_scope') and 'scope' in d:
            conv.set_scope(cid, self.scopes.normalize(raw_scope) if getattr(self, 'scopes', None) else None)
        only = bool(scope and scope['mode'] == 'only' and scope['ids'])
        # evidence planner (rules first; the small model only when the rules find nothing) -> answer mode -> recipe -> budgeted pack
        plan = self.planner.plan(standalone)
        if only:                                   # planner: named passages outside the scope are dropped
            keep = []
            for r in plan.get('refs') or []:
                ids = self.retriever.range_all(r[0], r[1])
                if any(o in scope['ids'] for o in ids): keep.append(r)
            plan['scope_refs_dropped'] = [r[2] for r in plan.get('refs') or [] if r not in keep]
            plan['refs'] = keep
            plan['books'] = [b for b in plan.get('books') or [] if any(o.split('.')[0] == b for o in scope['ids'])]
        if self.c.get('planner_llm', True) and not (plan['refs'] or plan['entities'] or plan['strongs']) and len(plan['keywords']) <= 1 and not chapter_ids:
            plan = self.llm_plan(standalone, plan)
        if chapter_ids and not plan['refs'] and (not (plan['entities'] or plan['strongs'] or plan['books']) or re.search(r'\b(?:this|these|here|chapter|passage|verses?|it|above)\b', standalone, re.I)):
            plan['refs'] = [(chapter_ids[0], chapter_ids[-1], refs.span_label(chapter_ids[0], chapter_ids[-1]), len(chapter_ids))]   # the open chapter is the passage asked about
            if plan['mode'] == 'topical': plan['mode'] = 'passage'
        if ent: plan = ea.shape_plan(plan, ent)               # ENTITY HOOK: the entity joins the planner's entities (ontology facts) and keywords
        mode = d.get('mode') if d.get('mode') in MODES.RECIPES else plan['mode']
        deep = bool(d.get('deep'))
        recipe = dict(MODES.RECIPES[mode]); plan['pinned'] = sel
        ans_model, model_note = self.choose_model(d.get('model'), self.model())   # BE-16: dropdown choice, validated against the installed chat models
        ev_budget = self.evidence_budget(ans_model, mode, deep)                  # BE-40: capped to the chosen model's context window
        ev_base = int(self.c.get('evidence_tokens', 7000))
        slack = (lambda extra: extra if ev_budget >= ev_base else 0)             # the +600/+900 slack only when the full budget is in use
        p = self.retriever.gather(standalone, plan, recipe, focus, budget=int(ev_budget * (0.5 if ent else 1)), translations=recipe.get('translations'), scope=scope)
        self._ev_cap = ev_budget + slack(600)
        for o in cited_before[-8:]:                       # carry forward only the verses cited earlier, never whole earlier answers
            if only and o not in scope['ids']: continue
            self._add_cited(p, o)
        # --- GEO HOOK (map worker, app/geo.py): place facts computed in code from data/geo.sqlite, their verses, and a map card.
        # Inert when the question is not about places/distances or geo.sqlite is missing. Distances are never left to the model.
        if getattr(self, 'geo', None):
            try:
                ge = self.geo.evidence_for(standalone, [r[0] for r in plan['refs']] or None, chapter_ids)   # planner refs (start osis of each range)
                if ge and ge.get('facts'):
                    p['geo_facts'] = [CITE.spell_direction(f) for f in ge['facts'][:12]]; p['map_card'] = ge.get('card')
                    for o in (ge.get('verses') or [])[:16]:
                        if only and o not in scope['ids']: continue   # geo honours 'Only search within'
                        self._add_cited(p, o)
                        for it in p['snippets']:
                            if it['id'] == o and it.get('why') == 'cited earlier in this conversation': it['why'] = 'place data (geo.sqlite)'
            except Exception as ex: print('geo evidence failed:', repr(ex), flush=True)
        # --- end GEO HOOK
        # --- REF HOOK (reference reader, app/ref.py): attributed excerpts from the public-domain dictionaries for the people/places/groups the question names.
        # They are 19th/early-20th-century works: shown to the model and the user as interpretation, with the entry named. Inert without data/reference.sqlite.
        if getattr(self, 'ref', None):
            try:
                rids = [e['id'] for e in plan['entities'] if e.get('type') in ('person', 'place', 'group', 'Person', 'Place', 'Group') and e.get('id')][:3]
                if rids and plan['mode'] in ('topical', 'passage', 'word_study', 'timeline', 'harmony', 'compare'):
                    rf = self.ref.evidence_for(standalone, rids)
                    for it in rf:
                        tk = toks(self.line(it))
                        if p['tokens'] + tk <= ev_budget + slack(600): p['snippets'].append(it); p['tokens'] += tk; p.setdefault('ref_sources', []).append({'id': it['id'], 'entry_id': it['entry_id'], 'label': it['why']})
            except Exception as ex: print('reference evidence failed:', repr(ex), flush=True)
            try:                                   # BE-6: the question names a dictionary -> add that dictionary's entry on the subject (exact title match only)
                if self.ref.named_sources(standalone):
                    have = {x['id'] for x in p.get('snippets', [])}
                    rids2 = [e['id'] for e in plan['entities'] if e.get('id')]
                    for it in self.ref.named_evidence(standalone, rids2, plan.get('keywords') or []):
                        if it['id'] in have: continue
                        tk = toks(self.line(it))
                        if p['tokens'] + tk <= ev_budget + slack(600): p['snippets'].append(it); p['tokens'] += tk; p.setdefault('ref_sources', []).append({'id': it['id'], 'entry_id': it['entry_id'], 'label': it['why']})
            except Exception as ex: print('named reference evidence failed:', repr(ex), flush=True)
        # --- end REF HOOK
        # --- ENTITY HOOK: all of the entity's linked dictionary entries (question-relevant passages), then its Study Bible notes if the private db is present
        if ent:
            try:
                items, emeta = ea.evidence(ent, standalone, min(int(self.c.get('entity_evidence_tokens', 3300)), ev_budget))
                mine = {i['id'] for i in items}
                p['snippets'] = [x for x in p['snippets'] if x.get('id') not in mine]; p['ref_sources'] = [x for x in p.get('ref_sources', []) if x['id'] not in mine]
                p['tokens'] = sum(toks(self.line(x)) for x in p['snippets'])
                mine_items = items + ea.study_notes(ent, standalone)
                p['snippets'] = mine_items + p['snippets']      # the entry's own dictionary entries come first in Sources
                for it in mine_items:
                    p['tokens'] += toks(self.line(it))
                    if it.get('entry_id'): p.setdefault('ref_sources', []).append({'id': it['id'], 'entry_id': it['entry_id'], 'label': it['why']})
                p['entity'] = {'id': ent['id'], 'label': ent['label'], 'type': ent['type'], 'entries': emeta['entries'], 'low_confidence_links': emeta['low_confidence_links'], 'study_notes': sum(1 for x in p['snippets'] if x.get('kind') == 'note')}
            except Exception as ex: print('entity evidence failed:', repr(ex), flush=True)
        # --- end ENTITY HOOK
        # --- INTERP HOOK (app/interp.py): when the evidence touches an object or verse tagged as contested/ambiguous/textual-variant (accuracy review), its attributed readings
        # go in as DATA, their key verses become citable Sources, and the answer is checked afterwards (disputed + >= 2 attributed readings + textual variant flagged).
        interp_ev = None
        if getattr(self, 'interp', None):
            try:
                ex_ids = []
                try:
                    pe = self.s.onto_passage((sel or chapter_ids)[:40], 4)['entities'] if (sel or chapter_ids) else {}
                    ex_ids = [e['id'] for t in pe for e in pe[t] if e.get('interp')]
                except Exception: pe = {}
                interp_ev = self.interp.evidence_for(standalone, plan, [i['id'] for i in p['snippets'] if i.get('kind', 'verse') == 'verse'], ex_ids)
                if interp_ev:
                    for f in interp_ev['facts']:
                        tk = toks(self.line(f))
                        if p['tokens'] + tk <= ev_budget + slack(900): p['snippets'].append(f); p['tokens'] += tk
                    for o in interp_ev['verses']:
                        if only and o not in scope['ids']: continue
                        self._add_cited(p, o)
                        for it in p['snippets']:
                            if it['id'] == o and it.get('why') == 'cited earlier in this conversation': it['why'] = 'key verse of a disputed reading (interpretation data)'
                    p['interp'] = [{'id': x['id'], 'label': x['label'], 'status': x['status'], 'status_label': x['status_label']} for x in interp_ev['items']]
            except Exception as ex: interp_ev = None; print('interpretation evidence failed:', repr(ex), flush=True)
        # --- end INTERP HOOK
        if chapter_ids or sel:
            ents = []
            try: ents = self.s.onto_passage((sel or chapter_ids)[:40], 4)['entities']
            except Exception as ex: ents = {}; print('ontology for ask failed:', repr(ex), flush=True)
            names = []
            for t in ('person', 'place', 'event', 'theme', 'covenant'):
                names += ['%s (%s)' % (e['label'], t) for e in (ents.get(t) or [])[:3]]
            if names: p['ontology'] = names[:10]
        p['context'] = {'label': ctx_label, 'verses': sel} if ctx_label else None
        if scope:
            p['scope'] = {'mode': scope['mode'], 'items': scope['items'], 'label': scope['label'], 'errors': scope.get('errors') or [], 'notes': scope.get('notes') or [],
                          'stats': (p.get('stats') or {}).get('scope'), 'saved_for_conversation': scope_saved}
        p['standalone'] = standalone if rewritten else None
        p['mode'] = mode; p['mode_label'] = MODES.label(mode); p['deep'] = deep; p['model'] = ans_model; p['model_note'] = model_note
        p['plan'] = {k: plan.get(k) for k in ('mode', 'strongs', 'books', 'keywords', 'quotes')}
        p['plan'].update({'refs': [r[2] for r in plan['refs']], 'entities': [e['label'] + ' (' + e['type'] + ')' for e in plan['entities']]})
        if conv and cid: conv.add(cid, 'user', q, {'label': ctx_label, 'verses': sel} if ctx_label else None)
        if not p['snippets']:
            msg = 'No verses in the data match this question, so there is nothing to answer from. Try naming a passage.'
            if conv and cid: conv.add(cid, 'assistant', msg)
            emit({'t': 'final', 'text': msg, 'refused': True, 'unsupported': [], 'cited': [], 'label': LABEL, 'conversation_id': cid}); return
        sys_text = MODES.prompt(mode, deep)
        out_tokens = MODES.max_tokens(mode, self.c) + (int(self.c.get('deep_extra_tokens', 2500)) if deep else 0)
        def build_user():   # BE-40: a function so the pre-send trim can rebuild the prompt after dropping snippets
          src = 'Sources:\n' + '\n'.join(self.line(i) for i in p['snippets'])
          try:   # BE-13p2: alternate-language witnesses (LXX, Delitzsch Hebrew NT, Clementine Vulgate) when the question asks about them
              if re.search(r'septuagint|\blxx\b|vulgate|latin|delitzsch|greek old testament|hebrew new testament|douay', (standalone or '') + ' ' + (q or ''), re.I):
                  alt_lines = []
                  for it in [x for x in p['snippets'] if x.get('kind', 'verse') == 'verse'][:6]:
                      for lang, lab in (('grc-lxx', 'Septuagint (Greek translation of the Hebrew, Swete)'), ('heb-del', 'Delitzsch Hebrew NT (Hebrew translation of the Greek, 19th c.)'), ('lat-vul', 'Clementine Vulgate (Latin translation)')):
                          a = self.s.alt(it['id'], lang)
                          for v in a.get('verses', [])[:2]:
                              alt_lines.append('[%s] %s, %s: %s%s' % (refs.label(it['id']), lab, v['src_ref'], v['text'][:400], (' | English: ' + v['english'][:300]) if v.get('english') else ''))
                          for n in a.get('notes', []) if lang == 'lat-vul' else []:
                              alt_lines.append('[%s] Textual note (%s): %s' % (refs.label(it['id']), n['title'], n['note'][:400]))
                  if alt_lines:
                      src += '\nAlternate-language witnesses (TRANSLATIONS, not the original text; say so when you use them, and cite the verse reference):\n' + '\n'.join(alt_lines[:24])
          except Exception: pass
          if p.get('ontology'): src += '\nDATA (people, places, events and themes linked to the open passage; extracted data): ' + '; '.join(p['ontology'])
          if p.get('geo_facts'): src += '\nPLACE DATA (computed by the app from geo.sqlite; distances are straight-line; cite the verses above, not this line): ' + ' | '.join(p['geo_facts'])   # GEO HOOK
          if p.get('ref_sources'): src += '\n(DATA lines from reference works are 19th/early-20th-century dictionaries: name the work when you use one, e.g. "Easton\'s Bible Dictionary (1897) says...", and present it as that author\'s view, not as established fact. Prefer the verses above for what the Bible says.)'   # REF HOOK
          if interp_ev: src += '\n(' + interp_ev['rule'] + ')'   # INTERP HOOK
          if p.get('entity'): src += '\n(This question is about %s (%s). Start from the DATA lines of its dictionary entries: name each work for each claim (for example "Easton says ..., ISBE says ..."), say where the works differ, then support it with the verses. Say so if the entries do not answer.)' % (p['entity']['label'], p['entity']['type'] or 'entity')   # ENTITY HOOK
          if ctx_label: src += '\n(The reader has %s open.)' % ctx_label[len('Context: '):]
          if scope: src += '\n(Context filter: %s.%s)' % (scope['label'], ' Use only these passages.' if scope['mode'] == 'only' else ' These passages were added as context.')
          user = src + '\n\nQuestion: ' + standalone
          if rewritten: user += '\n(The user\'s follow-up was: %s)' % q
          return user
        user, msgs, fit = self.fit_prompt(p, build_user, sys_text, ans_model, out_tokens, pinned=sel)   # BE-40: pre-send safety trim
        p['context_fit'] = dict(fit, evidence_budget=ev_budget, model=ans_model)
        emit({'t': 'pack', **p})   # after the BE-40 trim, so the shown Sources are the ones actually sent
        try:
            text, st = self.chat_tracked(msgs, emit, cancel, out_tokens, ans_model, think=deep, sources=len(p['snippets']), prompt_tokens=p.get('tokens'), kind=('followup' if prev_qs else 'deep' if deep else mode))
            if deep and not text.strip() and not (cancel and cancel()):
                # BE-6 fix: with thinking on, a small model can spend the whole output budget (num_predict) inside its thinking and return no answer.
                # Ask once more without thinking so the user gets an answer instead of an empty one.
                emit({'t': 'status', 's': 'Deep mode used its whole output budget while thinking; answering without thinking.'})
                text, st = self.chat_tracked(msgs, emit, cancel, out_tokens, ans_model, think=False, sources=len(p['snippets']), prompt_tokens=p.get('tokens'), kind=('followup' if prev_qs else 'deep' if deep else mode)); st['deep_fallback'] = 'thinking used the whole output budget; answered without thinking'
        except urllib.error.HTTPError as ex:
            raise ValueError(self.http_error_message(ex, ans_model))   # BE-40: the real reason (e.g. context window exceeded), not a blanket 'ollama pull'
        except OSError as ex: raise ValueError("Can't reach Ollama at %s (%s). Start Ollama." % (self.url(), type(ex).__name__))
        _seen, _out = set(), []                                           # small models can loop: drop repeated identical paragraphs
        for _para in text.split('\n\n'):
            _k = ' '.join(_para.lower().split())
            if _k and _k in _seen: continue
            _seen.add(_k); _out.append(_para)
        text = '\n\n'.join(_out)
        text = CITE.strip_echo(text)                                       # drop echoed NOTE/DATA lines and context instructions
        text = self.expand_short_cites(text, plan, chapter_ids)
        def _sim(sentence, ids):                    # BE-23b: embedding similarity of a sentence to the cited verses
            if not self.sem: return {}
            return dict(self.sem.search(sentence, 'verses', len(ids) + 1, only=list(dict.fromkeys(ids))))
        r = CITE.check(text, p['snippets'], self.s, p.get('geo_facts'), relevance=mode not in ('word_study', 'compare'), sim=_sim)   # word studies link verses by the Hebrew/Greek word, not shared English words                       # strict citation check against this turn's Sources
        kept, dropped, cited = r['text'], r['dropped'], r['cited']
        if not kept.strip() and not dropped:      # BE-6 fix: Deep mode can spend its whole output budget thinking and return no answer at all -> say so
            kept = ('The model returned no answer' + (' (Deep mode: it may have used its whole output budget while thinking)' if deep else '') +
                    '. Try again, or turn Deep off.' )
        # BE-6 fix: if the citation check removed every sentence, only bare headings were left (e.g. "**What the Bible says**" with nothing under it).
        # Say plainly that nothing could be supported instead of showing an empty outline.
        if dropped and not re.sub(r'(?m)^\s*(?:#{1,6}\s*)?(?:\*\*[^*\n]{1,80}\*\*|[-*•]|\d+[.)])?\s*$', '', kept).strip():
            where = (' within the context filter (%s)' % scope['label']) if scope and scope.get('mode') == 'only' else ''
            kept = ('The Sources%s do not give an answer that could be supported with a citation, so nothing is shown. '
                    'The sentences the model wrote were removed by the citation check (listed below). Try naming a passage, or widening the context filter.' % where)
        interp_out = None
        if interp_ev:                                                      # INTERP HOOK: the answer must say it is disputed, name >= 2 readings, flag a textual variant
            ok_i, probs_i = self.interp.check_answer(kept, interp_ev['items'])
            interp_out = {'items': [{k: x[k] for k in ('id', 'label', 'status', 'status_label', 'textual_variant', 'has_red_flag') if k in x} for x in interp_ev['items']], 'model_ok': ok_i, 'problems': probs_i, 'appended': False}
            if not ok_i and kept.strip(): kept = kept + self.interp.appendix(interp_ev['items'], probs_i); interp_out['appended'] = True
            # BE-30: a contested reading with a red/yellow flagged source was used -> the answer itself carries the flag (attribution lines added by the app)
            iflags = self.interp.flags_for(interp_ev['items'])
            if iflags:
                interp_out['flags'] = iflags
                if kept.strip() and '**Source flags on the contested readings used here**' not in kept: kept = kept + self.interp.flag_lines(iflags)
        if conv and cid: conv.add(cid, 'assistant', kept, None, {'cited': cited, 'interp': interp_out, 'unsupported': [x['sentence'] for x in dropped], 'dropped': dropped, 'flagged': r['flagged'], 'mode': mode,
                                                               'model': st.get('model') or ans_model, 'model_note': model_note, 'standalone': standalone if rewritten else None, 'map': p.get('map_card'),
                                                               'scope': ({'label': scope['label'], 'mode': scope['mode'], 'stats': (p.get('stats') or {}).get('scope')} if scope else None)})   # map: GEO HOOK
        _ans_label = GROK_CLI_LABEL if (st or {}).get('backend') == 'grok_cli' else LABEL
        _backend_notice = (st or {}).get('backend_notice')
        emit({'t': 'final', 'text': kept, 'unsupported': [x['sentence'] for x in dropped], 'dropped': dropped, 'flagged': r['flagged'], 'cited': cited, 'added_by_check': r.get('added') or [], 'label': _ans_label, 'backend_notice': _backend_notice, 'conversation_id': cid,
              'context': p['context'], 'scope': p.get('scope'), 'standalone': standalone if rewritten else None, 'mode': mode, 'mode_label': MODES.label(mode), 'deep': deep,
              'interp': interp_out, 'map': p.get('map_card'), 'entity': p.get('entity'), 'model': st.get('model') or ans_model, 'model_note': model_note,   # GEO HOOK: inline map card (app/static/map.js BEMap.renderCard)
              'stats': dict(st, ms=int((time.time() - t0) * 1000), context_tokens=p['tokens'], evidence=p.get('stats'))})
    # ---- optional small-model planner: only when the rules found no reference, entity, Strong's number or keyword
    PLAN_SYS = ('Classify a Bible-study question. Reply with JSON only: {"mode": one of word_study|passage|topical|compare|harmony|timeline, '
                '"refs": [Bible references like "John 3:16" or "Acts 13-14"], "people_places": [names], "keywords": [2-6 English search words]}.')
    def llm_plan(self, q, plan):
        try:
            txt, _ = self.chat([{'role': 'system', 'content': self.PLAN_SYS}, {'role': 'user', 'content': q}], lambda e: None, None, 160, self.small_model(), num_ctx=2048)
            j = json.loads(re.search(r'\{.*\}', txt, re.S).group(0))
        except Exception: return plan
        extra = ' '.join([str(x) for x in (j.get('refs') or [])][:4] + [str(x) for x in (j.get('people_places') or [])][:4])
        p2 = self.planner.plan(q + ' ' + extra) if extra else plan
        kws = [w.lower() for w in (j.get('keywords') or []) if isinstance(w, str) and re.fullmatch(r"[A-Za-z' -]{3,30}", w)][:6]
        p2['keywords'] = list(dict.fromkeys(p2['keywords'] + [k for w in kws for k in w.split() if k not in PLANNER.STOP]))
        if j.get('mode') in MODES.RECIPES and p2['mode'] == 'topical': p2['mode'] = j['mode']
        p2['why'] = p2.get('why', []) + ['small-model plan']
        return p2
    # ---- Help chat (app docs only, section-chunked within a token budget)
    HELP_SYS = ('You are the in-app Help for a personal Bible study explorer. Answer ONLY from the help notes given. Be brief (at most 6 sentences). '
                'Do not answer Bible questions here; point the user to the Ask panel for those. If the notes do not say, say you are not sure.')
    def help(self, d, emit, cancel=None):
        q = str(d.get('question') or '').strip()[:500]
        if not q: raise ValueError('Ask a question about the app.')
        r = help_index.retrieve(q, {'help': self.c.get('help') or {}}); emit({'t': 'pack', 'sections': [{'id': s['id'], 'title': s['title']} for s in r['sections']], 'tokens': r['tokens']})
        notes = '\n\n'.join('## %s\n%s' % (s['title'], s['text']) for s in r['sections'])
        hm, model_note = self.choose_model(d.get('model'), self.small_model())   # BE-16
        text, st = self.chat_tracked([{'role': 'system', 'content': self.HELP_SYS}, {'role': 'user', 'content': 'Help notes:\n' + notes + '\n\nQuestion: ' + q}], emit, cancel, 400, hm, num_ctx=8192, sources=len(r['sections']), kind='help')
        emit({'t': 'final', 'text': text, 'label': 'Help (Grok Build CLI)' if st.get('backend') == 'grok_cli' else 'Help (local model)', 'backend_notice': st.get('backend_notice'), 'model': st.get('model') or hm, 'model_note': model_note, 'stats': st})
