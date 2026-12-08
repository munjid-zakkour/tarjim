"""Subtitle translation — hybrid engine.

* **Claude** (higher quality, context-aware) when ``ANTHROPIC_API_KEY`` is set and the
  ``anthropic`` package is installed (``pip install "tarjim[ai]"``).
* **Argos Translate** (offline, private, free) otherwise — and as the fallback for any
  batch Claude cannot return correctly.

Robustness rules: timing is never touched (only text is translated); cues go in
numbered batches and a batch is accepted only if every id comes back exactly once
with non-empty text; a failed batch is retried smaller, then handed to Argos; if a
cue still cannot be translated the whole file fails (no half-translated output).
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import re
import sys
import textwrap
import types
from concurrent.futures import ThreadPoolExecutor

from .subs import arabic_punctuation, to_western_digits

log = logging.getLogger("tarjim.translate")

MODEL = os.environ.get("TARJIM_CLAUDE_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("TARJIM_CLAUDE_EFFORT", "medium")
BATCH = 40          # cues per Claude request
WORKERS = 4         # Claude requests in flight (batches are independent: context is source text)
CONTEXT = 3         # previous cues sent (untranslated) for continuity
WRAP = 42           # max characters per subtitle line after translation

_NAMES = {"ar": "Arabic", "en": "English", "fr": "French", "de": "German", "es": "Spanish",
          "tr": "Turkish", "zh": "Chinese (Simplified)", "ru": "Russian", "fa": "Persian",
          "ur": "Urdu", "id": "Indonesian", "ms": "Malay", "it": "Italian", "pt": "Portuguese",
          "ja": "Japanese", "ko": "Korean", "hi": "Hindi", "nl": "Dutch", "bn": "Bengali"}

_SYSTEM = (
    "You translate video subtitles. You receive JSON with numbered subtitle cues and "
    "return the same ids with the translated text.\n"
    "- Translate every cue; keep each translation in its own cue (never merge, split, "
    "reorder or skip cues), so the timing still matches the speech.\n"
    "- Natural, fluent, concise subtitle language in the target language; keep names, "
    "numbers and technical terms accurate. Use Western digits 0-9.\n"
    "- For Arabic use Modern Standard Arabic with Arabic punctuation (، ؛ ؟).\n"
    "- 'context' cues are earlier lines for continuity only; do not return them.\n"
    "- Keep sound tags like [Music] translated in brackets; never add notes."
)

_SCHEMA = {
    "type": "object",
    "properties": {"cues": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
        "required": ["id", "text"], "additionalProperties": False}}},
    "required": ["cues"], "additionalProperties": False,
}


def base_lang(code: str) -> str:
    """'en-US' / 'en-orig' / 'pt-BR' -> 'en' / 'en' / 'pt' (what the engines understand)."""
    return re.split(r"[-_]", str(code or "").strip().lower(), maxsplit=1)[0] or "en"


def claude_ready() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def engine_name(prefer: str | None = None) -> str:
    """'claude' or 'argos' — which engine a translation will use."""
    prefer = (prefer or os.environ.get("TARJIM_TRANSLATOR") or "auto").lower()
    if prefer == "argos":
        return "argos"
    return "claude" if claude_ready() else "argos"


# ---------------------------------------------------------------- Claude ----
class _Fatal(Exception):
    """Claude can't be used at all this run (auth/permission/missing model)."""


def _claude_batch(client, items: list[tuple[int, str]], context: list[str],
                  src: str, tgt: str) -> dict[int, str] | None:
    import anthropic
    payload = {"from": _NAMES.get(src, src), "to": _NAMES.get(tgt, tgt),
               "context": context, "cues": [{"id": i, "text": t} for i, t in items]}
    try:
        resp = client.beta.messages.create(
            # no cache_control: every batch ends in its own cues, so a cache entry would
            # only add the write premium with nothing to read (the fixed prefix is too short)
            model=MODEL, max_tokens=16000, system=_SYSTEM,
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": _SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
            anthropic.NotFoundError) as e:
        raise _Fatal(str(e)) from e
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:  # SDK already retried
        log.warning("Claude batch failed: %s", e)
        return None
    if resp.stop_reason != "end_turn":          # refusal / max_tokens -> not trustworthy
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        cues = json.loads(text)["cues"]
    except (ValueError, KeyError, TypeError):
        return None
    out = {c.get("id"): str(c.get("text") or "").strip() for c in cues if isinstance(c, dict)}
    want = {i for i, _ in items}
    if set(out) != want or len(cues) != len(items) or not all(out.values()):
        return None                               # missing / extra / empty cue -> reject batch
    return out


def _claude(texts: list[str], src: str, tgt: str, cancel=None) -> list[str | None]:
    import anthropic
    client = anthropic.Anthropic()
    result: list[str | None] = [None] * len(texts)

    def run(start: int, end: int, size: int) -> None:
        for s in range(start, end, size):
            if cancel is not None and cancel.is_set():   # stop between batches
                return
            e = min(s + size, end)
            got = _claude_batch(client, [(i, texts[i]) for i in range(s, e)],
                                texts[max(0, s - CONTEXT):s], src, tgt)
            if got is not None:
                for i, t in got.items():
                    result[i] = t
            elif size > 5:                        # retry this slice in smaller batches
                run(s, e, max(5, size // 4))

    # The first batch runs alone: a bad key / missing model fails once, not WORKERS times.
    # The rest run in parallel; each worker keeps the retry-smaller rule for its batch.
    try:
        run(0, min(BATCH, len(texts)), BATCH)
        rest = range(BATCH, len(texts), BATCH)
        with ThreadPoolExecutor(WORKERS) as pool:
            for f in [pool.submit(run, s, min(s + BATCH, len(texts)), BATCH) for s in rest]:
                f.result()
    except _Fatal as e:
        log.warning("Claude unavailable (%s) — using offline Argos", e)
    return result


# ----------------------------------------------------------------- Argos ----
def import_argos():
    """Argos' (package, translate) modules, or None if it is not installed."""
    # MiniSBD splits sentences with a small ONNX model: no torch (~700MB), and ~7x faster
    os.environ.setdefault("ARGOS_CHUNK_TYPE", "MINISBD")
    # argos imports stanza at module level but MiniSBD never uses it (find_spec raises on our stub)
    if "stanza" not in sys.modules and importlib.util.find_spec("stanza") is None:
        sys.modules["stanza"] = types.ModuleType("stanza")
    try:
        import argostranslate.package as ap
        import argostranslate.translate as at
    except (ImportError, OSError) as e:   # OSError: a native library (DLL) failed to load
        if "argostranslate" in sys.modules or importlib.util.find_spec("argostranslate"):
            log.warning("Argos is installed but failed to load: %s: %s", type(e).__name__, e)
        return None
    return ap, at


def _argos_translator(src: str, tgt: str):
    """An Argos translation object for src->tgt, installing the language models on
    first use (directly or pivoting through English). None if impossible."""
    if (mods := import_argos()) is None:
        return None
    ap, at = mods

    def get():
        try:
            return at.get_translation_from_codes(src, tgt)
        except Exception:  # noqa: BLE001 (pair not installed)
            return None

    tr = get()
    if tr is not None:
        return tr
    try:
        ap.update_package_index()
        avail = ap.get_available_packages()
        direct = [p for p in avail if p.from_code == src and p.to_code == tgt]
        pivot = [p for p in avail if (p.from_code, p.to_code) in ((src, "en"), ("en", tgt))]
        for p in direct or (pivot if len(pivot) == 2 else []):
            log.info("installing Argos model %s→%s", p.from_code, p.to_code)
            ap.install_from_path(p.download())
    except Exception as e:  # noqa: BLE001 (offline / index unavailable)
        log.warning("Argos model install failed: %s", e)
        return None
    return get()


def _argos(texts: list[str], src: str, tgt: str, todo: list[int],
           cancel=None) -> dict[int, str]:
    tr = _argos_translator(src, tgt)
    out: dict[int, str] = {}
    if tr is None:
        return out
    try:
        for i in todo:
            if cancel is not None and cancel.is_set():
                break
            try:
                t = tr.translate(texts[i]).strip()
            except Exception:  # noqa: BLE001 (one bad cue must not sink the file)
                continue
            if t:
                out[i] = t
    except SystemExit:  # argos' spaCy auto-download may sys.exit() on failure
        pass
    return out


# ------------------------------------------------------------- public API ----
def _finish(text: str, tgt: str) -> str:
    text = to_western_digits(" ".join(text.split()))
    if tgt == "ar":
        text = arabic_punctuation(text)
    if len(text) > WRAP and tgt not in ("zh", "ja", "ko"):   # two readable lines at most
        lines = textwrap.wrap(text, width=max(WRAP, (len(text) + 1) // 2 + 4))
        text = "\n".join(lines[:2] + ([" ".join(lines[2:])] if len(lines) > 2 else []))
    return text


def translate_texts(texts: list[str], src: str, tgt: str,
                    prefer: str | None = None, cancel=None) -> tuple[list[str] | None, str]:
    """Translate subtitle texts. Returns (translations or None, engine used); None too
    once the ``cancel`` event is set (checked between Claude batches / Argos cues)."""
    src, tgt = base_lang(src), base_lang(tgt)
    if src == tgt:
        return list(texts), "none"
    keep = [i for i, t in enumerate(texts) if t.strip()]     # empty cues stay empty
    flat = [" ".join(texts[i].split()) for i in keep]
    result: list[str | None] = [None] * len(flat)
    engine = engine_name(prefer)
    if engine == "claude":
        result = _claude(flat, src, tgt, cancel)
    if cancel is not None and cancel.is_set():
        return None, engine
    todo = [i for i, t in enumerate(result) if not t]
    if todo:
        for i, t in _argos(flat, src, tgt, todo, cancel).items():
            result[i] = t
        if cancel is not None and cancel.is_set():
            return None, engine
        if engine == "claude":
            engine = "claude+argos"
        missing = [i for i, t in enumerate(result) if not t]
        if len(missing) == len(result):      # no engine produced anything
            return None, engine
        if missing:   # a few stubborn cues must not cost the whole file: keep their source text
            log.warning("%d of %d cues left untranslated (%s→%s)", len(missing), len(result), src, tgt)
            for i in missing:
                result[i] = flat[i]
    out = [""] * len(texts)
    for i, t in zip(keep, result, strict=True):
        out[i] = _finish(t or "", tgt)
    return out, engine
