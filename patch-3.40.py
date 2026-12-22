#!/usr/bin/env python3
"""3.40: stop button really stops, on every path.

Root cause (3.39 screenshot): stop set a flag, but the queue was
never cleared, so a queued turn auto-started right after the
stopped one (stopped label, then a fresh thinking card + spinner).
_run_send_turn and run_turn also reset stopped=False at start, so a
stop pressed while queued / between recovery attempts was erased.
Custom-provider retries slept and retried after stop, and the
OpenCode bridge blocked up to 10s on abort + 30s on final reconcile
before emitting done, so the UI spinner kept spinning.
Fix: /stop clears this session queue, records the stopped job id
(never reset for that job), kills proc group TERM->KILL, closes
provider socket, aborts OpenCode in a thread, emits stopped event;
retries/recovery check stopped; UI ends busy immediately on
stopped, ignores late events from the stopped turn, input ready.
"""
import pathlib

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p = ROOT / "app/assets/claude-chat.py"
c = p.read_text(encoding="utf-8")

def rep(old, new, n=1):
    global c
    assert c.count(old) == n, (old[:90], c.count(old))
    c = c.replace(old, new)

rep('_current = {"proc": None, "stopped": False, "oc_session": None,\n            "resp": None}',
    '_current = {"proc": None, "stopped": False, "oc_session": None,\n            "resp": None, "stopped_job": None}  # 3.40')

# --- bridge: abort in thread, no 30s reconcile after stop ---
rep('''        if _current["stopped"]:
            try:
                oc_request("/session/%s/abort" % sid, {}, timeout=10)
            except Exception:
                pass
            break''',
    '''        if _current["stopped"]:
            abort_oc()  # 3.40: never block the turn on abort
            break''')
rep('''    try:
        _, msgs = oc_request("/session/%s/message" % sid, timeout=30)''',
    '''    try:
        # 3.40: after stop, done must emit now, not after a fetch
        _, msgs = (None, []) if _current["stopped"] else \\
            oc_request("/session/%s/message" % sid, timeout=30)''')

# --- custom retry: stop wins over retry/sleep ---
rep('''    for attempt in range(4):
        try:
            return custom_turn(text, prov, cmodel, state, emit)''',
    '''    for attempt in range(4):
        if _current["stopped"]:  # 3.40
            return ""
        try:
            return custom_turn(text, prov, cmodel, state, emit)''')
rep('''            emit({"t": "wait", "text":
                  "\\u067e\\u06d5\\u06cc\\u0648\\u06d5\\u0646\\u062f\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u067e\\u0686\\u0695\\u0627\\u060c \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645\\u2026"})
            time.sleep(3 * (attempt + 1))
        except Exception as e:''',
    '''            if _current["stopped"]:  # 3.40
                return ""
            emit({"t": "wait", "text":
                  "\\u067e\\u06d5\\u06cc\\u0648\\u06d5\\u0646\\u062f\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u067e\\u0686\\u0695\\u0627\\u060c \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645\\u2026"})
            time.sleep(3 * (attempt + 1))
        except Exception as e:''')

# --- _request_stop after _job_public ---
rep('''def _custom_turn_retry(text, prov, cmodel, state, emit):''',
    '''def _request_stop():
    """3.40: stop the running turn AND clear this session queue.

    Records the stopped job id so its own start/recovery code can
    never reset the flag; a later new message is a different job
    and runs normally. Partial answer/session are untouched."""
    with _job_lock:
        cur = _job["current"] or {}
        sid = cur.get("session_id")
        before = len(_job["queue"])
        if sid:
            _job["queue"] = [q for q in _job["queue"]
                             if q.get("session_id") != sid]
        else:
            _job["queue"] = []
        cleared = before - len(_job["queue"])
        _current["stopped"] = True
        _current["stopped_job"] = cur.get("id")
        if _job["status"] == "running":
            _job["events"].append({"t": "stopped"})
        _job_save_locked()
    resp = _current.get("resp")
    if resp is not None:
        try:
            resp.fp.raw._sock.shutdown(2)
        except Exception:
            pass
        try:
            resp.close()
        except Exception:
            pass
    proc = _current.get("proc")
    if proc is not None:
        def _kill():
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            time.sleep(2)
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        threading.Thread(target=_kill, daemon=True).start()
    oc_sid = _current.get("oc_session")
    if oc_sid:
        threading.Thread(target=lambda: _oc_abort(oc_sid),
                         daemon=True).start()
    return cleared

def _custom_turn_retry(text, prov, cmodel, state, emit):''')

# --- /stop handler uses it ---
import re
start = c.index('        if self.path == "/stop":')
end = c.index('        if self.path == "/queue":')
c = c[:start] + '''        if self.path == "/stop":
            cleared = _request_stop()  # 3.40
            self._send(200, json.dumps(
                {"ok": True, "cleared_queue": cleared}))
            return
''' + c[end:]

# --- stopped job never starts; flag reset only for a new job ---
rep('''        model = model_override or state.get("model") or "gpt-6.1-sol"''',
    '''        if job_id and _current.get("stopped_job") == job_id:
            # 3.40: stop was pressed for THIS job before it ran
            emit({"t": "error", "text": "\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627 \\u25a0"})
            emit({"t": "done", "model": model_override})
            return
        model = model_override or state.get("model") or "gpt-6.1-sol"''')
rep('''        _current["stopped"] = False
        _current["resp"] = None''',
    '''        if _current.get("stopped_job") != job_id:
            _current["stopped"] = False  # 3.40: new job only
            _current["stopped_job"] = None
        _current["resp"] = None''')
rep('''            _current["stopped"] = False
            proc = subprocess.Popen(''',
    '''            # 3.40: never erase a stop between recovery attempts
            proc = subprocess.Popen(''')

# --- UI: stopped ends busy now; late events ignored ---
rep("""let stopping=false;
function setBusy(v){busy=v;stopping=false;""",
    """let stopping=false,turnStopped=false;/*3.40*/
function setBusy(v){busy=v;stopping=false;""")
rep("""function stopReq(){if(!busy||stopping)return;stopping=true;
 send.classList.add('stopping');send.innerHTML=ICON.spin;
 send.title=L.stopping||'\\u2026';
 status.textContent=L.stopping||'\\u2026';
 fetch('/stop',{method:'POST'}).catch(()=>{})}""",
    """function stopReq(){if(!busy||stopping)return;stopping=true;
 turnStopped=true;thinkDone();ctxFinish();stopSpin();
 send.classList.add('stopping');send.innerHTML=ICON.spin;
 send.title=L.stopping||'\\u2026';
 status.textContent=L.stopping||'\\u2026';
 fetch('/stop',{method:'POST'}).then(()=>{
  setBusy(false);stopSpin();
  status.textContent=L.stopped||'\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627';
  inp.focus()}).catch(()=>{setBusy(false);stopSpin()})}""")
rep("""function handleEv(ev){
 if(!turnCtx)resetTurnCtx(null);""",
    """function handleEv(ev){
 if(turnStopped&&['think','delta','tool','tool_input',
  'tool_output','tool_result','wait'].includes(ev.t))return;
 if(!turnCtx)resetTurnCtx(null);""")
rep(""" else if(ev.t==='done'){thinkDone();stopSpin()}""",
    """ else if(ev.t==='stopped'){turnStopped=true;thinkDone();
  ctxFinish();stopSpin();setBusy(false);
  status.textContent=L.stopped||'\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627'}
 else if(ev.t==='done'){thinkDone();stopSpin();
  if(turnStopped)setBusy(false)}""")
rep(""" setBusy(true);streamingActive=true;""",
    """ turnStopped=false;setBusy(true);streamingActive=true;""")
rep("""  jobAttached=true;setBusy(true);startSpin();""",
    """  jobAttached=true;turnStopped=false;setBusy(true);startSpin();""")

rep('v3.39</span>', 'v3.40</span>')
rep('claude-chat 3.37 on', 'claude-chat 3.40 on')
p.write_text(c, encoding="utf-8")

m = ROOT / "app/AndroidManifest.xml"
x = m.read_text()
assert 'versionName="3.39"' in x and 'versionCode="60"' in x
m.write_text(x.replace('versionName="3.39"', 'versionName="3.40"')
              .replace('versionCode="60"', 'versionCode="61"'))
b = ROOT / "build.sh"
y = b.read_text()
assert "cyber-yousf-3.39.apk" in y
b.write_text(y.replace("cyber-yousf-3.39.apk", "cyber-yousf-3.40.apk"))
print("patch 3.40 applied")
