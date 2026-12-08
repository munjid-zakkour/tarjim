// Shared, side-effect-free helpers (also unit-tested with node).
export const DEFAULT_ADDRESS = 'http://127.0.0.1:8765';

// Only a Tarjim running on THIS computer: the page link carries no secret, but we never
// hand page URLs to anything that isn't loopback.
const LOCAL = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\]):(\d{1,5})\/?$/;

export function normalizeAddress(value) {
  const v = String(value || '').trim();
  const m = v.match(LOCAL);
  if (!m || Number(m[2]) < 1 || Number(m[2]) > 65535) return null;
  return v.replace(/\/$/, '');
}

export function isSendable(url) {
  return typeof url === 'string' && url.length <= 2048 && /^https?:\/\/\S+$/i.test(url);
}

// The page reads #add=… on load and only fills the URL box (it never starts a download
// by itself). A fragment is never sent to the server or written to its logs.
export function targetFor(address, url) {
  const base = normalizeAddress(address);
  if (!base || !isSendable(url)) return null;
  return `${base}/#add=${encodeURIComponent(url)}`;
}
