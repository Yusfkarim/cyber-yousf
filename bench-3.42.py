#!/usr/bin/env python3
"""3.42 SPEED bench: constants from code + persistence cost measured
on this filesystem + mocked-model simulation (8s/step free model,
0.2s/tool). Run before and after patch; numbers are simulation,
not phone proof."""
import json, os, pathlib, re, tempfile, time
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
c = (ROOT / "app/assets/claude-chat.py").read_text()
java = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
def num(pat, default=None):
    m = re.search(pat, c)
    return float(m.group(1)) if m else default
sleep_prompt = num(r"time\.sleep\(([\d.]+)\)  # let /event subscribe", 0)
sse_ready = "sse_ready" in c
done_wait = num(r"while not done\.wait\(([\d.]+)\)", 1)
job_poll_ms = num(r"\}\},(\d+)\);\n \}catch\(e\)\{\}\}", 1200)
send_poll = num(r"time\.sleep\(([\d.]+)\)\n        except \(BrokenPipeError", 0.25)
cond = "_job_cond" in c
prev_fetch = "prev_msgs = oc_request" in c
prev_cache = "_oc_prev_cache" in c
fast_path = "instant_fast_do" in c
speed_instr = "SPEED_342" in c
sys_cap = num(r"return t\[:(\d+)\]", 12000)
m = re.search(r'FAST_V332 = "(.*?)";', java, re.S)
fast_len = len(m.group(1)) if m else 0
print("constants: sleep_before_prompt=%s sse_ready=%s done_wait=%s "
      "job_poll_ms=%s send_poll=%s cond_wake=%s prev_msg_fetch=%s "
      "prev_cache=%s fast_path=%s speed_instr=%s sys_cap=%s "
      "FAST_V332_chars=%d" % (sleep_prompt, sse_ready, done_wait,
      job_poll_ms, send_poll, cond, prev_fetch, prev_cache,
      fast_path, speed_instr, sys_cap, fast_len))
# persistence: 50 tool events, state ~1.5MB, old=save+fsync+bak copy
# every event (x2 files job+state), new=throttled 0.5s + bak 10s.
tmp = tempfile.mkdtemp(prefix="bench342-")
blob = json.dumps({"sessions": [{"history": [
    {"text": "x" * 3000} for _ in range(500)]}]})
def save(path, bak_always):
    with open(path + ".tmp", "w") as f:
        f.write(blob); f.flush(); os.fsync(f.fileno())
    if bak_always and os.path.exists(path):
        with open(path, "rb") as a, open(path + ".bak", "wb") as b:
            b.write(a.read())
    os.replace(path + ".tmp", path)
for label, saves, bak in (("persist_old_50ev", 100, True),
                          ("persist_new_50ev", 4, False)):
    p = os.path.join(tmp, label + ".json")
    open(p, "w").write(blob)
    t0 = time.time()
    for _ in range(saves):
        save(p, bak)
    print("%s: %.3fs (%d saves of %.1fMB)" % (
        label, time.time() - t0, saves, len(blob) / 1e6))
# mocked model: 6 independent commands
MODEL, TOOL, N = 8.0, 0.2, 6
old = N * (MODEL + TOOL) + sleep_prompt + job_poll_ms / 2000
new_batch = 2 * MODEL + TOOL + (0.02 if sse_ready else sleep_prompt) \
    + (0.05 if cond else job_poll_ms / 2000)
new_seq = N * (MODEL + TOOL) + (0.02 if sse_ready else sleep_prompt)
print("sim 6 independent cmds, mocked model 8s/step: "
      "old_sequential=%.1fs new_batched=%.1fs new_still_sequential=%.1fs"
      % (old, new_batch, new_seq))
print("sim instant cmd (scroll/back): old=%.1fs (model step) "
      "new=%.2fs (fast/do, no model)" % (MODEL + TOOL, 0.3))
print("BENCH DONE")
