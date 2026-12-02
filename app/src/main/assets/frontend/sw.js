/* eLu JaRViS service worker: caches the app shell so the UI opens instantly / offline.
   API calls always go to the network (live data), never served stale. */
const CACHE = "elu-jarvis-v1";
const SHELL = ["/", "/index.html", "/css/style.css", "/js/ui.js", "/js/api.js", "/js/voice.js", "/js/charts.js",
  "/js/views-core.js", "/js/views-tools.js", "/js/views-more.js", "/js/app.js", "/manifest.json",
  "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // network-first for the shell (so updates show up), cache fallback when the server is not running
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return r;
  }).catch(() => caches.match(e.request).then(m => m || caches.match("/index.html"))));
});
