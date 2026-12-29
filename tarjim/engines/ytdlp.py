"""yt-dlp engine adapter — hardened subprocess (audit H1).

Commands are built as argument *arrays* with a ``--`` terminator before the
URL via :func:`tarjim.security.engine_args`; the URL is validated and may not
start with ``-``. Secrets (cookies/proxy) are redacted from the kept command.

Supported options (P0 + P1): format/audio-only, subtitles (write/embed/langs),
SponsorBlock, clip/trim, chapters, metadata/thumbnail embed, concurrent
fragments, rate limit, cookies, proxy.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
from pathlib import Path

from ..security import engine_args, guard_url, is_within_root, sanitize_filename, validate_clip
from .base import EngineResult, ProgressEvent, run_lines

# [download]  42.3% of   10.00MiB at    1.20MiB/s ETA 00:05
_PROG = re.compile(r"\[download\]\s+([\d.]+)%(?:.*?at\s+([\d.]+\S+/s))?(?:.*?ETA\s+([\d:]+))?")
# Output paths. Anchored to yt-dlp's own line prefixes; any [download]/[ExtractAudio]/
# [VideoConvertor]/[SplitChapters] "Destination:" counts (the convertor line has text before it).
_DEST = re.compile(r"^\[\w+\][^\n]*?Destination:\s+(.+)$")
_MERGE = re.compile(r'^\[Merger\] Merging formats into\s+"(.+)"$')
_ALREADY = re.compile(r"^\[download\]\s+(.+) has already been downloaded$")
_ARCHIVED = re.compile(r"^\[download\] (?:(\S+): )?.*has already been recorded in the archive$")
_TITLE = re.compile(r"^TARJIM-TITLE (.+)$")   # our own --print line, before each download


_AUD = ".aud"


def _final_audio_names(files: list[str]) -> list[str]:
    """'v.aud.mp3' -> 'v.mp3' (and its .srt files). yt-dlp extracts audio from any 'v.mp4'
    already there and then deletes it: under another name it can't touch the user's video."""
    out = []
    for f in map(Path, files):
        if f.stem.endswith(_AUD):
            final = f.stem[:-len(_AUD)]
            for side in f.parent.glob(glob.escape(f.stem) + ".*.srt"):
                os.replace(side, side.with_name(final + side.name[len(f.stem):]))
            f = f.replace(f.with_name(final + f.suffix))
        out.append(str(f))
    return out


class YtDlpEngine:
    name = "yt-dlp"

    def __init__(self, binary: str = "yt-dlp"):
        self.binary = binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def _build(self, url: str, out_dir: str, opts: dict):
        # Honour a custom output name (-n/--name); else yt-dlp's title [id] template.
        stem = sanitize_filename(opts["name"]) if opts.get("name") else "%(title)s [%(id)s]"
        if opts.get("name_prefix"):  # --number: "01 - Title [id]"
            stem = sanitize_filename(str(opts["name_prefix"])) + " " + stem
        if opts.get("audio_only"):   # its own name while it works, see _final_audio_names
            stem += _AUD
        tmpl = str(Path(out_dir) / f"{stem}.%(ext)s")
        flags = [self.binary, "--newline", "--continue", "--ignore-config", "-o", tmpl]
        if opts.get("no_playlist", True):
            flags.append("--no-playlist")
        if opts.get("format_sel"):
            flags += ["-f", str(opts["format_sel"])]
        elif opts.get("max_height"):
            h = int(opts["max_height"])
            flags += ["-f", (f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/"
                             f"bv*[height<={h}]+ba/b[height<={h}]/b")]
        if opts.get("audio_only"):
            flags += ["-x", "--audio-format", str(opts.get("audio_format") or "mp3"),
                      "--audio-quality", "0"]

        # Subtitles (Tarjim heritage). Burning needs SRT sidecars next to the
        # video, so it forces --write-subs --convert-subs srt regardless of embed.
        # --ensure-arabic needs them too (an existing caption is translated, not re-transcribed).
        burn = opts.get("burn")
        # _self_mux: Tarjim post-processes the subtitles (clean/translate/dual...) and
        # muxes them itself, so yt-dlp only writes the SRT sidecars.
        srt = burn or opts.get("ensure_arabic") or opts.get("gen_langs") or opts.get("_self_mux")
        if opts.get("subtitles") or opts.get("embed_subs") or opts.get("sub_langs") or srt:
            default_langs = "ar.*,en.*" if srt else "all"
            langs = str(opts.get("sub_langs") or default_langs)
            flags += ["--sub-langs", langs]
            # Auto captions are on by default (vidsub did it; better than nothing or Whisper),
            # but never with "all": YouTube auto-translates into ~100 languages.
            auto = opts.get("auto_subs")
            if auto or (auto is None and langs != "all"):
                flags.append("--write-auto-subs")
            # A failed subtitle fetch (YouTube 429s auto-translated tracks) aborts the whole
            # video unless ignoreerrors is True; -i makes it a warning. Real download or
            # post-processing errors still exit non-zero.
            flags.append("--ignore-errors")
            if srt:
                flags += ["--write-subs", "--convert-subs", "srt"]
                if opts.get("embed_subs") and not burn and not opts.get("_self_mux"):
                    # with --write-subs yt-dlp keeps the sidecars
                    flags.append("--embed-subs")
            else:
                flags.append("--embed-subs" if opts.get("embed_subs") else "--write-subs")
            if opts.get("sub_format") and not burn:
                flags += ["--sub-format", str(opts["sub_format"])]

        # SponsorBlock (remove wins over mark).
        if opts.get("sponsorblock_remove"):
            v = opts["sponsorblock_remove"]
            flags += ["--sponsorblock-remove", "all" if v is True else str(v)]
        elif opts.get("sponsorblock_mark"):
            v = opts["sponsorblock_mark"]
            flags += ["--sponsorblock-mark", "all" if v is True else str(v)]

        # Clip / trim (validated time range).
        if opts.get("clip"):
            flags += ["--download-sections", f"*{validate_clip(opts['clip'])}"]

        # Chapters.
        if opts.get("embed_chapters"):
            flags.append("--embed-chapters")
        if opts.get("split_chapters"):
            flags.append("--split-chapters")

        # Recode / remux (post-processing).
        if opts.get("recode_video"):
            flags += ["--recode-video", str(opts["recode_video"])]
        if opts.get("remux_video"):
            flags += ["--remux-video", str(opts["remux_video"])]

        # Live-stream recording.
        if opts.get("live"):
            flags.append("--live-from-start")

        # Loudness normalization (EBU R128) needs a recode; --hw picks the video encoder
        # only for a recode you asked for (--recode / loudnorm). On its own --hw means the
        # subtitle burn's encoder (as in vidsub) and must not re-encode every download.
        conv: list[str] = []
        hw = str(opts.get("hwaccel") or "").lower()
        if hw and (opts.get("recode_video") or opts.get("loudnorm")):
            from ..core.burn import HWENC, detect_hwaccel  # lazy: core imports the engines
            if hw == "auto":
                hw = detect_hwaccel()
            if hw in HWENC:        # anything else (cpu, typos, injected text) -> default encoder
                conv += ["-c:v", HWENC[hw]]
        if opts.get("loudnorm"):
            conv += ["-af", "loudnorm"]
        if conv:
            if not opts.get("recode_video"):
                flags += ["--recode-video", "mp4"]
            flags += ["--postprocessor-args", "VideoConvertor:" + " ".join(conv)]

        # Metadata / thumbnail.
        if opts.get("metadata"):
            flags.append("--embed-metadata")
        if opts.get("thumbnail"):
            flags.append("--embed-thumbnail")
        # The title for the UI; --print would imply --quiet, which hides the progress lines.
        flags += ["--print", "before_dl:TARJIM-TITLE %(title)s", "--no-quiet"]
        if opts.get("_thumb"):   # a copy of the thumbnail for the UI, outside out_dir
            thumb = Path(opts["_thumb"])
            flags += ["--write-thumbnail", "-P", f"thumbnail:{thumb.parent}",
                      "-o", f"thumbnail:{thumb.name}.%(ext)s"]

        # Performance. Default to 4 parallel fragments (only affects HLS/DASH
        # fragmented formats; no-op for progressive files) unless the user set
        # it or an external downloader handles its own connection pooling.
        frags = opts.get("concurrent_fragments")
        if not frags and not opts.get("aria2c"):
            frags = 4
        if frags:
            flags += ["--concurrent-fragments", str(int(frags))]
        if opts.get("archive"):  # skip anything already downloaded (recorded after success)
            flags += ["--download-archive", str(opts["archive"])]
        if opts.get("limit_rate"):
            flags += ["--limit-rate", str(opts["limit_rate"])]

        # External downloader: aria2c (multi-connection, much faster).
        if opts.get("aria2c"):
            flags += ["--downloader", "aria2c", "--downloader-args", "aria2c:-x16 -s16 -k1M"]

        redacted = list(flags)
        if opts.get("cookies"):
            flags += ["--cookies-from-browser", str(opts["cookies"])]
            redacted += ["--cookies-from-browser", "***"]
        if opts.get("proxy"):
            flags += ["--proxy", str(opts["proxy"])]
            redacted += ["--proxy", "***"]
        # Anti-bot: PO token + raw extractor-args (e.g. the bgutil-pot provider) are secrets too.
        if opts.get("po_token"):
            flags += ["--extractor-args", f"youtube:po_token={opts['po_token']}"]
            redacted += ["--extractor-args", "youtube:po_token=***"]
        if opts.get("extractor_args"):
            flags += ["--extractor-args", str(opts["extractor_args"])]
            redacted += ["--extractor-args", "***"]
        argv = engine_args(flags, [url])
        redacted_argv = engine_args(redacted, [url])
        return argv, " ".join(redacted_argv)

    def download(self, url, out_dir, opts, on_progress=None, cancel=None) -> EngineResult:
        if not self.available():
            return EngineResult(ok=False, error="yt-dlp is not installed")
        try:
            guard_url(url)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            argv, cmd_redacted = self._build(url, out_dir, opts)
        except Exception as e:  # noqa: BLE001 (unsafe url / invalid option)
            return EngineResult(ok=False, error=str(e))

        files: list[str] = []
        sub_warn: list[str] = []
        archived: list[str] = []
        already: set[str] = set()

        def _line(line: str) -> None:
            m = _PROG.search(line)
            if m and on_progress:
                on_progress(ProgressEvent(percent=float(m.group(1)), speed=m.group(2) or "",
                                          eta=m.group(3) or "", stage="downloading", raw=line))
            t = _TITLE.match(line)
            if t and on_progress:
                on_progress(ProgressEvent(stage="downloading", title=t.group(1).strip()[:300]))
                return
            if a := _ARCHIVED.match(line):
                archived.append(a.group(1) or "")
            if "Unable to download video subtitles" in line:
                sub_warn.append("Unable to" + line.split("Unable to", 1)[1])
            for rx in (_DEST, _MERGE, _ALREADY):
                mm = rx.search(line)
                if mm:
                    files.append(mm.group(1).strip())
                    if rx is _ALREADY:
                        already.add(files[-1])

        try:
            code, tail = run_lines(argv, cancel, _line)
        except OSError as e:
            return EngineResult(ok=False, error=str(e), cmd_redacted=cmd_redacted)
        if code is None:
            return EngineResult(ok=False, error="canceled", cmd_redacted=cmd_redacted)
        # Only real files inside out_dir: a hostile title can't point the job at other paths.
        files = list(dict.fromkeys(f for f in files
                                   if Path(f).is_file() and is_within_root(f, [out_dir])))
        if code == 0:
            if opts.get("audio_only"):
                files = _final_audio_names(files)
            return EngineResult(ok=True, files=files, error="; ".join(sub_warn)[:500],
                                cmd_redacted=cmd_redacted, skipped=bool(archived) and not files,
                                skipped_id=archived[0] if archived else "",
                                reused=[f for f in files if f in already])
        return EngineResult(ok=False, files=files, error="\n".join(tail[-5:]) or f"exit {code}",
                            cmd_redacted=cmd_redacted)
