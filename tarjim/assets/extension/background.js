import { DEFAULT_ADDRESS, normalizeAddress, targetFor } from './lib.js';

const MENU_PAGE = 'tarjim-page', MENU_LINK = 'tarjim-link';

export async function address() {
  const { address } = await chrome.storage.local.get('address');
  return normalizeAddress(address) || DEFAULT_ADDRESS;
}

// Is `tarjim web` listening? An opaque no-cors request needs no host permission.
export async function running(base) {
  try {
    await fetch(`${base}/favicon.svg`, { mode: 'no-cors', cache: 'no-store' });
    return true;
  } catch (e) {
    return false;
  }
}

export async function send(url) {
  const base = await address();
  const target = targetFor(base, url);
  if (!target) return 'unsupported';
  if (!(await running(base))) {
    await chrome.action.setBadgeBackgroundColor({ color: '#C0392B' });
    await chrome.action.setBadgeText({ text: '!' });
    await chrome.action.setTitle({ title: 'Tarjim is not running — start it with: tarjim web' });
    return 'offline';
  }
  await chrome.action.setBadgeText({ text: '' });
  await chrome.action.setTitle({ title: 'Tarjim — ترجِم' });
  await chrome.tabs.create({ url: target });
  return 'sent';
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: MENU_PAGE, title: 'نزّل بترجِم · Download with Tarjim',
                                 contexts: ['page', 'video', 'audio'] });
    chrome.contextMenus.create({ id: MENU_LINK, title: 'نزّل الرابط بترجِم · Download link with Tarjim',
                                 contexts: ['link'] });
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  const url = info.menuItemId === MENU_LINK ? info.linkUrl : (info.pageUrl || (tab && tab.url));
  send(url);
});

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg && msg.type === 'send') {
    send(msg.url).then(reply);
    return true; // async reply
  }
  return false;
});
