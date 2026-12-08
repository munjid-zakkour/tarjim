import { DEFAULT_ADDRESS, isSendable, normalizeAddress } from './lib.js';

const $ = (id) => document.getElementById(id);

function status(text, kind) {
  const s = $('status');
  s.className = 'status' + (kind ? ' ' + kind : '');
  s.replaceChildren();
  for (const part of [].concat(text)) {          // strings, or {code} for a command
    if (typeof part === 'string') s.append(part);
    else { const c = document.createElement('code'); c.textContent = part.code; s.append(c); }
  }
}

async function init() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = (tab && tab.url) || '';
  $('url').textContent = url || '—';            // page-controlled text -> textContent only
  $('url').title = url;
  const ok = isSendable(url);
  $('send').disabled = !ok;
  if (!ok) status('هذه الصفحة ليست رابط ويب · This page has no web link.', 'err');

  const { address } = await chrome.storage.local.get('address');
  $('address').value = normalizeAddress(address) || DEFAULT_ADDRESS;
  await chrome.action.setBadgeText({ text: '' });

  $('send').onclick = async () => {
    $('send').disabled = true;
    status('…');
    const res = await chrome.runtime.sendMessage({ type: 'send', url });
    if (res === 'sent') { status('أُرسل ✓ · Sent', 'ok'); setTimeout(() => window.close(), 600); return; }
    $('send').disabled = false;
    if (res === 'offline') {
      status(['ترجِم لا يعمل — شغّله · Tarjim is not running — start it: ', { code: 'tarjim web' }], 'err');
    } else {
      status('تعذّر الإرسال · Could not send.', 'err');
    }
  };

  $('save').onclick = async () => {
    const v = normalizeAddress($('address').value);
    if (!v) { status('العنوان يجب أن يكون محليًّا · Must be http://127.0.0.1:PORT', 'err'); return; }
    await chrome.storage.local.set({ address: v });
    $('address').value = v;
    status('حُفظ ✓ · Saved', 'ok');
  };
}

init();
