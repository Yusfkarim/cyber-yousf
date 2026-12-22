#!/usr/bin/env python3
"""3.38b: draft restore guard + thinking/tool cards survive done."""
import pathlib
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
C = ROOT / "app/assets/claude-chat.py"
s = C.read_text(encoding="utf-8")
def rep(old, new):
    global s
    assert old in s, "anchor missing: %r" % old[:120]
    s = s.replace(old, new, 1)

# draft: never save before restore completed (empty overwrite)
rep("""let activeSessionId=null,streamingActive=false,jobAttached=false;""",
    """let activeSessionId=null,streamingActive=false,jobAttached=false;
let uiRestored=false;""")
rep("""function saveUiState(){
 try{""",
    """function saveUiState(){
 if(!uiRestored)return;/* never overwrite stored draft pre-restore */
 try{""")
rep(""" if(j.draft&&!inp.value){inp.value=j.draft;
  inp.dispatchEvent(new Event('input'))}""",
    """ if(j.draft&&!inp.value){inp.value=j.draft;
  inp.dispatchEvent(new Event('input'))}
 uiRestored=true;""")
rep(""" return j}catch(e){return null}}""",
    """ return j}catch(e){uiRestored=true;return null}}""")

# backend: collect think/tools, attach to final assistant entry
rep("""        _live_last = [0.0]
        def emit(ev):""",
    """        _live_last = [0.0]
        _cards = {"think": "", "tools": []}
        def _dedupe_rep(t):
            x = (t or "").strip()
            for _ in range(8):
                done = True
                for i in range(1, len(x)):
                    a, rest = x[:i].strip(), x[i:].strip()
                    if a and a == rest:
                        x = a; done = False; break
                if done:
                    break
            return x
        def emit(ev):""")
rep("""                if ev.get("t") == "done":
                    state["live_events"] = []""",
    """                if ev.get("t") == "think" and ev.get("text"):
                    t = ev["text"]
                    cur = _cards["think"]
                    if cur and t.startswith(cur):
                        _cards["think"] = t
                    elif not (cur and cur.startswith(t)):
                        _cards["think"] = cur + t
                    _cards["think"] = _dedupe_rep(_cards["think"])
                if ev.get("t") == "tool":
                    sig = (ev.get("name"), ev.get("input"))
                    if not any((x.get("name"), x.get("input")) == sig
                               or x.get("id") == ev.get("id")
                               for x in _cards["tools"]):
                        _cards["tools"].append(
                            {"id": ev.get("id"),
                             "name": ev.get("name"),
                             "input": ev.get("input") or ""})
                if ev.get("t") == "done":
                    # thinking/tool cards become part of history:
                    # they survive restart exactly like messages
                    for m in reversed(state.get("history") or []):
                        if m.get("role") == "assistant":
                            if _cards["think"]:
                                m["think"] = _cards["think"]
                            if _cards["tools"]:
                                m["tools"] = _cards["tools"]
                            break
                    state["live_events"] = []""")

# renderHist: restore think/tool cards from history entry
import re
_new = """  else{
   if(m.think){lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}
   (m.tools||[]).forEach(t=>{toolBlock(
     t.id||('hist-'+Math.random()),t.name,t.input);
    toolDone(t.id,false)});
   const b=line('asst','●','',fmt(m.text));
   addCopyBtn(b._wrap,m.text)}});"""
s2 = re.sub(r"  else\{const b=line\('asst','[^']*','',fmt\(m\.text\)\);"
            r"addCopyBtn\(b\._wrap,m\.text\)\}\}\);",
            lambda m: _new, s)
assert s2 != s, "renderHist anchor missing"
s = s2
C.write_text(s, encoding="utf-8")
print("PATCH 3.38b OK")
