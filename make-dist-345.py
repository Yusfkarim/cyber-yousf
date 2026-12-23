#!/usr/bin/env python3
"""Stage clean 3.45 source, secret-scan, zip source + screenshots.

The tor bundle binary (app/assets/tor-bundle.tar.gz, 7,542,238
bytes) is NOT in the source zip (same rule as rootfs.tar.gz);
TOR-BUNDLE.txt in the zip explains how to rebuild it exactly with
make-tor-bundle.py (pinned Alpine v3.22 aarch64 packages + SHA256).
"""
import hashlib, io, os, re, shutil, zipfile

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
STAGE = os.path.join(ROOT, "dist-src-3.45")
os.chdir(ROOT)
if os.path.isdir(STAGE):
    shutil.rmtree(STAGE)
os.makedirs(STAGE)


def copy(rel):
    dst = os.path.join(STAGE, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(os.path.join(ROOT, rel), dst)


for f in ("README.md", "build.sh", "build_icon.py", "build_rootfs.py",
          "make-tor-bundle.py", "test-3.45.py", "shot345.js",
          "shot344.js", "make-dist-345.py", "gofile-upload-345.py",
          "app/AndroidManifest.xml"):
    if os.path.exists(f):
        copy(f)

for base in ("app/src", "app/res", "app/assets"):
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in files:
            if (".bak-" in fn or fn in ("rootfs.tar.gz",
                                        "tor-bundle.tar.gz")):
                continue
            copy(os.path.join(dirpath, fn))

# TOR-BUNDLE.txt note (bundle binary excluded, script+hashes in)
bundle = os.path.join(ROOT, "app/assets/tor-bundle.tar.gz")
data = open(bundle, "rb").read()
note = """Cyber Yousf 3.45 - tor bundle note
==================================
app/assets/tor-bundle.tar.gz is NOT included in this source zip
(binary bundle, same rule as rootfs.tar.gz). It IS inside the
3.45 APK. To rebuild it byte-for-byte:

    python3 make-tor-bundle.py

That downloads the pinned Alpine v3.22 aarch64 packages from
dl-cdn.alpinelinux.org, verifies each SHA256 pin, and writes
app/assets/tor-bundle.tar.gz deterministically:
  tor        0.4.9.18-r0  community  usr/bin/tor
  privoxy    3.0.34-r3    main       usr/sbin/privoxy
  lyrebird   0.6.1-r6     community  usr/bin/lyrebird (+obfs4proxy)
  libseccomp 2.6.2-r0     main       usr/lib/libseccomp.so.2.6.2
Bundle as shipped in 3.45:
  size   %d bytes
  md5    %s
  sha256 %s
build.sh fails with a clear message if the bundle is missing.
""" % (len(data), hashlib.md5(data).hexdigest(),
       hashlib.sha256(data).hexdigest())
with open(os.path.join(STAGE, "TOR-BUNDLE.txt"), "w") as f:
    f.write(note)

# secret scan
bad = []
pat = re.compile(r"(BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|sk-[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
                 r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")
listing = []
for dirpath, dirs, files in os.walk(STAGE):
    for fn in files:
        p = os.path.join(dirpath, fn)
        rel = os.path.relpath(p, STAGE)
        listing.append(rel)
        if fn.endswith((".jks", ".keystore", ".pem", ".key", ".apk")):
            bad.append(rel + " (key/binary file)")
        if fn in ("rootfs.tar.gz", "tor-bundle.tar.gz"):
            bad.append(rel + " (bundle binary must stay out)")
        try:
            t = io.open(p, encoding="utf-8", errors="ignore").read()
            if pat.search(t):
                bad.append(rel + " (secret pattern)")
        except Exception:
            pass
print("source files:", len(listing))
for rel in sorted(listing):
    print(" ", rel)
print("secret scan bad:", bad)
assert not bad


def make_zip(src_dir, out_name, arc_prefix=""):
    out = os.path.join(ROOT, out_name)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirs, files in os.walk(src_dir):
            for fn in sorted(files):
                p = os.path.join(dirpath, fn)
                z.write(p, arc_prefix + os.path.relpath(p, src_dir))
    data = open(out, "rb").read()
    print(out_name, len(data), hashlib.md5(data).hexdigest())
    return out


make_zip(STAGE, "cyber-yousf-3.45-source.zip", "cyber-yousf-3.45/")
make_zip(os.path.join(ROOT, "tmp345/shots"),
         "cyber-yousf-3.45-screenshots.zip", "shots345/")
print("DIST OK")
