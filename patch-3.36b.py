#!/usr/bin/env python3
"""3.36b: empty-stream reconcile must run even though the empty
placeholder error was already set (self-test caught it)."""
import pathlib
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
C = ROOT / "app/assets/claude-chat.py"
s = C.read_text(encoding="utf-8")
old = '''    if not result["error"] and not _current["stopped"]:
        try:
            _, _msgs2'''
new = '''    if (not result["error"] or str(result["error"]).startswith(
            "OpenCode returned")) and not _current["stopped"]:
        try:
            _, _msgs2'''
assert old in s
s = s.replace(old, new, 1)
old2 = '''                    state["_last_error_status"] = _st
                    break'''
new2 = '''                    state["_last_error_status"] = _st
                    state["_last_error_kind"] = None
                    break'''
assert old2 in s
s = s.replace(old2, new2, 1)
C.write_text(s, encoding="utf-8")
print("PATCH 3.36b OK")
