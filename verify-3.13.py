import hashlib, io, os, subprocess, tarfile, zipfile
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BT = "/data/muse-workspace/tools/android-sdk/build-tools/35.0.0"
os.environ["JAVA_HOME"] = "/data/muse-workspace/tools/jdk17"
for v in ["3.12", "3.13"]:
    apk = PROJ + "/out/cyber-yousf-%s.apk" % v
    p = subprocess.run([BT + "/apksigner", "verify", "--print-certs", apk],
                       capture_output=True, text=True)
    cert = [l for l in (p.stdout + p.stderr).splitlines() if "SHA-256" in l]
    print(v, "apksigner rc", p.returncode, cert[:1], flush=True)
    z = zipfile.ZipFile(apk)
    icons = {i.filename: hashlib.md5(z.read(i.filename)).hexdigest()
             for i in z.infolist() if "ic_launcher" in i.filename}
    print(v, "icons", icons, flush=True)
    dex = z.read("classes.dex")
    for s in [b"3.13-1", b"Claude bundle upgrade", b"sentinel missing/stale",
              b"FCC log: (stdout empty)", b"FCC log: (server.log empty)",
              b"pumpOutputToFile", b"fcc-stdout.log",
              b"cyber-bundle-", b"/dev/shm", b"redactSecrets"]:
        print(v, "dex has", s, s in dex, flush=True)
    print(v, "zip testzip", z.testzip(), flush=True)
    if v == "3.13":
        info = z.getinfo("assets/claude-fcc.tar.gz")
        print(v, "asset size in apk", info.file_size, flush=True)
        data = z.read("assets/claude-fcc.tar.gz")
        print(v, "asset md5", hashlib.md5(data).hexdigest(), flush=True)
        print(v, "asset file md5",
              hashlib.md5(open(PROJ + "/app/assets/claude-fcc.tar.gz", "rb").read()).hexdigest(),
              flush=True)
        names = []
        lc_ok = False
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for m in tar:
                if m.name in ("etc/cyber-claude-version",
                              "etc/cyber-bundle-3.13-1.ok",
                              "opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc"):
                    names.append(m.name)
                if m.name == "opt/fcc/src/free_claude_code/config/logging_config.py":
                    t = tar.extractfile(m).read().decode()
                    lc_ok = "except Exception:" in t and "enqueue=False" in t
        print(v, "tar special members", names, "logging patched", lc_ok, flush=True)
print("VERIFY-3.13-DONE")
