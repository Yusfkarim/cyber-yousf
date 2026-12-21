#!/usr/bin/env python3
"""3.27e handoff ideas adopted (own implementation, no code copied):
structured sections goal/decisions/FAILED approaches/files/blockers/
next (claude-handoff, handoff-claude-plugin, OpenCode compaction),
standing request + recent verbatim + secrets masked (segue),
zero-model-call local summary (opencode-context-compress idea),
chain tracking + validation checklist (claude-handoff)."""
import io, os
os.chdir("/data/muse-workspace/projects/opencode-linux-app")
p="app/assets/claude-chat.py"; s=io.open(p,encoding="utf-8").read()
def rep(a,b):
    global s; assert a in s, a[:100]; s=s.replace(a,b,1)
rep('''        block("Errors seen", errors),''',
'''        block("FAILED approaches / errors seen (do not repeat)", errors),
        block("Blockers / active", [reason] if reason else []),
        "Validation: handoff generated locally (0 model tokens); "
        "full verbatim transcript archived; old session kept; "
        "chain old->new recorded.",''')
# mask secrets in archive + summary seed
rep('''        with open(path, "w", encoding="utf-8") as f:
            f.write("\\n".join(lines))''',
'''        with open(path, "w", encoding="utf-8") as f:
            f.write(redact("\\n".join(lines)))  # secrets masked''')
io.open(p,"w",encoding="utf-8").write(s); print("PATCH 3.27e OK")
