// Headless screenshots via Chrome DevTools Protocol. Usage: node shoot.mjs spec.json outdir
// spec: [{name, url, w, h, waitFor (JS expr that becomes true), timeout_ms}]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const [specPath, outDir] = process.argv.slice(2); const spec = JSON.parse(fs.readFileSync(specPath, 'utf8')); const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'bshoot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--force-color-profile=srgb', 'about:blank'], { stdio: 'ignore' });
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => (await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send('Runtime.enable'); await send('Page.enable');
for (const s of spec) {
  await send('Emulation.setDeviceMetricsOverride', { width: s.w || 1600, height: s.h || 950, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: 'about:blank' }); await sleep(200); await send('Page.navigate', { url: s.url });
  const t0 = Date.now(); let ok = false;
  while (Date.now() - t0 < (s.timeout_ms || 20000)) { await sleep(500); try { if (await ev(s.waitFor || 'document.readyState==="complete"')) { ok = true; break; } } catch {} }
  await sleep(s.settle || 600);
  if (s.js) await ev(s.js); await sleep(200);
  const shot = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(path.join(outDir, s.name + '.png'), Buffer.from(shot.result.data, 'base64'));
  console.log(s.name, ok ? 'ok' : 'TIMEOUT', Math.round((Date.now() - t0) / 1000) + 's');
}
if (errors.length) console.log('JS errors:', errors.join(' | ').slice(0, 800));
ws.close(); chrome.kill(); process.exit(0);
