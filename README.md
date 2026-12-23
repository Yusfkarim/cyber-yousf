# Cyber Yousf (OpenCode Linux, Android)

## Permanent rules (owner, standing - every version, every change)
- Icon: the Anonymous-mask / green-circuit icon chosen 2026-12-16 is
  PERMANENT. Keep it in every version; never remove or replace it.
- Signer: same signing key every version (e79da5f8...), installs over
  the previous version keeping app data.
- Slim APK: the Claude/FCC bundle is NOT inside the APK (downloaded
  in-app, resumable + SHA256). build.sh fails if it returns.
- GitHub + source zip (owner rule 2026-12-21): EVERY Cyber Yousf
  change is pushed directly to the private GitHub repo
  (Yusfkarim/cyber-yousf) too, and the source-code zip is delivered
  together with the APK.
- No secrets in repo/zip: never include keystore/signing files
  (.jks/.keystore/key.properties), API keys, tokens, .env values,
  bundle binaries, APKs or build outputs in the GitHub repo or the
  source zip. Verify the file listing before upload/push.
- Auto-accept stays ON. Kurdish (Sorani) joined letters, RTL, big
  clear font; OpenCode itself stays in original English.

## v3.46 (2026-12-24) - Tor really routes the app, other apps keep working

- Phone evidence on 3.45: Tor panel connected/rotating (exit
  185.150.28.13) but OpenCode shell curl and netid returned the
  real Asiacell IP 204.154.201.212. Causes: agents kept the env
  from spawn time ("routing at next start"), phone-shell commands
  ran on the Android host outside the Alpine env (global proxy
  does not affect shell curl), claude-chat stripped proxy vars
  for the Claude CLI (bash children leaked), provider/Jarvis
  fetches were frozen/forced-direct, and the panel only verified
  its own privoxy exit, never real agent traffic. Also: with Tor
  on, his other apps stopped working (3.45 defaulted the Shizuku
  global HTTP proxy ON).
- Immediate re-route: toggling Tor ON/OFF (or app start with Tor
  previously on) automatically restarts only the mismatched
  agents (OpenCode serve, FCC supervisor, Claude terminal, Jarvis
  adapter; Alpine terminal env updated in place) with proxy env
  http/https=http://127.0.0.1:8119, all_proxy=socks5h://127.0.0.1:9052,
  NO_PROXY=127.0.0.1,localhost. Sessions/work on disk preserved;
  an in-flight stream may briefly interrupt and reattach. No
  "next start" anywhere.
- Every spawn path audited: OpenCode serve, FCC, claude-chat
  (per-request provider/zen opener from live Tor state, localhost
  no-proxy opener, Claude CLI + bash children inherit Tor env,
  bash tool env applied at spawn), Jarvis adapter (per-request,
  no forced-direct), Java external HTTP (explicit privoxy proxy
  when Tor on, NO_PROXY when off), Alpine terminal, and
  phone-bridge/Shizuku/root/app host shell (export proxy prefix
  injected into every host-shell command). Privoxy forwards
  127.0.0.1/localhost direct so FCC/OpenCode/bridge endpoints
  never enter Tor. Model instruction blocks updated (v346):
  never unset proxy vars, never claim direct while Tor is on.
- Panel traffic verification: after connect/rotate/reroute and
  every health cycle, a real child curl with only the agent proxy
  env fetches the public IP; panel shows the real traffic IP,
  green only when it is not the real IP, red Kurdish bypass
  warning + automatic re-route fix when it equals the real IP.
  Exit-relay IP drift updates the panel exit instead of
  false-alarming. Rotation line IPs are LTR-isolated in RTL.
- Other apps keep working: global/system proxy defaults OFF
  (Tor routes Cyber Yousf itself). One-time 3.46 migration forces
  the 3.45-persisted default OFF and Java auto-clears any stale
  global proxy left by 3.45 on first launch. Manual all-phone
  proxy is set only after a verified external fetch through
  privoxy succeeds; a 5s watchdog (privoxy port, backend state,
  ~30s real fetch) clears it immediately on failure/slowness/
  Tor off so other apps go direct again. Localhost exclusion
  list set/restored. Panel warns honestly in ku/ar/en that a
  global proxy breaks some apps (slow/QUIC) and in-app Tor is
  the reliable route. No VpnService TUN in 3.46 (see report:
  feasible next version, not half-implemented).
- Tor death: agents fall back direct (no hang on dead privoxy),
  Kurdish warning, auto-retry and re-route when Tor returns.
  Fastest-circuit race on connect + every rotate kept.
- Tests: test-3.46.py 79 PASS 0 FAIL; live Tor on build server
  (direct 152.233.61.19 unchanged while Tor on, agent-env IP =
  panel exit 185.243.218.226, host-shell prefix IP = exit,
  localhost through privoxy OK, rotate to 192.42.116.62 with
  agent route following, Tor-kill bounded failure + direct OK,
  privoxy port closed after off). Server-tested, not
  phone-proven until the owner confirms on his phone.

## v3.44 (2026-12-24) - Tor bundled in the APK, zero download

- 3.43 added the IP Changer (Tor, one master switch, auto-rotate
  5 min, Shizuku system proxy, data-cycle second method), but its
  first-use `apk add tor privoxy` download FAILED on the real phone
  even with internet on, and the panel only showed a generic error
  (apk output was discarded). Root-cause evidence: the bundled
  rootfs apk database registers only the 16 minirootfs base
  packages (all other packages were extracted manually at rootfs
  build time), so apk had to fetch the whole tor/privoxy dependency
  tree (8 packages, 7,874,314 bytes; +lyrebird 13,854,752) over SIM
  data through proot DNS (rootfs resolv.conf 1.1.1.1/8.8.8.8, no
  Android DNS bind), with no mirrors, no retry and no error detail.
- 3.44 bundles the exact Alpine v3.22 aarch64 binaries inside the
  APK: `app/assets/tor-bundle.tar.gz` (7,542,238 bytes) with tor
  0.4.9.18-r0, privoxy 3.0.34-r3, lyrebird 0.6.1-r6 (obfs4) and
  libseccomp 2.6.2-r0 (the only tor/privoxy library missing from
  the rootfs; geoip/templates omitted). Rebuild reproducibly with
  `python3 make-tor-bundle.py` (pinned versions/URLs/SHA256; Alpine
  package signatures verified when the pins were created). The
  bundle binary itself is not in GitHub/source zip (see
  TOR-BUNDLE.txt in the source zip); the script + hashes are.
- First switch: Java copies the bundle into Alpine
  (usr/local/share/cyber/), ip-changer.py extracts it locally
  (allow-listed paths, staging + atomic move, marker file,
  self-healing re-extract), verifies `tor --version` and
  `privoxy --version` actually run, then bootstraps. No network
  needed for install. apk remains only as a fallback: 3 mirrors
  (https CDN, http CDN with apk signature verification, leaseweb),
  resolv.conf DNS fix, --timeout 30, backoff, progress.
- Real error detail: last apk/tor/privoxy log lines are stored and
  shown in the panel as an expandable log (ku/ar/en), never only a
  generic message. All 3.43 behaviour kept (master switch, obfs4
  bridge fallback, Shizuku proxy set/restore, stale-proxy cleanup,
  watchdog, auto-rotate NEWNYM verify max 5, Claude/OpenCode
  routing toggle, data-cycle, sessions, stop button, one closed
  thinking card, speed, VPN card genuine-limit only).
- Tests: test-3.44.py (fresh install with download blocked, ELF
  aarch64 + library closure vs rootfs, error-detail surfacing,
  3.43 regression) FAILS: []; live Tor on the build server
  (x86_64 tor/privoxy equivalents, bundle extraction real):
  connected in 7.2s, exit IP != direct, NEWNYM rotation changed
  IP on attempt 1. Server-tested, NOT phone-proven. Tor is slower;
  some apps ignore the system proxy.

## v3.39 (2026-12-22) - no empty thinking cards, bash always shows

- Empty/whitespace/signature-only reasoning parts never render a thinking card (backend emits no empty think, UI creates the card only on visible text, restore drops empty thinking); consecutive reasoning parts merge into one card per command/step, text open by default. Bash/tool cards always render with command, running/done state and expandable output: dedupe only while running, command text always re-sent, history keeps input+output per tool id. All 3.30/3.36/3.37/3.38 fixes kept.

## v3.38 (2026-12-22) - session never lost

- Claude session/transcript/draft/model/scroll persist continuously (atomic + backup) and restore exactly after tab/section switching, WebView reload, app restart and process kill; running work reattaches, never stops on switch. Sessions are deleted only manually. One thinking card per command (cumulative/delta duplicates merged).

## v3.37 (2026-12-22) - duplicate thinking cards fixed only

OpenCode part.updated (cumulative) and part.delta (same increment) were added together, emitting fragments twice and swallowing the rest. Now tracked separately per part id and prefix-merged; UI dedupes by id+offset and drops an identical duplicate thinking card. No other behaviour change from 3.36.

## v3.36 (2026-12-22) - genuine limit during thinking shows VPN
- Root cause: OpenCode limit shapes were missed (session.status
  retry / retry-part error ignored, session.error without
  sessionID ignored, nested/responseBody error shapes, uncertain
  words vetoing real quota text, bare 429, limit text in reply),
  so thinking spun forever and the VPN card never showed.
- Fix: widened genuine-limit detection (limit evidence wins),
  every error shape extracted, retry/status/error events stop the
  turn immediately + abort OpenCode internal retry, 10s watchdog
  poll of session status/messages (busy keeps waiting, terminal
  evidence ends it), spinner stops on vpn_alert/done at once.
- Negatives kept: timeout/kill/empty-without-evidence/overloaded/
  stream-drop auto-recover silently, NO VPN alert. VPN card,
  notification, pending work and resume word unchanged.

## v3.35 (2026-12-22) - Claude never stops
- Turn decoupled from the WebView/HTTP connection: background job
  worker + persisted per-session queue/pending; disconnect, swipe
  away, activity death no longer kill Claude/OpenCode work.
- FGS specialUse + wake/wifi locks renewed, boot receiver,
  onTaskRemoved/crash restart, battery Unrestricted + autostart +
  notifications guidance in Access, completion notification.
- Claude/FCC: no 180s FCC cap, heartbeat, death retry with
  --resume; FCC supervisor never gives up; Claude chat + OpenCode
  + bridge supervisors restart dead backends with backoff.
- Session isolation: each chat session own id/history/model/
  queue/pending; resume/rollover/recovery never mix sessions.
- Genuine OpenCode limit ONLY (OpenCode model inside Claude,
  verified quota/rate-limit payload): beautiful VPN alert card
  (Vazirmatn, Claude colours) + system notification
  «بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە»; pending work preserved,
  «بەردەوام بە» resumes it. Kill/timeout/empty/stream-drop/
  uncertain errors auto-recover silently, never that alert.
- Honest limit: force-stop or restricted battery can still kill
  the app; set battery Unrestricted, allow notifications, do
  not force-stop.

## v3.33 (2026-12-22) - copy button under each Claude answer
- Small neat pill under every completed AI answer in Claude Code
  chat (terracotta/cream on warm charcoal, inline SVG copy icon,
  label in the app language ku/ar/en): one tap copies ONLY the
  exact answer text itself - line breaks and markdown as
  written - never thinking, tool cards or UI labels. The label
  briefly changes to "copied" in the app language. Works for
  streamed answers (button appears when the answer segment
  finishes) and restored/history answers. Copy goes through a
  native CyberCopy bridge (ClipboardManager) with clipboard-API
  and textarea fallbacks. Streaming, scroll buttons, sessions
  and question cards unchanged.

## v3.28 (2026-12-22) - scroll buttons
- Two small translucent round buttons on the right side near the
  bottom of the Claude chat (and sessions list): chevron up
  smooth-scrolls to the very top in 1 second, chevron down to
  the very bottom in 0.25 second. Auto-hide at the ends, never
  cover the input box, text stays readable underneath.

## v3.25 (2026-12-21) - beautiful Claude icon
- The ugly block-character Claude logo in the chat card is replaced
  by a crisp vector Claude spark (12 tapered rays, terracotta
  gradient on a warm-charcoal rounded tile, inline SVG, no
  pixelation at any size). Same mark in the model-picker heading
  and as native vector drawable ic_claude for the Claude tab,
  Claude prompt card and agent selector. Launcher icon unchanged.

## v3.24 (2026-12-21) - custom providers really fixed + decluttered top
- Root cause of the NVIDIA 401 JWS/JWE error: the /v1/models list is
  public (no key needed), so pulling models never proved the key works;
  and keys pasted with quotes/Bearer prefix/newlines, or a root Base URL
  without /v1, were sent as-is. Now keys are cleaned on save and on use,
  root bases try /v1 first, full-endpoint Base URLs are normalised.
- Test-all is a REAL chat call per model and ticks only on real reply
  text (empty reply = cross). Errors are clean Kurdish, no raw JSON:
  401/403 says the key is wrong and that fetching the model list does
  not prove the key works.
- Top decluttered: compact Claude card (small logo, one-line title,
  truncated model name, status dot), one neat action row (model picker,
  refresh, new, sessions), providers bar with SVG icon; native status
  line shortened. Header not bigger.

Native Android app: Alpine Linux arm64 inside the app via proot fake-root (`proot -0`),
opening directly into real OpenCode (`opencode serve` on 127.0.0.1:4096, shown in WebView).

- Bundled in APK assets: Alpine 3.22 minirootfs + Node.js + bash/git/curl/python3/nano
  + OpenCode (opencode-linux-arm64-musl from npm) as `rootfs.tar.gz`,
  plus Termux proot/loader/libtalloc/libandroid-shmem host binaries.
- First launch extracts rootfs to filesDir (no download), then starts OpenCode.
- Workspace: filesDir/workspace bind-mounted at /root/work (persistent).
- Config: /root/.config/opencode/opencode.json, provider `ayai`
  baseURL https://ayai-vpx-complete.vercel.app/v1, apiKey placeholder YOUR_API_KEY,
  default model ayai/aff-claude-sonnet-4-6-anthropic.
- Terminal button: proot login shell for full Linux commands (line-based, no PTY).
- targetSdk 28 on purpose: Android 10+ W^X blocks exec from app data for targetSdk>=29;
  guest binaries live in filesDir, so target 28 keeps exec allowed. proot also shipped
  as lib/arm64-v8a/libproot.so. Internet permission only. arm64 only.
- Fake root is not device root: uid 0 inside proot only, no kernel/device access.

Build on Fly server: `bash build.sh` (aapt2+javac+d8, debug-signed APK in out/).

## Whole-phone host support (v1.1)
Actions run on the real Android host, separated from proot Linux:
- Access tab: runtime permissions batch, Shizuku check/request/test, settings intents
  (all-files, overlay, install unknown apps, write settings, battery, notifications,
  usage, accessibility, device admin, app/wifi/bluetooth/location).
- Shizuku (dev.rikka.shizuku api+provider 13.1.5): UserService shell = host shell
  uid 2000 (root only if Shizuku itself runs as root). Terminal prefix `shizuku:`.
- Phone bridge HTTP server in app process on 127.0.0.1:4097, token auth
  (X-Phone-Token, token in workspace PHONE.md). Endpoints: /phone/health /phone/info
  /phone/shell /phone/apps /phone/apps/launch /phone/settings /phone/settings/open
  /phone/files[/read|/write] /phone/accessibility /phone/intent /phone/wifi
  /phone/wifi/scan /phone/bluetooth[/scan|/power|/bond] /phone/network /phone/battery
  /phone/storage /phone/notifications /phone/clipboard /phone/location.
  Example "check WiFi": curl -H "X-Phone-Token: T" http://127.0.0.1:4097/phone/wifi/scan
- /storage/emulated/0 bind-mounted at /sdcard inside proot. QUERY_ALL_PACKAGES declared.
- Accessibility service (screen text/click/global actions) + optional device admin
  receiver; both must be enabled manually by user in Settings.
- Foreground service + wake lock keep OpenCode/bridge alive.
Limits: sideload-only realistic (Play would reject targetSdk28 + broad permissions +
all-files/SMS/call-log/accessibility use). No device root from proot/Shizuku-shell.
WiFi scan needs Location permission + Location services on, scan throttling applies.
Bluetooth toggle needs Shizuku; connect is per-profile. Clipboard read foreground-only.

## Kali-like tools (core preinstalled in rootfs)
nmap+nmap-scripts, tcpdump, bind-tools (dig/nslookup/host), net-tools, iproute2 (ip/ss),
netcat-openbsd, socat, whois, traceroute, mtr, iperf3, hydra, curl, wget, git, python3,
openssh client, openssl, zip/unzip, tmux, htop, file, jq, nano, bash, Node.js, OpenCode.
Root shell by default (fake root). apk works: `apk update && apk add <pkg>`.
Heavy optional (john 32MB, nikto, aircrack-ng, masscan, ripgrep, sqlmap via git):
run `install-more-tools` in terminal. sqlmap is not an Alpine package.
Limits: proot fake-root has no CAP_NET_RAW, so nmap SYN/OS scan and tcpdump capture
usually fail permission-denied inside Linux; connect scans (-sT), UDP/DNS/HTTP tools work.
For privileged host network actions use Shizuku shell via phone bridge.

## IP / MAC / authority additions
- Endpoints: /phone/ip, POST /phone/ip/static?ip=&gateway=&dns=&prefix=,
  /phone/mac, POST /phone/mac/random, POST /phone/mac/custom?address=,
  /phone/root, /phone/sensors, /phone/nfc, /phone/usb, /phone/notifications/list,
  POST /phone/sms/send, POST /phone/call, /phone/contacts, POST /phone/camera,
  POST /phone/vpn?state=prepare|start|stop. Access tab has static-IP/MAC inputs,
  grouped permission buttons, notification-listener/VPN/root-check buttons.
- Notification listener service + VPN stub service declared; user grants both manually.
- Root: detect su/Magisk paths, try `su -c id` with timeout only if present.
- HONEST LIMITS: static IP and MAC change cannot be forced by app/Shizuku-shell
  (uid 2000) on stock Android; attempts run and report real output, then Settings
  fallback opens. Per-network randomized MAC + static IP live in WiFi network settings.
  Real change needs real root. VPN stub has no routes (no traffic capture/routing).

## v1.3 (versionCode 4)
- Auto-accept permissions ON by default: opencode.json "permission": "allow"
  (baked config + template + migration of existing config on app start;
  one-time WebView localStorage flip if toggle was explicitly OFF).
  OpenCode web UI seeds General > Auto-accept permissions ON when
  config.permission == "allow".
- Kali-like tools preinstalled in rootfs: nmap masscan hydra john nikto
  sqlmap gobuster ffuf dirsearch enum4linux enum4linux-ng smbclient
  aircrack-ng tshark (CLI Wireshark) tcpdump nc socat responder impacket
  (impacket-* wrappers) scapy dnsrecon recon-ng whatweb wafw00f testssl.sh
  sslscan arp-scan fping ngrep tcpflow tcpreplay snmpwalk ldapsearch kinit
  proxychains4 hashid + small SecLists wordlists in /usr/share/wordlists/.
- install-more-tools [list|all|<tool>]: hashcat reaver ettercap bettercap
  dirb metasploit seclists searchsploit go-tools pip-tools gem-tools
  misc-build zap (builds/downloads on device; metasploit huge, may fail
  on musl/arm64; hashcat no GPU/OpenCL in proot).
- Limits: proot/Android - no monitor mode, no raw sockets/netlink without
  real root, GUI Wireshark not included (tshark only).
- Tested on Fly server via qemu-aarch64 chroot into rootfs: 57 tool checks,
  all PASS except nft (netlink not supported in qemu/proot environment).
  See test-tools-1.3.log. APK 301,012,146 bytes.
  GoFile: https://gofile.io/d/n4gILmVl

## v1.4 (versionCode 5) - in-app IP / MAC change (netid)
Change IP/MAC INSIDE the app (Cyber Yusf Linux identity, interface cyber0):
- Terminal: `netid show`, `netid set-ip 10.13.37.50`,
  `netid set-mac 02:11:22:33:44:55`, `netid random-mac`, `netid random-ip`,
  `netid reset`, `netid public-ip`, `netid proxy socks5://host:port`,
  `netid proxy http://host:port`, `netid proxy off` (auth: user:pass@host).
  Invalid IP/MAC/proxy are rejected with an error; random MAC is
  locally-administered unicast.
- Access tab: Virtual IP + Virtual MAC fields, Apply virtual IP/MAC,
  Random virtual MAC/IP, Reset, Proxy field + Apply proxy / Proxy OFF,
  Show identity + public IP. HOST phone attempt buttons kept below, labelled.
- Persisted in /root/work/.cyber-netid (workspace, survives restart/upgrade)
  mirrored to /etc/cyber-netid. Env CYBER_VIRTUAL_IP / CYBER_VIRTUAL_MAC
  (+ http_proxy/https_proxy/all_proxy when proxy set) is exported to new
  Terminal/OpenCode sessions (proot env + /etc/profile.d/cyber-netid.sh);
  restart OpenCode after changing proxy so its own traffic uses it.
  `ip addr` shows real interfaces plus a clearly labelled VIRTUAL cyber0;
  `ip addr show cyber0` shows only it; flagged/machine output (-j/-brief/-o)
  and all other ip commands delegate to real /sbin/ip unchanged.
- Real public-IP change = proxy: `netid proxy ...` writes proxychains4
  config (/etc/proxychains/proxychains.conf etc., original kept as
  .orig-cyber) + proxy env; verify with `netid public-ip` or
  `proxychains4 curl https://api.ipify.org`.
- Bridge: GET /phone/netid, POST /phone/netid/ip?address=,
  /phone/netid/mac?address=|random, /phone/netid/proxy?url=|off,
  /phone/netid/reset.
- App installs/refreshes netid + ip wrapper into the existing rootfs on
  every start (rootfs is not re-extracted on upgrade), and they are also
  baked into rootfs.tar.gz / build_rootfs.py (source: app/assets/netid,
  cyber-ip, cyber-netid.sh).
- HONEST LIMITS: virtual IP/MAC is the app Linux identity only - it does
  NOT change the phone hardware MAC or the SIM/carrier public IP (mobile
  data IP is carrier-assigned; only proxy/VPN changes egress IP). Host
  wlan0 MAC / static IP attempts still run via Shizuku and report real
  output, but stock Android blocks them without real root; Settings
  fallback opens. On SIM (no WiFi) there is no wlan0 MAC to change.
- Tested on Fly server via qemu-aarch64 chroot into rootfs:
  test-netid-1.4.log, 37 PASS / 0 FAIL (show/set/random/invalid rejection/
  proxy on-off/proxychains/profile env/ip addr+cyber0/delegation/curl/
  nmap/public-ip/reset). APK: 302,462,316 bytes,
  md5 555d37d555246b41169a83c9cfbfee43,
  sha256 25029982f937105bb733e2d43b54db3728fd9f466d7e805688b419e3892a5c39,
  signer SHA-256 e79da5f8c407f1bfa0909de14ecefc5ce80e88f0edb92bf47f73f3a896a68249
  (same as 1.3, installs over it).
  GoFile: https://gofile.io/d/7i7d2YJ6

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

- Auto-accept permissions FORCED ON (v1.5 fix): v1.3/v1.4 one-time migration
  did not work on the owner phone (toggle stayed OFF, could not enable).
  Root cause from bundled OpenCode bundle: settings store
  rr("settings.v3", {permissions:{autoApprove:false}}) and permission store
  serverGlobal(scope,"permission",["permission.v3"]) {autoAccept:{dir:bool}};
  config "permission":"allow" only seeds autoAccept[dir]=true when undefined.
  Fix: app/assets/autoaccept.js injected on EVERY WebView page load (no
  one-time flag) flips all stored autoAccept/autoAcceptEdits/autoApprove to
  true, patches localStorage.setItem so OFF writes store as ON, sweeps every
  3s, reloads once per session if it flipped a value. opencode.json
  permission:"allow" still ensured on every start. User never needs to toggle.

### v1.5 final build (2026-12-16)
- APK: out/cyber-yusf-1.5.apk, versionName 1.5, versionCode 6, package com.yusf.opencodelinux
- Size 302614398 bytes, md5 dde123564cbe579543d12f311990dcaf, sha256 97d707f0b3830fefa8aef36091e4a29ac4cc4002eaa7bef74fb340952d3e2b89
- GoFile: https://gofile.io/d/7Z1FiaJQ (GoFile md5 matches)
- Signer SHA-256 e79da5f8...a68249, same as 1.4 (installs over 1.4)
- PERMANENT ICON: owner-chosen Anonymous-mask/green-circuit icon (app/icon-source.png,
  mipmap mdpi..xxxhdpi, icon+roundIcon). Keep in EVERY version, never remove/replace/regenerate.
  Verified inside APK: xxxhdpi 192x192, pixel-identical to res (aapt2 PNG crunch only).
- Free-proxy fetcher: Access tab "Fetch free proxy" + `netid proxy-fetch [socks5|http]`,
  `netid proxy-list`, `netid proxy off`. WARNING: free proxies UNTRUSTED, owner can see
  unencrypted traffic/metadata (HTTPS content encrypted); no passwords/banking; slow/unreliable.
- Auto-accept forced ON every page load (assets/autoaccept.js injected by MainActivity);
  user does not need to toggle it.
- Test test-1.5.log (qemu chroot rootfs): PASS=11 FAIL=0. Live proxy-fetch: 4 sources,
  2804 candidates, 80 tested, 5 working, applied socks5://104.238.176.200:10808,
  printed new public IP 104.238.176.200 = netid public-ip egress, direct was 209.71.123.166.
  (Earlier run: printed IP correct but that proxy died before public-ip check; free proxies are flaky.)
- Phone confirmation pending.


## v1.6 (versionCode 7) - proxy/IP identity reaches OpenCode + full Kurdish UI
- ip wrapper fixed: cyber0 now appears for `ip addr`, `ip -4 addr`,
  `ip addr show`, `ip a`, `ip link`, `ip -br addr/link` (global options
  parsed); -j/-json/-o/-oneline machine output and mutating/specific-device
  commands delegate to real iproute2 untouched.
- Fetch free proxy AUTO-APPLIES and tells the user to press Restart.
  OpenCode launch uses proxychains4 (when proxy set; localnet excludes
  127.0.0.0/8 so 127.0.0.1:4096/4097 stay direct) because Bun/Node may
  ignore proxy env for provider calls; env also still exported.
- AGENTS.md (cyber-v16 section): reply in Sorani Kurdish by default; IP/MAC
  questions -> run netid show + netid public-ip first, report cyber0 +
  proxy + egress; host IP only when asked, labelled HOST; never print
  X-Phone-Token. Bridge token rotates on every app start (PHONE.md rewritten).
- /phone/ip and /phone/network now include virtual identity + proxy +
  egress pointer (additive).
- Auto-accept: General toggle is the permission-store autoAccept per
  directory (container data-action=settings-auto-accept-permissions), not
  settings.v3 autoApprove; v1.5 storage-only flip could miss the current
  entry. v1.6 clicks that switch ON via MutationObserver + storage sweep +
  repeated injection. Phone confirmation pending.
- Full Sorani Kurdish UI: app tabs/buttons/labels/hints/warnings/status,
  netid help/output/errors (commands stay English), OpenCode WebView UI
  chrome via exact-string dictionary + MutationObserver (bundled OpenCode
  has no Kurdish locale). Remaining English: model/provider names, technical
  terms (IP/MAC/proxy/OpenCode), log lines, and OpenCode strings not in the
  dictionary; chat content is not translated (exact short UI strings only,
  message/code blocks skipped).
- Permanent owner icon unchanged. Free proxies remain UNTRUSTED.

## v1.6 (versionCode 7) — 2026-12-16
- GoFile: https://gofile.io/d/lCLOlagt — 302,626,895 bytes, md5 6a16a3eb0eab6b8d18834ccc1da2585c, sha256 6cbdf69e04f22233df51b403e21b7adcaac96745809f09dfbe1ea7cdb26bc8cb, signer same as 1.5 (e79da5f8...a68249), installs over 1.5.
- Fixes from phone screenshots: cyber-ip wrapper now handles `ip -4 addr`/`ip a`/`ip link` (cyber0 virtual IP/MAC visible in all forms; machine/-br output delegated); Fetch free proxy auto-applies + Restart instruction; OpenCode launched via proxychains4 when proxy set (loopback localnet excluded) so egress IP really changes; AGENTS.md: Sorani replies, `netid show`+`netid public-ip` first for IP/MAC questions, HOST labelled, never print phone token; bridge token rotates each app start; /phone/ip + /phone/network additive virtual-identity fields.
- Auto-accept: DOM switch clicker for settings-auto-accept-permissions + storage sweep + repeated injection (v1.5 storage-only flip missed permission-store autoAccept). Phone confirmation pending.
- Full Sorani Kurdish UI: app tabs/buttons/Access/warnings, netid help+messages (commands stay English), OpenCode WebView translation dictionary (bundled OpenCode has no Kurdish locale; model names/technical terms and some bundle strings remain English). Dex contains 425 Kurdish word occurrences / 210 distinct.
- Permanent owner icon unchanged at all densities, verified in APK; keep in every version, never remove/replace.
- Compile fix during build: Kurdish translation had corrupted PERMISSION_GRANTED identifier (7 sites) — restored.
- Tests test-1.6.log (qemu/binfmt chroot rootfs): 15 PASS + proxy-fetch retry PASS = 16 PASS / 0 FAIL final (first fetch flaky, retry egress 163.47.37.190 vs direct 209.71.123.166). ip forms show cyber0 10.13.37.50 / 02:11:22:33:44:55; proxychains loopback localnet present; proxy off/reset pass.
- Free proxies untrusted/slow: never passwords/banking; fetch again if it stops.

## v1.7 (versionCode 8) - Jarvis Responses adapter
- Based on v1.6 (Kurdish UI, permanent icon, proxy fix, auto-accept forced ON).
- Jarvis (jarvisai.to) only supports Responses API stream=true, not Chat
  Completions. In-app adapter assets/jarvis-adapter.py runs in proot on
  127.0.0.1:4098, converting OpenCode chat completions (streaming + tools)
  to Jarvis /v1/responses and back to chat.completion.chunk SSE.
- Provider jarvis in opencode.json: baseURL http://127.0.0.1:4098/v1,
  apiKey placeholder JARVIS_KEY_IN_ACCESS, models gpt-6.1-sol, gpt-6-astra.
- Key: Access tab Jarvis field, stored mode 600 at
  /root/.config/cyber-yusf/jarvis.key, never logged. Existing direct
  jarvisai.to provider config is migrated: key imported to private storage,
  baseURL rewritten to adapter.
- Adapter respects CYBER_PROXY via proxychains4 like OpenCode.
- phone helper installed on upgrade too (ensureNetid installAsset phone).
- Tests: mock Responses SSE -> chat chunks text+tool_calls+usage PASS;
  adapter /health, /v1/models, missing-key 401 PASS on server.
  Real Jarvis gpt-6.1-sol/gpt-6-astra Responses+tools verified earlier
  2026-12-16; phone confirmation pending.

## v1.8 Jarvis ECONNRESET fix
- Root cause: proxychains tcp_read_time_out 15000 killed idle sockets while Jarvis thinks; adapter also ran via free proxy.
- Fix: timeouts 600000/30000 all writers; adapter direct/no proxy (ProxyHandler empty, no proxychains); SSE headers+first chunk immediate, keepalive every 5s, upstream retry x4 on reset.
- Tests: mock 20s-delay upstream first byte 0.0s 4 keepalives PASS; real Jarvis gpt-6.1-sol via adapter 7.5s OK PASS (key transient, not stored).
- APK 1.8 vc9 302668322 md5 bdeae2a37dd6e600c9b1e18dc1f3f23b https://gofile.io/d/0zKX3Rpc


## v1.9 Jarvis dynamic models
- On startup, Restart, key save and Access refresh button, app fetches https://jarvisai.to/v1/models (browser UA, key from private file, never logged) and rewrites Jarvis provider model list with every available/new model. Adapter /v1/models also proxies upstream list (5-min cache, ?refresh=1 forces). Fetch failure keeps previous list / defaults.

## v2.1 (versionCode 12) - multi-Jarvis-key pool - 2026-12-17
- GoFile: https://gofile.io/d/s4pOzSwo - 302,688,896 bytes,
  md5 db529902dd571e328978f2e1e98d613a,
  sha256 bbfb0532dd44845d3e74f986e3fb70039286f0f173198ede694abded781c8b8c,
  signer same as 2.0 (e79da5f8...a68249), installs over 2.0.
  Permanent Anonymous-mask/green-circuit icon unchanged (identical to 2.0
  at all densities, verified inside APK). Full Sorani UI, Auto-accept ON.
- Pool file /root/.config/cyber-yusf/jarvis.keys (one key per line, mode
  600, mirrors Kali ~/.config/cyber-yusf/jarvis.keys) alongside legacy
  jarvis.key (kept synced to active key; existing single key migrates
  into the pool automatically). Status/active index persisted in
  jarvis-status.json keyed by SHA-256 hash (no key values).
- Access tab: multiline visible field (one key per line, add many at
  once), saved keys listed VISIBLE in full (owner request, not masked)
  with per-key status (active/standby/exhausted/invalid/unknown in
  Sorani) + last HTTP code, manual delete button per key.
- Adapter rotates to next key on 401/403 (invalid), 402/429 or quota
  error body (exhausted), 5xx/network (unknown); models fetch rotates
  too. Exhausted/invalid keys are NEVER deleted automatically: they stay
  listed marked exhausted/invalid, are skipped while another key works,
  and are retried only when every other key failed. Only manual delete
  in the Access tab removes a key.
- Quota: Jarvis API provides NO rate-limit/quota headers or remaining
  balance (checked 2026-12-16 with a real key on GET /v1/models and
  POST /v1/responses, both 200, headers captured; key never printed).
  UI says so honestly; status comes from last response. Any quota
  headers that ever appear are captured into jarvis-status.json and shown.
- Tests: test-2.1-pool.py mock upstream 20 PASS / 0 FAIL (migration,
  429->401->200 rotation stream+non-stream, status/active persistence
  across restart, exhausted keys kept, models rotation, no key values
  in status/logs). Real Jarvis via new adapter: models
  gpt-6.1-sol/gpt-6-astra/gpt-6.3-astra + chat OK, status active/200.
- Phone confirmation pending (install over 2.0, add keys, list/status,
  delete, rotation on a real exhausted key).

## v3.16 (versionCode 37) - OpenCode free models unlocked in Claude + terminal-look UI
- Claude chat UI is now a Claude Code terminal look (dark bg, orange logo
  header, model line, > prompt box, "auto mode on" status line), NOT chat
  bubbles. Big 20px font; Kurdish/Arabic connected RTL via unicode-range
  @font-face (Noto Naskh Arabic for Arabic script, mono for Latin),
  letter/word-spacing 0. Ctrl + 4 arrow buttons smaller and fainter
  (34px, opacity .5).
- Model picker refreshes from the LOCAL OpenCode server every open:
  GET 127.0.0.1:4096/config/providers, provider "opencode", free models
  (cost 0 / -free / big-pickle) are UNLOCKED and selectable. Stale cache
  (~/.claude-chat-oc-models.json) / zen / fallback only while OpenCode
  starts, marked stale in Kurdish; UI re-fetches until fresh.
- Bridge: opencode/<id> turns bypass FCC and go to local OpenCode
  (POST /session, /session/:id/prompt_async, stream GET /event,
  CLAUDE.md as system prompt, tool parts shown terminal-style, abort on
  stop). Tools run inside the OpenCode session (same /root/work + phone
  bridge rules), not Claude's tool loop. Jarvis models unchanged via FCC.
- Claude-only mode: bridge auto-starts `opencode serve` headless on 4096;
  app startOpenCode reuses an already-answering server instead of
  double-spawning. Separate Claude prompt, mode default OpenCode, slim APK
  (bundle 3.13-1 download), signer e79da5f8..., permanent icon unchanged.
- Sim test test-3.16-sim.py ALL PASS (qemu/proot): auto-start, fresh local
  list (10 free, jev gone vs hardcoded), big-pickle Kurdish reply streamed
  live, Jarvis mock reply, UI checks. Screenshot work/chat316-shot.png.
- APK out/cyber-yousf-3.16.apk 302,814,428 bytes
  md5 46b4ecb87af5bf69c10c87a09403fe2b GoFile https://gofile.io/d/89ot6J9f

## v3.17 (versionCode 38) - nicer fonts + custom providers in Claude UI
- Fonts: embedded Vazirmatn (UI) + Noto Naskh Arabic (chat body),
  Google Fonts Arabic-script woff2 subsets, SIL OFL 1.1, base64 inside
  claude-chat.py (no download, works offline). Latin/code stays mono
  (terminal look), letter-spacing stays 0 so Kurdish/Arabic letters
  stay connected, chat 20px with line-height 2.0/2.05, input 1.95.
  Kurdish letters (ڕ ڵ ە ێ ۆ ڤ) verified in 412x915 screenshot.
- Custom providers inside Claude UI: ⚙ پڕۆڤایدەرەکان button opens a
  panel to add a provider manually (name, base URL, API key, type
  OpenAI-compatible / Anthropic / Responses), delete it, fetch/pull
  its models (GET /models), and test ALL models quickly in parallel
  (8 workers) showing ✓/✗ + latency ms + error per model; results
  persist. Fetched models appear in the model picker as
  custom:<provider>/<model> and are usable in Claude chat: streaming
  adapter per type (chat completions / Anthropic messages / Responses)
  with a bash tool loop (max 6 rounds, /root/work) and history context.
  Base URL without /v1 is retried with /v1 (Anthropic order reversed).
- Keys: stored only in /root/.claude-chat-providers.json (mode 600,
  atomic write), never logged, API/UI only ever shows ••••last4.
  Deleting the selected provider resets the model to Jarvis default.
- Kept: slim APK (no claude-fcc bundle), signer, permanent icon,
  installs over keeping data, OpenCode free-model bridge, Jarvis via
  FCC, Ctrl+arrows small/faint, mode default OpenCode only, separate
  Claude prompt.
- Tested test-3.17-sim.py (mock providers, all 3 types): add/mask/
  mode-600, fetch models, test-all parallel (3x0.45s in ~0.46s) with
  ok/bad+latency, picker includes custom, streaming Kurdish chat +
  bash tool loop per type, persistence across restart, delete.
  ALL PASS. Screenshot work/chat317-shot.png (412x915, dummy provider).
  Simulation only - real phone confirmation pending.

## v3.18 (versionCode 39) - live step streaming + revert + stop
- Streaming of every step live in the Claude terminal UI: thinking
  (dim, labelled), tool header as soon as the tool starts, tool
  input streaming in as it forms (bash command / file content),
  bash output line by line while it runs, file write/edit steps,
  then the final reply. Previously only text deltas + finished
  tool call/result showed.
  - Jarvis/FCC: thinking_delta + tool_use start + input_json_delta
    parsed from Claude stream-json partial messages. Limit: the
    Claude CLI only reports tool_result when a tool finishes, so
    bash stdout inside Claude lands at tool end (command streams).
  - OpenCode bridge: reasoning parts, message.part.delta, tool
    input updates and live tool output (metadata.output) stream;
    patch/retry/compaction/subtask steps shown.
  - Custom providers (all 3 types): reasoning/thinking deltas,
    tool-call argument streaming, live bash stdout; new write_file
    + edit_file tools (workspace-confined) so file steps show too.
- Revert: ➥ button under every user message, like OpenCode.
  Confirmation dialog first (app language ku/ar/en via ?lang= from
  the shell; accidental tap cannot trigger it). Confirming truncates
  the session to before that message and puts its text back into
  the writing box for editing/resending. Backends: OpenCode bridge
  does a true server revert (POST /session/:id/revert, verified
  against opencode 1.19.5) when the OC message id is known;
  custom providers are stateless so truncation is exact;
  Jarvis/FCC (and unknown/old refs) fork locally: fresh session
  seeded with the kept context. History entries now carry ids +
  model + OC message refs; old history migrates with fresh ids.
- Stop: big visible ■ وەستاندن · Stop bar while a turn runs (plus
  the ■ send button). Actually aborts: kills the Claude/bash
  process group (Jarvis + custom bash), shuts down the custom
  provider upstream socket mid-stream, POSTs OpenCode abort.
- Kept: Vazirmatn+Naskh fonts, providers panel, slim APK (no
  claude-fcc bundle), signer e79da5f8..., permanent icon identical
  at all densities, installs over keeping data, Ctrl+arrows
  small/faint, mode default OpenCode only, separate Claude prompt.
- Tested test-3.18-sim.py ALL PASS (35 checks, mocks for all 3
  provider types + mock OpenCode + mock Claude bin): think/tool
  input chunk streaming, bash line1 ~1s before line2 (live),
  write_file, revert truncate+text-back+exact custom context,
  true OC revert call, Jarvis seed fork (kept context, removed
  text absent, no --continue), stop aborts custom stream / bash
  tool (marker never created) / bridge (abort called) / Jarvis
  proc, all quickly. Screenshots work/chat318-shot.png (streaming
  + revert buttons + stop bar, 412x915), chat318-revert.png
  (confirm dialog), chat318-after-revert.png (text back in input).
  Simulation only - real phone confirmation pending.
- APK out/cyber-yousf-3.18.apk 303,330,676 bytes
  md5 9dbbe1e09c197e5bf0540f97ab6a2668
  GoFile https://gofile.io/d/ZpnyiiH3

## v3.19 (versionCode 40)
- Wide red stop bar removed; small round side stop button (46px,
  right side, only while running, same real /stop abort).
- Ctrl + up/down/left/right moved into a compact row above the
  input box (where the stop bar was), plus a compact / button.
- / button opens a compact touch-scrollable slash-command menu
  overlay (34 commands, max-height 46vh); tapping runs the
  command (/help /clear /model handled locally, /add-dir inserts
  for typing the argument, others sent to Claude).
- Chat/input font slightly smaller: 20px -> 18.5px, steps
  17px -> 16px; Kurdish connected RTL kept (Vazirmatn+Naskh).
- Beautiful live step cards: thinking card with pulsing label,
  tool cards colored by kind (bash green, write orange, read
  blue, search purple) with icon, name, live elapsed pill
  (running -> check/cross + seconds), command in green box,
  output inside the same card, auto-scroll.
- Kept: slim APK (no claude-fcc bundle), signer e79da5f8...,
  permanent icon identical to 3.18, installs over keeping data,
  providers panel, revert, model picker, mode choice.
- Tested test-3.19-sim.py ALL PASS (36 checks) + screenshots
  work/chat319-shot.png, chat319-slashmenu.png (412x915).
  Simulation only - real phone confirmation pending.
- APK out/cyber-yousf-3.19.apk 303,687,188 bytes
  md5 52a306d06735b87017a5f836f6e144d5
  GoFile https://gofile.io/d/V2eXYmD4

## v3.20 (versionCode 41)
- Ctrl + arrow buttons row and the / button removed completely.
- Typing / at the start of the Claude input box opens the slash
  command menu (34 commands): touch-scrollable, tap to run,
  filters while typing, ArrowUp/ArrowDown + Enter/Tab select,
  Escape closes. /add-dir inserts for typing its argument.
- Professional live step cards redesigned: inline SVG icons
  (thinking spark, bash terminal, write pen, read book, search,
  tool wrench), animated progress bar, spinning timer pill ->
  check/cross + seconds, terminal window dots, Kurdish kind
  labels, output box inside the card, streaming caret, smooth
  slide/fade animations (reduced-motion respected).
- Font stays 18.5px chat/input, Kurdish joined RTL kept.
- Kept: providers panel, revert + confirm, small side stop
  button, free OpenCode models bridge, Jarvis/FCC, slim APK
  (no claude-fcc bundle), signer e79da5f8..., permanent icon
  identical to 3.19, installs over 3.19 keeping data.
- Tested test-3.20-sim.py ALL PASS (35 checks) + screenshots
  work/chat320-slashmenu.png, chat320-steps-live.png,
  chat320-steps-done.png (412x915, typed slash + filter +
  arrows + escape + touch tap verified in headless Chrome).
  Simulation only - real phone confirmation pending.
- APK out/cyber-yousf-3.20.apk 303,867,488 bytes
  md5 875630d1354d2ac3368f021112334722
  GoFile https://gofile.io/d/8BknDzBD

## v3.21 (versionCode 42)
- Floating stop button under/over the messages REMOVED completely.
  Stopping is only via the button beside the input box: the send
  button becomes a red stop button (SVG square, pulsing ring) while
  a turn runs; tapping it does the same real abort as before
  (Claude/bash process kill, provider socket close, OpenCode abort).
  While stopping it shows a spinner; after stop/finish it returns
  to the send arrow.
- Revert button (SVG + revert arrow + Kurdish label) now appears
  under the user message only AFTER the turn stops/finishes (hidden
  while running); confirmation modal + message text back into the
  input box kept. History messages keep their revert button.
- Claude models back in the model picker as their own section
  (optgroup "Claude - Opus / Sonnet / Haiku (FCC)"):
  claude-opus-4-5, claude-sonnet-4-5, claude-haiku-4-5, plus any
  live claude* ids FCC reports. Routed via FCC (Claude CLI
  --model <id>); needs a Claude/Anthropic provider + key set up in
  FCC Admin, otherwise FCC returns its own error honestly.
  Picker sections: Claude (FCC) / Jarvis / FCC / OpenCode free /
  custom providers / AYAI.
- Design polish: gradient prompt box + orange SVG send button,
  nicer user-message cards, revert pill, model/provider rows,
  auto-mode pill, smooth animations (reduced-motion respected),
  Kurdish joined RTL 18.5px kept, terminal look kept.
- Kept: slim APK (no claude-fcc bundle), signer e79da5f8...,
  permanent icon identical to 3.20, installs over 3.20 keeping
  data (versionCode 42; 3.20 was 41), providers panel, typed-/
  slash menu, free OpenCode models bridge, Jarvis/FCC, mode
  choice, separate Claude prompt, auto-accept on.
- Tested test-3.21-sim.py ALL PASS (40 checks: streaming steps,
  stop aborts for custom/bash/bridge/Jarvis, revert, Claude
  section + opus selection routed via FCC mock) + screenshots
  work/chat321-*.png (412x915: running send-as-stop with no
  floating stop and revert hidden, stopped with revert shown,
  revert modal, slash menu). Simulation only - real phone
  confirmation pending; Claude models need FCC provider/key on
  the phone to answer for real.
- APK out/cyber-yousf-3.21.apk 304,047,788 bytes
  md5 4cd3bf9b101a1a21d00aa5039264f135
  GoFile https://gofile.io/d/rWFS4jNn
- Source zip delivered with the APK (63 files, no keystore/
  secrets/binaries; listing verified before upload).
- GitHub: private repo Yusfkarim/cyber-yousf is the standing
  target (see Permanent rules). 2026-12-21 the Muse GitHub App
  could not create it (403 Resource not accessible by
  integration) and the repo did not exist yet (404); owner must
  create it private and select it in the Muse GitHub App
  installation, then the source snapshot can be pushed.

## v3.22 (2026-12-21)
- Bash/tool cards COLLAPSED by default like OpenCode: one-line header
  (icon, tool name, brief summary, status/time, chevron); tap header
  expands/collapses with animation. Running shows a compact live line.
  Expanded shows clean command + output, never raw JSON.
- AYAI models removed from the model picker completely.
- Nicer overall Claude chat design; writing/font a bit smaller in the
  Claude section only.
- Keyboard never auto-opens: no programmatic focus anywhere, blur on
  send, manifest stateAlwaysHidden; opens only when the user taps the
  input box himself.
- Complete project source pushed to GitHub; secrets/API keys/passwords
  and the keystore private key are NEVER included (safety).

## v3.23 (2026-12-21)
- Dedicated validated Shizuku bridge endpoints (same uid=2000/root
  authority as /phone/shell, typed + concise, confirm=1 destructive):
  /phone/pm/list|path|grant|revoke|enable|disable|clear|compile,
  /phone/appops/get|set|reset, /phone/settings/list|delete|preset
  (dark/light/dnd/airplane/wifi/data - svc/airplane may be rejected
  by Android/OEM, real result returned), /phone/am/start|stopservice|
  broadcast|kill|kill-all, /phone/cmd/activity-top|jobscheduler|alarm|
  shortcut|role|notification|statusbar|thermal|power,
  /phone/dumpsys?service= (trimmed), /phone/getprop?filter=,
  /phone/logcat?tag=&priority=, /phone/input/tap|swipe|keyevent|text,
  /phone/screen/capture|record, /phone/ui/dump,
  /phone/files/stat|du|find, /phone/content/query (MediaStore read).
- Audit-risk fixes: 60s timeout in ShizukuShellService.exec() and
  appShell() (hung command killed, session restarted, partial output
  + explicit note), output cap 2MB -> 1MB, Shizuku UserService
  version bumped (44), bridge token header-only (no ?token=) with
  constant-time compare (clients already used the header), request
  body cap 4MB (413), files list/read/write restricted to sdcard
  like mkdir/move/delete, fallback header explicitly says
  "Shizuku NOT used" when running as app uid.
- PHONE.md/AGENTS.md/CLAUDE.md document the new endpoints for both
  agents (phone first, server/local Linux second).
- Sessions list (owner request): compact button in the Claude
  model row opens a neat panel (search included). Claude is now
  multi-session: old single-session state migrates into the
  first session; rows show title/date/message count/active,
  tap opens, pin (pinned first, persisted), rename (empty
  rejected), delete with inline confirmation (deleting the
  active session switches to the newest remaining or a fresh
  one). OpenCode tab lists sessions from the OpenCode server
  API: pin stored locally, rename/delete via the OC API, tap
  selects it as the bridge session for OpenCode free models
  (the OpenCode tab UI itself still manages its own view).
- Delivery (owner rule): full source pushed to GitHub
  Yusfkarim/cyber-yousf + source zip with the APK; APK attached
  directly to the GitHub Release (not link-only). Secrets/keystore
  never included.


## v3.23 design + prompt (2026-12-21)
- Claude Code-inspired palette everywhere: warm charcoal background,
  cream text, clay/terracotta accent, warm grey cards/borders; layered
  gradient 3D cards/buttons with soft shadows, SVG icons, no emoji icons.
- Compact header (not taller): icon-over-label weighted tab buttons so
  no label overlaps or hides at phone width.
- Prompt tab separated: segment tabs "پرۆمپتی Claude" | "پرۆمپتی OpenCode",
  each with own field, Save, Clear, Copy, Save+restart for that agent
  only. Page scrolls; long fields scroll internally and release at edges.
- Claude prompt really applied as system prompt: FCC/CLI path passes
  --append-system-prompt with the CLAUDE.md marked block; custom-provider
  and OpenCode-bridge paths include CLAUDE.md in their system prompt.
  OpenCode prompt keeps its AGENTS.md marked block. Neither leaks into
  the other; saved prompts from 3.22 are preserved.


## Shizuku capability map (basis: awesome-shizuku)
Reference: https://github.com/timschneeb/awesome-shizuku — used as a
capability checklist only. No code was copied from listed apps and no
APKs are downloaded/installed from ShizuStore or elsewhere; installs
always go through the Android installer UI with the user's tap.
Cyber Yousf works with official Shizuku and API-compatible forks
(the list notes the official app is broken on Android 17); no
specific fork is required. Shizuku gives shell uid 2000 — not root,
not device owner by itself.

| awesome-shizuku category | Cyber Yousf 3.23 |
|---|---|
| Shizuku implementations/forks | Compatible via standard Shizuku API; none bundled/required |
| AI agents | Cyber Yousf itself (OpenCode + Claude, bridge, a11y, input, capture). Virtual-display agents: future, not in 3.23 |
| Automation | am start/stopservice/broadcast, alarm/timer, jobscheduler/alarm dumps, input. No trigger engine in 3.23 |
| Customization | dark/light/DND presets, wallpaper, volume, torch, brightness/rotation/timeout, overscan, refresh settings |
| Development utilities | logcat tag/priority, trimmed dumpsys, getprop, pm compile, ui dump, content query |
| Device owner (DPM) | device-owner status/grant/revoke, dpm/status; true owner only if Android accepts it |
| Display management | brightness/rotation/timeout/overscan/refresh, capture/record (OEM may ignore some) |
| File management | sdcard list/read/write/mkdir/move/delete(confirm)/stat/du/find, MediaStore query |
| Input methods | ime list/set, input text/keyevent/tap/swipe |
| Installer & app stores | Installer UI only, never silent; no store downloads |
| Network | wifi/bluetooth scan/power/bond, network diag, ip/mac info (no forced hardware MAC/carrier IP) |
| Power management | battery, battery-saver, doze status/force(confirm)/unforce, doze whitelist, thermal |
| Privacy | appops get/set/reset, pm grant/revoke, authority grant/revoke |
| Quick settings | qs tiles list + click (OEM may reject) |
| Software management | pm list/path/enable/disable(confirm)/clear(confirm)/compile, force-stop, clear-cache |
| Task manager | processes, tasks/top, am kill/kill-all(confirm), activity-top |
| Terminals (rish) | /phone/shell rish-style session, 60s timeout, uid header |
| Audio / Patching / Auto / TV / vendor | Not in 3.23 (audio-policy/hooking/vendor APIs not legitimately available to shell uid, or out of scope) |
| Development libraries | Standard Shizuku API (UserService shell); no extra libs copied |


## v3.23 strengthening
- Crash-safe sessions: atomic writes, .bak backup, corrupt-file recovery.
- Session export (`/sessions/export`) and message search (`/sessions/search`).
- Phone audit log (`/phone/audit`, local, method+path only, clearable).
- Screenshot+UI dump together (`/phone/screen/snapshot`), storage cleanup
  suggestions (`/phone/storage/cleanup`, no auto-delete), battery/data
  usage (`/phone/usage`), shell full-output-to-file (`/phone/shell?full=1`).
- Prompt import from clipboard per section (Claude/OpenCode separate).
- Already present and verified: Shizuku binder death/received listeners,
  auto-rebind, status states, batch read-only checks, 60s command timeout,
  destructive confirmations, cached model lists, collapsed tool steps.

## 3.26
- Prompt tab crash ROOT CAUSE fixed: enableFieldScroll enabled the
  vertical scrollbar on a programmatically created EditText with no
  scrollbar drawable, so first draw crashed in
  View.onDrawScrollBars (ScrollBarDrawable.mutate() NPE, reproduced
  on emulator with 3.25). Scrollbars disabled; prompt fields capped
  at 340dp height with internal scrolling.
- Crash capture: uncaught exceptions write files/crash.log, shown at
  the top of the Log tab on next launch for copy/send.
- Device-owner feature removed entirely (UI, buttons, guidance,
  set-device-owner attempts, /phone/device-owner endpoints).
  Shizuku authority grant (permissions/appops/accessibility/
  notification listener/device-admin) and status remain in Access
  as /phone/authority.


## 3.27 auto-continue (zero-token handoff)
On a limit (Claude / OpenCode free / custom provider) the app stops,
names the limit (e.g. لیمیتی OpenCode دەرکەوت), creates a new session
seeded locally with a structured HANDOFF (goal, instructions,
decisions, files, commands, FAILED approaches, blockers, state,
pending, next step, validation), recent verbatim capped, and a pointer
to the full verbatim transcript archive in /root/.claude-handoffs
(secrets masked, atomic write + backup, chain old->new recorded).
No message is sent and no model tokens are spent at rollover; the
pending text returns to the input box and the UI says ئامادەم.
OpenCode sessions are created inside local OpenCode itself. Toggle in
Access (default on). Sessions list: pinned first, chain badges,
handoff token meter. Ideas adopted (own implementation): structured
handoff + chain + validation (claude-handoff), six sections incl.
FAILED (handoff-claude-plugin), standing request + verbatim + masked
secrets (segue), summary+recent (OpenCode compaction), zero-model-call
pruning (opencode-context-compress), meter/cheap resume
(context-handoff).

## 3.29
- Thinking/reasoning collapsed small step card (tap to expand), never raw English message; OpenCode reasoning deltas held until part type known.
- Question tool renders tappable options (single/multi/custom), answers via /question/{id}/reply; permission.asked card allow/deny.
- Destructive phone actions (pm clear/uninstall, rm -rf sdcard) refused without confirm=1; model must ask via question tool stating data loss first.

## 3.30
- Removed the 3.29 destructive-action confirmation gate at owner request: raw phone shell commands (pm clear/uninstall, rm -rf sdcard) execute as before without confirm=1, and the question-first instruction was removed. Collapsed thinking, question/permission cards and language fixes kept.

## 3.31
- Fast screen control (techniques from Freefall/DeskDive-style agents, implemented
  natively for Android; those desktop projects cannot run on Android):
  /phone/fast/snapshot compact accessibility tree with #ids, /phone/fast/click
  by text/#id via ACTION_CLICK with fuzzy match + ambiguity list + retry-once,
  /phone/fast/batch one-call sequences, /phone/fast/wait wait-for-condition,
  type/back/home/scroll/open fast endpoints, verify diff (changed nodes only).
  Model instructions: shortest path first, batch easy tasks, no screenshot when
  snapshot suffices.
- Four modes dry/background/drive/guide, MCP-style tools desktop_observe/
  desktop_act/overlay_annotate/session_status/session_resume/session_stop,
  instant /phone/fast/do commands, /phone/fast/shellbatch for all work,
  password fields masked and typing paused, cached tree (250ms).

## 3.32
- Fast screen control deep-audit fixes (Freefall/DeskDive/DiveMakeup
  techniques, native Android implementation): modes dry/guide/
  background/drive now apply to EVERY acting route (single click/type/
  do/open/scroll/back/home/shellbatch/legacy ui-click); guide never
  executes an acting verb, dry returns PLAN, background is node-action
  only with no gestures and no bring-forward, drive allows gestures.
- Password PAUSED breaks batch immediately; password masked in the old
  /phone/ui/text dump too. Stop checked in every route and inside wait;
  user touch during execution pauses; explicit session_resume required;
  session_status shows paused reason/last action/step count/timings.
- Wait clamp 1..60 everywhere, empty targets rejected, batch cap 50,
  shellbatch cap 50 lines + 20000-char total output cap.
- Cache invalidated on content/clicked/scrolled/text/window events;
  post-click verify settle 220ms + re-sample, verified/soft-unchanged;
  circuit breaker pauses after 3 unchanged clicks on the same target;
  scroll verification verified/no-shift/inconclusive with 120ms settle.
- Snapshot: class short name, enabled/checked/focused/long flags,
  centre point, truncated=N, other windows (dialogs) included, obs
  token envelope fencing for click-by-id (stale id refused).
- Ambiguous lists carry #id + bounds + label; fuzzy matching with
  token/edit-distance-lite and Arabic/Kurdish normalisation.
- Overlay annotate: best-score match, ambiguity handling, honest
  FAIL overlay-permission, box outline + label, multi-annotation,
  clear endpoint, clipped to screen.
- Instant commands expanded: type/wait/snapshot/tap #id/recents/
  notifications/open-by-app-name/again, Kurdish/Arabic aliases,
  task-like text rejected.
- Action journal (LIFO 100, honest undoable), replay, per-step
  timings + p50 summary, doctor JSON with one-line fixes, offline
  self-check, one-app scope lock, per-app notes (10x5) in snapshot.
- Real minimal MCP JSON-RPC endpoint POST /phone/mcp (cyber-phone:
  desktop_observe, desktop_act, overlay_annotate, session_status/
  resume/stop), registered in OpenCode + Claude config beside
  mt-manager with the existing bridge token.
- Instructions unified in PHONE.md + OpenCode AGENTS.md + Claude
  CLAUDE.md under marker cyber-v332; old v3.31 block stripped,
  contradicting verify-every-action and /phone/ui/click guidance
  superseded. Mutating fast routes require POST. Type field selector
  (#id/label), append mode, read-back verification, ambiguous-fields
  guard. Single-writer lock for acting routes.
- Destructive-action confirmation gate from 3.29 stays REMOVED
  (owner order in 3.30); not re-added.
- Android-agent techniques incorporated natively (ideas only, no
  code copied): Mobilerun (MIT) concise/detailed snapshot filters,
  keyboard/tapBlockers header, stabilisation wait, differential
  snapshot, macro record/replay text-anchored with fallback, secret
  (OTP) masking; AppAgent (MIT) Set-of-Marks #id boxes, centre-
  distance dedupe, grid fallback; Mobile-Agent (MIT) progress +
  focus-notes + A/B/C outcome, hard step cap, one-call structured
  action; AndroidWorld (Apache-2.0) leaf extraction, done/answer/
  wait grammar, deterministic verify; MobileUse (MIT) 3-level
  reflection on demand, loop breaker; AutoDroid (MIT) child-text
  merge into clickable parents, scroll-traversal enumeration,
  similarity-selected notes. Batch preconditions expect:pkg/text/gen
  with partial + fresh snapshot on mismatch. Rejected: coordinate-
  first grounding, screenshot-every-step, multi-agent call chains,
  ADB/cloud, autonomous exploration, UI-TARS stack, SeeAct OpenRAIL
  material (finding only), goal-text telemetry.

## 3.34
- Background turns no longer cut off: removed the 900s hard cap and
  180s no-reply abort in the OpenCode bridge (long tool/ssh steps emit
  no events); activity-based watchdog (30 min silence, backend health
  checked, named cause), heartbeat status, SSE auto-reconnect with
  dead-backend restart, bash tool idle-based timeout (900s no output,
  3600s cap), provider stream socket timeout 900s.
- KeepAlive foreground service (specialUse type) starts on app open and
  re-asserts on resume/restart with renewed wake lock; one-time Kurdish
  battery-optimization exemption prompt (Unrestricted) if still applied.
