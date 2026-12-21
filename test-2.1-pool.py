#!/usr/bin/env python3
"""Mock Jarvis upstream: rotation, status persistence, models, migration."""
import hashlib, json, os, subprocess, sys, tempfile, threading, time
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

K1, K2, K3 = "sk-test-exhausted-111", "sk-test-invalid-222", "sk-test-good-333"
seen = []  # (path, key-label)
def label(k):
    return {K1: "K1", K2: "K2", K3: "K3"}.get(k, "other")

class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _key(self):
        return self.headers.get("Authorization", "").replace("Bearer ", "")
    def do_GET(self):
        k = self._key(); seen.append(("GET " + self.path, label(k)))
        if k == K1:
            body = b'{"error":{"message":"quota exhausted"}}'
            self.send_response(429)
        elif k == K2:
            body = b'{"error":{"message":"invalid api key"}}'
            self.send_response(401)
        elif k == K3:
            body = json.dumps({"object": "list", "data": [
                {"id": "gpt-6.1-sol"}, {"id": "gpt-6-astra"},
                {"id": "gpt-6.3-astra"}]}).encode()
            self.send_response(200)
        else:
            body = b'{"error":{"message":"no key"}}'; self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        k = self._key(); seen.append(("POST " + self.path, label(k)))
        if k == K1:
            body = b'{"error":{"message":"insufficient quota / credit exhausted"}}'
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body); return
        if k == K2:
            body = b'{"error":{"message":"invalid api key"}}'
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body); return
        events = [
            {"type": "response.output_text.delta", "delta": "POOL-OK"},
            {"type": "response.completed",
             "response": {"usage": {"input_tokens": 3, "output_tokens": 2,
                                    "total_tokens": 5}}},
        ]
        data = "".join("data: " + json.dumps(e) + "\n\n" for e in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)

mock = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=mock.serve_forever, daemon=True).start()
mock_url = "http://127.0.0.1:%d/v1" % mock.server_address[1]

tmp = tempfile.mkdtemp(prefix="jarvis-pool-test-")
key_file = os.path.join(tmp, "jarvis.key")
keys_file = os.path.join(tmp, "jarvis.keys")
status_file = os.path.join(tmp, "jarvis-status.json")
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""))
    if not cond: fails.append(name)

def start_adapter(port):
    env = dict(os.environ, JARVIS_ADAPTER_PORT=str(port),
               JARVIS_UPSTREAM=mock_url, JARVIS_KEY_FILE=key_file,
               JARVIS_KEYS_FILE=keys_file, JARVIS_STATUS_FILE=status_file)
    env.pop("JARVIS_API_KEY", None); env.pop("JARVIS_API_KEYS", None)
    p = subprocess.Popen([sys.executable, "app/assets/jarvis-adapter.py"],
                         env=env, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL)
    for _ in range(50):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/v1/keys/status" % port, timeout=2) as r:
                return p, json.loads(r.read())
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("adapter did not start")

def post_chat(port, stream=True):
    body = json.dumps({"model": "gpt-6.1-sol", "stream": stream,
                       "messages": [{"role": "user", "content": "hi"}]}).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:%d/v1/chat/completions" % port, data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer JARVIS_KEY_IN_ACCESS"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()

def status_by_key():
    st = json.load(open(status_file))
    return st, {k: (st["keys"].get(hashlib.sha256(k.encode()).hexdigest()) or {})
                for k in (K1, K2, K3)}

# --- migration: only legacy jarvis.key (K1), no pool file ---
open(key_file, "w").write(K1 + "\n"); os.chmod(key_file, 0o600)
p, st0 = start_adapter(14098)
check("migration pool count 1", st0["count"] == 1, st0)
check("migration wrote jarvis.keys", open(keys_file).read().strip() == K1)
check("pool file mode 600", oct(os.stat(keys_file).st_mode)[-3:] == "600")
p.terminate(); p.wait(timeout=5)

# --- full pool: K1 exhausted(429) -> K2 invalid(401) -> K3 ok ---
open(keys_file, "w").write("\n".join([K1, K2, K3]) + "\n"); os.chmod(keys_file, 0o600)
if os.path.exists(status_file): os.remove(status_file)
seen.clear()
p, st0 = start_adapter(14098)
out = post_chat(14098, stream=True)
check("stream rotation reaches K3 text", "POOL-OK" in out, out[:200])
check("tried K1,K2,K3 in order",
      [x[1] for x in seen if x[0].startswith("POST")] == ["K1", "K2", "K3"], seen)
st, by = status_by_key()
check("K1 exhausted persisted", by[K1].get("status") == "exhausted" and by[K1].get("code") == 429, by[K1])
check("K2 invalid persisted", by[K2].get("status") == "invalid" and by[K2].get("code") == 401, by[K2])
check("K3 active persisted", by[K3].get("status") == "active" and by[K3].get("code") == 200, by[K3])
check("active index persisted = 2", st.get("active") == 2, st.get("active"))
pool_now = [l.strip() for l in open(keys_file) if l.strip()]
check("exhausted/invalid keys NOT deleted", pool_now == [K1, K2, K3], len(pool_now))
check("status file has no key values",
      all(k not in open(status_file).read() for k in (K1, K2, K3)))
with urllib.request.urlopen("http://127.0.0.1:14098/v1/keys/status", timeout=5) as r:
    ps = json.loads(r.read())
check("keys/status no values, quota flag false",
      ps["count"] == 3 and ps["active"] == 2 and ps["quota_provided_by_api"] is False
      and all(k not in json.dumps(ps) for k in (K1, K2, K3)), ps)
check("keys/status statuses",
      [x["status"] for x in ps["keys"]] == ["exhausted", "invalid", "active"], ps["keys"])

# non-stream also works, starts at active K3 (no retry of bad keys first)
seen.clear()
out = post_chat(14098, stream=False)
check("non-stream ok via active K3", "POOL-OK" in out, out[:200])
check("active-first ordering", [x[1] for x in seen if x[0].startswith("POST")] == ["K3"], seen)
p.terminate(); p.wait(timeout=5)

# --- restart: persisted active/status survive; models rotation from reset ---
p, st0 = start_adapter(14098)
check("restart keeps active=2 + statuses",
      st0["active"] == 2 and [x["status"] for x in st0["keys"]] ==
      ["exhausted", "invalid", "active"], st0)
p.terminate(); p.wait(timeout=5)
os.remove(status_file)  # fresh status: models must rotate K1->K2->K3
seen.clear()
p, _ = start_adapter(14098)
with urllib.request.urlopen("http://127.0.0.1:14098/v1/models?refresh=1", timeout=10) as r:
    models = [m["id"] for m in json.loads(r.read())["data"]]
check("models fetch rotation returns all", models == ["gpt-6.1-sol", "gpt-6-astra", "gpt-6.3-astra"], models)
check("models tried K1,K2,K3", [x[1] for x in seen if x[0].startswith("GET /v1/models")] == ["K1", "K2", "K3"], seen)
st, by = status_by_key()
check("models marked K1 exhausted K2 invalid K3 active",
      (by[K1].get("status"), by[K2].get("status"), by[K3].get("status")) ==
      ("exhausted", "invalid", "active"), by)
p.terminate(); err = p.stderr.read().decode()
check("adapter log has no key values", all(k not in err for k in (K1, K2, K3)))

print("RESULT", "ALL PASS" if not fails else "FAILURES: " + ",".join(fails))
sys.exit(1 if fails else 0)
