#!/usr/bin/env python3
"""Cyber Yousf 3.22 speed simulation (honest: local simulation of the
shell-session + HTTP mechanisms, NOT a real phone measurement).
Before: spawn a fresh sh per command + new HTTP connection per request.
After: persistent sh session (marker protocol, same as
ShizukuShellService) + HTTP keep-alive reuse."""
import http.client, socket, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

N = 60
CMD = "echo fast-check; id -u"

def before_shell():
    t0 = time.time()
    for _ in range(N):
        subprocess.run(["/bin/sh", "-c", CMD],
                       capture_output=True, text=True)
    return (time.time() - t0) * 1000

def after_shell():
    p = subprocess.Popen(["/bin/sh"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    t0 = time.time()
    for i in range(N):
        marker = "__CYBER_DONE_%d__" % i
        p.stdin.write(CMD + "\necho " + marker + ":$?\n")
        p.stdin.flush()
        while True:
            line = p.stdout.readline()
            if line.startswith(marker + ":"):
                assert line.strip().endswith(":0"), line
                break
    ms = (time.time() - t0) * 1000
    p.stdin.close(); p.wait()
    return ms

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def setup(self):
        super().setup()
        # same as bridge: TCP_NODELAY kills Nagle/delayed-ACK stalls
        self.connection.setsockopt(socket.IPPROTO_TCP,
                                   socket.TCP_NODELAY, 1)
    def log_message(self, *a): pass
    def do_GET(self):
        body = b"ok host-bridge\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 18263), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

def before_http():
    t0 = time.time()
    for _ in range(N):
        c = http.client.HTTPConnection("127.0.0.1", 18263, timeout=5)
        c.request("GET", "/phone/health")
        c.getresponse().read(); c.close()
    return (time.time() - t0) * 1000

def after_http():
    c = http.client.HTTPConnection("127.0.0.1", 18263, timeout=5)
    t0 = time.time()
    for _ in range(N):
        c.request("GET", "/phone/health")
        c.getresponse().read()
    ms = (time.time() - t0) * 1000
    c.close()
    return ms

# warm up
before_shell(); after_shell(); before_http(); after_http()
bs, as_ = before_shell(), after_shell()
bh, ah = before_http(), after_http()
print("shell spawn-per-command  %d cmds: %.1f ms total, %.2f ms/cmd"
      % (N, bs, bs / N))
print("shell persistent session %d cmds: %.1f ms total, %.2f ms/cmd"
      % (N, as_, as_ / N))
print("shell speedup: %.1fx" % (bs / max(as_, 0.01)))
print("http new-connection      %d reqs: %.1f ms total, %.2f ms/req"
      % (N, bh, bh / N))
print("http keep-alive reuse    %d reqs: %.1f ms total, %.2f ms/req"
      % (N, ah, ah / N))
print("http speedup: %.1fx" % (bh / max(ah, 0.01)))
print("combined per command before: %.2f ms, after: %.2f ms (%.1fx)"
      % (bs / N + bh / N, as_ / N + ah / N,
         (bs / N + bh / N) / max(as_ / N + ah / N, 0.01)))
print("NOTE simulation of mechanisms on this machine; real phone "
      "numbers differ, direction/magnitude of spawn+connect overhead "
      "is what transfers.")
srv.shutdown()
