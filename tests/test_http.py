"""HTTP engine filename/extension inference."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.engines.http import HttpEngine  # noqa: E402

D = HttpEngine._dest_name


def test_infers_extension_from_url():
    assert D("https://h/clip.mp4", {"name": "فيديو"}) == "فيديو.mp4"


def test_keeps_explicit_name_extension():
    assert D("https://h/clip.mp4", {"name": "my.mkv"}) == "my.mkv"


def test_name_from_url_when_unnamed():
    assert D("https://h/path/video.webm", {}) == "video.webm"


def test_bin_when_no_extension_anywhere():
    assert D("https://h/stream", {"name": "file"}) == "file.bin"


def test_dotted_name_is_not_an_extension():
    assert D("https://h/clip.mp4", {"name": "Lec 1.2"}) == "Lec 1.2.mp4"
    assert D("https://h/clip.mp4", {"name": "المحاضرة 3.1 - final"}) == "المحاضرة 3.1 - final.mp4"
    assert D("https://h/v1.0/stream", {}) == "stream.bin"          # nothing real: sniffed later
    assert D("https://h/clip.MP4", {"name": "x"}) == "x.MP4"


def test_query_string_stripped():
    assert D("https://h/clip.mp4?token=abc&x=1", {"name": "x"}) == "x.mp4"


def test_a_dropped_connection_fails_and_resumes(tmp_path):
    import http.server
    import threading
    body = b"x" * 200_000

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            pos = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            self.send_response(206 if pos else 200)
            self.send_header("Content-Length", str(len(body) - pos))
            self.end_headers()
            self.wfile.write(body[pos:] if pos else body[:90_000])   # first try is cut short

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), H) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}/v.mp4"
        first = HttpEngine().download(url, str(tmp_path), {})
        assert not first.ok and "90000 of 200000" in first.error and not (tmp_path / "v.mp4").exists()
        assert HttpEngine().download(url, str(tmp_path), {}).ok
        srv.shutdown()
    assert (tmp_path / "v.mp4").read_bytes() == body


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1; print(f"  FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(_run())


def test_a_complete_or_stale_part_does_not_block_the_download(tmp_path):
    """Range past the end -> 416. The .part is either the whole file, or an old file's."""
    import http.server
    import threading
    body = b"y" * 5000

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            if start >= len(body):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{len(body)}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(body) - start))
            self.end_headers()
            self.wfile.write(body[start:])

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), H) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}/v.mp4"
        for i, left in enumerate((body, b"old" * 3000)):     # complete; longer than the file now
            out = tmp_path / str(i)
            out.mkdir()
            (out / "v.mp4.part").write_bytes(left)
            res = HttpEngine().download(url, str(out), {})
            assert res.ok, res.error
            assert (out / "v.mp4").read_bytes() == body and not (out / "v.mp4.part").exists()
        srv.shutdown()
