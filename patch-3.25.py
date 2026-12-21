#!/usr/bin/env python3
"""3.25: beautiful Claude spark icon everywhere (chat card SVG tile,
model picker, native tab/prompt/agent icons). No other change."""
import math, os, re, shutil
ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)

def read(p): return open(p, encoding="utf-8").read()
def write(p, s): open(p, "w", encoding="utf-8").write(s)
def sub(p, old, new, count=1):
    s = read(p)
    assert old in s, (p, old[:80])
    write(p, s.replace(old, new, count))

# ---- Claude spark geometry: 12 tapered rays, Claude-style sunburst ----
# One ray (pointing up) in a 100x100 box, centre 50,50.
RAY = [(50, 5), (53.5, 20), (55, 33), (54.2, 44), (50, 50),
       (45.8, 44), (45, 33), (46.5, 20)]
def rot(pt, deg):
    a = math.radians(deg); x, y = pt[0] - 50, pt[1] - 50
    return (50 + x * math.cos(a) - y * math.sin(a),
            50 + x * math.sin(a) + y * math.cos(a))
def ray_path(deg, scale=1.0):
    pts = []
    for p in RAY:
        q = (50 + (p[0] - 50) * scale, 50 + (p[1] - 50) * scale)
        pts.append(rot(q, deg))
    d = "M%.1f,%.1f" % pts[0]
    d += " C%.1f,%.1f %.1f,%.1f %.1f,%.1f" % (pts[1] + pts[2] + pts[3])
    d += " C%.1f,%.1f %.1f,%.1f %.1f,%.1f" % (pts[3][0], pts[3][1] + 3,
                                               pts[4][0] + 2, pts[4][1], pts[4][0], pts[4][1])
    d += " C%.1f,%.1f %.1f,%.1f %.1f,%.1f" % (pts[4][0] - 2, pts[4][1],
                                               pts[5][0], pts[5][1] + 3, pts[5][0], pts[5][1])
    d += " C%.1f,%.1f %.1f,%.1f %.1f,%.1f Z" % (pts[6] + pts[7] + pts[0])
    return d
SCALES = [1.0, 0.82, 0.95, 0.78, 1.0, 0.85, 0.93, 0.8, 1.0, 0.84, 0.96, 0.79]
SPARK = " ".join(ray_path(i * 30, SCALES[i]) for i in range(12))

# ---- native vector drawable (tinted by btnIcon like the others) ----
write("app/res/drawable/ic_claude.xml",
      '<?xml version="1.0" encoding="utf-8"?>\n'
      '<!-- 3.25: Claude spark mark, 12 tapered rays (vector, crisp at any size) -->\n'
      '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
      '    android:width="24dp" android:height="24dp"\n'
      '    android:viewportWidth="100" android:viewportHeight="100">\n'
      '    <path android:fillColor="#FFFFFF" android:pathData="' + SPARK + '"/>\n'
      '</vector>\n')

# ---- native usages: Claude tab, Claude prompt card, agent segment/pill ----
MA = "app/src/com/yusf/opencodelinux/MainActivity.java"
shutil.copy2(MA, MA + ".bak-3.24")
sub(MA, 'claudeTabBtn = barButton("Claude", "ic_terminal"',
        'claudeTabBtn = barButton("Claude", "ic_claude"')
sub(MA, 'accessCard(promptCol, "ic_terminal",',
        'accessCard(promptCol, "ic_claude",')
sub(MA, 'String[] segIcons = new String[]{"ic_terminal", "ic_code"};',
        'String[] segIcons = new String[]{"ic_claude", "ic_code"};')
sub(MA, '"claude".equals(code) ? "ic_terminal" : "ic_code"',
        '"claude".equals(code) ? "ic_claude" : "ic_code"')

# ---- chat UI: replace ugly block-character logo with SVG tile ----
CC = "app/assets/claude-chat.py"
shutil.copy2(CC, CC + ".bak-3.24")
s = read(CC)
old_logo = re.search(r'<div class="hdr"><div class="logo">.*?</div>', s, re.S)
assert old_logo, "logo block not found"
svg = ('<div class="hdr"><div class="logo" aria-hidden="true">'
       '<svg viewBox="0 0 100 100" width="46" height="46">'
       '<defs><linearGradient id="cytile" x1="0" y1="0" x2="1" y2="1">'
       '<stop offset="0" stop-color="#2e241d"/><stop offset="1" stop-color="#171210"/>'
       '</linearGradient>'
       '<linearGradient id="cyspark" x1="0" y1="0" x2="1" y2="1">'
       '<stop offset="0" stop-color="#e8956d"/><stop offset="1" stop-color="#c96442"/>'
       '</linearGradient></defs>'
       '<rect x="1.5" y="1.5" width="97" height="97" rx="24" fill="url(#cytile)" '
       'stroke="#4a382c" stroke-width="2"/>'
       '<g transform="translate(50 50) scale(0.78) translate(-50 -50)">'
       '<path fill="url(#cyspark)" d="' + SPARK + '"/></g></svg></div>')
s = s[:old_logo.start()] + svg + s[old_logo.end():]
# crisp tile CSS (override old text-logo rules)
s = s.replace(".hdr .logo{font-size:11.5px;line-height:1.3;flex:none}",
              ".hdr .logo{flex:none;width:46px;height:46px;line-height:0;"
              "filter:drop-shadow(0 4px 10px rgba(0,0,0,.45))}"
              ".hdr .logo svg{display:block}")
assert ".hdr .logo svg{display:block}" in s
# small spark in model-picker heading
mini = ('<svg viewBox="0 0 100 100" width="20" height="20" '
        'style="vertical-align:-4px;margin-inline-end:6px" aria-hidden="true">'
        '<path fill="#d97757" d="' + SPARK + '"/></svg>')
s2 = re.sub(r'(<div class="phead"><h2>)([^<]*</h2>)',
            lambda m: m.group(1) + mini + m.group(2), s, count=1)
assert s2 != s, "model picker heading not found"
s = s2
s = s.replace("<b>Claude Code</b> <span class=\"dim\">v3.24</span>",
              "<b>Claude Code</b> <span class=\"dim\">v3.25</span>")
s = s.replace('"User-Agent": "CyberYousf/3.24"', '"User-Agent": "CyberYousf/3.25"')
write(CC, s)

# ---- version bump ----
sub("app/AndroidManifest.xml", 'android:versionCode="45"', 'android:versionCode="46"')
sub("app/AndroidManifest.xml", 'android:versionName="3.24"', 'android:versionName="3.25"')
sub("build.sh", "cyber-yousf-3.24.apk", "cyber-yousf-3.25.apk", count=10)
sub("build.sh", "# v3.24: Claude/FCC bundle", "# v3.25: Claude/FCC bundle")

# ---- README ----
r = read("README.md")
note = ("## v3.25 (2026-12-21) - beautiful Claude icon\n"
        "- The ugly block-character Claude logo in the chat card is replaced\n"
        "  by a crisp vector Claude spark (12 tapered rays, terracotta\n"
        "  gradient on a warm-charcoal rounded tile, inline SVG, no\n"
        "  pixelation at any size). Same mark in the model-picker heading\n"
        "  and as native vector drawable ic_claude for the Claude tab,\n"
        "  Claude prompt card and agent selector. Launcher icon unchanged.\n\n")
anchor = "## v3.24 (2026-12-21)"
assert anchor in r
write("README.md", r.replace(anchor, note + anchor, 1))
print("PATCH 3.25 OK, spark path chars:", len(SPARK))
