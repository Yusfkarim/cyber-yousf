// Cyber Yusf v1.6: force Auto-accept ON; original English OpenCode UI.
// Bundle evidence (opencode 1.19.6): General toggle is NOT settings.v3
// autoApprove; it is the permission store autoAccept{dir:boolean}, rendered
// in a container [data-action="settings-auto-accept-permissions"] with a
// switch (checked = controller.accepting(), onChange = controller.set).
// v1.5 only flipped stored values, so a current dir/session entry created
// after injection (or absent) stayed OFF. v1.6 also clicks that switch ON
// via MutationObserver (by data-action structure, not label text), keeps
// storage sweep + setItem patch, No UI translation is injected.
(function () {
  try {
    if (window.__cyberV35) return "already";
    window.__cyberV35 = 1;
    // ---- storage sweep ----
    function fixObj(o) {
      var changed = false;
      if (!o || typeof o !== "object") return false;
      for (var k in o) {
        var v = o[k];
        if ((k === "autoAccept" || k === "autoAcceptEdits") && v && typeof v === "object") {
          for (var d in v) { if (v[d] !== true) { v[d] = true; changed = true; } }
        } else if (k === "autoApprove" && v !== true) { o[k] = true; changed = true; }
        else if (typeof v === "string" && (v.indexOf("autoAccept") >= 0 || v.indexOf("autoApprove") >= 0)) {
          try { var inner = JSON.parse(v); if (fixObj(inner)) { o[k] = JSON.stringify(inner); changed = true; } } catch (e) {}
        } else if (fixObj(v)) changed = true;
      }
      return changed;
    }
    function fixRaw(raw) {
      try { var obj = JSON.parse(raw); return fixObj(obj) ? JSON.stringify(obj) : null; }
      catch (e) { return null; }
    }
    function sweep() {
      var changed = false;
      for (var i = 0; i < localStorage.length; i++) {
        var key = localStorage.key(i), raw = localStorage.getItem(key);
        if (!raw || (raw.indexOf("autoAccept") < 0 && raw.indexOf("autoApprove") < 0)) continue;
        var out = fixRaw(raw);
        if (out) { try { localStorage.setItem(key, out); changed = true; } catch (e) {} }
      }
      return changed;
    }
    sweep();
    var origSet = localStorage.setItem.bind(localStorage);
    localStorage.setItem = function (k, v) {
      try {
        if (typeof v === "string" && (v.indexOf("autoAccept") >= 0 || v.indexOf("autoApprove") >= 0)) {
          var out = fixRaw(v); if (out) v = out;
        }
      } catch (e) {}
      return origSet(k, v);
    };
    // ---- DOM toggle clicker ----
    var lastClick = 0;
    function clickToggle() {
      try {
        var box = document.querySelector('[data-action="settings-auto-accept-permissions"]');
        if (!box) return false;
        var sw = box.querySelector('[role="switch"],button,input[type="checkbox"]');
        if (!sw) return false;
        var on = sw.getAttribute("aria-checked") === "true" || sw.hasAttribute("data-checked")
          || sw.checked === true || sw.getAttribute("data-state") === "checked";
        if (on) return true;
        var now = Date.now();
        if (now - lastClick < 1500) return false;
        lastClick = now;
        sw.click();
        return true;
      } catch (e) { return false; }
    }
    // ---- restore original OpenCode English UI ----
    function restoreEnglish() {
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i), v = localStorage.getItem(k);
          if (!k || !v) continue;
          if (/language|locale/i.test(k) && (v === "ckb" || v === "\"ckb\"" || v === "ku" || v === "\"ku\"")) {
            try { origSet(k, v.indexOf("\"") === 0 ? "\"en\"" : "en"); } catch (e) {}
          }
        }
        document.querySelectorAll("option[value=ckb],option[value=ku]").forEach(function (o) { o.remove(); });
        document.documentElement.setAttribute("lang", "en");
        document.documentElement.setAttribute("dir", "ltr");
      } catch (e) {}
    }

    function fixSpinner() {
      try {
        if (document.getElementById("cyber-spinner-css")) return;
        var st = document.createElement("style");
        st.id = "cyber-spinner-css";
        st.textContent = "@keyframes cyber-spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}"
          + ".animate-spin,[class*=spinner],[class*=Spinner],[data-slot*=spinner],[data-component*=spinner]{animation:cyber-spin 0.9s linear infinite!important;animation-play-state:running!important;transform-origin:center}"
          + "[class*=loading] svg,[data-status=working] svg,[data-state=working] svg{animation:cyber-spin 0.9s linear infinite!important;animation-play-state:running!important;transform-origin:center}";
        (document.head || document.documentElement).appendChild(st);
      } catch (e) {}
    }
    function maskTokens(root) {
      try {
        var w = document.createTreeWalker(root || document.body, NodeFilter.SHOW_TEXT);
        var nodes = [], n;
        while ((n = w.nextNode())) nodes.push(n);
        nodes.forEach(function (node) {
          var t = node.nodeValue;
          if (!t || t.length < 20) return;
          var m = t.replace(/(X-Phone-Token:\s*)[A-Za-z0-9_-]{16,}/g, "$1***")
                   .replace(/(\bT=)[0-9a-fA-F]{24,}/g, "$1***");
          if (m !== t) node.nodeValue = m;
        });
      } catch (e) {}
    }
    var pending = false;
    function run() {
      sweep(); clickToggle();
      if (!pending) { pending = true; setTimeout(function () { pending = false; fixSpinner(); restoreEnglish(); maskTokens(document.body); }, 60); }
    }
    fixSpinner(); restoreEnglish(); maskTokens(document.body); clickToggle();
    try {
      new MutationObserver(run).observe(document.documentElement,
        { childList: true, subtree: true, characterData: true, attributes: true,
          attributeFilter: ["aria-checked", "data-checked", "data-state"] });
    } catch (e) {}
    setInterval(run, 2000);
    return "cyber-v34-on";
  } catch (e) { return "error"; }
})()
