#!/usr/bin/env python3
"""Cyber Yousf Claude/FCC bundle host (v3.14).

Serves exactly ONE file, from the muse-workspace area only, with HTTP
Range support so the phone can resume an interrupted download:
  GET/HEAD /cyber-yousf/claude-fcc-3.13-1.tar.gz
Everything else is 404. No directory listing, no traversal.
"""
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BUNDLE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "claude-fcc-3.13-1.tar.gz")
ROUTE = "/cyber-yousf/claude-fcc-3.13-1.tar.gz"
SHA256 = "0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4"
PORT = int(os.environ.get("CYBER_BUNDLE_PORT", "18099"))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._serve(head=False)

    def do_HEAD(self):
        self._serve(head=True)

    def _serve(self, head):
        path = self.path.split("?", 1)[0]
        if path != ROUTE or not os.path.isfile(BUNDLE):
            body = b"not found\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)
            return
        size = os.path.getsize(BUNDLE)
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip()) if rng else None
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:  # suffix range
                start = max(0, size - int(m.group(2)))
                end = size - 1
            if start >= size or end < start:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(end, size - 1)
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "application/gzip")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"%s"' % SHA256)
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        if status == 206:
            self.send_header("Content-Range",
                             "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if head:
            return
        with open(BUNDLE, "rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(262144, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                remaining -= len(chunk)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
