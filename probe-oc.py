import subprocess,os,time,urllib.request,json,signal
PROJ="/data/muse-workspace/projects/opencode-linux-app"
ROOT=PROJ+"/work/claude313/phoneroot"; W=PROJ+"/work/claude313"; TOOLS=PROJ+"/work/claude39/tools"
open("/tmp/shmfile316","a").close()
cmd=[TOOLS+"/proot","-q",TOOLS+"/qemu-aarch64-static","-0","-r",ROOT,"-b","/dev","-b","/dev/pts","-b","/proc","-b","/sys","-b","/tmp/shmfile316:/dev/shm","-w","/root/work","/usr/bin/env","-i","HOME=/root","USER=root","SHELL=/bin/sh","TERM=xterm-256color","LANG=C.UTF-8","TMPDIR=/tmp","PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","/bin/sh","-c","exec opencode serve --port 14096 --hostname 127.0.0.1"]
env={"HOME":"/root","PATH":"/usr/bin:/bin","LD_LIBRARY_PATH":TOOLS+"/proot-libs","PROOT_TMP_DIR":W+"/proot-tmp"}
log=open(W+"/oc-probe.log","w")
p=subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
print("pid",p.pid)
for i in range(60):
    try:
        with urllib.request.urlopen("http://127.0.0.1:14096/global/health",timeout=2) as r:
            print("health",r.status,r.read()[:300]); break
    except Exception as e:
        if p.poll() is not None: print("died",p.poll()); break
        time.sleep(2)
else: print("no health")
