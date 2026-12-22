import pathlib
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
c='app/assets/claude-chat.py'
p=P/c; s=p.read_text()
start=s.index('    if not result["text"] and not result["error"]')
end=s.index('    state["_last_error"] = result["error"]',start)
new='''    if not result["text"] and not result["error"] and \\
            not _current["stopped"]:
        # 3.34: distinguish the real cause, never blame the free-model
        # limit for a background kill or a bridge timeout. Only an
        # actual limit error from OpenCode is a limit (caller then runs
        # the 3.27 handoff); a dead backend is a kill (caller restarts
        # it and retries once); anything else is an empty reply
        # (caller retries once, then names it plainly).
        if not oc_health(2):
            result["error"] = "OpenCode backend was killed in background"
            state["_last_error_kind"] = "kill"
        elif result.get("saw_event"):
            result["error"] = "OpenCode returned no reply (empty session end)"
            state["_last_error_kind"] = "empty"
        else:
            result["error"] = "OpenCode returned no reply (no events received)"
            state["_last_error_kind"] = "empty"
'''
s=s[:start]+new+s[end:]
# caller: auto-retry once on kill/empty, restart backend first
old='''                if oc_err and classify_limit(oc_err) == "rollover" \\
                        and not _current["stopped"]:'''
new2='''                oc_kind = state.pop("_last_error_kind", None)
                if oc_kind in ("kill", "empty") and not reply \\
                        and not _current["stopped"]:
                    emit({"t": "wait", "text":
                          ("OpenCode \\u0644\\u06d5 \\u0628\\u0627\\u06a9\\u06af\\u0631\\u0627\\u0648\\u0646\\u062f\\u062f\\u0627 \\u06a9\\u0648\\u0698\\u0631\\u0627\\u0648\\u06d5\\u060c \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u062f\\u06d5\\u0633\\u062a\\u06cc \\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0631\\u06ce\\u062a\\u06d5\\u0648\\u06d5 \\u0648 \\u0647\\u06d5\\u0645\\u0627\\u0646 \\u067e\\u0631\\u0633\\u06cc\\u0627\\u0631 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u062f\\u06d5\\u0646\\u06ce\\u0631\\u062f\\u0631\\u06ce\\u062a\\u06d5\\u0648\\u06d5\\u2026"
                           if oc_kind == "kill" else
                           "OpenCode \\u0648\\u06d5\\u06b5\\u0627\\u0645\\u06cc \\u0628\\u06d5\\u062a\\u0627\\u06b5\\u06cc \\u062f\\u0627\\u06cc\\u06d5\\u0648\\u06d5 (\\u0633\\u0646\\u0648\\u0648\\u0631 \\u0646\\u06cc\\u06cc\\u06d5)\\u060c \\u06cc\\u06d5\\u06a9 \\u062c\\u0627\\u0631 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u0647\\u06d5\\u0648\\u06b5 \\u062f\\u06d5\\u062f\\u06d5\\u0645\\u06d5\\u0648\\u06d5\\u2026")})
                    ensure_opencode(wait=120, emit=emit)
                    reply = bridge_turn(text, model.split("/", 1)[1],
                                        state, emit)
                    oc_err = state.pop("_last_error", None)
                    oc_kind = state.pop("_last_error_kind", None)
                    if oc_kind == "kill" and not reply:
                        emit({"t": "error", "text":
                              "OpenCode \\u0644\\u06d5 \\u0628\\u0627\\u06a9\\u06af\\u0631\\u0627\\u0648\\u0646\\u062f\\u062f\\u0627 \\u06a9\\u0648\\u0698\\u0631\\u0627\\u0648\\u06d5 \\u0648 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u062f\\u06d5\\u0633\\u062a\\u06cc \\u067e\\u06ce \\u0646\\u06d5\\u06a9\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5 \\u2014 \\u067e\\u0627\\u062a\\u0631\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u0628\\u06a9\\u06d5 \\u0628\\u06d5 Unrestricted \\u0644\\u06d5 \\u0695\\u06ce\\u06a9\\u062e\\u0633\\u062a\\u0646\\u06cc \\u0626\\u06d5\\u067e\\u06d5\\u06a9\\u06d5\\u062f\\u0627."})
                    elif oc_kind == "empty" and not reply and \\
                            classify_limit(oc_err or "") is None:
                        emit({"t": "error", "text":
                              "OpenCode \\u0648\\u06d5\\u06b5\\u0627\\u0645\\u06cc \\u0628\\u06d5\\u062a\\u0627\\u06b5\\u06cc \\u062f\\u0627\\u06cc\\u06d5\\u0648\\u06d5 \\u0648 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5\\u0634 \\u0647\\u06d5\\u0631 \\u0648\\u0627\\u06cc\\u06d5 \\u2014 \\u0626\\u06d5\\u0645\\u06d5 \\u0633\\u0646\\u0648\\u0648\\u0631 \\u0646\\u06cc\\u06cc\\u06d5\\u060c \\u0645\\u06c6\\u062f\\u06cc\\u0644\\u06ce\\u06a9\\u06cc \\u062a\\u0631 \\u062a\\u0627\\u0642\\u06cc \\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5."})
                if oc_err and classify_limit(oc_err) == "rollover" \\
                        and not _current["stopped"]:'''
assert old in s
s=s.replace(old,new2,1)
p.write_text(s)
print("patched b ok")
