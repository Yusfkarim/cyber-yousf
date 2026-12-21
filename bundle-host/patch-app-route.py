#!/usr/bin/env python3
"""Add ONE public route to yousf2 main server (/data/app.py):
GET/HEAD /cyber-yousf/claude-fcc-3.13-1.tar.gz
serving exactly that file from the muse-workspace area, with Range.
No other route/auth/oc behaviour changes. Takes effect at next
main-server restart; the running process is NOT restarted here
(restarting it would drop oc1-oc5/Kali/Android)."""
import os, py_compile, shutil

APP = "/data/app.py"
BAK = ("/data/muse-workspace/projects/opencode-linux-app/bundle-host/"
       "app.py.bak-pre-3.14")
src = open(APP, encoding="utf-8").read()
assert "claude-fcc-3.13-1" not in src, "route already present"

METHOD = '''
    def _send_cyber_bundle(self):
        """Cyber Yousf v3.14: public, exact-file bundle download.

        Serves only the Claude/FCC bundle from the muse-workspace area
        so the phone app can download it resumably (HTTP Range) with
        SHA-256 verification. No listing, no traversal, nothing else.
        """
        import re as _re
        bundle = ("/data/muse-workspace/projects/opencode-linux-app"
                  "/bundle-host/claude-fcc-3.13-1.tar.gz")
        if not os.path.isfile(bundle):
            return self.send_error(404, "bundle unavailable")
        size = os.path.getsize(bundle)
        start, end, status = 0, size - 1, 200
        m = _re.match(r"bytes=(\\d*)-(\\d*)$",
                      (self.headers.get("Range") or "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:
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
        self.send_header(
            "ETag",
            '"0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4"')
        self.send_header("Cache-Control",
                         "public, max-age=31536000, immutable")
        if status == 206:
            self.send_header("Content-Range",
                             "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(bundle, "rb") as fh:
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

'''
anchor = "    def _send_static(self, path):"
assert src.count(anchor) == 1
src = src.replace(anchor, METHOD.lstrip("\n") + anchor)

route = ('        if u.path == "/cyber-yousf/claude-fcc-3.13-1.tar.gz":\n'
         '            return self._send_cyber_bundle()\n')
# do_GET: first _STATIC_FILES check after the /_next/ block
get_anchor = """        if u.path in _STATIC_FILES:
            return self._send_static(u.path)
        if u.path == "/login":"""
assert src.count(get_anchor) == 1
src = src.replace(get_anchor, route + get_anchor)
# do_HEAD
head_anchor = """    def do_HEAD(self):
        if self._freellm(): return
        u = urlparse(self.path)
        if u.path in _STATIC_FILES:"""
assert src.count(head_anchor) == 1
src = src.replace(head_anchor,
                  head_anchor.replace("        if u.path in _STATIC_FILES:",
                                      route + "        if u.path in _STATIC_FILES:"))

if not os.path.exists(BAK):
    shutil.copy2(APP, BAK)
open(APP, "w", encoding="utf-8").write(src)
py_compile.compile(APP, doraise=True)
print("app.py route added, syntax OK, backup:", BAK)
print("NOTE: running server not restarted; route live at next restart.")
