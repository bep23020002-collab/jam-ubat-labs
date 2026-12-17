// Lets Jam Ubat open without internet: the saved clock (kept in this phone's browser) and the page files.
// Network first, so a new version always loads when online; the cached copy is used only when offline.
// Calls to the AI service (another address) are never touched or cached.
const CACHE = "jamubat-v33";
const PAGE = ["./", "index.html", "app.js", "i18n.js", "ics.js", "speech.js", "now.js", "taken.js", "device.js", "tour.js", "demokey.js", "config.js",
              "manifest.json", "icon-192.png", "icon-512.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(PAGE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
          return response;
        }
        return caches.match(request).then((hit) => hit || response);   // server error: the saved copy if there is one
      })
      .catch(() => caches.match(request).then((hit) => hit || caches.match("index.html"))));
});
