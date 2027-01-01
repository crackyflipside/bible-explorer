"""BE-32: optional bundled local voices for the alternate-language pane (Hebrew, Greek, Latin).

The browser's own speechSynthesis (Windows voices) is tried first by the page. When Windows has no voice for the
language, the page asks this module, which uses an OPTIONAL voice pack in <root>/tts-voices/ (not part of updates):
  tts-voices/site/              piper-tts 1.9.2 + onnxruntime etc., unpacked from pinned wheels (Python 3.11+)
  tts-voices/voices/*.onnx      Piper voices: he_IL-saspeech-medium (Hebrew, male), el_GR-rapunzelina-medium (Greek, female)
  tts-voices/espeak/espeak-ng   eSpeak NG program (Linux) or espeak-ng.exe (Windows), used for Latin and as a Greek fallback
                                (Windows: espeak-ng.exe + libespeak-ng.dll + espeak-ng-data/ from the eSpeak NG 1.52.0 MSI)
  tts-voices/site-cp3xx/        optional unpacked wheels for another Python minor version (Windows cp3xx wheels are tied to one
                                Python version); site/ is preferred, then site-cp<major><minor>/ if site/ does not match
Everything runs locally; nothing is downloaded at run time. Only alternate-language text (open/public-domain) is spoken, never ESV.
"""
import hashlib, io, json, os, re, subprocess, sys, tempfile, threading, wave
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
PACK = Path(os.environ.get('BIBLE_TTS_DIR') or (ROOT / 'tts-voices'))
_lock = threading.Lock()
_voices = {}
_cache = {}

LANGS = {
    'he': {'name': 'Hebrew', 'piper': 'he_IL-saspeech-medium', 'espeak': 'he'},   # BE-50: eSpeak NG Hebrew when the Hebrew Piper voice is not installed
    'grc': {'name': 'Greek', 'piper': 'el_GR-rapunzelina-medium', 'espeak': 'grc'},
    'la': {'name': 'Latin', 'piper': None, 'espeak': 'la'},
}

_dll_dirs = []
_site_cache = {}

def _add_dll_dir(d):
    # Windows: extension modules (onnxruntime .pyd, numpy) find their DLLs only in folders registered here (Python 3.8+).
    if os.name != 'nt' or not hasattr(os, 'add_dll_directory') or not Path(d).is_dir(): return
    k = str(Path(d).resolve())
    if k in _dll_dirs: return
    try:
        os.add_dll_directory(k); _dll_dirs.append(k)
    except OSError:
        pass

def _site_candidates():
    tag = 'cp%d%d' % sys.version_info[:2]
    return [PACK / 'site', PACK / ('site-' + tag)]

def _site_matches(p):
    # Does this unpacked site folder hold binaries for this Python? On Windows a .pyd carries its cp tag
    # (name.cp311-win_amd64.pyd) unless it uses the stable ABI (abi3), which works on any newer Python. Elsewhere: present is enough.
    if not ((p / 'piper_tts').is_dir() or (p / 'piper').is_dir()): return False
    if os.name != 'nt': return True
    key = str(p)
    if key in _site_cache: return _site_cache[key]
    tag = 'cp%d%d' % sys.version_info[:2]
    ok = True
    for f in p.rglob('*.pyd'):
        parts = f.name.split('.')
        t = parts[-2] if len(parts) >= 3 else ''
        if t.endswith(('-win_amd64', '-win32')):
            t = t.rsplit('-', 1)[0]
            if t.startswith('cp') and not t.endswith('t') and t != tag: ok = False; break
    _site_cache[key] = ok
    return ok

def _piper_python_path():
    for p in _site_candidates():
        if _site_matches(p): return p
    return None

def _prepare_site(p):
    sp = str(p)
    if sp not in sys.path: sys.path.insert(0, sp)
    if os.name == 'nt':
        _add_dll_dir(p)
        for d in list(p.glob('*.libs')) + [p / 'onnxruntime' / 'capi', p / 'numpy' / '_core']:
            _add_dll_dir(d)

def _espeak():
    d = PACK / 'espeak'
    for n in ('espeak-ng.exe', 'espeak-ng'):
        if (d / n).is_file(): return d / n
    return None

def _piper_voice(name):
    f = PACK / 'voices' / (name + '.onnx')
    if not f.is_file() or not _piper_python_path(): return None
    with _lock:
        if name not in _voices:
            _prepare_site(_piper_python_path())
            from piper_tts import PiperVoice  # noqa
            _voices[name] = PiperVoice.load(str(f))
        return _voices[name]

LL_DIR = PACK / 'latinlingo'          # LatinLingo add-on: paradee_latin_int8.onnx + config.json
_ll = {'tried': False, 'sess': None, 'vocab': None, 'error': None}

def _latinlingo_files():
    m, c = LL_DIR / 'paradee_latin_int8.onnx', LL_DIR / 'config.json'
    return (m, c) if m.is_file() and c.is_file() and _piper_python_path() else None

def _latinlingo():
    """Load the LatinLingo Paradee model once (CPU, onnxruntime from the voice pack). -> (session, vocab) or None."""
    f = _latinlingo_files()
    if not f or _ll['error']: return None
    with _lock:
        if not _ll['tried']:
            _ll['tried'] = True
            try:
                _prepare_site(_piper_python_path())
                import onnxruntime as ort
                so = ort.SessionOptions(); so.intra_op_num_threads = 2
                _ll['sess'] = ort.InferenceSession(str(f[0]), sess_options=so, providers=['CPUExecutionProvider'])
                _ll['vocab'] = json.loads(f[1].read_text(encoding='utf-8'))['vocab']
            except Exception as ex:
                _ll['error'] = repr(ex); _ll['sess'] = None
    return (_ll['sess'], _ll['vocab']) if _ll['sess'] is not None else None

def engines():
    """Which bundled engines exist, per language."""
    out = {}
    for lang, c in LANGS.items():
        eng = None
        if c['piper'] and (PACK / 'voices' / (c['piper'] + '.onnx')).is_file() and _piper_python_path(): eng = 'piper:' + c['piper']
        elif lang == 'la' and _latinlingo_files() and not _ll['error']: eng = 'latinlingo:paradee-8m'
        elif c['espeak'] and _espeak(): eng = 'espeak:' + c['espeak']
        out[lang] = eng
    return {'pack': str(PACK), 'installed': PACK.is_dir(), 'engines': out,
            'platform': sys.platform, 'python': '%d.%d.%d' % sys.version_info[:3], 'piper_site': str(_piper_python_path() or ''),
            'latin': {'engine': out.get('la'), 'latinlingo_installed': bool(_latinlingo_files()), 'latinlingo_error': _ll['error'],
                      'fallback': 'espeak:la' if _espeak() else None}}

def clean(text, lang):
    t = str(text or '')
    t = t.replace('/', '').replace('\u05be', ' ').replace('\u05c3', '.').replace('\u05c0', ' ')
    t = re.sub(r'[\u0591-\u05af]', '', t) if lang == 'he' else t   # Hebrew cantillation marks are not pronounced
    t = re.sub(r'\s+', ' ', t).strip()
    return t[:4000]

def _piper_wav(name, text, speed):
    v = _piper_voice(name)
    from piper_tts.config import SynthesisConfig
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        v.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0 / max(0.4, min(2.0, speed)), sentence_silence=0.25))
    return buf.getvalue()

ESPEAK_MIN_WPM = 85   # measured: -s 85 and below give the same duration

def _slow_wav(data, factor):
    """Slow a 16-bit PCM wav by 1/factor (factor < 1) without changing pitch: WSOLA with 40 ms windows, pure stdlib."""
    import array, sys
    if factor >= 0.98: return data
    with wave.open(io.BytesIO(data), 'rb') as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2 or ch != 1 or n == 0: return data
    x = array.array('h'); x.frombytes(raw)
    if sys.byteorder != 'little': x.byteswap()
    win = int(sr * 0.04); hop_out = win // 2; hop_in = max(1, int(hop_out * factor)); search = int(sr * 0.01)
    out_len = int(len(x) / factor) + win
    y = [0.0] * out_len; wsum = [0.0] * out_len
    hann = [0.5 - 0.5 * __import__('math').cos(2 * __import__('math').pi * i / win) for i in range(win)]
    # natural continuation of the previous input window, used to pick the best-matching next window
    prev_in = 0; out_pos = 0; first = True
    L = len(x)
    while out_pos + win <= out_len:
        target = prev_in + hop_in if not first else 0
        if target >= L: break
        best = target
        if not first:
            nat = prev_in + hop_out   # what would follow naturally
            lo = max(0, target - search); hi = min(L - win, target + search)
            if hi > lo and nat + win <= L:
                best_score = None
                for cand in range(lo, hi + 1, 4):
                    sc = 0.0
                    for k in range(0, win, 8):
                        d = x[cand + k] - x[nat + k]; sc += d * d
                    if best_score is None or sc < best_score: best_score = sc; best = cand
        for k in range(win):
            if best + k < L:
                y[out_pos + k] += x[best + k] * hann[k]; wsum[out_pos + k] += hann[k]
        prev_in = best; out_pos += hop_out; first = False
    end = out_pos + win // 2
    res = array.array('h', (0 for _ in range(min(end, out_len))))
    for i in range(len(res)):
        v = y[i] / wsum[i] if wsum[i] > 1e-6 else y[i]
        res[i] = int(max(-32768, min(32767, round(v))))
    if sys.byteorder != 'little': res.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(res.tobytes())
    return buf.getvalue()

def _espeak_wav(voice, text, speed):
    exe = _espeak()
    env = dict(os.environ)
    d = exe.parent
    if os.name != 'nt': env['LD_LIBRARY_PATH'] = str(d) + os.pathsep + env.get('LD_LIBRARY_PATH', '')
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / 'o.wav'
        wpm = int(round(150 * max(0.4, min(2.0, speed))))
        cmd = [str(exe), '-v', voice + '+m3', '-s', str(wpm), '-w', str(out), '--stdin']
        if (d / 'espeak-ng-data').is_dir(): cmd[1:1] = ['--path', str(d)]   # eSpeak looks for <path>/espeak-ng-data
        if os.name == 'nt': env['ESPEAK_DATA_PATH'] = str(d)                    # also set for the Windows build
        subprocess.run(cmd, input=text.encode('utf-8'), env=env, timeout=60, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        data = out.read_bytes()
        # eSpeak NG will not speak slower than about 80-85 words per minute, so below that the wav is slowed down
        # afterwards (pitch kept) to reach the requested speed. Used for Latin at 0.5x and 0.4x.
        if wpm < ESPEAK_MIN_WPM:
            data = _slow_wav(data, max(0.3, wpm / float(ESPEAK_MIN_WPM)))
        return data

def _latinlingo_wav(text, speed):
    got = _latinlingo()
    if not got: raise RuntimeError('LatinLingo not available: %s' % (_ll['error'] or 'files missing'))
    sess, vocab = got
    import numpy as np
    from latinlingo.long_form import synthesize_long_latin, synth_paradee_chunk
    sp = max(0.3, min(2.0, speed))
    wav, _ = synthesize_long_latin(text, lambda ipa, s: synth_paradee_chunk(sess, vocab, ipa, s), speed=sp)
    pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype('<i2').tobytes()
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    return buf.getvalue()

def synth(lang, text, speed=0.85):
    """-> (wav bytes, engine) or (None, reason)"""
    if lang not in LANGS: return None, 'unknown language'
    text = clean(text, lang)
    if not text: return None, 'no text'
    key = hashlib.sha1(('%s|%.2f|%s' % (lang, speed, text)).encode()).hexdigest()
    if key in _cache: return _cache[key]
    eng = engines()['engines'].get(lang)
    if not eng: return None, 'no bundled voice for ' + LANGS[lang]['name']
    try:
        if eng.startswith('latinlingo:'):
            try:
                data = _latinlingo_wav(text, speed)
            except Exception as ex:
                _ll['error'] = _ll['error'] or ('synthesis failed: %r' % (ex,))
                if not _espeak(): raise
                eng = 'espeak:la'; data = _espeak_wav('la', text, speed)      # fallback
        else:
            data = _piper_wav(eng.split(':', 1)[1], text, speed) if eng.startswith('piper:') else _espeak_wav(eng.split(':', 1)[1], text, speed)
    except Exception as ex:
        return None, 'bundled voice failed: %r' % (ex,)
    if len(_cache) > 60: _cache.clear()
    _cache[key] = (data, eng)
    return data, eng
