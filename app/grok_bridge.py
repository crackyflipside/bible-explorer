"""BE-43: loopback security guards, per-boot session token, single-use turn nonce, and in-memory audit ring buffer
for the optional Grok Build CLI backend. The cloud HTTP bridge that used to live here was removed in BE-43
(the Grok Build CLI replaces it). This module makes no network calls and reads no API keys or .env files.

Invariants:
- Loopback peer only; loopback Host; loopback Origin when present; Sec-Fetch-Site same-origin/none when present;
  inbound tunnel/proxy headers rejected.
- Ephemeral 256-bit session token per boot, compared with hmac.compare_digest; browser keeps it in memory only.
- Single-use turn_nonce (TTL 60 s, replay -> 409) for user-initiated Grok CLI turns and the Test button.
- In-memory audit ring buffer (last 200 events), never written to disk, no secrets, no prompt or verse text.
"""
import collections
import hmac
import re
import secrets
import threading
import time
from datetime import datetime, timezone

NONCE_TTL_S = 60
MAX_PENDING_NONCES = 32
AUDIT_CAP = 200
LOOPBACK_HOST_RE = re.compile(r"^(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?$", re.IGNORECASE)
LOOPBACK_ORIGIN_RE = re.compile(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?$", re.IGNORECASE)
ALLOWED_SEC_FETCH_SITES = frozenset({"same-origin", "none"})
TUNNEL_HEADERS = ("CF-Connecting-IP", "X-Forwarded-For", "X-Forwarded-Host")


class GrokSecurityError(ValueError):
    def __init__(self, message, status_code=403):
        super().__init__(message)
        self.status_code = status_code


def is_loopback_host(host):
    return isinstance(host, str) and bool(LOOPBACK_HOST_RE.match(host.strip()))


def is_loopback_origin(origin):
    if origin is None:
        return True
    return isinstance(origin, str) and bool(LOOPBACK_ORIGIN_RE.match(origin.strip()))


def is_allowed_sec_fetch_site(val):
    if val is None or val == "":
        return True
    return isinstance(val, str) and val.strip().lower() in ALLOWED_SEC_FETCH_SITES


def _get_header(headers, name):
    if headers is None or not hasattr(headers, "get"):
        return None
    v = headers.get(name)
    if v is not None:
        return v
    nl = name.lower()
    for k, val in headers.items():
        if isinstance(k, str) and k.lower() == nl:
            return val
    return None


class GrokGuard:
    """Guards + session token + turn nonces + audit ring buffer for the Grok CLI backend endpoints."""

    def __init__(self):
        self.session_token = secrets.token_hex(32)
        self._nonce_lock = threading.Lock()
        self._pending_nonces = {}
        self._used_nonces = collections.deque(maxlen=256)
        self._audit_lock = threading.Lock()
        self._audit = collections.deque(maxlen=AUDIT_CAP)
        self._audit_seq = 0
        self.log_audit("server_start", ok=True, detail={"backend_default": "local", "online_backend": "grok_cli"})

    def redact(self, text):
        if not isinstance(text, str):
            return ""
        out = text
        if self.session_token and self.session_token in out:
            out = out.replace(self.session_token, "[REDACTED]")
        return out

    def log_audit(self, event, ok=True, model=None, tool=None, latency_ms=None, detail=None):
        safe = {}
        if isinstance(detail, dict):
            for k, v in detail.items():
                ks = str(k)[:40]
                if isinstance(v, (int, float, bool)) or v is None:
                    safe[ks] = v
                elif isinstance(v, list):
                    safe[ks] = [self.redact(str(x))[:60] for x in v[:12]]
                else:
                    safe[ks] = self.redact(str(v))[:160]
        entry = {
            "seq": 0,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "event": str(event)[:40],
            "ok": bool(ok),
            "model": self.redact(str(model))[:60] if model else None,
            "tool": str(tool)[:40] if tool else None,
            "latency_ms": int(round(latency_ms)) if latency_ms is not None else None,
            "detail": safe,
        }
        with self._audit_lock:
            self._audit_seq += 1
            entry["seq"] = self._audit_seq
            self._audit.append(entry)
        return entry

    def audit_entries(self, limit=100):
        try:
            cap = max(1, min(int(limit or 100), AUDIT_CAP))
        except Exception:
            cap = 100
        with self._audit_lock:
            items = list(self._audit)[-cap:]
        return {"cap": AUDIT_CAP, "total_seq": self._audit_seq, "events": items}

    def check_request_guards(self, headers, client_ip=None, require_session=False):
        if client_ip and client_ip not in ("127.0.0.1", "::1", "localhost"):
            self.log_audit("guard_rejected", ok=False, detail={"reason": "non_loopback_peer"})
            raise GrokSecurityError("Loopback peer required", status_code=403)
        for th in TUNNEL_HEADERS:
            if _get_header(headers, th):
                self.log_audit("guard_rejected", ok=False, detail={"reason": "tunnel_header_" + th})
                raise GrokSecurityError("Inbound tunnel/proxy headers are forbidden on Grok CLI routes", status_code=403)
        if not is_loopback_host(_get_header(headers, "Host")):
            self.log_audit("guard_rejected", ok=False, detail={"reason": "invalid_host"})
            raise GrokSecurityError("Loopback Host header required", status_code=403)
        if not is_loopback_origin(_get_header(headers, "Origin")):
            self.log_audit("guard_rejected", ok=False, detail={"reason": "invalid_origin"})
            raise GrokSecurityError("Loopback Origin header required", status_code=403)
        if not is_allowed_sec_fetch_site(_get_header(headers, "Sec-Fetch-Site")):
            self.log_audit("guard_rejected", ok=False, detail={"reason": "cross_site_sec_fetch"})
            raise GrokSecurityError("Cross-site Sec-Fetch-Site rejected", status_code=403)
        if require_session:
            tok = _get_header(headers, "X-BE-Session-Token") or ""
            if not isinstance(tok, str) or not tok or not hmac.compare_digest(tok.encode("utf-8"), self.session_token.encode("utf-8")):
                self.log_audit("guard_rejected", ok=False, detail={"reason": "invalid_session_token"})
                raise GrokSecurityError("Valid X-BE-Session-Token required", status_code=401)

    def issue_session(self, headers, client_ip=None):
        self.check_request_guards(headers, client_ip=client_ip, require_session=False)
        self.log_audit("session_issued", ok=True, detail={"token_bits": 256})
        return {"session_token": self.session_token, "storage_policy": "memory_only_never_localStorage", "header": "X-BE-Session-Token"}

    def issue_turn_nonce(self, headers, client_ip=None):
        self.check_request_guards(headers, client_ip=client_ip, require_session=True)
        now = time.monotonic()
        nonce = secrets.token_hex(16)
        with self._nonce_lock:
            for k in [k for k, exp in self._pending_nonces.items() if exp <= now]:
                del self._pending_nonces[k]
            if len(self._pending_nonces) >= MAX_PENDING_NONCES:
                del self._pending_nonces[min(self._pending_nonces.items(), key=lambda kv: kv[1])[0]]
            self._pending_nonces[nonce] = now + NONCE_TTL_S
        self.log_audit("nonce_issued", ok=True, detail={"ttl_s": NONCE_TTL_S})
        return {"turn_nonce": nonce, "ttl_s": NONCE_TTL_S}

    def consume_turn_nonce(self, nonce):
        if not isinstance(nonce, str) or not nonce.strip():
            self.log_audit("guard_rejected", ok=False, detail={"reason": "missing_turn_nonce"})
            raise GrokSecurityError("Single-use turn_nonce required for Grok CLI turns", status_code=403)
        n = nonce.strip()
        now = time.monotonic()
        with self._nonce_lock:
            if n in self._used_nonces:
                self.log_audit("guard_rejected", ok=False, detail={"reason": "replayed_turn_nonce"})
                raise GrokSecurityError("turn_nonce already consumed (replay rejected)", status_code=409)
            exp = self._pending_nonces.pop(n, None)
            if exp is None:
                self.log_audit("guard_rejected", ok=False, detail={"reason": "unknown_turn_nonce"})
                raise GrokSecurityError("Invalid or unknown turn_nonce", status_code=403)
            if exp <= now:
                self.log_audit("guard_rejected", ok=False, detail={"reason": "expired_turn_nonce"})
                raise GrokSecurityError("turn_nonce expired; submit again", status_code=403)
            self._used_nonces.append(n)


GrokBridge = GrokGuard   # compatibility alias for existing imports
