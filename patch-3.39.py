#!/usr/bin/env python3
"""3.39: empty thinking cards never render; bash/tool cards always render.

Root cause (3.38 screenshot, opencode/deepseek via Claude/FCC):
- parse_stream_line emitted think "" at every thinking
  content_block_start and the UI created the card immediately,
  before any reasoning text existed. DeepSeek-style streams send
  empty/signature-only thinking blocks per step, so empty
  «بیرکردنەوە» cards stacked while loading; removal only happened
  later in thinkDone and collapsed text looked empty anyway.
- Bash cards could vanish: identical name+input was deduped into
  an old (done) card forever, announced tools never re-sent their
  command text, and history persistence captured tool input only
  at announce time (usually "") and deduped by name+input, so a
  restored bash card had no command at all.
Fix: no empty think events, lazy card creation only on visible
reasoning text, consecutive parts merge into one card, restore
drops empty thinking, tool dedupe only while still running,
command text always (re)sent, history keeps input+output per id.
"""
import pathlib

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p = ROOT / "app/assets/claude-chat.py"
c = p.read_text(encoding="utf-8")

def rep(old, new, n=1):
    global c
    assert c.count(old) == n, (old[:80], c.count(old))
    c = c.replace(old, new)

# --- backend: no empty think event at thinking block start ---
rep('''                ctx["think_off"] = 0
                out.append({"t": "think", "text": "",
                            "id": ctx["think_id"], "off": 0})''',
    '''                ctx["think_off"] = 0
                # 3.39: NO empty think event here. An empty /
                # signature-only thinking block must never create
                # a card; the first real delta creates it.''')

# --- backend: whitespace-only final thinking dropped; reset per step ---
rep('''            if b.get("type") == "thinking" and b.get("thinking") \\
                    and not ctx.get("think_partial"):''',
    '''            if b.get("type") == "thinking" and b.get("thinking") \\
                    and b["thinking"].strip() \\
                    and not ctx.get("think_partial"):''')
rep('''            elif b.get("type") == "text" and b.get("text") and not ctx["partial"]:
                ctx["text"] += b["text"]
                out.append({"t": "delta", "text": b["text"]})
    elif typ == "user":''',
    '''            elif b.get("type") == "text" and b.get("text") and not ctx["partial"]:
                ctx["text"] += b["text"]
                out.append({"t": "delta", "text": b["text"]})
        # 3.39: next step starts fresh; a final-only thinking
        # block after a streamed one is not swallowed.
        ctx["think_partial"] = False
        ctx["think_id"] = None
    elif typ == "user":''')

# --- backend: custom anthropic path, no empty think emit ---
rep('''                            if b.get("type") == "thinking":
                                emit({"t": "think", "text": ""})''',
    '''                            if b.get("type") == "thinking":
                                pass  # 3.39: empty thinking, no card''')

# --- backend: announced bash/file tools always (re)send command text ---
rep('''    if not announced:
        emit({"t": "tool", "id": tool_id or "bash", "name": "bash",
              "input": redact(json.dumps({"command": command},
                                         ensure_ascii=False))[:2000]})''',
    '''    if not announced:
        emit({"t": "tool", "id": tool_id or "bash", "name": "bash",
              "input": redact(json.dumps({"command": command},
                                         ensure_ascii=False))[:2000]})
    else:
        # 3.39: bash card must always show its command, even if
        # the streamed input_json never arrived / was empty.
        emit({"t": "tool_input", "id": tool_id or "bash",
              "text": redact(json.dumps({"command": command},
                                        ensure_ascii=False))[:2000],
              "replace": True})''')
rep('''    if not announced:
        emit({"t": "tool", "id": tool_id or name, "name": name,
              "input": redact(json.dumps(args, ensure_ascii=False))[:4000]})''',
    '''    if not announced:
        emit({"t": "tool", "id": tool_id or name, "name": name,
              "input": redact(json.dumps(args, ensure_ascii=False))[:4000]})
    else:
        emit({"t": "tool_input", "id": tool_id or name,
              "text": redact(json.dumps(args, ensure_ascii=False))[:4000],
              "replace": True})''')

# --- backend: history cards (think visible-only, tools by id + input/output) ---
start = c.index('                if ev.get("t") == "think" and ev.get("text"):')
end = c.index('                if ev.get("t") == "done":', start)
new_block = '''                if ev.get("t") == "think" and ev.get("text") \\
                        and ev["text"].strip(" \\t\\r\\n\\u200b\\ufeff"):
                    # 3.39: empty/whitespace reasoning never stored
                    t = ev["text"]
                    cur = _cards["think"]
                    if cur and t.startswith(cur):
                        _cards["think"] = t
                    elif not (cur and cur.startswith(t)):
                        _cards["think"] = cur + t
                    _cards["think"] = _dedupe_rep(_cards["think"])
                if ev.get("t") == "tool":
                    # 3.39: dedupe by id ONLY. The same bash
                    # command run again is its own card; name+input
                    # dedupe swallowed real bash steps.
                    if not (ev.get("id") and any(
                            x.get("id") == ev.get("id")
                            for x in _cards["tools"])):
                        _cards["tools"].append(
                            {"id": ev.get("id"),
                             "name": ev.get("name") or "tool",
                             "input": ev.get("input") or "",
                             "output": ""})
                if ev.get("t") in ("tool_input", "tool_output",
                                   "tool_result"):
                    # 3.39: command text streams in AFTER the tool
                    # announce; keep updating the stored card so a
                    # restored bash card shows command + output.
                    _hit = None
                    for x in _cards["tools"]:
                        if ev.get("id") and x.get("id") == ev.get("id"):
                            _hit = x
                            break
                    if _hit is None and ev.get("id"):
                        _hit = {"id": ev.get("id"), "name": "tool",
                                "input": "", "output": ""}
                        _cards["tools"].append(_hit)
                    if _hit is not None:
                        if ev["t"] == "tool_input":
                            if ev.get("replace"):
                                _hit["input"] = ev.get("text") or ""
                            else:
                                _hit["input"] = (_hit.get("input")
                                                 or "") + \\
                                    (ev.get("text") or "")
                        elif ev.get("text"):
                            _hit["output"] = (_hit.get("output")
                                              or "") + ev["text"]
                        if ev["t"] == "tool_result":
                            _hit["is_error"] = bool(
                                ev.get("is_error"))
'''
c = c[:start] + new_block + c[end:]

rep('''                            if _cards["think"]:
                                m["think"] = _cards["think"]
                            if _cards["tools"]:
                                m["tools"] = _cards["tools"]''',
    '''                            if _cards["think"].strip():
                                m["think"] = _cards["think"]
                            _tools = [x for x in _cards["tools"]
                                      if x.get("name")
                                      or x.get("input")
                                      or x.get("output")]
                            if _tools:
                                m["tools"] = _tools''')

# --- backend: empty think never persisted into live_events replay ---
rep('''                _live.append(ev)''',
    '''                if not (ev.get("t") == "think"
                        and not (ev.get("text") or "").strip()):
                    _live.append(ev)  # 3.39: no empty-think replay''')

# --- frontend: tool dedupe only while running; placeholder name upgrade ---
rep('''function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id])return toolBlocks[id];
 /* 3.38: same step re-delivered under a new id (identical
    name+input, consecutive) reuses the one card */
 const sig=name+'|'+String(input||'');
 if(input&&sig===lastToolSig&&lastToolId&&toolBlocks[lastToolId]){''',
    '''function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id]){const ex=toolBlocks[id];
  /* 3.39: a placeholder card (input/output arrived first) gets
     its real name + command when the tool event lands */
  if(name&&name!=='tool'&&ex.name==='tool'){ex.name=name;
   const tn=ex.body.querySelector('.tname');
   if(tn)tn.textContent=name}
  if(input)toolInput(id,input,true);
  return ex}
 /* 3.38/3.39: same step re-delivered under a new id reuses the
    one card ONLY while it is still running. The same bash
    command run again after finishing is a new, visible card. */
 const sig=name+'|'+String(input||'');
 if(input&&sig===lastToolSig&&lastToolId&&toolBlocks[lastToolId]
    &&!toolBlocks[lastToolId].done){''')

rep('''function toolDone(id,err){
 const tb=toolBlocks[id];if(!tb)return;''',
    '''function toolDone(id,err){
 const tb=toolBlocks[id];if(!tb)return;tb.done=true;''')

# --- frontend: lazy thinking card, visible text only, one per step ---
start = c.index("function thinkDelta(text,id,off,replace){")
end = c.index("\nconst QL=", start)
new_js = r'''function thinkVisible(t){
 return String(t||'').replace(/[\u200b-\u200f\ufeff]/g,'').trim()}
function thinkCard(){
 if(thinkBody)return thinkBody;
 thinkBody=line('think','','');
 /* 3.39: open by default so real reasoning text is seen, not
    an empty-looking collapsed header */
 if(thinkBody._wrap)thinkBody._wrap.classList.add('open');
 thinkBody.innerHTML='<span class="tprog"></span>'+
  '<span class="thead" role="button" aria-expanded="true">'+
  '<span class="ticon">'+ICON.think+'</span>'+
  '<span class="tlabel">'+esc(L.think||'\u0628\u06cc\u0631\u06a9\u0631\u062f\u0646\u06d5\u0648\u06d5')+
  '<span class="tdots2"><i></i><i></i><i></i></span></span>'+
  '<span class="tchev">'+ICON.chev+'</span></span>'+
  '<div class="ttext" dir="auto"></div>';
 const tb=thinkBody;
 tb.querySelector('.thead').onclick=()=>{
  const open=tb._wrap.classList.toggle('open');
  tb.querySelector('.thead').setAttribute('aria-expanded',open)};
 return thinkBody}
function thinkDelta(text,id,off,replace){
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
 scrollEnd()}
function thinkDone(){
 const norm=thinkVisible(thinkText);
 const last=thinkVisible(lastThinkText);
 if(thinkBody&&norm){
  thinkText=dedupeRepeated(thinkText);
  thinkBody.querySelector('.ttext').textContent=thinkText;
  /* 3.38: ONE thinking card per command. A repeat / prefix /
     cumulative variant of the previous command thinking merges
     into that card; different reasoning (next command) keeps
     its own single card. Tool cards are never touched here. */
  if(last&&thinkBody._wrap&&
     (norm===last||norm.indexOf(last)===0||
      last.indexOf(norm)===0)){
   const merged=dedupeRepeated(
    norm.length>=last.length?norm:last);
   if(lastThinkBody)lastThinkBody.querySelector('.ttext')
    .textContent=merged;
   lastThinkText=merged;
   thinkBody._wrap.remove();
  }else{
   lastThinkText=norm;lastThinkBody=thinkBody;
   if(thinkBody._wrap)thinkBody._wrap.classList.add('done')}}
 else if(thinkBody&&thinkBody._wrap){
  thinkBody._wrap.remove()}/* 3.39: empty card never survives */
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}
'''
c = c[:start] + new_js + c[end:]

# --- frontend: restore drops empty thinking, bash keeps command+output ---
rep('''   if(m.think){lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}
   (m.tools||[]).forEach(t=>{toolBlock(
     t.id||('hist-'+Math.random()),t.name,t.input);
    toolDone(t.id,false)});''',
    '''   /* 3.39: restored sessions never resurrect empty thinking */
   if(m.think&&thinkVisible(m.think)){
    lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}
   (m.tools||[]).forEach(t=>{
    if(!t||(!t.name&&!t.input&&!t.output))return;
    const tid=t.id||('hist-'+Math.random());
    toolBlock(tid,t.name||'bash',t.input||'');
    if(t.output)toolOutput(tid,t.output,!!t.is_error);
    toolDone(tid,!!t.is_error)});''')

# --- version ---
rep("v3.38</span>", "v3.39</span>")
p.write_text(c, encoding="utf-8")

m = ROOT / "app/AndroidManifest.xml"
x = m.read_text(encoding="utf-8")
assert 'versionCode="59"' in x and 'versionName="3.38"' in x
m.write_text(x.replace('versionCode="59"', 'versionCode="60"')
             .replace('versionName="3.38"', 'versionName="3.39"'),
             encoding="utf-8")

b = ROOT / "build.sh"
s = b.read_text(encoding="utf-8")
assert s.count("cyber-yousf-3.38.apk") == 2
b.write_text(s.replace("cyber-yousf-3.38.apk", "cyber-yousf-3.39.apk"),
             encoding="utf-8")

r = ROOT / "README.md"
t = r.read_text(encoding="utf-8")
anchor = "## v3.38 (2026-12-22) - session never lost"
assert anchor in t
entry = ("## v3.39 (2026-12-22) - no empty thinking cards, bash always shows\n\n"
         "- Empty/whitespace/signature-only reasoning parts never render a "
         "thinking card (backend emits no empty think, UI creates the card "
         "only on visible text, restore drops empty thinking); consecutive "
         "reasoning parts merge into one card per command/step, text open "
         "by default. Bash/tool cards always render with command, "
         "running/done state and expandable output: dedupe only while "
         "running, command text always re-sent, history keeps input+output "
         "per tool id. All 3.30/3.36/3.37/3.38 fixes kept.\n\n")
r.write_text(t.replace(anchor, entry + anchor, 1), encoding="utf-8")
print("PATCH 3.39 OK")
