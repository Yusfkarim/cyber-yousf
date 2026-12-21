import hashlib, subprocess, zipfile
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BT = "/data/muse-workspace/tools/android-sdk/build-tools/35.0.0"
import os
os.environ["JAVA_HOME"] = "/data/muse-workspace/tools/jdk17"
for v in ["3.11", "3.12"]:
    apk = PROJ + "/out/cyber-yousf-%s.apk" % v
    p = subprocess.run([BT + "/apksigner", "verify", "--print-certs", apk],
                       capture_output=True, text=True)
    cert = [l for l in (p.stdout + p.stderr).splitlines() if "SHA-256" in l]
    print(v, "apksigner rc", p.returncode, cert[:1])
    z = zipfile.ZipFile(apk)
    icons = {i.filename: hashlib.md5(z.read(i.filename)).hexdigest()
             for i in z.infolist() if "ic_launcher" in i.filename}
    print(v, "icons", icons)
    dex = z.read("classes.dex")
    for s in [b"/dev/shm", b"tailFccLog", b"killStaleFcc", b"3.12-1",
              b"FCC log: ", b"redactSecrets"]:
        print(v, "dex has", s, s in dex)
    bad = z.testzip()
    print(v, "zip testzip", bad)
print("VERIFY-3.12-DONE")
