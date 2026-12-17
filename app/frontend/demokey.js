// The stage demo phone's own API key. It has its own usage plan and daily quota (infra/template.yaml DemoApiKey), so the
// demo keeps working even if someone uses up the public key's quota. Open the app once with #demokey=<key>: the key
// is kept only in this browser (localStorage) and the address bar is cleaned at once. #demokey=clear removes it.
// The key never goes into git, the page files or a shared link (REDEPLOY.md, "Turn on the abuse limits").
(function () {
  "use strict";
  const STORE = "jamubat.demoKey";
  const PATTERN = /^[A-Za-z0-9]{20,128}$/;   // API Gateway keys: 20-128 characters (generated ones are 40 letters/digits)

  // hash: location.hash. Returns "saved", "cleared", "invalid", or null when the hash is not a demo key.
  function take(hash, storage) {
    const m = /^#demokey=([^&#]*)$/.exec(String(hash || ""));
    if (!m) return null;
    let value = "";
    try { value = decodeURIComponent(m[1]).trim(); } catch (e) { return "invalid"; }
    if (!value || value === "clear") { storage.removeItem(STORE); return "cleared"; }
    if (!PATTERN.test(value)) return "invalid";
    storage.setItem(STORE, value);
    return "saved";
  }

  // The key to send: the demo key on this phone, else the public one from config.js.
  function key(fallback, storage) {
    try {
      const value = storage.getItem(STORE);
      return value && PATTERN.test(value) ? value : fallback;
    } catch (e) {
      return fallback;
    }
  }

  window.JamDemoKey = { STORE, take, key };
})();
