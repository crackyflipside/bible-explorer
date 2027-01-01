"""BE-50: optional downloadable voice pack for the Hear button (same pattern as language packs).

The voice pack is NOT in the repository. A manifest (voice-packs.json, shipped in the repo root) lists the pack:
  {"packs": [{"id", "platform", "version", "file", "url", "sha256", "size", "contents", "license_notes"}]}
The pack is fetched over HTTPS only when the user presses Download, and its SHA256 must match the manifest before
anything is extracted. A user can also install a pack zip they already have (checked against the same SHA256).
The zip holds one top folder tts-voices/ and is extracted to <root>/tts-voices/. Only files under tts-voices/ are written.
"""
import hashlib, io, json, os, shutil, sys, tempfile, threading, time, urllib.request, zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
MAX_PACK_BYTES = 900 * 1024 * 1024
ALLOWED_TOP = {'tts-voices'}


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%S')


class VoicePacks:
    def __init__(self, root=None, pack_dir=None, manifest_path=None, allow_http_local=False):
        self.root = Path(root or ROOT)
        self.pack_dir = Path(pack_dir or os.environ.get('BIBLE_TTS_DIR') or (self.root / 'tts-voices'))
        self.manifest_path = Path(manifest_path or (self.root / 'voice-packs.json'))
        self.allow_http_local = allow_http_local
        self.progress = {'state': 'idle'}
        self.lock = threading.Lock()

    # ---------- manifest ----------
    def manifest(self):
        try:
            d = json.loads(self.manifest_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {'packs': [], 'error': 'No voice pack manifest (voice-packs.json) is present.'}
        except Exception as ex:
            return {'packs': [], 'error': 'Could not read the voice pack manifest (%s).' % type(ex).__name__}
        packs = []
        for p in d.get('packs') or []:
            if isinstance(p, dict) and p.get('id') and p.get('sha256'):
                packs.append({k: p.get(k) for k in ('id', 'platform', 'version', 'file', 'url', 'sha256', 'size', 'contents', 'license_notes', 'python')})
        return {'packs': packs}

    def platform_id(self):
        return 'windows-x64' if os.name == 'nt' else 'linux-x64' if sys.platform.startswith('linux') else sys.platform

    def pick(self, pack_id=None):
        man = self.manifest()
        packs = man['packs']
        if pack_id:
            p = next((x for x in packs if x['id'] == pack_id), None)
        else:
            p = next((x for x in packs if x.get('platform') == self.platform_id()), None) or (packs[0] if packs else None)
        if not p:
            raise ValueError(man.get('error') or 'No voice pack is listed for this computer.')
        return p

    # ---------- status ----------
    def status(self):
        import tts as TTSMOD
        eng = TTSMOD.engines()
        man = self.manifest()
        p = None
        try:
            p = self.pick()
        except ValueError:
            pass
        rec = None
        rp = self.pack_dir / 'installed-pack.json'
        if rp.is_file():
            try:
                rec = json.loads(rp.read_text(encoding='utf-8'))
            except Exception:
                rec = None
        engines = eng.get('engines') or {}
        return {'installed': self.pack_dir.is_dir(), 'engines': engines, 'any_engine': any(engines.values()),
                'platform': self.platform_id(), 'python': eng.get('python'), 'pack': p, 'record': rec,
                'manifest_error': man.get('error'), 'progress': dict(self.progress),
                'download_available': bool(p and p.get('url'))}

    # ---------- download / verify / extract ----------
    def _check_url(self, url):
        from urllib.parse import urlparse
        u = urlparse(url)
        if u.scheme == 'https':
            return
        if self.allow_http_local and u.scheme == 'http' and u.hostname in ('127.0.0.1', 'localhost'):
            return
        raise ValueError('Only HTTPS addresses are allowed for the voice pack.')

    def _fetch(self, url):
        self._check_url(url)
        req = urllib.request.Request(url, headers={'User-Agent': 'BibleExplorer-voice-pack'})
        with urllib.request.urlopen(req, timeout=300) as r:
            self._check_url(r.geturl())
            data = r.read(MAX_PACK_BYTES + 1)
        if len(data) > MAX_PACK_BYTES:
            raise ValueError('The download is larger than allowed.')
        return data

    def install(self, pack_id=None):
        p = self.pick(pack_id)
        if not p.get('url'):
            raise ValueError('The voice pack download is not published yet. Install a voice pack zip you already have instead.')
        with self.lock:
            self.progress = {'state': 'downloading', 'id': p['id']}
            try:
                data = self._fetch(p['url'])
                r = self.install_bytes(data, p)
            except Exception as ex:
                self.progress = {'state': 'failed', 'error': str(ex)}
                raise
            self.progress = {'state': 'installed', **r}
            return r

    def install_bytes(self, data, p=None):
        p = p or self.pick()
        self.progress = {'state': 'verifying', 'id': p['id']}
        got = hashlib.sha256(data).hexdigest()
        if got.lower() != str(p['sha256']).lower():
            self.progress = {'state': 'failed', 'error': 'checksum mismatch'}
            raise ValueError('Checksum mismatch: the voice pack was rejected and nothing was installed.')
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError('The voice pack is not a valid zip file.')
        names = z.namelist()
        for n in names:
            parts = Path(n.replace('\\', '/')).parts
            if not parts or parts[0] not in ALLOWED_TOP or '..' in parts or n.startswith(('/', '\\')) or ':' in n:
                raise ValueError('The voice pack contains an unexpected path and was rejected: %s' % n[:80])
        tmp = Path(tempfile.mkdtemp(prefix='voicepack-', dir=str(self.root if os.access(self.root, os.W_OK) else tempfile.gettempdir())))
        try:
            self.progress = {'state': 'extracting', 'id': p['id']}
            for info in z.infolist():
                if info.is_dir():
                    continue
                rel = Path(info.filename.replace('\\', '/'))
                dest = tmp / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(dest, 'wb') as out:
                    shutil.copyfileobj(src, out)
                mode = (info.external_attr >> 16) & 0o777
                if mode & 0o111:
                    try:
                        os.chmod(dest, 0o755)
                    except OSError:
                        pass
            new = tmp / 'tts-voices'
            if not new.is_dir():
                raise ValueError('The voice pack does not contain a tts-voices folder.')
            (new / 'installed-pack.json').write_text(json.dumps({'id': p['id'], 'version': p.get('version'), 'sha256': got,
                                                                 'installed_at': _now()}), encoding='utf-8')
            old = None
            if self.pack_dir.exists():
                old = self.pack_dir.with_name(self.pack_dir.name + '.old-%d' % int(time.time()))
                self.pack_dir.rename(old)
            shutil.move(str(new), str(self.pack_dir))
            if old is not None:
                shutil.rmtree(old, ignore_errors=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        import tts as TTSMOD
        TTSMOD._voices.clear()
        TTSMOD._cache.clear()
        return {'ok': True, 'id': p['id'], 'sha256': got, 'engines': TTSMOD.engines().get('engines')}

    def remove(self):
        if self.pack_dir.is_dir():
            shutil.rmtree(self.pack_dir)
        import tts as TTSMOD
        TTSMOD._voices.clear()
        TTSMOD._cache.clear()
        return {'ok': True, 'installed': False}
