#!/usr/bin/env python3
"""3.37: ONLY duplication fix (yusf: "only the duplication").
Root cause (reproduced on 3.36): bridge_turn kept ONE accumulator
per OpenCode part. message.part.updated carries the CUMULATIVE
text and message.part.delta carries the same increment; when
updated arrived first, the delta was appended on top of the
cumulative text, so the fragment was emitted twice ("22",
"login login"), then the accumulator diverged from the real
cumulative text and every later fragment was swallowed, leaving
partial duplicate thinking cards. Replayed/duplicated deltas
doubled every fragment the same way.
Fix, duplication only, no other behaviour change:
- bridge: track updated-cumulative and delta-accumulated text
  SEPARATELY per part id and merge by prefix; emit only the
  suffix beyond what was already emitted, tagged id+offset;
  stale/replayed snapshots are ignored (deltas held until the
  authoritative updated text catches up); a diverged part is
  corrected with a replace event carrying the authoritative
  full text for that part id.
- Claude stream parser: thinking events carry block id+offset.
- UI: think/answer chunks deduped by id+offset (overlap
  trimmed, replace swaps that part segment), and a completed
  thinking card whose text is identical to the previous
  thinking card in the same turn is removed (one card kept).
Watchdog, VPN/limit, loop, tools, sessions: untouched (3.36).
"""
import pathlib, shutil

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
C = ROOT / "app/assets/claude-chat.py"
s = C.read_text(encoding="utf-8")
orig = s

def rep(old, new, n=1):
    global s
    assert s.count(old) >= n, "anchor missing: %r" % old[:120]
    s = s.replace(old, new, n)

# ---- 1. Claude stream parser: thinking id + offset ----
rep("""            if b.get("type") == "thinking":
                ctx["think_partial"] = True
                out.append({"t": "think", "text": ""})""",
    """            if b.get("type") == "thinking":
                ctx["think_partial"] = True
                # 3.37: id+offset so the UI can dedupe this block
                ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                ctx["think_id"] = "claude-think-%d" % ctx["think_seq"]
                ctx["think_off"] = 0
                out.append({"t": "think", "text": "",
                            "id": ctx["think_id"], "off": 0})""")
rep("""            elif d.get("type") == "thinking_delta" and d.get("thinking"):
                ctx["think_partial"] = True
                out.append({"t": "think", "text": d["thinking"]})""",
    """            elif d.get("type") == "thinking_delta" and d.get("thinking"):
                ctx["think_partial"] = True
                if not ctx.get("think_id"):
                    ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                    ctx["think_id"] = "claude-think-%d" % ctx["think_seq"]
                    ctx["think_off"] = 0
                out.append({"t": "think", "text": d["thinking"],
                            "id": ctx["think_id"],
                            "off": ctx.get("think_off", 0)})
                ctx["think_off"] = ctx.get("think_off", 0) + \\
                    len(d["thinking"])""")
rep("""            if b.get("type") == "thinking" and b.get("thinking") \\
                    and not ctx.get("think_partial"):
                out.append({"t": "think", "text": b["thinking"]})""",
    """            if b.get("type") == "thinking" and b.get("thinking") \\
                    and not ctx.get("think_partial"):
                ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                out.append({"t": "think", "text": b["thinking"],
                            "id": "claude-think-%d" % ctx["think_seq"],
                            "off": 0})""")

# ---- 2. bridge: per-part updated/delta merge, id+offset emit ----
rep("""    seen_parts = {}
    roles = {}          # messageID -> role (filter out the user echo part)
    part_full = {}      # partID -> [messageID, full text so far, kind]
    tool_out_seen = {}  # partID -> output already streamed
    tool_in_seen = {}   # partID -> input JSON already shown
    tool_done = set()
    step_seen = set()
    def emit_part_text(pid, force=False):
        mid, full, kind, known = part_full.get(
            pid, (None, "", "text", True))
        if not known and not force:
            return  # 3.29: delta arrived before part type known;
            # hold it so reasoning never leaks as a chat message
        if roles.get(mid) != "assistant":
            return
        prev = seen_parts.get(pid, "")
        if full.startswith(prev) and len(full) > len(prev):
            chunk = full[len(prev):]
            seen_parts[pid] = full
            if kind == "reasoning":
                emit({"t": "think", "text": chunk})
            else:
                result["text"] += chunk
                emit({"t": "delta", "text": chunk})""",
    """    roles = {}          # messageID -> role (filter out the user echo part)
    # 3.37 dedupe: partID -> {mid, kind, known, upd, delta_acc,
    # seen, replay, replay_seen}. upd = cumulative text from
    # message.part.updated, delta_acc = concatenated
    # message.part.delta increments. They describe the SAME text,
    # so they must never be added together (3.36 did exactly
    # that: fragment emitted twice, then divergence swallowed
    # the rest). full text = prefix-merge of the two.
    part_full = {}
    tool_out_seen = {}  # partID -> output already streamed
    tool_in_seen = {}   # partID -> input JSON already shown
    tool_done = set()
    step_seen = set()
    _part_lock = threading.Lock()
    def _part(pid, mid=None):
        p = part_full.get(pid)
        if p is None:
            p = {"mid": mid, "kind": "text", "known": False,
                 "upd": "", "delta_acc": "", "seen": "",
                 "replay": False, "replay_seen": 0}
            part_full[pid] = p
        elif mid:
            p["mid"] = mid
        return p
    def _merged(p):
        upd, acc = p["upd"], p["delta_acc"]
        if upd.startswith(acc):
            return upd
        if acc.startswith(upd):
            return acc
        return upd  # diverged: updated text is authoritative
    def emit_part_text(pid, force=False):
        p = part_full.get(pid)
        if p is None:
            return
        if not p["known"] and not force:
            return  # 3.29: delta arrived before part type known;
            # hold it so reasoning never leaks as a chat message
        if roles.get(p["mid"]) != "assistant":
            return
        full = _merged(p)
        prev = p["seen"]
        if full.startswith(prev) and len(full) > len(prev):
            chunk = full[len(prev):]
            p["seen"] = full
            if p["kind"] == "reasoning":
                emit({"t": "think", "text": chunk, "id": pid,
                      "off": len(prev)})
            else:
                result["text"] += chunk
                emit({"t": "delta", "text": chunk, "id": pid,
                      "off": len(prev)})
        elif prev and not prev.startswith(full) and \\
                not full.startswith(prev):
            # diverged from what was already shown (duplicated
            # deltas): correct this part to the authoritative
            # full text; the UI swaps only this part segment
            p["seen"] = full
            p["delta_acc"] = full
            if p["kind"] == "reasoning":
                emit({"t": "think", "text": full, "id": pid,
                      "off": 0, "replace": True})
            else:
                emit({"t": "delta", "text": full, "id": pid,
                      "off": 0, "replace": True})""")

# message.updated: part_full values are dicts now
rep("""                roles[info["id"]] = info.get("role")
                for pid in list(part_full):
                    if part_full[pid][0] == info["id"]:
                        emit_part_text(pid)""",
    """                roles[info["id"]] = info.get("role")
                with _part_lock:
                    for pid in list(part_full):
                        if part_full[pid]["mid"] == info["id"]:
                            emit_part_text(pid)""")

# delta handler: accumulate separately, hold during replay
rep("""            pid = props.get("partID")
            mid = props.get("messageID")
            if props.get("field") != "text" or not props.get("delta"):
                return
            cur = part_full.get(pid)
            if cur is None:
                part_full[pid] = [mid, props["delta"], "text", False]
            else:
                cur[1] += props["delta"]
            emit_part_text(pid)""",
    """            pid = props.get("partID")
            mid = props.get("messageID")
            if props.get("field") != "text" or not props.get("delta"):
                return
            with _part_lock:
                p = _part(pid, mid)
                if p["replay"]:
                    # 3.37: replayed stream; the authoritative
                    # updated text will deliver anything new
                    return
                p["delta_acc"] += props["delta"]
                emit_part_text(pid)""")

# updated handler: cumulative text, stale/replay snapshots ignored
rep("""                kind = "reasoning" if ptype == "reasoning" else "text"
                prev = part_full.get(pid)
                full = part.get("text") or ""
                if prev and len(prev[1]) > len(full):
                    full = prev[1]
                part_full[pid] = [part.get("messageID"), full, kind, True]
                emit_part_text(pid)""",
    """                kind = "reasoning" if ptype == "reasoning" else "text"
                full = part.get("text") or ""
                with _part_lock:
                    p = _part(pid, part.get("messageID"))
                    p["kind"] = kind
                    p["known"] = True
                    seen = p["seen"]
                    if seen and len(full) < len(seen) and \\
                            seen.startswith(full):
                        # 3.37: stale/replayed snapshot of text
                        # already shown; hold deltas until the
                        # updated text catches up past it
                        p["replay"] = True
                        p["replay_seen"] = len(seen)
                        return
                    if p["replay"] and len(full) <= p["replay_seen"] \\
                            and seen.startswith(full):
                        return
                    p["replay"] = False
                    p["upd"] = full
                    if not full.startswith(p["delta_acc"]) and \\
                            not p["delta_acc"].startswith(full):
                        p["delta_acc"] = full  # resync to authority
                    emit_part_text(pid)""")

# idle force-emit loops under the same lock
assert s.count("""                    for pid in list(part_full):
                        emit_part_text(pid, force=True)""") == 1
rep("""                    for pid in list(part_full):
                        emit_part_text(pid, force=True)""",
    """                    with _part_lock:
                        for pid in list(part_full):
                            emit_part_text(pid, force=True)""")
assert s.count("""                for pid in list(part_full):
                    emit_part_text(pid, force=True)""") == 1
rep("""                for pid in list(part_full):
                    emit_part_text(pid, force=True)""",
    """                with _part_lock:
                    for pid in list(part_full):
                        emit_part_text(pid, force=True)""")

# ---- 3. UI: id+offset dedupe, duplicate card collapse ----
rep("""let thinkBody=null,thinkText='';
function thinkDelta(text){""",
    """let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='';
/* 3.37 dedupe: chunks carry part id+offset; a chunk already
   received for that id is dropped, overlap trimmed, replace
   swaps that part segment. Id-less chunks append as before. */
function segAppend(segs,order,id,off,text,replace){
 if(!id){if(!segs.__anon){segs.__anon='';order.push('__anon')}
  segs.__anon+=text;return}
 if(!(id in segs)){segs[id]='';order.push(id)}
 if(replace){segs[id]=text;return}
 const cur=segs[id];
 if(off==null||off>=cur.length){segs[id]=cur+text;return}
 if(off+text.length<=cur.length)return;
 segs[id]=cur+text.slice(cur.length-off)}
function segText(segs,order){return order.map(k=>segs[k]).join('')}
function thinkDelta(text,id,off,replace){""")
rep(""" thinkText+=text;
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}
function thinkDone(){if(thinkBody){
 thinkBody.querySelector('.ttext').textContent=thinkText;
 if(thinkBody._wrap)thinkBody._wrap.classList.add('done');
 thinkBody=null;thinkText=''}}""",
    """ segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=segText(thinkSegs,thinkOrder);
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}
function thinkDone(){if(thinkBody){
 thinkBody.querySelector('.ttext').textContent=thinkText;
 const norm=thinkText.trim();
 if(norm&&norm===lastThinkText&&thinkBody._wrap){
  /* 3.37: identical duplicate thinking card: keep one only */
  thinkBody._wrap.remove();
 }else{
  if(norm)lastThinkText=norm;
  if(thinkBody._wrap)thinkBody._wrap.classList.add('done')}
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}}""")

# answer delta dedupe by id+offset, reset segment state with acc
rep(" let cur=null,acc='';",
    " let cur=null,acc='',accSegs={},accOrder=[];lastThinkText='';")
n = s.count("cur=null;acc=''")
assert n >= 4, n
s = s.replace("cur=null;acc=''", "cur=null;acc='';accSegs={};accOrder=[]")
rep("""    else if(ev.t==='think'){thinkDelta(ev.text||'')}
    else if(ev.t==='delta'){thinkDone();acc+=ev.text;
     ensure().innerHTML=fmt(acc);scrollEnd()}""",
    """    else if(ev.t==='think'){thinkDelta(ev.text||'',ev.id,ev.off,
     ev.replace)}
    else if(ev.t==='delta'){thinkDone();
     segAppend(accSegs,accOrder,ev.id,ev.off,ev.text||'',ev.replace);
     acc=segText(accSegs,accOrder);
     ensure().innerHTML=fmt(acc);scrollEnd()}""")

# ---- 4. version 3.37 ----
rep("v3.36</span>", "v3.37</span>")
rep('print("claude-chat 3.36 on', 'print("claude-chat 3.37 on')

assert s != orig
bak = ROOT / "backup-337"
bak.mkdir(exist_ok=True)
shutil.copy2(C, bak / "claude-chat.py.bak-3.36")
C.write_text(s, encoding="utf-8")

m = ROOT / "app/AndroidManifest.xml"
t = m.read_text(encoding="utf-8")
assert 'versionName="3.36"' in t and 'versionCode="57"' in t
m.write_text(t.replace('versionName="3.36"', 'versionName="3.37"')
             .replace('versionCode="57"', 'versionCode="58"'),
             encoding="utf-8")

b = ROOT / "build.sh"
t = b.read_text(encoding="utf-8")
assert t.count("cyber-yousf-3.36.apk") == 2
b.write_text(t.replace("cyber-yousf-3.36.apk", "cyber-yousf-3.37.apk"),
             encoding="utf-8")

r = ROOT / "README.md"
t = r.read_text(encoding="utf-8")
note = ("## v3.37 (2026-12-22) - duplicate thinking cards fixed only\n\n"
        "OpenCode part.updated (cumulative) and part.delta (same "
        "increment) were added together, emitting fragments twice "
        "and swallowing the rest. Now tracked separately per part "
        "id and prefix-merged; UI dedupes by id+offset and drops "
        "an identical duplicate thinking card. No other behaviour "
        "change from 3.36.\n\n")
anchor = "## v3.36"
assert anchor in t
r.write_text(t.replace(anchor, note + anchor, 1), encoding="utf-8")
print("PATCH 3.37 OK")
