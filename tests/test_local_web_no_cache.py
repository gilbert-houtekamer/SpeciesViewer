"""The local website tells the browser to ask again for every file: a new
album picture keeps its name, and a cached old copy must not hide it."""
import threading
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer

from utils.local_web import _QuietHandler


def test_local_web_sends_no_cache(tmp_path):
    (tmp_path / "tripimage.jpg").write_bytes(b"x")
    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 partial(_QuietHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/tripimage.jpg") as r:
            assert r.headers["Cache-Control"] == "no-cache"
            assert r.read() == b"x"
    finally:
        server.shutdown()
        server.server_close()
