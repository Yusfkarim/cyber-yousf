#!/usr/bin/env python3
"""3.27d zero-token rollover: no model call, no seed message sent at
rollover; seed stored locally only, spent only with user next message."""
import io, os
os.chdir("/data/muse-workspace/projects/opencode-linux-app")
p="app/assets/claude-chat.py"; s=io.open(p,encoding="utf-8").read()
old='''                oc_request("/session/%s/prompt_async" % s["id"],
                           {"noReply": True, "parts": [
                               {"type": "text", "text": seed}]},
                           timeout=30)
                sess["seed_oc"] = None  # already seeded in OpenCode'''
new='''                # ZERO tokens at rollover: seed stays LOCAL only
                # (sess["seed_oc"]); bridge adds it as context only
                # when Yusf himself sends his next message.'''
assert old in s; s=s.replace(old,new,1)
io.open(p,"w",encoding="utf-8").write(s); print("PATCH 3.27d OK")
