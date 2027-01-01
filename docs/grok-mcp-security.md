# Grok Build CLI Backend & Security Model (BE-43)

Bible Explorer uses **Local AI by default** (Ollama + `dory2.0:4b`, with the BE-40 context budget logic). **xAI Grok (online, optional)** is available through the **Grok Build CLI** installed on the owner's PC, which uses his own Grok sign-in. The earlier cloud API bridge was removed in BE-43: the app makes no cloud API calls, reads no API key, and reads no `.env` file.

Files:
- `app/grok_cli.py` — backend setting (Local | grok_cli), CLI path validation, one CLI process per user request, JSON parsing, timeout, fallback reasons
- `app/grok_bridge.py` — loopback guards, per-boot session token, single-use turn nonce, in-memory audit ring buffer (class `GrokGuard`)
- `app/bible_mcp_server.py` — read-only stdio JSON-RPC 2.0 Bible tool server (kept; no app path calls it after the cloud bridge was removed)
- `app/ai.py`, `app/server.py` — routing: in Grok CLI mode the answer step calls the CLI; on failure the local model answers
- `app/static/grok-mcp.js` — Settings drawer (backend switcher, CLI path, Save, Test Grok CLI), AI backend chip, Ask banner, Grok CLI Security & Audit drawer

## Backend switcher

- Settings (title bar) → **Local (default)** or **xAI Grok (online, optional) — Grok Build CLI**.
- Saved server-side in `<private_dir>/ai-backend.json` (non-secret). Never switched to Grok automatically.
- Model defaults stay local: Ask and Entity use `qwen3.5:9b`, Help uses `qwen3.5:4b` (unless overridden by `BIBLE_AI_MODEL` / `BIBLE_PLANNER_MODEL`).

## CLI invocation

```
[cli_path, "-p", prompt, "--output-format", "json", "--no-auto-update"]
```

- Argument list, `shell=False`. `--always-approve` is never passed.
- Default path `grok`; changeable in Settings. A path must be absolute, point to an existing file, contain no shell metacharacters, and not carry options.
- Child environment is minimal: `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`, `PATH`, `SYSTEMROOT`, `TEMP`/`TMP` and similar OS basics, so the CLI can find its own sign-in. `BIBLE_PASSWORD` and unrelated secrets are not passed. The app never reads, copies, or lists the CLI's login/credential files.
- Output: the JSON object on stdout; `result`, `text`, `content`, `response`, `output`, `message`, `answer` are accepted (strings or text parts). Errors inside the JSON, non-zero exit, or unparseable output count as failure.
- Hard timeout 120 s (override for tests with `BIBLE_GROK_CLI_TIMEOUT`): the process is killed.
- Signed out is detected from stderr/stdout/JSON error text (e.g. "not signed in", "grok login"); the UI tells the user to run `grok login --device-auth` in their own terminal. The app never runs login.

## When the CLI runs

- Only on a user-submitted Ask / Help / Entity question while Grok CLI mode is selected, or when the user presses **Test Grok CLI** (exactly one tiny request).
- Never at server startup. Status checks (`GET /api/ai/backend`, `GET /api/grok/status`) only check that the CLI file exists.
- Prompt = the same system instructions, Bible evidence, and question the local model would get. No secrets.

## Fallback

If the CLI is missing, signed out, errors, returns bad JSON, returns no text, or times out, the same request is answered by the chosen local model, and the answer shows a notice such as:
`Grok CLI unavailable (signed out) — answered with local model qwen3.5:9b. Grok CLI is signed out. Open your own terminal and run: grok login --device-auth`

## Security invariants

| Invariant | Enforcement |
| --- | --- |
| Loopback only | `/api/grok/*`, `/api/ai/backend*` require a loopback peer, loopback `Host`, loopback `Origin` when present, `Sec-Fetch-Site` same-origin/none when present; tunnel/proxy headers rejected (403). |
| Session token | 256-bit per-boot token from `GET /api/grok/session`, sent as `X-BE-Session-Token`, compared with `hmac.compare_digest`; browser memory only. Required to save settings, get a nonce, read the audit log, and for Grok CLI turns. |
| User-initiated turns | In Grok CLI mode each Ask/Help/Entity submit and the Test button first gets a single-use `turn_nonce` (TTL 60 s); missing/expired → 403, replay → 409. |
| No cloud API | No HTTP client for any AI provider; no API key. |
| Audit | In-memory ring buffer of the last 200 events (settings saves, CLI calls with reason/exit/latency, guard rejections). No secrets, prompts, or verse text. Read via `GET /api/grok/audit`. |

## Endpoints

- `GET /api/grok/session`, `GET /api/grok/status` (backend + CLI file status + invariants), `GET /api/grok/audit`, `POST /api/grok/turn-nonce`
- `GET /api/ai/backend`, `POST /api/ai/backend` ({backend, cli_path}), `POST /api/ai/backend/test`

## Verification

`app/tests/test_grok_cli_backend.py` (stub CLI) and `app/tests/test_grok_mcp_security.py` (guards, token, nonce, audit, stdio MCP server, and a scan that no cloud API strings remain in app code).
