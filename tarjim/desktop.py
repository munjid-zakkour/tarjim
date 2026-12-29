"""Entry point of the desktop installers (macOS .app, Windows setup .exe).

Double-click → start `tarjim web` (saving to ~/Downloads/Tarjim) and open it in the
browser; double-click again while it runs → just open the browser. With arguments it
is the normal CLI (``Tarjim.app/Contents/MacOS/Tarjim get URL``).

Bundled ffmpeg/ffprobe/yt-dlp are a *fallback*: tools the user installed (usually
newer) win. yt-dlp must keep up with sites, so the bundled copy is moved to a writable
folder and updated (``yt-dlp -U``) at most once a day — `tarjim config
ytdlp_autoupdate off` turns that off.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import WEB_PORT as PORT

_EXE = ".exe" if os.name == "nt" else ""
_DAY = 24 * 3600


def bundle_dir() -> Path | None:
    """Folder with the bundled tools (PyInstaller build), else None."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) / "bin" if base and (Path(base) / "bin").is_dir() else None


def tools_dir() -> Path:
    from .store import app_data_dir
    return app_data_dir() / "bin"


def setup_path(bundle: Path | None = None, own: Path | None = None) -> None:
    """PATH = our updatable yt-dlp, the user's PATH, then the bundled tools.
    TARJIM_PREFER_BUNDLED=1 puts the bundled tools first (CI tests them that way)."""
    bundle = bundle if bundle is not None else bundle_dir()
    if bundle is None:
        return
    own = own if own is not None else tools_dir()
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if os.environ.get("TARJIM_PREFER_BUNDLED") == "1":
        os.environ["PATH"] = os.pathsep.join([str(bundle), *parts])
        return
    if not shutil.which("yt-dlp"):            # no user-installed yt-dlp: keep ours current
        src = bundle / f"yt-dlp{_EXE}"
        dst = own / f"yt-dlp{_EXE}"
        if src.is_file() and not dst.is_file():
            own.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            dst.chmod(0o755)
        if dst.is_file():
            parts.insert(0, str(own))
    parts.append(str(bundle))
    os.environ["PATH"] = os.pathsep.join(p for p in parts if p)


def update_ytdlp(own: Path | None = None, store=None) -> bool:
    """`yt-dlp -U` on our own copy, at most once a day, unless turned off. True if run."""
    own = own if own is not None else tools_dir()
    exe = own / f"yt-dlp{_EXE}"
    if not exe.is_file():
        return False
    if store is None:
        from .store import Store, default_db_path
        store = Store(default_db_path())
    if (store.get_setting("ytdlp_autoupdate") or "on") == "off":
        return False
    last = float(store.get_setting("ytdlp_checked") or 0)
    if time.time() - last < _DAY:
        return False
    store.set_setting("ytdlp_checked", str(time.time()))
    try:
        subprocess.run([str(exe), "-U"], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return True


def running(port: int = PORT) -> bool:
    """Is a Tarjim web UI already answering on this port?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/favicon.svg", timeout=1) as r:
            return b"<svg" in r.read(200)
    except OSError:
        return False


def _setup_stdio() -> None:
    """A windowed app has no console (sys.stdout is None on Windows): log to a file.
    A frozen app ignores PYTHONUTF8, so on Windows a pipe is cp1252 and printing ✓ raises
    — in a windowed app that becomes an error dialog nobody clicks: always write UTF-8."""
    if sys.stdout is None or sys.stderr is None:
        from .store import app_data_dir
        app_data_dir().mkdir(parents=True, exist_ok=True)
        log = open(app_data_dir() / "tarjim-desktop.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if getattr(sys, "frozen", False):
        for s in (sys.stdout, sys.stderr):
            s.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    _setup_stdio()
    from .cli import main as cli_main
    setup_path()
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]   # macOS Finder adds -psn_…
    if args:
        sys.argv = [sys.argv[0], *args]
        cli_main()
        return
    if bundle_dir() is not None:
        threading.Thread(target=update_ytdlp, daemon=True).start()
    if running():
        from .store import web_token_file
        try:
            query = "?token=" + web_token_file(PORT).read_text(encoding="ascii").strip()
        except (OSError, ValueError):   # started by another account: its page says what to do
            query = ""
        webbrowser.open(f"http://127.0.0.1:{PORT}/{query}")
        return
    out = Path.home() / "Downloads" / "Tarjim"
    out.mkdir(parents=True, exist_ok=True)
    sys.argv = [sys.argv[0], "web", "-o", str(out)]
    cli_main()


if __name__ == "__main__":
    main()
