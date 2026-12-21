#!/usr/bin/env python3
"""Assemble Alpine arm64 rootfs + Node + git/curl/bash/python3 + OpenCode,
plus Termux proot host binaries. No qemu needed: apk/deb/tgz are just archives."""
import gzip, io, json, os, shutil, subprocess, sys, tarfile, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(BASE, "work")
ROOTFS = os.path.join(WORK, "rootfs")
ASSETS = os.path.join(BASE, "app", "assets")
ALPINE_VER = "3.22"
ALPINE_REL = "3.22.1"
CDN = "https://dl-cdn.alpinelinux.org/alpine"
WANT = ["nodejs", "bash", "git", "curl", "wget", "ca-certificates", "openssh-client-default",
        "python3", "nano", "less", "procps-ng", "iproute2-minimal",
        # Kali-like core (Alpine aarch64 packages, v1.3 expanded)
        "nmap", "nmap-scripts", "tcpdump", "bind-tools", "net-tools", "netcat-openbsd",
        "socat", "whois", "traceroute", "mtr", "iperf3", "openssl", "zip", "unzip",
        "tmux", "htop", "file", "jq", "hydra",
        "john", "nikto", "aircrack-ng", "masscan", "tshark",
        "samba-client", "samba-common-tools", "ffuf", "sslscan", "arp-scan",
        "fping", "ngrep", "tcpflow", "tcpreplay", "net-snmp-tools",
        "openldap-clients", "krb5", "dnsmasq", "iptables", "nftables",
        "iw", "wireless-tools", "ethtool", "usbutils", "pciutils", "strace",
        "coreutils", "findutils", "grep", "gawk", "tar", "xz", "sqlite",
        "py3-pip", "py3-requests", "py3-cryptography", "py3-paramiko",
        "py3-impacket", "py3-yaml", "py3-ldap3", "py3-jinja2", "py3-defusedxml",
        "py3-chardet", "py3-beautifulsoup4", "scapy", "dnsrecon", "recon-ng",
        "ruby", "perl", "proxychains-ng", "openvpn", "wireguard-tools",
        "py3-httpx", "py3-colorama", "py3-openssl", "py3-requests-toolbelt",
        "py3-socksio", "py3-wheel", "py3-netifaces", "py3-aioquic", "ruby-getoptlong", "ruby-resolv-replace", "ruby-addressable", "ruby-public_suffix", "ruby-csv", "ruby-base64"]

def fetch(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("cached", dest); return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print("GET", url)
    req = urllib.request.Request(url, headers={"User-Agent": "ocapp-build"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    print(" ->", os.path.getsize(dest), "bytes")
    return dest

def safe_extract(tf, dest, skip_prefixes=()):
    for m in tf.getmembers():
        name = m.name
        while name.startswith("./"):
            name = name[2:]
        if not name or name == ".":
            continue
        if name.startswith(".") and "/" not in name:  # .PKGINFO .SIGN etc
            continue
        if any(name.startswith(p) for p in skip_prefixes):
            continue
        m.name = name
        target = os.path.join(dest, name)
        if os.path.islink(target):
            os.remove(target)  # never write through busybox applet symlinks
        tf.extract(m, dest, set_attrs=True)

def parse_apkindex(path):
    pkgs = {}
    provides = {}
    text = open(path, encoding="utf-8", errors="replace").read()
    for block in text.split("\n\n"):
        d = {}
        for line in block.splitlines():
            if len(line) > 2 and line[1] == ":":
                d[line[0]] = line[2:]
        if "P" not in d:
            continue
        pkgs[d["P"]] = d
        for p in d.get("p", "").split():
            provides[p.split("=")[0]] = d["P"]
        provides[d["P"]] = d["P"]
    return pkgs, provides

def main():
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(ASSETS, exist_ok=True)
    if os.path.isdir(ROOTFS):
        shutil.rmtree(ROOTFS)
    os.makedirs(ROOTFS)

    # 1. Alpine minirootfs
    tarball = fetch(f"{CDN}/v{ALPINE_VER}/releases/aarch64/alpine-minirootfs-{ALPINE_REL}-aarch64.tar.gz",
                    os.path.join(WORK, "minirootfs.tar.gz"))
    with tarfile.open(tarball) as tf:
        safe_extract(tf, ROOTFS)
    print("minirootfs extracted")

    # 2. Resolve + extract apk packages (main + community)
    all_pkgs, all_provides, repo_of = {}, {}, {}
    for repo in ("main", "community"):
        idx_tgz = fetch(f"{CDN}/v{ALPINE_VER}/{repo}/aarch64/APKINDEX.tar.gz",
                        os.path.join(WORK, f"APKINDEX-{repo}.tar.gz"))
        idx_dir = os.path.join(WORK, f"idx-{repo}")
        os.makedirs(idx_dir, exist_ok=True)
        with tarfile.open(idx_tgz) as tf:
            tf.extractall(idx_dir)
        pkgs, provides = parse_apkindex(os.path.join(idx_dir, "APKINDEX"))
        for name, d in pkgs.items():
            all_pkgs.setdefault(name, d)
            repo_of.setdefault(name, repo)
        for p, name in provides.items():
            all_provides.setdefault(p, name)

    resolved, queue, missing = {}, list(WANT), []
    while queue:
        dep = queue.pop()
        if dep.startswith("!"):
            continue
        dep = dep.split("=")[0].split(">")[0].split("<")[0].split("~")[0]
        name = all_provides.get(dep)
        if name is None:
            if dep not in ("/bin/sh",):
                missing.append(dep)
            continue
        if name in resolved:
            continue
        resolved[name] = all_pkgs[name]
        for d in all_pkgs[name].get("D", "").split():
            queue.append(d)
    print("resolved packages:", len(resolved), sorted(resolved))
    if missing:
        print("WARNING unresolved deps:", sorted(set(missing)))

    skip = ("usr/share/man/", "usr/share/doc/", "usr/share/info/", "usr/share/locale/",
            "usr/include/", "usr/lib/cmake/", "usr/share/gtk-doc/")
    for name in sorted(resolved):
        d = resolved[name]
        fname = f"{name}-{d['V']}.apk"
        path = fetch(f"{CDN}/v{ALPINE_VER}/{repo_of[name]}/aarch64/{fname}",
                     os.path.join(WORK, "apks", fname)) if os.makedirs(
                     os.path.join(WORK, "apks"), exist_ok=True) is None else None
        raw = gzip.decompress(open(path, "rb").read())  # apk = concatenated gzip streams
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            safe_extract(tf, ROOTFS, skip_prefixes=skip)
    print("apk packages extracted")

    # 3. CA bundle (apk post-install normally builds it)
    bundle = os.path.join(ROOTFS, "etc/ssl/certs/ca-certificates.crt")
    if not os.path.exists(bundle) or os.path.getsize(bundle) < 10000:
        certs = []
        for dirpath, _, files in os.walk(os.path.join(ROOTFS, "usr/share/ca-certificates")):
            for fn in sorted(files):
                if fn.endswith(".crt"):
                    certs.append(open(os.path.join(dirpath, fn), "rb").read())
        os.makedirs(os.path.dirname(bundle), exist_ok=True)
        with open(bundle, "wb") as f:
            for c in certs:
                f.write(c if c.endswith(b"\n") else c + b"\n")
        print("built CA bundle from", len(certs), "certs")

    # 4. OpenCode musl arm64 binary from npm registry
    meta = json.load(urllib.request.urlopen(
        "https://registry.npmjs.org/opencode-linux-arm64-musl/latest", timeout=60))
    print("opencode version", meta["version"])
    oc_tgz = fetch(meta["dist"]["tarball"], os.path.join(WORK, "opencode.tgz"))
    with tarfile.open(oc_tgz) as tf:
        member = tf.getmember("package/bin/opencode")
        src = tf.extractfile(member)
        dest = os.path.join(ROOTFS, "usr/local/bin/opencode")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            shutil.copyfileobj(src, f, 1 << 20)
    os.chmod(dest, 0o755)
    print("opencode binary", os.path.getsize(dest), "bytes")

    # 5. Rootfs config files
    def write(rel, content, mode=0o644):
        p = os.path.join(ROOTFS, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(content)
        os.chmod(p, mode)

    write("etc/resolv.conf", "nameserver 1.1.1.1\nnameserver 8.8.8.8\n")
    write("etc/hosts", "127.0.0.1 localhost\n::1 localhost\n")
    write("etc/apk/repositories",
          f"{CDN}/v{ALPINE_VER}/main\n{CDN}/v{ALPINE_VER}/community\n")
    write("etc/profile.d/opencode.sh",
          "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n"
          "export HOME=/root\nPS1='\\w # '\n")
    # v1.4 netid: in-app virtual IP/MAC + proxy (source: app/assets/)
    for _src, _dst, _mode in [("netid", "usr/local/bin/netid", 0o755),
                              ("cyber-ip", "usr/local/bin/ip", 0o755),
                              ("cyber-netid.sh", "etc/profile.d/cyber-netid.sh", 0o644)]:
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "assets", _src)
        if os.path.exists(_p):
            write(_dst, open(_p).read(), mode=_mode)
    write("etc/cyber-netid",
          "CYBER_VIRTUAL_IP=10.13.37.2\nCYBER_VIRTUAL_MAC=02:13:37:00:00:02\nCYBER_PROXY=\n")
    write("etc/motd",
          "Cyber Yusf / OpenCode Linux - Alpine arm64, fake root (proot -0), root shell. Workspace: /root/work, phone storage: /sdcard\n"
          "Auto-accept permissions: ON (opencode.json permission=allow).\n"
          "Tools: opencode nmap masscan hydra john nikto sqlmap gobuster ffuf dirsearch enum4linux(-ng) smbclient\n"
          "       aircrack-ng tshark tcpdump nc socat responder impacket scapy dnsrecon recon-ng whatweb wafw00f\n"
          "       testssl.sh sslscan arp-scan fping ngrep tcpflow tcpreplay snmpwalk ldapsearch kinit proxychains4\n"
          "       node python3 pip ruby perl git curl wget ssh dig ip ss tmux htop jq sqlite3 strace\n"
          "Wordlists: /usr/share/wordlists/ (common.txt, directory-list-2.3-small.txt, 10k-most-common.txt, subdomains-5000.txt)\n"
          "More/heavy: install-more-tools [list|all|<tool>]   (hashcat, reaver, ettercap, bettercap, dirb, metasploit, ...)\n"
          "Note: proot/Android limits apply - no monitor mode, no raw sockets without real root, no GPU/OpenCL.\n"
          "IP/MAC inside app: netid show | netid set-ip 10.13.37.50 | netid random-mac | netid proxy socks5://host:port | netid public-ip\n"
          "Host Android: see /root/work/PHONE.md (bridge http://127.0.0.1:4097)\n")
    write("usr/local/bin/install-more-tools", '#!/bin/sh\n# Cyber Yusf: install heavy/optional tools not bundled in the APK.\n# Usage: install-more-tools [list|all|<tool> ...]\n# Limits: proot + Android - no monitor mode, no raw sockets without real\n# root, no GPU/OpenCL. Some builds are large/slow on a phone.\nset -u\ninstall_hashcat() {\n  echo "hashcat: building (no OpenCL/GPU in proot, CPU only, may fail/be slow)"\n  apk add --no-cache build-base linux-headers git || return 1\n  [ -d /opt/hashcat ] || git clone --depth 1 https://github.com/hashcat/hashcat.git /opt/hashcat || return 1\n  cd /opt/hashcat && make -j2 HAVE_OPENCL=0 && make install PREFIX=/usr/local\n}\ninstall_reaver() {\n  echo "reaver+pixiewps: building; monitor mode needs real root/wifi access"\n  apk add --no-cache build-base linux-headers libpcap-dev sqlite-dev git || return 1\n  [ -d /opt/reaver ] || git clone --depth 1 https://github.com/t6x/reaver-wps-fork-t6x.git /opt/reaver || return 1\n  cd /opt/reaver/src && ./configure && make -j2 && make install || return 1\n  [ -d /opt/pixiewps ] || git clone --depth 1 https://github.com/wiire-a/pixiewps.git /opt/pixiewps || return 1\n  cd /opt/pixiewps && make -j2 && make install\n}\ninstall_ettercap() {\n  echo "ettercap: building (cmake, heavy)"\n  apk add --no-cache build-base cmake linux-headers libpcap-dev libnet-dev libcurl-dev openssl-dev pcre2-dev libnl3-dev git || return 1\n  [ -d /opt/ettercap ] || git clone --depth 1 https://github.com/Ettercap/ettercap.git /opt/ettercap || return 1\n  mkdir -p /opt/ettercap/build && cd /opt/ettercap/build && cmake .. -DENABLE_GTK=OFF -DENABLE_CURSES=OFF && make -j2 && make install\n}\ninstall_bettercap() {\n  echo "bettercap: building with Go (large; raw packet features limited in proot)"\n  apk add --no-cache go build-base linux-headers libpcap-dev libusb-dev libnetfilter-queue-dev git || return 1\n  [ -d /opt/bettercap ] || git clone --depth 1 https://github.com/bettercap/bettercap.git /opt/bettercap || return 1\n  cd /opt/bettercap && make build && cp bettercap /usr/local/bin/\n}\ninstall_dirb() {\n  echo "dirb: building from source"\n  apk add --no-cache build-base curl-dev git || return 1\n  [ -d /opt/dirb ] || git clone --depth 1 https://github.com/v0re/dirb.git /opt/dirb || return 1\n  cd /opt/dirb && chmod +x configure && ./configure && make -j2 && cp dirb /usr/local/bin/\n}\ninstall_metasploit() {\n  echo "metasploit-framework: HUGE (GBs), native gems often fail on musl/arm64. Trying anyway."\n  apk add --no-cache ruby ruby-dev build-base linux-headers postgresql-dev libpcap-dev sqlite-dev libxml2-dev libxslt-dev git curl || return 1\n  [ -d /opt/metasploit-framework ] || git clone --depth 1 https://github.com/rapid7/metasploit-framework.git /opt/metasploit-framework || return 1\n  cd /opt/metasploit-framework && gem install bundler && bundle install -j2 || return 1\n  ln -sf /opt/metasploit-framework/msfconsole /usr/local/bin/msfconsole\n  ln -sf /opt/metasploit-framework/msfvenom /usr/local/bin/msfvenom\n}\ninstall_seclists() {\n  [ -d /opt/SecLists ] || git clone --depth 1 https://github.com/danielmiessler/SecLists.git /opt/SecLists || return 1\n  ln -sfn /opt/SecLists /usr/share/seclists\n}\ninstall_searchsploit() {\n  [ -d /opt/exploitdb ] || git clone --depth 1 https://gitlab.com/exploit-database/exploitdb.git /opt/exploitdb || return 1\n  ln -sf /opt/exploitdb/searchsploit /usr/local/bin/searchsploit\n}\ninstall_go_tools() {\n  echo "ProjectDiscovery: nuclei subfinder httpx naabu katana via go install"\n  apk add --no-cache go build-base linux-headers libpcap-dev git || return 1\n  export GOPATH=/root/go GOBIN=/usr/local/bin\n  go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest\n  go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest\n  go install github.com/projectdiscovery/httpx/cmd/httpx@latest\n  go install github.com/projectdiscovery/naabu/v2/cmd/naabu@latest\n  go install github.com/projectdiscovery/katana/cmd/katana@latest\n}\ninstall_pip_tools() {\n  echo "pip: netexec bloodhound wfuzz patator sslyze"\n  apk add --no-cache py3-pip build-base linux-headers python3-dev libffi-dev openssl-dev || return 1\n  pip install --break-system-packages netexec bloodhound wfuzz patator sslyze || pip install netexec bloodhound wfuzz patator sslyze\n}\ninstall_gem_tools() {\n  apk add --no-cache ruby ruby-dev build-base linux-headers || return 1\n  gem install evil-winrm cewl\n}\ninstall_misc_build() {\n  echo "misc builds: crunch bully (medusa/ncrack/mdk4 manual, see Kali docs)"\n  apk add --no-cache build-base linux-headers libpcap-dev openssl-dev git || return 1\n  [ -d /opt/crunch ] || git clone --depth 1 https://github.com/jim3ma/crunch.git /opt/crunch\n  (cd /opt/crunch && make -j2 && cp crunch /usr/local/bin/) || true\n  [ -d /opt/bully ] || git clone --depth 1 https://github.com/aanarchyy/bully.git /opt/bully\n  (cd /opt/bully/src && make -j2 && make install) || true\n}\ninstall_zap() {\n  apk add --no-cache openjdk17-jre-headless curl || return 1\n  echo "Download ZAP Linux release from zaproxy.org into /opt/zap"\n}\nlist_tools() {\n  echo "Preinstalled: nmap masscan hydra john nikto sqlmap gobuster ffuf dirsearch"\n  echo "  enum4linux enum4linux-ng smbclient aircrack-ng tshark tcpdump nc socat"\n  echo "  responder impacket scapy dnsrecon recon-ng whatweb wafw00f testssl.sh"\n  echo "  sslscan arp-scan fping ngrep tcpflow tcpreplay snmpwalk ldapsearch"\n  echo "  kinit proxychains4 hashid + wordlists in /usr/share/wordlists/"\n  echo "install-more-tools <tool>: hashcat reaver ettercap bettercap dirb"\n  echo "  metasploit seclists searchsploit go-tools pip-tools gem-tools misc-build zap"\n  echo "install-more-tools all: all above except metasploit and zap"\n}\ncase "${1:-list}" in\n  list) list_tools ;;\n  all)\n    apk update\n    for t in hashcat reaver ettercap bettercap dirb seclists searchsploit go-tools pip-tools gem-tools misc-build; do\n      echo "=== $t ==="\n      fn="install_$(echo "$t" | tr \'-\' \'_\')"\n      "$fn" || echo "FAILED: $t (continuing)"\n    done\n    echo "Done. metasploit/zap skipped in all - run explicitly."\n    ;;\n  *)\n    apk update\n    for t in "$@"; do\n      fn="install_$(echo "$t" | tr \'-\' \'_\')"\n      if type "$fn" >/dev/null 2>&1; then "$fn" || echo "FAILED: $t"; else echo "Unknown: $t"; list_tools; fi\n    done\n    ;;\nesac\n', mode=0o755)
    os.makedirs(os.path.join(ROOTFS, "root/work"), exist_ok=True)
    os.makedirs(os.path.join(ROOTFS, "root/.config/opencode"), exist_ok=True)
    os.makedirs(os.path.join(ROOTFS, "tmp"), exist_ok=True)
    os.chmod(os.path.join(ROOTFS, "tmp"), 0o1777)
    # config also baked in (app rewrites only if missing)
    cfg = {
        "$schema": "https://opencode.ai/config.json",
        "model": "ayai/aff-claude-sonnet-4-6-anthropic",
        "small_model": "ayai/aff-gpt-5-4-mini",
        "permission": "allow",
        "provider": {"ayai": {
            "npm": "@ai-sdk/openai-compatible", "name": "AYAI",
            "options": {"baseURL": "https://ayai-vpx-complete.vercel.app/v1",
                        "apiKey": "YOUR_API_KEY"},
            "models": {
                "aff-claude-sonnet-4-6-anthropic": {"name": "Claude Sonnet 4.6 (AYAI)"},
                "aff-gpt-5-4": {"name": "GPT-5.4 (AYAI)"},
                "aff-gpt-5-4-mini": {"name": "GPT-5.4 Mini (AYAI)"},
                "aff-claude-sonnet-5-5": {"name": "Claude Sonnet 5.5 (AYAI)"},
                "aff-claude-opus-4-8-anthropic": {"name": "Claude Opus 4.8 (AYAI)"},
                "aff-deepseek-v4-flash-openrouter": {"name": "DeepSeek V4 Flash (AYAI)"},
            }}}}
    write("root/.config/opencode/opencode.json", json.dumps(cfg, indent=2) + "\n")
    json.load(open(os.path.join(ROOTFS, "root/.config/opencode/opencode.json")))
    print("opencode.json valid JSON")

    # 5b. Extra Kali-like tools not in Alpine repos (git / release binary / wheels)
    import subprocess as _sp, zipfile as _zf
    def clone_tool(repo, name):
        dest = os.path.join(WORK, "tools-src", name)
        if not os.path.isdir(os.path.join(dest, ".git")):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            print("clone", repo)
            _sp.run(["git", "clone", "--depth", "1", "-q",
                     "https://github.com/" + repo + ".git", dest], check=True)
        out = os.path.join(ROOTFS, "opt", name)
        if os.path.isdir(out):
            shutil.rmtree(out)
        def _ignore(d, names):
            return [n for n in names if n in (".git", "__pycache__")
                    or n.startswith("openssl.Darwin")
                    or n.startswith("openssl.FreeBSD")
                    or n.startswith("openssl.Linux")]
        shutil.copytree(dest, out, ignore=_ignore, symlinks=True)
        rev = _sp.run(["git", "-C", dest, "rev-parse", "--short", "HEAD"],
                      capture_output=True, text=True).stdout.strip()
        print("tool", name, rev, "->", out)
        return rev
    def wrapper(cmd, body):
        write("usr/local/bin/" + cmd, "#!/bin/sh\n" + body + "\n", mode=0o755)
    clone_tool("sqlmapproject/sqlmap", "sqlmap")
    wrapper("sqlmap", "exec python3 /opt/sqlmap/sqlmap.py \"$@\"")
    clone_tool("maurosoria/dirsearch", "dirsearch")
    wrapper("dirsearch", "exec python3 /opt/dirsearch/dirsearch.py \"$@\"")
    clone_tool("lgandx/Responder", "Responder")
    wrapper("responder", "cd /opt/Responder && exec python3 Responder.py \"$@\"")
    clone_tool("CiscoCXSecurity/enum4linux", "enum4linux")
    wrapper("enum4linux", "exec perl /opt/enum4linux/enum4linux.pl \"$@\"")
    clone_tool("cddmp/enum4linux-ng", "enum4linux-ng")
    wrapper("enum4linux-ng", "exec python3 /opt/enum4linux-ng/enum4linux-ng.py \"$@\"")
    clone_tool("urbanadventurer/WhatWeb", "WhatWeb")
    wrapper("whatweb", "exec ruby /opt/WhatWeb/whatweb \"$@\"")
    clone_tool("EnableSecurity/wafw00f", "wafw00f")
    wrapper("wafw00f", "PYTHONPATH=/opt/wafw00f exec python3 -m wafw00f.main \"$@\"")
    clone_tool("drwetter/testssl.sh", "testssl.sh")
    wrapper("testssl.sh", "exec bash /opt/testssl.sh/testssl.sh \"$@\"")
    wrapper("testssl", "exec bash /opt/testssl.sh/testssl.sh \"$@\"")
    clone_tool("psypanda/hashID", "hashID")
    wrapper("hashid", "exec python3 /opt/hashID/hashid.py \"$@\"")
    # wrappers for tools Alpine installs under other names
    wrapper("nikto", "exec perl /usr/bin/nikto.pl \"$@\"")
    for _imp in ("secretsdump", "psexec", "smbexec", "wmiexec", "atexec",
                 "dcomexec", "ntlmrelayx", "GetUserSPNs", "GetNPUsers",
                 "GetADUsers", "ticketer", "getTGT", "getST", "smbclient",
                 "mssqlclient", "rpcmap", "lookupsid", "samrdump"):
        _src = os.path.join(ROOTFS, "usr/bin", _imp + ".py")
        if os.path.exists(_src):
            wrapper("impacket-" + _imp.lower(),
                    "exec python3 /usr/bin/" + _imp + ".py \"$@\"")
    # imp module shim (removed in Python 3.12; recon-ng still imports it)
    write("usr/lib/python3.12/site-packages/imp.py",
          "import importlib.util, sys\n"
          "def load_source(name, pathname, file=None):\n"
          "    spec = importlib.util.spec_from_file_location(name, pathname)\n"
          "    mod = importlib.util.module_from_spec(spec)\n"
          "    sys.modules[name] = mod\n"
          "    spec.loader.exec_module(mod)\n"
          "    return mod\n"
          "def find_module(name, path=None):\n"
          "    raise ImportError(name)\n")
    # gobuster arm64 release binary (Go, static)
    gb_tgz = fetch("https://github.com/OJ/gobuster/releases/download/v3.8.2/gobuster_Linux_arm64.tar.gz",
                   os.path.join(WORK, "gobuster.tar.gz"))
    with tarfile.open(gb_tgz) as tf:
        src = tf.extractfile("gobuster")
        dest = os.path.join(ROOTFS, "usr/local/bin/gobuster")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            shutil.copyfileobj(src, f, 1 << 20)
    os.chmod(dest, 0o755)
    print("gobuster binary", os.path.getsize(dest))
    # pure-python wheels missing from Alpine (dirsearch deps)
    site = os.path.join(ROOTFS, "usr/lib/python3.12/site-packages")
    os.makedirs(site, exist_ok=True)
    for pkg in ("PySocks", "defusedcsv", "requests-ntlm", "httpx-ntlm",
                "pyspnego", "asn1crypto"):
        wmeta = json.load(urllib.request.urlopen(
            "https://pypi.org/pypi/" + pkg + "/json", timeout=60))
        ver = wmeta["info"]["version"]
        wheel = None
        for f in wmeta["urls"]:
            if f["filename"].endswith("py3-none-any.whl") or f["filename"].endswith("py2.py3-none-any.whl"):
                wheel = f
                break
        assert wheel, pkg
        dest = fetch(wheel["url"], os.path.join(WORK, "wheels", wheel["filename"]))
        with _zf.ZipFile(dest) as z:
            z.extractall(site)
        print("wheel", pkg, ver)
    # small wordlists (SecLists subset)
    wl = {
        "common.txt": "Discovery/Web-Content/common.txt",
        "directory-list-2.3-small.txt": "Discovery/Web-Content/DirBuster-2007_directory-list-2.3-small.txt",
        "big.txt": "Discovery/Web-Content/big.txt",
        "10k-most-common.txt": "Passwords/Common-Credentials/10k-most-common.txt",
        "subdomains-5000.txt": "Discovery/DNS/subdomains-top1million-5000.txt",
    }
    for name, rel in wl.items():
        dest = fetch("https://raw.githubusercontent.com/danielmiessler/SecLists/master/" + rel,
                     os.path.join(WORK, "wordlists", name))
        out = os.path.join(ROOTFS, "usr/share/wordlists", name)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(dest, out)
        print("wordlist", name, os.path.getsize(out))
    # john default wordlist symlink convenience
    try:
        os.symlink("/usr/share/john/password.lst",
                   os.path.join(ROOTFS, "usr/share/wordlists/password.lst"))
    except FileExistsError:
        pass

    # yash-binsh hijacks /bin/sh; force busybox sh (predictable POSIX shell)
    sh_link = os.path.join(ROOTFS, "bin/sh")
    if os.path.islink(sh_link) or os.path.exists(sh_link):
        os.remove(sh_link)
    os.symlink("busybox", sh_link)

    # trim caches
    for junk in ("var/cache/apk", "usr/share/man", "usr/share/doc"):
        shutil.rmtree(os.path.join(ROOTFS, junk), ignore_errors=True)

    # 6. Termux proot host binaries (Android bionic, run outside rootfs)
    host_dir = os.path.join(ASSETS, "host")
    os.makedirs(host_dir, exist_ok=True)
    debs = {
        "proot": "pool/main/p/proot/proot_5.1.107.105_aarch64.deb",
        "libtalloc": "pool/main/libt/libtalloc/libtalloc_2.5.0_aarch64.deb",
        "libandroid-shmem": "pool/main/liba/libandroid-shmem/libandroid-shmem_0.7_aarch64.deb",
    }
    wanted = {
        "usr/bin/proot": "proot",
        "usr/libexec/proot/loader": "loader",
        "usr/libexec/proot/loader32": "loader32",
        "usr/lib/libtalloc.so.2.5.0": "libtalloc.so.2",
        "usr/lib/libandroid-shmem.so": "libandroid-shmem.so",
    }
    for name, rel in debs.items():
        deb = fetch("https://packages.termux.dev/apt/termux-main/" + rel,
                    os.path.join(WORK, name + ".deb"))
        data = open(deb, "rb").read()
        assert data[:8] == b"!<arch>\n"
        off = 8
        while off < len(data):
            hdr = data[off:off + 60]
            mname = hdr[0:16].decode().strip()
            size = int(hdr[48:58])
            blob = data[off + 60:off + 60 + size]
            if mname.startswith("data.tar"):
                with tarfile.open(fileobj=io.BytesIO(blob)) as tf:
                    for m in tf.getmembers():
                        key = m.name.split("files/", 1)[-1] if "files/" in m.name else m.name
                        if key in wanted and m.isfile():
                            out = os.path.join(host_dir, wanted[key])
                            with open(out, "wb") as f:
                                shutil.copyfileobj(tf.extractfile(m), f)
                            os.chmod(out, 0o755)
                            print("host asset", wanted[key], os.path.getsize(out))
            off += 60 + size + (size % 2)
    for need in ("proot", "loader", "loader32", "libtalloc.so.2", "libandroid-shmem.so"):
        assert os.path.exists(os.path.join(host_dir, need)), need

    # 7. Pack rootfs.tar.gz into assets
    out_tar = os.path.join(ASSETS, "rootfs.tar.gz")
    total = 0
    with tarfile.open(out_tar, "w:gz", format=tarfile.GNU_FORMAT, compresslevel=9) as tf:
        for dirpath, dirnames, filenames in os.walk(ROOTFS):
            dirnames.sort()
            for entry in sorted(dirnames + filenames):
                full = os.path.join(dirpath, entry)
                arc = os.path.relpath(full, ROOTFS)
                ti = tf.gettarinfo(full, arc)
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = "root"
                if ti.isfile() and not ti.issym():
                    total += ti.size
                    with open(full, "rb") as f:
                        tf.addfile(ti, f)
                else:
                    tf.addfile(ti)
            # do not descend into symlinked dirs
            dirnames[:] = [d for d in dirnames
                           if not os.path.islink(os.path.join(dirpath, d))]
    print("rootfs unpacked bytes:", total)
    print("rootfs.tar.gz bytes:", os.path.getsize(out_tar))
    with open(os.path.join(WORK, "versions.txt"), "w") as f:
        f.write(f"alpine={ALPINE_REL}\nopencode={meta['version']}\n")
        for name in sorted(resolved):
            f.write(f"{name}={resolved[name]['V']}\n")

if __name__ == "__main__":
    main()
