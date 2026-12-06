const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { createContext, runInContext } = require("node:vm");
const source = readFileSync(new URL("../../app/static/app.js", `file://${__filename}`), "utf8")
  .replace(/\ninit\(\);\s*$/, "");

const british = { name: "Synthetic UK", lang: "en-GB", voiceURI: "uk", localService: true };
const network = { name: "Synthetic online", lang: "en-US", voiceURI: "online", localService: false };
const brief = { history_id: 42, news: ["A synthetic story."], sports: ["A synthetic match."] };
const manifest = { provider: "mistral", tracks: { news: { chunks: [{ index: 1 }, { index: 2 }] } } };
const json = (body) => Response.json(body);
const mp3 = () => new Response("synthetic bytes", { headers: { "Content-Type": "audio/mpeg" } });

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

async function until(predicate) {
  for (let index = 0; index < 25; index += 1) {
    if (predicate()) return;
    await new Promise(setImmediate);
  }
  assert.fail("Expected playback transition did not happen.");
}

function makeApp(t, { voices = [network, british], speakSupported = true, fetchResponse, search = "", cori } = {}) {
  const requests = [];
  const audios = [];
  const utterances = [];
  const revoked = [];
  const elements = new Map();
  const storage = new Map([["personal_ai_assistant_app_token", "synthetic-token"]]);
  const speechEvents = new EventTarget();
  let cancelCount = 0;
  let prompts = 0;

  const makeElement = (value = "") => ({
    value, textContent: "", disabled: false, children: [], events: {},
    appendChild(child) { this.children.push(child); },
    set innerHTML(value) {
      assert.equal(value, "");
      this.children = [];
    },
    replaceChildren() { this.children = []; },
    addEventListener(name, callback) { this.events[name] = callback; },
  });
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, makeElement({
      "read-section": "all", "read-rate": "1",
    }[id]));
    return elements.get(id);
  };
  class StubAudio {
    constructor() { audios.push(this); }
    play() {
      this.paused = false;
      this.onplaying?.();
      return this.playResult ?? Promise.resolve();
    }
    pause() { this.paused = true; }
    removeAttribute() { this.src = ""; }
    load() {}
  }
  class StubUtterance {
    constructor(text) { this.text = text; }
  }
  const window = {
    Audio: StubAudio, URL, fetch: true, addEventListener() {},
    location: { search },
    history: { replaceState() {} },
    scrollTo() {},
    alert(message) { assert.fail(message); },
    prompt() { prompts += 1; return null; },
  };
  if (speakSupported) {
    window.SpeechSynthesisUtterance = StubUtterance;
    window.speechSynthesis = {
      getVoices: () => voices,
      addEventListener: speechEvents.addEventListener.bind(speechEvents),
      speak(utterance) { utterances.push(utterance); },
      cancel() { cancelCount += 1; },
    };
  }
  let nextBlob = 0;
  const context = createContext({
    window, cori,
    document: { getElementById: element, createElement: () => makeElement() },
    localStorage: {
      getItem: (key) => storage.get(key),
      setItem: (key, value) => storage.set(key, value),
      removeItem: (key) => storage.delete(key),
    },
    fetch: (url, options) => {
      requests.push({ url, ...options });
      return fetchResponse?.(url, options) ?? Promise.resolve(new Response(null, { status: 404 }));
    },
    Audio: StubAudio,
    URL: {
      createObjectURL: () => `blob:synthetic-${++nextBlob}`,
      revokeObjectURL: (url) => revoked.push(url),
    },
    AbortController, URLSearchParams, setTimeout, clearTimeout,
  });
  runInContext(source, context);
  const evaluate = (code) => runInContext(code, context);
  evaluate("initReadAloud()");
  t.after(() => evaluate("stopSpeech(false); readCache?.controller.abort()"));
  return {
    element, requests, audios, utterances, revoked, evaluate,
    cancelCount: () => cancelCount,
    prompts: () => prompts,
    voicesChanged: () => speechEvents.dispatchEvent(new Event("voiceschanged")),
    open(data = brief) {
      context.testBrief = data;
      evaluate("renderBriefData(testBrief)");
    },
    click(id) { return element(id).events.click(); },
    change(id, value) {
      const control = element(id);
      control.value = value;
      control.events.change({ target: control });
    },
  };
}

test("legacy cached chunks play first, followed by local speech for an uncached section", async (t) => {
  const app = makeApp(t, { fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : mp3() });
  app.open();
  const finished = app.click("read-play");
  await app.click("read-play"); // A second click while loading is ignored.
  await until(() => app.audios.length === 1);
  assert.equal(app.utterances.length, 0);
  assert.equal(app.requests[1].headers["X-App-Token"], "synthetic-token");

  app.click("read-pause");
  assert.equal(app.audios[0].paused, true);
  assert.equal(app.element("read-pause").textContent, "Resume");
  app.element("read-rate").value = "1.25";
  app.element("read-rate").events.input();
  assert.equal(app.audios[0].playbackRate, 1.25);
  app.click("read-pause");
  assert.equal(app.audios[0].paused, false);
  app.audios[0].onended();
  await until(() => app.audios.length === 2);
  app.audios[1].onended();
  await until(() => app.utterances.length === 1);
  assert.equal(app.utterances[0].voice, british);
  assert.match(app.utterances[0].text, /synthetic match/);
  assert.equal(app.utterances[0].rate, 1.25);
  app.utterances[0].onend();
  await finished;

  assert.deepEqual(app.requests.map(({ url }) => url), [
    "/tts/brief/42", "/tts/brief/42/news/1", "/tts/brief/42/news/2",
  ]);
  assert.match(app.element("read-availability").textContent, /1 of 4 sections/);
  assert.equal(app.element("read-status").textContent, "Finished.");
  assert.equal(app.revoked.length, 2);
});

test("cache failure uses the selected British voice and keeps long text in ordered chunks", async (t) => {
  const app = makeApp(t, { fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : new Response(null, { status: 503 }) });
  const body = "Alpha beta gamma delta. ".repeat(45) + "Final synthetic sentence.";
  app.open({ ...brief, news: [body] });
  app.change("read-section", "news");
  app.change("read-voice", "uk");
  const finished = app.click("read-play");

  await until(() => app.utterances.length === 1);
  const active = app.utterances[0];
  const staleEnd = active.onend;
  active.onboundary({ name: "word", charIndex: 6 });
  app.click("read-pause");
  staleEnd();
  assert.equal(app.utterances.length, 1);
  assert.equal(app.cancelCount(), 1);
  app.click("read-pause");
  assert.equal(app.utterances[1].text, active.text.slice(6));

  const expected = app.evaluate('splitDeviceText(buildBriefSpeechText(latestBriefData, "news"))');
  for (let index = 0; index < expected.length; index += 1) {
    await until(() => app.utterances.length === index + 2);
    assert.equal(app.utterances[index + 1].lang, "en-GB");
    if (index > 0) assert.equal(app.utterances[index + 1].text, expected[index]);
    assert.ok(app.utterances[index + 1].text.length <= 200);
    app.utterances[index + 1].onend();
  }
  await finished;
  assert.match(app.utterances.at(-1).text, /Final synthetic sentence/);
  assert.equal(app.audios.length, 0);
  assert.deepEqual(app.requests.map(({ url }) => url), ["/tts/brief/42", "/tts/brief/42/news/1"]);
});

test("late cache and authentication responses after Stop cannot play or prompt", async (t) => {
  const late = deferred();
  const app = makeApp(t, { fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : late.promise });
  app.open();
  const finished = app.click("read-play");
  await until(() => app.requests.length === 2);
  app.click("read-stop");
  assert.equal(app.requests[1].signal.aborted, true);
  late.resolve(new Response(null, { status: 401 }));
  await finished;

  assert.equal(app.audios.length, 0);
  assert.equal(app.utterances.length, 0);
  assert.equal(app.prompts(), 0);
  assert.equal(app.element("read-status").textContent, "Stopped.");
});

test("changing briefs and sections ignores stale device completion and errors", async (t) => {
  const app = makeApp(t);
  app.open({ news: ["Old text. ".repeat(60)] });
  const old = app.click("read-play");
  const oldEnd = app.utterances[0].onend;
  const oldError = app.utterances[0].onerror;
  app.open({ news: ["New brief."], sports: ["New result."] });
  app.change("read-section", "sports");
  const current = app.click("read-play");
  oldEnd();
  oldError();
  await old;
  assert.equal(app.utterances.length, 2);
  assert.match(app.utterances[1].text, /New result/);
  app.utterances[1].onend();
  await current;
  assert.equal(app.element("read-status").textContent, "Finished.");
});

test("network voices require selection and unsupported device speech leaves readable text", async (t) => {
  const voices = [network];
  const app = makeApp(t, { voices });
  app.open({ news: ["Synthetic readable text."] });
  assert.match(app.element("read-voice").children[1].textContent, /Network/);
  await app.click("read-play");
  assert.equal(app.utterances.length, 0);
  assert.match(app.element("read-status").textContent, /Read the brief text below/);

  voices.push(british);
  app.voicesChanged();
  assert.match(app.element("read-voice").children[2].textContent, /en-GB.*Local/);
  app.change("read-voice", "online");
  const selected = app.click("read-play");
  assert.equal(app.utterances[0].voice, network);
  assert.match(app.element("read-status").textContent, /network voice/);
  app.utterances[0].onerror();
  await selected;
  assert.match(app.element("read-status").textContent, /Read the brief text below/);

  const unsupported = makeApp(t, { speakSupported: false });
  unsupported.open({ news: ["Text can still be read."] });
  await unsupported.click("read-play");
  assert.match(unsupported.element("read-availability").textContent, /unsupported/);
  assert.match(unsupported.element("read-status").textContent, /Read the brief text below/);
});

test("chunking respects the limit for an unbroken Unicode token", (t) => {
  const app = makeApp(t);
  const chunks = app.evaluate('splitDeviceText("📚".repeat(410))');
  assert.deepEqual(Array.from(chunks, (chunk) => [...chunk].length), [200, 200, 10]);
  assert.equal(chunks.join(""), "📚".repeat(410));
});

test("a delayed play rejection after pause and resume cannot start the device voice", async (t) => {
  const app = makeApp(t, { fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : mp3() });
  app.open();
  app.change("read-section", "news");
  const finished = app.click("read-play");
  await until(() => app.audios.length === 1);

  const audio = app.audios[0];
  app.click("read-pause");
  const playAttempt = deferred();
  audio.playResult = playAttempt.promise;
  app.click("read-pause");
  app.click("read-pause");
  audio.playResult = Promise.resolve();
  app.click("read-pause");
  playAttempt.reject(new Error("Interrupted play request"));
  await new Promise(setImmediate);
  assert.equal(app.utterances.length, 0);
  assert.equal(audio.src, "blob:synthetic-1");

  audio.onended();
  await until(() => app.audios.length === 2);
  app.audios[1].onended();
  await finished;
  assert.equal(app.element("read-status").textContent, "Finished.");
});

test("a late manifest for an old brief cannot replace the current cache status", async (t) => {
  const late = deferred();
  const app = makeApp(t, { fetchResponse: () => late.promise });
  app.open(brief);
  const old = app.click("read-play");
  app.open({ news: ["New synthetic brief."] });
  const current = app.click("read-play");
  late.resolve(json(manifest));
  await old;
  assert.equal(app.requests[0].signal.aborted, true);
  assert.equal(app.requests.length, 1);
  assert.match(app.element("read-availability").textContent, /No saved audio/);
  assert.equal(app.audios.length, 0);
  assert.equal(app.utterances.length, 1);
  assert.match(app.utterances[0].text, /New synthetic brief/);
  app.utterances[0].onend();
  await current;
});

test("a failed saved chunk waits until Resume to switch to device speech", async (t) => {
  const app = makeApp(t, { fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : mp3() });
  app.open();
  app.change("read-section", "news");
  const finished = app.click("read-play");
  await until(() => app.audios.length === 1);
  app.click("read-pause");
  app.audios[0].onerror();
  await new Promise(setImmediate);
  assert.equal(app.utterances.length, 0);
  assert.equal(app.element("read-status").textContent, "Paused.");

  app.click("read-pause");
  await until(() => app.utterances.length === 1);
  assert.equal(app.revoked.length, 1);
  app.utterances[0].onend();
  await finished;
});

function renderedText(element) {
  return [element.textContent, ...element.children.map(renderedText)].join(" ");
}

for (const entryPoint of ["notification", "history"]) {
  test(`${entryPoint} renders saved text before a separate, failing cache request`, async (t) => {
    const lateCache = deferred();
    const textUrl = "/brief/history/42?include_audio_status=false";
    const cacheUrl = "/tts/brief/42";
    const app = makeApp(t, {
      search: entryPoint === "notification" ? "?brief_id=42" : "",
      fetchResponse(url, options) {
        if (url === "/brief/history?limit=10") {
          return json([{ id: 42, brief_date: "2026-12-03", created_at: "2026-12-03T08:45:00Z" }]);
        }
        if (url === textUrl) {
          assert.equal(options.headers["X-App-Token"], "synthetic-token");
          return json({ brief, audio_status: { available: false, status: "unchecked" } });
        }
        assert.equal(url, cacheUrl);
        assert.match(renderedText(app.element("brief")), /A synthetic story/);
        return lateCache.promise;
      },
    });

    if (entryPoint === "notification") {
      await app.evaluate("loadInitialBrief()");
    } else {
      await app.click("load-history");
      const open = app.element("brief-history").children[0].children[1];
      await open.events.click();
      assert.equal(open.disabled, false);
    }
    assert.deepEqual(app.requests.map(({ url }) => url), [
      ...(entryPoint === "history" ? ["/brief/history?limit=10"] : []), textUrl, cacheUrl,
    ]);
    assert.match(renderedText(app.element("brief")), /A synthetic story/);
    assert.match(app.element("read-availability").textContent, /Checking saved audio/);

    app.change("read-section", "news");
    const played = app.click("read-play");
    lateCache.resolve(new Response(null, { status: 503 }));
    await until(() => app.utterances.length === 1);
    assert.equal(app.utterances[0].voice, british);
    assert.match(app.utterances[0].text, /A synthetic story/);
    assert.match(renderedText(app.element("brief")), /A synthetic story/);
    app.utterances[0].onend();
    await played;
    assert.equal(app.element("read-status").textContent, "Finished.");
  });
}


test("saved audio plays first and Cori falls back locally for only the unplayed text", async (t) => {
  const calls = [];
  let disposed = 0;
  const cori = {
    optedIn: () => true,
    open: () => ({ dispose: () => { disposed++; } }),
    play(_run, chunks) {
      calls.push(...chunks);
      return { done: Promise.resolve(["Only the unread part."]) };
    },
  };
  const app = makeApp(t, {
    cori,
    fetchResponse: (url) => url === "/tts/brief/42" ? json(manifest) : mp3(),
  });
  app.change("read-voice", "online");
  app.open();
  const finished = app.click("read-play");
  await until(() => app.audios.length === 1);
  assert.deepEqual(calls, []);
  app.audios[0].onended();
  await until(() => app.audios.length === 2);
  app.audios[1].onended();
  await until(() => app.utterances.length === 1);
  assert.deepEqual(calls, ["Sports. A synthetic match."]);
  assert.equal(app.utterances[0].text, "Only the unread part.");
  assert.equal(app.utterances[0].voice, british);
  app.utterances[0].onend();
  await finished;
  assert.equal(disposed, 1);
});

test("stopping Cori cancels buffered sound and prevents late device fallback", async (t) => {
  const pending = deferred();
  let stopped = 0;
  let disposed = 0;
  const cori = {
    optedIn: () => true,
    open: () => ({ dispose: () => { disposed++; } }),
    play: () => ({ done: pending.promise, cancel: () => { stopped++; } }),
  };
  const app = makeApp(t, { cori });
  app.open();
  const finished = app.click("read-play");
  await until(() => app.evaluate("readSession?.media != null"));
  app.click("read-stop");
  pending.resolve(["A stale chunk."]);
  await finished;
  assert.equal(stopped, 1);
  assert.equal(disposed, 1);
  assert.equal(app.utterances.length, 0);
});
