import pathlib, shutil, re
P = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")

def sub(path, old, new, cnt=1):
    t = path.read_text()
    assert old in t, f"not found in {path}: {old[:80]}"
    path.write_text(t.replace(old, new, cnt))
    print("patched", path.name, old[:50].replace("\n"," "))

# backups
for rel in ["app/assets/jarvis-adapter.py","app/src/com/yusf/opencodelinux/MainActivity.java",
            "app/src/com/yusf/opencodelinux/PhoneBridge.java","app/assets/netid",
            "app/AndroidManifest.xml","build.sh","README.md"]:
    p = P/rel
    shutil.copy(p, str(p)+".bak-1.8-prejarvisfix")

# 1) proxychains timeouts: 15s read timeout killed slow Jarvis streams (ECONNRESET)
for rel in ["app/src/com/yusf/opencodelinux/MainActivity.java",
            "app/src/com/yusf/opencodelinux/PhoneBridge.java"]:
    sub(P/rel, "tcp_read_time_out 15000\\ntcp_connect_time_out 8000",
        "tcp_read_time_out 600000\\ntcp_connect_time_out 30000")
sub(P/"app/assets/netid", 'echo "tcp_read_time_out 15000"',
    'echo "tcp_read_time_out 600000"')
sub(P/"app/assets/netid", 'echo "tcp_connect_time_out 8000"',
    'echo "tcp_connect_time_out 30000"')

# 2) Adapter bypasses proxychains (direct); free proxy resets long streams
ma = P/"app/src/com/yusf/opencodelinux/MainActivity.java"
old = '''            jarvisProcess = prootBuilder("/bin/sh", "-c",
                    "if [ -n \\"$CYBER_PROXY\\" ] && command -v proxychains4 >/dev/null 2>&1; "
                    + "then exec env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy "
                    + "-u HTTP_PROXY -u HTTPS_PROXY proxychains4 -q python3 "
                    + "/usr/local/bin/jarvis-adapter; "
                    + "else exec python3 /usr/local/bin/jarvis-adapter; fi").start();'''
new = '''            // v1.8: Jarvis adapter runs DIRECT, never via proxychains/free
            // proxy: proxychains tcp_read_time_out + unstable free proxies
            // reset the long Responses stream (ECONNRESET in OpenCode).
            jarvisProcess = prootBuilder("/bin/sh", "-c",
                    "exec env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy "
                    + "-u HTTP_PROXY -u HTTPS_PROXY -u CYBER_PROXY "
                    + "python3 /usr/local/bin/jarvis-adapter").start();'''
sub(ma, old, new)
sub(ma, 'log("Jarvis adapter starting on 127.0.0.1:4098 (Responses conversion).");',
    'log("Jarvis adapter starting on 127.0.0.1:4098 (Responses conversion, direct/no proxy).");')

# 3) version bump
mf = P/"app/AndroidManifest.xml"
t = mf.read_text(); print([l for l in t.splitlines() if "version" in l])
t = t.replace('android:versionCode="8"', 'android:versionCode="9"')
t = re.sub(r'android:versionName="[^"]*"', 'android:versionName="1.8"', t)
mf.write_text(t)
sub(P/"build.sh", "cyber-yusf-1.7.apk", "cyber-yusf-1.8.apk", cnt=2)

# 4) adapter: heartbeat + retry + direct opener + immediate headers
ad = P/"app/assets/jarvis-adapter.py"
t = ad.read_text()
t = t.replace("import urllib.error\n", "import urllib.error\nimport threading\nimport socket\n")
# direct opener ignoring proxy env
t = t.replace('PLACEHOLDERS = {"", "YOUR_API_KEY", "JARVIS_KEY_IN_ACCESS", "jarvis-adapter"}',
'''PLACEHOLDERS = {"", "YOUR_API_KEY", "JARVIS_KEY_IN_ACCESS", "jarvis-adapter"}
# v1.8: always direct (ignore proxy env); free proxies reset long streams.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))''')

# replace upstream open block with retry helper usage
old_open = '''        try:
            resp = urllib.request.urlopen(upstream_req, timeout=600)
        except urllib.error.HTTPError as e:'''
assert old_open in t
# We restructure: for streaming, headers+heartbeat first, retry inside stream_chat.
# Simpler: keep collect path; streaming path handled before this block.
old_block_start = '''        req_body = build_responses_request(body)
        model = req_body["model"]
        want_stream = bool(body.get("stream"))'''
new_block_start = '''        req_body = build_responses_request(body)
        model = req_body["model"]
        want_stream = bool(body.get("stream"))
        if want_stream:
            # Headers + heartbeat go out immediately so OpenCode/proxychains
            # never see an idle socket while Jarvis thinks (ECONNRESET fix).
            self.stream_chat_retry(req_body, model, body, key)
            return'''
assert old_block_start in t
t = t.replace(old_block_start, new_block_start, 1)
t = t.replace("resp = urllib.request.urlopen(upstream_req, timeout=600)",
              "resp = self.open_upstream(req_body, key)", 1)
t = t.replace('''        if want_stream:
            self.stream_chat(resp, model, body)
        else:
            self.collect_chat(resp, model)''',
'''        self.collect_chat(resp, model)''', 1)

# insert helpers before iter_events
helpers = '''
    def open_upstream(self, req_body, key):
        """POST /responses direct, retry resets/timeouts before any data."""
        last = None
        for attempt in range(4):
            req = urllib.request.Request(
                UPSTREAM + "/responses",
                data=json.dumps(req_body).encode(),
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "User-Agent": UA,
                    "Connection": "close",
                }, method="POST")
            try:
                resp = OPENER.open(req, timeout=600)
                try:
                    resp.fp.raw._sock.setsockopt(
                        socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except Exception:
                    pass
                return resp
            except urllib.error.HTTPError:
                raise
            except Exception as e:
                last = e
                sys.stderr.write(
                    "jarvis-adapter upstream attempt %d failed: %s\\n"
                    % (attempt + 1, e))
                time.sleep(2 * (attempt + 1))
        raise last

    def stream_chat_retry(self, req_body, model, body, key):
        cid = "chatcmpl-jarvis-%d" % int(time.time())
        created = int(time.time())
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        lock = threading.Lock()
        stop = threading.Event()

        def write_raw(data):
            with lock:
                self.wfile.write(data)
                self.wfile.flush()

        def chunk(delta, finish=None, usage=None):
            obj = {"id": cid, "object": "chat.completion.chunk",
                   "created": created, "model": model,
                   "choices": [{"index": 0, "delta": delta,
                                "finish_reason": finish}]}
            if usage is not None:
                obj["usage"] = usage
            write_raw(("data: " + json.dumps(obj, ensure_ascii=False)
                       + "\\n\\n").encode())

        def heartbeat():
            while not stop.wait(5):
                try:
                    write_raw(b": keepalive\\n\\n")
                except Exception:
                    return
        hb = threading.Thread(target=heartbeat, daemon=True)
        try:
            chunk({"role": "assistant", "content": ""})
            hb.start()
            try:
                resp = self.open_upstream(req_body, key)
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                try:
                    msg = json.loads(raw)["error"]["message"]
                except Exception:
                    msg = raw[:300]
                chunk({"content": "[Jarvis error %s: %s]" % (e.code, msg)})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\\n\\n")
                return
            except Exception as e:
                chunk({"content": "[Jarvis connection failed after retries: %s. "
                                  "Check internet and try again.]" % e})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\\n\\n")
                return
            self.stream_events(resp, model, body, chunk, write_raw)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            stop.set()

    def stream_events(self, resp, model, req_body, chunk, write_raw):
        tool_index = {}
        saw_tool = False
        usage = None
        try:
            for event, data in self.iter_events(resp):
                if not isinstance(data, dict):
                    continue
                etype = data.get("type") or event or ""
                if etype == "response.output_text.delta":
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"content": delta})
                elif etype == "response.output_item.added":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        idx = len(tool_index)
                        tool_index[item.get("id") or item.get("call_id")] = idx
                        chunk({"tool_calls": [{
                            "index": idx,
                            "id": item.get("call_id") or item.get("id", ""),
                            "type": "function",
                            "function": {"name": item.get("name", ""),
                                         "arguments": ""}}]})
                elif etype == "response.function_call_arguments.delta":
                    idx = tool_index.get(data.get("item_id"), 0)
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"tool_calls": [{
                            "index": idx,
                            "function": {"arguments": delta}}]})
                elif etype == "response.output_item.done":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        key_id = item.get("id") or item.get("call_id")
                        if key_id not in tool_index:
                            idx = len(tool_index)
                            tool_index[key_id] = idx
                            chunk({"tool_calls": [{
                                "index": idx,
                                "id": item.get("call_id") or item.get("id", ""),
                                "type": "function",
                                "function": {
                                    "name": item.get("name", ""),
                                    "arguments": item.get("arguments", "") or "",
                                }}]})
                elif etype in ("response.completed", "response.incomplete"):
                    u = (data.get("response") or {}).get("usage") or {}
                    if u:
                        usage = {"prompt_tokens": u.get("input_tokens", 0),
                                 "completion_tokens": u.get("output_tokens", 0),
                                 "total_tokens": u.get("total_tokens", 0)}
                elif etype in ("error", "response.failed"):
                    err = data.get("error") or (data.get("response") or {}).get("error") or {}
                    msg = err.get("message", "jarvis error") if isinstance(err, dict) else str(err)
                    chunk({"content": "\\n[Jarvis error: %s]" % msg})
            finish = "tool_calls" if saw_tool else "stop"
            include_usage = bool((req_body.get("stream_options") or {})
                                 .get("include_usage"))
            chunk({}, finish=finish, usage=usage if include_usage else None)
            write_raw(b"data: [DONE]\\n\\n")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                chunk({"content": "\\n[Jarvis stream interrupted: %s]" % e})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\\n\\n")
            except Exception:
                pass
        finally:
            try:
                resp.close()
            except Exception:
                pass

'''
marker = "    # ---- Responses SSE -> Chat Completions ----\n"
assert marker in t
t = t.replace(marker, helpers + marker, 1)
ad.write_text(t)
print("adapter patched", len(t))
print("OK")
