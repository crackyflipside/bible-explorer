"""BE-21: live progress for local-AI answers (loading the model, reading the sources, thinking, writing), plus a small per-model history
used for rough time estimates. Read-only towards Ollama (GET /api/ps). The history file lives in <app root>/logs (on the same drive as the app)."""
import json, math, os, threading, time, urllib.request
from pathlib import Path

KEEP = 40            # runs kept per model
LEARN = 20           # runs used for an estimate (exponentially weighted)
DECAY = 0.85         # weight of a run relative to the next newer one
KIND_LABEL = {'topical': 'topical', 'passage': 'passage', 'deep': 'Deep', 'followup': 'follow-up', 'help': 'Help', 'word_study': 'word study', 'compare': 'compare', 'harmony': 'harmony', 'timeline': 'timeline'}
SAVE_EVERY = 1.0     # seconds between progress events while tokens stream


def toks_of(n):
    return max(1, int(round((n or 0) / 3.6))) if n else 1


def fmt_secs(s):
    s = max(0, int(round(s)))
    return '%d s' % s if s < 90 else '%d min' % int(round(s / 60.0)) if s >= 600 else '%s min' % (('%g' % (round(s / 30.0) / 2.0)))


def fmt_range(lo, hi):
    """A plain range, rounded coarsely so it never looks more exact than it is."""
    lo, hi = max(5.0, lo), max(lo, hi)
    if hi < 90:
        r = lambda x: int(max(5, 5 * round(x / 5.0)))
        a, b = r(lo), r(hi)
        return 'about %d s' % b if a == b else 'about %d-%d s' % (a, b)
    def m(x):
        v = x / 60.0
        return max(1, int(round(v))) if v >= 10 else max(0.5, round(v * 2) / 2.0)
    a, b = m(lo), m(hi)
    f = lambda v: '%g' % v
    if a == b: return 'about %s min' % f(b)
    return 'about %s-%s min' % (f(a), f(b))


def gb(n):
    return '%.1f GB' % (n / 1e9) if n < 10e9 else '%d GB' % int(round(n / 1e9))


class History:
    def __init__(self, path):
        self.path = Path(path); self.lock = threading.Lock()

    def load(self):
        try: return json.loads(self.path.read_text(encoding='utf-8'))
        except Exception: return {}

    def runs(self, model):
        d = self.load()
        return list(d.get(model) or [])

    def add(self, model, run):
        with self.lock:
            d = self.load()
            lst = list(d.get(model) or []); lst.append(run); d[model] = lst[-KEEP:]
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix('.tmp'); tmp.write_text(json.dumps(d, indent=1), encoding='utf-8'); os.replace(tmp, self.path)
            except Exception: pass


def _median(xs):
    xs = sorted(x for x in xs if x is not None and x > 0)
    if not xs: return None
    n = len(xs); return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


class Tracker:
    """One answer generation. Wraps the emit function: token events pass through unchanged, progress events ({'t': 'progress'}) are added."""
    def __init__(self, ai, model, emit, sources=None, history=None, poll_s=2.0, record=True, max_tokens=None, kind=None):
        self.ai, self.model, self.out, self.sources = ai, model, emit, sources
        self.hist = history; self.poll_s = poll_s; self.record = record; self.max_tokens = max_tokens
        self.lock = threading.RLock(); self.stop = threading.Event()
        self.t0 = time.time(); self.loaded_at = None; self.first_tok_at = None; self.last_sent = 0
        self.was_loaded = None; self.ps = None; self.think_n = 0; self.out_n = 0; self.thinking_seen = False
        self.prompt_tokens_est = None; self.done = False; self.kind = kind; self.last_eta = None; self.first_eta = None; self.first_basis = None; self.loaded_wall = None

    # ---- Ollama /api/ps (read-only)
    def read_ps(self):
        try:
            with urllib.request.urlopen(self.ai.url() + '/api/ps', timeout=3) as r: return json.loads(r.read()).get('models') or []
        except Exception: return None

    def find(self, models):
        if models is None: return None
        for m in models:
            n = m.get('name') or m.get('model') or ''
            if AI_same(n, self.model): return m
        return None

    def poll_loop(self):
        while not self.stop.is_set():
            models = self.read_ps()
            with self.lock:
                m = self.find(models)
                if models is not None:
                    if self.was_loaded is None: self.was_loaded = m is not None
                    if m is not None and self.loaded_at is None: self.loaded_at = time.time()
                    self.ps = m if m is not None else (False if self.ps is None or self.ps is False else self.ps)
                    if m is None and self.loaded_at is not None: pass
                self.send(force=True)
            self.stop.wait(self.poll_s)

    # ---- lifecycle
    def start(self):
        self.thread = threading.Thread(target=self.poll_loop, daemon=True); self.thread.start()
        return self

    def emit(self, ev):
        t = ev.get('t')
        if t == 'thinking' or t == 'tok':
            with self.lock:
                now = time.time()
                if self.loaded_at is None: self.loaded_at = now
                if t == 'thinking': self.think_n += toks_of(ev.get('_n')); self.thinking_seen = True
                else:
                    self.out_n += toks_of(ev.get('_n'))
                    if self.first_tok_at is None: self.first_tok_at = now
        if '_n' in ev: ev = {k: v for k, v in ev.items() if k != '_n'}   # progress-only field, never sent to the browser
        self.out(ev)
        if t in ('thinking', 'tok'):
            with self.lock: self.send()

    def phase(self):
        if self.out_n: return 'writing'
        if self.loaded_at is not None or self.thinking_seen: return 'reading'
        return 'loading'

    def placement(self):
        m = self.ps
        if not m or m is False: return None
        size, vram = m.get('size') or 0, m.get('size_vram') or 0
        if not size: return None
        gpu = int(round(100.0 * min(vram, size) / size)); gpu = max(0, min(100, gpu))
        return {'size': size, 'size_vram': vram, 'gpu_pct': gpu, 'cpu_pct': 100 - gpu,
                'text': '%s, %d%% GPU / %d%% CPU' % (gb(size), gpu, 100 - gpu) if 0 < gpu < 100 else ('%s, on the GPU' % gb(size) if gpu >= 100 else '%s, on the CPU' % gb(size))}

    # ---- estimate
    def model_size(self):
        m = self.ps
        if m and m is not False and m.get('size'): return m['size']
        try:
            info = self.ai.model_info(self.model); return info.get('size_bytes')
        except Exception: return None

    # ---- learned speeds (exponentially weighted, newest runs weigh most)
    def learn(self):
        runs = self.hist.runs(self.model)[-LEARN:] if self.hist else []
        n = len(runs)
        def ew(vals):
            num = den = 0.0
            k = len(vals)
            for i, v in enumerate(vals):      # i = 0 oldest
                if v is None or v <= 0: continue
                w = DECAY ** (k - 1 - i)
                num += w * v; den += w
            return num / den if den else None
        out = {'n': n}
        out['cold_load'] = ew([r.get('load_s') for r in runs if r.get('cold')])
        out['warm_load'] = ew([r.get('load_s') for r in runs if not r.get('cold')])
        out['prompt_tps'] = ew([r.get('prompt_tps') for r in runs])
        out['gen_tps'] = ew([r.get('gen_tps') for r in runs])
        kind = self.kind
        same = [r.get('output_tokens') for r in runs if kind and r.get('kind') == kind]
        out['out_kind_n'] = len([x for x in same if x])
        out['output_tokens'] = ew(same) if out['out_kind_n'] >= 2 else ew([r.get('output_tokens') for r in runs])
        out['output_by_kind'] = out['out_kind_n'] >= 2
        # spread of total time: relative deviation of actual totals, if recorded
        return out

    def estimate(self, phase):
        L = self.learn()
        n = L['n']; now = time.time(); el = now - self.t0
        size = self.model_size() or 6e9; sgb = size / 1e9
        rough_load = sgb / 0.4
        rough_ptps = max(20.0, 1500.0 / max(1.0, sgb))
        rough_gtps = max(1.5, 150.0 / max(1.0, sgb))
        cold = self.was_loaded is False
        learned_load = (L['cold_load'] if cold else L['warm_load'])
        load = learned_load or (rough_load if cold or self.was_loaded is None else 1.0)
        ptps = L['prompt_tps'] or rough_ptps
        gtps = L['gen_tps'] or rough_gtps
        expected_out = L['output_tokens'] or (min(self.max_tokens, 700) if self.max_tokens else 700)
        prompt_tokens = self.prompt_tokens_est or 3000
        # pieces, estimated separately
        if phase == 'loading':
            total = max(2.0, load - el) + (prompt_tokens / 1000.0) * (1000.0 / ptps) + expected_out / gtps
        elif phase == 'reading':
            t_read = now - (self.loaded_at or self.t0)
            if self.thinking_seen and self.think_n > 5 and t_read > 3:
                rate = self.think_n / t_read
                total = max(5.0, (expected_out * 0.6) / max(rate, 0.1)) + expected_out / gtps
            else:
                total = max(2.0, (prompt_tokens / 1000.0) * (1000.0 / ptps) - t_read) + expected_out / gtps
        else:
            t_gen = now - (self.first_tok_at or now)
            rate = (self.out_n / t_gen) if (self.out_n > 8 and t_gen > 2) else gtps
            total = max(0.0, expected_out - self.out_n) / max(rate, 0.1)
            if self.max_tokens and self.out_n >= self.max_tokens - 2: total = 2.0
        if n == 0:
            spread = 0.6; basis = 'rough estimate from the model size; no earlier answers with this model yet'; rough = True
        else:
            spread = max(0.15, 0.55 / math.sqrt(n))
            basis = 'based on %d earlier answer%s with this model' % (n, '' if n == 1 else 's')
            if L['output_by_kind'] and self.kind: basis += ', answer length from %s answers' % KIND_LABEL.get(self.kind, self.kind)
            rough = False
        lo, hi = total * (1 - spread), total * (1 + spread)
        if self.first_eta is None and phase in ('loading', 'reading'):
            self.first_eta = fmt_range(lo, hi).replace(' left', ''); self.first_basis = basis
        self.last_eta = {'lo_s': int(lo), 'hi_s': int(hi), 'text': fmt_range(lo, hi) + ' left'}
        return {'lo_s': int(lo), 'hi_s': int(hi), 'text': fmt_range(lo, hi) + ' left', 'basis': basis, 'rough': rough, 'runs': n,
                'learned': {'cold_load_s': L['cold_load'], 'warm_load_s': L['warm_load'], 'prompt_s_per_1k': (1000.0 / ptps) if ptps else None, 'gen_tps': gtps, 'answer_tokens': expected_out}}

    def snapshot(self):
        ph = self.phase(); now = time.time()
        d = {'t': 'progress', 'phase': ph, 'model': self.model, 'elapsed_s': int(now - self.t0), 'sources': self.sources,
             'thinking_tokens': self.think_n, 'output_tokens': self.out_n, 'placement': self.placement()}
        if ph == 'loading':
            d['phase_text'] = 'Loading %s into memory' % self.model
        elif ph == 'reading':
            src = ('Reading %d sources' % self.sources) if self.sources else 'Reading the sources'
            d['phase_text'] = src + (' / thinking (%d tokens)' % self.think_n if self.thinking_seen else '')
        else:
            tg = now - (self.first_tok_at or now)
            d['phase_text'] = 'Writing answer'
            d['gen_tps'] = round(self.out_n / tg, 1) if tg > 1 and self.out_n > 1 else None
        try: d['eta'] = self.estimate(ph)
        except Exception: d['eta'] = None
        return d

    def send(self, force=False):
        now = time.time()
        if not force and now - self.last_sent < SAVE_EVERY: return
        self.last_sent = now
        try: self.out(self.snapshot())
        except Exception: pass

    def finish(self, st, cancelled=False):
        self.stop.set(); self.done = True
        actual = time.time() - self.t0
        if not cancelled and st:
            try:
                self.out({'t': 'timing', 'actual_s': round(actual, 1), 'estimate': getattr(self, 'last_eta', None), 'first_estimate': self.first_eta, 'first_basis': self.first_basis, 'model': self.model})
            except Exception: pass
        if not self.record or cancelled or not self.hist or not st: return
        try:
            ns = 1e9
            load_s = (st.get('load_duration') or 0) / ns
            pe_n, pe_d = st.get('prompt_eval_count') or 0, (st.get('prompt_eval_duration') or 0) / ns
            ev_n, ev_d = st.get('eval_count') or 0, (st.get('eval_duration') or 0) / ns
            if not ev_n: return
            run = {'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'cold': bool(self.was_loaded is False or load_s > 2.0), 'load_s': round(load_s, 2),
                   'prompt_tokens': pe_n, 'prompt_tps': round(pe_n / pe_d, 1) if pe_d > 0 and pe_n and (pe_n / pe_d) < 3000 else None,   # cached prompt (KV cache) gives a fake speed; not learned
                   'output_tokens': ev_n + self.think_n, 'answer_tokens': ev_n, 'gen_tps': round(ev_n / ev_d, 2) if ev_d > 0 else None,
                   'thinking_tokens': self.think_n, 'kind': self.kind, 'total_s': round(actual, 1)}
            self.hist.add(self.model, run)
        except Exception: pass


def AI_same(a, b):
    return a == b or a + ':latest' == b or b + ':latest' == a
