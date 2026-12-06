const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const source = readFileSync(new URL("../../app/static/cori.js", `file://${__filename}`), "utf8");
const { play } = runInNewContext(source + "\ncori");

function fixture() {
  const sources = [];
  const requested = [];
  const statuses = [];
  const pcm = new Float32Array([0.3]);
  const context = {
    currentTime: 0,
    suspended: false,
    async resume() { this.suspended = false; },
    async suspend() { this.suspended = true; },
    createBuffer: () => ({ duration: 1, copyToChannel() {} }),
    createBufferSource() {
      const source = { playbackRate: {}, start() {}, stop() {}, connect() {}, disconnect() {} };
      sources.push(source);
      return source;
    },
  };
  const run = {
    context,
    activated: Promise.resolve(true),
    async generate(text) {
      requested.push(text);
      if (text === "fail") throw new Error("synthetic failure");
      return { pcm, rate: 22050 };
    },
  };
  return { run, context, sources, requested, statuses, status: (state) => statuses.push(state) };
}

const flush = () => new Promise(setImmediate);

test("Cori buffers at most three chunks and preserves order across pause and rate changes", async () => {
  const { run, context, sources, requested, statuses, status } = fixture();
  const chunks = ["one", "two", "three", "four", "five"];
  const player = play(run, chunks, 1, status);
  await flush();
  assert.deepEqual(requested, chunks.slice(0, 3));

  await player.toggle();
  assert.equal(context.suspended, true);
  assert.equal(statuses.at(-1), "paused");
  player.setRate(1.25);
  await player.toggle();
  assert.equal(context.suspended, false);

  sources[0].onended();
  await flush();
  assert.equal(sources[3].playbackRate.value, 1.25);
  assert.deepEqual(requested, chunks.slice(0, 4));
  sources[1].onended();
  await flush();
  assert.deepEqual(requested, chunks);
  sources.slice(2).forEach((source) => source.onended());
  assert.equal((await player.done).length, 0);
});

test("Cori drains good chunks before returning the remainder after a synthesis failure", async () => {
  const { run, sources, status } = fixture();
  const playback = play(run, ["good", "fail", "after"], 1, status);
  await flush();
  assert.equal(sources.length, 1);
  sources[0].onended();
  assert.deepEqual(await playback.done, ["fail", "after"]);
});

test("Cori cancellation discards an in-flight generation result", async () => {
  const { run, sources, status } = fixture();
  let deliver;
  run.generate = () => new Promise((resolve) => { deliver = resolve; });
  const playback = play(run, ["one"], 1, status);
  await flush();

  playback.cancel();
  deliver({ pcm: new Float32Array([0.3]), rate: 22050 });
  await flush();
  assert.equal(await playback.done, null);
  assert.equal(sources.length, 0);
});
