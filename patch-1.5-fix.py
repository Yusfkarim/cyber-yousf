
p="/data/muse-workspace/projects/opencode-linux-app/app/assets/netid"
s=open(p).read()
s=s.replace("curl -sL --noproxy \x27*\x27 --max-time 15", "curl -sL --proxy \"\" --max-time 15")
s=s.replace("curl -s --noproxy \"*\" --max-time 6 -x", "env -u http_proxy -u https_proxy -u all_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY curl -s --max-time 6 -x")
s=s.replace("curl -s --noproxy \"*\" --max-time 6 --socks5-hostname", "env -u http_proxy -u https_proxy -u all_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY curl -s --max-time 6 --socks5-hostname")
assert "--noproxy" not in s, [l for l in s.splitlines() if "noproxy" in l]
open(p,"w").write(s)
print("netid noproxy fix ok")
