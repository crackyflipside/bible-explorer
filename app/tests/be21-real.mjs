// BE-21 real box model: progress in Ask (with a follow-up), Help chat, and Stop. Usage: node app/tests/be21-real.mjs <base>
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8797';
const prof = 'tmp/be21-real-profile'; fs.rmSync(prof, { recursive: true, force: true }); fs.mkdirSync(prof);
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank'], { detached: true });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { const c = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; const lst = await (await fetch(`http://127.0.0.1:${c}/json/list`)).json(); if (lst.some(t => t.type === 'page')) port = c; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1500, height: 900, deviceScaleFactor: 1, mobile: false });
await fetch(base + '/api/view-state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
await send('Page.navigate', { url: base + '/' }); await sleep(4500);
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(`./shots/be21-${name}.png`, Buffer.from(s.result.data, 'base64')); };
await ev(`localStorage.clear(); localStorage.setItem('bible_model_ask', 'qwen3.5:2b'); localStorage.setItem('bible_model_help', 'qwen3.5:2b'); true`);
await send('Page.navigate', { url: base + '/' }); await sleep(4500);
console.log('ask model:', await ev(`document.querySelector('#ask-model-sel').value`));
async function run(label, waitSel, startJs, shots) {
  await ev(startJs); const seen = {};
  for (let i = 0; i < 300; i++) {
    await sleep(400);
    const t = await ev(`(document.querySelector('${waitSel}')||{}).innerText || ''`);
    if (!t) { if (Object.keys(seen).length) break; continue; }
    const key = /Loading .* into memory/.test(t) ? 'loading' : /Reading/.test(t) ? 'reading' : /Writing answer/.test(t) ? 'writing' : 'other';
    if (!seen[key]) { seen[key] = t.replace(/\n/g, ' / '); if (shots && shots[key]) await shot(shots[key]); }
  }
  await sleep(1500);
  for (const k of Object.keys(seen)) console.log(label, k + ':', seen[k]);
}
await run('ASK1', '#ask-wait', `document.querySelector('#ask-input').value = 'Who was Nicodemus?'; document.querySelector('#ask-form').requestSubmit(); true`, { reading: 'real-reading', writing: 'real-writing' });
console.log('ASK1 timing line:', await ev(`[...document.querySelectorAll('#ask-out .timing')].map(e => e.textContent).join(' | ')`));
await shot('real-done');
await run('ASK2 follow-up', '#ask-wait', `document.querySelector('#ask-input').value = 'Where else is he mentioned?'; document.querySelector('#ask-form').requestSubmit(); true`, {});
console.log('ASK2 timing lines:', await ev(`[...document.querySelectorAll('#ask-out .timing')].map(e => e.textContent).join(' | ')`));
await shot('real-followup-done');
// Stop during an answer
await ev(`document.querySelector('#ask-input').value = 'List every king of Judah.'; document.querySelector('#ask-form').requestSubmit(); true`);
await sleep(6000); console.log('before Stop:', await ev(`(document.querySelector('#ask-wait')||{}).innerText || ''`), 'live chars', await ev(`(document.querySelector('#ask-live')||{}).innerText?.length || 0`));
await ev(`document.querySelector('#ask-stop').click(); true`); await sleep(3000);
console.log('after Stop, wait gone:', await ev(`!document.querySelector('#ask-wait')`), 'ask enabled:', await ev(`!document.querySelector('#ask-btn').disabled`), 'last turn:', await ev(`(() => { const t = [...document.querySelectorAll('#ask-out > *')]; return t.slice(-2).map(e => e.innerText.slice(0, 160)).join(' || '); })()`));
await shot('real-stopped');
await sleep(3000);
// Help chat
await ev(`document.querySelector('#help-btn').click(); true`); await sleep(2000);
await run('HELP', '#help-wait', `document.querySelector('#help-q').value = 'How do I search for a word?'; document.querySelector('#help-form').requestSubmit(); true`, { reading: 'help-reading', writing: 'help-writing' });
console.log('HELP stop button existed while running: checked via shot; timing:', await ev(`(document.querySelector('#help-out .timing')||{}).textContent || ''`));
await shot('help-done');
await ev(`document.querySelector('#help-q').value = 'How do I open a map?'; document.querySelector('#help-form').requestSubmit(); true`);
await sleep(3000); console.log('help Stop visible:', await ev(`!!document.querySelector('#help-stop')`)); await ev(`document.querySelector('#help-stop')?.click(); true`); await sleep(2000);
console.log('help after Stop:', await ev(`document.querySelector('#help-out').innerText.slice(0, 200)`));
ws.close(); try { process.kill(-chrome.pid, 'SIGTERM'); } catch {}
console.log('errors:', errors); process.exit(0);
