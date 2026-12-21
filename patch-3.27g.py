#!/usr/bin/env python3
"""3.27g professional handoff engine: validation + atomic archive."""
import io, os
os.chdir("/data/muse-workspace/projects/opencode-linux-app")
p="app/assets/claude-chat.py"; s=io.open(p,encoding="utf-8").read()
def rep(a,b):
    global s; assert a in s, a[:100]; s=s.replace(a,b,1)
rep("def _archive_transcript(old, pending, reason, summary):",
'''HANDOFF_SECTIONS = ("Goal", "User instructions", "Decisions",
                    "Files/paths", "Commands run",
                    "FAILED approaches", "Blockers", "Current state",
                    "Pending user message", "Next step", "Validation")
def validate_handoff(summary):
    """All structured sections present; returns list of missing."""
    return [sec for sec in HANDOFF_SECTIONS if sec not in (summary or "")]

def _archive_transcript(old, pending, reason, summary):''')
rep('''        with open(path, "w", encoding="utf-8") as f:
            f.write(redact("\\n".join(lines)))  # secrets masked''',
'''        missing = validate_handoff(summary)
        if missing:
            lines.append("\\n[validation: missing sections %s]" % missing)
        tmp = path + ".tmp"  # crash-safe atomic write + backup
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(redact("\\n".join(lines)))  # secrets masked
            f.flush(); os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                with open(path, "rb") as a, open(path + ".bak", "wb") as b:
                    b.write(a.read())
            except Exception:
                pass
        os.replace(tmp, path)''')
io.open(p,"w",encoding="utf-8").write(s); print("PATCH 3.27g OK")
# README documentation
r=io.open("README.md",encoding="utf-8").read()
if "3.27 auto-continue" not in r:
    r += """

## 3.27 auto-continue (zero-token handoff)
On a limit (Claude / OpenCode free / custom provider) the app stops,
names the limit (e.g. لیمیتی OpenCode دەرکەوت), creates a new session
seeded locally with a structured HANDOFF (goal, instructions,
decisions, files, commands, FAILED approaches, blockers, state,
pending, next step, validation), recent verbatim capped, and a pointer
to the full verbatim transcript archive in /root/.claude-handoffs
(secrets masked, atomic write + backup, chain old->new recorded).
No message is sent and no model tokens are spent at rollover; the
pending text returns to the input box and the UI says ئامادەم.
OpenCode sessions are created inside local OpenCode itself. Toggle in
Access (default on). Sessions list: pinned first, chain badges,
handoff token meter. Ideas adopted (own implementation): structured
handoff + chain + validation (claude-handoff), six sections incl.
FAILED (handoff-claude-plugin), standing request + verbatim + masked
secrets (segue), summary+recent (OpenCode compaction), zero-model-call
pruning (opencode-context-compress), meter/cheap resume
(context-handoff).
"""
    io.open("README.md","w",encoding="utf-8").write(r)
print("README OK")
