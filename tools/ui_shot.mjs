// BE-39: screenshot a UI element by its semantic UI id, using the UI index in data/ontology.sqlite (tools/ui_index.py).
// Usage: node tools/ui_shot.mjs <ui-id> <out.png> [url] [verse-osis]
// Opens the app, goes to the passage (default Hosea 9), selects the verse, runs the id's open steps, then captures the page
// and the element's bounding box. Read-only against the app; writes only the output png.
import { spawn, execFileSync } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const [uiId, out, url = 'http://127.0.0.1:8799/', verse = 'Hos.9.1'] = process.argv.slice(2);
if (!uiId || !out) { console.error('usage: ui_shot.mjs <ui-id> <out.png> [url] [verse-osis]'); process.exit(2); }
const root = path.dirname(path.dirname(new URL(import.meta.url).pathname));
const info = JSON.parse(execFileSync('python3', [path.join(root, 'tools', 'ui_index.py'), uiId]).toString());
if (!info.ok) { console.error('unknown UI id', uiId); process.exit(1); }
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'be39-shot-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--window-size=1600,1000', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); return r.result?.result?.value; };
const click = async sel => { const ok = await ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return false; e.click(); return true})()`); console.log('click', sel, ok ? 'ok' : 'NOT FOUND'); await sleep(700); };
const visible = sel => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return false; const r=e.getBoundingClientRect(); return r.width>0 && r.height>0 && getComputedStyle(e).visibility!=='hidden'})()`);
try {
  await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
  const [book, ch] = verse.split('.');
  const ref = `${book} ${ch}`;
  await send('Page.navigate', { url: url + '#ref=' + encodeURIComponent(ref) + '&sel=' + encodeURIComponent(verse) });
  for (let i = 0; i < 60; i++) { await sleep(500); if (await ev(`!!document.querySelector('#reader-body tr[data-o]') && !!document.querySelector('#menu-tools')`)) break; }
  await sleep(1500);
  await click(`#reader-body tr[data-o="${verse}"]`);
  await sleep(1200);
  for (const st of info.steps) {
    if (st.click) await click(st.selector);
    else if (st.key) { await send('Input.dispatchKeyEvent', { type: 'keyDown', key: st.key }); }
  }
  for (let i = 0; i < 20 && !(await visible(info.selector)); i++) await sleep(400);
  await sleep(1500);
  const box = await ev(`(()=>{const e=document.querySelector(${JSON.stringify(info.selector)}); if(!e) return null; const r=e.getBoundingClientRect(); return [Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)]})()`);
  const title = await ev(`(document.querySelector('#drawer-title')||{}).textContent||''`);
  const s = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(out, Buffer.from(s.result.data, 'base64'));
  console.log(JSON.stringify({ ui_id: info.id, selector: info.selector, visible: await visible(info.selector), box, drawer_title: title, out }));
} finally { chrome.kill('SIGTERM'); await sleep(300); try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} }
