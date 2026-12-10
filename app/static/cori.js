function createLocalVoice({ assets, name, preference, createEngine }) {
  let installed = false;
  let needsRepair = false;
  let busy = false;

  function available() {
    return window.isSecureContext && window.AudioContext && window.Worker &&
      window.caches && window.crypto?.subtle && navigator.serviceWorker;
  }

  async function cachedFile(cache, name, [, size, hash]) {
    const response = await cache.match(assets.base + name);
    return response?.headers.get("Content-Length") === String(size) &&
      response.headers.get("X-Voice-SHA256") === hash;
  }

  async function verifiedBody(response, expectedSize, expectedHash) {
    if (!response.ok || !response.body) throw new Error("Voice download failed.");
    const bytes = new Uint8Array(expectedSize);
    const reader = response.body.getReader();
    let offset = 0;
    let complete = false;
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) {
          complete = true;
          break;
        }
        if (offset + value.length > expectedSize) throw new Error("Unexpected voice file size.");
        bytes.set(value, offset);
        offset += value.length;
      }
    } finally {
      if (!complete) await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
    if (offset !== expectedSize) throw new Error("Incomplete voice file.");
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    const hash = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, "0")).join("");
    if (hash !== expectedHash) throw new Error("Voice file could not be verified.");
    return bytes;
  }

  async function clearVoiceCaches(keep) {
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => key.startsWith(assets.cachePrefix) && key !== keep)
      .map((key) => caches.delete(key)));
  }

  async function install(cache, progress) {
    let received = 0;
    for (const [name, file] of Object.entries(assets.files)) {
      const [url, size, hash, type] = file;
      if (!await cachedFile(cache, name, file)) {
        const response = await fetch(url, {
          mode: "cors", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store",
          signal: AbortSignal.timeout(180000),
        });
        const bytes = await verifiedBody(response, size, hash);
        const headers = new Headers({
          "Content-Type": type, "Content-Length": String(size), "X-Voice-SHA256": hash,
        });
        if (assets.base + name === assets.workerPath) {
          headers.set("Content-Security-Policy", "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'");
        }
        await cache.put(assets.base + name, new Response(bytes, { headers }));
      }
      received += size;
      progress(received);
    }
  }

  function init({ optIn, download, remove, status, stop }) {
    const size = Math.ceil(assets.totalBytes / 1e6);
    const controller = () => navigator.serviceWorker.controller;
    function show(message) {
      optIn.disabled = busy || (!optIn.checked && (!installed || !controller() || needsRepair));
      download.disabled = busy || !controller() || (installed && !needsRepair);
      download.textContent = needsRepair ? `Repair ${name} download` : `Download ${name} (${size} MB)`;
      remove.disabled = busy;
      status.textContent = message ??
        (!controller() ? "Waiting for app setup. Built-in speech is available."
          : needsRepair ? `${name} could not start. Fallback speech is available. Repair the download to try again.`
          : installed ? `${name} is ready on this device.`
          : `Download ${name} once to play briefs on this device.`);
    }

    if (!available()) {
      status.textContent = `${name} is unsupported in this browser. Fallback speech is available.`;
      return;
    }
    optIn.checked = localStorage.getItem(preference) === "yes";

    async function refresh() {
      const cache = await caches.open(assets.cacheName);
      for (const [name, file] of Object.entries(assets.files)) {
        if (!await cachedFile(cache, name, file)) {
          installed = false;
          return;
        }
      }
      installed = true;
    }

    async function mutate(task, failureMessage) {
      if (busy) return;
      stop();
      busy = true;
      show();
      let message;
      try {
        if (navigator.locks) await navigator.locks.request(assets.cacheName, task);
        else await task();
        await refresh();
      } catch {
        await refresh().catch(() => { installed = false; });
        message = failureMessage;
      } finally {
        busy = false;
        show(message);
      }
    }

    optIn.addEventListener("change", () => {
      stop();
      localStorage.setItem(preference, optIn.checked ? "yes" : "no");
      show();
    });
    download.addEventListener("click", () => mutate(async () => {
      if (needsRepair) {
        await caches.delete(assets.cacheName);
        needsRepair = false;
      }
      const cache = await caches.open(assets.cacheName);
      await install(cache, (bytes) => show(`Verified ${(bytes / 1e6).toFixed(1)} of ${size} MB…`));
      await clearVoiceCaches(assets.cacheName);
      localStorage.setItem(preference, "yes");
      optIn.checked = true;
    }, `${name} download is incomplete. Try again or use fallback speech.`));
    remove.addEventListener("click", () => mutate(async () => {
      await clearVoiceCaches();
      localStorage.removeItem(preference);
      optIn.checked = false;
      needsRepair = false;
    }, `${name} downloads could not be removed. Try again.`));
    const update = () => {
      if (busy) return;
      void refresh().then(() => { if (!busy) show(); }, () => {
        if (!busy) show("Voice storage is unavailable. Built-in speech is available.");
      });
    };
    navigator.serviceWorker.addEventListener("controllerchange", update);
    window.addEventListener("focus", update);
    show();
    update();
    return () => { needsRepair = true; show(); };
  }

  function workerClient() {
    const worker = new Worker(assets.workerPath);
    let finish;
    let disposed = false;
    worker.onmessage = ({ data }) => finish?.(data.error ? new Error(data.error) : null, data);
    worker.onerror = () => finish?.(new Error(`${name} worker failed.`));
    worker.onmessageerror = worker.onerror;

    function send(request, text) {
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => finish(new Error(`${name} worker timed out.`)), 25000);
        finish = (error, value) => {
          finish = null;
          clearTimeout(timer);
          if (error) reject(error);
          else resolve(value);
        };
        try {
          worker.postMessage({ request, text });
        } catch (error) {
          finish(error);
        }
      });
    }

    const ready = send("init");
    return {
      async generate(text) {
        await ready;
        if (disposed) throw new Error(`${name} worker stopped.`);
        return send("generate", text);
      },
      dispose() {
        disposed = true;
        finish?.(new Error(`${name} worker stopped.`));
        worker.terminate();
      },
    };
  }

  function optedIn() {
    return localStorage.getItem(preference) === "yes";
  }

  function open() {
    if (busy || needsRepair || !installed || !available() || !navigator.serviceWorker.controller ||
        !optedIn()) return null;
    const context = new AudioContext();
    // Activate Web Audio during the Play gesture, before awaiting saved audio.
    const activated = context.resume().then(() => true, () => false);
    let engine;
    return {
      context,
      activated,
      generate(text) {
        engine ??= createEngine ? createEngine() : workerClient();
        return engine.generate(text);
      },
      dispose() {
        engine?.dispose();
        void context.close().catch(() => {});
      },
    };
  }

  // One request in flight and a maximum of three scheduled PCM buffers.
  function play(run, chunks, initialRate, status) {
    const { context } = run;
    const sources = new Set();
    let next = 0;
    let completed = 0;
    let pending = false;
    let paused = false;
    let changing = false;
    let failed = false;
    let closed = false;
    let rate = initialRate;
    let queuedRate = initialRate;
    let end = 0;
    let resolve;
    const done = new Promise((settle) => { resolve = settle; });
    const playing = () => status("speaking", `Reading with ${name} locally.`);

    function finish(remaining, cancel = false) {
      if (closed) return;
      closed = true;
      for (const source of sources) {
        source.onended = null;
        if (cancel) source.stop();
        source.disconnect();
      }
      sources.clear();
      resolve(remaining);
    }

    function settle() {
      if (!paused && !pending && !sources.size && (failed || completed === chunks.length)) {
        finish(chunks.slice(completed));
      }
    }

    async function pump() {
      if (closed || pending || failed || paused) return;
      pending = true;
      try {
        while (!closed && !paused && next < chunks.length && sources.size < 3) {
          const { pcm, rate: sampleRate } = await run.generate(chunks[next]);
          if (closed) return;
          const audio = context.createBuffer(1, pcm.length, sampleRate);
          audio.copyToChannel(pcm, 0);
          const source = context.createBufferSource();
          source.buffer = audio;
          // Preserve joins for already queued audio; apply the new rate on the next chunk.
          rate = queuedRate;
          source.playbackRate.value = rate;
          source.connect(context.destination);
          const at = Math.max(context.currentTime + 0.025, end);
          source.onended = () => {
            source.disconnect();
            sources.delete(source);
            completed++;
            settle();
            void pump();
          };
          source.start(at);
          sources.add(source);
          end = at + audio.duration / rate;
          if (next++ === 0 && !paused) playing();
        }
      } catch {
        failed = true;
      } finally {
        pending = false;
        settle();
      }
    }

    status("loading", `Preparing ${name} locally…`);
    void run.activated.then((ready) => {
      if (closed) return;
      if (ready) return pump();
      failed = true;
      settle();
    });

    return {
      done,
      cancel: () => finish(null, true),
      setRate(value) { queuedRate = value; },
      async toggle() {
        if (closed || changing || next === 0) return;
        changing = true;
        try {
          if (paused) {
            await context.resume();
            if (!closed) {
              paused = false;
              playing();
              settle();
              void pump();
            }
          } else {
            paused = true;
            await context.suspend();
            if (!closed) status("paused", `${name} paused.`);
          }
        } catch {
          finish(chunks.slice(completed), true);
        } finally {
          changing = false;
        }
      },
    };
  }

  return { name, init, optedIn, open, play };
}

const cori = createLocalVoice({
  assets: typeof CORI_ASSETS === "undefined" ? undefined : CORI_ASSETS,
  name: "Cori",
  preference: "personal_ai_assistant_read_cori",
});
