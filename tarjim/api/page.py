"""Served HTML page + external JS (no inline script, for a strict CSP)."""
from __future__ import annotations

import html

_CSS = """
:root{--bg:#0E1420;--surface:#161E2E;--line:#2A3346;--text:#ECE7DD;--muted:#9AA3B2;
 --accent:#C9A227;--accent2:#E3C66B;--ink:#0E1420;--danger:#E06C6C}
@media (prefers-color-scheme:light){:root{--bg:#F6F1E7;--surface:#FBF7EF;--line:#E3D9C6;
 --text:#1E1B16;--muted:#6B6252;--accent:#9C6B2E;--accent2:#B5832E;--ink:#F6F1E7}}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,"Segoe UI",system-ui,sans-serif;background:var(--bg);color:var(--text);
 padding:32px;line-height:1.5;min-height:100vh}
.wrap{max-width:760px;margin:0 auto}
header{display:flex;align-items:center;gap:14px;margin-bottom:6px}
.mono{width:46px;height:46px;border-radius:11px;background:var(--accent);display:grid;place-items:center}
.mono svg{display:block}
h1{font-family:"Hoefler Text",Georgia,serif;font-size:30px;font-weight:600}
.tag{color:var(--muted);font-size:14px;margin:0 0 24px 60px}
.bar{display:flex;gap:10px;margin-bottom:22px}
#url{flex:1;background:var(--surface);border:1px solid var(--line);border-radius:10px;
 padding:12px 14px;color:var(--text);font-size:14px;direction:ltr}
#go{background:var(--accent);color:var(--ink);border:none;border-radius:10px;padding:0 22px;
 font-weight:600;font-size:14px;cursor:pointer}
.job{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:12px}
.jtop{display:flex;justify-content:space-between;align-items:center;font-size:13px;margin-bottom:8px}
.jtop .u{color:var(--muted);direction:ltr;max-width:62%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.state{font-weight:600}
.pbar{height:7px;background:var(--line);border-radius:999px;overflow:hidden}
.pbar i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .3s}
.x{color:var(--muted);cursor:pointer;background:none;border:1px solid var(--line);border-radius:8px;
 padding:3px 10px;font-size:12px}
.opt{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px;margin:-12px 0 20px}
.opt input{accent-color:var(--accent);width:16px;height:16px}
.empty{color:var(--muted);text-align:center;padding:30px}
.err{color:var(--danger);font-size:12px;margin-top:6px}
:focus-visible{outline:2px solid var(--accent2);outline-offset:2px}
/* High-contrast: follows the OS "increase contrast" setting (no toggle, no JS). */
@media (prefers-contrast:more){
 :root{--muted:var(--text);--line:var(--text)}
 #url,.job,.x{border-width:2px}
 #go,.x{outline:1px solid currentColor}
}
"""

_MARK = ('<svg width="26" height="26" viewBox="0 0 64 64">'
         '<rect x="18" y="17" width="28" height="6.4" rx="1" fill="#0E1420"/>'
         '<rect x="28.8" y="17" width="6.4" height="22" rx="1" fill="#0E1420"/>'
         '<rect x="23" y="36.4" width="18" height="3.2" rx="1.4" fill="#0E1420"/>'
         '<rect x="20" y="46" width="15" height="3.2" rx="1.6" fill="#0E1420" opacity=".5"/>'
         '<circle cx="40" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/>'
         '<circle cx="46" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/></svg>')


def render_index(token: str, ensure_arabic: bool = False) -> str:
    tok = html.escape(token, quote=True)
    checked = " checked" if ensure_arabic else ""
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="tarjim-token" content="{tok}">
<title>Tarjim — ترجِم</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
  <header><div class="mono">{_MARK}</div><h1>Tarjim&nbsp;<span style="font-family:'Geeza Pro'">ترجِم</span></h1></header>
  <p class="tag">نزّل الفيديو مع ترجماته — بإتقان · Download video with subtitles</p>
  <div class="bar">
    <input id="url" type="text" placeholder="ألصق رابط فيديو… / Paste a URL…" dir="ltr">
    <button id="go">تنزيل</button>
  </div>
  <label class="opt"><input id="ar" type="checkbox"{checked}>
    ترجمة عربية تلقائية إن لم توجد · Auto Arabic subtitles if missing</label>
  <div id="jobs"><div class="empty">لا تنزيلات بعد · No downloads yet</div></div>
</div>
<script src="/app.js"></script></body></html>"""


APP_JS = r"""
'use strict';
const TOKEN = document.querySelector('meta[name=tarjim-token]').content;
const H = {'X-Tarjim-Token': TOKEN, 'Content-Type': 'application/json'};
const $ = (id) => document.getElementById(id);
const STATE_AR = {queued:'في الانتظار',probing:'جارٍ الفحص',ready:'جاهز',downloading:'يُنزّل',
  paused:'متوقّف',postprocessing:'المعالجة النهائية',completed:'اكتمل',failed:'فشل',canceled:'أُلغي'};

async function jget(p){ const r = await fetch(p,{headers:H}); return r.json(); }
async function jpost(p,b){ const r = await fetch(p,{method:'POST',headers:H,body:JSON.stringify(b||{})}); return r.json(); }

function esc(s){ const d=document.createElement('div'); d.textContent=s==null?'':s; return d.innerHTML; }

function render(jobs){
  const box = $('jobs');
  if(!jobs.length){ box.innerHTML='<div class="empty">لا تنزيلات بعد · No downloads yet</div>'; return; }
  box.innerHTML = jobs.map(j=>{
    const st = STATE_AR[j.state]||j.state;
    const pct = Math.round(j.progress||0);
    const active = ['downloading','probing','ready','paused','queued'].includes(j.state);
    return `<div class="job">
      <div class="jtop"><span class="u">${esc(j.url)}</span>
        <span><span class="state">${st}</span> ${active?`<button class="x" data-id="${esc(j.id)}">إلغاء</button>`:''}</span></div>
      <div class="pbar"><i style="width:${pct}%"></i></div>
      ${j.error?`<div class="err">${esc(j.error)}</div>`:''}
    </div>`;
  }).join('');
  box.querySelectorAll('.x').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.id+'/cancel'));
}

async function tick(){ try{ const d = await jget('/api/jobs'); render(d.jobs||[]); }catch(e){} }

$('go').onclick = async ()=>{
  const url = $('url').value.trim(); if(!url) return;
  $('url').value='';
  try{ await jpost('/api/jobs',{url, ensure_arabic: $('ar').checked}); }catch(e){}
  tick();
};
$('url').addEventListener('keydown', e=>{ if(e.key==='Enter') $('go').click(); });
// live updates via Server-Sent Events (EventSource can't set headers -> token in query)
const es = new EventSource('/api/events?token=' + encodeURIComponent(TOKEN));
es.onmessage = (e)=>{ try{ render(JSON.parse(e.data).jobs||[]); }catch(_){} };
tick();   // instant first paint while the stream connects
"""
