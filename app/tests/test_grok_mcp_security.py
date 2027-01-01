"""BE-43: security tests for the Grok CLI backend guards (loopback, session token, single-use nonce, audit)
and the read-only stdio Bible MCP server. The cloud bridge tests were removed with the bridge."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import grok_bridge as GROKMOD
import bible_mcp_server as MCPMOD
import grok_cli as CLIMOD


def mcp_call(lines):
    proc = subprocess.Popen([sys.executable, str(APP / "bible_mcp_server.py")], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, _ = proc.communicate(("\n".join(lines) + "\n").encode("utf-8"), timeout=60)
    return [json.loads(l) for l in out.decode("utf-8").splitlines() if l.strip()]


class TestStdioMCPServer(unittest.TestCase):
    def test_initialize_list_and_read_tools(self):
        res = mcp_call([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_corpus_summary", "arguments": {}}}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "lookup_passage", "arguments": {"ref": "John 3:16", "translation": "KJV"}}}),
        ])
        self.assertIn("serverInfo", res[0]["result"])
        names = {t["name"] for t in res[1]["result"]["tools"]}
        self.assertEqual(names, {"lookup_passage", "search_verses", "get_cross_references", "get_word_morphology",
                                 "concordance_strong", "search_entities", "get_passage_entities", "get_corpus_summary"})
        for bad in ("shell", "exec", "read_file", "write_file", "fetch_url", "mcp_connect"):
            self.assertNotIn(bad, names)
        summary = json.loads(res[2]["result"]["content"][0]["text"])
        self.assertTrue(summary["read_only"])
        passage = json.loads(res[3]["result"]["content"][0]["text"])
        self.assertEqual(passage["verses"][0]["osis"], "John.3.16")

    def test_rejects_unknown_tool_bad_args_and_malformed_json(self):
        res = mcp_call([
            "{not valid json",
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "run_shell", "arguments": {"cmd": "id"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "lookup_passage", "arguments": {"ref": "John 3:16", "evil": True}}}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "lookup_passage", "arguments": {"ref": "John 3:16", "limit": 9999}}}),
        ])
        self.assertEqual([r["error"]["code"] for r in res], [-32700, -32601, -32602, -32602, -32602])


class TestGuards(unittest.TestCase):
    def setUp(self):
        self.g = GROKMOD.GrokGuard()

    def test_ephemeral_token(self):
        self.assertEqual(len(self.g.session_token), 64)
        self.assertNotEqual(self.g.session_token, GROKMOD.GrokGuard().session_token)

    def test_loopback_and_browser_request_guards(self):
        good = {"Host": "127.0.0.1:8796", "Origin": "http://127.0.0.1:8796", "Sec-Fetch-Site": "same-origin"}
        self.g.check_request_guards(good, client_ip="127.0.0.1")
        bad = [
            ({"Host": "evil.com"}, "127.0.0.1"),
            ({}, "127.0.0.1"),
            ({"Host": "127.0.0.1:8796", "Origin": "https://attacker.example"}, "127.0.0.1"),
            ({"Host": "127.0.0.1:8796", "Sec-Fetch-Site": "cross-site"}, "127.0.0.1"),
            ({"Host": "127.0.0.1:8796", "CF-Connecting-IP": "1.2.3.4"}, "127.0.0.1"),
            ({"Host": "127.0.0.1:8796", "X-Forwarded-For": "1.2.3.4"}, "127.0.0.1"),
            ({"Host": "127.0.0.1:8796", "X-Forwarded-Host": "evil.com"}, "127.0.0.1"),
            (good, "192.168.1.50"),
        ]
        for h, ip in bad:
            with self.assertRaises(GROKMOD.GrokSecurityError) as cm:
                self.g.check_request_guards(h, client_ip=ip)
            self.assertEqual(cm.exception.status_code, 403)
        for h in (good, {**good, "X-BE-Session-Token": "wrong"}):
            with self.assertRaises(GROKMOD.GrokSecurityError) as cm:
                self.g.check_request_guards(h, client_ip="127.0.0.1", require_session=True)
            self.assertEqual(cm.exception.status_code, 401)
        self.g.check_request_guards({**good, "X-BE-Session-Token": self.g.session_token}, client_ip="127.0.0.1", require_session=True)

    def test_single_use_turn_nonce(self):
        hdrs = {"Host": "127.0.0.1:8796", "X-BE-Session-Token": self.g.session_token}
        n = self.g.issue_turn_nonce(hdrs, client_ip="127.0.0.1")["turn_nonce"]
        with self.assertRaises(GROKMOD.GrokSecurityError) as cm:
            self.g.consume_turn_nonce(None)
        self.assertEqual(cm.exception.status_code, 403)
        self.g.consume_turn_nonce(n)
        with self.assertRaises(GROKMOD.GrokSecurityError) as cm:
            self.g.consume_turn_nonce(n)
        self.assertEqual(cm.exception.status_code, 409)
        n2 = self.g.issue_turn_nonce(hdrs, client_ip="127.0.0.1")["turn_nonce"]
        self.g._pending_nonces[n2] = time.monotonic() - 1
        with self.assertRaises(GROKMOD.GrokSecurityError) as cm:
            self.g.consume_turn_nonce(n2)
        self.assertEqual(cm.exception.status_code, 403)
        with self.assertRaises(GROKMOD.GrokSecurityError):
            self.g.issue_turn_nonce({"Host": "127.0.0.1:8796"}, client_ip="127.0.0.1")

    def test_audit_ring_has_no_session_token(self):
        self.g.issue_session({"Host": "localhost:8796"}, client_ip="127.0.0.1")
        self.g.log_audit("x", detail={"leak": "token " + self.g.session_token})
        blob = json.dumps(self.g.audit_entries())
        self.assertNotIn(self.g.session_token, blob)
        self.assertLessEqual(len(self.g.audit_entries(1000)["events"]), GROKMOD.AUDIT_CAP)

    def test_frontend_token_never_uses_web_storage(self):
        js = (APP / "static" / "grok-mcp.js").read_text(encoding="utf-8")
        code_only = "\n".join(l for l in js.splitlines() if not l.strip().startswith("*") and not l.strip().startswith("/*"))
        for bad in ("localStorage", "sessionStorage", "document.cookie"):
            self.assertNotIn(bad, code_only)


class TestApiBridgeRemoved(unittest.TestCase):
    """Nothing in app code reads an xAI API key / model env, reads the local env file, or names the xAI API host."""

    SKIP_DIRS = {"__pycache__", "vendor", "latinlingo"}

    def app_files(self):
        for base in (APP, ROOT / "tools", ROOT / "docs"):
            if not base.exists():
                continue
            for p in base.rglob("*"):
                if p.is_file() and not (set(p.relative_to(ROOT).parts) & self.SKIP_DIRS) and p.suffix in (".py", ".js", ".html", ".css", ".md", ".json", ".ps1", ".mjs"):
                    yield p

    def test_no_api_bridge_strings_in_app_code(self):
        needles = ["api.x" + ".ai", "XAI_" + "API_KEY", "XAI_" + "MODEL", ".env" + ".local", "hasXai" + "Key", "api_key_" + "configured",
                   "chat/" + "completions", "grok-" + "4.7", "grok-" + "4-fast"]
        hits = []
        for p in self.app_files():
            if p.name.startswith(".env"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for n in needles:
                if n in txt:
                    hits.append(f"{p.relative_to(ROOT)}: {n}")
        self.assertEqual(hits, [])

    def test_bridge_module_has_no_http_client(self):
        txt = (APP / "grok_bridge.py").read_text(encoding="utf-8")
        for bad in ("urllib", "http.client", "ssl", "urlopen"):
            self.assertNotIn(bad, txt)

    def test_cli_child_env_excludes_secrets(self):
        old = {k: os.environ.get(k) for k in ("XAI_" + "API_KEY", "BIBLE_PASSWORD")}
        try:
            os.environ["XAI_" + "API_KEY"] = "placeholder-not-a-key"
            os.environ["BIBLE_PASSWORD"] = "placeholder-pw"
            env = CLIMOD.child_env()
            self.assertNotIn("XAI_" + "API_KEY", env)
            self.assertNotIn("BIBLE_PASSWORD", env)
        finally:
            for k, v in old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
