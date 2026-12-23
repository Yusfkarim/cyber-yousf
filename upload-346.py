#!/usr/bin/env python3
"""3.46 uploads: temp.sh primary (re-download MD5 verified),
GoFile backup. Writes upload-346-results.json."""
import hashlib, json, os, subprocess, urllib.request

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)
results = {}

def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def save():
    with open("upload-346-results.json", "w") as f:
        json.dump(results, f, indent=1)

def temp_sh(path):
    out = subprocess.run(
        ["curl", "-s", "-F", "file=@" + path,
         "https://temp.sh/upload"],
        capture_output=True, text=True, timeout=3600)
    url = out.stdout.strip().splitlines()[-1].strip() if out.stdout else ""
    entry = {"url": url, "size": os.path.getsize(path),
             "md5": md5(path), "raw": out.stdout[-300:]}
    # verify by re-downloading and comparing MD5
    tmp = "/tmp/verify-" + os.path.basename(path)
    dl = subprocess.run(["curl", "-sL", "-o", tmp, url],
                        capture_output=True, text=True, timeout=3600)
    if os.path.exists(tmp):
        entry["redownload_size"] = os.path.getsize(tmp)
        entry["redownload_md5"] = md5(tmp)
        entry["verified"] = entry["redownload_md5"] == entry["md5"]
        os.remove(tmp)
    else:
        entry["verified"] = False
    results["temp:" + path] = entry
    save()
    print("TEMP", path, json.dumps(entry), flush=True)

def gofile(path):
    with urllib.request.urlopen("https://api.gofile.io/servers",
                                timeout=30) as r:
        srv = json.load(r)["data"]["servers"][0]["name"]
    out = subprocess.run(
        ["curl", "-s", "-F", "file=@" + path,
         "https://%s.gofile.io/contents/uploadfile" % srv],
        capture_output=True, text=True, timeout=3600)
    try:
        d = json.loads(out.stdout)
        entry = {"url": d["data"].get("downloadPage"),
                 "size": os.path.getsize(path), "md5": md5(path),
                 "raw": d}
    except Exception:
        entry = {"raw": out.stdout[-500:], "err": out.stderr[-500:]}
    results["gofile:" + path] = entry
    save()
    print("GOFILE", path, json.dumps(entry)[:500], flush=True)

temp_sh("out/cyber-yousf-3.46.apk")
gofile("out/cyber-yousf-3.46.apk")
temp_sh("cyber-yousf-3.46-source.zip")
gofile("cyber-yousf-3.46-screenshots.zip")
print("UPLOAD346 DONE", flush=True)
