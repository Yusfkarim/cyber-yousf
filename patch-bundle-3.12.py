import io, os, shutil, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = PROJ + "/work/claude39/stage"
W312 = PROJ + "/work/claude312"
ASSET = PROJ + "/app/assets/claude-fcc.tar.gz"
os.makedirs(W312, exist_ok=True)

# marker -> forces re-extract on 3.11 phones
marker = STAGE + "/etc/cyber-claude-version"
s = io.open(marker, encoding="utf-8").read()
print("marker before:", s.strip())
s = s.replace("3.11-1", "3.12-1")
assert "3.12-1" in s
io.open(marker, "w", encoding="utf-8").write(s)
print("marker after:", s.strip())

# v3.12 root-cause fix: loguru enqueue=True needs multiprocessing
# semaphores in /dev/shm, which Android does not provide. The old code
# only caught PermissionError, so configure_logging raised OSError
# after logger.remove() -> no sinks -> FCC exited 1 silently on phone.
lc = STAGE + "/opt/fcc/src/free_claude_code/config/logging_config.py"
src = io.open(lc, encoding="utf-8").read()
old = """    try:
        # enqueue uses multiprocessing semaphores, which some sandboxes deny.
        return logger.add(log_path, enqueue=True, **options)
    except PermissionError:
        return logger.add(log_path, enqueue=False, **options)"""
new = """    try:
        # enqueue uses multiprocessing semaphores in /dev/shm, which
        # Android/proot does not provide (ENOENT/ENOTDIR, not just
        # PermissionError). Any failure must fall back, never kill FCC.
        return logger.add(log_path, enqueue=True, **options)
    except Exception:
        return logger.add(log_path, enqueue=False, **options)"""
assert old in src, "logging_config pattern not found"
io.open(lc, "w", encoding="utf-8", newline="\n").write(src.replace(old, new))
print("logging_config patched")
# unchecked-hash pyc would shadow the patched source: remove it
pyc = STAGE + "/opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc"
if os.path.exists(pyc):
    os.remove(pyc)
    print("removed stale logging_config pyc")

def rebuild_asset():
    bak = W312 + "/claude-fcc-3.11.tar.gz"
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
        by = {m.name: m for m in members}
        lc_member = by["opt/fcc/src/free_claude_code/config/logging_config.py"]
        lc_text = tar.extractfile(lc_member).read().decode("utf-8")
        assert "except Exception:" in lc_text and "enqueue=False" in lc_text
        assert "opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc" not in by
        marker_text = tar.extractfile(by["etc/cyber-claude-version"]).read().decode()
        assert marker_text.startswith("3.12-1"), marker_text
    hard = [m.name for m in members if m.islnk()]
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
    print("BUNDLE-3.12-OK")

if __name__ == "__main__":
    rebuild_asset()
