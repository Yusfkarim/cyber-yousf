import base64, io, os, shutil, sys, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = PROJ + "/work/claude39/stage"
W311 = PROJ + "/work/claude311"
ASSET = PROJ + "/app/assets/claude-fcc.tar.gz"

def write(p, s, mode=0o755):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    os.chmod(p, mode)
    print("wrote", p, len(s))

# marker -> forces re-extract on 3.10 phones
marker = STAGE + "/etc/cyber-claude-version"
s = io.open(marker, encoding="utf-8").read()
print("marker before:", s.strip())
s = s.replace("3.10-1", "3.11-1").replace("3.9-1", "3.11-1")
assert "3.11-1" in s
io.open(marker, "w", encoding="utf-8").write(s)
print("marker after:", s.strip())

write(STAGE + "/usr/local/bin/fcc-server", """#!/bin/sh
# Free Claude Code server (Cyber Yousf): localhost only.
export HOST=127.0.0.1
export PORT="${PORT:-8082}"
export FCC_OPEN_BROWSER=false
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export PYTHONPATH=/opt/fcc/src:/opt/fcc/site-packages
export LD_LIBRARY_PATH="/usr/lib:/opt/fcc/site-packages/pydantic_core.libs:/opt/fcc/site-packages/cryptography.libs:/opt/fcc/site-packages/tiktoken.libs:/opt/fcc/site-packages/jiter.libs:/opt/fcc/site-packages/rpds_py.libs:/opt/fcc/site-packages/watchfiles.libs:/opt/fcc/site-packages/fastar.libs:/opt/fcc/site-packages/rignore.libs${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# v3.11: bytecode is precompiled in the bundle (unchecked-hash .pyc next
# to the sources). No PYTHONPYCACHEPREFIX (it would hide the precompiled
# cache and force a slow first-run compile under proot on the phone),
# and no bytecode writes at runtime.
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
[ -f /etc/ssl/certs/ca-certificates.crt ] && export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
mkdir -p /root/.fcc
exec /opt/python3.14/bin/python3.14 -c "import sys; sys.argv[0]='fcc-server'; from free_claude_code.cli.entrypoints import serve; serve()" "$@"
""")

write(STAGE + "/usr/local/bin/claude-fcc", """#!/bin/sh
# Claude Code connected to Free Claude Code (FCC) on 127.0.0.1:8082.
unset ANTHROPIC_API_KEY CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX \\
  CLAUDE_CODE_USE_FOUNDRY CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC \\
  CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST
FCC_PORT="${FCC_PORT:-8082}"
export ANTHROPIC_BASE_URL=http://127.0.0.1:$FCC_PORT
export ANTHROPIC_AUTH_TOKEN=cyber-yousf-local
export CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1
export CLAUDE_CODE_AUTO_MODE_SERVER=0
export CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1
export CLAUDE_CODE_AUTO_COMPACT_WINDOW=190000
export CLAUDE_ENABLE_STREAM_WATCHDOG=0
export CLAUDE_ENABLE_BYTE_WATCHDOG=0
export API_FORCE_IDLE_TIMEOUT=0
export API_TIMEOUT_MS=2147483647
export DISABLE_FEEDBACK_COMMAND=1
export DISABLE_ERROR_REPORTING=1
export IS_SANDBOX=1
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
cd /root/work 2>/dev/null || cd /root
if [ "$1" = "--shell-only" ]; then shift; exec /bin/sh -l; fi
# v3.11: never launch Claude before FCC answers (3.10 gave
# ECONNREFUSED). Wait with a visible counter; the app supervisor
# restarts FCC if it dies, so this wait normally ends in readiness.
fcc_ok() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsS -m 2 http://127.0.0.1:$FCC_PORT/v1/models >/dev/null 2>&1
  else
    wget -q -T 2 -O /dev/null http://127.0.0.1:$FCC_PORT/v1/models
  fi
}
if ! fcc_ok; then
  echo "FCC دەست پێ دەکات، چاوەڕێ بکە… / Waiting for FCC server (127.0.0.1:$FCC_PORT)…"
  waited=0
  while ! fcc_ok; do
    sleep 2
    waited=$((waited + 2))
    if [ $((waited % 10)) -eq 0 ]; then
      echo "…FCC چاوەڕێ دەکرێت (${waited}s) / still waiting for FCC (${waited}s)"
    fi
    if [ "$waited" -ge 900 ]; then
      echo "FCC وەڵام نادات لە 15 خولەکدا — لۆگی ئەپەکە ببینە و Restart دابگرە."
      echo "FCC did not answer in 15 minutes - see app Log, then Restart."
      break
    fi
  done
fi
if fcc_ok; then echo "FCC ئامادەیە ✓ / FCC ready."; fi
echo "Claude Code via FCC (127.0.0.1:$FCC_PORT). Exit Claude to get a shell; run claude-fcc to start again."
/opt/claude-code/claude "$@"
echo ""
echo "Claude exited. Shell ready: claude-fcc = Claude again, fcc-server = FCC server, exit = close."
exec /bin/sh -l
""")

write(STAGE + "/usr/local/bin/cyber-claude-term", """#!/bin/sh
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
exec /usr/local/bin/ttyd -i 127.0.0.1 -p "${CYBER_TERM_PORT:-4099}" -W \\
  -I /usr/local/share/cyber/ttyd-index.html \\
  -t fontSize=15 -t lineHeight=1.25 -t scrollback=8000 \\
  -t titleFixed="Claude Code" \\
  -t "fontFamily=\\"Noto Naskh Arabic\\", monospace" \\
  /usr/local/bin/claude-fcc
""")

# Kurdish/Arabic font: in bundle + embedded in ttyd index (ttyd serves
# only the index file, so the font rides inside it as a data URI).
font_src = W311 + "/NotoNaskhArabic.ttf"
assert os.path.getsize(font_src) > 100000, "font missing"
font_dst = STAGE + "/usr/share/fonts/noto/NotoNaskhArabic.ttf"
os.makedirs(os.path.dirname(font_dst), exist_ok=True)
shutil.copy2(font_src, font_dst)
os.chmod(font_dst, 0o644)
print("font copied", os.path.getsize(font_dst))

index = io.open(W311 + "/ttyd-index-default.html", encoding="utf-8").read()
assert "</head>" in index
b64 = base64.b64encode(open(font_src, "rb").read()).decode()
style = ("<style>@font-face{font-family:'Noto Naskh Arabic';"
         "src:url(data:font/ttf;base64," + b64 + ") format('truetype');"
         "font-weight:100 900;font-style:normal;}"
         ".xterm{font-family:'Noto Naskh Arabic',monospace;}</style>")
index = index.replace("</head>", style + "</head>", 1)
write(STAGE + "/usr/local/share/cyber/ttyd-index.html", index, 0o644)

def rebuild_asset():
    bak = W311 + "/claude-fcc-3.10.tar.gz"
    if not os.path.exists(bak) and os.path.exists(ASSET):
        shutil.copy2(ASSET, bak)
        print("backed up previous asset", os.path.getsize(bak))
    tmp = ASSET + ".new"
    t0 = time.time(); nreg = nsym = 0
    with tarfile.open(tmp, "w:gz", compresslevel=6, dereference=False) as tar:
        for root, dirs, files in os.walk(STAGE):
            dirs.sort()
            for name in sorted(dirs + files):
                p = os.path.join(root, name)
                arc = os.path.relpath(p, STAGE)
                if os.path.isdir(p) and not os.path.islink(p):
                    continue
                if os.path.islink(p):
                    tar.add(p, arcname=arc, recursive=False); nsym += 1
                elif os.path.isfile(p):
                    ti = tar.gettarinfo(p, arcname=arc)
                    ti.type = tarfile.REGTYPE
                    ti.linkname = ""
                    ti.size = os.path.getsize(p)
                    with open(p, "rb") as fh:
                        tar.addfile(ti, fh)
                    nreg += 1
                else:
                    tar.add(p, arcname=arc, recursive=False)
    os.replace(tmp, ASSET)
    print("asset", os.path.getsize(ASSET), "regular", nreg,
          "symlinks", nsym, "seconds", round(time.time() - t0))
    with tarfile.open(ASSET, "r:gz") as tar:
        members = tar.getmembers()
    hard = [m.name for m in members if m.islnk()]
    by = {m.name: m for m in members}
    print("members", len(members), "hardlinks", len(hard))
    assert not hard
    for n in ["opt/claude-code/claude", "usr/local/bin/fcc-server",
              "usr/local/bin/claude-fcc", "usr/local/bin/ttyd",
              "usr/local/bin/cyber-claude-term",
              "usr/local/share/cyber/ttyd-index.html",
              "usr/share/fonts/noto/NotoNaskhArabic.ttf",
              "etc/cyber-claude-version",
              "usr/lib/libgcc_s-0bf60adc.so.1"]:
        m = by.get(n)
        print(n, bool(m), m.size if m else "-")
        assert m and m.isfile() and m.size > 0, n
    bad = [m.name for m in members if m.name.endswith("/.env")
           or "/.fcc/" in m.name or m.name.endswith(".db")]
    print("bad members", bad[:10], len(bad))
    assert not bad
    pyc = [m.name for m in members if m.name.endswith(".pyc")]
    print("pyc members", len(pyc))
    print("BUNDLE-3.11-OK")

if __name__ == "__main__":
    rebuild_asset()
