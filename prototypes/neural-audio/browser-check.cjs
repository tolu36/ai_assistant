// Run with a local Playwright Core installation and an installed desktop Chrome.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");

const origin = process.env.PROTOTYPE_URL || "http://127.0.0.1:8765";

async function main() {
  const browser = await chromium.launch({
    channel: "chrome",
    args: ["--mute-audio", "--disable-background-timer-throttling"],
  });
  try {
    const context = await browser.newContext();
    const unexpected = [];
    const failures = [];
    context.on("request", (request) => {
      if (/^https?:/.test(request.url()) && !request.url().startsWith(origin + "/")) {
        unexpected.push(request.url());
      }
    });
    const page = await context.newPage();
    await page.addInitScript(() => {
      const localVoice = { name: "Test device voice", voiceURI: "test-local", lang: "en-GB", localService: true };
      const networkVoice = { name: "Test network voice", voiceURI: "test-network", lang: "en-GB", localService: false };
      window.testDeviceUtterances = [];
      window.SpeechSynthesisUtterance = class {
        constructor(text) { this.text = text; }
      };
      Object.defineProperty(window, "speechSynthesis", {
        value: {
          addEventListener() {},
          getVoices: () => [localVoice, networkVoice],
          speak(utterance) {
            testDeviceUtterances.push(utterance.text);
            setTimeout(() => utterance.onend?.(), 5);
          },
          cancel() {}, pause() {}, resume() {},
        },
      });
    });
    page.on("pageerror", (error) => failures.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "warning") console.error(message.text().slice(0, 240));
    });
    await page.goto(origin);
    await page.waitForFunction(() => navigator.serviceWorker.controller, { timeout: 15000 });
    await page.locator("#neural-download").click();
    await page.waitForFunction(() => document.querySelector("#neural-status")?.textContent.includes("ready for offline"), null, { timeout: 60000 })
      .catch(async (error) => {
        throw new Error(await page.locator("#neural-status").innerText(), { cause: error });
      });
    assert.equal(await page.locator("#neural-opt-in").isChecked(), true);
    const storage = await page.evaluate(async () => {
      const keys = await caches.keys();
      const { quota, usage } = await navigator.storage.estimate();
      return { quota, usage, keys };
    });
    console.log(JSON.stringify({ setup: storage, chrome: browser.version() }));
    await context.setOffline(true);
    await page.reload();
    await page.waitForFunction(() => !document.querySelector("#neural-opt-in").disabled);
    assert.equal(await page.locator("#read-voice option[value=test-network]").count(), 0);
    await page.locator("#neural-opt-in").check();
    await page.locator("#read-section").selectOption("daily_quote");
    await page.evaluate(() => {
      window.probeResults = [];
      window.addEventListener("neural-prototype-result", (event) => probeResults.push(event.detail));
    });

    await page.locator("#read-play").click();
    await page.waitForFunction(() => document.querySelector("#read-status")?.textContent.includes("with Cori locally"), null, { timeout: 30000 })
      .catch(async (error) => {
        throw new Error(await page.locator("#read-status").innerText(), { cause: error });
      });
    await page.locator("#read-pause").click();
    await page.getByRole("button", { name: "Resume", exact: true }).waitFor({ timeout: 4000 });
    await page.locator("#read-pause").click();
    await page.waitForFunction(() => probeResults.length === 1, null, { timeout: 45000 });
    await page.locator("#read-play").click();
    await page.waitForFunction(() => probeResults.length === 2, null, { timeout: 45000 });
    const timing = await page.evaluate(() => probeResults);
    assert.ok(timing.every((run) => run.outcome === "Cori finished" &&
      run.played === run.chunks && run.gaps === 0 && run.maximumBuffered <= 3));
    console.log(JSON.stringify({ playback: timing }));

    await page.locator("#read-section").selectOption("all");
    await page.locator("#read-play").click();
    await page.locator("#read-stop").click();
    assert.equal(await page.locator("#read-status").innerText(), "Stopped.");
    assert.equal(await page.evaluate(() => probeResults.length), 2);

    if (process.argv.includes("--fixtures")) {
      for (const fixture of ["piper-8031.json", "piper-8668.json"]) {
        await page.locator("#neural-fixture").selectOption(fixture);
        await page.waitForFunction((size) => readSections
          .map((key) => buildBriefSpeechText(latestBriefData, key)).join("").length === size,
        Number(fixture.match(/\d+/)[0]));
        const run = await page.evaluate(async (expected) => {
          const { briefChunks } = await import("/neural/player.js");
          const text = readSections.map((key) => buildBriefSpeechText(latestBriefData, key));
          const all = briefChunks(text, splitDeviceText);
          if (all.some((chunk) => [...chunk].length > 200)) throw Error("Oversized chunk");
          if (all.join(" ").trim().replace(/\s+/g, " ") !== text.join(" ").trim().replace(/\s+/g, " ")) {
            throw Error("Missing or reordered narration");
          }
          const worker = new Worker("/neural/voice-worker.js");
          const send = (data) => new Promise((resolve, reject) => {
            worker.onmessage = (event) => event.data.error ? reject(Error(event.data.error)) : resolve(event.data);
            worker.onerror = reject;
            worker.postMessage(data);
          });
          const time = [];
          let audioSeconds = 0;
          try {
            const { initMs } = await send({ request: "init" });
            for (let index = 0; index < all.length; index++) {
              const { pcm, rate, generatedMs } = await send({ request: "generate", text: all[index] });
              const seconds = pcm.length / rate;
              if (!seconds || !pcm.every(Number.isFinite)) throw Error(`Invalid chunk ${index}`);
              time.push({ index, generatedMs, seconds });
              audioSeconds += seconds;
            }
            let generatedAt = 0;
            const endTimes = [];
            let projectedGaps = 0;
            for (const { index, generatedMs, seconds } of time) {
              const previousEnd = endTimes.at(-1) || 0;
              generatedAt = Math.max(generatedAt, endTimes[index - 3] || 0) + generatedMs / 1000;
              const start = Math.max(generatedAt + 0.025, previousEnd);
              if (index && start - previousEnd > 0.01) projectedGaps++;
              endTimes.push(start + seconds);
            }
            return { fixture: expected, chunks: time.length, audioSeconds, initMs,
              rtf: time.reduce((total, part) => total + part.generatedMs, 0) / 1000 / audioSeconds,
              projectedGaps, time };
          } finally {
            worker.terminate();
          }
        }, fixture);
        console.log(JSON.stringify({ fullOfflineSynthesis: run }));
      }
    }

    // Evict a runtime module and reload. The already downloaded brief can still use the device voice.
    await page.evaluate(async () => {
      const cache = await caches.open("neural-prototype-voice-cori-medium-v1");
      await cache.delete("/neural/cori-medium-v1/ort.wasm.min.js");
    });
    await page.reload();
    await page.waitForFunction(() => document.querySelector("#neural-status")?.textContent.includes("Cori is incomplete"));
    assert.equal(await page.locator("#neural-opt-in").isDisabled(), true);
    await page.locator("#read-section").selectOption("daily_quote");
    await page.locator("#read-play").click();
    await page.waitForFunction(() => document.querySelector("#read-status")?.textContent === "Finished.");
    assert.equal(await page.evaluate(() => testDeviceUtterances.join(" ")),
      await page.evaluate(() => buildBriefSpeechText(latestBriefData, "daily_quote")));

    // Emulate shelf expiry. Retain the reusable voice, while dropping both test briefs.
    await page.evaluate(async () => {
      const cache = await caches.open("neural-prototype-voice-cori-medium-v1");
      await cache.put("/neural/fixture-expiry", new Response("0"));
    });
    await page.reload();
    await page.waitForFunction(() => document.querySelector("#neural-status")?.textContent.startsWith("Download"));
    assert.equal(await page.locator("#neural-opt-in").isDisabled(), true);
    assert.deepEqual(await page.evaluate(async () => {
      const cache = await caches.open("neural-prototype-voice-cori-medium-v1");
      return [
        !!await cache.match("/neural/cori-medium-v1/cori.onnx"),
        !!await cache.match("/neural/cori-medium-v1/piper-8031.json"),
      ];
    }), [true, false]);
    await page.locator("#neural-remove").click();
    await page.waitForFunction(async () => !(await caches.has("neural-prototype-voice-cori-medium-v1")));
    assert.deepEqual(unexpected, []);
    assert.deepEqual(failures, []);
    console.log("Offline reload, ordered playback, pause/resume, Stop, expiry, removal, and no third-party requests passed.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
