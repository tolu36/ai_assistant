importScripts("/static/cori-assets.js?v=1", "/static/anna-assets.js?v=1");

const SHELL_PREFIX = "personal-ai-assistant-shell-";
const CACHE_NAME = SHELL_PREFIX + "v16";
const CORI_SHELL_ASSETS = ["/static/cori-assets.js?v=1", CORI_ASSETS.workerPath];

const SHELL_ASSETS = [
  "/",
  "/manifest.webmanifest",
  "/static/app.js?v=audio-20261210-1",
  "/static/cori.js?v=2",
  "/static/anna-assets.js?v=1",
  "/static/anna.js?v=1",
  "/static/anna-config.json?v=1",
  ...CORI_SHELL_ASSETS,
  "/static/styles.css",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/icon.svg",
];

const API_PREFIXES = [
  "/brief",
  "/llm",
  "/preferences",
  "/schedule",
  "/status",
  "/tts",
  "/notifications",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key.startsWith(SHELL_PREFIX) && key !== CACHE_NAME).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }

  const voice = url.pathname.startsWith("/_anna/") ? ANNA_ASSETS :
    url.pathname.startsWith("/_cori/") ? CORI_ASSETS : null;
  if (voice) {
    const name = url.pathname.slice(voice.base.length);
    const valid = url.pathname.startsWith(voice.base) && !url.search &&
      Object.hasOwn(voice.files, name);
    event.respondWith((async () => {
      if (valid) {
        const cache = await caches.open(voice.cacheName);
        const response = await cache.match(request);
        if (response) return response;
      }
      return new Response(null, { status: 404 });
    })());
    return;
  }

  if (API_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put("/", copy));
          return response;
        })
        .catch(() => caches.match("/")),
    );
    return;
  }

  const path = url.pathname + url.search;
  if (CORI_SHELL_ASSETS.includes(path)) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const cached = await cache.match(request);
      if (cached) return cached;
      const response = await fetch(request);
      if (response.ok) await cache.put(request, response.clone());
      return response;
    })());
    return;
  }

  if (url.pathname.startsWith("/static") || SHELL_ASSETS.includes(path)) {
    event.respondWith(
      caches.match(request).then((cached) => {
        return fetch(request)
          .then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached);
      }),
    );
  }
});

self.addEventListener("push", (event) => {
  let payload = {};
  if (event.data) {
    try {
      payload = event.data.json();
    } catch {
      payload = { body: event.data.text() };
    }
  }

  const title = payload.title || "Personal AI Assistant";
  const options = {
    body: payload.body || "New update available.",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/icon-192.png",
    tag: payload.tag || "personal-ai-assistant",
    data: {
      url: payload.url || "/",
    },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = new URL(event.notification.data?.url || "/", self.location.origin).href;

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clientList) => {
        for (const client of clientList) {
          const clientUrl = new URL(client.url);
          if (clientUrl.origin === self.location.origin) {
            if ("navigate" in client) {
              client.navigate(targetUrl);
            }
            return client.focus();
          }
        }
        return self.clients.openWindow(targetUrl);
      }),
  );
});
