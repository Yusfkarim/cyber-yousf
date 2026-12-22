#!/usr/bin/env python3
"""3.38: session never lost + one thinking card per command.

Root cause (3.37): history was saved ONLY at the end of a turn.
Mid-turn the user message, partial answer, thinking/tool cards
lived only in the WebView DOM (+ job events the UI never
replayed). Tab switch / WebView reload / app restart / fetch
abort therefore showed a blank or old session and the running
work looked stopped (go() also cleared busy on fetch error).
Draft/scroll were never persisted; empty sessions were pruned
automatically on New.

Fix:
- User entry persisted immediately at turn start (job_id tagged,
  recovery reuses it, never duplicates).
- Every turn event recorded into session live_events and saved
  continuously (atomic + .bak); cleared only after the final
  assistant entry is in history.
- Draft + scroll + model persisted via /ui-state (debounced,
  pagehide/visibility), restored on load/reload/restart.
- UI reattaches to the running job: replays events by index,
  polls for new ones, busy stays on; repeated tab/section
  switching (visibility/pageshow/focus) reattaches, never
  clears. hist() never blanks a live DOM.
- No automatic deletion ever: empty-session pruning removed;
  only manual delete in the sessions list removes a session.
- Thinking: at most ONE card per command/step. Cumulative vs
  delta prefix-duplicates ("first." / "first. first.") merge
  into that single card with the single correct text; a repeat
  of the previous command's thinking merges into its card.
  Next command with different reasoning gets its own one card.
  Identical consecutive tool call (same id or same name+input
  step) renders once.
- Job file: atomic + .bak, saved on every card event, events
  restored on load; kill-mid-turn requeues same session/text.
"""
import pathlib, re, shutil

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
C = ROOT / "app/assets/claude-chat.py"
s = C.read_text(encoding="utf-8")
orig = s

def rep(old, new, n=1):
    global s
    assert s.count(old) >= n, "anchor missing: %r" % old[:140]
    s = s.replace(old, new, n)

def repall(old, new):
    global s
    assert old in s, "anchor missing: %r" % old[:140]
    s = s.replace(old, new)

# ---------- version ----------
rep("v3.37</span>", "v3.38</span>")

# ---------- session object: draft/scroll/live ----------
rep('''            "history": hist[-80:],''',
    '''            "history": hist[-1000:],
            "draft": src.get("draft") or "",
            "scroll": src.get("scroll") or 0,
            "live_events": src.get("live_events") or [],
            "live_job_id": src.get("live_job_id"),''')

# ---------- save_store: fsync dir ----------
rep('''        os.replace(tmp, STATE)
    except Exception:
        pass

def _active(store):''',
    '''        os.replace(tmp, STATE)
        try:
            dfd = os.open(os.path.dirname(STATE) or ".", os.O_RDONLY)
            os.fsync(dfd); os.close(dfd)
        except Exception:
            pass
    except Exception:
        pass

def _active(store):''')

# ---------- save_state: no prune, ui/live keys, cap ----------
rep('''        if sess is None:
            # no id -> brand-new session, becomes active; prune other
            # empty unpinned sessions so tapping New cannot pile up
            store["sessions"] = [
                x for x in store["sessions"]
                if x.get("history") or x.get("pinned")]
            sess = _new_session_obj(s)''',
    '''        if sess is None:
            # 3.38: NEVER auto-delete. A session is removed only
            # when yusf deletes it manually in the sessions list.
            sess = _new_session_obj(s)''')
rep('''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path", "model"):
                if k in s:
                    sess[k] = s[k]
            if "history" in s:
                sess["history"] = (s.get("history") or [])[-80:]''',
    '''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path", "model"):
                if k in s:
                    sess[k] = s[k]
            # draft/scroll only from an explicit UI-state write, so
            # a running turn can never clobber a newer draft
            if s.get("_ui_state_write"):
                if "draft" in s:
                    sess["draft"] = s.get("draft") or ""
                if "scroll" in s:
                    sess["scroll"] = s.get("scroll") or 0
            if s.get("_live_write"):
                sess["live_events"] = (s.get("live_events") or [])[-3000:]
                sess["live_job_id"] = s.get("live_job_id")
            if "history" in s:
                sess["history"] = (s.get("history") or [])[-1000:]''')

# ---------- sessions/new: no prune ----------
rep('''        if action == "new":
            store["sessions"] = [
                x for x in store["sessions"]
                if x.get("history") or x.get("pinned")]
            sess = _new_session_obj()''',
    '''        if action == "new":
            # 3.38: manual New keeps every old session (no prune)
            sess = _new_session_obj()''')

# session_action returns draft/scroll/live too (both return sites)
repall('''            out["history"] = _active(store).get("history", [])
            return 200, out''',
    '''            _a = _active(store)
            out["history"] = _a.get("history", [])
            out["draft"] = _a.get("draft") or ""
            out["scroll"] = _a.get("scroll") or 0
            out["active_id"] = _a.get("id")
            out["live_events"] = _a.get("live_events") or []
            return 200, out''')
rep('''        out["history"] = _active(store).get("history", [])
        return 200, out''',
    '''        _a = _active(store)
        out["history"] = _a.get("history", [])
        out["draft"] = _a.get("draft") or ""
        out["scroll"] = _a.get("scroll") or 0
        out["active_id"] = _a.get("id")
        out["live_events"] = _a.get("live_events") or []
        return 200, out''')

# ---------- helper: append once ----------
rep('''def load_state():''',
    '''def _append_once(state, entry):
    """3.38: user entry is persisted at turn start; final save
    must not append it a second time (also after kill/recovery)."""
    hist = state.setdefault("history", [])
    if not any(m.get("id") == entry.get("id") for m in hist):
        hist.append(entry)

def load_state():''')
repall('state.setdefault("history", []).append(user_entry)',
       '_append_once(state, user_entry)')

# ---------- job file: backup + restore events ----------
rep('''        tmp = JOB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, JOB_FILE)
    except Exception:
        pass''',
    '''        tmp = JOB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        try:
            if os.path.exists(JOB_FILE):
                with open(JOB_FILE, "rb") as a, \\
                        open(JOB_FILE + ".bak", "wb") as b:
                    b.write(a.read())
        except Exception:
            pass
        os.replace(tmp, JOB_FILE)
        try:
            dfd = os.open(os.path.dirname(JOB_FILE) or ".",
                          os.O_RDONLY)
            os.fsync(dfd); os.close(dfd)
        except Exception:
            pass
    except Exception:
        pass''')
rep('''def _job_load():
    try:
        with open(JOB_FILE, encoding="utf-8") as f:
            d = json.load(f)''',
    '''def _job_load():
    d = None
    for cand in (JOB_FILE, JOB_FILE + ".bak"):
        try:
            with open(cand, encoding="utf-8") as f:
                d = json.load(f)
            break
        except Exception:
            continue
    try:
        if d is None:
            return
        _job["events"] = d.get("events") or []
        _job["last_events"] = d.get("events") or []''')

# worker: save on every card event, pass job_id
rep('''        def emit(ev):
            with _job_lock:
                _job["events"].append(ev)
                if len(_job["events"]) > 3000:
                    del _job["events"][:1000]
                if time.time() - last_save[0] > 5:
                    last_save[0] = time.time()
                    _job_save_locked()''',
    '''        def emit(ev):
            with _job_lock:
                _job["events"].append(ev)
                if len(_job["events"]) > 3000:
                    del _job["events"][:1000]
                # 3.38: persist continuously - every card event
                # immediately, text deltas at most 0.5s apart
                if ev.get("t") not in ("delta", "think", "ping") \\
                        or time.time() - last_save[0] > 0.5:
                    last_save[0] = time.time()
                    _job_save_locked()''')
rep('''                _run_send_turn(item["text"], emit,
                               item.get("session_id"),
                               item.get("model"))''',
    '''                _run_send_turn(item["text"], emit,
                               item.get("session_id"),
                               item.get("model"),
                               job_id=item.get("id"))''')

# /history + /ui-state
rep('''        elif self.path == "/history":
            s = load_state()
            self._send(200, json.dumps(
                {"history": s.get("history", []),
                 "session_id": s.get("session_id"),
                 "oc_session_id": s.get("oc_session_id"),
                 "model": s.get("model")}, ensure_ascii=False))''',
    '''        elif self.path == "/history":
            s = load_state()
            self._send(200, json.dumps(
                {"history": s.get("history", []),
                 "session_id": s.get("session_id"),
                 "oc_session_id": s.get("oc_session_id"),
                 "active_id": s.get("id"),
                 "draft": s.get("draft") or "",
                 "scroll": s.get("scroll") or 0,
                 "live_events": s.get("live_events") or [],
                 "live_job_id": s.get("live_job_id"),
                 "model": s.get("model")}, ensure_ascii=False))''')
rep('''        if self.path == "/new":''',
    '''        if self.path == "/ui-state":
            # 3.38: draft/scroll persist continuously, atomic via
            # save_state; never touches history or sessions
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            st = load_state_for(d.get("session_id")) or load_state()
            if "draft" in d:
                st["draft"] = str(d.get("draft") or "")[:20000]
            if "scroll" in d:
                try:
                    st["scroll"] = max(0, int(d.get("scroll") or 0))
                except Exception:
                    pass
            st["_ui_state_write"] = True
            save_state(st)
            self._send(200, '{"ok":true}')
            return
        if self.path == "/new":''')

# ---------- _run_send_turn: persist user + live events ----------
rep('''def _run_send_turn(text, emit, session_id=None, model_override=None):
    try:
        state = load_state_for(session_id) or load_state()
        session_id = state.get("id")''',
    '''def _run_send_turn(text, emit, session_id=None, model_override=None,
                   job_id=None):
    try:
        state = load_state_for(session_id) or load_state()
        session_id = state.get("id")
        # 3.38: record every event into the session continuously
        # so tab switch / reload / restart / kill restores the
        # exact cards. Cleared only on done, after the final
        # assistant entry is already saved in history.
        _orig_emit = emit
        _live = list(state.get("live_events") or []) \\
            if job_id and state.get("live_job_id") == job_id else []
        _live_last = [0.0]
        def emit(ev):
            _orig_emit(ev)
            try:
                if ev.get("t") == "ping":
                    return
                if ev.get("t") == "done":
                    state["live_events"] = []
                    state["live_job_id"] = None
                    state["_live_write"] = True
                    save_state(state)
                    return
                _live.append(ev)
                if ev.get("t") not in ("delta", "think") \\
                        or time.time() - _live_last[0] > 0.25:
                    _live_last[0] = time.time()
                    state["live_events"] = list(_live)
                    state["live_job_id"] = job_id
                    state["_live_write"] = True
                    save_state(state)
            except Exception:
                pass''')
rep('''        user_entry = {"id": new_msg_id(), "role": "user",
                      "text": text, "model": model,
                      "ts": int(time.time())}
        emit({"t": "user", "id": user_entry["id"]})''',
    '''        # kill/recovery: same job re-runs - reuse its user entry
        user_entry = None
        if job_id:
            for m in reversed(state.get("history") or []):
                if m.get("job_id") == job_id and \\
                        m.get("role") == "user":
                    user_entry = m
                    break
        if user_entry is None:
            user_entry = {"id": new_msg_id(), "role": "user",
                          "text": text, "model": model,
                          "job_id": job_id,
                          "ts": int(time.time())}
        # 3.38: persist the user message BEFORE the backend runs;
        # a switch/restart/kill mid-turn can never erase it
        _append_once(state, user_entry)
        state["live_events"] = list(_live)
        state["live_job_id"] = job_id
        state["_live_write"] = True
        save_state(state)
        emit({"t": "user", "id": user_entry["id"]})''')

# ================= UI =================
# ---- thinking: one card per command, prefix-duplicate merge ----
rep('''function segAppend(segs,order,id,off,text,replace){
 if(!id){if(!segs.__anon){segs.__anon='';order.push('__anon')}
  segs.__anon+=text;return}
 if(!(id in segs)){segs[id]='';order.push(id)}
 if(replace){segs[id]=text;return}
 const cur=segs[id];
 if(off==null||off>=cur.length){segs[id]=cur+text;return}
 if(off+text.length<=cur.length)return;
 segs[id]=cur+text.slice(cur.length-off)}''',
    '''function dedupeRepeated(t){
 /* 3.38: "first. first." / "first.first." -> "first." ;
    cumulative+delta double-delivery collapses to one text */
 let x=String(t||'');
 for(let guard=0;guard<8;guard++){
  const tr=x.trim();let done=true;
  for(let i=1;i<tr.length;i++){
   const a=tr.slice(0,i).trim(),rest=tr.slice(i).trim();
   if(a&&a===rest){x=a;done=false;break}}
  if(done)break}
 return x}
function segAppend(segs,order,id,off,text,replace){
 text=text||'';
 if(!id){if(!segs.__anon){segs.__anon='';order.push('__anon')}
  /* cumulative anon snapshot replaces, never doubles */
  if(text&&segs.__anon&&text.indexOf(segs.__anon)===0)
   segs.__anon=text;
  else if(!(text&&segs.__anon&&
      segs.__anon.indexOf(text)===0&&text.length<segs.__anon.length))
   segs.__anon+=text;
  return}
 if(!(id in segs)){
  /* 3.38: a NEW part id carrying the cumulative text of an
     existing part (or its prefix) is the SAME step: merge
     into that part, never a second segment/card */
  if(text&&!replace&&(off==null||off===0)){
   for(const k of order){const v=segs[k];
    if(v&&text.indexOf(v)===0){segs[k]=text;return}
    if(v&&v.indexOf(text)===0)return}}
  segs[id]='';order.push(id)}
 if(replace){segs[id]=text;return}
 const cur=segs[id];
 if(off==null||off>=cur.length){
  /* delta that repeats the tail already shown: drop overlap */
  if(off==null&&cur&&text&&cur.slice(-text.length)===text&&
     dedupeRepeated(cur+text)===dedupeRepeated(cur))return;
  segs[id]=cur+text;return}
 if(off+text.length<=cur.length)return;
 segs[id]=cur+text.slice(cur.length-off)}''')

rep('''let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='';''',
    '''let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='',lastThinkBody=null;''')
rep(''' segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=segText(thinkSegs,thinkOrder);
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}''',
    ''' segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=dedupeRepeated(segText(thinkSegs,thinkOrder));
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}''')
rep('''function thinkDone(){if(thinkBody){
 thinkBody.querySelector('.ttext').textContent=thinkText;
 const norm=thinkText.trim();
 if(norm&&norm===lastThinkText&&thinkBody._wrap){
  /* 3.37: identical duplicate thinking card: keep one only */
  thinkBody._wrap.remove();
 }else{
  if(norm)lastThinkText=norm;
  if(thinkBody._wrap)thinkBody._wrap.classList.add('done')}
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}}''',
    '''function thinkDone(){if(thinkBody){
 thinkText=dedupeRepeated(thinkText);
 thinkBody.querySelector('.ttext').textContent=thinkText;
 const norm=thinkText.trim();
 const last=(lastThinkText||'').trim();
 /* 3.38: ONE thinking card per command. A repeat / prefix /
    cumulative variant of the previous command thinking merges
    into that card; different reasoning (next command) keeps
    its own single card. */
 if(norm&&last&&thinkBody._wrap&&
    (norm===last||norm.indexOf(last)===0||
     last.indexOf(norm)===0)){
  const merged=dedupeRepeated(
   norm.length>=last.length?norm:last);
  if(lastThinkBody)lastThinkBody.querySelector('.ttext')
   .textContent=merged;
  lastThinkText=merged;
  thinkBody._wrap.remove();
 }else if(!norm&&thinkBody._wrap){
  thinkBody._wrap.remove();
 }else{
  if(norm){lastThinkText=norm;lastThinkBody=thinkBody}
  if(thinkBody._wrap)thinkBody._wrap.classList.add('done')}
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}}''')

# ---- tool: identical consecutive step renders once ----
rep('''function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id])return toolBlocks[id];''',
    '''let lastToolSig='',lastToolId=null;
function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id])return toolBlocks[id];
 /* 3.38: same step re-delivered under a new id (identical
    name+input, consecutive) reuses the one card */
 const sig=name+'|'+String(input||'');
 if(input&&sig===lastToolSig&&lastToolId&&toolBlocks[lastToolId]){
  toolBlocks[id]=toolBlocks[lastToolId];
  return toolBlocks[id]}
 if(input){lastToolSig=sig;lastToolId=id}''')

# ---- draft/scroll persistence + reattach machinery ----
rep('''async function go(){''',
    '''/* 3.38: session never lost. Draft/scroll saved continuously,
   restored on reload/restart; running job reattaches by event
   index; tab/section switching never clears anything. */
let activeSessionId=null,streamingActive=false,jobAttached=false;
let replaySeen={},turnCtx=null;
function saveUiState(){
 try{const body=JSON.stringify({session_id:activeSessionId,
  draft:inp.value,scroll:term.scrollTop});
  if(navigator.sendBeacon)navigator.sendBeacon('/ui-state',
   new Blob([body],{type:'application/json'}));
  else fetch('/ui-state',{method:'POST',keepalive:true,
   headers:{'Content-Type':'application/json'},body})}
 catch(e){}}
let uiSaveTimer=null;
function saveUiSoon(){if(uiSaveTimer)clearTimeout(uiSaveTimer);
 uiSaveTimer=setTimeout(saveUiState,350)}
inp.addEventListener('input',saveUiSoon);
term.addEventListener('scroll',saveUiSoon,{passive:true});
document.addEventListener('visibilitychange',()=>{
 if(document.visibilityState==='hidden')saveUiState();
 else jobRecover()});
window.addEventListener('pagehide',saveUiState);
window.addEventListener('pageshow',()=>jobRecover());
window.addEventListener('focus',()=>jobRecover());
function resetTurnCtx(revBtn){
 turnCtx={cur:null,acc:'',segs:{},order:[],revBtn:revBtn||null};
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null}
function ctxEnsure(){if(!turnCtx)resetTurnCtx(null);
 if(!turnCtx.cur)turnCtx.cur=line('asst streaming','\\u25cf','');
 return turnCtx.cur}
function ctxFinish(){if(turnCtx&&turnCtx.cur){
 turnCtx.cur.innerHTML=fmt(turnCtx.acc);
 if(turnCtx.cur._wrap){turnCtx.cur._wrap.classList
  .remove('streaming');addCopyBtn(turnCtx.cur._wrap,turnCtx.acc)}}}
function ctxClearSeg(){if(turnCtx){turnCtx.cur=null;turnCtx.acc='';
 turnCtx.segs={};turnCtx.order=[]}}
function handleEv(ev){
 if(!turnCtx)resetTurnCtx(null);
 const revBtn=turnCtx.revBtn;
 if(ev.t==='user'&&ev.id&&revBtn){revBtn.dataset.id=ev.id;
  revBtn.disabled=false}
 else if(ev.t==='think'){thinkDelta(ev.text||'',ev.id,ev.off,
  ev.replace)}
 else if(ev.t==='delta'){thinkDone();
  segAppend(turnCtx.segs,turnCtx.order,ev.id,ev.off,
   ev.text||'',ev.replace);
  turnCtx.acc=dedupeRepeated(segText(turnCtx.segs,turnCtx.order));
  ctxEnsure().innerHTML=fmt(turnCtx.acc);scrollEnd()}
 else if(ev.t==='tool'){thinkDone();ctxFinish();
  toolBlock(ev.id,ev.name,ev.input);ctxClearSeg()}
 else if(ev.t==='tool_input'){toolInput(ev.id,ev.text||'',ev.replace)}
 else if(ev.t==='tool_input_done'){}
 else if(ev.t==='tool_output'){toolOutput(ev.id,ev.text||'',false)}
 else if(ev.t==='tool_result'){thinkDone();
  if(ev.text)toolOutput(ev.id,ev.text,ev.is_error);
  else if(ev.is_error)toolOutput(ev.id,'',true);
  toolDone(ev.id,ev.is_error);ctxFinish();ctxClearSeg()}
 else if(ev.t==='question'){thinkDone();ctxFinish();
  questionCard(ev.id,ev.questions,'oc');ctxClearSeg()}
 else if(ev.t==='permission'){thinkDone();permissionCard(ev)}
 else if(ev.t==='question_done'){}
 else if(ev.t==='step'){if(ev.text)line('step','','',
  '<span class="stepic">'+ICON.info+'</span><span dir="auto">'+
  esc(ev.text)+'</span>')}
 else if(ev.t==='error'){thinkDone();ctxFinish();ctxClearSeg();
  line('err','\\u25cf',ev.text);
  if(ev.restore_input&&!inp.value)inp.value=ev.restore_input}
 else if(ev.t==='vpn_alert'){thinkDone();ctxFinish();ctxClearSeg();
  stopSpin();setBusy(false);vpnCard(ev);
  if(ev.restore_input){inp.value=ev.restore_input;
   inp.style.height='auto'}}
 else if(ev.t==='queued'){status.textContent=
  '\\u0644\\u06d5 \\u0695\\u06cc\\u0632\\u062f\\u0627\\u06cc\\u06d5 ('+ev.pos+')'}
 else if(ev.t==='notice'){thinkDone();line('sys','\\u273b',ev.text);
  if(ev.restore_input&&!inp.value)inp.value=ev.restore_input}
 else if(ev.t==='system'&&ev.model){status.textContent=ev.model;
  var hm=document.getElementById('hdr-model');
  hm.textContent=ev.model;hm.title=ev.model}
 else if(ev.t==='wait'){status.textContent=ev.text}
 else if(ev.t==='done'){thinkDone();stopSpin()}
}
function replayEvents(events,source){
 const from=replaySeen[source]||0;
 (events||[]).forEach((ev,i)=>{if(i>=from)handleEv(ev)});
 replaySeen[source]=(events||[]).length}
async function go(){''')

# go(): use shared ctx + handleEv; busy survives fetch abort
rep(''' setBusy(true);
 inp.value='';inp.style.height='auto';
 const revBtn=userLine({text:text});
 status.textContent=curModel||'…';startSpin();
 let cur=null,acc='',accSegs={},accOrder=[];lastThinkText='';
 const ensure=()=>{if(!cur){cur=line('asst streaming','●','')}return cur};
 const finishSeg=()=>{if(cur){cur.innerHTML=fmt(acc);if(cur._wrap){cur._wrap.classList.remove('streaming');addCopyBtn(cur._wrap,acc)}}};''',
    ''' setBusy(true);streamingActive=true;
 inp.value='';inp.style.height='auto';saveUiState();
 const revBtn=userLine({text:text});
 status.textContent=curModel||'…';startSpin();
 resetTurnCtx(revBtn);''')
s2 = re.sub(r"    if\(ev\.t==='user'&&ev\.id\).*?else if\(ev\.t==='done'\)\{thinkDone\(\);stopSpin\(\)\}\n",
            "    handleEv(ev)\n", s, flags=re.S)
assert s2 != s, "go event chain anchor missing"
s = s2
s2 = re.sub(r"  thinkDone\(\);finishSeg\(\)\}\n catch\(e\)\{thinkDone\(\);finishSeg\(\);\n   status\.textContent='[^']*';\n   jobRecover\(\)\}\n setBusy\(false\);stopSpin\(\);",
    "  thinkDone();ctxFinish()}\n"
    " catch(e){/* 3.38: fetch abort (tab switch/reload) never\n"
    "   stops work and never clears the session: reattach */\n"
    "   streamingActive=false;await jobRecover();\n"
    "   if(jobAttached){scrollEnd();return}}\n"
    " streamingActive=false;\n"
    " if(!jobAttached)setBusy(false);\n"
    " stopSpin();", s)
assert s2 != s, "go tail anchor missing"
s = s2

# ---- hist(): restore exact, never blank a live session ----
rep('''function renderHist(hist){
 chat.innerHTML='';''',
    '''function renderHist(hist){
 /* 3.38: fresh render of a stored session only; callers guard
    against blanking a live turn. Draft is never touched here. */
 for(const k in toolBlocks)delete toolBlocks[k];
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[];
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;
 replaySeen={};turnCtx=null;
 chat.innerHTML='';''')
rep('''async function hist(){try{const r=await fetch('/history');const j=await r.json();
 renderHist(j.history||[])}catch(e){}}''',
    '''async function hist(){try{const r=await fetch('/history');
 const j=await r.json();
 if(j.active_id)activeSessionId=j.active_id;
 /* never blank: empty/short history while work is live or the
    DOM already shows a session means keep what is on screen */
 if(busy||streamingActive||jobAttached)return j;
 if(!(j.history||[]).length&&chat.children.length&&
    !(j.live_events||[]).length)return j;
 renderHist(j.history||[]);
 if(j.model&&typeof setCurModel==='function')setCurModel(j.model);
 if(j.draft&&!inp.value){inp.value=j.draft;
  inp.dispatchEvent(new Event('input'))}
 if(j.live_events&&j.live_events.length){
  resetTurnCtx(null);setBusy(true);
  replayEvents(j.live_events,'live:'+(j.live_job_id||'x'));
  status.textContent='Claude هێشتا کار دەکات…';startSpin()}
 else if(j.scroll){term.scrollTop=j.scroll}
 return j}catch(e){return null}}''')

# ---- jobRecover: replay + poll, idempotent reattach ----
_job_recover_js = '''async function jobRecover(){
 if(streamingActive||jobAttached)return;
 try{const r=await fetch('/job');const j=await r.json();
  if(j.pending_sessions&&j.pending_sessions.length&&!inp.value){
   inp.value='\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5'}
  if(j.status!=='running')return;
  /* 3.38: reattach to the SAME running turn: replay every
     event not yet shown, then poll for new ones. Repeated
     tab/section switching lands here and changes nothing. */
  jobAttached=true;setBusy(true);startSpin();
  status.textContent='Claude \\u0647\\u06ce\\u0634\\u062a\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026';
  if(!turnCtx)resetTurnCtx(null);
  const src='job:'+(j.current_id||'x');
  replayEvents(j.events||[],src);
  let seen=(j.events||[]).length;
  const iv=setInterval(async()=>{
   try{const r2=await fetch('/job?since='+seen);
    const j2=await r2.json();
    if(j2.events&&j2.events.length){
     j2.events.forEach(ev=>handleEv(ev));
     seen+=j2.events.length}
    if(j2.status!=='running'){clearInterval(iv);
     jobAttached=false;thinkDone();ctxFinish();
     setBusy(false);stopSpin();
     const keepDraft=inp.value;
     await hist();
     if(keepDraft&&!inp.value)inp.value=keepDraft;
     status.textContent='\\u0626\\u0627\\u0645\\u0627\\u062f\\u06d5\\u06cc\\u06d5 \\u2713';scrollEnd()}}
   catch(e){/* keep polling: work continues in background */}},1200);
 }catch(e){}}
'''
s2 = re.sub(r"async function jobRecover\(\).*?catch\(e\)\{\}\}\n",
            lambda m: _job_recover_js, s, flags=re.S)
assert s2 != s, "jobRecover anchor missing"
s = s2

# sessions open/new/delete: restore draft of opened session
rep('''    const j=await act('open',{id:r.id},true);
    if(j){renderHist(j.history||[]);closeSess()}}''',
    '''    const j=await act('open',{id:r.id},true);
    if(j){renderHist(j.history||[]);
     if(j.active_id)activeSessionId=j.active_id;
     inp.value=j.draft||'';
     if(j.live_events&&j.live_events.length){
      resetTurnCtx(null);replayEvents(j.live_events,'live:open')}
     closeSess()}}''')
rep('''    const j=await act('delete',{id:r.id},true);
    if(j&&tab==='claude'&&wasActive)renderHist(j.history||[])};''',
    '''    const j=await act('delete',{id:r.id},true);
    if(j&&tab==='claude'&&wasActive){renderHist(j.history||[]);
     inp.value=j.draft||''}};''')

assert s != orig
shutil.copy2(C, str(C) + ".bak-3.37")
C.write_text(s, encoding="utf-8")
print("PATCH 3.38 OK", len(orig), "->", len(s))

# ---- manifest / build.sh / README / MainActivity ----
man = ROOT / "app/AndroidManifest.xml"
m = man.read_text(encoding="utf-8")
assert 'versionCode="58"' in m and 'versionName="3.37"' in m
shutil.copy2(man, str(man) + ".bak-3.37")
man.write_text(m.replace('versionCode="58"', 'versionCode="59"')
               .replace('versionName="3.37"', 'versionName="3.38"'),
               encoding="utf-8")
b = ROOT / "build.sh"
bt = b.read_text(encoding="utf-8")
assert "cyber-yousf-3.37.apk" in bt
shutil.copy2(b, str(b) + ".bak-3.37")
b.write_text(bt.replace("cyber-yousf-3.37.apk",
                        "cyber-yousf-3.38.apk"), encoding="utf-8")
r = ROOT / "README.md"
rt = r.read_text(encoding="utf-8")
if "## v3.38" not in rt:
    note = ("## v3.38 (2026-12-22) - session never lost\n\n"
            "- Claude session/transcript/draft/model/scroll persist "
            "continuously (atomic + backup) and restore exactly "
            "after tab/section switching, WebView reload, app "
            "restart and process kill; running work reattaches, "
            "never stops on switch. Sessions are deleted only "
            "manually. One thinking card per command "
            "(cumulative/delta duplicates merged).\n\n")
    i = rt.find("## v3.37")
    rt = rt[:i] + note + rt[i:] if i >= 0 else note + rt
    r.write_text(rt, encoding="utf-8")
j = ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java"
jt = j.read_text(encoding="utf-8")
assert "onRenderProcessGone" not in jt
shutil.copy2(j, str(j) + ".bak-3.37")
jt = jt.replace('''    protected void onResume() {
        super.onResume();
        startKeepAlive();''',
    '''    protected void onResume() {
        super.onResume();
        // 3.38: resume never reloads/clears the Claude WebView;
        // the page reattaches to its persisted session itself
        try {
            if (claudeWebView != null) claudeWebView.onResume();
        } catch (Exception ignored) { }
        startKeepAlive();''', 1)
jt = jt.replace('''        claudeWebView.setWebChromeClient(new WebChromeClient());''',
    '''        claudeWebView.setWebViewClient(new WebViewClient() { /* 3.38c: renderer-gone lives on WebViewClient */
            @Override
            public boolean onRenderProcessGone(WebView view,
                    android.webkit.RenderProcessGoneDetail detail) {
                // 3.38: renderer death (tab switch / memory) must
                // not erase the session: reload the chat page,
                // which rehydrates transcript+draft+live work
                // from disk and reattaches to the running job
                log("Claude WebView renderer gone - reloading "
                        + "persisted session (3.38)");
                claudePendingUrl = null;
                loadClaudeWhenReady("http://127.0.0.1:"
                        + CLAUDE_CHAT_PORT + "/?lang=" + appLang,
                        CLAUDE_CHAT_PORT, "/health",
                        "Claude \\u062f\\u06d5\\u0633\\u062a \\u067e\\u06ce "
                        + "\\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026");
                return true;
            }
        });''', 1)
j.write_text(jt, encoding="utf-8")
print("PATCH 3.38 ALL OK")
