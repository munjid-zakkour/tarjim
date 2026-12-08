"""Subtitle steps after a download: generate missing tracks (translate / Whisper),
prepare them (clean, shift, clip, normalize), mux them into the video and burn them.
The Orchestrator runs the job; this module does everything about its subtitles."""
from __future__ import annotations

import glob
import re
from pathlib import Path

from ..security import guard_url
from .lang import guess_lang, is_lang, lang_tag, split_langs, sub_lang_of

_VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".ts"}


def find_video(files: list[str]) -> Path | None:
    return next((Path(f) for f in files if Path(f).suffix.lower() in _VIDEO_EXT
                 and Path(f).exists()), None)


def _sidecars(video: Path) -> dict[str, Path]:
    """The video's .srt sidecars by language (first file per language wins)."""
    by_lang: dict[str, Path] = {}
    for s in sorted(video.parent.glob(glob.escape(video.stem) + ".*.srt")):
        if "+" in s.name[len(video.stem):]:  # a merged bilingual track we made (--dual)
            continue
        by_lang.setdefault(sub_lang_of(s), s)
    return by_lang


_MAX_SUB_BYTES = 20 * 1024 * 1024

def western_sidecars(files: list[str]) -> None:
    """Subtitles always use Western digits 0-9 (any ٠-٩ is converted in place)."""
    from .subs import western_digits_file
    video = find_video(files)
    for s in ([*_sidecars(video).values()] if video else []) + [f for f in files if f.endswith(".srt")]:
        western_digits_file(s)

def clip_sidecars(files: list[str], spec, since: float) -> None:
    """A clipped download (--download-sections) still gets full-length subtitles: fit the
    ones this download wrote to the clip. Older files were fitted on an earlier run."""
    from .subs import clip_file
    video = find_video(files)
    for s in video.parent.glob(glob.escape(video.stem) + ".*.srt") if video else []:
        if s.stat().st_mtime >= since - 1:
            clip_file(s, spec)


# Post-processing labels shown in place of the download speed (CLI line, web job card).
TRANSCRIBING = "تفريغ الكلام · Transcribing"
TRANSLATING = "ترجمة · Translating → {}"
BURNING = "حرق الترجمة · Burning"

# Options that change subtitle content/tracks after download: with --embed-subs
# Tarjim then muxes the processed tracks itself instead of letting yt-dlp embed raw ones.
_SUB_PROCESSING = ("burn", "clean_subs", "sub_offset", "ar_normalize", "translate",
                   "sub_file", "dual", "whisper", "auto_burn", "ensure_arabic",
                   "gen_langs")


def needs_self_mux(opts: dict) -> bool:
    return bool(opts.get("embed_subs")) and (bool(opts.get("soft_langs"))
                                              or any(opts.get(k) for k in _SUB_PROCESSING))


def drop_sidecars(files: list[str], keep) -> list[str]:
    """Per-track placement: delete the .srt sidecars of languages that should NOT stay
    as separate files (they were muxed/burned already). Returns the remaining files."""
    keep = set(split_langs(keep))
    video = find_video(files)
    gone = set()
    if video:
        for p in video.parent.glob(glob.escape(video.stem) + ".*.srt"):
            lang = lang_tag(p) or ""
            if lang.lower() not in keep and sub_lang_of(p) not in keep:
                p.unlink(missing_ok=True)
                gone.add(str(p))
    return [f for f in files if f not in gone]


def parse_pairs(spec) -> list[tuple[str, str]]:
    """'ar+en,ar+fr' -> [('ar','en'), ('ar','fr')]; True -> [('ar','en')]."""
    if not spec:
        return []
    if spec is True:
        return [("ar", "en")]
    out = []
    for part in str(spec).split(","):
        a, sep, b = part.strip().lower().partition("+")
        if sep and a and b:
            out.append((a, b))
    return out


def load_sub_file(spec: str, dest_dir: str) -> tuple[str, Path] | None:
    """Fetch/convert an external subtitle given as ``[LANG=]PATH_OR_URL``.

    Local files and http(s) URLs are supported; vtt/ass/ssa are converted to
    srt via ffmpeg. Without ``LANG=`` the language is guessed from the text (a foreign
    file must not pass for the Arabic track). Returns (lang, srt_path) or None. The URL is validated by
    ``guard_url`` (scheme allowlist); it is the user's own CLI input.
    """
    import shutil

    from .burn import call_ffmpeg

    lang, src = None, spec
    code, sep, rest = spec.partition("=")
    if sep and rest and is_lang(code):     # 'AR=url' -> ('ar', 'url'); a bare url -> guessed
        lang, src = code.lower(), rest
    raw = Path(dest_dir) / "ext.raw"
    if re.match(r"^https?://", src):
        import urllib.request
        guard_url(src)  # scheme allowlist; reject leading '-'
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310  # nosec B310 (guard_url: http/https only)
                data = resp.read(_MAX_SUB_BYTES + 1)
            if len(data) > _MAX_SUB_BYTES:   # a subtitle file is KBs; refuse a memory bomb
                return None
            raw.write_bytes(data)
        except OSError:
            return None
    else:
        p = Path(src).expanduser()
        if not p.is_file():
            return None
        shutil.copy2(p, raw)
    from .subs import decode_sub  # Windows-1256/UTF-16 -> UTF-8 before ffmpeg/our parser
    text = decode_sub(raw.read_bytes(), lang)
    raw.write_bytes(text.encode("utf-8"))   # keep line endings as-is
    lang = lang or guess_lang(text)
    srt = Path(dest_dir) / f"ext.{lang}.srt"
    head = raw.read_bytes()[:512].lstrip()
    if b"-->" in head and b"WEBVTT" not in head:
        raw.replace(srt)  # already SRT-like
    elif call_ffmpeg("-i", str(raw), str(srt)) != 0 or not srt.exists():
        return None
    return lang, srt


class SubtitleSteps:
    """One run's subtitle work. ``stage(label, pct, eta)`` reports progress to the UI;
    ``cancel`` (an Event or None) stops a long step."""

    def __init__(self, stage=None, cancel=None):
        self.stage = stage or (lambda label="", pct=0.0, eta="": None)
        self.cancel = cancel

    def generate(self, files: list[str], opts: dict) -> tuple[list[str], str]:
        """Generate missing subtitles next to the video: Arabic (``ensure_arabic``) and
        any ``gen_langs``. Cheapest path first: a language already there -> nothing;
        other captions -> translate (Claude when ANTHROPIC_API_KEY is set, else offline
        Argos); no captions at all -> local Whisper (auto-detect), whose
        original-language transcript is kept too. Returns (new files, warning)."""
        from . import subs as subs_mod
        from . import transcribe
        from .translate import base_lang

        wanted = {x for x in split_langs(opts.get("gen_langs")) if is_lang(x)}
        targets = (["ar"] if opts.get("ensure_arabic") else []) + sorted(wanted - {"ar"})
        video = find_video(files)
        if not video or not targets:
            return [], ""
        by_lang = _sidecars(video)
        have = {base_lang(k) for k in by_lang}
        todo = [t for t in dict.fromkeys(base_lang(t) for t in targets) if t not in have]
        if not todo:
            return [], ""
        added: list[str] = []
        if by_lang:  # English first (best-supported pair), else the first available
            src_lang = next((k for k in by_lang if base_lang(k) == "en"), next(iter(by_lang)))
            src = by_lang[src_lang]
        else:   # no captions at all: transcribe (language auto-detected)
            self.stage(TRANSCRIBING)
            try:
                src, src_lang = transcribe.transcribe_beside(
                    video, video.parent, model=opts.get("whisper_model"), cancel=self.cancel)
            except RuntimeError as e:
                return [], f"no subtitles generated: {e}"
            added.append(str(src))
        frm = src_lang if src_lang != "und" else "en"
        made, failed = [], []
        for tgt in todo:
            if base_lang(frm) == tgt:
                continue
            if self.cancel is not None and self.cancel.is_set():
                break
            out = video.with_name(f"{video.stem}.{tgt}.srt")
            self.stage(TRANSLATING.format(tgt))
            if subs_mod.translate_file(src, out, frm, tgt, cancel=self.cancel):
                made.append(str(out))
            else:
                failed.append(tgt)
        added = made + added                      # generated tracks first (Arabic leading)
        warning = ""
        if failed:
            warning = (f"no {', '.join(failed)} subtitles: translation {frm}→{', '.join(failed)} "
                       "unavailable — set ANTHROPIC_API_KEY (pip install 'tarjim[ai]') or "
                       "pip install 'tarjim[translate]' for offline Argos models")
        return added, warning

    def externals(self, video: Path, opts: dict, scratch: str) -> dict[str, Path]:
        """``--sub-file`` tracks, copied beside the video like downloaded ones (the user's
        choice wins over a download in the same language). Run before ``generate`` so a
        foreign file is what gets translated. Returns {lang: sidecar}."""
        import shutil

        from . import subs as subs_mod

        out: dict[str, Path] = {}
        sf = opts.get("sub_file")
        for spec in (sf if isinstance(sf, list) else [sf] if sf else []):
            loaded = load_sub_file(str(spec), scratch)
            if loaded:
                lang, src = loaded
                dst = video.with_name(f"{video.stem}.{lang}.srt")
                shutil.copyfile(src, dst)
                if opts.get("clip"):     # a file for the whole video: fit it to the clip
                    subs_mod.clip_file(dst, opts["clip"])
                out[lang] = dst
        return out

    def tracks(self, video: Path, opts: dict, scratch: str) -> tuple[dict[str, Path], bool, list[str]]:
        """Subtitle tracks for ``video`` by language, ready to mux or burn (Arabic first).

        Sidecars, then ``--sub-file`` overrides, then Whisper when nothing exists
        (``--whisper`` / mode auto), then ``--translate``; clean/offset/normalize are
        applied to scratch COPIES so the downloaded sidecars stay intact.
        Returns (tracks, whisper_was_used, new sidecar files).
        """
        import shutil

        from . import subs as subs_mod

        by_lang = _sidecars(video)
        whispered, created = False, []
        if "_externals" in opts:     # already placed beside the video after the download
            ext = {lang: Path(p) for lang, p in opts["_externals"].items()}
        else:
            ext = self.externals(video, opts, scratch)
            created += [str(p) for p in ext.values()]
        by_lang.update(ext)
        external = set(ext)
        if not by_lang and (opts.get("whisper") or opts.get("auto_burn")):
            self.stage(TRANSCRIBING)
            try:   # whisper.cpp (GPU when available), whisperx fallback; auto language
                from .transcribe import transcribe_beside
                srt, wlang = transcribe_beside(video, video.parent, lang=opts.get("whisper_lang"),
                                               model=opts.get("whisper_model"),
                                               cancel=self.cancel)
                by_lang[wlang] = srt
                whispered = True
                created.append(str(srt))
            except (RuntimeError, OSError):
                pass  # no Whisper tool / failed -> no generated track
        tgt = (opts.get("translate") or "").lower()
        if by_lang and tgt and tgt not in by_lang:  # offline, machine quality; kept as a sidecar
            srcl, srcp = next(iter(by_lang.items()))
            dst = video.with_name(f"{video.stem}.{tgt}.srt")
            self.stage(TRANSLATING.format(tgt))
            if subs_mod.translate_file(srcp, dst, srcl if srcl != "und" else "en", tgt,
                                       cancel=self.cancel):
                by_lang[tgt] = dst
                created.append(str(dst))
        if (opts.get("clean_subs") or opts.get("sub_offset")
                or opts.get("ar_normalize")):
            for lang, sp in list(by_lang.items()):
                dst = sp if lang in external else Path(scratch) / f"prep_{lang}_{Path(sp).name}"
                if dst != sp:
                    shutil.copy2(sp, dst)
                if opts.get("clean_subs"):
                    subs_mod.clean_file(dst)
                if opts.get("sub_offset"):
                    subs_mod.shift_file(dst, float(opts["sub_offset"]))
                if opts.get("ar_normalize"):
                    subs_mod.transform_file(dst, normalize=True)
                by_lang[lang] = dst
        for sp in by_lang.values():  # whisper / external files may carry ٠-٩
            subs_mod.western_digits_file(sp)
        ordered = dict(sorted(by_lang.items(), key=lambda kv: kv[0] != "ar"))
        return ordered, whispered, created

    def subtitles(self, files: list[str], opts: dict) -> tuple[str | None, list[str], str]:
        """Subtitle post-processing: merged bilingual tracks (--dual), soft muxing
        (``_self_mux``) and burning. Returns (burned file or None, new sidecar files,
        why an asked-for burn produced nothing — '' otherwise)."""
        import shutil
        import tempfile

        from . import burn as burn_mod
        from . import subs as subs_mod

        video = find_video(files)
        if not video:
            return None, [], ""
        scratch = tempfile.mkdtemp(prefix="tarjim_sub_")
        try:
            by_lang, whispered, added = self.tracks(video, opts, scratch)
            if not by_lang:
                return None, [], "no subtitles to burn" if opts.get("burn") else ""
            merged: list[tuple[str, Path]] = []
            for l1, l2 in parse_pairs(opts.get("dual")):
                if l1 in by_lang and l2 in by_lang:
                    dst = video.with_name(f"{video.stem}.{l1}+{l2}.srt")
                    subs_mod.merge_files(by_lang[l1], by_lang[l2], dst)
                    added.append(str(dst))
                    merged.append((f"{l1}+{l2}", dst))
            soft = set(split_langs(opts.get("soft_langs")))
            in_video = [(lang, sp) for lang, sp in [*by_lang.items(), *merged]
                        if not soft or lang in soft]
            if opts.get("_self_mux") and not burn_mod.mux_subs(video, in_video):
                raise RuntimeError("could not add the subtitle tracks to the video")
            if not (opts.get("burn") or (opts.get("auto_burn") and whispered)):
                return None, added, ""

            def pick(lang: str | None):
                if lang and lang in by_lang:
                    return by_lang[lang]
                return by_lang.get("ar") or next(iter(by_lang.values()))

            primary, secondary = pick(opts.get("burn_lang")), None
            pairs = parse_pairs(opts.get("dual_burn")) or parse_pairs(opts.get("dual"))[:1]
            if pairs:  # first language bottom, second on top
                l1, l2 = pairs[0]
                primary, secondary = by_lang.get(l1) or primary, by_lang.get(l2)
            out_path = video.with_name(f"{video.stem}.burned.mp4")
            self.stage(BURNING)

            def _burning(pct: float, speed: str, eta: str):
                self.stage(speed if speed == burn_mod.WAITING else f"{BURNING} {speed}".strip(),
                            pct, eta)

            ok = burn_mod.burn_subtitles(
                video, primary, out_path,
                style=opts.get("sub_style"), crf=int(opts.get("crf") or 18),
                hwaccel=opts.get("hwaccel"),
                max_size_mb=(float(opts["max_size"]) if opts.get("max_size") else None),
                secondary_srt=secondary, on_progress=_burning, cancel=self.cancel,
            )
            if ok and out_path.exists():
                return str(out_path), added, ""
            if self.cancel is not None and self.cancel.is_set():
                return None, added, ""
            why = burn_mod.last_ffmpeg_error() or "ffmpeg error"
            return None, added, f"burning failed ({why[:300]}); the download is kept"
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
