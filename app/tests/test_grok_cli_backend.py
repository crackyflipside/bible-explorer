"""BE-43: optional Grok Build CLI backend tests, using stub 'grok' executables on the test machine (no real CLI, no network)."""
import json
import os
import stat
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import grok_cli as CLIMOD
import ai as AIMOD
import store as STOREMOD

STUB = r'''#!{py}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
log = os.path.join(here, "calls.log")
if log:
    with open(log, "a") as f:
        f.write(json.dumps({{"argv": sys.argv[1:], "env_keys": sorted(os.environ.keys())}}) + "\n")
def rd(n, dflt):
    try:
        return open(os.path.join(here, n)).read().strip()
    except OSError:
        return dflt
mode = rd("mode", "ok")
if mode == "signed_out":
    sys.stderr.write("Error: not signed in. Run grok login to continue.\n"); sys.exit(1)
if mode == "bad_json":
    print("this is not json"); sys.exit(0)
if mode == "sleep":
    time.sleep(30); print(json.dumps({{"result": "late"}})); sys.exit(0)
if mode == "error":
    sys.stderr.write("boom\n"); sys.exit(2)
shape = rd("shape", "result")
print(json.dumps({{shape: "Stub Grok answer [John 3:16]."}}))
'''


def make_stub(d, name="grok"):
    p = Path(d) / name
    p.write_text(STUB.format(py=sys.executable), encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return str(p)


def log_lines(p):
    try:
        return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
    except FileNotFoundError:
        return []


class CliBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.priv = Path(self.tmp.name) / "priv"
        self.priv.mkdir()
        self.stub = make_stub(self.tmp.name)
        self.log = str(Path(self.tmp.name) / "calls.log")
        self.cli = CLIMOD.GrokCliBackend(self.priv, timeout_s=2)

    def tearDown(self):
        self.tmp.cleanup()

    def set_mode(self, m):
        (Path(self.tmp.name) / "mode").write_text(m)

    def set_shape(self, s):
        (Path(self.tmp.name) / "shape").write_text(s)

    def use_stub(self, backend="grok_cli"):
        self.cli.save_settings({"backend": backend, "cli_path": self.stub})


class TestSettings(CliBase):
    def test_local_is_default_and_choice_is_saved(self):
        st = self.cli.status()
        self.assertEqual(st["backend"], "local")
        self.assertEqual(st["default_backend"], "local")
        self.assertEqual([b["id"] for b in st["backends"]], ["local", "grok_cli"])
        self.assertEqual(st["default_cli_path"], "grok")
        self.use_stub()
        self.assertEqual(CLIMOD.GrokCliBackend(self.priv).backend(), "grok_cli")
        self.cli.save_settings({"backend": "local"})
        self.assertEqual(CLIMOD.GrokCliBackend(self.priv).backend(), "local")
        with self.assertRaises(ValueError):
            self.cli.save_settings({"backend": "cloud"})

    def test_cli_path_validation(self):
        # The neutral default "grok" (looked up on PATH) may be saved even when the CLI is not installed yet.
        self.cli.save_settings({"cli_path": "grok"})
        for bad in ["./grok", self.stub + " --always-approve", self.stub + ";id", "/nonexistent/grok", "", self.stub + " | x", "$(id)"]:
            ok, err = CLIMOD.validate_cli_path(bad)
            self.assertFalse(ok, bad)
            with self.assertRaises(ValueError):
                self.cli.save_settings({"cli_path": bad})
        self.assertTrue(CLIMOD.validate_cli_path(self.stub)[0])

    def test_status_and_settings_never_run_cli(self):
        self.use_stub()
        self.cli.status(); self.cli.cli_found(); self.cli.read_settings()
        self.assertEqual(log_lines(self.log), [])

    def test_missing_cli_reported(self):
        st = self.cli.status()   # default Windows path does not exist on the test machine
        self.assertFalse(st["cli_found"])
        self.assertIn("not found", st["cli_status_text"])
        self.use_stub()
        self.assertTrue(self.cli.status()["cli_found"])


class TestCliRun(CliBase):
    def test_argument_list_exact_no_always_approve_shell_false(self):
        self.use_stub()
        seen = {}
        real = CLIMOD.subprocess.Popen
        def spy(args, **kw):
            seen["args"] = args; seen["kw"] = kw
            return real(args, **kw)
        with mock.patch.object(CLIMOD.subprocess, "Popen", side_effect=spy):
            text = self.cli.run("hello prompt")
        self.assertEqual(seen["args"], [self.stub, "-p", "hello prompt", "--output-format", "json", "--no-auto-update"])
        self.assertIs(seen["kw"]["shell"], False)
        self.assertNotIn("--always-approve", seen["args"])
        self.assertEqual(text, "Stub Grok answer [John 3:16].")
        call = log_lines(self.log)[0]
        self.assertEqual(call["argv"], ["-p", "hello prompt", "--output-format", "json", "--no-auto-update"])
        self.assertNotIn("--always-approve", call["argv"])

    def test_json_shapes(self):
        self.use_stub()
        for shape in ("result", "text", "content", "response"):
            self.set_shape(shape)
            self.assertEqual(self.cli.run("q"), "Stub Grok answer [John 3:16].")
        self.assertEqual(CLIMOD.parse_cli_json('{"message": {"content": "hi"}}')[0], "hi")
        self.assertEqual(CLIMOD.parse_cli_json('log line\n{"result": "ok"}')[0], "ok")
        self.assertEqual(CLIMOD.parse_cli_json('{"output": [{"type": "text", "text": "abc"}]}')[0], "abc")

    def test_signed_out_bad_json_error_missing_timeout(self):
        self.use_stub()
        self.set_mode("signed_out")
        with self.assertRaises(CLIMOD.CliError) as cm: self.cli.run("q")
        self.assertEqual(cm.exception.reason, "signed out")
        self.set_mode("bad_json")
        with self.assertRaises(CLIMOD.CliError) as cm: self.cli.run("q")
        self.assertEqual(cm.exception.reason, "bad JSON")
        self.set_mode("error")
        with self.assertRaises(CLIMOD.CliError) as cm: self.cli.run("q")
        self.assertIn("error", cm.exception.reason)
        self.set_mode("sleep")
        t0 = time.monotonic()
        with self.assertRaises(CLIMOD.CliError) as cm: self.cli.run("q", timeout_s=1)
        self.assertEqual(cm.exception.reason, "timed out")
        self.assertLess(time.monotonic() - t0, 10)
        self.set_mode("ok")
        self.cli.save_settings({"cli_path": CLIMOD.DEFAULT_CLI_PATH})
        with self.assertRaises(CLIMOD.CliError) as cm: self.cli.run("q")
        self.assertEqual(cm.exception.reason, "not found")

    def test_test_button_runs_exactly_one_call(self):
        self.use_stub()
        r = self.cli.test()
        self.assertTrue(r["ok"])
        self.assertEqual(len(log_lines(self.log)), 1)


def make_ai(cli):
    cfg = json.load(open(APP / "config.json"))
    for k in ("data_db", "private_dir"):
        cfg[k] = str((APP / cfg[k]).resolve())
    S = STOREMOD.Store(cfg["data_db"], str(ROOT / "data-private/esv.sqlite"), str(ROOT / "data/ontology.sqlite"), str(ROOT / "data-private/ontology-esv.sqlite"))
    AI = AIMOD.AI(S, cfg)
    AI.grok_cli = cli
    return AI


class TestAskIntegration(CliBase):
    @classmethod
    def setUpClass(cls):
        os.chdir(APP)

    def run_ask(self, AI, question="What does John 3:16 say about God's love?"):
        local_calls = []
        def fake_local(messages, emit, cancel, max_tokens, model, think=False, num_ctx=None):
            local_calls.append(model)
            return "Local stub answer [John 3:16].", {"model": model}
        AI.chat = fake_local
        evs = []
        AI.ask({"question": question, "model": None, "context": {"enabled": False}}, lambda e: evs.append(e))
        final = next((e for e in evs if e.get("t") == "final"), None)
        return final, local_calls

    def test_defaults_are_local_models(self):
        AI = make_ai(self.cli)
        p = AI.models_payload()
        self.assertEqual(p["defaults"]["ask"], AI.model())
        self.assertEqual(p["defaults"]["entity"], AI.model())
        self.assertEqual(p["defaults"]["help"], AI.small_model())
        names = [m["name"] for s in p["surfaces"].values() for m in s]
        self.assertFalse(any(n.startswith("grok-") for n in names))
        self.assertNotIn("grok", p)

    def test_local_backend_never_calls_cli(self):
        self.use_stub(backend="local")
        AI = make_ai(self.cli)
        final, local_calls = self.run_ask(AI)
        self.assertIsNotNone(final)
        self.assertEqual(log_lines(self.log), [])
        self.assertTrue(local_calls)
        self.assertFalse(final.get("backend_notice"))

    def test_grok_mode_uses_cli_once(self):
        self.use_stub()
        AI = make_ai(self.cli)
        final, local_calls = self.run_ask(AI)
        self.assertEqual(len(log_lines(self.log)), 1)
        self.assertEqual(local_calls, [])
        self.assertIn("Grok", final["label"])
        prompt = log_lines(self.log)[0]["argv"][1]
        self.assertIn("John 3:16", prompt)

    def test_grok_mode_falls_back_to_local_with_notice(self):
        self.use_stub()
        for mode, reason in (("signed_out", "signed out"), ("bad_json", "bad JSON"), ("sleep", "timed out")):
            Path(self.log).unlink(missing_ok=True)
            self.set_mode(mode)
            AI = make_ai(self.cli)
            final, local_calls = self.run_ask(AI)
            self.assertEqual(len(log_lines(self.log)), 1, mode)
            self.assertTrue(local_calls, mode)
            self.assertIn("Grok CLI unavailable (%s)" % reason, final["backend_notice"])
            self.assertIn("answered with local model", final["backend_notice"])
            if mode == "signed_out":
                self.assertIn("grok login --device-auth", final["backend_notice"])
        self.set_mode("ok")
        Path(self.log).unlink(missing_ok=True)
        self.cli.save_settings({"cli_path": CLIMOD.DEFAULT_CLI_PATH})
        AI = make_ai(self.cli)
        final, local_calls = self.run_ask(AI)
        self.assertEqual(log_lines(self.log), [])
        self.assertIn("Grok CLI unavailable (not found)", final["backend_notice"])
        self.assertTrue(local_calls)


if __name__ == "__main__":
    unittest.main()
