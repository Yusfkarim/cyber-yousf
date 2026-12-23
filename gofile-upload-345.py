#!/usr/bin/env python3
"""Upload files to GoFile, write JSON results to upload-345-results.json."""
import json, subprocess, sys, urllib.request

def server():
    with urllib.request.urlopen("https://api.gofile.io/servers",
                                timeout=30) as r:
        d = json.load(r)
    return d["data"]["servers"][0]["name"]

results = {}
srv = server()
for path in sys.argv[1:]:
    out = subprocess.run(
        ["curl", "-s", "-F", "file=@" + path,
         "https://%s.gofile.io/contents/uploadfile" % srv],
        capture_output=True, text=True, timeout=3600)
    try:
        results[path] = json.loads(out.stdout)
    except Exception:
        results[path] = {"raw": out.stdout[-500:], "err": out.stderr[-500:]}
    with open("upload-345-results.json", "w") as f:
        json.dump(results, f, indent=1)
    print(path, json.dumps(results[path])[:600], flush=True)
print("UPLOAD DONE")
