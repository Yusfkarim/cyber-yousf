import os, shutil, sys
P = "/data/muse-workspace/projects/opencode-linux-app"
def rd(p): return open(os.path.join(P,p), encoding="utf-8").read()
def wr(p,s): open(os.path.join(P,p),"w",encoding="utf-8").write(s)
def rep(p, old, new, cnt=1):
    s = rd(p)
    assert old in s, f"NOT FOUND in {p}: {old[:120]}"
    wr(p, s.replace(old, new, cnt))
    print("patched", p)

# backups
for f in ["README.md","build.sh","build_icon.py","app/AndroidManifest.xml",
          "app/src/com/yusf/opencodelinux/MainActivity.java","app/assets/netid"]:
    src=os.path.join(P,f); dst=src+".bak-1.4"
    if not os.path.exists(dst): shutil.copyfile(src,dst)
print("backups ok")

# ---- manifest: version + roundIcon (permanent owner icon) ----
rep("app/AndroidManifest.xml",'android:versionCode="5"','android:versionCode="6"')
rep("app/AndroidManifest.xml",'android:versionName="1.4"','android:versionName="1.5"')
rep("app/AndroidManifest.xml",'android:icon="@mipmap/ic_launcher"',
    'android:icon="@mipmap/ic_launcher"\n        android:roundIcon="@mipmap/ic_launcher"')

# ---- build.sh: permanent icon, never regenerate; 1.5 apk name ----
rep("build.sh",
"""# icon (Cyber Yusf hacker)
python3 build_icon.py""",
"""# PERMANENT ICON (owner-chosen 2026-12-16, Anonymous mask / green circuits):
# app/icon-source.png + app/res/mipmap-*/ic_launcher.png are the owner's icon.
# Keep it in EVERY version. NEVER remove, replace or regenerate it.
# build_icon.py only resizes app/icon-source.png into the mipmap densities.
python3 build_icon.py""")
s=rd("build.sh"); wr("build.sh", s.replace("cyber-yusf-1.4.apk","cyber-yusf-1.5.apk"))
print("build.sh apk name 1.5")

# ---- build_icon.py: resize owner source only, never draw a new icon ----
wr("build_icon.py", '''# PERMANENT ICON - owner-chosen 2026-12-16 (Anonymous mask, green circuits).
# Source of truth: app/icon-source.png (512x512). This script ONLY resizes it
# into the Android mipmap densities. NEVER draw/generate a different icon and
# NEVER remove this icon in any version - explicit owner instruction:
# "make this its icon in every version, do not remove it".
import os
from PIL import Image

SRC = "app/icon-source.png"
DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
img = Image.open(SRC).convert("RGB")
for name, size in DENSITIES.items():
    d = f"app/res/mipmap-{name}"
    os.makedirs(d, exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(f"{d}/ic_launcher.png")
print("permanent owner icon installed at all densities from", SRC)
''')
print("build_icon.py rewritten (resize-only)")

# ---- netid: proxy-fetch / proxy-list ----
fetch_fn = r'''
# ---- free proxy fetching (v1.5) ----
# WARNING: free proxies are UNTRUSTED. The proxy owner can see unencrypted
# traffic and metadata; HTTPS content stays encrypted. Slow/unreliable.
# Do NOT use for passwords, banking or private accounts.
proxy_sources() {
  # $1 = socks5|http ; prints one URL per line (tested working 2026-12-16)
  if [ "$1" = "http" ]; then
    echo "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"
    echo "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/http.txt"
    echo "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=all"
  else
    echo "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt"
    echo "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=10000&country=all"
    echo "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt"
    echo "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt"
  fi
}

fetch_candidates() {
  # $1 = type, $2 = output file (normalized ip:port, deduped, shuffled, capped)
  : > "$2.raw"
  ok=0
  for u in $(proxy_sources "$1"); do
    if curl -sL --noproxy '*' --max-time 15 "$u" 2>/dev/null | head -n 1500 >> "$2.raw"; then
      ok=$((ok+1))
    fi
  done
  sed -e 's/\r//g' -e 's/^[a-z0-9]*:\/\///' -e 's/[[:space:]]//g' "$2.raw" \
    | grep -E '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}:[0-9]{1,5}$' \
    | sort -u > "$2.all"
  # shuffle so we do not always test the same head of list
  if command -v shuf >/dev/null 2>&1; then
    shuf "$2.all" | head -n 80 > "$2"
  else
    awk 'BEGIN{srand()} {print rand()"\t"$0}' "$2.all" | sort -n | cut -f2 | head -n 80 > "$2"
  fi
  echo "$ok"
}

proxy_fetch() {
  ptype=${1:-socks5}
  case "$ptype" in socks5|http) ;; *)
    echo "ERROR: usage: netid proxy-fetch [socks5|http]" >&2; return 1 ;; esac
  echo "Fetching free $ptype proxies (public lists)..."
  echo "WARNING: free proxies are UNTRUSTED - owner can see unencrypted traffic"
  echo "and metadata (HTTPS content stays encrypted). Do not use for passwords"
  echo "or banking. Slow/unreliable; fetch again if it stops working."
  tmpd=$(mktemp -d 2>/dev/null || echo /tmp/netid-proxy.$$)
  mkdir -p "$tmpd"
  nsrc=$(fetch_candidates "$ptype" "$tmpd/cand")
  total=$(wc -l < "$tmpd/cand.all" | tr -d ' ')
  ncand=$(wc -l < "$tmpd/cand" | tr -d ' ')
  echo "sources ok: $nsrc, unique candidates: $total, testing: $ncand (parallel, 6s each)..."
  if [ "$ncand" -eq 0 ]; then
    echo "ERROR: no candidates fetched (no internet, or all lists down). Previous proxy unchanged: ${CYBER_PROXY:-OFF}" >&2
    rm -rf "$tmpd"; return 1
  fi
  export NETID_PTYPE="$ptype"
  # test each candidate through the proxy; output: seconds candidate egress-ip
  xargs -P 20 -n 1 sh -c '
    cand=$1
    if [ "$NETID_PTYPE" = "http" ]; then
      out=$(curl -s --noproxy "*" --max-time 6 -x "http://$cand" https://api.ipify.org -w "\n%{time_total}" 2>/dev/null)
    else
      out=$(curl -s --noproxy "*" --max-time 6 --socks5-hostname "$cand" https://api.ipify.org -w "\n%{time_total}" 2>/dev/null)
    fi
    ip=$(echo "$out" | head -n 1 | tr -d " \r")
    t=$(echo "$out" | tail -n 1)
    case "$ip" in
      [0-9]*.[0-9]*.[0-9]*.[0-9]*) echo "$t $cand $ip" ;;
    esac
  ' _ < "$tmpd/cand" > "$tmpd/results" 2>/dev/null
  nwork=$(wc -l < "$tmpd/results" | tr -d ' ')
  echo "working proxies found: $nwork / $ncand tested"
  if [ "$nwork" -eq 0 ]; then
    echo "ERROR: no working free proxy found this time. Previous proxy unchanged: ${CYBER_PROXY:-OFF}" >&2
    echo "Try again (lists change), or: netid proxy-fetch http" >&2
    rm -rf "$tmpd"; return 1
  fi
  best=$(sort -n "$tmpd/results" | head -n 1)
  btime=$(echo "$best" | cut -d" " -f1)
  bcand=$(echo "$best" | cut -d" " -f2)
  bip=$(echo "$best" | cut -d" " -f3)
  rm -rf "$tmpd"
  url="$ptype://$bcand"
  parse_proxy "$url" || { echo "ERROR: chosen proxy invalid: $url" >&2; return 1; }
  CYBER_PROXY=$url; save_cfg; write_proxychains "$url"
  echo "FREE PROXY APPLIED: $url  (response ${btime}s)"
  echo "new public IP (egress): $bip"
  echo "proxychains4 + proxy env written. RESTART OpenCode so its traffic uses it."
  echo "Verify: netid public-ip    Turn off: netid proxy off    Fetch another: netid proxy-fetch"
  show_id
}

proxy_list() {
  ptype=${1:-socks5}
  case "$ptype" in socks5|http) ;; *)
    echo "ERROR: usage: netid proxy-list [socks5|http]" >&2; return 1 ;; esac
  tmpd=$(mktemp -d 2>/dev/null || echo /tmp/netid-proxy.$$)
  mkdir -p "$tmpd"
  nsrc=$(fetch_candidates "$ptype" "$tmpd/cand")
  total=$(wc -l < "$tmpd/cand.all" | tr -d ' ')
  echo "free $ptype proxies: sources ok $nsrc, unique $total (showing 50, not tested/applied)"
  head -n 50 "$tmpd/cand.all"
  echo "Apply a tested one automatically: netid proxy-fetch $ptype"
  rm -rf "$tmpd"
}

'''
rep("app/assets/netid", "\nusage() {", fetch_fn + "usage() {")
rep("app/assets/netid",
"  netid proxy off               proxy off (direct connection)\n",
"  netid proxy off               proxy off (direct connection)\n"
"  netid proxy-fetch [socks5|http]  fetch+test free proxies, apply fastest working\n"
"  netid proxy-list [socks5|http]   list free proxy candidates (not applied)\n")
rep("app/assets/netid",
"  public-ip) public_ip ;;",
"  proxy-fetch) proxy_fetch \"${2:-socks5}\" ;;\n"
"  proxy-list) proxy_list \"${2:-socks5}\" ;;\n"
"  public-ip) public_ip ;;")
os.chmod(os.path.join(P,"app/assets/netid"), 0o755)

# ---- MainActivity: Fetch free proxy button + warning + longer guest timeout ----
MA="app/src/com/yusf/opencodelinux/MainActivity.java"
rep(MA,
'''        accessButton(accessCol, "Proxy OFF", v -> { proxyInput.setText(""); applyProxyUi("off"); });''',
'''        accessButton(accessCol, "Proxy OFF", v -> { proxyInput.setText(""); applyProxyUi("off"); });
        accessButton(accessCol, "Fetch free proxy (\\u067e\\u0695\\u06c6\\u06a9\\u0633\\u06cc \\u0641\\u0631\\u06cc \\u0628\\u0647\\u06ce\\u0646\\u06d5)", v -> new Thread(() -> {
            if (!setupDone) {
                accessLog("Linux still setting up; wait for OpenCode, then Fetch free proxy.\\n");
                return;
            }
            accessLog("Fetching free proxy: downloading public lists and testing"
                    + " candidates (up to ~90s)...\\n"
                    + "WARNING: free proxies are UNTRUSTED - the owner can see"
                    + " unencrypted traffic/metadata (HTTPS content stays encrypted)."
                    + " Do not use for passwords/banking.\\n");
            String out = runGuest("netid proxy-fetch socks5", 150);
            accessLog(out);
            String[] c = readNetidConfig();
            ui.post(() -> { if (proxyInput != null) proxyInput.setText(c[2]); });
        }).start());
        TextView freeProxyWarn = new TextView(this);
        freeProxyWarn.setText("Free proxy = untrusted + slow/unreliable. HTTPS content stays"
                + " encrypted, metadata visible. Never passwords/banking."
                + " After fetching, restart OpenCode. Terminal: netid proxy-fetch");
        freeProxyWarn.setTextColor(Color.rgb(255, 200, 150));
        freeProxyWarn.setPadding(16, 4, 16, 8);
        accessCol.addView(freeProxyWarn);''')
rep(MA,
'''    private String runGuest(String cmd) {''',
'''    private String runGuest(String cmd) { return runGuest(cmd, 45); }

    private String runGuest(String cmd, int timeoutSeconds) {''')
rep(MA, "if (!p.waitFor(45, TimeUnit.SECONDS)) {",
        "if (!p.waitFor(timeoutSeconds, TimeUnit.SECONDS)) {")
# PHONE.md / agents hints mention proxy-fetch
s=rd(MA)
s=s.replace("netid proxy socks5://host:port (or http://host:port), verify netid public-ip, off: netid proxy off.",
            "netid proxy socks5://host:port (or http://host:port), verify netid public-ip, off: netid proxy off. Free proxy: netid proxy-fetch [socks5|http] (untrusted, tested+applied automatically).")
wr(MA,s); print("MainActivity hints updated")

# ---- README v1.5 ----
readme = rd("README.md")
readme += '''
## v1.5 (versionCode 6) - permanent icon + free-proxy fetcher
- PERMANENT ICON (owner-chosen 2026-12-16): Anonymous mask / green circuits.
  Source: app/icon-source.png (512x512); densities in app/res/mipmap-*/
  ic_launcher.png (48/72/96/144/192), manifest icon + roundIcon.
  build_icon.py ONLY resizes app/icon-source.png - it never draws a new icon.
  OWNER RULE: keep this icon in EVERY version, never remove/replace it.
- Free proxy fetcher: Terminal `netid proxy-fetch` (socks5 default) or
  `netid proxy-fetch http`; `netid proxy-list [socks5|http]` lists candidates.
  Access tab: "Fetch free proxy" button (shows progress + chosen proxy +
  new public IP; Proxy OFF unchanged). Sources (tested 2026-12-16):
  monosans/proxy-list, ProxyScrape API, TheSpeedX/SOCKS-List, proxifly
  free-proxy-list (socks5). Candidates deduped/shuffled, up to 80 tested in
  parallel (curl through proxy to api.ipify.org, 6s each), fastest working
  one applied via proxychains4 + proxy env; if none work, previous proxy is
  left unchanged. Restart OpenCode after fetching. Timeout-bounded (~90s).
- WARNING: free proxies are UNTRUSTED - the proxy owner can see unencrypted
  traffic and metadata (HTTPS content stays encrypted). Slow/unreliable.
  Do NOT use for passwords, banking or private accounts.
'''
wr("README.md", readme); print("README v1.5 appended")
print("PATCH15 DONE")
