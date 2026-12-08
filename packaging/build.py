"""Build the desktop installers.

    python packaging/build.py                 # fetch tools, build app, make the installer
    python packaging/build.py --tools DIR     # use ffmpeg/ffprobe/yt-dlp already in DIR
    python packaging/build.py --no-installer  # stop after the PyInstaller app

Output in dist/: macOS ``Tarjim-<v>-macos-<arch>.dmg``, Windows
``Tarjim-<v>-windows-x64-setup.exe`` (Inno Setup), Linux ``Tarjim-<v>-linux-x86_64.tar.gz``.

Tools are downloaded from their publishers and checked against the SHA-256 sums those
publishers post: yt-dlp (official releases), FFmpeg static GPL builds with libass —
macOS from ffmpeg.martin-riedl.de, Windows/Linux from BtbN/FFmpeg-Builds.
Signing: set TARJIM_CODESIGN_ID (macOS Developer ID) / sign the .exe in CI; unsigned
builds work but the OS warns on first launch.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "packaging"
BUILD = ROOT / "build" / "desktop"
DIST = ROOT / "dist"
EXE = ".exe" if os.name == "nt" else ""
UA = {"User-Agent": "tarjim-build"}


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def fetch(url: str, headers: dict | None = None) -> tuple[bytes, str]:
    """(body, final URL after redirects)."""
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310 (fixed https URLs)
        return r.read(), r.geturl()


def verify(data: bytes, expected: str, name: str) -> None:
    got = hashlib.sha256(data).hexdigest()
    if got.lower() != expected.strip().lower():
        raise SystemExit(f"checksum mismatch for {name}: {got} != {expected}")
    log(f"sha256 ok  {name}")


def sums_lookup(text: str, name: str) -> str:
    """The hash for ``name`` in a `sha256sum`-style file."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*").split("/")[-1] == name:
            return parts[0]
    raise SystemExit(f"{name} is not listed in the checksum file")


def gh_latest_assets(repo: str) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    body, _ = fetch(f"https://api.github.com/repos/{repo}/releases/latest", headers)
    return {a["name"]: a["browser_download_url"] for a in json.loads(body)["assets"]}


def best_btbn(assets: dict[str, str], target: str) -> str:
    """Newest stable 'ffmpeg-nX.Y…-<target>-gpl-X.Y' archive (static, not shared)."""
    rx = re.compile(rf"ffmpeg-n(\d+)\.(\d+).*-{target}-gpl-\d+\.\d+\.(zip|tar\.xz)$")
    found = [(tuple(map(int, m.group(1, 2))), n) for n in assets if (m := rx.match(n))]
    if not found:
        raise SystemExit(f"no stable {target} GPL build in BtbN/FFmpeg-Builds")
    return max(found)[1]


def get_ytdlp(dest: Path) -> None:
    asset = {"darwin": "yt-dlp_macos", "win32": "yt-dlp.exe"}.get(sys.platform, "yt-dlp_linux")
    base = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
    sums, _ = fetch(base + "SHA2-256SUMS")
    data, _ = fetch(base + asset)
    verify(data, sums_lookup(sums.decode(), asset), asset)
    out = dest / f"yt-dlp{EXE}"
    out.write_bytes(data)
    out.chmod(0o755)


def get_ffmpeg_macos(dest: Path) -> None:
    arch = "arm64" if platform.machine() == "arm64" else "amd64"
    for name in ("ffmpeg", "ffprobe"):
        data, final = fetch(f"https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/{name}.zip")
        expected, _ = fetch(final + ".sha256")
        verify(data, expected.decode().split()[0], f"{name}.zip ({final})")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            member = next(m for m in z.namelist() if m.rsplit("/", 1)[-1] == name)
            (dest / name).write_bytes(z.read(member))
        (dest / name).chmod(0o755)


def get_ffmpeg_btbn(dest: Path) -> None:
    target = "win64" if sys.platform == "win32" else "linux64"
    assets = gh_latest_assets("BtbN/FFmpeg-Builds")
    name = best_btbn(assets, target)
    sums, _ = fetch(assets["checksums.sha256"])
    data, _ = fetch(assets[name])
    verify(data, sums_lookup(sums.decode(), name), name)
    wanted = {f"ffmpeg{EXE}", f"ffprobe{EXE}"}
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for m in z.namelist():
                if m.rsplit("/", 1)[-1] in wanted and "/bin/" in m:
                    (dest / m.rsplit("/", 1)[-1]).write_bytes(z.read(m))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as t:
            for m in t.getmembers():
                if m.isfile() and m.name.rsplit("/", 1)[-1] in wanted and "/bin/" in m.name:
                    (dest / m.name.rsplit("/", 1)[-1]).write_bytes(t.extractfile(m).read())
    for w in wanted:
        (dest / w).chmod(0o755)


def get_tools(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    get_ytdlp(dest)
    (get_ffmpeg_macos if sys.platform == "darwin" else get_ffmpeg_btbn)(dest)
    return dest


def check_tools(tools: Path) -> None:
    for t in ("ffmpeg", "ffprobe", "yt-dlp"):
        if not (tools / f"{t}{EXE}").is_file():
            raise SystemExit(f"missing {t}{EXE} in {tools}")
    filters = subprocess.run([str(tools / f"ffmpeg{EXE}"), "-hide_banner", "-filters"],
                             capture_output=True, text=True).stdout
    if not re.search(r"\sass\s", filters):
        raise SystemExit("the bundled ffmpeg has no libass (`ass` filter) — Arabic burning needs it")
    log("tools ok (ffmpeg has libass)")


def pyinstaller(tools: Path | None, version: str) -> Path:
    sep = os.pathsep
    icon = PKG / ("icon.icns" if sys.platform == "darwin" else "icon.ico")
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
            "--name", "Tarjim", "--icon", str(icon),
            "--distpath", str(BUILD / "dist"), "--workpath", str(BUILD / "work"),
            "--specpath", str(BUILD),
            "--add-data", f"{ROOT / 'tarjim' / 'assets'}{sep}tarjim/assets",
            "--add-data", f"{PKG / 'THIRD_PARTY.md'}{sep}licenses",
            "--add-data", f"{ROOT / 'LICENSE'}{sep}licenses",
            "--collect-submodules", "uvicorn", "--collect-submodules", "tarjim",
            "--exclude-module", "textual", "--exclude-module", "tkinter",
            "--osx-bundle-identifier", "io.tarjim.app",
            "--runtime-hook", str(PKG / "rthook_dlls.py")]
    if importlib.util.find_spec("argostranslate"):
        # offline translation; MiniSBD splits sentences, so stanza/torch/spaCy stay out (~700MB)
        args += ["--collect-submodules", "argostranslate", "--collect-all", "minisbd",
                 "--collect-binaries", "ctranslate2", "--collect-binaries", "onnxruntime",
                 *(x for m in ("torch", "stanza", "spacy", "thinc") for x in ("--exclude-module", m))]
    else:
        log("argostranslate not installed: the app will have no offline translation")
    if tools:
        for f in sorted(tools.iterdir()):
            if f.is_file():
                args += ["--add-binary", f"{f}{sep}bin"]
    args.append(str(PKG / "entry.py"))
    log("PyInstaller …")
    subprocess.run(args, check=True, cwd=ROOT)
    if sys.platform == "darwin":
        app = BUILD / "dist" / "Tarjim.app"
        plist = app / "Contents" / "Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info.update(CFBundleShortVersionString=version, CFBundleVersion=version,
                    LSUIElement=True,            # no Dock icon: the UI is the browser tab
                    CFBundleDisplayName="Tarjim — ترجِم", NSHumanReadableCopyright="Apache-2.0")
        plist.write_bytes(plistlib.dumps(info))
        ident = os.environ.get("TARJIM_CODESIGN_ID") or "-"           # "-" = ad-hoc
        extra = ["--options", "runtime", "--timestamp"] if ident != "-" else []
        subprocess.run(["codesign", "--force", "--deep", "-s", ident, *extra, str(app)], check=True)
        return app
    return BUILD / "dist" / "Tarjim"


def make_dmg(app: Path, version: str) -> Path:
    arch = "arm64" if platform.machine() == "arm64" else "x86_64"
    stage = BUILD / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    shutil.copytree(app, stage / app.name, symlinks=True)
    (stage / "Applications").symlink_to("/Applications")
    out = DIST / f"Tarjim-{version}-macos-{arch}.dmg"
    DIST.mkdir(exist_ok=True)
    subprocess.run(["hdiutil", "create", "-volname", "Tarjim", "-srcfolder", str(stage), "-ov",
                    "-format", "UDZO", str(out)], check=True)
    return out


def make_setup(app_dir: Path, version: str) -> Path:
    iscc = shutil.which("iscc") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    DIST.mkdir(exist_ok=True)
    subprocess.run([iscc, f"/DMyAppVersion={version}", f"/DSourceDir={app_dir}",
                    f"/DOutputDir={DIST}", str(PKG / "windows" / "tarjim.iss")], check=True)
    return DIST / f"Tarjim-{version}-windows-x64-setup.exe"


def make_tarball(app_dir: Path, version: str) -> Path:
    DIST.mkdir(exist_ok=True)
    return Path(shutil.make_archive(str(DIST / f"Tarjim-{version}-linux-x86_64"), "gztar",
                                    root_dir=app_dir.parent, base_dir=app_dir.name))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools", type=Path, help="folder with ffmpeg, ffprobe, yt-dlp to bundle")
    ap.add_argument("--no-tools", action="store_true", help="bundle no tools (use the system's)")
    ap.add_argument("--no-installer", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    from tarjim import __version__ as version
    tools = None
    if not a.no_tools:
        tools = a.tools.resolve() if a.tools else get_tools(BUILD / "tools")
        check_tools(tools)
    app = pyinstaller(tools, version)
    log(f"app → {app}")
    if a.no_installer:
        return
    if sys.platform == "darwin":
        out = make_dmg(app, version)
    elif sys.platform == "win32":
        out = make_setup(app, version)
    else:
        out = make_tarball(app, version)
    log(f"installer → {out}  ({out.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
