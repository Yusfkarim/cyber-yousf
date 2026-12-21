#!/usr/bin/env python3
"""Cyber Yousf 3.31 -> 3.32 change record.

3.32 was authored as full-file edits (not a small anchor patch):
  - NEW app/src/com/yusf/opencodelinux/FastLogic.java
    (pure logic: fuzzy/normalisation, mode matrix, scope lock,
    envelope, circuit breaker, journal, timings, notes, instant
    grammar, doctor shape, offline self-check; no Android imports
    so test-3.32.py compiles and executes it standalone)
  - REWRITTEN PhoneAccessibilityService.java fast section
    (snapshot envelope, verify/re-sample, scroll verification,
    user-touch stop, overlay boxes, type selector/append/verify,
    password masking in dump, cache invalidation, other windows)
  - PhoneBridge.java: central fastAct() dispatcher (mode/stop/scope
    for every acting route), new fast/tool routes, POST guard,
    batch/shellbatch caps, instant commands, open-by-name, lock,
    notes, journal/replay/timings/doctor/selfcheck, real minimal
    MCP JSON-RPC at POST /phone/mcp, legacy ui/accessibility routes
    routed through fastAct
  - MainActivity.java: one shared FAST_V332 instruction text for
    PHONE.md + OpenCode AGENTS.md + Claude CLAUDE.md under marker
    cyber-v332 (old cyber-v331-fast block stripped on install),
    cyber-phone MCP registered in OpenCode + Claude config beside
    mt-manager with the rotating bridge token header
  - AndroidManifest.xml versionCode 52->53, versionName 3.31->3.32
  - build.sh APK name cyber-yousf-3.32.apk

This script only verifies a tree already contains the 3.32 files
and applies the version bump if it is still on 3.31 anchors. It
refuses to half-apply on a plain 3.31 tree without the new files.
The destructive-action confirmation gate removed in 3.30 at the
owner's order is NOT re-added.
"""
import pathlib
import sys

P = pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
if not (P / 'app').exists():
    P = pathlib.Path(__file__).resolve().parent

logic = P / 'app/src/com/yusf/opencodelinux/FastLogic.java'
if not logic.exists():
    print('REFUSED: FastLogic.java missing - apply the full 3.32 '
          'source files first (see docstring).')
    sys.exit(1)

manifest = P / 'app/AndroidManifest.xml'
s = manifest.read_text()
s = s.replace('android:versionCode="52"', 'android:versionCode="53"')
s = s.replace('android:versionName="3.31"', 'android:versionName="3.32"')
manifest.write_text(s)

build = P / 'build.sh'
s = build.read_text().replace('cyber-yousf-3.31.apk',
                              'cyber-yousf-3.32.apk')
build.write_text(s)

bridge = (P / 'app/src/com/yusf/opencodelinux/PhoneBridge.java').read_text()
main = (P / 'app/src/com/yusf/opencodelinux/MainActivity.java').read_text()
assert '/phone/mcp' in bridge and 'fastAct' in bridge
assert 'cyber-v332' in main and 'FAST SCREEN v3.31' not in main
assert 'android:versionCode="53"' in manifest.read_text()
print('3.32 tree verified: versionCode 53, MCP, cyber-v332 marker')
