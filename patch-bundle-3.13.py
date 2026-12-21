import io, os, shutil, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = PROJ + "/work/claude39/stage"
W313 = PROJ + "/work/claude313"
ASSET = PROJ + "/app/assets/claude-fcc.tar.gz"
os.makedirs(W313, exist_ok=True)

# Stage marker kept for reference only: from 3.13 the marker is NOT in
# the tar. etc/ extracts first, so an interrupted extraction used to
# mark the new bundle version while old FCC code was still on disk.
marker = STAGE + "/etc/cyber-claude-version"
s = io.open(marker, encoding="utf-8").read()
print("marker before:", s.strip())
s = s.replace("3.12-1", "3.13-1")
assert "3.13-1" in s
io.open(marker, "w", encoding="utf-8").write(s)
print("marker after (stage only, excluded from tar):", s.strip())

# Sentinel file the app verifies after extraction (plus the patched
# logging_config content and absence of the stale unchecked-hash pyc).
sentinel = STAGE + "/etc/cyber-bundle-3.13-1.ok"
io.open(sentinel, "w", encoding="utf-8", newline="\n").write(
    "3.13-1 loguru-fallback sentinel\n")
os.chmod(sentinel, 0o644)
print("sentinel written", sentinel)

# Logging fallback must be present; stale pyc must be absent.
lc = STAGE + "/opt/fcc/src/free_claude_code/config/logging_config.py"
src = io.open(lc, encoding="utf-8").read()
assert "except Exception:" in src and "enqueue=False" in src, "logging fix missing"
pyc = STAGE + "/opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc"
assert not os.path.exists(pyc), "stale logging pyc in stage"
print("logging_config patched, no stale pyc in stage")

# fcc-server wrapper: make sure the log dir exists so server.log can
# be created even if FCC dies very early.
fs = STAGE + "/usr/local/bin/fcc-server"
s = io.open(fs, encoding="utf-8").read()
if "/root/.fcc/logs" not in s:
    assert "mkdir -p /root/.fcc\n" in s
    s = s.replace("mkdir -p /root/.fcc\n",
                  "mkdir -p /root/.fcc /root/.fcc/logs\n")
    io.open(fs, "w", encoding="utf-8", newline="\n").write(s)
    os.chmod(fs, 0o755)
    print("fcc-server: logs dir mkdir added")
else:
    print("fcc-server: logs dir already present")

EXCLUDE = {"etc/cyber-claude-version"}

def rebuild_asset():
    bak = W313 + "/claude-fcc-3.12.tar.gz"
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
                if arc in EXCLUDE:
                    print("excluded from tar:", arc)
                    continue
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
        by = {m.name: m for m in members}
        assert "etc/cyber-claude-version" not in by, "marker must not be in tar"
        assert "etc/cyber-bundle-3.13-1.ok" in by, "sentinel missing"
        lc_member = by["opt/fcc/src/free_claude_code/config/logging_config.py"]
        lc_text = tar.extractfile(lc_member).read().decode("utf-8")
        assert "except Exception:" in lc_text and "enqueue=False" in lc_text
        assert "opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc" not in by
        fs_text = tar.extractfile(by["usr/local/bin/fcc-server"]).read().decode()
        assert "/root/.fcc/logs" in fs_text
    hard = [m.name for m in members if m.islnk()]
    print("members", len(members), "hardlinks", len(hard))
    assert not hard
    for n in ["opt/claude-code/claude", "usr/local/bin/fcc-server",
              "usr/local/bin/claude-fcc", "usr/local/bin/ttyd",
              "usr/local/bin/cyber-claude-term",
              "usr/local/share/cyber/ttyd-index.html",
              "usr/share/fonts/noto/NotoNaskhArabic.ttf",
              "etc/cyber-bundle-3.13-1.ok",
              "usr/lib/libgcc_s-0bf60adc.so.1"]:
        m = by.get(n)
        print(n, bool(m), m.size if m else "-")
        assert m and m.isfile() and m.size > 0, n
    bad = [m.name for m in members if m.name.endswith("/.env")
           or "/.fcc/" in m.name or m.name.endswith(".db")]
    print("bad members", bad[:10], len(bad))
    assert not bad
    print("BUNDLE-3.13-OK")

if __name__ == "__main__":
    rebuild_asset()
