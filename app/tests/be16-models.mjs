// BE-16: model dropdowns in Ask, Help and the entry "Ask local AI". Usage: node app/tests/be16-models.mjs [port]
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const PORT = process.argv[2] || '8797';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'be16-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', 'about:blank']);
let port; for (let i = 0; i < 100 && !port; i++) { await sleep(100); try { port = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch {} }
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map(); const errors = []; const sent = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errors.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300));
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push('console.error ' + JSON.stringify(m.params.args).slice(0, 200));
  if (m.method === 'Network.requestWillBeSent' && /api\/ai\/(ask|help)$/.test(m.params.request.url)) { try { sent.push({ url: m.params.request.url.split('/api/')[1], body: JSON.parse(m.params.request.postData) }); } catch {} } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) errors.push(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
const shot = async (f, clip) => { const s = await send('Page.captureScreenshot', Object.assign({ format: 'png' }, clip ? { clip: Object.assign({ scale: 1 }, clip) } : {})); fs.writeFileSync(f, Buffer.from(s.result.data, 'base64')); };
let pass = 0, fail = 0; const chk = (n, ok, info) => { ok ? pass++ : fail++; console.log((ok ? 'PASS ' : 'FAIL ') + n + ' :: ' + info); };
const opts = sel => ev(`JSON.stringify([...document.querySelectorAll('${sel} option')].map(o => o.text + (o.selected ? ' *' : '')))`);
const pick = (sel, v) => ev(`(()=>{const s=document.querySelector('${sel}'); s.value=${JSON.stringify(v)}; s.dispatchEvent(new Event('change')); return s.value})()`);
const waitDone = async (js, ms = 400000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await ev(js)) return true; await sleep(1000); } return false; };
await send('Runtime.enable'); await send('Network.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1500, height: 950, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: `http://127.0.0.1:${PORT}/#ref=John%203&tr=KJV` }); await sleep(5000);
// Ask
let o = await opts('#ask-model-sel');
chk('Ask dropdown lists installed chat models, no embedding model, default selected', /qwen3.5:2b \(default/.test(o) && o.includes('*') && !/nomic/.test(o), o);
const box = JSON.parse(await ev(`JSON.stringify((r => ({x: r.x, y: r.y, w: r.width, h: r.height}))(document.querySelector('#ask-form .row').getBoundingClientRect()))`));
await shot('./shots/be16-model-dropdown.png');
await ev(`(()=>{const s=document.querySelector('#ask-model-sel'); s.size = s.options.length; })()`); await sleep(300);
await shot('./shots/be16-model-dropdown-open.png');
await ev(`document.querySelector('#ask-model-sel').size = 0`);
await pick('#ask-model-sel', 'be16-test:2b-copy');
chk('Ask choice saved in localStorage', (await ev(`localStorage.getItem('bible_model_ask')`)) === 'be16-test:2b-copy', await ev(`localStorage.getItem('bible_model_ask')`));
await send('Page.reload'); await sleep(5000);
chk('Ask choice remembered after reload', (await ev(`document.querySelector('#ask-model-sel').value`)) === 'be16-test:2b-copy', await opts('#ask-model-sel'));
await ev(`document.querySelector('#ask-input').value = 'What does John 3:16 say about God love?'; document.querySelector('#ask-btn').click()`);
await waitDone(`document.querySelectorAll('#ask-out .turnstat').length > 0 && !document.querySelector('#ask-stop:not([hidden])')`);
const a1 = sent.filter(s => s.url === 'ai/ask').pop();
chk('Ask request carries the chosen model', a1 && a1.body.model === 'be16-test:2b-copy', JSON.stringify(a1 && a1.body.model));
const foot = await ev(`[...document.querySelectorAll('#ask-out .turnstat')].map(e => e.textContent).join(' | ')`);
chk('Ask footer shows the answering model', /model be16-test:2b-copy/.test(foot), foot);
await shot('./shots/be16-ask-answer-footer.png');
// saved chat reopened
const cid = await ev(`S.conv`); await ev(`openConv(null)`); await sleep(500); await ev(`openConv(${JSON.stringify(cid)})`); await sleep(1500);
const savedFoot = await ev(`[...document.querySelectorAll('#ask-out .turn.ai .turnstat')].map(e => e.textContent).join(' | ')`);
chk('Saved chat shows the model that answered', /model be16-test:2b-copy/.test(savedFoot), savedFoot);
await shot('./shots/be16-saved-chat-model.png');
// Help
await ev(`document.querySelector('#help-btn').click()`); await sleep(1500);
chk('Help dropdown lists models, default selected', /qwen3.5:2b \(default/.test(await opts('#help-model-sel')) && !/nomic/.test(await opts('#help-model-sel')), await opts('#help-model-sel'));
await pick('#help-model-sel', 'be16-test:2b-copy');
await shot('./shots/be16-help-dropdown.png');
await ev(`document.querySelector('#help-q').value = 'How do I choose which AI model answers?'; document.querySelector('#help-form button').click()`);
await waitDone(`document.querySelector('#help-out .turnstat') !== null`);
const h1 = sent.filter(s => s.url === 'ai/help').pop();
chk('Help request carries the chosen model', h1 && h1.body.model === 'be16-test:2b-copy', JSON.stringify(h1 && h1.body.model));
chk('Help answer shows the model', /model be16-test:2b-copy/.test(await ev(`document.querySelector('#help-out .turnstat')?.textContent || ''`)), await ev(`document.querySelector('#help-out')?.innerText.slice(0, 400)`));
chk('Help choice saved in localStorage', (await ev(`localStorage.getItem('bible_model_help')`)) === 'be16-test:2b-copy', '');
await ev(`document.querySelector('#drawer .close, #drawer-close')?.click()`);
// entry Ask local AI
await ev(`BERef.open({id:'person:paul', name:'Paul', type:'Person', tab:''})`); await sleep(3000);
const eo = await opts('#sm-model-sel');
chk('Entry Ask dropdown present, default selected', /qwen3.5:2b \(default/.test(eo), eo + ' tabs: ' + await ev(`[...document.querySelectorAll('#ref-tabs button')].map(b=>b.textContent.trim()).join('|')`));
await pick('#sm-model-sel', 'be16-test:2b-copy');
await shot('./shots/be16-entry-dropdown.png');
await ev(`document.querySelector('#sm-q').value = 'Where did Paul travel?'; document.querySelector('#sm-go').click()`);
await waitDone(`document.querySelector('#sm-out .turnstat') !== null || document.querySelector('#sm-out .err') !== null`);
const e1 = sent.filter(s => s.url === 'ai/ask').pop();
chk('Entry request carries the chosen model', e1 && e1.body.model === 'be16-test:2b-copy' && e1.body.entity, JSON.stringify(e1 && { model: e1.body.model, entity: e1.body.entity && e1.body.entity.label }));
chk('Entry answer shows the model', /model be16-test:2b-copy/.test(await ev(`document.querySelector('#sm-out .turnstat')?.textContent || ''`)), await ev(`document.querySelector('#sm-out')?.innerText.slice(0, 200)`));
// saved choice no longer installed -> default
await ev(`localStorage.setItem('bible_model_ask', 'qwen3.5:70b')`); await send('Page.reload'); await sleep(5000);
chk('Saved model that is not installed falls back to the default in the UI', /^qwen3.5:2b$/.test(await ev(`document.querySelector('#ask-model-sel').value`)), await opts('#ask-model-sel'));
chk('No JS errors', errors.length === 0, JSON.stringify(errors));
console.log(`TOTAL ${pass}/${pass + fail} passed`);
ws.close(); chrome.kill(); process.exit(0);
