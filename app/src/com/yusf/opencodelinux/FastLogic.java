package com.yusf.opencodelinux;

import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * v3.32 pure logic for fast screen control. NO Android imports on
 * purpose: this file compiles and unit-tests standalone with javac
 * (see test-3.32.py, which runs FastLogicSelfTest on the build host),
 * so the fuzzy/mode/parser/journal rules are proven by execution,
 * not only by string-presence checks.
 *
 * Techniques adapted natively for Android from the Freefall /
 * DeskDive / DiveMakeup architecture audit (ideas only, own code).
 */
public final class FastLogic {
    private FastLogic() { }

    // ---------------- text normalisation + fuzzy score ----------------

    /**
     * Locale-safe lowercase + Arabic/Kurdish normalisation so the same
     * word typed with Arabic or Kurdish letters matches:
     * diacritics and tatweel stripped, ة/ه, ي/ی, ك/ک, أإآ/ا, ى/ی,
     * ؤ/و, ئ/ی unified, ZWNJ removed, underscores/dashes become spaces,
     * whitespace collapsed.
     */
    public static String norm(String s) {
        if (s == null) return "";
        String t = Normalizer.normalize(s, Normalizer.Form.NFD);
        StringBuilder sb = new StringBuilder(t.length());
        for (int i = 0; i < t.length(); i++) {
            char c = t.charAt(i);
            int type = Character.getType(c);
            if (type == Character.NON_SPACING_MARK) continue; // diacritics
            switch (c) {
                case 'ـ': // tatweel
                case '‌': // ZWNJ
                case '‍': // ZWJ
                    continue;
                case 'ة': c = 'ه'; break;          // ة -> ه
                case 'ي': case 'ى': case 'ئ': c = 'ی'; break; // ي ى ئ -> ی
                case 'ك': c = 'ک'; break;          // ك -> ک
                case 'أ': case 'إ': case 'آ': c = 'ا'; break;
                case 'ؤ': c = 'و'; break;
                case '_': case '-': c = ' '; break;
                default: break;
            }
            sb.append(c);
        }
        return sb.toString().toLowerCase(Locale.ROOT)
                .replaceAll("\\s+", " ").trim();
    }

    /** Bounded Levenshtein (edit-distance-lite); returns >max early. */
    public static int editDistance(String a, String b, int max) {
        int la = a.length(), lb = b.length();
        if (Math.abs(la - lb) > max) return max + 1;
        int[] prev = new int[lb + 1];
        int[] cur = new int[lb + 1];
        for (int j = 0; j <= lb; j++) prev[j] = j;
        for (int i = 1; i <= la; i++) {
            cur[0] = i;
            int rowMin = cur[0];
            for (int j = 1; j <= lb; j++) {
                int cost = a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1;
                cur[j] = Math.min(Math.min(cur[j - 1] + 1, prev[j] + 1),
                        prev[j - 1] + cost);
                rowMin = Math.min(rowMin, cur[j]);
            }
            if (rowMin > max) return max + 1;
            int[] tmp = prev; prev = cur; cur = tmp;
        }
        return prev[lb];
    }

    /**
     * Fuzzy match score 0..100 for a node label / resource-id against a
     * query. Exact > prefix > token-prefix > contains > token overlap >
     * edit-distance-lite. 0 = no match.
     */
    public static int score(String label, String rid, String query) {
        String l = norm(label), r = norm(rid), t = norm(query);
        if (t.isEmpty()) return 0;
        if (l.equals(t) || r.equals(t)) return 100;
        if (!l.isEmpty() && l.startsWith(t)) return 85;
        if (!r.isEmpty() && r.startsWith(t)) return 82;
        for (String tok : l.split(" ")) if (tok.startsWith(t)) return 75;
        if (l.contains(t) || r.contains(t)) return 60;
        // token overlap: every query token appears in the label
        String[] qt = t.split(" ");
        if (qt.length > 1) {
            int hit = 0;
            for (String q : qt) if (l.contains(q) || r.contains(q)) hit++;
            if (hit == qt.length) return 55;
            if (hit > 0) return 30 + 20 * hit / qt.length;
        }
        // edit-distance-lite for typos on single words
        if (!l.isEmpty() && t.length() >= 4) {
            int max = t.length() >= 7 ? 2 : 1;
            String first = l.split(" ")[0];
            int d = Math.min(editDistance(l, t, max),
                    editDistance(first, t, max));
            if (d <= max) return d == 1 ? 52 : 44;
        }
        return 0;
    }

    // ---------------- clamps ----------------

    /** Wait seconds always clamp into 1..60 (never default-on-range). */
    public static int clampWait(int secs) {
        return Math.max(1, Math.min(60, secs));
    }

    public static int parseWait(String s, int dflt) {
        try {
            return clampWait(Integer.parseInt(String.valueOf(s).trim()));
        } catch (Exception e) {
            return clampWait(dflt);
        }
    }

    public static final int MAX_BATCH_STEPS = 50;
    public static final int MAX_SHELL_LINES = 50;
    public static final int MAX_SHELL_OUTPUT = 20000;

    // ---------------- modes ----------------

    public static boolean isActingVerb(String verb) {
        return verb.equals("click") || verb.equals("id")
                || verb.equals("type") || verb.equals("back")
                || verb.equals("home") || verb.equals("scroll")
                || verb.equals("open") || verb.equals("recents")
                || verb.equals("notifications") || verb.equals("wait")
                || verb.equals("shellbatch") || verb.equals("tapxy")
                || verb.equals("swipe");
    }

    /**
     * Mode matrix decision for one verb:
     *   PLAN     - dry: nothing executes, return the plan
     *   ANNOTATE - guide: no acting verb executes; annotate/plan only
     *   EXECUTE  - background/drive (gesture rules differ, see below)
     * Observe verbs (snapshot/status/journal/...) always EXECUTE.
     */
    public static String modeDecision(String mode, String verb) {
        if (!isActingVerb(verb)) return "EXECUTE";
        if ("dry".equals(mode)) return "PLAN";
        if ("guide".equals(mode)) return "ANNOTATE";
        return "EXECUTE";
    }

    /** Gestures / coordinate taps: drive only. Background is node-action only. */
    public static boolean gesturesAllowed(String mode) {
        return "drive".equals(mode);
    }

    /**
     * Verbs that bring another app/launcher forward. In background mode
     * these are refused (open is allowed only when already foreground,
     * handled by the caller); back stays allowed (in-app navigation).
     */
    public static boolean bringsForward(String verb) {
        return verb.equals("open") || verb.equals("home")
                || verb.equals("recents") || verb.equals("notifications");
    }

    // ---------------- scope lock ----------------

    /** While locked to one package, app-switch verbs are blocked. */
    public static boolean scopeBlocks(String lockPkg, String verb,
                                      String foregroundPkg) {
        if (lockPkg == null || lockPkg.isEmpty()) return false;
        if (verb.equals("open") || verb.equals("home")
                || verb.equals("recents") || verb.equals("notifications"))
            return true;
        // Acting while a different app is foreground is also blocked,
        // so a manual app switch cannot be acted on silently.
        if (isActingVerb(verb) && foregroundPkg != null
                && !foregroundPkg.isEmpty()
                && !foregroundPkg.equals(lockPkg)
                && !verb.equals("wait"))
            return true;
        return false;
    }

    // ---------------- observation envelope ----------------

    /** Short stable hash of a signature list, for the obs token. */
    public static String obsHash(List<String> sigs) {
        int h = 5381;
        for (String s : sigs) h = h * 33 + s.hashCode();
        return Integer.toHexString(h & 0x7fffffff);
    }

    /**
     * Envelope fencing: a click-by-id is only honoured when the node
     * now at that id still has the exact signature captured by the
     * snapshot that issued the id (and the obs token, when supplied,
     * still matches). Anything else is stale and must re-observe.
     */
    public static boolean envelopeOk(String snapSig, String currentSig,
                                     String givenObs, String currentObs) {
        if (snapSig == null || currentSig == null) return false;
        if (!snapSig.equals(currentSig)) return false;
        if (givenObs != null && !givenObs.isEmpty()
                && !givenObs.equals(currentObs)) return false;
        return true;
    }

    // ---------------- circuit breaker (anti-repeat) ----------------

    /**
     * Consecutive clicks on the same target that change nothing pause
     * execution instead of looping forever on a dead button.
     */
    public static final class Breaker {
        public static final int LIMIT = 3;
        private String lastSig = "";
        private int unchangedStreak = 0;

        /** Returns true when execution must pause now. */
        public synchronized boolean record(String targetSig, boolean changed) {
            if (changed) {
                lastSig = targetSig == null ? "" : targetSig;
                unchangedStreak = 0;
                return false;
            }
            if (targetSig != null && targetSig.equals(lastSig)) {
                unchangedStreak++;
            } else {
                lastSig = targetSig == null ? "" : targetSig;
                unchangedStreak = 1;
            }
            return unchangedStreak >= LIMIT;
        }

        public synchronized int streak() { return unchangedStreak; }
        public synchronized void reset() {
            lastSig = ""; unchangedStreak = 0;
        }
    }

    // ---------------- action journal (LIFO, honest undoable) ----------------

    public static final class Journal {
        public static final int CAP = 100;
        public static final class Entry {
            public final long atMs;
            public final String action;
            public final String target;
            public final String result;
            public final boolean undoable;
            public final long observeMs, actMs, verifyMs;
            Entry(long at, String a, String t, String r, boolean u,
                  long o, long ac, long v) {
                atMs = at; action = a; target = t; result = r;
                undoable = u; observeMs = o; actMs = ac; verifyMs = v;
            }
            public String line() {
                return atMs + " " + action + " " + target + " -> " + result
                        + " undoable=" + undoable
                        + " observeMs=" + observeMs + " actMs=" + actMs
                        + " verifyMs=" + verifyMs;
            }
        }
        private final ArrayDeque<Entry> entries = new ArrayDeque<>();

        public synchronized void add(String action, String target,
                String result, boolean undoable,
                long observeMs, long actMs, long verifyMs) {
            entries.addLast(new Entry(System.currentTimeMillis(), action,
                    target == null ? "" : target,
                    result == null ? "" : result, undoable,
                    observeMs, actMs, verifyMs));
            while (entries.size() > CAP) entries.removeFirst();
        }

        /** Newest first (LIFO). */
        public synchronized List<Entry> list() {
            List<Entry> out = new ArrayList<>(entries);
            Collections.reverse(out);
            return out;
        }

        /** Oldest first (replay order). */
        public synchronized List<Entry> replay() {
            return new ArrayList<>(entries);
        }

        public synchronized int size() { return entries.size(); }
        public synchronized Entry last() { return entries.peekLast(); }
    }

    /**
     * Honest undoable flag: only plain navigation (back) is even
     * approximately undoable; clicks that send/delete/submit and typed
     * text are NOT claimed undoable.
     */
    public static boolean undoableFor(String verb) {
        return verb.equals("back");
    }

    // ---------------- timings (six-clocks-lite) ----------------

    public static final class Timings {
        private static final int CAP = 200;
        private final ArrayDeque<long[]> rows = new ArrayDeque<>();

        public synchronized void add(long observeMs, long actMs, long verifyMs) {
            rows.addLast(new long[]{observeMs, actMs, verifyMs});
            while (rows.size() > CAP) rows.removeFirst();
        }

        public synchronized int size() { return rows.size(); }

        public static long p50(List<Long> values) {
            if (values.isEmpty()) return 0;
            List<Long> v = new ArrayList<>(values);
            Collections.sort(v);
            return v.get(v.size() / 2);
        }

        public synchronized String summary() {
            List<Long> o = new ArrayList<>(), a = new ArrayList<>(),
                    vf = new ArrayList<>(), tot = new ArrayList<>();
            for (long[] r : rows) {
                o.add(r[0]); a.add(r[1]); vf.add(r[2]);
                tot.add(r[0] + r[1] + r[2]);
            }
            return "samples=" + rows.size()
                    + " observeP50Ms=" + p50(o)
                    + " actP50Ms=" + p50(a)
                    + " verifyP50Ms=" + p50(vf)
                    + " totalP50Ms=" + p50(tot);
        }
    }

    // ---------------- per-app notes (Freefall-style) ----------------

    public static final class Notes {
        public static final int MAX_APPS = 10;
        public static final int MAX_PER_APP = 5;
        private final LinkedHashMap<String, List<String>> byApp =
                new LinkedHashMap<>();

        /** Returns "OK ..." or a FAIL reason; never evicts silently. */
        public synchronized String add(String pkg, String note) {
            if (pkg == null || pkg.trim().isEmpty())
                return "FAIL empty-package";
            if (note == null || note.trim().isEmpty())
                return "FAIL empty-note";
            String p = pkg.trim();
            List<String> list = byApp.get(p);
            if (list == null) {
                if (byApp.size() >= MAX_APPS)
                    return "FAIL notes-full apps=" + MAX_APPS
                            + " (remove a note first)";
                list = new ArrayList<>();
                byApp.put(p, list);
            }
            if (list.size() >= MAX_PER_APP)
                return "FAIL notes-full per-app=" + MAX_PER_APP
                        + " for " + p;
            list.add(note.trim());
            return "OK note " + list.size() + "/" + MAX_PER_APP
                    + " for " + p;
        }

        public synchronized List<String> list(String pkg) {
            List<String> l = byApp.get(pkg == null ? "" : pkg.trim());
            return l == null ? new ArrayList<String>()
                    : new ArrayList<>(l);
        }

        public synchronized String remove(String pkg, int index1) {
            String p = pkg == null ? "" : pkg.trim();
            List<String> l = byApp.get(p);
            if (l == null || index1 < 1 || index1 > l.size())
                return "FAIL no-note " + index1 + " for " + p;
            String gone = l.remove(index1 - 1);
            if (l.isEmpty()) byApp.remove(p);
            return "OK removed note: " + gone;
        }

        public synchronized int appCount() { return byApp.size(); }

        public synchronized List<String> keys() {
            return new ArrayList<>(byApp.keySet());
        }
    }

    // ---------------- ambiguous formatting ----------------

    /** One ambiguous candidate: #id, label, resource-id, bounds. */
    public static String ambiguousLine(int id, String label, String rid,
                                       int l, int t, int r, int b) {
        return "#" + id + " [" + label + "|" + rid + "] "
                + l + "," + t + "-" + r + "," + b;
    }

    // ---------------- instant command grammar ----------------

    private static boolean hasTaskWords(String normCmd) {
        // Task-like sentences are NOT instant commands.
        String padded = " " + normCmd + " ";
        String[] bad = {" then ", " and then ", "ئینجا", "پاشان",
                "دوای ئەوە", "ثم ", "وبعد", "please ", "تکایە",
                "بۆم بکە", "بۆم بنێرە", "send a message",
                "write a message"};
        for (String w : bad) if (padded.contains(w)) return true;
        return false;
    }

    private static int wordCount(String s) {
        String t = s.trim();
        return t.isEmpty() ? 0 : t.split("\\s+").length;
    }

    /**
     * Conservative instant-command parser (Freefall grammar adapted,
     * plus Kurdish/Arabic aliases). Returns {verb, arg} or null when
     * the text is not an instant command (task-like text is rejected
     * so it goes to the model instead of being half-executed).
     * Verbs: scroll-down scroll-up back home recents notifications
     * snapshot again tap id type wait open.
     */
    public static String[] parseInstant(String raw) {
        if (raw == null) return null;
        String cmd = raw.trim();
        if (cmd.isEmpty() || cmd.length() > 300) return null;
        String n = norm(cmd);
        if (hasTaskWords(n)) return null;

        // exact no-arg commands (English / Kurdish / Arabic)
        switch (n) {
            case "scroll down": case "swipe down": case "down":
            case "خوارەوە": case "بڕۆ خوارەوە": case "سکرۆڵ خوارەوە":
            case "مرر لاسفل": case "مرر للاسفل": case "لاسفل":
                return new String[]{"scroll-down", ""};
            case "scroll up": case "swipe up": case "up":
            case "سەرەوە": case "بڕۆ سەرەوە": case "سکرۆڵ سەرەوە":
            case "مرر لاعلی": case "مرر للاعلی": case "لاعلی":
                return new String[]{"scroll-up", ""};
            case "back": case "go back":
            case "بگەڕێوە": case "گەڕانەوە": case "رجوع": case "عوده":
                return new String[]{"back", ""};
            case "home": case "go home":
            case "ماڵەوە": case "هۆم": case "الرییسیه": case "الصفحه الرییسیه":
                return new String[]{"home", ""};
            case "recents": case "recent apps":
            case "ئەپەکان": case "التطبیقات الاخیره":
                return new String[]{"recents", ""};
            case "notifications": case "notification shade":
            case "ئاگادارکردنەوەکان": case "الاشعارات":
                return new String[]{"notifications", ""};
            case "snapshot": case "observe": case "screen":
            case "دۆخی شاشە": case "شاشە": case "لقطه": case "لقطه الشاشه":
                return new String[]{"snapshot", ""};
            case "again": case "a little more": case "more":
            case "دیسان": case "دووبارە": case "کەمێکی تر":
            case "مره اخری": case "قليلا اکثر":
                return new String[]{"again", ""};
            default: break;
        }

        // tap #id / click #id
        String[] idPrefixes = {"tap #", "click #", "id #", "#"};
        for (String p : idPrefixes) {
            if (n.startsWith(p)) {
                String rest = n.substring(p.length()).trim();
                if (rest.matches("[0-9]{1,4}"))
                    return new String[]{"id", rest};
                return null;
            }
        }

        // prefix commands; arg taken from the ORIGINAL text so typed
        // text and app names keep their exact spelling/case.
        String[][] prefixes = {
                {"tap ", "tap"}, {"click ", "tap"}, {"press ", "tap"},
                {"کلیک ", "tap"}, {"دابگرە ", "tap"}, {"اضغط ", "tap"},
                {"انقر ", "tap"},
                {"type ", "type"}, {"بنووسە ", "type"}, {"اكتب ", "type"},
                {"wait for ", "wait"}, {"wait ", "wait"},
                {"چاوەڕێ بکە ", "wait"}, {"انتظر ", "wait"},
                {"open ", "open"}, {"launch ", "open"},
                {"بکەرەوە ", "open"}, {"افتح ", "open"},
        };
        for (String[] p : prefixes) {
            String pn = norm(p[0]);
            if (n.startsWith(pn + " ") || n.equals(pn)) {
                // locate the arg in the original by word count of prefix
                int words = wordCount(p[0]);
                String[] parts = cmd.split("\\s+", words + 1);
                if (parts.length <= words) return null; // empty arg
                String arg = parts[words].trim();
                if (arg.isEmpty()) return null;
                String verb = p[1];
                if (verb.equals("tap") && wordCount(arg) > 6) return null;
                if (verb.equals("open") && wordCount(arg) > 5) return null;
                if (verb.equals("wait") && wordCount(arg) > 6) return null;
                if ((verb.equals("tap") || verb.equals("open"))
                        && (arg.endsWith("?") || arg.endsWith("؟")))
                    return null;
                return new String[]{verb, arg};
            }
        }
        return null;
    }

    // ---------------- doctor JSON ----------------

    public static String jsonEscape(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        return sb.toString();
    }

    /** One doctor check object; fix is a one-line remedy when failing. */
    public static String doctorCheck(String name, boolean ok,
                                     String detail, String fix) {
        return "{\"name\":\"" + jsonEscape(name) + "\",\"ok\":" + ok
                + ",\"detail\":\"" + jsonEscape(detail) + "\""
                + (ok ? "" : ",\"fix\":\"" + jsonEscape(fix) + "\"")
                + "}";
    }


    // ---------------- v3.32 Android-agent techniques ----------------
    // Native implementations of ideas from Mobilerun (MIT), AppAgent
    // (MIT), Mobile-Agent (MIT), AndroidWorld (Apache-2.0), MobileUse
    // (MIT), AutoDroid (MIT). No code copied; SeeAct (OpenRAIL) was a
    // finding only and contributed nothing.

    /** A/B/C outcome enum (Mobile-Agent): A success, B wrong, C no-effect. */
    public static String outcomeFor(String result) {
        if (result == null) return "B";
        if (result.contains("soft-unchanged") || result.contains("no-shift"))
            return "C";
        if (result.startsWith("OK") || result.contains("verified")
                || result.contains("-> true")) return "A";
        return "B";
    }

    /** Loop-breaker state hash: package + visible-text hash + action. */
    public static String stateHash(String pkg, String visibleHash,
                                   String action) {
        return String.valueOf(pkg) + "|" + String.valueOf(visibleHash)
                + "|" + norm(action);
    }

    /** True when the same state+action repeats 3x within the last 5. */
    public static boolean loopDetected(List<String> recent, String current) {
        int from = Math.max(0, recent.size() - 5);
        int count = 0;
        for (int i = from; i < recent.size(); i++)
            if (recent.get(i).equals(current)) count++;
        return count >= 3;
    }

    /**
     * Secret masking (Mobilerun): OTP/code-like values in a field whose
     * hint/label mentions a code are masked like passwords.
     */
    public static boolean isSecretText(String text, String hint) {
        if (text == null) return false;
        String t = text.trim();
        if (!t.matches("[0-9]{4,8}")) return false;
        String h = norm(hint);
        return h.contains("otp") || h.contains("code")
                || h.contains("verification") || h.contains("pin")
                || h.contains("رمز") || h.contains("کۆد")
                || h.contains("پشکنین");
    }

    /** Grid fallback (AppAgent): cell like B3 -> centre px, or null. */
    public static int[] gridCellCentre(String cell, int cols, int rows,
                                       int width, int height) {
        if (cell == null || cols < 1 || rows < 1) return null;
        String c = cell.trim().toUpperCase(Locale.ROOT);
        if (!c.matches("[A-Z][0-9]{1,2}")) return null;
        int col = c.charAt(0) - 'A';
        int row = Integer.parseInt(c.substring(1)) - 1;
        if (col >= cols || row < 0 || row >= rows) return null;
        return new int[]{(col * width + width / 2) / cols,
                (row * height + height / 2) / rows};
    }

    /** Batch precondition step: expect:pkg=X / expect:text=Y / expect:gen=Z. */
    public static String[] parseExpect(String step) {
        if (step == null || !step.startsWith("expect:")) return null;
        String rest = step.substring(7);
        int eq = rest.indexOf('=');
        if (eq <= 0) return new String[]{"bad", rest};
        String kind = rest.substring(0, eq).trim();
        String value = rest.substring(eq + 1).trim();
        if (value.isEmpty()) return new String[]{"bad", rest};
        if (kind.equals("pkg") || kind.equals("text") || kind.equals("gen"))
            return new String[]{kind, value};
        return new String[]{"bad", rest};
    }

    /** Macro store (Mobilerun): successful batches, text-anchored. */
    public static final class Macros {
        public static final int MAX = 20;
        private final LinkedHashMap<String, List<String>> byName =
                new LinkedHashMap<>();

        public static boolean validName(String name) {
            return name != null && name.matches("[A-Za-z0-9_-]{1,40}");
        }

        public synchronized String put(String name, List<String> steps) {
            if (!validName(name)) return "FAIL bad-macro-name " + name;
            if (steps == null || steps.isEmpty()) return "FAIL empty-macro";
            if (steps.size() > MAX_BATCH_STEPS)
                return "FAIL macro-too-long " + steps.size();
            if (!byName.containsKey(name) && byName.size() >= MAX)
                return "FAIL macros-full " + MAX;
            byName.put(name, new ArrayList<>(steps));
            return "OK macro " + name + " steps=" + steps.size();
        }

        public synchronized List<String> get(String name) {
            List<String> s = byName.get(name);
            return s == null ? null : new ArrayList<>(s);
        }

        public synchronized List<String> names() {
            return new ArrayList<>(byName.keySet());
        }

        public synchronized String delete(String name) {
            return byName.remove(name) != null
                    ? "OK deleted macro " + name
                    : "FAIL no-macro " + name;
        }
    }

    /** Focus notes (Mobile-Agent): facts copied from screens, capped. */
    public static final class FocusNotes {
        public static final int MAX = 20;
        private final ArrayDeque<String> notes = new ArrayDeque<>();

        public synchronized void add(String note) {
            if (note == null || note.trim().isEmpty()) return;
            notes.addLast(note.trim());
            while (notes.size() > MAX) notes.removeFirst();
        }

        public synchronized List<String> list() {
            return new ArrayList<>(notes);
        }

        public synchronized void clear() { notes.clear(); }
    }

    // ---------------- offline self-check ----------------

    /**
     * Simulated offline checks of the pure rules. Used by
     * /phone/fast/selfcheck and by the build-host unit test, so the
     * exact same assertions run in both places.
     * Returns lines "PASS name" / "FAIL name"; last line FAILS: [...]
     */
    public static String selfCheck() {
        StringBuilder out = new StringBuilder();
        List<String> fails = new ArrayList<>();
        java.util.function.BiConsumer<String, Boolean> chk = (name, cond) -> {
            out.append(cond ? "PASS " : "FAIL ").append(name).append('\n');
            if (!cond) fails.add(name);
        };

        // normalisation + fuzzy
        chk.accept("norm arabic-yeh/kaf", norm("كيفي").equals(norm("کیفی")));
        chk.accept("norm teh-marbuta", norm("مدرسة").equals(norm("مدرسه")));
        chk.accept("norm diacritics", norm("سَلَام").equals(norm("سلام")));
        chk.accept("norm tatweel", norm("ســلام").equals(norm("سلام")));
        chk.accept("score exact>prefix>contains",
                score("OK", "", "ok") > score("Okay", "", "ok")
                        && score("Okay", "", "ok") > score("Book now", "", "ok")
                        && score("Book now", "", "ok") > 0);
        chk.accept("score kurdish variant",
                score("کیفی", "", "كيفي") == 100);
        chk.accept("score typo-lite", score("Settings", "", "Setings") > 0
                && score("Settings", "", "Setings") < 60);
        chk.accept("score empty query", score("OK", "", "") == 0);
        chk.accept("score rid", score("", "btn_send", "send") > 0);

        // clamps
        chk.accept("clamp wait low", clampWait(0) == 1 && clampWait(-5) == 1);
        chk.accept("clamp wait high", clampWait(999) == 60);
        chk.accept("parse wait clamp not default",
                parseWait("999", 10) == 60 && parseWait("0", 10) == 1
                        && parseWait("x", 10) == 10);

        // mode matrix: dry/guide never execute an acting verb
        String[] verbs = {"click", "id", "type", "back", "home", "scroll",
                "open", "recents", "notifications", "wait", "shellbatch"};
        boolean matrix = true;
        for (String v : verbs) {
            if (!modeDecision("dry", v).equals("PLAN")) matrix = false;
            if (!modeDecision("guide", v).equals("ANNOTATE")) matrix = false;
            if (!modeDecision("background", v).equals("EXECUTE")) matrix = false;
            if (!modeDecision("drive", v).equals("EXECUTE")) matrix = false;
        }
        chk.accept("mode matrix all verbs", matrix);
        chk.accept("observe always executes",
                modeDecision("dry", "snapshot").equals("EXECUTE")
                        && modeDecision("guide", "status").equals("EXECUTE"));
        chk.accept("gestures drive only",
                gesturesAllowed("drive") && !gesturesAllowed("background")
                        && !gesturesAllowed("guide") && !gesturesAllowed("dry"));
        chk.accept("bringsForward set",
                bringsForward("open") && bringsForward("home")
                        && !bringsForward("back") && !bringsForward("click"));

        // scope lock
        chk.accept("scope blocks switch",
                scopeBlocks("com.a", "open", "com.a")
                        && scopeBlocks("com.a", "home", "com.a")
                        && scopeBlocks("com.a", "recents", "com.a"));
        chk.accept("scope allows in-app",
                !scopeBlocks("com.a", "click", "com.a")
                        && !scopeBlocks("com.a", "back", "com.a"));
        chk.accept("scope blocks other foreground",
                scopeBlocks("com.a", "click", "com.b"));
        chk.accept("scope off allows",
                !scopeBlocks("", "open", "com.b"));

        // envelope fencing
        chk.accept("envelope ok",
                envelopeOk("sig1", "sig1", "7:abc", "7:abc"));
        chk.accept("envelope stale sig refused",
                !envelopeOk("sig1", "sig2", "", "7:abc"));
        chk.accept("envelope stale obs refused",
                !envelopeOk("sig1", "sig1", "6:abc", "7:abc"));

        // circuit breaker
        Breaker br = new Breaker();
        boolean p1 = br.record("a", false);
        boolean p2 = br.record("a", false);
        boolean p3 = br.record("a", false);
        chk.accept("breaker pauses at 3 unchanged", !p1 && !p2 && p3);
        Breaker br2 = new Breaker();
        br2.record("a", false); br2.record("a", false);
        chk.accept("breaker resets on change",
                !br2.record("a", true) && br2.streak() == 0);
        Breaker br3 = new Breaker();
        br3.record("a", false); br3.record("a", false);
        chk.accept("breaker different target no pause",
                !br3.record("b", false));

        // journal LIFO + cap + honest undoable
        Journal j = new Journal();
        for (int i = 0; i < 105; i++)
            j.add("click", "t" + i, "OK", false, 1, 2, 3);
        chk.accept("journal cap 100", j.size() == 100);
        chk.accept("journal LIFO",
                j.list().get(0).target.equals("t104")
                        && j.replay().get(0).target.equals("t5"));
        chk.accept("undoable honest",
                undoableFor("back") && !undoableFor("click")
                        && !undoableFor("type") && !undoableFor("open"));

        // timings p50
        Timings tm = new Timings();
        for (int i = 1; i <= 5; i++) tm.add(i * 10, i * 20, i * 30);
        chk.accept("timings p50", tm.summary().contains("observeP50Ms=30")
                && tm.summary().contains("samples=5"));

        // notes caps
        Notes nt = new Notes();
        boolean notesOk = true;
        for (int i = 0; i < 5; i++)
            notesOk &= nt.add("com.a", "n" + i).startsWith("OK");
        notesOk &= nt.add("com.a", "sixth").startsWith("FAIL");
        for (int i = 0; i < 9; i++) nt.add("com.x" + i, "n");
        notesOk &= nt.add("com.eleventh", "n").startsWith("FAIL");
        notesOk &= nt.remove("com.a", 1).startsWith("OK");
        notesOk &= nt.list("com.a").size() == 4;
        chk.accept("notes caps 10x5", notesOk);

        // instant grammar
        chk.accept("instant scroll", eq(parseInstant("scroll down"),
                "scroll-down", ""));
        chk.accept("instant arabic again/home/recents",
                eq(parseInstant("مرة أخرى"), "again", "")
                        && eq(parseInstant("الرئيسية"), "home", "")
                        && eq(parseInstant("التطبيقات الأخيرة"), "recents", "")
                        && eq(parseInstant("مرر لأعلى"), "scroll-up", ""));
        chk.accept("instant kurdish back",
                eq(parseInstant("بگەڕێوە"), "back", ""));
        chk.accept("instant kurdish scroll",
                eq(parseInstant("خوارەوە"), "scroll-down", ""));
        chk.accept("instant arabic open",
                eq(parseInstant("افتح واتساب"), "open", "واتساب"));
        chk.accept("instant type keeps text",
                eq(parseInstant("type hello world again"),
                        "type", "hello world again"));
        chk.accept("instant tap id", eq(parseInstant("tap #12"), "id", "12"));
        chk.accept("instant wait", eq(parseInstant("wait for Chats"),
                "wait", "Chats"));
        chk.accept("instant again", eq(parseInstant("a little more"),
                "again", ""));
        chk.accept("instant recents/notifications",
                eq(parseInstant("recents"), "recents", "")
                        && eq(parseInstant("notifications"),
                                "notifications", ""));
        chk.accept("instant task-like rejected",
                parseInstant("open whatsapp and then send a message to ali")
                        == null
                        && parseInstant("please tap the big red button")
                                == null
                        && parseInstant("tap the button that says ok?") == null
                        && parseInstant("what is the weather today") == null);
        chk.accept("instant empty arg rejected",
                parseInstant("tap") == null && parseInstant("open") == null
                        && parseInstant("") == null);

        // ambiguous line carries id + bounds + label
        String amb = ambiguousLine(3, "Send", "btn_send", 10, 20, 110, 80);
        chk.accept("ambiguous line shape",
                amb.contains("#3") && amb.contains("Send")
                        && amb.contains("10,20-110,80"));

        // doctor shape
        String doc = doctorCheck("overlay", false, "denied", "grant it");
        chk.accept("doctor failing check has fix",
                doc.contains("\"ok\":false") && doc.contains("\"fix\""));
        chk.accept("doctor ok check no fix",
                !doctorCheck("a11y", true, "on", "x").contains("\"fix\""));


        // Android-agent techniques
        chk.accept("outcome A/B/C",
                outcomeFor("OK clicked verified").equals("A")
                        && outcomeFor("FAIL not-found").equals("B")
                        && outcomeFor("OK soft-unchanged").equals("C"));
        List<String> hashes = new ArrayList<>();
        String h = stateHash("com.a", "abc", "click Send");
        hashes.add(h); hashes.add(h); hashes.add(h);
        chk.accept("loop detected 3-in-5", loopDetected(hashes, h)
                && !loopDetected(hashes,
                        stateHash("com.a", "xyz", "click Send")));
        chk.accept("secret otp masking",
                isSecretText("123456", "OTP code")
                        && isSecretText("1234", "کۆد")
                        && !isSecretText("123456", "amount")
                        && !isSecretText("hello", "OTP"));
        int[] centre = gridCellCentre("B3", 4, 6, 1080, 2400);
        chk.accept("grid cell centre", centre != null
                && centre[0] == 405 && centre[1] == 1000
                && gridCellCentre("Z9", 4, 6, 1080, 2400) == null
                && gridCellCentre("bad", 4, 6, 1080, 2400) == null);
        chk.accept("expect parse",
                parseExpect("expect:pkg=com.a")[0].equals("pkg")
                        && parseExpect("expect:text=Chats")[1].equals("Chats")
                        && parseExpect("expect:bogus=x")[0].equals("bad")
                        && parseExpect("click:OK") == null);
        Macros mac = new Macros();
        List<String> msteps = new ArrayList<>();
        msteps.add("click:Search"); msteps.add("type:hello");
        chk.accept("macro store",
                mac.put("search-hello", msteps).startsWith("OK")
                        && mac.get("search-hello").size() == 2
                        && mac.put("bad name!", msteps).startsWith("FAIL")
                        && mac.delete("search-hello").startsWith("OK")
                        && mac.get("search-hello") == null);
        FocusNotes fn = new FocusNotes();
        for (int i = 0; i < 25; i++) fn.add("fact " + i);
        chk.accept("focus notes cap", fn.list().size() == 20
                && fn.list().get(0).equals("fact 5"));

        out.append("FAILS: ").append(fails).append('\n');
        return out.toString();
    }

    private static boolean eq(String[] got, String verb, String arg) {
        return got != null && got[0].equals(verb) && got[1].equals(arg);
    }
}
