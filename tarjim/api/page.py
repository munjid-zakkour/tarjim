"""Served HTML page + external JS (no inline script, for a strict CSP)."""
from __future__ import annotations

import html

_CSS = """
:root{--bg:#0E1420;--surface:#161E2E;--line:#2A3346;--text:#ECE7DD;--muted:#9AA3B2;
 --accent:#C9A227;--accent2:#E3C66B;--ink:#0E1420;--danger:#E06C6C;--ok:#6FBF73}
@media (prefers-color-scheme:light){:root{--bg:#F6F1E7;--surface:#FBF7EF;--line:#E3D9C6;
 --text:#1E1B16;--muted:#6B6252;--accent:#9C6B2E;--accent2:#B5832E;--ink:#F6F1E7;--ok:#3E8E44}}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,"Segoe UI",system-ui,sans-serif;background:var(--bg);color:var(--text);
 padding:32px;line-height:1.5;min-height:100vh}
[hidden]{display:none!important}   /* `hidden` must win over display:grid/flex rules */
.wrap{max-width:760px;margin:0 auto}
header{display:flex;align-items:center;gap:14px;margin-bottom:6px}
header #quit{margin-inline-start:auto}
.mono{width:46px;height:46px;border-radius:11px;background:var(--accent);display:grid;place-items:center}
.mono svg{display:block}
h1{font-family:"Hoefler Text",Georgia,serif;font-size:30px;font-weight:600}
.tag{color:var(--muted);font-size:14px;margin:0 0 24px 60px}
.bar{display:flex;gap:10px;margin-bottom:14px}
#url{flex:1;background:var(--surface);border:1px solid var(--line);border-radius:10px;
 padding:12px 14px;color:var(--text);font-size:14px;direction:ltr}
#go{background:var(--accent);color:var(--ink);border:none;border-radius:10px;padding:0 22px;
 font-weight:600;font-size:14px;cursor:pointer}
#go:disabled{opacity:.55;cursor:default}
.adv{background:var(--surface);border:1px solid var(--line);border-radius:12px;margin-bottom:22px}
.adv>summary{cursor:pointer;padding:12px 16px;font-size:13px;color:var(--muted);list-style:none;
 user-select:none}
.adv>summary::-webkit-details-marker{display:none}
.adv>summary::before{content:"▸ ";color:var(--accent)}
.adv[open]>summary::before{content:"▾ "}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px;padding:4px 16px 16px}
.grid label{display:flex;align-items:center;gap:8px;color:var(--text);font-size:13px}
.grid input[type=checkbox]{accent-color:var(--accent);width:16px;height:16px;flex:none}
.grid select{background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);
 padding:5px 8px;font-size:13px;margin-inline-start:auto}
.sel{grid-column:1 / -1}
.grid input[type=text],.grid input[type=number],.multi textarea,.kind select{background:var(--bg);
 border:1px solid var(--line);border-radius:8px;color:var(--text);padding:6px 8px;font:inherit;font-size:13px}
.grid input[type=number]{width:80px}
.grid .sel input[type=text]{flex:1;min-width:0}
.multi{margin-bottom:14px;display:grid;gap:8px}
.multi textarea{width:100%;min-height:110px;box-sizing:border-box;direction:ltr;font-family:ui-monospace,monospace}
.multi .row{display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:13px;color:var(--muted)}
.kind select{height:100%}
.card{margin:0 16px 16px;text-align:center}
.card img{max-width:100%;border-radius:10px;border:1px solid var(--line)}
.multi input[type=number]{width:70px;background:var(--bg);border:1px solid var(--line);border-radius:8px;
 color:var(--text);padding:5px 8px}
.grid input[type=color]{width:36px;height:30px;border:1px solid var(--line);border-radius:8px;
 background:var(--bg);padding:2px}
#cardbtn{background:var(--bg);border:1px solid var(--accent);color:var(--accent2);border-radius:8px;
 padding:7px 14px;cursor:pointer;font:inherit;font-size:13px}
#cardbtn:disabled{opacity:.5}
.subs{margin:0 16px 14px;border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.subs h4{margin:0 0 8px;font-size:12px;color:var(--muted);font-weight:500}
.subs .rows{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:6px 14px;
 max-height:190px;overflow:auto}
.subs label{display:flex;align-items:center;gap:7px;font-size:13px}
.subs select{background:var(--bg);border:1px solid var(--line);border-radius:7px;color:var(--text);
 font-size:12px;padding:3px 4px;max-width:150px}
.subs select.on{border-color:var(--accent);color:var(--accent2)}
.subs .k{font-size:11px;color:var(--muted)}
.style-row .controls{display:flex;gap:8px;margin-inline-start:auto;align-items:center}
.style-row input[type=number]{width:60px;background:var(--bg);border:1px solid var(--line);
 border-radius:8px;color:var(--text);padding:5px 6px;font-size:13px}
.style-row input[type=color]{width:36px;height:30px;border:1px solid var(--line);border-radius:8px;
 background:var(--bg);padding:2px;cursor:pointer}
.preview{margin:0 16px 16px;height:120px;border-radius:10px;border:1px solid var(--line);
 background:
  repeating-linear-gradient(45deg,rgba(255,255,255,.03) 0 10px,transparent 10px 20px),
  linear-gradient(135deg,#1b2436,#0c1118);
 display:flex;align-items:flex-end;justify-content:center;overflow:hidden}
.preview b{font-family:"Cairo","Geeza Pro",sans-serif;color:#fff;font-size:28px;font-weight:400;
 padding-bottom:24px;text-align:center;direction:rtl;max-width:92%;
 text-shadow:0 0 1.6px #000,0 0 1.6px #000,1px 1px .8px #000}
.job{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:12px}
.jtop{display:flex;justify-content:space-between;align-items:center;font-size:13px;margin-bottom:8px;gap:10px}
.jtop .u{color:var(--muted);direction:ltr;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.state{font-weight:600}
.state.completed{color:var(--ok)} .state.failed,.state.canceled{color:var(--danger)}
.pbar{height:7px;background:var(--line);border-radius:999px;overflow:hidden}
.pbar i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .3s}
.pbar i.done{background:var(--ok)}
.meta{color:var(--muted);font-size:12px;margin-top:7px;direction:ltr;text-align:start;
 font-variant-numeric:tabular-nums}
.files{margin-top:7px;font-size:12px}
.files a,.files span{color:var(--text);direction:ltr;display:block;overflow:hidden;
 text-overflow:ellipsis;white-space:nowrap}
.x{color:var(--muted);cursor:pointer;background:none;border:1px solid var(--line);border-radius:8px;
 padding:3px 10px;font-size:12px;flex:none}
.empty{color:var(--muted);text-align:center;padding:30px}
.err{color:var(--danger);font-size:12px;margin-top:6px}
.jbtns{display:flex;gap:6px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
.jtools{display:flex;justify-content:flex-start;margin-bottom:10px}
.editor{position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;
 justify-content:center;z-index:50;padding:20px}
.editor[hidden]{display:none}
.ed-box{background:var(--surface);border:1px solid var(--line);border-radius:14px;
 width:min(680px,100%);max-height:86vh;display:flex;flex-direction:column;overflow:hidden}
.ed-head{display:flex;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid var(--line)}
.ed-head select{background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:5px 8px}
.ed-head .sp{margin-inline-start:auto}
.ed-body{overflow:auto;padding:6px 16px}
.cue{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}
.cue .t{color:var(--muted);font-size:11px;direction:ltr;flex:none;width:118px;
 font-variant-numeric:tabular-nums;padding-top:7px}
.cue textarea{flex:1;background:var(--bg);border:1px solid var(--line);border-radius:8px;
 color:var(--text);font:inherit;font-size:14px;padding:6px 8px;resize:vertical;min-height:38px;direction:rtl}
.ed-foot{display:flex;gap:10px;padding:14px 16px;border-top:1px solid var(--line)}
.ed-foot button{border-radius:9px;padding:8px 16px;font-size:13px;font-weight:600;cursor:pointer;
 border:1px solid var(--line);background:var(--bg);color:var(--text)}
.ed-foot .primary{background:var(--accent);color:var(--ink);border:none}
.ed-foot .sp{margin-inline-start:auto}
:focus-visible{outline:2px solid var(--accent2);outline-offset:2px}
/* High-contrast: follows the OS "increase contrast" setting (no toggle, no JS). */
@media (prefers-contrast:more){
 :root{--muted:var(--text);--line:var(--text)}
 #url,.job,.x,.adv{border-width:2px}
 #go,.x{outline:1px solid currentColor}
}
"""

# The wordmark glyph (ink-coloured), sized to sit inside the gold .mono box.
_MARK = ('<svg width="26" height="26" viewBox="0 0 64 64">'
         '<rect x="18" y="17" width="28" height="6.4" rx="1" fill="#0E1420"/>'
         '<rect x="28.8" y="17" width="6.4" height="22" rx="1" fill="#0E1420"/>'
         '<rect x="23" y="36.4" width="18" height="3.2" rx="1.4" fill="#0E1420"/>'
         '<rect x="20" y="46" width="15" height="3.2" rx="1.6" fill="#0E1420" opacity=".5"/>'
         '<circle cx="40" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/>'
         '<circle cx="46" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/></svg>')

# Standalone favicon: the gold tile + the wordmark glyph (served at /favicon.svg).
FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
               '<rect width="64" height="64" rx="14" fill="#C9A227"/>'
               '<rect x="18" y="17" width="28" height="6.4" rx="1" fill="#0E1420"/>'
               '<rect x="28.8" y="17" width="6.4" height="22" rx="1" fill="#0E1420"/>'
               '<rect x="23" y="36.4" width="18" height="3.2" rx="1.4" fill="#0E1420"/>'
               '<rect x="20" y="46" width="15" height="3.2" rx="1.6" fill="#0E1420" opacity=".55"/>'
               '<circle cx="40" cy="47.6" r="2.1" fill="#0E1420" opacity=".55"/>'
               '<circle cx="46" cy="47.6" r="2.1" fill="#0E1420" opacity=".55"/></svg>')


def render_index(token: str, ensure_arabic: bool = False) -> str:
    tok = html.escape(token, quote=True)
    checked = " checked" if ensure_arabic else ""
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="tarjim-token" content="{tok}">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<title>Tarjim — ترجِم</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
  <header><div class="mono">{_MARK}</div><h1>Tarjim&nbsp;<span style="font-family:'Geeza Pro'">ترجِم</span></h1>
    <button type="button" id="quit" class="x" title="أوقف ترجِم (تُستأنف التنزيلات عند التشغيل التالي) · Stop Tarjim (downloads resume next time)">إيقاف · Quit</button></header>
  <p class="tag">نزّل الفيديو مع ترجماته — بإتقان · Download video with subtitles</p>
  <div class="bar">
    <span class="kind"><select id="kind" title="نوع المهمة · Job type">
      <option value="single">فيديو · Video</option>
      <option value="playlist">قائمة تشغيل · Playlist</option>
      <option value="batch">دفعة روابط · Batch</option>
      <option value="course">دورة (JSON) · Course</option>
    </select></span>
    <input id="url" type="text" placeholder="ألصق رابط فيديو… / Paste a URL…" dir="ltr">
    <button id="go">تنزيل</button>
  </div>
  <div class="multi" id="multi" hidden>
    <textarea id="multitext" placeholder="https://…&#10;https://…"></textarea>
    <div class="row">
      <span id="plrow"><label>الحدّ · Limit <input id="limit" type="number" min="1" max="500"></label>
        <label><input id="reverse" type="checkbox"> عكس الترتيب · Reverse</label></span>
      <label><input id="number" type="checkbox"> ترقيم الملفات (01 - …) · Number files</label>
      <label>يبدأ من · Start <input id="startnum" type="number" min="0" value="1"></label>
    </div>
  </div>
  <details class="adv">
    <summary>خيارات · Options</summary>
    <div class="grid">
      <label class="sel">الترجمة المحروقة · Burn subtitles
        <select id="burnsel">
          <option value="">بلا · None</option>
          <option value="ar">العربية · Arabic</option>
          <option value="en">الإنجليزية · English</option>
          <option value="ar+en">العربية + الإنجليزية · Both</option>
        </select>
      </label>
      <label><input id="ar" type="checkbox"{checked}> ترجمة عربية تلقائية · Auto Arabic subtitles</label>
      <label class="sel">توليد لغات أخرى · Also generate
        <input id="genl" type="text" maxlength="40" placeholder="fr,tr" dir="ltr" autocomplete="off">
      </label>
      <label><input id="embed" type="checkbox"> تضمين الترجمة كمسار · Embed subtitle track</label>
      <label><input id="audio" type="checkbox"> صوت فقط · Audio only</label>
      <label><input id="thumb" type="checkbox"> الصورة المصغّرة · Thumbnail</label>
      <label><input id="arnorm" type="checkbox"> تطبيع عربي · Normalize Arabic</label>
      <label class="sel">الجودة القصوى · Max quality
        <span class="controls">
          <select id="quality">
            <option value="">تلقائي · Auto</option>
            <option value="2160">2160p (4K)</option>
            <option value="1440">1440p</option>
            <option value="1080">1080p</option>
            <option value="720">720p</option>
            <option value="480">480p</option>
          </select>
          <button type="button" id="probe" title="افحص الجودات والترجمات المتاحة قبل التنزيل · List qualities and subtitles before downloading">فحص · Probe</button>
        </span>
      </label>
      <label class="sel style-row">تنسيق الحرق · Burn style
        <span class="controls">
          <input id="color" type="color" value="#ffffff" title="اللون · Colour">
          <input id="size" type="number" min="12" max="72" placeholder="28" title="الحجم · Size">
          <input id="outline" type="number" min="0" max="6" step="0.2" placeholder="1.6" title="الحدّ · Outline">
          <input id="margin" type="number" min="0" max="120" placeholder="24" title="الهامش · Margin">
        </span>
      </label>
    </div>
    <div class="subs" id="subs" hidden>
      <h4>الترجمات المتاحة — اختر مكان كل ترجمة · Available subtitles — choose where each one goes</h4>
      <div class="rows" id="subrows"></div>
    </div>
    <div class="preview"><b id="pv">نموذج ترجمة عربية · 123</b></div>
  </details>
  <details class="adv">
    <summary>متقدّم · Advanced</summary>
    <div class="grid">
      <label class="sel">إعداد جاهز · Preset
        <select id="preset">
          <option value="">بلا · None</option>
          <option value="archive">archive — أعلى جودة</option>
          <option value="share">share — 1080p</option>
          <option value="social">social — محروقة</option>
          <option value="whatsapp">whatsapp — ≤64MB</option>
          <option value="study">study — مسار + محروقة</option>
          <option value="coursera">coursera — محاضرات ar+en</option>
        </select>
      </label>
      <label><input id="whisper" type="checkbox"> بلا ترجمة؟ Whisper ثم حرق · None? Whisper + burn</label>
      <label><input id="clean" type="checkbox"> تنظيف الترجمة · Clean subtitles</label>
      <label><input id="hw" type="checkbox"> ترميز بالعتاد · Hardware encode</label>
      <label><input id="archive" type="checkbox"> تخطّي ما نُزّل سابقًا · Skip downloaded</label>
      <label class="sel">مسارات ثنائية مدمجة · Merged dual tracks
        <input id="dual" type="text" maxlength="40" placeholder="ar+en,ar+fr" dir="ltr" autocomplete="off"></label>
      <label>CRF <input id="crf" type="number" min="0" max="51" placeholder="18"></label>
      <label>الحجم الأقصى MB · Max size <input id="maxsize" type="number" min="1" placeholder="64"></label>
      <label>مقطع · Clip <input id="clip" type="text" maxlength="40" placeholder="0:30-1:45" dir="ltr"></label>
      <label>إزاحة الترجمة (ث) · Offset s <input id="offset" type="number" step="0.1" placeholder="0"></label>
      <label class="sel">SponsorBlock
        <select id="sponsor">
          <option value="">بلا · Off</option>
          <option value="mark">تعليم المقاطع · Mark chapters</option>
          <option value="remove">حذف المقاطع · Remove segments</option>
        </select>
      </label>
      <label class="sel">اسم الملف · File name
        <input id="fname" type="text" maxlength="200" placeholder="%(title)s" autocomplete="off"></label>
      <label class="sel">الخط · Font
        <input id="font" type="text" maxlength="64" list="fontlist" placeholder="Amiri" autocomplete="off">
        <datalist id="fontlist"></datalist></label>
      <label>لون الحدّ · Outline colour <input id="ocolor" type="color" value="#000000"></label>
      <label>الظل · Shadow <input id="shadow" type="number" min="0" max="10" step="0.5" placeholder="0"></label>
      <label>حجم السطر العلوي · Top line size <input id="topsize" type="number" min="8" max="200" placeholder="22"></label>
      <label class="sel"><button type="button" id="cardbtn">معاينة التنسيق · Style card</button></label>
    </div>
    <div class="card"><img id="card" alt="" hidden></div>
  </details>
  <div id="jobs"><div class="empty">لا تنزيلات بعد · No downloads yet</div></div>
</div>
<div class="editor" id="editor" hidden>
  <div class="ed-box">
    <div class="ed-head"><b>تحرير الترجمة · Edit subtitles</b>
      <select id="edsel"></select>
      <button class="x sp" id="edclose">إغلاق · Close</button></div>
    <div class="ed-body" id="edbody"></div>
    <div class="ed-foot">
      <button class="primary" id="edsave">حفظ · Save</button>
      <button id="edburn">حفظ وحرق · Save &amp; burn</button>
      <span class="sp"></span>
    </div>
  </div>
</div>
<script src="/app.js"></script></body></html>"""


APP_JS = r"""
'use strict';
const TOKEN = document.querySelector('meta[name=tarjim-token]').content;
const H = {'X-Tarjim-Token': TOKEN, 'Content-Type': 'application/json'};
const $ = (id) => document.getElementById(id);
const STATE_AR = {queued:'في الانتظار',probing:'جارٍ الفحص',ready:'جاهز',downloading:'يُنزّل',
  paused:'متوقّف',postprocessing:'المعالجة النهائية',completed:'اكتمل',failed:'فشل',canceled:'أُلغي'};
const ACTIVE = ['downloading','probing','ready','paused','queued','postprocessing'];

async function jget(p){ const r = await fetch(p,{headers:H}); return r.json(); }
async function jpost(p,b){ const r = await fetch(p,{method:'POST',headers:H,body:JSON.stringify(b||{})}); return r.json(); }

function esc(s){ const d=document.createElement('div'); d.textContent=s==null?'':s; return d.innerHTML; }
function base(p){ return (p||'').split('/').pop(); }

function meta(j){
  const parts = [];
  if(j.progress) parts.push(Math.round(j.progress)+'%');
  if(j.speed) parts.push(esc(j.speed));
  if(j.eta) parts.push('ETA '+esc(j.eta));
  return parts.join('  ·  ');
}

function render(jobs){
  const box = $('jobs');
  if(!jobs.length){ box.innerHTML='<div class="empty">لا تنزيلات بعد · No downloads yet</div>'; return; }
  const TERMINAL = ['completed','failed','canceled'];
  const tools = jobs.some(j=> TERMINAL.includes(j.state))
    ? '<div class="jtools"><button id="clearfin">مسح المنتهية · Clear finished</button></div>' : '';
  box.innerHTML = tools + jobs.map(j=>{
    const terminal = TERMINAL.includes(j.state);
    const paused = !!j.paused, waiting = !!j.waiting;
    const active = ACTIVE.includes(j.state) && !terminal && !paused && !waiting;
    const pct = j.state==='completed' ? 100 : Math.round(j.progress||0);
    let st = STATE_AR[j.state]||j.state;
    if(paused) st = 'موقوف · Paused';
    else if(waiting) st = 'في الطابور · Queued #'+j.pos;
    const m = active ? meta(j) : '';
    const files = (j.state==='completed' && (j.files||[]).length)
      ? `<div class="files">${j.files.map(f=>`<span>${esc(base(f))}</span>`).join('')}</div>` : '';
    const done = j.state==='completed';
    const failed = j.state==='failed' || j.state==='canceled';
    const btns = j.burning ? `<span class="meta">${esc(j.burn_info||'جارٍ الحرق… · Burning…')}</span><button class="x" data-burnx="${esc(j.id)}">إلغاء الحرق · Stop burn</button>`
      : done ? `<button class="x" data-ed="${esc(j.id)}">✎ الترجمة · Subtitles</button>` : '';
    return `<div class="job">
      <div class="jtop"><span class="u">${esc(j.url)}</span>
        <span class="state ${esc(paused?'paused':j.state)}">${st}</span>
        <span class="jbtns">${btns}
        ${waiting?`<button class="x" data-up="${esc(j.id)}" title="قدّم · Earlier">▲</button><button class="x" data-down="${esc(j.id)}" title="أخّر · Later">▼</button>`:''}
        ${paused?`<button class="x" data-resume="${esc(j.id)}">▶ استئناف · Resume</button>`:''}
        ${(active||waiting)?`<button class="x" data-pause="${esc(j.id)}">⏸ إيقاف · Pause</button>`:''}
        ${failed?`<button class="x" data-retry="${esc(j.id)}">↻ إعادة · Retry</button>`:''}
        ${terminal?`<button class="x" data-rm="${esc(j.id)}">🗑 إزالة · Remove</button>`:''}
        ${(active||waiting||paused)?`<button class="x" data-id="${esc(j.id)}">إلغاء</button>`:''}</span></div>
      <div class="pbar"><i class="${pct>=100?'done':''}" style="width:${pct}%"></i></div>
      ${m?`<div class="meta">${m}</div>`:''}
      ${files}
      ${j.error?`<div class="err">${esc(j.error)}</div>`:''}
    </div>`;
  }).join('');
  box.querySelectorAll('[data-id]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.id+'/cancel'));
  box.querySelectorAll('[data-burnx]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.burnx+'/burn/cancel').then(tick));
  box.querySelectorAll('[data-ed]').forEach(b=> b.onclick=()=> openEditor(b.dataset.ed));
  box.querySelectorAll('[data-retry]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.retry+'/retry').then(tick));
  box.querySelectorAll('[data-rm]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.rm+'/remove').then(tick));
  box.querySelectorAll('[data-pause]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.pause+'/pause').then(tick));
  box.querySelectorAll('[data-resume]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.resume+'/resume').then(tick));
  box.querySelectorAll('[data-up]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.up+'/move',{dir:'up'}).then(tick));
  box.querySelectorAll('[data-down]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.down+'/move',{dir:'down'}).then(tick));
  const cf=$('clearfin'); if(cf) cf.onclick=()=> jpost('/api/jobs/clear').then(tick);
}

async function tick(){ try{ const d = await jget('/api/jobs'); render(d.jobs||[]); }catch(e){} }

function collectOpts(url){
  const o = {url};
  o.ensure_arabic = $('ar').checked;
  if ($('genl').value.trim()) o.gen_langs = $('genl').value.trim();
  const bs = $('burnsel').value;          // '' none · 'ar'/'en' one · 'ar+en' both
  if(bs === 'ar+en') o.dual_burn = true;
  else if(bs){ o.burn = true; o.burn_lang = bs; }
  if($('embed').checked) o.embed_subs = true;
  if($('audio').checked) o.audio = true;
  if($('thumb').checked) o.thumbnail = true;
  if($('arnorm').checked) o.ar_normalize = true;
  if($('quality').value) o.max_height = parseInt($('quality').value, 10);
  const picked = [...document.querySelectorAll('#subrows select')].filter(s=>s.value);
  if(picked.length)
    o.tracks = picked.map(s=>({lang:s.dataset.lang, auto:s.dataset.auto==='1', place:s.value}));
  if($('color').value.toLowerCase() !== '#ffffff') o.sub_color = $('color').value;
  if($('size').value) o.sub_size = parseInt($('size').value, 10);
  if($('outline').value) o.sub_outline = parseFloat($('outline').value);
  if($('margin').value) o.sub_margin = parseInt($('margin').value, 10);
  const v = (id)=> $(id).value.trim();
  if(v('preset')) o.preset = v('preset');
  if($('whisper').checked) o.whisper = true;
  if($('clean').checked) o.clean_subs = true;
  if($('hw').checked) o.hw = true;
  if($('archive').checked) o.archive = true;
  if(v('dual')) o.dual = v('dual');
  if(v('crf')) o.crf = parseInt(v('crf'), 10);
  if(v('maxsize')) o.max_size = parseFloat(v('maxsize'));
  if(v('clip')) o.clip = v('clip');
  if(v('offset')) o.sub_offset = parseFloat(v('offset'));
  if(v('sponsor')) o.sponsorblock = v('sponsor');
  if(v('fname')) o.name = v('fname');
  Object.assign(o, styleExtra());
  const k = $('kind').value;
  if(k !== 'single'){
    o.kind = k;
    if(k !== 'playlist') o.text = $('multitext').value;
    if(k === 'playlist'){ if(v('limit')) o.limit = parseInt(v('limit'),10); if($('reverse').checked) o.reverse = true; }
    if($('number').checked){ o.number = true; o.start_number = parseInt(v('startnum')||'1',10); }
  }
  return o;
}
function styleExtra(){
  const o = {};
  if($('font').value.trim()) o.sub_font = $('font').value.trim();
  if($('ocolor').value.toLowerCase() !== '#000000') o.sub_outline_color = $('ocolor').value;
  if($('shadow').value) o.sub_shadow = parseFloat($('shadow').value);
  if($('topsize').value) o.sub_size_top = parseInt($('topsize').value, 10);
  return o;
}
// job type: playlist uses the URL box; batch/course paste a list / JSON manifest
function syncKind(){
  const k = $('kind').value, multi = k === 'batch' || k === 'course';
  $('multi').hidden = k === 'single';
  $('multitext').hidden = !multi;
  $('plrow').hidden = k !== 'playlist';
  $('url').hidden = multi;
  $('multitext').placeholder = k === 'course'
    ? '{"lectures":[{"video":"https://…","subs":{"ar":"https://…/ar.srt"}}]}' : 'https://…\nhttps://…';
}
$('kind').onchange = syncKind; syncKind();
// server-rendered style card: the real libass/Amiri burn, not a CSS imitation
$('cardbtn').onclick = async ()=>{
  const b = $('cardbtn'); b.disabled = true;
  try{
    const o = collectOpts('');
    const d = await jpost('/api/stylecard', {...o, dual: !!(o.dual || o.dual_burn)});
    if(d && d.png){ $('card').src = d.png; $('card').hidden = false; }
  }catch(e){}
  finally{ b.disabled = false; }
};
jget('/api/fonts').then(d=>{
  const dl = $('fontlist');
  for(const f of (d && d.fonts) || []){ const o = document.createElement('option'); o.value = f; dl.appendChild(o); }
}).catch(()=>{});

function updatePreview(){
  const pv = $('pv');
  const o = parseFloat($('outline').value) || 1.6;
  pv.style.color = $('color').value || '#fff';
  pv.style.fontSize = ($('size').value || 28) + 'px';
  pv.style.paddingBottom = ($('margin').value || 24) + 'px';
  const sh = `0 0 ${o}px #000, 0 0 ${o}px #000, 1px 1px .8px #000`;
  pv.style.textShadow = sh;
  pv.textContent = 'نموذج ترجمة عربية · 123';
}
['color','size','outline','margin'].forEach(id=>{
  $(id).addEventListener('input', updatePreview);
});
updatePreview();

$('go').onclick = async ()=>{
  const k = $('kind').value, url = $('url').value.trim();
  if((k === 'single' || k === 'playlist') ? !url : !$('multitext').value.trim()) return;
  const b = $('go'), was = b.textContent; b.disabled = true;
  try{
    const d = await jpost('/api/jobs', collectOpts(url));
    if(k !== 'single'){
      b.textContent = d && d.queued != null
        ? `${d.queued} ✓` + (d.errors && d.errors.length ? ` · ${d.errors.length} ✗` : '')
        : 'تعذّر · failed';
      if(d && d.queued) $('multitext').value = '';
    }
    $('url').value = '';
  }catch(e){}
  finally{ b.disabled = false; if(k !== 'single') setTimeout(()=>{ b.textContent = was; }, 3000); }
  tick();
};
$('url').addEventListener('keydown', e=>{ if(e.key==='Enter') $('go').click(); });
// a link sent by the browser extension (#add=URL): fill the box only. Any website could
// link here, so nothing starts until the user presses Download / Probe.
function fromExtension(){
  const m = location.hash.match(/^#add=(.+)$/);
  if(!m) return;
  history.replaceState(null, '', location.pathname + location.search);
  let u = '';
  try{ u = decodeURIComponent(m[1]); }catch(e){ return; }
  if(u.length > 2048 || !/^https?:\/\/\S+$/i.test(u)) return;
  $('kind').value = 'single'; syncKind();
  $('url').value = u;
  $('url').focus(); $('url').select();
}
fromExtension();
window.addEventListener('hashchange', fromExtension);   // a second link into an open tab
$('quit').onclick = async ()=>{
  if(!confirm('إيقاف ترجِم؟ التنزيلات الجارية تُستأنف عند التشغيل التالي.\nStop Tarjim? Running downloads resume next time.')) return;
  try{ es.close(); }catch(e){}            // stop live updates reconnecting
  try{ await jpost('/api/quit'); }catch(e){}
  document.body.replaceChildren();
  const m = document.createElement('p');
  m.style.cssText = 'text-align:center;margin-top:30vh;color:#8b96aa';
  m.textContent = 'توقّف ترجِم — يمكنك إغلاق هذه النافذة · Tarjim stopped — you can close this tab.';
  document.body.appendChild(m);
};

// probe the pasted URL for the qualities it actually offers, then fill the picker
$('probe').onclick = async ()=>{
  const url = $('url').value.trim(); if(!url) return;
  const b = $('probe'), was = b.textContent; b.disabled = true; b.textContent = '… · Probing';
  try{
    const d = await jget('/api/formats?url=' + encodeURIComponent(url));
    const hs = (d && d.heights) || [];
    const q = $('quality'); q.innerHTML = '<option value="">تلقائي · Auto</option>';
    for(const h of hs){
      const o = document.createElement('option');
      o.value = h; o.textContent = h + 'p' + (h>=2160?' (4K)':'');
      q.appendChild(o);
    }
    renderSubs((d && d.subtitles) || []);
    b.textContent = hs.length ? (hs.length + ' جودة · formats') : 'لا جودات · none';
  }catch(e){ b.textContent = 'تعذّر · failed'; }
  finally{ b.disabled = false; setTimeout(()=>{ b.textContent = was; }, 2500); }
};
// subtitle tracks the video offers (names come from the site -> textContent only)
const KIND = {up:'مرفوعة · uploaded', auto:'تلقائية · auto', tr:'مترجمة آليًا · machine'};
const PLACES = [['', '— لا · skip'], ['soft', 'داخل الفيديو · in video'], ['file', 'ملف منفصل · .srt file'],
                ['both', 'داخل + ملف · in video + file'], ['burn', 'محروقة · burned in']];
function renderSubs(tracks){
  const box = $('subs'), rows = $('subrows'); rows.replaceChildren();
  box.hidden = false;
  if(!tracks.length){
    const e = document.createElement('div'); e.className = 'k';
    e.textContent = 'لا ترجمات متاحة — فعّل «ترجمة عربية تلقائية» لتوليدها · None offered — enable Auto Arabic to generate';
    rows.appendChild(e); return;
  }
  for(const t of tracks){
    const l = document.createElement('label'), c = document.createElement('select');
    c.dataset.lang = t.lang; c.dataset.auto = t.auto ? '1' : '0';
    for(const [v, txt] of PLACES){ const op = document.createElement('option'); op.value = v; op.textContent = txt; c.appendChild(op); }
    c.onchange = ()=> c.classList.toggle('on', !!c.value);
    const n = document.createElement('span'); n.textContent = t.name + ' (' + t.lang + ')';
    const k = document.createElement('span'); k.className = 'k';
    k.textContent = t.translated ? KIND.tr : t.auto ? KIND.auto : KIND.up;
    l.append(c, n, k); rows.appendChild(l);
  }
}
// live updates via Server-Sent Events (EventSource can't set headers -> token in query)
const es = new EventSource('/api/events?token=' + encodeURIComponent(TOKEN));
// the first frame lists every job; later frames only what changed / was removed / moved
const LIVE = new Map(); let ORDER = [];
es.onmessage = (e)=>{ try{
  const d = JSON.parse(e.data);
  if(d.jobs){ LIVE.clear(); d.jobs.forEach(j=> LIVE.set(j.id, j)); ORDER = d.jobs.map(j=> j.id); }
  (d.changed||[]).forEach(j=>{ if(!LIVE.has(j.id)) ORDER.unshift(j.id); LIVE.set(j.id, j); });
  (d.removed||[]).forEach(id=>{ LIVE.delete(id); ORDER = ORDER.filter(x=> x!==id); });
  if(d.order) ORDER = d.order;
  render(ORDER.map(id=> LIVE.get(id)).filter(Boolean));
}catch(_){} };
tick();   // instant first paint while the stream connects

// ---- subtitle editor: review/fix cues, then save or save+burn ----
let edJob=null, edName=null, edCues=[];
function fmtMs(ms){ ms=Math.max(0,ms|0); const s=Math.floor(ms/1000), m=Math.floor(s/60);
  return (m<10?'0':'')+m+':'+((s%60)<10?'0':'')+(s%60)+'.'+('00'+(ms%1000)).slice(-3); }
function langOf(name){ const m=(name||'').match(/\.([a-z]{2,3})\.srt$/i); return m?m[1].toLowerCase():'ar'; }

async function openEditor(id){
  const d = await jget('/api/jobs/'+id+'/subs');
  const subs = d.subs||[];
  if(!subs.length){ alert('لا ترجمات لهذا التنزيل · No subtitles for this download'); return; }
  edJob = id;
  $('edsel').innerHTML = subs.map(s=>`<option value="${esc(s.name)}">${esc(s.name)}</option>`).join('');
  await loadSub(subs[0].name);
  $('editor').hidden = false;
}
async function loadSub(name){
  edName = name; $('edsel').value = name;
  const d = await jget('/api/jobs/'+edJob+'/subs/'+encodeURIComponent(name));
  edCues = d.cues||[];
  $('edbody').innerHTML = edCues.map((c,i)=>
    `<div class="cue"><span class="t">${fmtMs(c.start)} → ${fmtMs(c.end)}</span>`+
    `<textarea data-i="${i}">${esc(c.text)}</textarea></div>`).join('')
    || '<div class="empty">ترجمة فارغة · empty</div>';
}
function collectCues(){
  $('edbody').querySelectorAll('textarea').forEach(t=>{ edCues[+t.dataset.i].text = t.value; });
  return edCues;
}
async function saveSub(){
  await fetch('/api/jobs/'+edJob+'/subs/'+encodeURIComponent(edName),
    {method:'PUT', headers:H, body:JSON.stringify({cues: collectCues()})});
}
$('edsel').onchange = ()=> loadSub($('edsel').value);
$('edclose').onclick = ()=>{ $('editor').hidden = true; };
$('edsave').onclick = async ()=>{ await saveSub(); $('editor').hidden = true; tick(); };
$('edburn').onclick = async ()=>{
  await saveSub();
  await jpost('/api/jobs/'+edJob+'/burn', {burn_lang: langOf(edName)});
  $('editor').hidden = true; tick();
};
"""
