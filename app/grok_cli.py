"""BE-43: optional Grok Build CLI backend (online, only when the user picks it in Settings).

- Local AI (Ollama + dory2.0:4b) is the default backend. The backend choice is saved server-side in
  <private_dir>/ai-backend.json (non-secret preference). It is never switched to Grok automatically.
- In Grok CLI mode the local server spawns ONE process per user request:
      [cli_path, "-p", prompt, "--output-format", "json", "--no-auto-update"]
  with an argument list and shell=False. Never "--always-approve". No API key is involved: the CLI uses
  the owner's own Grok sign-in. This module never reads, copies, or lists the CLI's login/credential files.
- Status checks only test that the CLI file exists. Only the Test button runs one tiny CLI request.
- Hard timeout (default 120 s) kills the process. Missing / signed out / error / bad JSON / timeout ->
  the caller answers with the local model and shows a notice.
"""
import json
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path

BACKENDS = ("local", "grok_cli")
DEFAULT_BACKEND = "local"
DEFAULT_CLI_PATH = r"grok"
DEFAULT_TIMEOUT_S = 120
SETTINGS_FILE = "ai-backend.json"
LOGIN_HINT = "Grok CLI is signed out. Open your own terminal and run: grok login --device-auth"
MAX_PROMPT_CHARS = 60000
MAX_STDOUT_BYTES = 4 * 1024 * 1024
CHILD_ENV_KEEP = ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "PATH", "SYSTEMROOT", "SystemRoot",
                  "TEMP", "TMP", "HOMEDRIVE", "HOMEPATH", "PATHEXT", "COMSPEC", "LANG", "LC_ALL", "USER", "USERNAME")
_META_RE = re.compile(r"[&|;<>`$\"'\n\r\x00*?]")
_WIN_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")
_SIGNED_OUT_RE = re.compile(r"not (?:logged|signed) in|signed out|logged out|unauthenticated|unauthorized|authentication (?:required|failed)|please (?:log|sign) ?in|grok login|no credentials|login required|401", re.I)


class CliError(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(reason)
        self.reason = reason          # short human reason, e.g. "signed out"
        self.detail = detail


def resolve_cli(p):
    """Resolve the neutral default (a bare program name such as 'grok') on PATH; absolute paths pass through."""
    p = (p or "").strip()
    if p and "/" not in p and chr(92) not in p:
        import shutil
        return shutil.which(p) or p
    return p


def validate_cli_path(p):
    """Return (ok, error). A bare program name (looked up on PATH) or an absolute path to an existing file; no shell metacharacters, no arg smuggling."""
    if not isinstance(p, str) or not p.strip():
        return False, "CLI path is empty."
    p = p.strip()
    if "/" not in p and chr(92) not in p:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", p) or p.startswith("-"):
            return False, "CLI program name contains characters that are not allowed."
        import shutil
        if not shutil.which(p):
            return False, "That program was not found on PATH."
        return True, None
    if len(p) > 400:
        return False, "CLI path is too long."
    if _META_RE.search(p):
        return False, "CLI path contains characters that are not allowed."
    if not (p.startswith("/") or _WIN_ABS_RE.match(p) or p.startswith("\\\\")):
        return False, "CLI path must be an absolute path."
    base = re.split(r"[\\/]", p)[-1]
    if base.startswith("-") or " -" in p:
        return False, "CLI path must name a file, not options."
    if not os.path.isfile(p):
        return False, "No file exists at that CLI path."
    return True, None


def child_env():
    """Minimal environment: keeps what the CLI needs to find its own sign-in; never the xAI key variable or BIBLE_PASSWORD."""
    env = {k: os.environ[k] for k in CHILD_ENV_KEEP if k in os.environ}
    env.setdefault("PATH", os.defpath)
    return env


def build_args(cli_path, prompt):
    return [cli_path, "-p", prompt, "--output-format", "json", "--no-auto-update"]


def _text_of(v):
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        parts = []
        for x in v:
            if isinstance(x, str):
                parts.append(x)
            elif isinstance(x, dict) and isinstance(x.get("text"), str):
                parts.append(x["text"])
        return "".join(parts)
    if isinstance(v, dict):
        for k in ("text", "content", "result", "message"):
            if k in v:
                t = _text_of(v[k])
                if t:
                    return t
    return ""


def parse_cli_json(stdout):
    """Parse the CLI's JSON output defensively. Returns (text, error_message_or_None)."""
    s = (stdout or "").strip()
    if not s:
        return None, "empty output"
    obj = None
    try:
        obj = json.loads(s)
    except Exception:
        # tolerate leading log lines: take the last line that parses as a JSON object
        for line in reversed(s.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    obj = json.loads(line)
                    break
                except Exception:
                    continue
    if obj is None:
        return None, "bad JSON"
    if isinstance(obj, str):
        return obj.strip(), None
    if not isinstance(obj, dict):
        return None, "unexpected JSON"
    err = obj.get("error")
    if err or obj.get("is_error") is True or obj.get("ok") is False:
        msg = _text_of(err) if err else ""
        return None, (msg or "CLI reported an error")[:300]
    for k in ("result", "text", "content", "response", "output", "message", "answer"):
        if k in obj:
            t = _text_of(obj[k]).strip()
            if t:
                return t, None
    return None, "no answer text in JSON"


class GrokCliBackend:
    def __init__(self, private_dir, audit=None, timeout_s=None):
        self.settings_path = Path(private_dir) / SETTINGS_FILE
        self.audit = audit
        self.timeout_s = float(timeout_s if timeout_s is not None else os.environ.get("BIBLE_GROK_CLI_TIMEOUT", DEFAULT_TIMEOUT_S))
        self._lock = threading.Lock()
        self.calls = 0          # in-memory counter of CLI spawns (tests / audit only)

    # ---- settings (non-secret) ----
    def read_settings(self):
        d = {}
        try:
            d = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        if not isinstance(d, dict):
            d = {}
        b = d.get("backend") if d.get("backend") in BACKENDS else DEFAULT_BACKEND
        p = d.get("cli_path") if isinstance(d.get("cli_path"), str) and d.get("cli_path").strip() else DEFAULT_CLI_PATH
        return {"backend": b, "cli_path": p}

    def backend(self):
        return self.read_settings()["backend"]

    def save_settings(self, d):
        cur = self.read_settings()
        if "backend" in d:
            if d["backend"] not in BACKENDS:
                raise ValueError("Backend must be 'local' or 'grok_cli'.")
            cur["backend"] = d["backend"]
        if "cli_path" in d and d["cli_path"] is not None:
            p = d["cli_path"]
            if not isinstance(p, str):
                raise ValueError("CLI path must be text.")
            p = p.strip()
            if p != DEFAULT_CLI_PATH:
                ok, err = validate_cli_path(p)
                if not ok:
                    raise ValueError(err)
            elif _META_RE.search(p):
                raise ValueError("CLI path contains characters that are not allowed.")
            cur["cli_path"] = p
        with self._lock:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.settings_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.settings_path)
        self._log("backend_settings_saved", True, {"backend": cur["backend"]})
        return cur

    # ---- status: file existence only, never runs the CLI ----
    def cli_found(self, path=None):
        p = path or self.read_settings()["cli_path"]
        try:
            return os.path.isfile(resolve_cli(p))
        except Exception:
            return False

    def status(self):
        s = self.read_settings()
        found = self.cli_found(s["cli_path"])
        return {
            "backend": s["backend"],
            "default_backend": DEFAULT_BACKEND,
            "backends": [{"id": "local", "label": "Local"}, {"id": "grok_cli", "label": "xAI Grok (online, optional)"}],
            "cli_path": s["cli_path"],
            "default_cli_path": DEFAULT_CLI_PATH,
            "cli_found": found,
            "cli_check": "file_exists_only",
            "timeout_s": self.timeout_s,
            "login_hint": LOGIN_HINT,
            "cli_status_text": ("Grok CLI found at " + s["cli_path"]) if found else ("Grok CLI not found at " + s["cli_path"]),
        }

    def _log(self, event, ok, detail=None):
        if self.audit is not None:
            try:
                self.audit.log_audit(event, ok=ok, detail=detail or {})
            except Exception:
                pass

    # ---- one CLI process per user request ----
    def run(self, prompt, cancel=None, timeout_s=None):
        s = self.read_settings()
        path = resolve_cli(s["cli_path"])
        if not self.cli_found(path):
            self._log("grok_cli_call", False, {"reason": "missing"})
            raise CliError("not found")
        prompt = str(prompt or "")[:MAX_PROMPT_CHARS]
        args = build_args(path, prompt)
        limit = float(timeout_s or self.timeout_s)
        t0 = time.monotonic()
        self.calls += 1
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kw["start_new_session"] = True
        try:
            proc = subprocess.Popen(args, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=child_env(), cwd=str(self.settings_path.parent), **kw)
        except OSError as ex:
            self._log("grok_cli_call", False, {"reason": "spawn_failed", "error": type(ex).__name__})
            raise CliError("could not start", type(ex).__name__)
        deadline = t0 + limit
        out = err = b""
        while True:
            try:
                out, err = proc.communicate(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline or (cancel and cancel()):
                    self._kill(proc)
                    try:
                        out, err = proc.communicate(timeout=5)
                    except Exception:
                        pass
                    if cancel and cancel() and time.monotonic() < deadline:
                        raise CliError("stopped")
                    self._log("grok_cli_call", False, {"reason": "timeout", "timeout_s": limit})
                    raise CliError("timed out")
        ms = (time.monotonic() - t0) * 1000
        out = (out or b"")[:MAX_STDOUT_BYTES]
        so = out.decode("utf-8", "replace")
        se = (err or b"").decode("utf-8", "replace")
        text, perr = parse_cli_json(so)
        if proc.returncode != 0 or perr:
            blob = " ".join([se[-2000:], so[-2000:], perr or ""])
            if _SIGNED_OUT_RE.search(blob):
                reason = "signed out"
            elif proc.returncode != 0:
                reason = "error (exit %s)" % proc.returncode
            else:
                reason = perr or "bad JSON"
            self._log("grok_cli_call", False, {"reason": reason, "exit": proc.returncode, "latency_ms": int(ms)})
            raise CliError(reason)
        self._log("grok_cli_call", True, {"exit": proc.returncode, "latency_ms": int(ms), "output_chars": len(text)})
        return text

    @staticmethod
    def _kill(proc):
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def test(self):
        """Test button: exactly one tiny CLI request."""
        t0 = time.monotonic()
        try:
            text = self.run("Reply with the single word OK.", timeout_s=min(self.timeout_s, 60))
            return {"ok": True, "message": "Grok CLI answered: " + text[:80], "latency_ms": int((time.monotonic() - t0) * 1000)}
        except CliError as ex:
            msg = LOGIN_HINT if ex.reason == "signed out" else "Grok CLI unavailable (%s)." % ex.reason
            return {"ok": False, "reason": ex.reason, "message": msg, "latency_ms": int((time.monotonic() - t0) * 1000)}


def messages_to_prompt(messages):
    """Flatten chat messages (system + evidence + question) into one prompt for the CLI."""
    parts = []
    for m in messages or []:
        role = str(m.get("role") or "user")
        content = m.get("content")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False) if content is not None else ""
        head = {"system": "Instructions", "assistant": "Earlier answer", "user": "Request"}.get(role, role)
        parts.append(head + ":\n" + content)
    parts.append("Answer the Request above directly in your reply. Do not run commands, edit files, or use tools.")
    return "\n\n".join(parts)
