/* BE-21: live progress for local-AI answers. One or two plain lines:
   line 1: phase (loading the model / reading the sources or thinking / writing answer), where the model runs (GPU/CPU), elapsed time
   line 2: tokens so far and speed while writing, and a rough time-left estimate.
   Progress events ({t:'progress'}) come on the same NDJSON stream as the answer. Ollama /api/ps is also read (read-only, via /api/ai/ps) every 2 s. */
(function () {
  const fmtT = s => { s = Math.max(0, Math.round(s)); return s < 60 ? s + ' s' : Math.floor(s / 60) + ' min ' + (s % 60) + ' s'; };
  function start(el, opts) {
    opts = opts || {};
    const t0 = Date.now();
    let pr = null, prefix = opts.prefix || '', stopped = false, psText = null, think = false, timing = null;
    const render = () => {
      if (stopped || !el || !el.isConnected) return;
      const el_s = (Date.now() - t0) / 1000;
      let l1, l2 = '';
      if (!pr) {
        l1 = (prefix ? prefix + ' · ' : '') + (think ? 'Deep: the model is thinking…' : (opts.initial || 'Waiting for the local model…')) + ' ' + fmtT(el_s);
      } else {
        const bits = [];
        if (prefix) bits.push(prefix);
        bits.push(pr.phase_text || '');
        if (pr.phase !== 'loading' && pr.placement) bits.push(pr.model + ': ' + pr.placement.text);
        else if (pr.phase === 'loading') { /* model name is in the phase text */ }
        bits.push(fmtT(Math.max(el_s, pr.elapsed_s || 0)));
        l1 = bits.filter(Boolean).join(' · ');
        const b2 = [];
        if (pr.phase === 'writing') b2.push(pr.output_tokens + (pr.output_tokens === 1 ? ' token' : ' tokens') + ' so far' + (pr.gen_tps ? ', ' + pr.gen_tps + ' tokens/s' : ''));
        else if (pr.thinking_tokens) b2.push(pr.thinking_tokens + (pr.thinking_tokens === 1 ? ' thinking token' : ' thinking tokens') + ' so far');
        if (pr.eta) b2.push(pr.eta.text + ' (' + pr.eta.basis + ')');
        l2 = b2.join(' · ');
      }
      el.innerHTML = '';
      const a = document.createElement('div'); a.className = 'pg-l1'; a.textContent = l1; el.appendChild(a);
      if (l2) { const b = document.createElement('div'); b.className = 'pg-l2 dim'; b.textContent = l2; el.appendChild(b); }
    };
    const poll = async () => {
      if (stopped) return;
      try { await fetch('api/ai/ps', {credentials: 'same-origin'}); } catch (e) {}
    };
    const ti = setInterval(render, 1000), tp = setInterval(poll, 2000);
    render();
    return {
      event(ev) {
        if (!ev) return;
        if (ev.t === 'progress') { pr = ev; render(); }
        else if (ev.t === 'timing') { timing = ev; }
        else if (ev.t === 'thinking') { think = true; render(); }
      },
      setPrefix(p) { prefix = p || ''; render(); },
      stop() { stopped = true; clearInterval(ti); clearInterval(tp); },
      summary() {
        if (!timing) return '';
        const f = x => { x = Math.max(0, Math.round(x)); return x < 90 ? x + ' s' : (Math.round(x / 6) / 10) + ' min'; };
        let t = 'Answered in ' + f(timing.actual_s);
        if (timing.first_estimate) {
          t += ' · estimate at the start ' + timing.first_estimate;
          if (timing.first_basis) t += ' (' + timing.first_basis + ')';
        }
        return t;
      },
    };
  }
  window.BEProgress = {start};
})();
