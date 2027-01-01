/* Browser choice for the Windows launcher "Bible Explorer.exe": a small section added to the Settings drawer.
   Strings go through the interface-language catalog (BEI18N.t) when it is loaded; otherwise the English text is shown. */
(function () {
  'use strict';
  const t = s => (window.BEI18N && typeof BEI18N.t === 'function') ? BEI18N.t(s) : s;
  const E = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  let busy = false;
  async function section() {
    if (busy) return;
    const body = document.getElementById('drawer-body');
    if (!body || document.getElementById('launcher-browser-settings')) return;
    busy = true;
    let st;
    try { const r = await fetch('api/launcher/browser'); if (!r.ok) return; st = await r.json(); } catch (e) { return; } finally { busy = false; }
    // Re-check after the wait: the drawer may have changed or another call may have added the section.
    if (body !== document.getElementById('drawer-body') || document.getElementById('launcher-browser-settings')) return;
    const box = document.createElement('section');
    box.id = 'launcher-browser-settings'; box.className = 'lang-settings';
    const cur = st.browser === 'firefox' ? 'ungoogled-chromium' : st.browser;
    box.innerHTML = '<h3 class="lang-h">' + E(t('Browser')) + '</h3>' +
      '<div class="lang-row"><label><input type="radio" name="launcher-browser" value="default"' + (cur !== 'ungoogled-chromium' ? ' checked' : '') + '> ' + E(t('Use my default browser')) + '</label></div>' +
      '<div class="lang-row"><label><input type="radio" name="launcher-browser" value="ungoogled-chromium"' + (cur === 'ungoogled-chromium' ? ' checked' : '') + '> ' + E(t('Use a private open-source browser')) + '</label></div>' +
      '<p class="dim small">' + E(t('Used by "Bible Explorer.exe" on Windows from its next start. The private open-source browser is ungoogled-chromium in the app folder; the launcher offers to download it if it is missing. Firefox is used if it is installed and the download is declined.')) + '</p>' +
      '<p class="dim small">' + E(st.ungoogled_chromium_installed ? t('ungoogled-chromium is installed in the app folder.') : t('ungoogled-chromium is not installed in the app folder yet.')) + '</p>' +
      '<div class="lang-row"><button type="button" id="launcher-browser-ask">' + E(t('Ask me again next time Bible Explorer starts')) + '</button></div>' +
      '<div id="launcher-browser-msg" class="dim" role="status" aria-live="polite"></div>';
    body.appendChild(box);
    const msg = s => { const m = document.getElementById('launcher-browser-msg'); if (m) m.textContent = s; };
    const post = async patch => {
      const r = await fetch('api/launcher/browser', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || 'Could not save');
      return d;
    };
    box.querySelectorAll('input[name="launcher-browser"]').forEach(el => { el.onchange = async () => { try { await post({ browser: el.value }); msg(t('Browser choice saved.')); } catch (e) { msg(e.message); } }; });
    document.getElementById('launcher-browser-ask').onclick = async () => { try { await post({ ask_again: true }); msg(t('Bible Explorer will ask which browser to use on its next start.')); } catch (e) { msg(e.message); } };
  }
  const start = () => {
    const mo = new MutationObserver(() => {
      const title = document.getElementById('drawer-title'); const d = document.getElementById('drawer');
      if (d && !d.hidden && title && /settings|ajustes|language/i.test(title.textContent + ' ' + (title.dataset.en || '')) && !document.getElementById('launcher-browser-settings')) section().catch(console.error);
    });
    mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
