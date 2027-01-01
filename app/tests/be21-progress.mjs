// BE-21: live progress display. Usage: node app/tests/be21-progress.mjs <base> <shot-prefix> [question]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const base = process.argv[2] || 'http://127.0.0.1:8798', prefix = process.argv[3] || 'be21', question = process.argv[4] || 'Who was Nicodemus?';
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'be21-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300)); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send('Emulation.setDeviceMetricsOverride', { width: 1500, height: 900, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: base + '/' }); await sleep(4000);
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(`./shots/${prefix}-${name}.png`, Buffer.from(s.result.data, 'base64')); };
const waitText = () => ev(`(document.querySelector('#ask-wait')||{}).innerText || ''`);
await ev(`document.querySelector('#ask-input').value = ${JSON.stringify(question)}; document.querySelector('#ask-form').requestSubmit(); true`);
const seen = {}; const log = [];
for (let i = 0; i < 240; i++) {
  await sleep(500);
  const t = await waitText();
  if (!t) { if (Object.keys(seen).length) break; else continue; }
  const key = /Loading .* into memory/.test(t) ? 'loading' : /Reading .* sources/.test(t) ? 'reading' : /Writing answer/.test(t) ? 'writing' : 'other';
  if (!seen[key]) { seen[key] = t; log.push(key + ': ' + t.replace(/\n/g, ' / ')); if (key !== 'other') await shot(key); }
  const stopVisible = await ev(`!document.querySelector('#ask-stop').hidden`); if (!seen.stopChecked) { seen.stopChecked = true; log.push('Stop button visible while running: ' + stopVisible); }
}
await sleep(1500); await shot('done');
for (const l of log) console.log(l);
console.log('phases seen:', Object.keys(seen).filter(k => k !== 'stopChecked').join(','));
console.log('errors:', errors);
ws.close(); chrome.kill(); process.exit(0);
