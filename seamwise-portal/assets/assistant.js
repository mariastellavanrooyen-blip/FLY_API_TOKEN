/*
 * Seamwise chat assistant for seamwise.co.za.
 * Add this one line before </body> on any page:
 *   <script src="https://seamwise.co.za/portal/assets/assistant.js" defer></script>
 * The chat stays in the visitor's browser tab (sessionStorage) and is sent to
 * portal/assistant.php for each answer.
 */
(function () {
  'use strict';
  if (window.__seamwiseAssistant) return;
  window.__seamwiseAssistant = true;

  var script = document.currentScript;
  var endpoint = (script && script.dataset.endpoint) || (script ? new URL('../assistant.php', script.src).href : 'assistant.php');
  var KEY = 'seamwise-chat-v1';
  var GREETING = "Hi! I'm the Seamwise assistant. Ask me about our services, prices or how a project works, or tell me what's slowing your team down.";
  var SUGGESTIONS = ['What do you charge?', 'Can you connect my CRM and accounting?', 'Book a free systems check'];

  var history = [];
  try { history = JSON.parse(sessionStorage.getItem(KEY)) || []; } catch (e) { history = []; }
  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(history.slice(-30))); } catch (e) {} }

  var css = [
    '.sw-chat,.sw-chat *{box-sizing:border-box;font-family:"DM Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}',
    '.sw-launch{position:fixed;right:20px;bottom:20px;z-index:2147483000;display:flex;align-items:center;gap:10px;background:#0BB4E4;color:#0E0F11;border:0;padding:13px 18px;font-weight:700;font-size:14px;letter-spacing:.06em;text-transform:uppercase;cursor:pointer;box-shadow:0 8px 28px rgba(0,0,0,.35)}',
    '.sw-launch:focus-visible,.sw-panel button:focus-visible,.sw-panel textarea:focus-visible,.sw-panel a:focus-visible{outline:2px solid #FFFFFF;outline-offset:2px}',
    '.sw-launch svg{width:20px;height:20px}',
    '.sw-panel{position:fixed;right:20px;bottom:20px;z-index:2147483001;width:380px;max-width:calc(100vw - 32px);height:min(600px,calc(100vh - 40px));display:flex;flex-direction:column;background:#0E0F11;color:#FFFFFF;border:1px solid #3A3F46;box-shadow:0 18px 50px rgba(0,0,0,.5)}',
    '.sw-panel[hidden],.sw-launch[hidden]{display:none}',
    '.sw-head{display:flex;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid #2B2E33;background:#121315}',
    '.sw-head b{letter-spacing:.24em;font-size:13px}.sw-head span{font-size:12px;color:#A3A9B0;display:block;letter-spacing:0}',
    '.sw-head .sw-sp{flex:1}.sw-close{background:none;border:1px solid #3A3F46;color:#FFFFFF;width:34px;height:34px;cursor:pointer;font-size:18px;line-height:1}',
    '.sw-log{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;overscroll-behavior:contain}',
    '.sw-msg{max-width:86%;padding:10px 13px;font-size:14.5px;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}',
    '.sw-bot{align-self:flex-start;background:#1E1F21;border:1px solid #2B2E33}.sw-me{align-self:flex-end;background:#0BB4E4;color:#0E0F11}',
    '.sw-msg a{color:#5FD3F3}.sw-me a{color:#0E0F11}',
    '.sw-err{align-self:stretch;background:rgba(255,122,107,.14);border-left:3px solid #FF7A6B;font-size:13.5px}',
    '.sw-ok{align-self:stretch;background:rgba(91,214,154,.14);border-left:3px solid #5BD69A;font-size:13px}',
    '.sw-typing{align-self:flex-start;color:#A3A9B0;font-size:13px;padding:4px 2px}',
    '.sw-sugg{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 10px}',
    '.sw-sugg button{background:none;border:1px solid #3A3F46;color:#C9CED4;padding:7px 10px;font-size:12.5px;cursor:pointer}',
    '.sw-sugg button:hover{border-color:#0BB4E4;color:#FFFFFF}',
    '.sw-form{display:flex;gap:8px;padding:12px;border-top:1px solid #2B2E33}',
    '.sw-form textarea{flex:1;resize:none;height:44px;max-height:120px;background:#2A2C2F;color:#FFFFFF;border:1px solid #5B616A;padding:11px 12px;font-size:16px;border-radius:0}',
    '.sw-form button{background:#0BB4E4;color:#0E0F11;border:0;padding:0 16px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;font-size:13px;cursor:pointer}',
    '.sw-form button:disabled{opacity:.5;cursor:wait}',
    '.sw-note{font-size:11px;color:#6F757D;padding:0 12px 10px;line-height:1.4}.sw-note a{color:#A3A9B0}',
    '@media (max-width:520px){.sw-panel{right:0;bottom:0;width:100vw;max-width:100vw;height:100%;height:100dvh;border:0;padding-bottom:env(safe-area-inset-bottom)}.sw-launch{right:16px;bottom:calc(16px + env(safe-area-inset-bottom))}.sw-launch span{display:none}.sw-launch{padding:14px}}'
  ].join('');
  var style = document.createElement('style'); style.textContent = css; document.head.appendChild(style);

  var root = document.createElement('div'); root.className = 'sw-chat';
  root.innerHTML =
    '<button class="sw-launch" type="button" aria-haspopup="dialog" aria-controls="sw-panel"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 4h16v12H8l-4 4z"/></svg><span>Ask Seamwise</span></button>' +
    '<section class="sw-panel" id="sw-panel" role="dialog" aria-label="Seamwise assistant" hidden>' +
      '<div class="sw-head"><div><b>SEAMWISE</b><span>Assistant · usually instant</span></div><div class="sw-sp"></div><button class="sw-close" type="button" aria-label="Close chat">×</button></div>' +
      '<div class="sw-log" aria-live="polite"></div>' +
      '<div class="sw-sugg"></div>' +
      '<form class="sw-form"><label for="sw-input" style="position:absolute;left:-9999px">Your message</label><textarea id="sw-input" rows="1" maxlength="2000" placeholder="Type your question…"></textarea><button type="submit">Send</button></form>' +
      '<div class="sw-note">Answers come from an AI assistant and can be wrong; Maria confirms anything important. Please don\'t share passwords or client data. <a href="https://seamwise.co.za/privacy.html">Privacy</a></div>' +
    '</section>';
  document.body.appendChild(root);

  var launch = root.querySelector('.sw-launch'), panel = root.querySelector('.sw-panel'), log = root.querySelector('.sw-log');
  var form = root.querySelector('.sw-form'), input = root.querySelector('textarea'), sendBtn = form.querySelector('button'), sugg = root.querySelector('.sw-sugg');

  function linkify(text) {
    var div = document.createElement('div'); div.textContent = text;
    return div.innerHTML.replace(/(https?:\/\/[^\s<]+[^\s<.,)])/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  }
  function bubble(cls, text) {
    var el = document.createElement('div'); el.className = 'sw-msg ' + cls; el.innerHTML = linkify(text);
    log.appendChild(el); log.scrollTop = log.scrollHeight; return el;
  }
  function render() {
    log.innerHTML = '';
    bubble('sw-bot', GREETING);
    history.forEach(function (m) { bubble(m.role === 'user' ? 'sw-me' : 'sw-bot', m.content); });
    sugg.innerHTML = '';
    if (!history.length) SUGGESTIONS.forEach(function (s) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = s;
      b.addEventListener('click', function () { send(s); }); sugg.appendChild(b);
    });
  }
  function open() { panel.hidden = false; launch.hidden = true; render(); input.focus(); }
  function close() { panel.hidden = true; launch.hidden = false; launch.focus(); }

  var busy = false;
  function send(text) {
    text = (text || '').trim();
    if (!text || busy) return;
    busy = true; sendBtn.disabled = true; sugg.innerHTML = '';
    history.push({ role: 'user', content: text }); save();
    bubble('sw-me', text); input.value = '';
    var typing = document.createElement('div'); typing.className = 'sw-typing'; typing.textContent = 'Typing…'; log.appendChild(typing); log.scrollTop = log.scrollHeight;
    fetch(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: history }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        typing.remove();
        if (!res.ok || !res.d.reply) { history.pop(); save(); bubble('sw-err', (res.d && res.d.error) || 'Sorry, something went wrong. Please try again.'); return; }
        history.push({ role: 'assistant', content: res.d.reply }); save();
        bubble('sw-bot', res.d.reply);
        if (res.d.lead_saved) bubble('sw-ok', '✓ Your details were sent to Maria.');
      })
      .catch(function () { typing.remove(); history.pop(); save(); bubble('sw-err', "I couldn't connect. Check your internet, or email maria@seamwise.co.za."); })
      .then(function () { busy = false; sendBtn.disabled = false; input.focus(); });
  }

  // Sit above a cookie notice (e.g. #sw-consent) so its buttons stay tappable.
  function lift() {
    var c = document.getElementById('sw-consent'), h = 0;
    if (c && getComputedStyle(c).display !== 'none') h = c.getBoundingClientRect().height + 28;
    launch.style.bottom = h ? 'calc(' + h + 'px + env(safe-area-inset-bottom))' : '';
  }
  var consent = document.getElementById('sw-consent');
  if (consent && window.MutationObserver) new MutationObserver(lift).observe(consent, { attributes: true, attributeFilter: ['style', 'hidden', 'class'] });
  window.addEventListener('resize', lift);
  lift();

  launch.addEventListener('click', open);
  root.querySelector('.sw-close').addEventListener('click', close);
  panel.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
  form.addEventListener('submit', function (e) { e.preventDefault(); send(input.value); });
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input.value); } });
})();
