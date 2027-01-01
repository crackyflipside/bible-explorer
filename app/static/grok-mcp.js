/* BE-43: AI backend settings (Local default | xAI Grok Build CLI, optional), Grok CLI security & audit drawer.
 * The ephemeral session token stays in closure memory ONLY: never localStorage, sessionStorage, cookies, or URLs.
 * Nothing here runs the CLI except a user-submitted turn (in Grok CLI mode) or the Test button.
 */
(() => {
  let _sessionToken = null;
  let _status = null;

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  async function ensureSession(force) {
    if (_sessionToken && !force) return _sessionToken;
    const r = await fetch('api/grok/session', { method: 'GET', credentials: 'same-origin', cache: 'no-store' });
    if (!r.ok) throw new Error('Session unavailable (' + r.status + ')');
    const d = await r.json();
    _sessionToken = d.session_token || null;
    return _sessionToken;
  }

  async function withToken(make) {
    let tok = await ensureSession();
    let r = await make(tok);
    if (r.status === 401) { tok = await ensureSession(true); r = await make(tok); }
    return r;
  }

  async function fetchStatus() {
    const r = await fetch('api/grok/status', { method: 'GET', credentials: 'same-origin', cache: 'no-store' });
    if (!r.ok) throw new Error('Backend status failed (' + r.status + ')');
    _status = await r.json();
    updateAll();
    return _status;
  }

  async function issueTurnNonce() {
    const r = await withToken(tok => fetch('api/grok/turn-nonce', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'X-BE-Session-Token': tok } }));
    if (!r.ok) { let m = 'Could not start the Grok CLI turn (' + r.status + ')'; try { const j = await r.json(); if (j && j.error) m = j.error; } catch (e) {} throw new Error(m); }
    const d = await r.json();
    return { token: _sessionToken, nonce: d.turn_nonce };
  }

  function isCliMode() { return !!(_status && _status.backend === 'grok_cli'); }

  async function turnHeaders() {
    if (!_status) { try { await fetchStatus(); } catch (e) { return {}; } }
    if (!isCliMode()) return {};
    const { token, nonce } = await issueTurnNonce();
    return { 'X-BE-Session-Token': token, 'X-BE-Turn-Nonce': nonce };
  }

  async function saveSettings(patch) {
    const r = await withToken(tok => fetch('api/ai/backend', { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-BE-Session-Token': tok }, body: JSON.stringify(patch) }));
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ('Could not save settings (' + r.status + ')'));
    _status = Object.assign({}, _status || {}, d);
    updateAll();
    return d;
  }

  async function runTest() {
    const { token, nonce } = await issueTurnNonce();
    const r = await fetch('api/ai/backend/test', { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'X-BE-Session-Token': token, 'X-BE-Turn-Nonce': nonce } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ('Test failed (' + r.status + ')'));
    return d;
  }

  async function fetchAudit(limit) {
    const r = await withToken(tok => fetch('api/grok/audit?limit=' + encodeURIComponent(limit || 100), { method: 'GET', credentials: 'same-origin', cache: 'no-store', headers: { 'X-BE-Session-Token': tok } }));
    if (!r.ok) throw new Error('Audit fetch failed (' + r.status + ')');
    return await r.json();
  }

  function backendLabel(st) { return st && st.backend === 'grok_cli' ? 'xAI Grok (CLI)' : 'Local'; }

  function updateChip() {
    const chip = document.getElementById('grok-chip');
    if (!chip || !_status) return;
    if (_status.backend === 'grok_cli') {
      chip.textContent = _status.cli_found ? 'AI backend: Grok CLI' : 'AI backend: Grok CLI (not found)';
      chip.className = 'chip grok-chip ' + (_status.cli_found ? 'ok' : 'warn');
    } else {
      chip.textContent = 'AI backend: Local';
      chip.className = 'chip grok-chip ok';
    }
    chip.title = 'AI backend settings and Grok CLI security & audit log. ' + (_status.cli_status_text || '');
  }

  function updateAskNote() {
    const el = document.getElementById('ask-grok-note');
    if (!el) return;
    if (!_status || _status.backend !== 'grok_cli') { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    el.className = 'grok-note ' + (_status.cli_found ? 'ok' : 'warn');
    const msg = _status.cli_found
      ? 'Online backend: xAI Grok (Grok Build CLI). If the CLI is unavailable, the local model answers and a notice says so.'
      : 'Online backend: xAI Grok (Grok Build CLI) is selected, but the CLI was not found at ' + esc(_status.cli_path) + '. Questions are answered with the local model.';
    el.innerHTML = '<span>' + msg + '</span> <button type="button" class="grok-open-btn" id="ask-grok-sec-btn">AI backend settings</button>';
    const b = document.getElementById('ask-grok-sec-btn');
    if (b) b.onclick = () => openSettings();
  }

  function updateAskHeader() {
    const am = document.getElementById('ask-model');
    if (!am || !_status || !window.BEModels) return;
    const m = BEModels.chosen('ask') || (BEModels.data && BEModels.data.defaults && BEModels.data.defaults.ask) || '';
    am.textContent = _status.backend === 'grok_cli' ? 'Grok CLI (fallback: ' + m + ')' : m + ' (local)';
  }

  function updateAll() { updateChip(); updateAskNote(); updateAskHeader(); }

  function drawer() {
    return { d: document.getElementById('drawer'), t: document.getElementById('drawer-title'), b: document.getElementById('drawer-body') };
  }

  function settingsHtml(st) {
    const cli = st.backend === 'grok_cli';
    return '<div class="grok-note ' + (cli && !st.cli_found ? 'warn' : 'ok') + '" id="backend-current" role="status" aria-live="polite"><span>Current AI backend: <b>' + esc(backendLabel(st)) + '</b>' +
      (cli ? ' · ' + esc(st.cli_status_text) : ' · local models (Ollama / dory2.0:4b)') + '</span></div>' +
      '<form id="backend-form" class="backend-form">' +
      '<fieldset class="backend-switch"><legend>AI backend</legend>' +
      '<label><input type="radio" name="ai-backend" id="backend-local" value="local"' + (cli ? '' : ' checked') + '> Local (default)</label>' +
      '<label><input type="radio" name="ai-backend" id="backend-grok-cli" value="grok_cli"' + (cli ? ' checked' : '') + '> xAI Grok (online, optional) — Grok Build CLI</label>' +
      '</fieldset>' +
      '<div class="backend-row"><label for="backend-cli-path">Grok CLI path</label> <input type="text" id="backend-cli-path" value="' + esc(st.cli_path) + '" spellcheck="false"></div>' +
      '<div class="backend-row"><button type="submit" id="backend-save">Save</button> <button type="button" id="backend-test">Test Grok CLI</button> <button type="button" id="backend-audit">Security &amp; Audit</button></div>' +
      '<div id="backend-msg" class="dim" role="status" aria-live="polite"></div>' +
      '</form>' +
      '<p class="dim">The Grok Build CLI uses your own Grok sign-in; no API key is used. It runs only when you ask a question in Grok mode or press Test. ' +
      'If it is missing, signed out, errors, or takes longer than ' + esc(st.timeout_s) + ' s, the local model answers instead. If it is signed out, run <code>grok login --device-auth</code> in your own terminal.</p>';
  }

  async function renderSettings(body) {
    body.innerHTML = '<p class="dim">Loading AI backend settings…</p>';
    try {
      const st = await fetchStatus();
      body.innerHTML = settingsHtml(st);
      const msg = document.getElementById('backend-msg');
      document.getElementById('backend-form').onsubmit = async ev => {
        ev.preventDefault();
        const sel = body.querySelector('input[name="ai-backend"]:checked');
        try {
          const d = await saveSettings({ backend: sel ? sel.value : 'local', cli_path: document.getElementById('backend-cli-path').value });
          await renderSettings(body);
          const m2 = document.getElementById('backend-msg'); if (m2) m2.textContent = 'Saved. AI backend: ' + backendLabel(d) + '.';
        } catch (ex) { if (msg) msg.textContent = ex.message; }
      };
      document.getElementById('backend-test').onclick = async () => {
        msg.textContent = 'Running one small Grok CLI test…';
        try { const r = await runTest(); msg.textContent = r.message; msg.className = r.ok ? 'grok-ok' : 'grok-bad'; }
        catch (ex) { msg.textContent = ex.message; msg.className = 'grok-bad'; }
      };
      document.getElementById('backend-audit').onclick = () => openAudit();
    } catch (ex) { body.innerHTML = '<p class="err">' + esc(ex.message) + '</p>'; }
  }

  async function renderAudit(body) {
    body.innerHTML = '<p class="dim">Loading Grok CLI security status and live audit log…</p>';
    try {
      const [st, aud] = await Promise.all([fetchStatus(), fetchAudit(100)]);
      const inv = [
        ['AI backend', backendLabel(st) + ' (Local is the default)'],
        ['Grok CLI', st.cli_status_text],
        ['Loopback only', '127.0.0.1 · Host / Origin / Sec-Fetch-Site checked · tunnel headers rejected'],
        ['Session auth', 'Ephemeral 256-bit per-boot token (browser memory only)'],
        ['Turn control', 'User-initiated only · single-use turn_nonce (replay → 409)'],
        ['CLI process', 'Argument list, shell=False · never --always-approve · hard timeout ' + st.timeout_s + ' s'],
        ['API key', 'None: the CLI uses your own Grok sign-in'],
        ['Fallback', 'Missing, signed out, error, bad JSON, or timeout → local model answers, with a notice'],
      ];
      const evs = (aud.events || []).slice().reverse();
      const rows = evs.length ? evs.map(e => '<tr><td>' + esc(e.seq) + '</td><td>' + esc((e.at || '').replace('T', ' ').replace('Z', '')) + '</td><td><code>' + esc(e.event) + '</code></td>' +
        '<td class="' + (e.ok ? 'grok-ok' : 'grok-bad') + '">' + (e.ok ? 'OK' : 'DENY/ERR') + '</td><td>' + (e.latency_ms != null ? esc(e.latency_ms) + ' ms' : '—') + '</td>' +
        '<td class="dim">' + esc(e.detail && Object.keys(e.detail).length ? JSON.stringify(e.detail) : '') + '</td></tr>').join('') : '<tr><td colspan="6" class="dim">No audit events yet.</td></tr>';
      body.innerHTML = '<div class="backend-row"><button type="button" id="audit-settings">AI backend settings</button> <button type="button" id="grok-audit-refresh">Refresh audit log</button></div>' +
        '<h4 class="grok-h">Enforced security invariants</h4><div class="grok-sec-grid">' +
        inv.map(([k, v]) => '<div class="grok-inv"><div class="grok-inv-k">' + esc(k) + '</div><div class="grok-inv-v">' + esc(v) + '</div></div>').join('') + '</div>' +
        '<h4 class="grok-h">Live in-memory audit ring buffer (last ' + evs.length + ' of ' + esc(aud.cap) + ' · no secrets or verse text)</h4>' +
        '<div class="grok-audit-wrap"><table class="grok-audit-tbl"><thead><tr><th>#</th><th>UTC</th><th>Event</th><th>Status</th><th>Latency</th><th>Detail</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
      document.getElementById('audit-settings').onclick = () => openSettings();
      document.getElementById('grok-audit-refresh').onclick = () => renderAudit(body);
    } catch (ex) { body.innerHTML = '<p class="err">' + esc(ex.message) + '</p>'; }
  }

  function openSettings() {
    const { d, t, b } = drawer(); if (!d) return;
    d.hidden = false; d.classList.add('wide'); t.textContent = 'AI backend settings';
    renderSettings(b);
  }
  function openAudit() {
    const { d, t, b } = drawer(); if (!d) return;
    d.hidden = false; d.classList.add('wide'); t.textContent = 'Grok CLI Security & Audit';
    renderAudit(b);
  }

  window.BEGrok = { ensureSession, fetchStatus, turnHeaders, isCliMode, saveSettings, runTest, fetchAudit, updateAll, updateAskNote, openSettings, openAudit, openSecurityDrawer: openAudit };

  document.addEventListener('DOMContentLoaded', () => {
    const chip = document.getElementById('grok-chip');
    if (chip) chip.onclick = () => openSettings();
    const sb = document.getElementById('settings-btn');
    if (sb) sb.onclick = () => openSettings();
    ensureSession().then(() => fetchStatus()).catch(() => {});
  });
})();
