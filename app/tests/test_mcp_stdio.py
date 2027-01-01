#!/usr/bin/env python3
"""Standalone smoke test for the read-only local stdio MCP server. Run: python3 app/tests/test_mcp_stdio.py"""
import ast, hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
TOOLS = {"lookup_passage", "search_verses", "get_cross_references", "get_word_morphology",
         "concordance_strong", "search_entities", "get_passage_entities", "get_corpus_summary"}


def run(script, requests):
    env = dict(os.environ)
    with tempfile.TemporaryDirectory() as cwd:
        p = subprocess.run([sys.executable, str(APP / script)], input="".join(json.dumps(r) + "\n" for r in requests),
                           capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env, timeout=60)
    return p, [json.loads(l) for l in p.stdout.splitlines() if l.strip()]


class StdioMCP(unittest.TestCase):
    def test_imports_no_network_modules(self):
        tree = ast.parse((APP / "bible_mcp_server.py").read_text(encoding="utf-8"))
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module:
                mods.add(n.module.split(".")[0])
        self.assertFalse(mods & {"socket", "http", "urllib", "socketserver", "subprocess", "requests"}, mods)

    @unittest.skipUnless((ROOT / "data" / "bible.sqlite").is_file(), "open data not built")
    def test_standalone_read_only(self):
        dbs = [ROOT / "data" / "bible.sqlite", ROOT / "data" / "ontology.sqlite"]
        dbs = [d for d in dbs if d.is_file()]
        req = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "lookup_passage", "arguments": {"ref": "John 3:16", "translation": "KJV"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "write_file", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "get_corpus_summary", "arguments": {}}},
        ]
        before = [(d.stat().st_size, d.stat().st_mtime_ns) for d in dbs]
        for script in ("bible_mcp_server.py", "grok_mcp_server.py"):
            p, res = run(script, req)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual([r["id"] for r in res], [1, 2, 3, 4, 5])
            self.assertEqual({t["name"] for t in res[1]["result"]["tools"]}, TOOLS)
            passage = json.loads(res[2]["result"]["content"][0]["text"])
            self.assertEqual(passage["translation"], "KJV")
            self.assertEqual(passage["verses"][0]["osis"], "John.3.16")
            self.assertIn("error", res[3])
            self.assertTrue(json.loads(res[4]["result"]["content"][0]["text"])["read_only"])
        self.assertEqual(before, [(d.stat().st_size, d.stat().st_mtime_ns) for d in dbs])


if __name__ == "__main__":
    unittest.main(verbosity=2)
