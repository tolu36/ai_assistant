const SHELL = "neural-prototype-shell-v1";
const VOICE = "neural-prototype-voice-cori-medium-v1";
const SHELL_URLS = [
  "/", "/manifest.webmanifest", "/static/app.js?v=audio-20261203-2", "/static/styles.css",
  "/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/icons/icon.svg",
  "/neural/demo.js", "/neural/player.js", "/neural/voice-worker.js", "/neural/manifest.json",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(SHELL_URLS)));
  self.skipWaiting();
});
self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || request.method !== "GET") return;
  if (request.mode === "navigate" && url.pathname === "/") {
    event.respondWith(fetch(request).catch(() => caches.open(SHELL).then((cache) => cache.match("/"))));
  } else if (SHELL_URLS.includes(url.pathname + url.search)) {
    event.respondWith(caches.open(SHELL).then(async (cache) => {
      return (await cache.match(request)) || fetch(request);
    }));
  } else if (url.pathname.startsWith("/neural/cori-medium-v1/") && url.search !== "?install=1") {
    event.respondWith(caches.open(VOICE).then(async (cache) => {
      return (await cache.match(request)) || new Response(null, { status: 404 });
    }));
  }
});
