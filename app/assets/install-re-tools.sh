#!/bin/sh
# Cyber Yousf v3.22: Android RE + web security tools, install on demand.
# Authorized research only (own/authorized Android apps + websites).
# Well-known open-source projects only:
#   jadx (Apache-2.0) apktool (Apache-2.0) androguard (Apache-2.0)
#   apkleaks (GPL-3.0) frida-tools (wxWindows) objection (GPL-3.0)
#   gitleaks (MIT) rizin (LGPL-3.0) MobSF (GPL-3.0, heavy/server)
#   nuclei/ffuf/gobuster/httpx/subfinder (MIT) sqlmap (GPL-2.0) nikto (GPL)
# Usage: install-re-tools [list|android|web|all|<tool> ...]
set -u
pip_i() { pip install --break-system-packages "$@" || pip install "$@"; }

install_jadx() {
  apk add --no-cache openjdk17-jre-headless curl unzip || return 1
  if [ ! -x /opt/jadx/bin/jadx ]; then
    mkdir -p /opt/jadx
    curl -L -o /tmp/jadx.zip \
      https://github.com/skylot/jadx/releases/download/v1.5.3/jadx-1.5.3.zip || return 1
    unzip -o /tmp/jadx.zip -d /opt/jadx >/dev/null || return 1
  fi
  ln -sf /opt/jadx/bin/jadx /usr/local/bin/jadx
  jadx --version
}
install_apktool() {
  apk add --no-cache openjdk17-jre-headless curl || return 1
  curl -L -o /usr/local/bin/apktool.jar \
    https://github.com/iBotPeaches/Apktool/releases/download/v2.12.1/apktool_2.12.1.jar || return 1
  printf '#!/bin/sh\nexec java -jar /usr/local/bin/apktool.jar "$@"\n' > /usr/local/bin/apktool
  chmod +x /usr/local/bin/apktool
  apktool --version
}
install_androguard() { apk add --no-cache py3-pip || return 1; pip_i androguard; androguard --help | head -3; }
install_apkleaks() { apk add --no-cache py3-pip || return 1; pip_i apkleaks; apkleaks --help | head -3; }
install_frida() { apk add --no-cache py3-pip || return 1; pip_i frida-tools; frida --version; }
install_objection() { apk add --no-cache py3-pip || return 1; pip_i objection; objection version; }
install_gitleaks() {
  apk add --no-cache go git || return 1
  export GOPATH=/root/go GOBIN=/usr/local/bin
  go install github.com/gitleaks/gitleaks/v8@latest && gitleaks version
}
install_rizin() { apk add --no-cache rizin 2>/dev/null || apk add --no-cache radare2; rizin -v 2>/dev/null || r2 -v; }
install_mobsf() {
  echo "MobSF is heavy (server). Prefer apk-audit + jadx/apktool on phone;"
  echo "run MobSF on a PC/server (docker) for full static+dynamic reports."
  echo "Docs: https://github.com/MobSF/Mobile-Security-Framework-MobSF (GPL-3.0)"
}
install_web() {
  echo "Web tools: nuclei ffuf gobuster httpx subfinder (go), sqlmap nikto"
  apk add --no-cache go git sqlmap nikto ffuf gobuster 2>/dev/null || true
  export GOPATH=/root/go GOBIN=/usr/local/bin
  go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest || true
  go install github.com/projectdiscovery/httpx/cmd/httpx@latest || true
  go install github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest || true
  echo "done (some may already be preinstalled; check: nuclei -version, ffuf -V)"
}
list_tools() {
  echo "Android RE (authorized apps only): jadx apktool androguard apkleaks"
  echo "  frida objection gitleaks rizin mobsf(info) + built-in: apk-audit"
  echo "Web (authorized sites only): web  + built-in: web-audit"
  echo "  (nuclei ffuf gobuster httpx subfinder sqlmap nikto)"
  echo "Usage: install-re-tools android|web|all|<tool> ..."
}
case "${1:-list}" in
  list) list_tools ;;
  android) apk update; for t in jadx apktool androguard apkleaks frida objection gitleaks rizin; do
      echo "=== $t ==="; "install_$t" || echo "FAILED: $t (continuing)"; done ;;
  web) apk update; install_web ;;
  all) apk update; for t in jadx apktool androguard apkleaks frida objection gitleaks rizin web; do
      echo "=== $t ==="; "install_$t" || echo "FAILED: $t (continuing)"; done ;;
  *) apk update; for t in "$@"; do
      if type "install_$t" >/dev/null 2>&1; then "install_$t" || echo "FAILED: $t";
      else echo "Unknown: $t"; list_tools; fi; done ;;
esac
