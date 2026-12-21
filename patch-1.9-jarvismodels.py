import pathlib, shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def bak(p):
    b=p.with_name(p.name+'.bak-1.9-prejarvismodels')
    if not b.exists(): shutil.copy2(p,b)
# Adapter dynamic models
p=root/'app/assets/jarvis-adapter.py'; bak(p); s=p.read_text()
s=s.replace('MODELS = ["gpt-6.1-sol", "gpt-6-astra"]',
'''MODELS = ["gpt-6.1-sol", "gpt-6-astra"]
_models_cache = {"at": 0, "models": list(MODELS)}
_models_lock = threading.Lock()

def fetch_models(key=None, force=False):
    """All available/new Jarvis models from upstream /models (cached 5 min).
    Falls back to last known list on any error. Key never logged."""
    now = time.time()
    with _models_lock:
        if not force and now - _models_cache["at"] < 300:
            return list(_models_cache["models"])
    models = None
    try:
        headers = {"User-Agent": UA, "Accept": "application/json"}
        k = read_key(key)
        if k:
            headers["Authorization"] = "Bearer " + k
        req = urllib.request.Request(UPSTREAM + "/models", headers=headers)
        with OPENER.open(req, timeout=15) as r:
            obj = json.loads(r.read().decode("utf-8", "replace"))
        data = obj.get("data") if isinstance(obj, dict) else obj
        ids = []
        for m in data or []:
            mid = m.get("id") if isinstance(m, dict) else str(m)
            if mid and mid not in ids:
                ids.append(mid)
        if ids:
            models = ids
    except Exception as e:
        sys.stderr.write("jarvis-adapter models fetch failed: %s\\n" % e)
    with _models_lock:
        if models:
            _models_cache["models"] = models
            _models_cache["at"] = now
        return list(_models_cache["models"])''')
s=s.replace('''        if path in ("/v1/models", "/models"):
            self.send_json(200, {
                "object": "list",
                "data": [{"id": m, "object": "model", "created": 0,
                          "owned_by": "jarvis"} for m in MODELS],
            })''',
'''        if path in ("/v1/models", "/models"):
            force = "refresh=1" in self.path
            models = fetch_models(self.incoming_key(), force=force)
            self.send_json(200, {
                "object": "list",
                "data": [{"id": m, "object": "model", "created": 0,
                          "owned_by": "jarvis"} for m in models],
            })''')
s=s.replace('"key_set": bool(read_key(self.incoming_key()))})',
            '"key_set": bool(read_key(self.incoming_key())), "models": fetch_models(self.incoming_key())})')
assert 'fetch_models' in s and 'refresh=1' in s
p.write_text(s)

# MainActivity dynamic provider models
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java'; bak(p); s=p.read_text()
s=s.replace('=== Jarvis (gpt-6.1-sol / gpt-6-astra) ===',
            '=== Jarvis (\\u0647\\u06d5\\u0645\\u0648\\u0648 \\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06d5 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0633\\u062a\\u06d5\\u06a9\\u0627\\u0646) ===')
# refresh button after save button block: insert before netidLabel
s=s.replace('        TextView netidLabel = new TextView(this);',
'''        accessButton(accessCol, "\\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06d5\\u06a9\\u0627\\u0646\\u06cc Jarvis \\u0646\\u0648\\u06ce \\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5", v -> {
            new Thread(() -> {
                try {
                    ensureConfig();
                    startJarvisAdapter();
                    accessLog("Jarvis: \\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06d5\\u06a9\\u0627\\u0646 \\u0646\\u0648\\u06ce \\u06a9\\u0631\\u0627\\u0646\\u06d5\\u0648\\u06d5. Restart \\u062f\\u0627\\u0628\\u06af\\u0631\\u06d5 \\u0628\\u06c6 \\u0628\\u06cc\\u0646\\u06cc\\u0646\\u06cc\\u0627\\u0646 \\u0644\\u06d5 OpenCode.");
                } catch (Exception e) { accessLog("Jarvis refresh failed: " + e); }
            }).start();
        });
        TextView netidLabel = new TextView(this);''',1)
# helper methods before ensureJarvisProvider comment
helper=r'''
    private String readJarvisKey() {
        try { return readText(jarvisKeyFile()).trim(); } catch (Exception e) { return ""; }
    }

    // Fetch ALL available/new Jarvis models from jarvisai.to/v1/models.
    // Returns empty on failure (caller keeps previous list). Key never logged.
    private java.util.List<String> fetchJarvisModels() {
        java.util.List<String> out = new java.util.ArrayList<>();
        java.net.HttpURLConnection c = null;
        try {
            c = (java.net.HttpURLConnection) new java.net.URL(
                    "https://jarvisai.to/v1/models").openConnection();
            c.setConnectTimeout(8000);
            c.setReadTimeout(12000);
            c.setRequestProperty("User-Agent",
                    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
                    + "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36");
            c.setRequestProperty("Accept", "application/json");
            String k = readJarvisKey();
            if (!k.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + k);
            if (c.getResponseCode() != 200) {
                log("Jarvis models fetch HTTP " + c.getResponseCode() + " (keeping previous list).");
                return out;
            }
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) { copy(in, bos); }
            org.json.JSONObject obj = new org.json.JSONObject(
                    bos.toString("UTF-8"));
            org.json.JSONArray data = obj.optJSONArray("data");
            if (data != null) {
                for (int i = 0; i < data.length(); i++) {
                    org.json.JSONObject m = data.optJSONObject(i);
                    String id = m == null ? data.optString(i, "") : m.optString("id", "");
                    if (!id.isEmpty() && !out.contains(id)) out.add(id);
                }
            }
            if (!out.isEmpty()) log("Jarvis models fetched: " + out.size() + " " + out);
        } catch (Exception e) {
            log("Jarvis models fetch failed (keeping previous list): " + e);
        } finally {
            if (c != null) c.disconnect();
        }
        return out;
    }

'''
s=s.replace('    // Jarvis only supports Responses API;', helper+'    // Jarvis only supports Responses API;',1)
old='''            org.json.JSONObject models = jarvis.optJSONObject("models");
            if (models == null) models = new org.json.JSONObject();
            if (!models.has("gpt-6.1-sol")) {
                models.put("gpt-6.1-sol", new org.json.JSONObject()
                        .put("name", "GPT-6.1 Sol (Jarvis)"));
            }
            if (!models.has("gpt-6-astra")) {
                models.put("gpt-6-astra", new org.json.JSONObject()
                        .put("name", "GPT-6 Astra (Jarvis)"));
            }
            jarvis.put("models", models);'''
new='''            org.json.JSONObject models = jarvis.optJSONObject("models");
            if (models == null) models = new org.json.JSONObject();
            // v1.9: dynamic list - every available/new model upstream.
            java.util.List<String> fetched = fetchJarvisModels();
            if (!fetched.isEmpty()) {
                org.json.JSONObject fresh = new org.json.JSONObject();
                for (String id : fetched) {
                    org.json.JSONObject prev = models.optJSONObject(id);
                    fresh.put(id, prev != null ? prev : new org.json.JSONObject()
                            .put("name", id + " (Jarvis)")
                            .put("tool_call", true));
                }
                models = fresh;
            } else {
                if (!models.has("gpt-6.1-sol")) {
                    models.put("gpt-6.1-sol", new org.json.JSONObject()
                            .put("name", "GPT-6.1 Sol (Jarvis)"));
                }
                if (!models.has("gpt-6-astra")) {
                    models.put("gpt-6-astra", new org.json.JSONObject()
                            .put("name", "GPT-6 Astra (Jarvis)"));
                }
            }
            jarvis.put("models", models);'''
assert old in s
s=s.replace(old,new)
assert 'fetchJarvisModels' in s
p.write_text(s)

# version bump
p=root/'app/AndroidManifest.xml'; bak(p); s=p.read_text()
s=s.replace('android:versionCode="9"','android:versionCode="10"').replace('android:versionName="1.8"','android:versionName="1.9"')
p.write_text(s)
p=root/'build.sh'; bak(p); s=p.read_text(); s=s.replace('cyber-yusf-1.8.apk','cyber-yusf-1.9.apk'); p.write_text(s)
p=root/'README.md'; bak(p); s=p.read_text()
s += "\n\n## v1.9 Jarvis dynamic models\n- On startup, Restart, key save and Access refresh button, app fetches https://jarvisai.to/v1/models (browser UA, key from private file, never logged) and rewrites Jarvis provider model list with every available/new model. Adapter /v1/models also proxies upstream list (5-min cache, ?refresh=1 forces). Fetch failure keeps previous list / defaults.\n"
p.write_text(s)
print('patched 1.9')
