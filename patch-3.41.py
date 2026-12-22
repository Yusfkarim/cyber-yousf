#!/usr/bin/env python3
"""3.41: one closed thinking card per turn + no-progress watchdog.

Root cause (phone screenshot): bash done, then FOUR open empty
thinking cards, spinner stuck ~15 min on opencode/deepseek.
1. 3.39 made thinkCard() open by default.
2. thinkVisible() only trimmed whitespace/zero-width, so
   punctuation/newline-only reasoning made an empty-looking card.
3. thinkDone() finalized one card per step; a long turn piled up
   many cards.
4. bridge watchdog keyed on last_activity, refreshed by EVERY SSE
   event incl. empty reasoning, and silence never aborted, so a
   busy-but-no-progress model spun forever.
Fix: closed by default (tap toggles), letter/digit required,
ONE card per turn (steps append with separator), empty .think
pruned on restore/replay, punct-only think never stored/replayed.
Watchdog: last_progress only on meaningful progress (delta/think
with letter/digit, tool start/output/result, question/permission,
step with text); no progress >180s (CYBER_NO_PROGRESS_S) with no
tool running and not awaiting the user -> abort_oc, named Kurdish
stuck cause (not a limit), input restored. Genuine retry-limit
still takes the VPN path. Running tool exempts (long bash safe).
"""
import pathlib

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p = ROOT / "app/assets/claude-chat.py"
c = p.read_text(encoding="utf-8")

def rep(old, new, n=1):
    global c
    assert c.count(old) == n, (old[:90], c.count(old))
    c = c.replace(old, new)

# ============ backend: bridge no-progress watchdog ============
rep('''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0,
              "turn_start": time.time()}''',
    '''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0,
              "turn_start": time.time(),
              # 3.41: progress = meaningful work only; empty
              # reasoning/status events must not keep it alive
              "last_progress": time.time(), "stuck": False,
              "awaiting": False}
    try:
        NO_PROGRESS = float(os.environ.get(
            "CYBER_NO_PROGRESS_S") or 180)
    except Exception:
        NO_PROGRESS = 180.0
    if NO_PROGRESS <= 0:
        NO_PROGRESS = 180.0
    running_tools = set()  # 3.41: tool ids currently running
    def _progress():
        result["last_progress"] = time.time()''')

# meaningful delta/think chunks only
rep('''            chunk = full[len(prev):]
            p["seen"] = full''',
    '''            chunk = full[len(prev):]
            p["seen"] = full
            if any(ch.isalnum() for ch in chunk):
                _progress()  # 3.41''')
rep('''            p["seen"] = full
            p["delta_acc"] = full''',
    '''            p["seen"] = full
            p["delta_acc"] = full
            if any(ch.isalnum() for ch in full):
                _progress()  # 3.41''')

# tool start/output/result = progress; track running ids
rep('''        status = st.get("status") or ""
        name = part.get("tool") or "tool"''',
    '''        status = st.get("status") or ""
        name = part.get("tool") or "tool"
        # 3.41: a running tool exempts the no-progress watchdog;
        # a long bash must never be killed by it
        if status in ("running", "pending"):
            if pid not in running_tools:
                running_tools.add(pid)
                _progress()
        elif status in ("completed", "error"):
            running_tools.discard(pid)
            _progress()''')
rep('''            emit({"t": "tool_input", "id": pid, "text": inp,
                  "replace": True})''',
    '''            emit({"t": "tool_input", "id": pid, "text": inp,
                  "replace": True})
            _progress()  # 3.41''')
rep('''                emit({"t": "tool_output", "id": pid,
                      "text": redact(live_out[len(prev):])[:6000]})''',
    '''                emit({"t": "tool_output", "id": pid,
                      "text": redact(live_out[len(prev):])[:6000]})
                _progress()  # 3.41''')

# step with text = progress (patch/retry/compaction/subtask/agent)
rep('''                step_seen.add(pid)
                if ptype == "patch":''',
    '''                step_seen.add(pid)
                _progress()  # 3.41: step with text
                if ptype == "patch":''')

# question/permission: progress + awaiting user exempts watchdog
rep('''        elif typ in ("question.asked", "question.v2.asked"):
            if props.get("sessionID") in (None, sid):''',
    '''        elif typ in ("question.asked", "question.v2.asked"):
            if props.get("sessionID") in (None, sid):
                result["awaiting"] = True  # 3.41
                _progress()''')
rep('''        elif typ in ("question.replied", "question.rejected",
                     "question.v2.replied", "question.v2.rejected"):''',
    '''        elif typ in ("question.replied", "question.rejected",
                     "question.v2.replied", "question.v2.rejected"):
            result["awaiting"] = False  # 3.41
            _progress()''')
rep('''        elif typ in ("permission.asked", "permission.v2.asked"):
            if props.get("sessionID") in (None, sid):''',
    '''        elif typ in ("permission.asked", "permission.v2.asked"):
            if props.get("sessionID") in (None, sid):
                result["awaiting"] = True  # 3.41
                _progress()''')
# permission replied event (if the backend sends one)
rep('''        elif typ == "session.idle":''',
    '''        elif typ in ("permission.replied", "permission.v2.replied",
                     "permission.rejected"):
            result["awaiting"] = False  # 3.41
            _progress()
        elif typ == "session.idle":''')

# watchdog in the wait loop: independent of last_activity, so
# empty reasoning events arriving forever cannot keep it alive
rep('''        if _current["stopped"]:
            abort_oc()  # 3.40: never block the turn on abort
            break
        idle = time.time() - result["last_activity"]''',
    '''        if _current["stopped"]:
            abort_oc()  # 3.40: never block the turn on abort
            break
        # 3.41 no-progress watchdog: >180s without meaningful
        # progress, no tool running, not awaiting the user ->
        # end the turn with a named cause. A genuine retry-limit
        # keeps the VPN path; a completed message ends normally.
        if (time.time() - result["last_progress"] > NO_PROGRESS
                and not running_tools and not result["awaiting"]):
            _limit = None
            _terminal = False
            try:
                _, _sts2 = oc_request("/session/status", timeout=5)
                _sv2 = ((_sts2 or {}).get(sid)
                        if isinstance(_sts2, dict) else None)
                if (isinstance(_sv2, dict)
                        and _sv2.get("type") == "retry"):
                    _m2 = str(_sv2.get("message") or "")
                    _c2 = (_sv2.get("statusCode")
                           or _sv2.get("status") or 0)
                    if is_genuine_oc_limit(
                            _m2, _c2,
                            str(_sv2.get("name") or "")):
                        _limit = (_m2 or "rate limit",
                                  int(_c2 or 0))
                if _limit is None:
                    _, _msgs3 = oc_request(
                        "/session/%s/message" % sid, timeout=5)
                    for _mm3 in _msgs3 or []:
                        _info3 = _mm3.get("info") or {}
                        if _info3.get("role") != "assistant":
                            continue
                        _cr3 = (((_info3.get("time") or {})
                                 .get("created") or 0) / 1000.0)
                        if _cr3 and _cr3 < result["turn_start"] - 5:
                            continue
                        if _info3.get("id") == prev_assistant_id:
                            continue
                        if _info3.get("error"):
                            _m3, _n3, _s3 = extract_oc_error(
                                _info3["error"])
                            result["error"] = redact(_m3)[:1500]
                            result["error_name"] = _n3
                            result["error_status"] = _s3
                            _terminal = True
                            break
                        if ((_info3.get("time") or {})
                                .get("completed")
                                or _info3.get("finish")):
                            _terminal = True
                            break
            except Exception:
                pass
            if not _terminal:
                abort_oc()
                if _limit:
                    result["error"] = redact(_limit[0])[:1500]
                    result["error_status"] = _limit[1]
                else:
                    result["stuck"] = True
                    state["_last_error_kind"] = "stuck"
                    result["error"] = (
                        "OpenCode model stuck: no progress "
                        "for %ds" % int(NO_PROGRESS))
            break
        idle = time.time() - result["last_activity"]''')

# stuck: no slow reconcile, no raw English error (caller names it)
rep('''        _, msgs = (None, []) if _current["stopped"] else \\''',
    '''        _, msgs = (None, []) if (_current["stopped"]
                                 or result.get("stuck")) else \\''')
rep('''    if (not result["error"] or str(result["error"]).startswith(
            "OpenCode returned")) and not _current["stopped"]:''',
    '''    if (not result["error"] or str(result["error"]).startswith(
            "OpenCode returned")) and not _current["stopped"] \\
            and not result.get("stuck"):  # 3.41''')
rep('''        if classify_limit(result["error"]) != "rollover" and \\
                not is_genuine_oc_limit(result["error"],
                                        result.get("error_status") or 0,
                                        result.get("error_name") or "") and \\
                not result["error"].startswith("OpenCode returned"):''',
    '''        if classify_limit(result["error"]) != "rollover" and \\
                not is_genuine_oc_limit(result["error"],
                                        result.get("error_status") or 0,
                                        result.get("error_name") or "") and \\
                not result.get("stuck") and \\
                not result["error"].startswith("OpenCode returned"):''')

# ============ storage: punct-only think never stored/replayed ============
rep('''                if ev.get("t") == "think" and ev.get("text") \\
                        and ev["text"].strip(" \\t\\r\\n\\u200b\\ufeff"):''',
    '''                if ev.get("t") == "think" and ev.get("text") \\
                        and any(ch.isalnum()
                                for ch in ev["text"]):  # 3.41''')
rep('''                    t = ev["text"]
                    cur = _cards["think"]
                    if cur and t.startswith(cur):
                        _cards["think"] = t
                    elif not (cur and cur.startswith(t)):
                        _cards["think"] = cur + t''',
    '''                    t = ev["text"]
                    cur = _cards["think"]
                    if cur and t.startswith(cur):
                        _cards["think"] = t
                    elif not (cur and cur.startswith(t)):
                        # 3.41: new step appends with a separator
                        # into the ONE stored thinking text
                        if (cur and ev.get("id")
                                and _cards.get("think_id")
                                and ev["id"] != _cards["think_id"]
                                and not cur.endswith("\\n")):
                            cur += "\\n\\n\\u2014\\n\\n"
                        _cards["think"] = cur + t
                    if ev.get("id"):
                        _cards["think_id"] = ev["id"]''')
rep('''                            if _cards["think"].strip():
                                m["think"] = _cards["think"]''',
    '''                            if any(ch.isalnum() for ch in
                                   _cards["think"]):  # 3.41
                                m["think"] = _cards["think"]''')
rep('''                if not (ev.get("t") == "think"
                        and not (ev.get("text") or "").strip()):
                    _live.append(ev)  # 3.39: no empty-think replay''',
    '''                if not (ev.get("t") == "think" and not any(
                        ch.isalnum()
                        for ch in (ev.get("text") or ""))):
                    _live.append(ev)  # 3.41: no empty-think replay''')

# ============ caller: stuck -> named Kurdish cause, no VPN ============
rep('''            if _current["stopped"]:
                emit({"t": "error", "text": "\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627 \\u25a0"})
            elif not reply and oc_kind in ("kill", "empty"):''',
    '''            if _current["stopped"]:
                emit({"t": "error", "text": "\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627 \\u25a0"})
            elif oc_kind == "stuck":
                # 3.41: model stuck, NOT a limit: no VPN card,
                # work preserved, input restored to resend
                _set_pending(session_id, text, model)
                emit({"t": "error", "text":
                      "\\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06d5\\u06a9\\u06d5 \\u0648\\u06d5\\u0633\\u062a\\u0627 \\u2014 "
                      "180 \\u0686\\u0631\\u06a9\\u06d5 \\u0647\\u06cc\\u0686 \\u067e\\u06ce\\u0634\\u06a9\\u06d5\\u0648\\u062a\\u0646\\u06ce\\u06a9 \\u0646\\u06d5\\u0628\\u0648\\u0648 "
                      "(\\u0626\\u06d5\\u0645\\u06d5 \\u0633\\u0646\\u0648\\u0648\\u0631\\u06cc \\u0628\\u06d5\\u06a9\\u0627\\u0631\\u0647\\u06ce\\u0646\\u0627\\u0646 \\u0646\\u06cc\\u06cc\\u06d5). "
                      "\\u06a9\\u0627\\u0631\\u06d5\\u06a9\\u06d5 \\u067e\\u0627\\u0631\\u06ce\\u0632\\u0631\\u0627\\u0648\\u06d5\\u060c "
                      "\\u0628\\u06b5\\u06ce \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5 \\u06cc\\u0627\\u0646 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u0628\\u0646\\u06ce\\u0631\\u06d5.",
                      "restore_input":
                      "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5"})
            elif not reply and oc_kind in ("kill", "empty"):''')

# ============ UI: one closed thinking card per turn ============
rep("""let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='',lastThinkBody=null;""",
    """let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='',lastThinkBody=null;
/* 3.41: ONE thinking card per TURN. Steps append into it with a
   separator; it is closed by default, tap toggles. Reset only
   on a new turn / fresh history render. */
let turnThinkBody=null,turnThinkParts=[];
function pruneEmptyThink(){
 document.querySelectorAll('.think').forEach(w=>{
  const t=w.querySelector('.ttext');
  if(!t||!thinkVisible(t.textContent))w.remove()})}""")

rep(r"""function thinkVisible(t){
 return String(t||'').replace(/[\u200b-\u200f\ufeff]/g,'').trim()}""",
    r"""function thinkVisible(t){
 /* 3.41: a card needs a real letter/digit; punctuation or
    newline-only reasoning renders nothing */
 const s=String(t||'').replace(/[\u200b-\u200f\ufeff]/g,'').trim();
 return /[\p{L}\p{N}]/u.test(s)?s:''}""")

rep(r"""function thinkCard(){
 if(thinkBody)return thinkBody;
 thinkBody=line('think','','');
 /* 3.39: open by default so real reasoning text is seen, not
    an empty-looking collapsed header */
 if(thinkBody._wrap)thinkBody._wrap.classList.add('open');
 thinkBody.innerHTML='<span class="tprog"></span>'+
  '<span class="thead" role="button" aria-expanded="true">'+""",
    r"""function thinkCard(){
 if(thinkBody)return thinkBody;
 if(turnThinkBody&&turnThinkBody._wrap&&
    turnThinkBody._wrap.isConnected){
  thinkBody=turnThinkBody;/* 3.41: reuse the one turn card */
  thinkBody._wrap.classList.remove('done');
  return thinkBody}
 thinkBody=line('think','','');
 turnThinkBody=thinkBody;
 /* 3.41: CLOSED by default always (live/history/restored);
    tap the header to open, tap again to close */
 thinkBody.innerHTML='<span class="tprog"></span>'+
  '<span class="thead" role="button" aria-expanded="false">'+""")

rep(r"""function thinkDelta(text,id,off,replace){
 /* 3.39 ROOT FIX: buffer segments first; create the card ONLY
    when actual reasoning text exists. Empty / whitespace /
    zero-width parts (DeepSeek signature-only blocks, replayed
    empty events) render NOTHING. Consecutive parts merge into
    the one card for this command/step. */
 segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=dedupeRepeated(segText(thinkSegs,thinkOrder));
 if(!thinkVisible(thinkText)){
  if(thinkBody&&thinkBody._wrap)thinkBody._wrap.remove();
  thinkBody=null;return}
 thinkCard();
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}""",
    r"""function thinkRender(extra){
 const parts=turnThinkParts.slice();
 if(extra&&thinkVisible(extra)&&
    !parts.some(x=>x===extra||x.indexOf(extra)>=0))
  parts.push(extra);
 if(turnThinkBody)
  turnThinkBody.querySelector('.ttext').textContent=
   parts.join('\n\n\u2014\n\n')}
function thinkDelta(text,id,off,replace){
 /* 3.41: buffer first; card ONLY for letter/digit reasoning.
    Empty/punct parts render NOTHING and never remove a turn
    card that already holds real reasoning. */
 segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=dedupeRepeated(segText(thinkSegs,thinkOrder));
 if(!thinkVisible(thinkText)){
  if(!turnThinkParts.length&&thinkBody&&thinkBody._wrap){
   thinkBody._wrap.remove();
   if(turnThinkBody===thinkBody)turnThinkBody=null;
   thinkBody=null}
  return}
 thinkCard();
 thinkRender(thinkVisible(thinkText));
 scrollEnd()}""")

# thinkDone: finalize step into the one turn card, keep it closed
start = c.index("function thinkDone(){")
end = c.index("\nconst QL=")
c = c[:start] + r"""function thinkDone(){
 /* 3.41: finalize this step INTO the one turn card (closed);
    the card survives for the next command in the same turn.
    Empty/punct steps leave no card behind. */
 const norm=thinkVisible(dedupeRepeated(thinkText));
 if(norm){
  thinkCard();
  let merged=false;
  for(let i=0;i<turnThinkParts.length;i++){
   const x=turnThinkParts[i];
   if(x===norm||x.indexOf(norm)>=0){merged=true;break}
   if(norm.indexOf(x)===0){turnThinkParts[i]=norm;
    merged=true;break}}
  if(!merged)turnThinkParts.push(norm);
  thinkRender(null);
  lastThinkText=norm;lastThinkBody=turnThinkBody;
  if(turnThinkBody._wrap)
   turnThinkBody._wrap.classList.add('done')}
 else if(!turnThinkParts.length&&thinkBody&&thinkBody._wrap){
  thinkBody._wrap.remove();/* empty card never survives */
  if(turnThinkBody===thinkBody)turnThinkBody=null}
 pruneEmptyThink();
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}
""" + c[end:]

# reset per turn / history; prune on restore + replay
rep("""function resetTurnCtx(revBtn){
 turnCtx={cur:null,acc:'',segs:{},order:[],revBtn:revBtn||null};
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null}""",
    """function resetTurnCtx(revBtn){
 turnCtx={cur:null,acc:'',segs:{},order:[],revBtn:revBtn||null};
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;
 turnThinkBody=null;turnThinkParts=[]/*3.41: new turn, new card*/}""")
rep(""" for(const k in toolBlocks)delete toolBlocks[k];
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[];
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;""",
    """ for(const k in toolBlocks)delete toolBlocks[k];
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[];
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;
 turnThinkBody=null;turnThinkParts=[];/*3.41*/""")
rep("""   /* 3.39: restored sessions never resurrect empty thinking */
   if(m.think&&thinkVisible(m.think)){
    lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}""",
    """   /* 3.41: one closed card per stored message; empty/punct
      thinking never resurrects */
   turnThinkBody=null;turnThinkParts=[];
   if(m.think&&thinkVisible(m.think)){
    lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}""")
rep(""" if(!(hist||[]).length)line('sys',""",
    """ pruneEmptyThink();/*3.41*/
 turnThinkBody=null;turnThinkParts=[];
 if(!(hist||[]).length)line('sys',""")
rep("""function replayEvents(events,source){
 const from=replaySeen[source]||0;
 (events||[]).forEach((ev,i)=>{if(i>=from)handleEv(ev)});
 replaySeen[source]=(events||[]).length}""",
    """function replayEvents(events,source){
 const from=replaySeen[source]||0;
 (events||[]).forEach((ev,i)=>{if(i>=from)handleEv(ev)});
 replaySeen[source]=(events||[]).length;
 pruneEmptyThink()/*3.41: replay never leaves empty cards*/}""")

rep('v3.40</span>', 'v3.41</span>')
rep('claude-chat 3.40 on', 'claude-chat 3.41 on')
p.write_text(c, encoding="utf-8")

m = ROOT / "app/AndroidManifest.xml"
x = m.read_text()
assert 'versionName="3.40"' in x and 'versionCode="61"' in x
m.write_text(x.replace('versionName="3.40"', 'versionName="3.41"')
              .replace('versionCode="61"', 'versionCode="62"'))
b = ROOT / "build.sh"
y = b.read_text()
assert "cyber-yousf-3.40.apk" in y
b.write_text(y.replace("cyber-yousf-3.40.apk", "cyber-yousf-3.41.apk"))
print("patch 3.41 applied")
