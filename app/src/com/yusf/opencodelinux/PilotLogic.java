package com.yusf.opencodelinux;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Ultron Pilot pure logic (v3.49): step-JSON parsing/repair, safety
 * gates and instant-command parsing. No Android imports so it is
 * unit-testable on a plain JVM (test-3.49-pilot.py compiles and runs
 * selfCheck()).
 *
 * Inspired by OpenUltron Pilot (github.com/codeWithNitish01/OpenUltron,
 * Apache-2.0): read the screen, ask the model for ONE step, execute,
 * re-read, verify; ask before post/send/buy/delete; never touch
 * banking/password apps or type secrets. Implementation is native to
 * Cyber Yousf (existing PhoneAccessibilityService snapshot/click/type
 * infrastructure); no OpenUltron code is copied.
 */
public final class PilotLogic {
    private PilotLogic() { }

    public static final class Step {
        public String action = "";   // tap|scroll|type|open_app|back|home|
                                     // recents|notifications|wait|ask_user|done
        public int id = -1;          // snapshot #id
        public int x = -1, y = -1;   // coordinate fallback
        public String text = "";     // type text / tap label / scroll dir
        public String app = "";      // open_app target
        public int seconds = 0;      // wait
        public String question = ""; // ask_user
        public String thought = "";  // short reasoning, shown closed
        public String say = "";      // done message for the user
        public String raw = "";
        public boolean valid() { return !action.isEmpty(); }
        public String describe() {
            StringBuilder sb = new StringBuilder(action);
            if (id >= 0) sb.append(" #").append(id);
            if (x >= 0) sb.append(" ").append(x).append(",").append(y);
            if (!app.isEmpty()) sb.append(" ").append(app);
            if (!text.isEmpty()) sb.append(" \"")
                    .append(text.length() > 60 ? text.substring(0, 60) + "…" : text)
                    .append('"');
            if (seconds > 0) sb.append(" ").append(seconds).append("s");
            return sb.toString();
        }
    }

    private static String normAction(String a) {
        if (a == null) return "";
        a = a.trim().toLowerCase(Locale.ROOT)
                .replace('-', '_').replace(' ', '_');
        switch (a) {
            case "tap": case "click": case "press": case "touch":
            case "tap_element": case "click_element": return "tap";
            case "scroll": case "swipe": return "scroll";
            case "type": case "input": case "enter_text": case "write":
            case "set_text": return "type";
            case "open_app": case "open": case "launch": case "launch_app":
                return "open_app";
            case "back": case "go_back": return "back";
            case "home": case "go_home": return "home";
            case "recents": case "recent_apps": return "recents";
            case "notifications": case "notification_shade":
                return "notifications";
            case "wait": case "sleep": case "pause": return "wait";
            case "ask_user": case "ask": case "question": case "confirm":
                return "ask_user";
            case "done": case "finish": case "complete": case "answer":
                return "done";
            default: return "";
        }
    }

    /** Extract the first balanced {...} object from model text. */
    static String extractObject(String s) {
        if (s == null) return null;
        int start = s.indexOf('{');
        if (start < 0) return null;
        int depth = 0;
        boolean inStr = false, esc = false;
        for (int i = start; i < s.length(); i++) {
            char c = s.charAt(i);
            if (inStr) {
                if (esc) esc = false;
                else if (c == '\\') esc = true;
                else if (c == '"') inStr = false;
                continue;
            }
            if (c == '"') inStr = true;
            else if (c == '{') depth++;
            else if (c == '}') {
                depth--;
                if (depth == 0) return s.substring(start, i + 1);
            }
        }
        return s.substring(start); // truncated: repair may still save it
    }

    private static String jsonString(String obj, String... keys) {
        for (String k : keys) {
            Pattern p = Pattern.compile(
                    "\"" + Pattern.quote(k) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
            Matcher m = p.matcher(obj);
            if (m.find()) return unescape(m.group(1));
            // single-quoted repair: 'key': 'value'
            Pattern p2 = Pattern.compile(
                    "['\"]" + Pattern.quote(k) + "['\"]\\s*:\\s*'([^']*)'");
            Matcher m2 = p2.matcher(obj);
            if (m2.find()) return m2.group(1);
        }
        return "";
    }

    private static int jsonInt(String obj, int dflt, String... keys) {
        for (String k : keys) {
            Pattern p = Pattern.compile(
                    "\"" + Pattern.quote(k) + "\"\\s*:\\s*\"?#?(-?\\d+)\"?");
            Matcher m = p.matcher(obj);
            if (m.find()) {
                try { return Integer.parseInt(m.group(1)); }
                catch (Exception ignored) { }
            }
        }
        return dflt;
    }

    static String unescape(String s) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(++i);
                switch (n) {
                    case 'n': sb.append('\n'); break;
                    case 't': sb.append('\t'); break;
                    case 'r': sb.append('\r'); break;
                    case 'u':
                        if (i + 4 < s.length()) {
                            try {
                                sb.append((char) Integer.parseInt(
                                        s.substring(i + 1, i + 5), 16));
                                i += 4;
                            } catch (Exception e) { sb.append('u'); }
                        } else sb.append('u');
                        break;
                    default: sb.append(n);
                }
            } else sb.append(c);
        }
        return sb.toString();
    }

    /**
     * Parse one model step. Tolerates code fences, prose around the
     * JSON, trailing commas, single quotes, "#3" ids and action
     * synonyms. Returns a Step with empty action when unusable.
     */
    public static Step parseStep(String modelText) {
        Step st = new Step();
        if (modelText == null) return st;
        st.raw = modelText.length() > 2000
                ? modelText.substring(0, 2000) : modelText;
        String obj = extractObject(modelText);
        if (obj == null) {
            // bare-word repair: model answered just "back" / "done"
            String w = modelText.trim().toLowerCase(Locale.ROOT);
            String a = normAction(w);
            if (!a.isEmpty() && w.length() <= 20) st.action = a;
            return st;
        }
        obj = obj.replaceAll(",\\s*([}\\]])", "$1"); // trailing commas
        st.action = normAction(jsonString(obj, "action", "act", "type_action"));
        // "type" is also our action name; only use it as action when
        // no explicit action key exists and it names a known action.
        if (st.action.isEmpty()) {
            String t = jsonString(obj, "type");
            // avoid treating {"type":"text"} payloads as actions
            if (!t.isEmpty() && !t.equalsIgnoreCase("text"))
                st.action = normAction(t);
        }
        st.id = jsonInt(obj, -1, "id", "element", "element_id", "index", "target_id");
        st.x = jsonInt(obj, -1, "x");
        st.y = jsonInt(obj, -1, "y");
        st.text = jsonString(obj, "text", "value", "input", "label", "target");
        st.app = jsonString(obj, "app", "package", "app_name");
        st.seconds = jsonInt(obj, 0, "seconds", "wait_seconds", "duration");
        st.question = jsonString(obj, "question", "ask");
        st.thought = jsonString(obj, "thought", "reason", "thinking", "why");
        st.say = jsonString(obj, "say", "message", "answer", "result", "summary");
        if (st.action.equals("open_app") && st.app.isEmpty()) st.app = st.text;
        if (st.action.equals("ask_user") && st.question.isEmpty())
            st.question = !st.say.isEmpty() ? st.say : st.text;
        if (st.action.equals("done") && st.say.isEmpty()) st.say = st.text;
        if (st.action.equals("wait")) {
            if (st.seconds <= 0) st.seconds = 2;
            if (st.seconds > 30) st.seconds = 30;
        }
        if (st.action.equals("scroll")) {
            String d = (st.text + " " + jsonString(obj, "direction"))
                    .toLowerCase(Locale.ROOT);
            st.text = (d.contains("up") || d.contains("سەرەوە")
                    || d.contains("لأعلى") || d.contains("لاعلى"))
                    ? "up" : "down";
        }
        return st;
    }

    // ---------------- safety gates (Ultron rules) ----------------

    private static final Pattern RISKY_EN = Pattern.compile(
            "\\b(send|post|publish|submit|reply|share|forward|tweet|"
            + "buy|pay|purchase|order|checkout|check out|subscribe|"
            + "donate|book|transfer|withdraw|deposit|delete|remove|"
            + "erase|uninstall|confirm|accept|agree|allow|grant|"
            + "install|update|sign in|log in|login|call|message)\\b",
            Pattern.CASE_INSENSITIVE);

    private static final String[] RISKY_KU_AR = {
            "بنێرە", "ناردن", "بڵاوبکەرەوە", "بڵاوکردنەوە", "بکڕە",
            "کڕین", "بسڕەوە", "سڕینەوە", "پارە بدە", "پارەدان",
            "پشتڕاست بکەرەوە", "قبووڵ بکە", "ڕێگە بدە", "دابمەزرێنە",
            "أرسل", "إرسال", "انشر", "نشر", "اشتر", "شراء", "احذف",
            "حذف", "ادفع", "دفع", "تأكيد", "أكد", "قبول", "سماح",
            "تثبيت", "تحويل", "سحب", "إيداع"
    };

    /** A tap/type target that needs the user's Yes/No first. */
    public static boolean riskyLabel(String label, String rid) {
        String s = ((label == null ? "" : label) + " "
                + (rid == null ? "" : rid).replace('_', ' ')).trim();
        if (s.isEmpty()) return false;
        // "X's post" is the photo, not the act of posting (Ultron rule)
        String cleaned = s.replaceAll("(?i)\\S+['’]s (post|update)\\b", "");
        if (RISKY_EN.matcher(cleaned).find()) return true;
        for (String w : RISKY_KU_AR) if (s.contains(w)) return true;
        return false;
    }

    private static final Pattern SENSITIVE_PKG = Pattern.compile(
            "bank|wallet|paytm|phonepe|paypal|coinbase|binance|metamask|"
            + "authenticator|password|1password|bitwarden|lastpass|"
            + "keepass|dashlane|proton\\.pass|\\.pay\\b|gpay|applepay|"
            + "samsungpay|finance|trading|broker|crypto",
            Pattern.CASE_INSENSITIVE);

    private static final String[] SENSITIVE_WORDS = {
            "bank", "wallet", "password manager", "authenticator",
            "بانک", "بانكي", "بنك", "المصرف", "محفظة", "جزدان",
            "پاسۆرد", "كلمة المرور", "کۆدی نهێنی"
    };

    /** Banking / payment / password apps: Pilot never reads or acts. */
    public static boolean sensitiveApp(String pkg, String label) {
        if (pkg != null && SENSITIVE_PKG.matcher(pkg).find()) return true;
        String s = ((label == null ? "" : label)).toLowerCase(Locale.ROOT);
        for (String w : SENSITIVE_WORDS) if (s.contains(w)) return true;
        return false;
    }

    private static final Pattern SECRET_FIELD = Pattern.compile(
            "\\b(password|passcode|pin|otp|cvv|secret|verification code)\\b",
            Pattern.CASE_INSENSITIVE);

    /** A field Pilot must never type into. */
    public static boolean secretField(String label, String rid) {
        String s = ((label == null ? "" : label) + " "
                + (rid == null ? "" : rid).replace('_', ' '));
        if (SECRET_FIELD.matcher(s).find()) return true;
        return s.contains("پاسۆرد") || s.contains("کۆدی")
                || s.contains("كلمة المرور") || s.contains("رمز التحقق")
                || s.contains("(password)") || s.contains("(secret)");
    }

    // ---------------- instant commands (no model) ----------------

    /**
     * Extra instant commands beyond FastLogic.parseInstant:
     * flashlight, volume, battery, alarm, timer. Kurdish/Arabic/
     * English. Returns {verb, arg} or null. Verbs: flashlight
     * (on|off|toggle), volume (up|down|mute), battery, alarm
     * (H:MM), timer (seconds).
     */
    public static String[] parseInstantExtra(String raw) {
        if (raw == null) return null;
        String cmd = raw.trim();
        if (cmd.isEmpty() || cmd.length() > 120) return null;
        String n = FastLogic.norm(cmd);

        // alarm HH:MM (also "alarm 7", "ئەلارم 7:30", "منبه ٧")
        Matcher am = Pattern.compile(
                "(alarm|یەلارم|الارم|منبه|هەڵسان)\\D{0,12}?(\\d{1,2})(?:[:.](\\d{2}))?")
                .matcher(n);
        if (am.find()) {
            int h = Integer.parseInt(am.group(2));
            int min = am.group(3) == null ? 0 : Integer.parseInt(am.group(3));
            if (h <= 23 && min <= 59) return new String[]{"alarm", h + ":" + min};
            return null;
        }
        // timer N min/sec
        Matcher tm = Pattern.compile(
                "(timer|تایمەر|موقت)\\D{0,12}?(\\d{1,3})\\s*"
                + "(min|minute|minutes|خولەک|دقیقه|دقائق|sec|second|seconds|چرکە|ثانیه|ثوانی)?")
                .matcher(n);
        if (tm.find()) {
            int v = Integer.parseInt(tm.group(2));
            String unit = tm.group(3) == null ? "min" : tm.group(3);
            boolean sec = unit.startsWith("sec") || unit.equals("چرکە")
                    || unit.startsWith("ثان");
            int secs = sec ? v : v * 60;
            if (secs > 0 && secs <= 86400)
                return new String[]{"timer", String.valueOf(secs)};
            return null;
        }
        if (containsAny(n, "flashlight", "torch", "چرای مۆبایل", "فلاش",
                "مصباح", "الكشاف")) {
            if (containsAny(n, "off", "بکوژێنەوە", "کوژاندنەوە", "أطفئ",
                    "اطفئ", "إطفاء"))
                return new String[]{"flashlight", "off"};
            if (containsAny(n, "on", "داگیرسێنە", "هەڵبکە", "شغل",
                    "تشغيل", "افتح"))
                return new String[]{"flashlight", "on"};
            return new String[]{"flashlight", "toggle"};
        }
        if (containsAny(n, "volume up", "louder", "دەنگ بەرز", "دەنگەکە بەرز",
                "ارفع الصوت", "رفع الصوت"))
            return new String[]{"volume", "up"};
        if (containsAny(n, "volume down", "quieter", "دەنگ نزم",
                "دەنگەکە نزم", "اخفض الصوت", "خفض الصوت"))
            return new String[]{"volume", "down"};
        if (containsAny(n, "mute", "silent", "بێدەنگ", "كتم", "صامت"))
            return new String[]{"volume", "mute"};
        if (containsAny(n, "battery", "پاتری", "شەحن", "البطارية", "الشحن"))
            return new String[]{"battery", ""};

        if (containsAny(n, "pause music", "pause the music",
                "مۆسیقاکە بوەستێنە", "أوقف الموسيقى", "ايقاف الموسيقى"))
            return new String[]{"music", "pause"};
        if (containsAny(n, "resume music", "play music",
                "مۆسیقاکە لێبدە", "شغل الموسيقى", "تشغيل الموسيقى"))
            return new String[]{"music", "play"};
        if (containsAny(n, "next song", "گۆرانیی دواتر", "الأغنية التالية"))
            return new String[]{"music", "next"};
        if (containsAny(n, "previous song", "گۆرانیی پێشوو",
                "الأغنية السابقة"))
            return new String[]{"music", "prev"};
        Matcher play = Pattern.compile(
                "(?:play|لێبدە|شغل)\\s+(.{2,80})").matcher(cmd);
        if (play.find() && !n.contains("music"))
            return new String[]{"play", play.group(1).trim()};
        Matcher call = Pattern.compile(
                "(?:call|پەیوەندی بکە بە|اتصل ب?)\\s*([+0-9][0-9 ]{5,20})")
                .matcher(cmd);
        if (call.find())
            return new String[]{"call", call.group(1).replace(" ", "")};
        if (containsAny(n, "wifi settings", "wi-fi settings",
                "ڕێکخستنی وایفای", "إعدادات الواي فاي"))
            return new String[]{"settings", "wifi"};
        if (n.equals("settings") || n.equals("open settings")
                || n.equals("ڕێکخستنەکان بکەرەوە")
                || n.equals("افتح الإعدادات"))
            return new String[]{"settings", ""};
        return null;
    }

    private static boolean containsAny(String s, String... parts) {
        for (String p : parts) if (s.contains(FastLogic.norm(p))) return true;
        return false;
    }

    // ---------------- prompt ----------------

    /** One-step planning prompt sent to the chosen model. */
    public static String buildPrompt(String task, String screen,
                                     String history, String lang) {
        String replyLang = "ar".equals(lang) ? "Arabic"
                : "en".equals(lang) ? "English" : "Sorani Kurdish";
        StringBuilder sb = new StringBuilder();
        sb.append("You are Ultron Pilot inside Cyber Yousf: you operate "
                + "the user's Android phone one step at a time through "
                + "the accessibility screen list below.\n"
                + "Reply with ONLY one JSON object, no prose, no code "
                + "fence:\n"
                + "{\"thought\":\"short reason\",\"action\":\"tap|scroll|"
                + "type|open_app|back|home|recents|notifications|wait|"
                + "ask_user|done\",\"id\":<element #id for tap/type>,"
                + "\"text\":\"<text to type, or scroll direction down/up>\","
                + "\"app\":\"<app name or package for open_app>\","
                + "\"seconds\":<wait seconds>,\"question\":\"<ask_user "
                + "question>\",\"say\":\"<done message>\"}\n"
                + "Rules:\n"
                + "- Exactly ONE step per reply. Prefer tap by #id from "
                + "the screen list; never invent ids.\n"
                + "- To open an app that is not on screen use open_app.\n"
                + "- Type only into edit fields; never type passwords, "
                + "PINs, OTP codes or card numbers; if the task needs "
                + "one, use ask_user.\n"
                + "- Before anything that sends, posts, buys, pays, "
                + "deletes or submits, still return that tap step; the "
                + "app itself asks the user Yes/No first.\n"
                + "- Never do anything the task did not ask for.\n"
                + "- If the task is finished, action=done and say what "
                + "happened in ").append(replyLang).append(".\n"
                + "- If stuck or the screen does not match the task, "
                + "scroll once or ask_user; do not repeat a failed step.\n\n");
        sb.append("TASK: ").append(task).append("\n\n");
        if (history != null && !history.isEmpty())
            sb.append("STEPS ALREADY DONE:\n").append(history).append("\n\n");
        sb.append("SCREEN (window and elements; #id label [rid] class "
                + "bounds c=center click/edit/scroll/password):\n")
          .append(screen == null ? "(no screen)" : screen);
        return sb.toString();
    }

    /** Label/rid of element #id from a snapshot text, for safety checks. */
    public static String[] snapshotLabel(String snapshot, int id) {
        if (snapshot == null || id < 0) return new String[]{"", ""};
        String prefix = "#" + id + " ";
        for (String line : snapshot.split("\n")) {
            if (!line.startsWith(prefix)) continue;
            String rest = line.substring(prefix.length());
            String rid = "";
            Matcher m = Pattern.compile("\\[([^\\]]+)\\]").matcher(rest);
            if (m.find()) rid = m.group(1);
            String label = rest;
            int cut = label.indexOf(" [");
            if (cut >= 0) label = label.substring(0, cut);
            else {
                // strip trailing class/bounds/flags heuristically
                label = label.replaceAll(
                        "\\s+\\S+\\s+\\d+,\\d+-\\d+,\\d+.*$", "");
            }
            return new String[]{label.trim(), rid};
        }
        return new String[]{"", ""};
    }


    // ---------------- 3.50 Pilot inside OpenCode + Claude chats ----

    /** True for text that must never be stored in Ultron memory. */
    public static boolean looksSecret(String s) {
        if (s == null) return false;
        String n = s.toLowerCase(Locale.ROOT);
        if (SECRET_FIELD.matcher(n).find()) return true;
        if (n.contains("پاسۆرد") || n.contains("كلمة المرور")
                || n.contains("کۆدی نهێنی")) return true;
        // card-like long digit runs and bare OTP-looking codes
        String digits = n.replaceAll("[^0-9]", "");
        if (digits.length() >= 13 && n.replaceAll("[0-9 \\-]", "")
                .length() < 12) return true;
        return n.matches(".*\\b\\d{6}\\b.*")
                && (n.contains("code") || n.contains("کۆد")
                    || n.contains("رمز"));
    }

    /** Pilot instructions appended to AGENTS.md / CLAUDE.md ONLY
     *  while Pilot mode is on (3.50). Same text for both chats. */
    public static String pilotChatPrompt() {
        return "ULTRON PILOT v3.50 (inside this chat; inspired by "
            + "OpenUltron Pilot, Apache-2.0, native implementation): "
            + "You operate the user real Android phone through the "
            + "cyber-phone MCP pilot_* tools. You are the planner; "
            + "the model selected in this chat is the brain. LOOP, "
            + "exactly like the original: 1) pilot_snapshot first, "
            + "read the element list (#id label [rid] bounds "
            + "click/edit/scroll/password). 2) ONE action per step: "
            + "pilot_tap / pilot_scroll / pilot_type / "
            + "pilot_open_app / pilot_back / pilot_home / "
            + "pilot_wait. Prefer tap by #id, never invent ids, "
            + "coordinates only when no element matches. 3) After "
            + "EVERY action pilot_snapshot again and VERIFY the "
            + "result on screen before the next step and before "
            + "claiming done; if unchanged, change strategy, never "
            + "repeat the same failed step. Max 25 steps, then stop "
            + "and ask the user to say continue. SAFETY: before "
            + "anything that sends, posts, buys, pays, deletes or "
            + "submits, the tool returns CONFIRM_REQUIRED - ask the "
            + "user in this chat Yes/No, and only if they clearly "
            + "say yes call again with confirmed=true; a No ends "
            + "that action. Never type passwords, PINs, OTP codes "
            + "or card numbers (tool refuses); never act in "
            + "banking/payment/password apps (tool refuses); ask "
            + "the user to do those parts themselves. STOP: if a "
            + "tool returns STOPPED, stop at once and tell the user; "
            + "only pilot_resume after they say continue. If a tool "
            + "returns pilot-off or accessibility-off, tell the user "
            + "in Sorani Kurdish to tap the Pilot toggle in the chat "
            + "header (and enable Accessibility if asked), then "
            + "retry. OTHER ULTRON TOOLS, same in both chats: "
            + "pilot_instant (flashlight/volume/battery/alarm/timer/"
            + "music/call/settings/open app, no model needed), "
            + "camera_capture (screen image; describe only what you "
            + "can actually see, if you cannot view images say so "
            + "honestly), memory_remember/recall/delete (never store "
            + "passwords/codes/cards), routines_list/create/run/"
            + "delete, weather, news, web_search. Reply in the user "
            + "language (Sorani Kurdish by default). When finished, "
            + "call pilot_done and report what the screen showed as "
            + "proof, not just that steps ran.";
    }

    // ---------------- self check (JVM tests) ----------------

    public static String selfCheck() {
        StringBuilder fails = new StringBuilder();
        int[] count = {0};
        java.util.function.BiConsumer<String, Boolean> t = (name, ok) -> {
            count[0]++;
            if (!ok) fails.append(name).append(";");
        };
        Step s1 = parseStep("{\"action\":\"tap\",\"id\":3,\"thought\":\"open\"}");
        t.accept("tap-id", s1.action.equals("tap") && s1.id == 3);
        Step s2 = parseStep("```json\n{\"action\":\"click\",\"id\":\"#7\",}\n```");
        t.accept("fence-repair", s2.action.equals("tap") && s2.id == 7);
        Step s3 = parseStep("Sure! {\"action\":\"type\",\"id\":2,"
                + "\"text\":\"salam \\\"x\\\"\"} hope it helps");
        t.accept("prose-type", s3.action.equals("type")
                && s3.text.equals("salam \"x\""));
        Step s4 = parseStep("{'action':'open_app','app':'Calculator'}");
        t.accept("single-quote", s4.action.equals("open_app")
                && s4.app.equals("Calculator"));
        Step s5 = parseStep("{\"action\":\"scroll\",\"direction\":\"up\"}");
        t.accept("scroll-up", s5.action.equals("scroll")
                && s5.text.equals("up"));
        Step s6 = parseStep("{\"action\":\"done\",\"say\":\"تەواو بوو\"}");
        t.accept("done-ku", s6.action.equals("done")
                && s6.say.equals("تەواو بوو"));
        Step s7 = parseStep("{\"action\":\"wait\",\"seconds\":99}");
        t.accept("wait-clamp", s7.seconds == 30);
        Step s8 = parseStep("no json here at all, sorry");
        t.accept("garbage", !s8.valid());
        Step s9 = parseStep("back");
        t.accept("bare-back", s9.action.equals("back"));
        Step s10 = parseStep("{\"type\":\"tap\",\"element_id\":5}");
        t.accept("type-as-action", s10.action.equals("tap") && s10.id == 5);
        t.accept("risky-send", riskyLabel("Send", "send_button"));
        t.accept("risky-ku", riskyLabel("بنێرە", ""));
        t.accept("risky-ar", riskyLabel("حذف", ""));
        t.accept("risky-buy", riskyLabel("Buy now", ""));
        t.accept("safe-like", !riskyLabel("Like Asha's post", ""));
        t.accept("safe-open", !riskyLabel("Calculator", "calc_icon"));
        t.accept("sensitive-bank", sensitiveApp("com.example.bank", "Bank"));
        t.accept("sensitive-ku", sensitiveApp("com.x.y", "بانکی ئاسیا"));
        t.accept("not-sensitive", !sensitiveApp("com.google.android.calculator",
                "Calculator"));
        t.accept("secret-pw", secretField("(password)", "password_field"));
        t.accept("secret-otp", secretField("OTP code", ""));
        t.accept("not-secret", !secretField("Search", "search_box"));
        String[] i1 = parseInstantExtra("flashlight on");
        t.accept("flash-on", i1 != null && i1[0].equals("flashlight")
                && i1[1].equals("on"));
        String[] i2 = parseInstantExtra("چرای مۆبایل بکوژێنەوە");
        t.accept("flash-ku-off", i2 != null && i2[1].equals("off"));
        String[] i3 = parseInstantExtra("alarm 7:30");
        t.accept("alarm", i3 != null && i3[1].equals("7:30"));
        String[] i4 = parseInstantExtra("تایمەر 5 خولەک");
        t.accept("timer-ku", i4 != null && i4[1].equals("300"));
        String[] i5 = parseInstantExtra("battery");
        t.accept("battery", i5 != null && i5[0].equals("battery"));
        String[] i6 = parseInstantExtra("دەنگ بەرز بکە");
        t.accept("volume-ku", i6 != null && i6[1].equals("up"));
        t.accept("instant-null",
                parseInstantExtra("write an essay about history") == null);
        String[] i7 = parseInstantExtra("next song");
        t.accept("music-next", i7 != null && i7[0].equals("music"));
        String[] i8 = parseInstantExtra("call +9647501234567");
        t.accept("call-num", i8 != null && i8[0].equals("call"));
        String[] i9 = parseInstantExtra("wifi settings");
        t.accept("wifi-settings", i9 != null
                && i9[0].equals("settings") && i9[1].equals("wifi"));
        t.accept("secret-memory", looksSecret("my password is abc123"));
        t.accept("secret-card", looksSecret("4111 1111 1111 1111"));
        t.accept("not-secret-memory",
                !looksSecret("I park on level 3"));
        String pp = pilotChatPrompt();
        t.accept("pilot-prompt", pp.contains("pilot_snapshot")
                && pp.contains("CONFIRM_REQUIRED")
                && pp.contains("VERIFY")
                && pp.contains("Max 25 steps"));
        String snap = "window=com.x nodes=2\n#0 Send [send_button] Button "
                + "0,0-100,50 c=50,25 click\n#1 Search [search_box] "
                + "EditText 0,60-100,110 c=50,85 edit\n";
        String[] lab = snapshotLabel(snap, 0);
        t.accept("snap-label", lab[0].equals("Send")
                && lab[1].equals("send_button") && riskyLabel(lab[0], lab[1]));
        String prompt = buildPrompt("open calculator", snap, "", "ku");
        t.accept("prompt", prompt.contains("TASK: open calculator")
                && prompt.contains("Sorani Kurdish")
                && prompt.contains("#0 Send"));
        if (fails.length() == 0) return "PASS " + count[0];
        return "FAIL " + fails + " of " + count[0];
    }
}
