#!/usr/bin/env python3
"""3.27c: organised sessions + token-efficient handoff + dedupe error."""
import io, os
os.chdir("/data/muse-workspace/projects/opencode-linux-app")
p="app/assets/claude-chat.py"; s=io.open(p,encoding="utf-8").read()
def rep(a,b):
    global s; assert a in s, a[:100]; s=s.replace(a,b,1)
# dedupe empty-reply error
rep('''        if classify_limit(result["error"]) != "rollover":
            emit({"t": "error", "text": result["error"]})''',
'''        if classify_limit(result["error"]) != "rollover" and \\
                not result["error"].startswith("OpenCode returned"):
            emit({"t": "error", "text": result["error"]})''')
# token-efficient seed: recent verbatim capped ~8k chars, compact summary
rep('recent = transcript(hist[-30:])[-24000:]',
    'recent = transcript(hist[-16:])[-8000:]  # token-efficient cap')
rep('''        seed = (summary + "\\n\\nFull verbatim transcript of the "''',
    '''        summary = summary[:6000]  # compact: facts only, generated once
        seed = (summary + "\\n\\nFull verbatim transcript of the "''')
rep('sess["seed_custom"] = seed',
    '''sess["seed_custom"] = seed
        sess["handoff_summary"] = summary  # cached, generated once
        sess["handoff_tokens_est"] = len(seed) // 4''')
# sessions badges + dedupe by id
rep('''                     "continued_from_title":
                         x.get("continued_from_title") or "",
                     "count": len(x.get("history") or [])})''',
'''                     "continued_from_title":
                         x.get("continued_from_title") or "",
                     "badge": ("limit-continued" if x.get("continued_from")
                               else "claude"),
                     "model": store.get("model") or "",
                     "count": len(x.get("history") or [])})''')
rep('''    rows.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": rows, "active_id": store.get("active_id")}''',
'''    seen = set(); deduped = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"]); deduped.append(r)
    deduped.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": deduped, "active_id": store.get("active_id")}''')
# cli sessions cache (fast list loading)
rep('''def cli_sessions(limit=30):''',
'''_cli_cache = {"ts": 0, "rows": []}
def cli_sessions(limit=30):
    if time.time() - _cli_cache["ts"] < 5 and _cli_cache["rows"]:
        return _cli_cache["rows"][:limit]''')
rep('''        out.append({"uuid": r["uuid"], "path": r["path"],
                    "updated": int(r["mtime"]),
                    "title": title or "Claude session"})
    return out''',
'''        out.append({"uuid": r["uuid"], "path": r["path"],
                    "updated": int(r["mtime"]),
                    "title": title or "Claude session"})
    _cli_cache.update(ts=time.time(), rows=out)
    return out''')
# UI badge in sessions meta
rep("""   (r.continued_from?' · ↪ بەردەوامی جلسەی پێشوو':'')+'</div>';""",
"""   (r.continued_from?' · ↪ بەردەوامی جلسەی پێشوو':'')+
   (r.badge?' · '+esc2(r.badge):'')+
   (r.model?' · '+esc2(r.model):'')+'</div>';""")
io.open(p,"w",encoding="utf-8").write(s); print("PATCH 3.27c OK")
