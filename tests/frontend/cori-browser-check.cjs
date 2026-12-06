// Run against the local app. Set CORI_ASSET_FIXTURES to exercise verified downloads
// through intercepted publisher URLs, or leave it unset to exercise real CORS.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const base = process.env.CORI_TEST_URL || "http://localhost:3000";
const assets = process.env.CORI_ASSET_FIXTURES;
const token = "synthetic-cori-browser-check";
const brief = {
  history_id: 42,
  daily_quote: [{ summary: "Good morning." }],
  news: ["A local library opens today."],
  sports: ["The home team won."],
  finance: ["Markets remained steady."],
};

async function main() {
  const pin = process.env.CORI_TEST_CERT_SPKI;
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
    args: pin ? ["--ignore-certificate-errors-spki-list=" + pin] : [],
  });
  try {
    const context = await browser.newContext({ ignoreHTTPSErrors: true });
    const downloads = [];
    let reportFallback;
    const fallback = new Promise((resolve) => { reportFallback = resolve; });
    await context.exposeFunction("coriDeviceFallback", reportFallback);
    await context.addInitScript(({ token }) => {
      localStorage.setItem("personal_ai_assistant_app_token", token);
      const NativeWorker = window.Worker;
      window.coriTestMessages = [];
      window.Worker = class extends NativeWorker {
        postMessage(message) {
          if (message.request === "generate") window.coriTestMessages.push(message.text);
          super.postMessage(message);
        }
      };
      const voice = { name: "Test local", lang: "en-GB", voiceURI: "cori-demo", localService: true };
      window.SpeechSynthesisUtterance = class {
        constructor(text) { this.text = text; }
      };
      Object.defineProperty(window, "speechSynthesis", {
        value: Object.assign(new EventTarget(), {
          getVoices: () => [voice],
          cancel() {},
          speak(utterance) {
            void window.coriDeviceFallback(utterance.text);
            setTimeout(() => utterance.onend?.(), 25);
          },
        }),
      });
    }, { token });

    await context.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== new URL(base).origin) {
        assert.equal(await request.headerValue("x-app-token"), null);
        assert.equal(await request.headerValue("referer"), null);
        downloads.push(url);
        if (assets) {
          const filename = path.basename(url.pathname);
          const file = filename.startsWith("en_GB-cori-medium")
            ? filename.replace("en_GB-cori-medium", "cori") : filename;
          return route.fulfill({
            status: 200,
            headers: { "Access-Control-Allow-Origin": "*" },
            body: fs.readFileSync(path.join(assets, file)),
          });
        }
        return route.continue();
      }
      if (url.pathname.startsWith("/brief/") || url.pathname.startsWith("/tts/")) {
        assert.equal(await request.headerValue("x-app-token"), token);
        if (url.pathname.startsWith("/tts/")) return route.fulfill({ status: 404 });
        if (url.pathname === "/brief/history/42") return route.fulfill({ json: { brief } });
        return route.fulfill({ json: brief });
      }
      if (["/preferences", "/status", "/notifications/status"].includes(url.pathname)) {
        return route.fulfill({ json: {} });
      }
      return route.continue();
    });

    const page = await context.newPage();
    if (process.env.CORI_BROWSER_DEBUG) {
      page.on("pageerror", console.error);
      page.on("console", (message) => console.log(message.type(), message.text()));
      page.on("requestfailed", (request) => console.error(request.failure()?.errorText, new URL(request.url()).pathname));
      page.on("response", (response) => {
        const url = new URL(response.url());
        if (url.origin !== new URL(base).origin || url.pathname.startsWith("/_cori/")) {
          console.log(response.status(), url.hostname, url.pathname);
        }
      });
    }
    await page.goto(base + "/?brief_id=42");
    await page.waitForFunction(() => navigator.serviceWorker.controller && !document.querySelector("#cori-download").disabled);
    assert.equal(await page.evaluate(() => crossOriginIsolated), false);
    assert.equal(downloads.length, 0, "no publisher requests before opt-in");

    await page.locator("#cori-download").click();
    await page.waitForFunction(() => /Cori is ready|download is incomplete/.test(document.querySelector("#cori-status").textContent),
      undefined, { timeout: 120000 });
    assert.match(await page.locator("#cori-status").textContent(), /Cori is ready/);
    assert.equal(await page.locator("#read-cori").isChecked(), true);

    // Reopen once from the deployed-style page, then disconnect with the authorized text loaded.
    await page.goto(base + "/?brief_id=42");
    await page.waitForFunction(() => document.querySelector("#cori-status").textContent.includes("Cori is ready") &&
      document.querySelector("#brief").textContent.includes("A local library opens today."));
    const downloadCount = downloads.length;
    assert.equal(downloadCount, 8);
    await context.setOffline(true);
    await page.locator("#read-play").click();
    await page.waitForFunction(() => document.querySelector("#read-status").textContent === "Finished.", undefined, { timeout: 60000 });
    assert.deepEqual(await page.evaluate(() => coriTestMessages), [
      "Daily note. Good morning.", "News. A local library opens today.",
      "Sports. The home team won.",
      "Finance. Finance context. Markets remained steady.",
    ]);
    assert.equal(downloads.length, downloadCount, "no publisher requests while narrating");

    await page.evaluate(async () => {
      const name = (await caches.keys()).find((key) => key.includes("voice-cori"));
      const cache = await caches.open(name);
      await cache.delete("/_cori/cori-medium-v1/ort.wasm.min.js");
    });
    await page.locator("#read-section").selectOption("daily_quote");
    await page.locator("#read-play").click();
    await page.waitForFunction(() => document.querySelector("#read-status").textContent === "Finished.");
    assert.equal(await fallback, "Daily note. Good morning.");
    assert.match(await page.locator("#cori-status").textContent(), /could not start/);
    await page.locator("#cori-remove").click();
    await page.waitForFunction(() => document.querySelector("#read-cori").disabled &&
      !document.querySelector("#read-cori").checked);
    console.log("Verified opt-in, one-time download, offline four-section Cori playback, local fallback and removal.");
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
