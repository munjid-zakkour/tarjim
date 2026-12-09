"""Served HTML page + external JS (no inline script, for a strict CSP)."""
from __future__ import annotations

import html
import json
import re

from ..i18n import Translator

_DARK = """--bg:#0E1420;--card:#161E2E;--soft:#1D2638;--line:#2A3346;
 --text:#ECE7DD;--muted:#9AA3B2;--accent:#E3C66B;--gold:#C9A227;--strong:#C9A227;--on-strong:#0E1420;
 --warm:#c9a22714;--danger:#E06C6C;--ok:#6FBF73;--shadow:#00000088"""

_CSS = """
:root{--bg:#F6F1E7;--card:#FFFDF8;--soft:#EFE6D3;--line:#E3D9C6;--text:#1E1B16;--muted:#6B6252;
 --accent:#9C6B2E;--gold:#C9A227;--strong:#0E1420;--on-strong:#F6F1E7;--warm:#FFFAF0;
 --danger:#B84A3E;--ok:#3E8E44;--shadow:#5a4a2a55}
/* theme: data-theme is system | light | dark (custom colours ride on a light or dark base) */
:root[data-theme=dark]{""" + _DARK + """}
@media (prefers-color-scheme:dark){:root[data-theme=system]{""" + _DARK + """}}
:root[data-mode=custom]{--card:color-mix(in srgb,var(--bg) 88%,#fff);--soft:color-mix(in srgb,var(--bg) 90%,var(--text));
 --line:color-mix(in srgb,var(--bg) 80%,var(--text));--warm:color-mix(in srgb,var(--accent) 8%,var(--bg))}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:"SF Arabic","Geeza Pro",-apple-system,"Segoe UI",system-ui,sans-serif;background:var(--bg);
 color:var(--text);line-height:1.6;font-size:15px;min-height:100vh}
[hidden]{display:none!important}   /* `hidden` must win over display:grid/flex rules */
button,select,input,textarea{font:inherit;color:inherit}
button{cursor:pointer}
.en{color:var(--muted);font-size:.85em}
.serif{font-family:Amiri,"Geeza Pro","Hoefler Text",Georgia,serif;font-weight:400}
.wrap{max-width:740px;margin:0 auto;padding:22px 20px 80px}
nav{display:flex;align-items:center;gap:10px}
.mono{width:32px;height:32px;border-radius:9px;background:#C9A227;display:grid;place-items:center}
.mono svg{display:block}
nav .name{font-size:20px}
nav .sp,.sec .sp{margin-inline-start:auto}
.link{background:none;border:none;color:var(--muted);font-size:13px;padding:4px 8px;border-radius:7px}
.link:hover{color:var(--text);background:var(--soft)}
.link:disabled{opacity:.55;cursor:default}
.hero{text-align:center;margin:56px 0 24px}
.hero h1{font-size:44px;line-height:1.25}
.hero p{color:var(--muted);margin-top:6px}
.box{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:8px;display:flex;
 align-items:center;gap:6px;box-shadow:0 10px 30px -18px var(--shadow)}
.box:focus-within{border-color:var(--accent)}
.box select{border:none;background:var(--soft);border-radius:12px;padding:10px;font-size:14px}
#url{flex:1;min-width:0;border:none;background:none;padding:12px 10px;font-size:16px;direction:ltr}
#url:focus{outline:none}
#go{background:var(--strong);color:var(--on-strong);border:none;border-radius:12px;padding:12px 24px;font-weight:600;margin-inline-start:auto}
#go:disabled{opacity:.55;cursor:default}
.multi{margin-top:10px;display:grid;gap:8px}
.multi textarea{width:100%;min-height:110px;background:var(--card);border:1px solid var(--line);border-radius:14px;
 padding:10px 12px;direction:ltr;font-family:ui-monospace,monospace;font-size:13px}
.multi .row{display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:13px;color:var(--muted)}
.hint{display:flex;justify-content:center;align-items:center;gap:10px;margin-top:8px;font-size:13px;color:var(--muted);flex-wrap:wrap}
.hint b{color:var(--text);font-weight:600}
.recipes{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px;margin:26px 0 14px}
.recipes input{position:absolute;opacity:0;pointer-events:none}
.rc{display:block;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;cursor:pointer;position:relative}
.rc b{display:block;font-size:14.5px}
.rc span{display:block;font-size:12px;color:var(--muted)}
.rc .ic{display:block;width:24px;height:24px;margin-bottom:6px;fill:none;stroke:var(--accent);stroke-width:1.6;
 stroke-linecap:round;stroke-linejoin:round}
input:checked+.rc{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent);background:var(--warm)}
input:checked+.rc::after{content:"✓";position:absolute;top:10px;inset-inline-end:12px;color:var(--accent);font-weight:700}
input:focus-visible+.rc{outline:2px solid var(--accent);outline-offset:2px}
.sentence{background:var(--soft);border-radius:14px;padding:14px 16px;font-size:14.5px}
.sentence b{color:var(--strong);font-weight:600;border-bottom:1.5px dashed var(--gold)}
:root[data-theme=dark] .sentence b{color:var(--accent)}
@media (prefers-color-scheme:dark){:root[data-theme=system] .sentence b{color:var(--accent)}}
.menu{position:relative}
.menu>summary{list-style:none;display:grid;place-items:center;min-width:32px;height:32px}
.menu>summary::-webkit-details-marker{display:none}
.menu .ico{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round}
.pop{position:absolute;top:38px;inset-inline-start:0;z-index:20;background:var(--card);border:1px solid var(--line);
 border-radius:12px;padding:6px;min-width:200px;box-shadow:0 8px 24px var(--shadow);display:grid;gap:1px}
.pop label,.pop a{display:flex;align-items:center;gap:8px;padding:6px 9px;border-radius:8px;font-size:13.5px;
 cursor:pointer;color:inherit;text-decoration:none}
.pop label:hover,.pop a:hover{background:var(--soft)}
#langmenu .pop{inset-inline-start:auto;inset-inline-end:0}   /* it sits at the end of the bar */
.pop .sub{border-top:1px solid var(--line);margin-top:4px;padding-top:4px}
.pop .sub label{justify-content:space-between}
.pop input[type=color]{width:34px;height:24px;border:1px solid var(--line);border-radius:6px;background:none}
details.fine{margin-top:10px;background:var(--card);border:1px solid var(--line);border-radius:14px}
details.fine>summary{list-style:none;padding:12px 16px;cursor:pointer;color:var(--muted);font-size:13.5px;user-select:none}
details.fine>summary::-webkit-details-marker{display:none}
details.fine>summary::before{content:"＋ ";color:var(--accent)}
details.fine[open]>summary::before{content:"－ "}
.groups{padding:4px 16px 16px;display:grid;gap:20px}
.grp h3{font-size:12px;font-weight:600;color:var(--accent);letter-spacing:.03em;margin-bottom:8px}
.opts{display:grid;grid-template-columns:1fr 1fr;gap:8px 18px}
.opt{display:flex;align-items:center;gap:8px;font-size:13.5px;min-width:0}
.opt input[type=checkbox]{accent-color:var(--accent);width:16px;height:16px;flex:none}
.opt input[type=text],.opt input[type=number],.opt select{margin-inline-start:auto;border:1px solid var(--line);
 background:var(--bg);border-radius:8px;padding:4px 8px;font-size:13px;width:130px;min-width:0}
.opt input[type=text]{direction:ltr}
.opt select{width:auto;max-width:60%}
.opt input[type=color]{margin-inline-start:auto;width:36px;height:28px;border:1px solid var(--line);border-radius:8px;background:var(--bg);padding:2px;cursor:pointer}
.full{grid-column:1/-1}
.preview{height:120px;border-radius:12px;background:
  repeating-linear-gradient(45deg,rgba(255,255,255,.03) 0 10px,transparent 10px 20px),linear-gradient(160deg,#3b4a63,#121a28);
 display:flex;align-items:flex-end;justify-content:center;overflow:hidden}
.preview b{font-family:Amiri,"Geeza Pro",sans-serif;color:#fff;font-size:28px;font-weight:400;padding-bottom:24px;
 text-align:center;direction:rtl;max-width:92%;text-shadow:0 0 1.6px #000,0 0 1.6px #000,1px 1px .8px #000}
.preview img{max-width:100%;display:block;margin:auto;border-radius:10px}
.preview.real{height:auto;background:none}
.more>summary{list-style:none;cursor:pointer}
.more>summary::-webkit-details-marker{display:none}
.more>summary h3::before{content:"＋ "}
.more[open]>summary h3::before{content:"－ "}
.more[open]>summary{margin-bottom:8px}
.subs{border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.subs h4{margin:0 0 8px;font-size:12px;color:var(--muted);font-weight:500}
.subs .rows{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:6px 14px;max-height:190px;overflow:auto}
.subs label{display:flex;align-items:center;gap:7px;font-size:13px}
.subs select{background:var(--bg);border:1px solid var(--line);border-radius:7px;font-size:12px;padding:3px 4px;max-width:150px}
.subs select.on{border-color:var(--accent);color:var(--accent)}
.subs .k{font-size:11px;color:var(--muted)}
.btn{border:1px solid var(--line);background:var(--bg);border-radius:9px;padding:4px 11px;font-size:12.5px}
.btn:hover{border-color:var(--accent)}
.btn:disabled{opacity:.5}
.btn.dark{background:var(--strong);color:var(--on-strong);border-color:var(--strong)}
.sec{display:flex;align-items:baseline;gap:10px;margin:44px 0 12px}
.sec h2{font-size:24px}
.job{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;margin-bottom:12px}
.jt{display:flex;align-items:center;gap:12px}
.ttl{flex:1;min-width:0}
.ttl b,.ttl .u{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:right}
.ttl .u{direction:ltr}
.ttl b{font-weight:600}
.ttl .u{font-size:12px;color:var(--muted)}
.thumb{width:96px;height:54px;border-radius:10px;object-fit:cover;flex:none;background:var(--soft)}
.ring{--p:0;width:46px;height:46px;border-radius:50%;flex:none;display:grid;place-items:center;font-size:12px;font-weight:600;
 background:radial-gradient(closest-side,var(--card) 78%,transparent 80%),conic-gradient(var(--gold) calc(var(--p)*1%),var(--soft) 0)}
.ring.ok{background:radial-gradient(closest-side,var(--card) 78%,transparent 80%),conic-gradient(var(--ok) 100%,var(--soft) 0);color:var(--ok)}
.ring.bad{background:radial-gradient(closest-side,var(--card) 78%,transparent 80%),conic-gradient(var(--danger) 100%,var(--soft) 0);color:var(--danger)}
.ring.wait{background:radial-gradient(closest-side,var(--card) 78%,transparent 80%),conic-gradient(var(--line) 100%,var(--soft) 0);color:var(--muted)}
.steps{display:flex;gap:4px;margin:12px 0 0;font-size:12px;color:var(--muted)}
.steps span{flex:1;text-align:center;padding-top:6px;border-top:3px solid var(--line)}
.steps .d{border-color:var(--ok);color:var(--text)}
.steps .c{border-color:var(--gold);color:var(--text);font-weight:600}
.jm{display:flex;align-items:center;gap:8px;margin-top:10px;font-size:12.5px;color:var(--muted);flex-wrap:wrap}
.jm .sp{margin-inline-start:auto}
.jm .m{direction:ltr;unicode-bidi:isolate;font-variant-numeric:tabular-nums}
.file{direction:ltr;unicode-bidi:isolate;background:var(--soft);border-radius:7px;padding:1px 8px;font-size:12px;color:var(--text);
 max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.note{margin-top:10px;background:var(--soft);border-radius:10px;padding:8px 12px;font-size:13px;color:var(--muted)}
.err{margin-top:10px;background:color-mix(in srgb,var(--danger) 10%,transparent);border-radius:10px;padding:8px 12px;font-size:13px;color:var(--danger)}
.empty{color:var(--muted);text-align:center;padding:30px;border:1px dashed var(--line);border-radius:16px}
.editor{position:fixed;inset:0;background:#1e1b1688;display:flex;align-items:flex-end;justify-content:center;z-index:50}
.ed-box{background:var(--card);border-radius:20px 20px 0 0;width:min(760px,100%);max-height:82vh;display:flex;flex-direction:column;overflow:hidden}
.ed-head{display:flex;align-items:center;gap:10px;padding:16px 20px;border-bottom:1px solid var(--line)}
.ed-head b{font-size:22px}
.ed-head select{border:1px solid var(--line);background:var(--bg);border-radius:8px;padding:4px 8px;direction:ltr;max-width:50%}
.ed-head .sp{margin-inline-start:auto}
.ed-body{overflow:auto;padding:6px 20px}
.cue{display:flex;gap:12px;padding:10px 0;border-bottom:1px dashed var(--line)}
.cue .t{font-size:11.5px;color:var(--muted);direction:ltr;white-space:nowrap;flex:none;padding-top:8px;font-variant-numeric:tabular-nums}
.cue textarea{flex:1;border:1px solid var(--line);background:var(--bg);border-radius:10px;padding:8px 10px;font-size:16px;
 min-height:44px;resize:vertical;direction:rtl}
.ed-foot{display:flex;gap:8px;padding:14px 20px;border-top:1px solid var(--line)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:640px){.opts{grid-template-columns:1fr}.hero h1{font-size:34px}.hero{margin-top:36px}
 .box{flex-wrap:wrap}#url{flex-basis:100%;order:-1}}
/* High-contrast: follows the OS "increase contrast" setting (no toggle, no JS). */
@media (prefers-contrast:more){
 :root{--muted:var(--text);--line:var(--text)}
 .box,.job,.btn,.rc,details.fine{border-width:2px}
 #go,.btn{outline:1px solid currentColor}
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


_THEMES = ("system", "light", "dark", "custom")
_DEFAULT_COLORS = ("#f6f1e7", "#9c6b2e")
_THEME_ICON = ('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/>'
               '<path d="M12 3.5a8.5 8.5 0 0 0 0 17z" fill="currentColor"/></svg>')


def _theme(mode: str | None, colors: str | None, T) -> tuple[str, str]:
    """(attributes for <html>, the theme menu) from the tarjim_theme / tarjim_colors cookies,
    so the page is drawn in its theme from the first paint (no inline script under the CSP)."""
    mode = mode if mode in _THEMES else "system"
    m = re.fullmatch(r"([0-9a-fA-F]{6})-([0-9a-fA-F]{6})", colors or "")
    bg, accent = (f"#{m[1]}", f"#{m[2]}") if m else _DEFAULT_COLORS
    attrs = f'data-mode="{mode}" data-theme="{mode}"'
    if mode == "custom":
        n = int(bg[1:], 16)
        lum = (0.299 * (n >> 16) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255)) / 255
        attrs = (f'data-mode="custom" data-theme="{"dark" if lum < 0.45 else "light"}" '
                 f'style="--bg:{bg};--accent:{accent}"')
    radios = "".join(f'<label><input type="radio" name="theme" value="{v}"{" checked" * (v == mode)}> '
                     f'{T("web.theme." + v)}</label>' for v in _THEMES)
    menu = (f'<details class="menu" id="thememenu"><summary class="link" title="{T("web.theme")}" '
            f'aria-label="{T("web.theme")}">{_THEME_ICON}</summary><div class="pop">{radios}'
            f'<div class="sub" id="tcustom"{"" if mode == "custom" else " hidden"}>'
            f'<label>{T("web.theme.bg")} <input id="tbg" type="color" value="{bg}"></label>'
            f'<label>{T("web.theme.accent")} <input id="tac" type="color" value="{accent}"></label></div>'
            '</div></details>')
    return attrs, menu


# each language named in itself, in the order the menu shows them
LANGUAGES = (("ar", "العربية"), ("en", "English"), ("zh-Hans", "中文（简体）"), ("es", "Español"),
             ("fr", "Français"), ("tr", "Türkçe"), ("de", "Deutsch"))
_LANG_ICON = ('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/>'
              '<path d="M3.5 12h17M12 3.5c2.5 2.6 3.6 5.4 3.6 8.5s-1.1 5.9-3.6 8.5c-2.5-2.6-3.6-5.4-3.6-8.5'
              's1.1-5.9 3.6-8.5z"/></svg>')


def render_index(token: str, ensure_arabic: bool = False, theme: str | None = None,
                 colors: str | None = None, lang: str | None = None) -> str:
    """The page in ``lang`` (the tarjim_lang cookie; Arabic by default). Labels come from the
    shared i18n catalogs (web.* keys); the JS gets its strings as a JSON block, not a script."""
    lang = lang if lang in dict(LANGUAGES) else "ar"
    tr = Translator(lang)

    def T(key: str) -> str:
        return html.escape(tr.t(key), quote=True)
    tok = html.escape(token, quote=True)
    checked = " checked" if ensure_arabic else ""
    theme_attrs, theme_menu = _theme(theme, colors, T)
    strings = {k: tr.t(k) for k in tr._load("en") if k.startswith(("web.", "state.", "action."))}
    js_strings = json.dumps(strings, ensure_ascii=False).replace("<", "\\u003c")
    langs = "".join(f'<label><input type="radio" name="lang" value="{c}"{" checked" * (c == lang)}> '
                    f'<span lang="{c}">{n}</span></label>' for c, n in LANGUAGES)
    lang_menu = (f'<details class="menu" id="langmenu"><summary class="link" title="{T("web.lang")}" '
                 f'aria-label="{T("web.lang")}">{_LANG_ICON}</summary><div class="pop">{langs}</div></details>')
    rtl = "rtl" if lang == "ar" else "ltr"
    other_name = "Tarjim" if lang == "ar" else "ترجِم"
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{rtl}" {theme_attrs}><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="tarjim-token" content="{tok}">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<title>Tarjim — ترجِم</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
  <nav><div class="mono">{_MARK}</div><span class="name serif">{T('app.title')} <span class="en">{other_name}</span></span>{theme_menu}<span class="sp"></span>
    {lang_menu}<button type="button" id="quit" class="link" title="{T('web.quit.title')}">{T('web.quit')}</button></nav>
  <section class="hero">
    <h1 class="serif">{T('web.hero')}</h1>
    <p>{T('web.hero.sub')}</p>
  </section>
  <div class="box">
    <select id="kind" title="{T('web.kind')}">
      <option value="single">{T('web.kind.single')}</option>
      <option value="playlist">{T('web.kind.playlist')}</option>
      <option value="batch">{T('web.kind.batch')}</option>
      <option value="course">{T('web.kind.course')}</option>
    </select>
    <input id="url" type="text" placeholder="{T('web.url.ph')}" dir="ltr" aria-label="{T('web.url')}">
    <button id="go">{T('action.download')}</button>
  </div>
  <div class="multi" id="multi" hidden>
    <textarea id="multitext" placeholder="https://…&#10;https://…"></textarea>
    <div class="row">
      <span id="plrow"><label>{T('web.limit')} <input id="limit" type="number" min="1" max="500"></label>
        <label><input id="reverse" type="checkbox"> {T('web.reverse')}</label></span>
      <label><input id="number" type="checkbox"> {T('web.number')}</label>
      <label>{T('web.start')} <input id="startnum" type="number" min="0" value="1"></label>
    </div>
  </div>
  <div class="hint"><span id="found"></span>
    <button type="button" id="probe" class="link" title="{T('web.probe.title')}">{T('web.probe')}</button></div>

  <div class="recipes" id="preset" role="radiogroup" aria-label="{T('web.preset')}">
    <label><input type="radio" name="preset" value="" checked><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg><b>{T('web.p.mine')}</b><span>{T('web.p.mine.sub')}</span></span></label>
    <label><input type="radio" name="preset" value="share"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"/></svg><b>{T('web.p.share')}</b><span>1080p</span></span></label>
    <label><input type="radio" name="preset" value="archive"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/></svg><b>{T('web.p.archive')}</b><span>{T('web.p.archive.sub')}</span></span></label>
    <label><input type="radio" name="preset" value="social"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h6M15 15h2"/></svg><b>{T('web.p.social')}</b><span>{T('web.p.social.sub')}</span></span></label>
    <label><input type="radio" name="preset" value="whatsapp"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18.5h2"/></svg><b>{T('web.p.whatsapp')}</b><span><bdi dir="ltr">≤64MB</bdi></span></span></label>
    <label><input type="radio" name="preset" value="study"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5.5c3-1.3 6-1.3 9 .5 3-1.8 6-1.8 9-.5V19c-3-1.3-6-1.3-9 .5-3-1.8-6-1.8-9-.5z"/><path d="M12 6v13.5"/></svg><b>{T('web.p.study')}</b><span>{T('web.p.study.sub')}</span></span></label>
    <label><input type="radio" name="preset" value="coursera"><span class="rc"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 16.5c0-1.7-.8-2.6-1.8-3.7A6 6 0 1 1 16.8 12.8c-1 1.1-1.8 2-1.8 3.7z"/><path d="M9.5 19.5h5M10.5 22h3"/></svg><b>{T('web.p.courses')}</b><span>{T('web.p.courses.sub')} <bdi dir="ltr">ar+en</bdi></span></span></label>
  </div>

  <p class="sentence" id="summary" aria-live="polite"></p>

  <details class="fine">
    <summary>{T('web.fine')}</summary>
    <div class="groups">
      <div class="grp"><h3>{T('web.g.subs')}</h3><div class="opts">
        <label class="opt full"><input id="ar" type="checkbox"{checked}> {T('web.o.ar')}</label>
        <label class="opt">{T('web.o.genl')} <input id="genl" type="text" maxlength="40" placeholder="fr,tr" dir="ltr" autocomplete="off"></label>
        <label class="opt"><input id="embed" type="checkbox"> {T('web.o.embed')}</label>
        <div class="subs full" id="subs" hidden>
          <h4>{T('web.o.subs.h')}</h4>
          <div class="rows" id="subrows"></div>
        </div>
        <label class="opt"><input id="clean" type="checkbox"> {T('web.o.clean')}</label>
        <label class="opt"><input id="arnorm" type="checkbox"> {T('web.o.arnorm')}</label>
        <label class="opt">{T('web.o.offset')} <input id="offset" type="number" step="0.1" placeholder="0"></label>
      </div></div>
      <div class="grp"><h3>{T('web.g.burn')}</h3><div class="opts">
        <label class="opt full">{T('web.o.burn')}
          <select id="burnsel">
            <option value="">{T('web.none')}</option>
            <option value="ar">{T('web.l.ar')}</option>
            <option value="en">{T('web.l.en')}</option>
            <option value="ar+en">{T('web.l.both')}</option>
          </select></label>
        <div class="full opts" id="burnstyle" hidden>
          <label class="opt">{T('web.o.font')}
            <select id="font"><option value="">{T('web.o.font.default')}</option><option value="*">{T('web.o.font.other')}</option></select></label>
          <label class="opt" id="fontotherrow" hidden>{T('web.o.font.name')} <input id="fontother" type="text" maxlength="64" placeholder="Amiri" autocomplete="off"></label>
          <label class="opt">{T('web.o.size')} <input id="size" type="number" min="12" max="72" placeholder="28"></label>
          <label class="opt">{T('web.o.color')} <input id="color" type="color" value="#ffffff"></label>
          <label class="opt">{T('web.o.topsize')} <input id="topsize" type="number" min="8" max="200" placeholder="22"></label>
          <label class="opt">{T('web.o.outline')} <input id="outline" type="number" min="0" max="6" step="0.2" placeholder="1.6"></label>
          <label class="opt">{T('web.o.ocolor')} <input id="ocolor" type="color" value="#000000"></label>
          <label class="opt">{T('web.o.shadow')} <input id="shadow" type="number" min="0" max="10" step="0.5" placeholder="0"></label>
          <label class="opt">{T('web.o.margin')} <input id="margin" type="number" min="0" max="120" placeholder="24"></label>
          <div class="preview full"><b id="pv">نموذج ترجمة عربية · 123</b><img id="card" alt="" hidden></div>
          <span class="opt full"><button type="button" id="cardbtn" class="btn">{T('web.o.card')}</button></span>
        </div>
      </div></div>
      <div class="grp"><h3>{T('web.g.out')}</h3><div class="opts">
        <label class="opt">{T('web.o.quality')}
          <select id="quality">
            <option value="">{T('web.o.best')}</option>
            <option value="2160">2160p (4K)</option>
            <option value="1440">1440p</option>
            <option value="1080">1080p</option>
            <option value="720">720p</option>
            <option value="480">480p</option>
            <option value="audio">{T('web.o.audio')}</option>
          </select></label>
        <label class="opt">{T('web.o.clip')} <input id="clip" type="text" maxlength="40" placeholder="0:30-1:45" dir="ltr"></label>
        <label class="opt">{T('web.o.fname')} <input id="fname" type="text" maxlength="200" placeholder="%(title)s" autocomplete="off"></label>
        <label class="opt">SponsorBlock
          <select id="sponsor">
            <option value="">{T('web.off')}</option>
            <option value="mark">{T('web.o.sb.mark')}</option>
            <option value="remove">{T('web.o.sb.remove')}</option>
          </select></label>
        <label class="opt"><input id="thumb" type="checkbox"> {T('web.o.thumb')}</label>
        <label class="opt"><input id="redownload" type="checkbox"> {T('web.o.redownload')}</label>
      </div></div>
      <details class="grp more"><summary><h3>{T('web.g.adv')}</h3></summary><div class="opts">
        <label class="opt">{T('web.o.maxsize')} <input id="maxsize" type="number" min="1" placeholder="64"></label>
        <label class="opt">{T('web.o.crf')} <input id="crf" type="number" min="0" max="51" placeholder="18"></label>
        <label class="opt"><input id="hw" type="checkbox"> {T('web.o.hw')}</label>
        <label class="opt">{T('web.o.dual')} <input id="dual" type="text" maxlength="40" placeholder="ar+en,ar+fr" dir="ltr" autocomplete="off"></label>
      </div></details>
    </div>
  </details>

  <div class="sec"><h2 class="serif">{T('web.jobs')}</h2><span class="sp"></span>
    <button type="button" id="clearfin" class="link" hidden>{T('web.clearfin')}</button></div>
  <div id="jobs"><div class="empty">{T('web.empty')}</div></div>
</div>
<div class="editor" id="editor" hidden>
  <div class="ed-box">
    <div class="ed-head"><b class="serif">{T('web.ed.title')}</b>
      <select id="edsel"></select>
      <button class="btn sp" id="edclose">{T('web.close')}</button></div>
    <div class="ed-body" id="edbody"></div>
    <div class="ed-foot">
      <button class="btn dark" id="edsave">{T('web.save')}</button>
      <button class="btn" id="edburn">{T('web.saveburn')}</button>
    </div>
  </div>
</div>
<script type="application/json" id="i18n">{js_strings}</script>
<script src="/app.js"></script></body></html>"""


APP_JS = r"""
'use strict';
const TOKEN = document.querySelector('meta[name=tarjim-token]').content;
const H = {'X-Tarjim-Token': TOKEN, 'Content-Type': 'application/json'};
const $ = (id) => document.getElementById(id);
// strings in the page's language, rendered by the server into a JSON block (no inline script)
const L = JSON.parse($('i18n').textContent);
const T = (k, p) => (L[k] || k).replace(/\{(\w+)\}/g, (_, n) => (p && p[n] != null) ? p[n] : '');
// the same for HTML: the template is escaped, the parameters are already HTML
const TH = (k, p) => esc(L[k] || k).replace(/\{(\w+)\}/g, (_, n) => (p && p[n] != null) ? p[n] : '');
const ACTIVE = ['downloading','probing','ready','paused','queued','postprocessing'];
const STAGES = ['web.st.probe','web.st.download','web.st.process','web.st.ready'].map(k=> T(k));
const STAGE = {queued:0, probing:0, ready:1, downloading:1, postprocessing:2, completed:3};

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
  if(!jobs.length){ box.innerHTML='<div class="empty">'+TH('web.empty')+'</div>'; return; }
  const TERMINAL = ['completed','failed','canceled'];
  $('clearfin').hidden = !jobs.some(j=> TERMINAL.includes(j.state));
  box.innerHTML = jobs.map(j=>{
    const terminal = TERMINAL.includes(j.state);
    const paused = !!j.paused, waiting = !!j.waiting;
    const active = ACTIVE.includes(j.state) && !terminal && !paused && !waiting;
    const done = j.state==='completed';
    const failed = j.state==='failed' || j.state==='canceled';
    const pct = done ? 100 : Math.round(j.progress||0);
    let st = L['state.'+j.state] ? TH('state.'+j.state) : esc(j.state);
    if(paused) st = TH('web.paused_at', {pct: '<bdi dir="ltr">'+pct+'%</bdi>'});
    else if(waiting) st = TH('web.queued_n', {n: esc(j.pos)});
    const ring = done ? ['ok','✓'] : failed ? ['bad','!'] : paused ? ['wait','⏸']
      : waiting ? ['wait','#'+esc(j.pos)] : ['', pct+'%'];
    // the stages the job's own state tells apart (no per-step data from the server)
    const at = j.burning ? 2 : STAGE[j.state];
    const steps = (active || j.burning) && at != null
      ? `<div class="steps">${STAGES.map((s,i)=>`<span class="${i<at?'d':i===at?'c':''}">${s}</span>`).join('')}</div>` : '';
    const files = (done && (j.files||[]).length)
      ? j.files.map(f=>`<span class="file">${esc(base(f))}</span>`).join('') : '';
    const info = j.burning ? esc(j.burn_info||T('web.burning'))
      : active ? `<span class="m">${meta(j)}</span> ${st}` : files ? '' : st;
    const title = j.title || (done && (j.files||[]).length ? base(j.files[0]) : j.url);
    // token in the query: an <img> can't send the header (as with the live-updates stream)
    const thumb = j.thumb
      ? `<img class="thumb" alt="" src="/api/jobs/${encodeURIComponent(j.id)}/thumb?token=${encodeURIComponent(TOKEN)}">` : '';
    return `<article class="job">
      <div class="jt">${thumb}
        <div class="ttl"><b dir="auto">${esc(title)}</b>${title!==j.url?`<span class="u">${esc(j.url)}</span>`:''}</div>
        <div class="ring ${ring[0]}" style="--p:${pct}">${ring[1]}</div></div>
      ${steps}
      ${j.error==='already-downloaded'?`<div class="note">${TH('web.skipped')}</div>`
        : j.error?`<div class="err">${esc(j.error)}</div>`:''}
      <div class="jm">${files}<span>${info}</span><span class="sp"></span>
        ${j.burning?`<button class="btn" data-burnx="${esc(j.id)}">${TH('web.stopburn')}</button>`
          : done && (j.files||[]).length?`<button class="btn dark" data-ed="${esc(j.id)}" data-reburn="${j.reburn===false?'':'1'}">✎ ${TH('web.edsubs')}</button>`:''}
        ${waiting?`<button class="btn" data-up="${esc(j.id)}" title="${TH('web.earlier')}">▲</button><button class="btn" data-down="${esc(j.id)}" title="${TH('web.later')}">▼</button>`:''}
        ${paused?`<button class="btn dark" data-resume="${esc(j.id)}">▶ ${TH('action.resume')}</button>`:''}
        ${(active||waiting)?`<button class="btn" data-pause="${esc(j.id)}">⏸ ${TH('action.pause')}</button>`:''}
        ${failed?`<button class="btn dark" data-retry="${esc(j.id)}">↻ ${TH('web.retry')}</button>`:''}
        ${terminal?`<button class="btn" data-rm="${esc(j.id)}">${TH('action.remove')}</button>`:''}
        ${(active||waiting||paused)?`<button class="btn" data-id="${esc(j.id)}">${TH('action.cancel')}</button>`:''}</div>
    </article>`;
  }).join('');
  box.querySelectorAll('[data-id]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.id+'/cancel'));
  box.querySelectorAll('[data-burnx]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.burnx+'/burn/cancel').then(tick));
  box.querySelectorAll('[data-ed]').forEach(b=> b.onclick=()=> openEditor(b.dataset.ed, !!b.dataset.reburn));
  box.querySelectorAll('[data-retry]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.retry+'/retry').then(tick));
  box.querySelectorAll('[data-rm]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.rm+'/remove').then(tick));
  box.querySelectorAll('[data-pause]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.pause+'/pause').then(tick));
  box.querySelectorAll('[data-resume]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.resume+'/resume').then(tick));
  box.querySelectorAll('[data-up]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.up+'/move',{dir:'up'}).then(tick));
  box.querySelectorAll('[data-down]').forEach(b=> b.onclick=()=> jpost('/api/jobs/'+b.dataset.down+'/move',{dir:'down'}).then(tick));
}
$('clearfin').onclick = ()=> jpost('/api/jobs/clear').then(tick);

async function tick(){ try{ const d = await jget('/api/jobs'); render(d.jobs||[]); }catch(e){} }

function collectOpts(url){
  const o = {url};
  o.ensure_arabic = $('ar').checked;
  if ($('genl').value.trim()) o.gen_langs = $('genl').value.trim();
  const bs = $('burnsel').value;          // '' none · 'ar'/'en' one · 'ar+en' both
  if(bs === 'ar+en') o.dual_burn = true;
  else if(bs && !bs.startsWith('t:')){ o.burn = true; o.burn_lang = bs; }
  if($('embed').checked) o.embed_subs = true;
  if($('thumb').checked) o.thumbnail = true;
  if($('arnorm').checked) o.ar_normalize = true;
  const q = $('quality').value;          // a height, or 'audio' (audio only)
  if(q === 'audio') o.audio = true;
  else if(q) o.max_height = parseInt(q, 10);
  const tracks = [...document.querySelectorAll('#subrows select')].filter(s=>s.value)
    .map(s=>({lang:s.dataset.lang, auto:s.dataset.auto==='1', place:s.value}));
  if(bs.startsWith('t:')){                // another language the video offers -> burn that track
    const [, lang, auto] = bs.split(':');
    tracks.push({lang, auto: auto === '1', place: 'burn'});
  }
  if(tracks.length) o.tracks = tracks;
  if($('color').value.toLowerCase() !== '#ffffff') o.sub_color = $('color').value;
  if($('size').value) o.sub_size = parseInt($('size').value, 10);
  if($('outline').value) o.sub_outline = parseFloat($('outline').value);
  if($('margin').value) o.sub_margin = parseInt($('margin').value, 10);
  const v = (id)=> $(id).value.trim();
  const pre = $('preset').querySelector('input:checked');
  if(pre && pre.value) o.preset = pre.value;
  if($('clean').checked) o.clean_subs = true;
  if($('hw').checked) o.hw = true;
  if($('redownload').checked) o.redownload = true;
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
  const font = $('font').value === '*' ? $('fontother').value.trim() : $('font').value;
  if(font) o.sub_font = font;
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
    if(d && d.png){ $('card').src = d.png; showCard(true); }
  }catch(e){}
  finally{ b.disabled = false; }
};
// fonts grouped: installed Arabic, installed Latin (for the English line), then popular free
// Arabic fonts that are not installed (listed so the user knows what to get; not selectable)
jget('/api/fonts').then(d=>{
  const sel = $('font'), other = sel.querySelector('option[value="*"]');
  const have = new Set([...(d && d.fonts) || [], ...(d && d.latin) || []]);
  const group = (label, names, disabled)=>{
    if(!names.length) return;
    const g = document.createElement('optgroup'); g.label = label;
    for(const f of names){
      const o = document.createElement('option'); o.value = f; o.textContent = f;
      o.style.fontFamily = `"${f}"`; o.disabled = !!disabled; g.appendChild(o);
    }
    sel.insertBefore(g, other);
  };
  group(T('web.f.ar'), (d && d.fonts) || []);
  group(T('web.f.latin'), (d && d.latin) || []);
  group(T('web.f.popular'),
        ((d && d.popular) || []).filter(f=> !have.has(f)), true);
}).catch(()=>{});
$('font').addEventListener('change', ()=>{ $('fontotherrow').hidden = $('font').value !== '*'; });

function updatePreview(){
  const pv = $('pv');
  const o = parseFloat($('outline').value) || 1.6;
  const font = $('font').value === '*' ? $('fontother').value.trim() : $('font').value;
  pv.style.fontFamily = font ? `"${font.replace(/"/g, '')}", "Geeza Pro", sans-serif` : '';
  pv.style.color = $('color').value || '#fff';
  pv.style.fontSize = ($('size').value || 28) + 'px';
  pv.style.paddingBottom = ($('margin').value || 24) + 'px';
  const sh = `0 0 ${o}px #000, 0 0 ${o}px #000, 1px 1px .8px #000`;
  pv.style.textShadow = sh;
  pv.textContent = 'نموذج ترجمة عربية · 123';
}
['font','fontother','color','size','outline','margin'].forEach(id=>{
  $(id).addEventListener('input', updatePreview);
});
updatePreview();
// one preview: the live CSS sketch, or the real burn after "Real burn preview" until a style changes
function showCard(on){
  $('card').hidden = !on; $('pv').hidden = on;
  $('card').closest('.preview').classList.toggle('real', on);
}
$('burnstyle').addEventListener('input', ()=> showCard(false));
// style controls only matter when something is burned (the burn menu or a burning preset)
const BURNING_PRESETS = ['social', 'whatsapp', 'study', 'coursera'];
function syncBurn(){
  const pre = $('preset').querySelector('input:checked');
  $('burnstyle').hidden = !($('burnsel').value || (pre && BURNING_PRESETS.includes(pre.value)));
}
$('burnsel').addEventListener('change', syncBurn);
$('preset').addEventListener('change', syncBurn);
syncBurn();

// one plain sentence of what Download will do, from the options as they stand
function summary(){
  const b = (s)=> '<b>' + esc(s) + '</b>';
  const pre = $('preset').querySelector('input:checked');
  const q = $('quality').value, bs = $('burnsel').value, gen = $('genl').value.trim(), clip = $('clip').value.trim();
  const burnName = bs ? $('burnsel').selectedOptions[0].textContent : '';
  const parts = [];
  if(pre && pre.value) parts.push(TH('web.sum.preset', {name: b(pre.nextElementSibling.querySelector('b').textContent)}));
  parts.push(q === 'audio' ? TH('web.sum.audio', {x: b(T('web.sum.audioword'))})
    : TH('web.sum.video', {q: b(q ? q + 'p' : T('web.sum.best'))}));
  if(clip) parts.push(TH('web.sum.clip', {clip: b(clip)}));
  if($('ar').checked) parts.push(TH('web.sum.ar', {ar: b(T('web.sum.arabic'))}));
  if(gen) parts.push(TH('web.sum.gen', {langs: b(gen)}));
  if(bs) parts.push(TH('web.sum.burn', {name: b(burnName)}));
  if($('embed').checked) parts.push(TH('web.sum.embed'));
  const text = parts.join(esc(T('web.sum.sep'))) + esc(T('web.sum.end'));
  $('summary').innerHTML = text.charAt(0).toUpperCase() + text.slice(1);   // first part may start lower-case
}
document.addEventListener('change', summary);
document.addEventListener('input', summary);
summary();

$('go').onclick = async ()=>{
  const k = $('kind').value, url = $('url').value.trim();
  if((k === 'single' || k === 'playlist') ? !url : !$('multitext').value.trim()) return;
  const b = $('go'), was = b.textContent; b.disabled = true;
  try{
    const d = await jpost('/api/jobs', collectOpts(url));
    if(k !== 'single'){
      b.textContent = d && d.queued != null
        ? `${d.queued} ✓` + (d.errors && d.errors.length ? ` · ${d.errors.length} ✗` : '')
        : T('web.failed');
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
  if(!confirm(T('web.quit.confirm'))) return;
  try{ es.close(); }catch(e){}            // stop live updates reconnecting
  try{ await jpost('/api/quit'); }catch(e){}
  document.body.replaceChildren();
  const m = document.createElement('p');
  m.style.cssText = 'text-align:center;margin-top:30vh;color:#8b96aa';
  m.textContent = T('web.quit.done');
  document.body.appendChild(m);
};

// probe the pasted URL for the qualities it actually offers, then fill the picker
$('probe').onclick = async ()=>{
  const url = $('url').value.trim(); if(!url) return;
  const b = $('probe'), was = b.textContent; b.disabled = true; b.textContent = T('web.probing');
  try{
    const d = await jget('/api/formats?url=' + encodeURIComponent(url));
    const hs = (d && d.heights) || [];
    const q = $('quality'), audio = q.querySelector('option[value=audio]');
    q.querySelectorAll('option:not([value=""]):not([value=audio])').forEach(o=> o.remove());
    for(const h of hs){
      const o = document.createElement('option');
      o.value = h; o.textContent = h + 'p' + (h>=2160?' (4K)':'');
      q.insertBefore(o, audio);
    }
    renderSubs((d && d.subtitles) || []);
    burnChoices((d && d.subtitles) || []);
    $('found').textContent = (d && d.title ? T('web.probe.found', {title: d.title}) : '')
      + T('web.probe.counts', {q: hs.length, s: ((d && d.subtitles) || []).length});
    summary();
    b.textContent = hs.length ? T('web.probe.n', {n: hs.length}) : T('web.probe.none');
  }catch(e){ b.textContent = T('web.failed'); }
  finally{ b.disabled = false; setTimeout(()=>{ b.textContent = was; }, 2500); }
};
// subtitle tracks the video offers (names come from the site -> textContent only)
const KIND = {up: T('web.k.up'), auto: T('web.k.auto'), tr: T('web.k.tr')};
// burning is chosen in one place only: the burn menu (which lists these tracks too)
const PLACES = [['', T('web.pl.skip')], ['soft', T('web.pl.soft')], ['file', T('web.pl.file')],
                ['both', T('web.pl.both')]];
function burnChoices(tracks){
  const sel = $('burnsel');
  sel.querySelectorAll('option.dyn').forEach(o=> o.remove());
  for(const t of tracks){
    if(t.lang === 'ar' || t.lang === 'en') continue;       // already in the menu
    const o = document.createElement('option'); o.className = 'dyn';
    o.value = 't:' + t.lang + ':' + (t.auto ? '1' : '0');
    o.textContent = t.name + ' (' + t.lang + ')';
    sel.appendChild(o);
  }
}
function renderSubs(tracks){
  const box = $('subs'), rows = $('subrows'); rows.replaceChildren();
  box.hidden = false;
  if(!tracks.length){
    const e = document.createElement('div'); e.className = 'k';
    e.textContent = T('web.subs.none');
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

async function openEditor(id, canBurn){
  const d = await jget('/api/jobs/'+id+'/subs');
  const subs = d.subs||[];
  if(!subs.length){ alert(T('web.ed.none')); return; }
  edJob = id;
  $('edburn').hidden = !canBurn;   // a video that already has them burned in can't take them again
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
    || '<div class="empty">'+TH('web.ed.empty')+'</div>';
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

// theme menu: applies at once and is kept in cookies, so the server draws the next load in it
const ROOT = document.documentElement;
function applyTheme(){
  const mode = (document.querySelector('input[name=theme]:checked') || {}).value || 'system';
  const bg = $('tbg').value, ac = $('tac').value;
  ROOT.dataset.mode = mode; ROOT.dataset.theme = mode;
  ROOT.style.removeProperty('--bg'); ROOT.style.removeProperty('--accent');
  if(mode === 'custom'){
    const n = parseInt(bg.slice(1), 16);
    const lum = (0.299*(n>>16) + 0.587*(n>>8&255) + 0.114*(n&255)) / 255;
    ROOT.dataset.theme = lum < 0.45 ? 'dark' : 'light';
    ROOT.style.setProperty('--bg', bg); ROOT.style.setProperty('--accent', ac);
  }
  $('tcustom').hidden = mode !== 'custom';
  const keep = '; path=/; max-age=31536000; SameSite=Strict';
  document.cookie = 'tarjim_theme=' + mode + keep;
  document.cookie = 'tarjim_colors=' + bg.slice(1) + '-' + ac.slice(1) + keep;
}
$('thememenu').addEventListener('change', applyTheme);
$('thememenu').addEventListener('input', e=>{ if(e.target.type === 'color') applyTheme(); });
// header menus close on a click elsewhere or Escape
document.addEventListener('click', e=>{
  document.querySelectorAll('details.menu[open]').forEach(m=>{ if(!m.contains(e.target)) m.open = false; });
});
document.addEventListener('keydown', e=>{
  if(e.key === 'Escape') document.querySelectorAll('details.menu[open]').forEach(m=> m.open = false);
});

// language menu: kept in a cookie; the server renders the page in it, so reload
$('langmenu').addEventListener('change', e=>{
  document.cookie = 'tarjim_lang=' + e.target.value + '; path=/; max-age=31536000; SameSite=Strict';
  location.reload();
});
"""
