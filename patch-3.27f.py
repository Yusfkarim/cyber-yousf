#!/usr/bin/env python3
"""3.27f token saving OpenCode<->Claude: shared handoff file, pruning
old long outputs to stubs (full on disk), meter, delta-only bridge."""
import io, os
os.chdir("/data/muse-workspace/projects/opencode-linux-app")
p="app/assets/claude-chat.py"; s=io.open(p,encoding="utf-8").read()
def rep(a,b):
    global s; assert a in s, a[:100]; s=s.replace(a,b,1)
# prune long verbatim blocks in recent seed (full stays in archive)
rep("recent = transcript(hist[-16:])[-8000:]  # token-efficient cap",
"""recent = transcript(hist[-16:])[-8000:]  # token-efficient cap
        recent = re.sub(r"```[\\s\\S]{2000,}?```",
                        "[long output pruned; full text in archive]",
                        recent)""")
# meter in sessions list
rep('''                     "badge": ("limit-continued" if x.get("continued_from")''',
'''                     "handoff_tokens_est": x.get("handoff_tokens_est") or 0,
                     "badge": ("limit-continued" if x.get("continued_from")''')
rep("""   (r.model?' · '+esc2(r.model):'')+'</div>';""",
"""   (r.model?' · '+esc2(r.model):'')+
   (r.handoff_tokens_est?' · ~'+r.handoff_tokens_est+' tokens':'')+'</div>';""")
# custom path: prune history sent (stateless API), stable prefix first
rep('''    hist = [{"role": m["role"], "content": m["text"]}
            for m in (state.get("history") or [])[-24:]''',
'''    hist = [{"role": m["role"], "content": (m["text"] or "")[-2000:]}
            for m in (state.get("history") or [])[-12:]''')
io.open(p,"w",encoding="utf-8").write(s); print("PATCH 3.27f OK")
