import subprocess, os, time, json, urllib.request, sys
key = os.environ["JK"]
env=dict(os.environ, JARVIS_API_KEY=key, JARVIS_ADAPTER_PORT="14098",
         http_proxy="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9", all_proxy="socks5://127.0.0.1:9")
p=subprocess.Popen(["python3","app/assets/jarvis-adapter.py"],env=env,stderr=subprocess.PIPE,text=True)
time.sleep(1)
try:
    t0=time.time(); req=urllib.request.Request("http://127.0.0.1:14098/v1/chat/completions",
        data=json.dumps({"model":"gpt-6.1-sol","stream":True,"messages":[{"role":"user","content":"Reply with exactly: OK"}]}).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer JARVIS_KEY_IN_ACCESS"})
    text=""
    with urllib.request.urlopen(req,timeout=180) as r:
        for line in r: text+=line.decode()
    print(f"REAL total={time.time()-t0:.1f}s done={'[DONE]' in text} hasOK={'OK' in text} len={len(text)}")
    print("REAL PASS" if "[DONE]" in text and "OK" in text else "REAL FAIL")
finally:
    p.terminate()
    err=p.stderr.read() if p.stderr else ""
    print("adapter log tail:", err[-300:].replace(key,"<redacted>"))
