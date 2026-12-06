/* global byId, buildBriefSpeechText, latestBriefData, readSections, readSession, readRate, splitDeviceText,
  renderBriefData, stopSpeech, setPlaybackStatus, setReadStatus, selectedReadVoice, readIsActive,
  playReadSection, updateReadAvailability, readVoices, localReadVoice */
(() => {
  const version = "cori-medium-v1";
  const cacheName = "neural-prototype-voice-" + version;
  const fixtureExpiry = "/neural/fixture-expiry";
  const base = "/neural/" + version + "/";
  const fixtureAge = 7 * 24 * 60 * 60 * 1000;
  const panel = document.createElement("section");
  panel.className = "read-aloud";
  panel.innerHTML = `
    <h3>Cori Medium · local audio prototype</h3>
    <p>Try the existing Read aloud controls with one of two fictional full briefs. Use Wi-Fi for the first download.</p>
    <div class="button-row">
      <button type="button" id="neural-download" disabled>Download voice and samples</button>
      <button type="button" id="neural-remove">Remove downloads</button>
    </div>
    <label class="compact-control">Test brief
      <select id="neural-fixture">
        <option value="piper-8031.json">8,031 characters</option>
        <option value="piper-8668.json">8,668 characters</option>
      </select>
    </label>
    <label class="compact-control"><input type="checkbox" id="neural-opt-in" disabled> Use Cori for read aloud</label>
    <p id="neural-status" class="read-status" role="status"></p>
    <pre id="neural-metrics" class="read-status" hidden></pre>`;
  byId("read-status").parentNode.after(panel);
  const status = byId("neural-status");
  const toggle = byId("neural-opt-in");
  const download = byId("neural-download");
  const remove = byId("neural-remove");
  const selector = byId("neural-fixture");
  const report = byId("neural-metrics");
  const originalRender = buildBriefSpeechText;
  const originalVoice = selectedReadVoice;
  let manifest;
  let fixture;
  let expiresAt = 0;
  let expiryTimer;
  let busy = false;
  let engine;
  let warmTimer;
  const module = import("/neural/player.js");

  selectedReadVoice = () => {
    const voice = originalVoice();
    return voice?.localService === true ? voice : localReadVoice();
  };

  function limitDeviceVoices() {
    const local = new Set(readVoices.filter((voice) => voice.localService).map((voice) => voice.voiceURI));
    const select = byId("read-voice");
    for (const option of Array.from(select.options)) {
      if (option.value && !local.has(option.value)) option.remove();
    }
    select.disabled = !local.size;
    updateReadAvailability();
  }
  window.speechSynthesis?.addEventListener("voiceschanged", limitDeviceVoices);
  limitDeviceVoices();

  buildBriefSpeechText = (data, section) => {
    if (fixture === data && Date.now() < expiresAt) {
      return section === "all" || !section ? readSections.map((key) => data[key][0].summary).join(" ")
        : data[section]?.[0]?.summary || "";
    }
    if (fixture === data) return "";
    return originalRender(data, section);
  };

  function destroyWorker() {
    clearTimeout(warmTimer);
    engine?.dispose();
    engine = null;
  }

  function workerClient() {
    if (engine) return engine;
    const worker = new Worker("/neural/voice-worker.js");
    let pending;
    const settle = (error, value) => {
      if (!pending) return;
      const { resolve, reject, timer } = pending;
      pending = null;
      clearTimeout(timer);
      if (error) reject(error);
      else resolve(value);
    };
    worker.onmessage = ({ data }) => settle(data.error ? new Error(data.error) : null, data);
    worker.onerror = () => settle(new Error("Local voice worker failed."));
    const send = (request, text) => new Promise((resolve, reject) => {
      const timer = setTimeout(() => settle(new Error("Local model timed out.")), 25000);
      pending = { resolve, reject, timer };
      worker.postMessage({ request, text });
    });
    const ready = send("init");
    engine = {
      ready,
      generate: async (text) => { await ready; return send("generate", text); },
      dispose() {
        settle(new Error("Local playback stopped."));
        worker.terminate();
      },
    };
    return engine;
  }

  function publish(metrics, cold, initMs, outcome) {
    const result = { outcome, cold, initMs: Math.round(initMs), ...metrics };
    report.hidden = false;
    report.textContent = [
      outcome,
      `Played ${metrics.played}/${metrics.chunks} chunks`,
      `First speech ${metrics.firstSpeechMs === null ? "—" : (metrics.firstSpeechMs / 1000).toFixed(2) + " s"}`,
      `Synthesis RTF ${metrics.rtf?.toFixed(3) ?? "—"}`,
      `Playback gaps ${metrics.gaps} (${Math.round(metrics.gapMs)} ms)`,
    ].join("\n");
    window.dispatchEvent(new CustomEvent("neural-prototype-result", { detail: result }));
  }

  async function play() {
    if (readSession) return;
    if (!fixture || latestBriefData !== fixture || Date.now() >= expiresAt) {
      setReadStatus("Load a current test brief before playing Cori.", "error");
      return;
    }
    const selected = byId("read-section").value;
    const parts = (selected === "all" ? readSections : [selected]).map((section) =>
      buildBriefSpeechText(fixture, section)).filter(Boolean);
    const { briefChunks, startPlayback } = await module;
    if (readSession || latestBriefData !== fixture || Date.now() >= expiresAt || !parts.length) return;
    const chunks = briefChunks(parts, splitDeviceText);
    const run = { controller: new AbortController(), voice: selectedReadVoice(), media: null };
    readSession = run;
    const fallback = async (error, remaining, metrics) => {
      destroyWorker();
      if (!readIsActive(run)) return;
      publish(metrics, cold, initMs, "Cori interrupted");
      if (!run.voice) {
        stopSpeech(false);
        setReadStatus(`${error.message} An offline device voice is unavailable.`, "error");
        return;
      }
      run.media = null;
      setReadStatus("Cori interrupted. Continuing with the device voice.");
      try {
        const played = await playReadSection(run, selected, remaining.join(" "), null, null);
        if (!readIsActive(run)) return;
        stopSpeech(false);
        setReadStatus(played ? "Finished with the device voice." : "Device speech is unavailable.", played ? "" : "error");
      } catch {
        if (readIsActive(run)) {
          stopSpeech(false);
          setReadStatus("Both Cori and the device voice were interrupted.", "error");
        }
      }
    };
    const cold = !engine;
    let initMs = 0;
    clearTimeout(warmTimer);
    report.hidden = true;
    try {
      const context = new AudioContext();
      // resume() inside startPlayback runs before its first await.
      const player = startPlayback({
        chunks, context, rate: readRate(),
        async generate(text) {
          const worker = workerClient();
          const ready = await worker.ready;
          if (cold) initMs = ready.initMs;
          return worker.generate(text);
        },
        onStatus: setPlaybackStatus,
        onSuccess(metrics) {
          if (!readIsActive(run)) return;
          run.media = null;
          stopSpeech(false);
          setReadStatus("Finished with Cori.");
          publish(metrics, cold, initMs, "Cori finished");
          warmTimer = setTimeout(destroyWorker, 75000);
        },
        onFailure: fallback,
      });
      run.media = { ...player, cancel() { player.cancel(); destroyWorker(); } };
    } catch (error) {
      void fallback(error, chunks, {
        chunks: chunks.length, played: 0, firstSpeechMs: null, rtf: null, gaps: 0, gapMs: 0,
      });
    }
  }

  byId("read-play").addEventListener("click", (event) => {
    if (!toggle.checked) return;
    event.stopImmediatePropagation();
    void play();
  }, true);

  function clearFixture() {
    clearTimeout(expiryTimer);
    const current = latestBriefData === fixture;
    fixture = null;
    expiresAt = 0;
    toggle.checked = false;
    toggle.disabled = true;
    if (current) renderBriefData({});
  }

  async function loadFixture() {
    const cache = await caches.open(cacheName);
    const metadata = await cache.match(fixtureExpiry);
    const files = Object.keys(manifest?.files || {});
    const expires = metadata ? Number(await metadata.text()) : 0;
    if (expires <= Date.now()) {
      await Promise.all(files.filter((file) => file.startsWith("piper-")).map((file) => cache.delete(base + file)));
      await cache.delete(fixtureExpiry);
    }
    const savedFixture = expires > Date.now() ? await cache.match(base + selector.value) : null;
    if (!savedFixture) {
      clearFixture();
      return false;
    }
    const ready = (await Promise.all(files.map((file) => cache.match(base + file)))).every(Boolean);
    const data = await savedFixture.json();
    fixture = Object.fromEntries(readSections.map((part) => [part, [{ summary: data[part] }]]));
    expiresAt = expires;
    clearTimeout(expiryTimer);
    expiryTimer = setTimeout(() => void loadFixture().then(refreshStatus), expires - Date.now());
    renderBriefData(fixture);
    updateReadAvailability();
    toggle.disabled = !ready;
    if (!ready) toggle.checked = false;
    return ready;
  }

  function refreshStatus(ready) {
    const mb = (Object.values(manifest.files).reduce((total, entry) => total + entry.bytes, 0) / 1e6).toFixed(1);
    status.textContent = ready ? "Voice and fictional briefs are ready for offline testing."
      : fixture ? "Cori is incomplete. The device voice can still read this test brief. Download again to repair Cori."
        : `Download ${mb} MB to test with Cori. Test briefs are kept for seven days.`;
    download.disabled = busy || ready;
  }

  download.onclick = async () => {
    if (busy) return;
    busy = true;
    download.disabled = remove.disabled = true;
    try {
      if (!navigator.serviceWorker.controller) throw new Error("Reload the prototype before downloading.");
      const cache = await caches.open(cacheName);
      let bytes = 0;
      for (const [name, info] of Object.entries(manifest.files)) {
        const url = base + name;
        if (!(await cache.match(url))) {
          const response = await fetch(url + "?install=1", { cache: "no-store" });
          if (!response.ok) throw new Error("Could not download " + name);
          const buffer = await response.clone().arrayBuffer();
          const sum = await crypto.subtle.digest("SHA-256", buffer);
          const hex = Array.from(new Uint8Array(sum), (byte) => byte.toString(16).padStart(2, "0")).join("");
          if (buffer.byteLength !== info.bytes || hex !== info.sha256) throw new Error("Voice file verification failed.");
          await cache.put(url, response);
        }
        bytes += info.bytes;
        status.textContent = `Verified ${(bytes / 1e6).toFixed(1)} MB…`;
      }
      await cache.put(fixtureExpiry, new Response(String(Date.now() + fixtureAge)));
      if (!await loadFixture()) throw new Error("The browser could not retain the downloads.");
      refreshStatus(true);
      toggle.checked = true;
    } catch (error) {
      await loadFixture().catch(clearFixture);
      status.textContent = error.message + " Try downloading again.";
      download.disabled = false;
    } finally {
      busy = remove.disabled = false;
    }
  };

  remove.onclick = async () => {
    if (busy) return;
    destroyWorker();
    clearFixture();
    await caches.delete(cacheName);
    if (manifest) refreshStatus(false);
  };
  selector.onchange = () => {
    stopSpeech(false);
    void loadFixture().then(refreshStatus).catch(showError);
  };
  toggle.onchange = () => stopSpeech(false);
  window.addEventListener("pagehide", destroyWorker);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && expiresAt && Date.now() >= expiresAt) {
      void loadFixture().then(refreshStatus).catch(showError);
    }
  });

  function showError(error) {
    status.textContent = error.message;
  }

  Promise.all([
    module,
    navigator.serviceWorker?.ready,
    fetch("/neural/manifest.json").then((response) => {
      if (!response.ok) throw new Error("The voice files have not been prepared on the developer computer.");
      return response.json();
    }),
  ]).then(async ([, registration, index]) => {
    if (!registration || index.version !== version) throw new Error("The prototype requires a secure, supported browser.");
    manifest = index;
    // The ordinary app boot may still be rendering its empty server response.
    // Render the chosen offline fixture after local app boot has completed.
    const boot = () => loadFixture().then(refreshStatus).catch(showError);
    if (document.readyState === "complete") await boot();
    else window.addEventListener("load", boot, { once: true });
  }).catch(showError);
})();
