#!/usr/bin/env python3
"""web-audit - authorized web app / website security triage (Cyber Yousf).

Authorized targets only: sites you own or have written permission to
test. Safe checks only (no exploitation, no brute force, no DoS):
security headers, cookie flags, TLS cert, redirects, tech hints,
robots/security.txt, common exposed-file HEAD checks.
Usage: web-audit https://example.com [--out report.md]
Deeper: nuclei/ffuf/sqlmap/nikto/gobuster/httpx/subfinder/ZAP via
install-web-tools / install-more-tools, only on authorized targets.
"""
import socket, ssl, sys, urllib.request, urllib.error
from urllib.parse import urlparse

UA = {"User-Agent": "CyberYousf-web-audit/3.22 (authorized testing)"}
HEADERS = [
    ("strict-transport-security", "HSTS"),
    ("content-security-policy", "CSP"),
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "clickjacking"),
    ("referrer-policy", "referrer policy"),
    ("permissions-policy", "permissions policy"),
]
EXPOSED = ["/.git/HEAD", "/.env", "/wp-config.php.bak", "/backup.zip",
           "/.DS_Store", "/server-status", "/phpinfo.php"]

def fetch(url, method="GET"):
    req = urllib.request.Request(url, headers=UA, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            body = r.read(200_000) if method == "GET" else b""
            return r.status, dict(r.headers), body, r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), b"", url
    except Exception as e:
        return None, {}, str(e).encode(), url

def audit(url):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    p = urlparse(url)
    lines = ["# Web security audit — %s" % url, "",
             "Authorized targets only. Safe triage; confirm findings "
             "manually, then deep-test with nuclei/ffuf/sqlmap/nikto/ZAP.", ""]
    add = lines.append
    status, headers, body, final = fetch(url)
    add("- status: %s, final url: %s" % (status, final))
    if status is None:
        add("- error: %s" % body.decode(errors="replace")[:300])
        return "\n".join(lines) + "\n"
    lower = {k.lower(): v for k, v in headers.items()}
    add("- server: %s" % lower.get("server", "(hidden)"))
    add("- powered-by: %s" % lower.get("x-powered-by", "(hidden)"))
    add("")
    add("## Security headers")
    for name, label in HEADERS:
        add("- %s (%s): %s" % (label, name,
                               lower.get(name, "**MISSING**")[:160]))
    add("")
    add("## Cookies")
    cookies = headers.get("Set-Cookie") or lower.get("set-cookie") or ""
    if cookies:
        for flag in ("Secure", "HttpOnly", "SameSite"):
            add("- %s: %s" % (flag, "yes" if flag.lower() in cookies.lower()
                               else "**missing**"))
    else:
        add("- no Set-Cookie on this response")
    if p.scheme == "https":
        add("")
        add("## TLS")
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((p.hostname, p.port or 443),
                                          timeout=10) as sock:
                with ctx.wrap_socket(sock, server_hostname=p.hostname) as ss:
                    cert = ss.getpeercert()
                    add("- protocol: %s, cipher: %s" % (ss.version(),
                                                        ss.cipher()[0]))
                    add("- cert expires: %s" % cert.get("notAfter"))
                    add("- cert subject: %s" % (cert.get("subject"),))
        except Exception as e:
            add("- TLS check error: %s" % e)
    elif p.scheme == "http":
        add("")
        add("## TLS")
        add("- **plain HTTP** (no TLS) — check https redirect/HSTS")
    text = body.decode(errors="replace").lower()
    add("")
    add("## Tech hints (body)")
    for hint in ("wordpress", "wp-content", "drupal", "joomla", "laravel",
                 "django", "react", "vue", "angular", "jquery", "bootstrap",
                 "cloudflare", "nginx", "apache"):
        if hint in text or hint in str(lower).lower():
            add("- %s" % hint)
    add("")
    add("## robots.txt / security.txt")
    for path in ("/robots.txt", "/.well-known/security.txt"):
        st, _, b, _ = fetch(p.scheme + "://" + p.netloc + path)
        add("- %s: %s (%d bytes)" % (path, st, len(b)))
    add("")
    add("## Common exposed paths (HEAD only)")
    for path in EXPOSED:
        st, _, _, _ = fetch(p.scheme + "://" + p.netloc + path, method="HEAD")
        flag = "  **[check: accessible]**" if st == 200 else ""
        add("- %s: %s%s" % (path, st, flag))
    add("")
    add("## Next steps (authorized only)")
    add("1. httpx/subfinder (recon)  2. nuclei (templates)  3. ffuf/gobuster (content)")
    add("4. nikto (server checks)  5. sqlmap (only with explicit permission, careful)")
    add("6. ZAP-style manual proxy testing; report finding/evidence/impact/fix/retest.")
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(2)
    report = audit(args[0])
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
        open(out, "w", encoding="utf-8").write(report)
        print("wrote", out)
    print(report)
