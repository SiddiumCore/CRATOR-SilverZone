"""Local static preview that serves dist/ the way Pages does: the same headers from _headers (the page policy for
every response, the long cache for /assets/), byte ranges for video seeking, and compressed text."""
import argparse
import gzip
import io
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

COMPRESSED = {"text/html", "text/css", "text/javascript", "application/json", "image/svg+xml", "text/plain"}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mp4": "video/mp4", ".webm": "video/webm",
                      ".webp": "image/webp", ".mjs": "text/javascript", ".woff2": "font/woff2"}

    def _file(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir() and self.path.split("?")[0].endswith("/"):
            path = path / "index.html"
        return path if path.is_file() else None

    def send_head(self):
        path = self._file()
        if path is None:
            return super().send_head()
        kind = self.guess_type(str(path))
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if match:
            size = path.stat().st_size
            start = int(match[1]) if match[1] else max(0, size - int(match[2] or 0))
            end = min(size - 1, int(match[2])) if match[1] and match[2] else size - 1
            if start >= size or start > end:
                self.send_error(416)
                return None
            with path.open("rb") as handle:
                handle.seek(start)
                data = handle.read(end - start + 1)
            self.send_response(206)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            return io.BytesIO(data)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        if kind in COMPRESSED and "gzip" in self.headers.get("Accept-Encoding", ""):
            data = gzip.compress(data, 6)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return io.BytesIO(data)

    def end_headers(self):
        block = None
        for line in (Path(self.directory) / "_headers").read_text(encoding="utf-8").splitlines():
            if line and not line.startswith(" "):
                block = line.strip()
            elif line.startswith("  ") and (block == "/*" or (block == "/assets/*" and self.path.startswith("/assets/"))):
                name, value = line.strip().split(":", 1)
                self.send_header(name, value.strip())
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        if code == 404:
            body = (Path(self.directory) / "404.html").read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().send_error(code, message, explain)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18788)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent / "dist"
    ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(root))).serve_forever()
