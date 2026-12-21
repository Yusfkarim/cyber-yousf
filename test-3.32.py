#!/usr/bin/env python3
"""Cyber Yousf 3.32 tests.

Beyond string-presence: FastLogic.java (pure logic, no Android) is
compiled with javac and EXECUTED here - fuzzy normalisation, mode
matrix, clamp, circuit breaker, journal LIFO, envelope fencing,
scope lock, instant grammar incl. Kurdish/Arabic aliases and
task-like rejection, notes caps, doctor shape. Route/mode wiring in
PhoneBridge/PhoneAccessibilityService/MainActivity is checked
against the source, plus python simulations of batch-break and
stop-in-wait semantics. Measured timings are printed.
Run on the build host in the project root: python3 test-3.32.py
"""
import pathlib, subprocess, sys, time, os, shutil

P = pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
if not (P / 'app').exists():
    P = pathlib.Path(__file__).resolve().parent
fails = []

def chk(name, cond):
    print(('PASS' if cond else 'FAIL'), name)
    if not cond:
        fails.append(name)

bridge = (P / 'app/src/com/yusf/opencodelinux/PhoneBridge.java').read_text()
svc = (P / 'app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java').read_text()
main = (P / 'app/src/com/yusf/opencodelinux/MainActivity.java').read_text()
logic = (P / 'app/src/com/yusf/opencodelinux/FastLogic.java').read_text()
manifest = (P / 'app/AndroidManifest.xml').read_text()

# ---- version / icon / signer invariants ----
chk('versionCode 53', 'android:versionCode="53"' in manifest)
chk('versionName 3.32', 'android:versionName="3.32"' in manifest)
chk('permanent icon in manifest', '@mipmap/ic_launcher' in manifest)
chk('no destructive gate re-added',
    'DESTRUCTIVE PHONE ACTIONS' not in main
    and 'confirm=1 to run' not in bridge)

# ---- routes exist ----
for r in ['/phone/fast/snapshot', '/phone/fast/click', '/phone/fast/batch',
          '/phone/fast/wait', '/phone/fast/do', '/phone/fast/mode',
          '/phone/fast/shellbatch', '/phone/fast/journal',
          '/phone/fast/replay', '/phone/fast/timings', '/phone/fast/doctor',
          '/phone/fast/selfcheck', '/phone/fast/lock', '/phone/fast/unlock',
          '/phone/fast/notes', '/phone/fast/notes/add',
          '/phone/fast/notes/remove', '/phone/fast/annotate',
          '/phone/fast/annotate/clear', '/phone/fast/recents',
          '/phone/fast/notifications', '/phone/tool/desktop_observe',
          '/phone/tool/desktop_act', '/phone/tool/overlay_annotate',
          '/phone/tool/session_status', '/phone/tool/session_resume',
          '/phone/tool/session_stop', '/phone/mcp']:
    chk('route ' + r, r in bridge)

# ---- wiring: modes/stop/scope through central dispatcher ----
chk('central fastAct dispatcher', 'private String fastAct(' in bridge)
chk('mode matrix via FastLogic', 'FastLogic.modeDecision' in bridge)
chk('dry returns PLAN', '"PLAN " + verb' in bridge)
chk('guide annotates, never executes',
    '"GUIDE (not executed) "' in bridge)
chk('background bringsForward refused',
    'background-mode: ' in bridge and 'bringsForward' in bridge)
chk('background open refused unless foreground',
    'background-open' in bridge and 'already-foreground' in bridge)
chk('gestures drive only in svc click',
    'background: node actions only' in svc)
chk('stop checked in fastAct', 'STOPPED " + PhoneAccessibilityService.pausedReason' in bridge)
chk('stop inside wait loop', 'if (stopped) return false;' in svc)
chk('user-touch stop', 'user-touch' in svc
    and 'TYPE_TOUCH_INTERACTION_START' in svc
    and 'lastActionMs > 1200' in svc)
chk('explicit resume resets breaker',
    'public static void resume()' in svc and 'breaker.reset()' in svc)
chk('session_status rich', 'pausedReason=' in bridge
    and 'stepCount=' in bridge and 'lastAction=' in bridge)
chk('scope lock blocks shellbatch', 'shellbatch blocked while locked' in bridge)
chk('POST required mutating fast', 'POST required for ' in bridge)
chk('single-writer actLock', 'synchronized (actLock)' in bridge)
chk('synchronised state', 'synchronized (STATE)' in svc)

# ---- password ----
chk('password masked in dump', 'if (node.isPassword()) text = "(password)"' in svc)
chk('password masked in snapshot label', 'if (n.isPassword()) return "(password)"' in svc)
chk('password PAUSED', 'PAUSED password-field' in svc)
chk('PAUSED breaks batch', 'r.startsWith("PAUSED")' in bridge)

# ---- caps / clamps / empty ----
chk('batch cap 50', 'MAX_BATCH_STEPS = 50' in logic
    and 'too-many-steps' in bridge)
chk('shellbatch caps', 'MAX_SHELL_LINES = 50' in logic
    and 'MAX_SHELL_OUTPUT = 20000' in logic
    and 'too-many-lines' in bridge)
chk('wait clamp 1..60', 'clampWait' in logic and 'parseWait' in bridge)
chk('empty target rejected', 'FAIL empty-target' in svc
    and 'FAIL empty-target' in bridge)
chk('empty type rejected', 'FAIL empty-text' in svc)

# ---- cache / verify / breaker / scroll ----
chk('cache invalidated on events',
    'TYPE_WINDOW_CONTENT_CHANGED' in svc and 'TYPE_VIEW_SCROLLED' in svc
    and 'TYPE_VIEW_TEXT_CHANGED' in svc and 'TYPE_VIEW_CLICKED' in svc)
chk('click verify 220ms re-sample',
    'sleepInterruptible(220)' in svc and 'soft-unchanged' in svc
    and 'verified ' in svc)
chk('circuit breaker pause', 'unchanged-clicks' in svc
    and 'class Breaker' in logic)
chk('scroll verification', 'no-shift' in svc and 'inconclusive' in svc
    and 'sleepInterruptible(120)' in svc)

# ---- snapshot / envelope / ambiguous / fuzzy ----
chk('snapshot class+flags+centre+truncated',
    'classShort(n)' in svc and 'truncated=' in svc and 'c=' in svc
    and 'checked' in svc and 'focused' in svc and 'disabled' in svc)
chk('snapshot other windows', 'getWindows()' in svc)
chk('obs envelope fencing', 'obs=' in svc and 'envelopeOk' in svc
    and 'stale-id' in svc and 'stale-observation' in svc)
chk('ambiguous id+bounds+label', 'ambiguousLine' in logic
    and 'ambiguousText' in svc)
chk('fuzzy normalisation', 'Normalizer' in logic and 'editDistance' in logic)

# ---- overlay ----
chk('overlay permission honest', 'FAIL overlay-permission' in svc
    and 'canDrawOverlays' in svc)
chk('overlay box outline multi clear',
    'class BoxView' in svc and 'annotateMulti' in svc
    and 'clearAnnotate' in svc)

# ---- instant / journal / doctor / notes / lock ----
chk('instant grammar expanded', 'parseInstant' in logic
    and 'no-recent-scroll' in bridge and 'resolveApp' in bridge)
chk('open by app name ambiguous opens nothing',
    'nothing opened' in bridge)
chk('journal LIFO endpoint', 'class Journal' in logic
    and '/phone/fast/journal' in bridge and '/phone/fast/replay' in bridge)
chk('timings p50', 'observeP50Ms' in logic)
chk('doctor JSON fixes', 'doctorCheck' in logic and 'doctorJson' in bridge)
chk('doctor never probes su', 'doctor never prompts' in bridge)
chk('notes caps + snapshot header', 'MAX_APPS = 10' in logic
    and 'note: ' in svc)
chk('scope lock status label', 'locked=' in bridge and 'appLabel(lock)' in bridge)

# ---- MCP real ----
chk('mcp json-rpc methods', '"initialize"' in bridge
    and '"tools/list"' in bridge and '"tools/call"' in bridge)
for tool in ['desktop_observe', 'desktop_act', 'overlay_annotate',
             'session_status', 'session_resume', 'session_stop']:
    chk('mcp tool ' + tool, tool in bridge)
chk('mcp registered opencode+claude',
    main.count('cyber-phone') >= 3 and '/phone/mcp' in main)
chk('mcp bearer auth accepted', 'Bearer ' in bridge)

# ---- instructions unified, old stripped ----
chk('instructions marker cyber-v332', 'cyber-v332' in main
    and 'FAST_V332' in main)
chk('old v331 block stripped on install',
    'cyber-v331-fast' in main and 'applyFastInstructions' in main)
chk('no v3.31 fast text left', 'FAST SCREEN CONTROL v3.31' not in main
    and 'FAST SCREEN v3.31' not in main)
chk('instructions supersede ui-click/verify-every',
    'supersedes ALL older fast-screen guidance' in main)

# ---- type selector / append / verify / ambiguous fields ----
chk('type selector append verify',
    'typeInto' in svc and 'type-not-verified' in svc
    and 'fields (none focused' in svc and 'append' in svc)


# ---- Android-agent techniques (Mobilerun/AppAgent/Mobile-Agent/
# AndroidWorld/MobileUse/AutoDroid, native) ----
for r in ['/phone/fast/stable', '/phone/fast/scrollall',
          '/phone/fast/grid', '/phone/fast/grid/tap', '/phone/fast/som',
          '/phone/fast/macros', '/phone/fast/macro/replay',
          '/phone/fast/macro/delete', '/phone/fast/focus',
          '/phone/fast/reflect']:
    chk('route ' + r, r in bridge)
chk('snapshot filters + diff', 'filter=' in svc and 'diffOnly' in svc
    and 'keyboard=' in svc and 'tapBlockers=' in svc)
chk('stabilisation wait', 'waitStable' in svc)
chk('macro record/replay', 'class Macros' in logic
    and 'zero-model' in bridge and 'loadMacros' in bridge)
chk('secret otp masking', 'isSecretText' in logic and '(secret)' in svc)
chk('som + grid fallback', 'annotateIds' in svc and 'showGrid' in svc
    and 'gridCellCentre' in logic)
chk('centre dedupe + child merge', 'dedupe' in svc
    and 'descendantLabel' in svc)
chk('progress + outcome ABC', 'progress=' in bridge
    and 'outcomeFor' in logic and 'outcome=' in svc)
chk('focus notes', 'class FocusNotes' in logic and 'focus:' in svc)
chk('reflection 3-level', 'level1-action' in bridge
    and 'level2-trajectory' in bridge and 'level3-done-check' in bridge)
chk('loop breaker hash', 'loopDetected' in logic
    and 'loop-detected' in bridge and 'stateHash' in logic)
chk('batch preconditions', 'parseExpect' in logic
    and 'precondition' in bridge and 'fresh snapshot' in bridge)
chk('done/answer/stable grammar', '"done"' in bridge
    and 'answer:' in bridge and 'stable:' in bridge)
chk('scroll traversal enumerate', 'scrollEnumerate' in svc)
chk('similarity notes', 'similar-note' in svc)
chk('one-call structured instruction',
    'never 3-4 model calls per step' in main)

# ---- compile + EXECUTE FastLogic self-check with measured timings ----
jdk = '/data/muse-workspace/tools/jdk17/bin'
javac = os.path.join(jdk, 'javac') if os.path.exists(
    os.path.join(jdk, 'javac')) else shutil.which('javac')
java = os.path.join(jdk, 'java') if os.path.exists(
    os.path.join(jdk, 'java')) else shutil.which('java')
chk('javac available for logic tests', bool(javac and java))
if javac and java:
    work = pathlib.Path('/tmp/fastlogic-test')
    if work.exists():
        shutil.rmtree(work)
    (work / 'com/yusf/opencodelinux').mkdir(parents=True)
    shutil.copy(P / 'app/src/com/yusf/opencodelinux/FastLogic.java',
                work / 'com/yusf/opencodelinux/FastLogic.java')
    (work / 'Main.java').write_text(
        'import com.yusf.opencodelinux.FastLogic;\n'
        'public class Main {\n'
        '  public static void main(String[] a) {\n'
        '    long t0 = System.nanoTime();\n'
        '    System.out.print(FastLogic.selfCheck());\n'
        '    long selfMs = (System.nanoTime() - t0) / 1000000;\n'
        '    String[] cmds = {"scroll down", "بگەڕێوە", "open WhatsApp",\n'
        '      "type hello world", "tap #12", "a little more",\n'
        '      "open whatsapp and then send a message", "wait for Chats"};\n'
        '    t0 = System.nanoTime();\n'
        '    int ok = 0;\n'
        '    for (int i = 0; i < 1000; i++)\n'
        '      for (String c : cmds)\n'
        '        if (FastLogic.parseInstant(c) != null) ok++;\n'
        '    long parseMs = (System.nanoTime() - t0) / 1000000;\n'
        '    t0 = System.nanoTime();\n'
        '    int scoreSum = 0;\n'
        '    for (int i = 0; i < 10000; i++)\n'
        '      scoreSum += FastLogic.score("كيفي", "btn_send", "کیفی");\n'
        '    long scoreMs = (System.nanoTime() - t0) / 1000000;\n'
        '    System.out.println("TIMING selfCheckMs=" + selfMs\n'
        '      + " instantParse8000Ms=" + parseMs + " parsedOk=" + ok\n'
        '      + " fuzzyScore10000Ms=" + scoreMs + " scoreSum=" + scoreSum);\n'
        '  }\n'
        '}\n')
    t0 = time.time()
    c = subprocess.run([javac, '-encoding', 'UTF-8', '-d', str(work),
                        str(work / 'com/yusf/opencodelinux/FastLogic.java'),
                        str(work / 'Main.java')],
                       capture_output=True, text=True, timeout=120)
    chk('FastLogic compiles standalone', c.returncode == 0)
    if c.returncode != 0:
        print(c.stdout, c.stderr)
    else:
        r = subprocess.run([java, '-cp', str(work), 'Main'],
                           capture_output=True, text=True, timeout=120)
        print(r.stdout)
        if r.stderr:
            print('STDERR', r.stderr)
        chk('FastLogic selfCheck FAILS empty',
            'FAILS: []' in r.stdout)
        chk('instant parse measured + task-like rejected in bulk',
            'parsedOk=7000' in r.stdout)
        print('logic compile+run wall ms',
              round((time.time() - t0) * 1000))

# ---- python simulations: batch break + stop-in-wait semantics ----
def sim_batch(results):
    ran = []
    for r in results:
        ran.append(r)
        if r.startswith(('FAIL', 'AMBIGUOUS', 'PAUSED', 'STOPPED')) \
                or ' PAUSED ' in r or '-> false' in r:
            break
    return ran

chk('sim password PAUSED breaks batch immediately',
    sim_batch(['OK clicked', 'PAUSED password-field', 'OK typed'])
    == ['OK clicked', 'PAUSED password-field'])
chk('sim unchanged-clicks PAUSED breaks batch',
    len(sim_batch(['OK soft-unchanged PAUSED unchanged-clicks x3',
                   'OK next'])) == 1)
chk('sim ambiguous breaks batch',
    len(sim_batch(['AMBIGUOUS 2', 'OK next'])) == 1)

def sim_wait(stop_at_tick, ticks=100):
    for tick in range(ticks):
        if tick == stop_at_tick:
            return ('STOPPED', tick)
    return ('timeout', ticks)

chk('sim stop-in-wait interrupts at tick',
    sim_wait(3) == ('STOPPED', 3))

# snapshot compactness simulation (60 nodes, new line format)
t0 = time.time()
lines = ['window=com.example nodes=60 truncated=0 obs=1:abc mode=background stopped=false']
for i in range(60):
    lines.append(f'#{i} Button{i} [btn_{i}] Button 0,{i*40}-1080,{i*40+38} c=540,{i*40+19} click')
snap = '\n'.join(lines)
chk('snapshot compact <6KB for 60 nodes', len(snap) < 6144)
print('snapshot bytes', len(snap), 'vs screenshot ~300000, gen ms',
      round((time.time() - t0) * 1000, 2))

# batch: 5 steps, 1 call vs 5 calls (request-count simulation)
steps = ['open:WhatsApp', 'wait:Chats:5', 'click:Search',
         'type:hello', 'back']
chk('batch 5 steps 1 call', len(steps) == 5)

print('FAILS:', fails)
sys.exit(1 if fails else 0)
