import assert from "node:assert/strict";
import test from "node:test";
import { audioSchedule, briefChunks, startPlayback } from "./player.js";

const turn = () => new Promise((resolve) => setImmediate(resolve));

class AudioClock {
  currentTime = 0;
  nodes = [];
  destination = {};
  closed = false;
  async resume() { this.paused = false; }
  async suspend() { this.paused = true; }
  async close() { this.closed = true; }
  createBuffer(_channels, frames, rate) {
    return { duration: frames / rate, copyToChannel() {} };
  }
  createBufferSource() {
    const node = {
      playbackRate: {}, connect() {}, disconnect() {},
      start(at) { this.at = at; }, stop() { this.stopped = true; },
    };
    this.nodes.push(node);
    return node;
  }
  end(index, lag = 0) {
    const node = this.nodes[index];
    this.currentTime = node.at + node.buffer.duration + lag;
    node.onended?.();
  }
}

const fakeAudio = { pcm: new Float32Array(20), rate: 10, generatedMs: 30 };

test("keeps section order, uses a shorter first section and accounts for underruns", () => {
  const argumentsSeen = [];
  const chunks = briefChunks(["one two", "three four"], (text, limit) => {
    argumentsSeen.push(limit);
    return text.split(" ");
  });
  assert.deepEqual(chunks, ["one", "two", "three", "four"]);
  assert.deepEqual(argumentsSeen, [90, 200]);
  assert.deepEqual(audioSchedule(1, 2), { at: 2, gapMs: 0 });
  assert.ok(audioSchedule(2.5, 2).gapMs > 500);
});

test("starts playing before generation completes and only buffers three chunks", async () => {
  const context = new AudioClock();
  const requested = [];
  let done;
  const playback = startPlayback({
    chunks: ["one", "two", "three", "four"], context,
    async generate(chunk) { requested.push(chunk); return fakeAudio; },
    onStatus() {},
    onSuccess(result) { done = result; },
    onFailure: assert.fail,
  });
  await turn();
  assert.deepEqual(requested, ["one", "two", "three"]);
  assert.deepEqual(context.nodes.map(({ at }) => at.toFixed(3)), ["0.025", "2.025", "4.025"]);
  await playback.toggle();
  assert.equal(context.paused, true);
  await playback.toggle();
  assert.equal(context.paused, false);
  context.end(0);
  await turn();
  assert.equal(requested.at(-1), "four");
  for (let i = 1; i < 4; i++) context.end(i);
  assert.equal(done.played, 4);
  assert.equal(done.gaps, 0);
  assert.equal(done.maximumBuffered, 3);
});

test("drains scheduled audio before falling back to the exact unsaid suffix", async () => {
  const context = new AudioClock();
  const chunks = ["one", "two", "three"];
  let remaining;
  startPlayback({
    chunks, context,
    async generate(chunk) {
      if (chunk === "three") throw new Error("voice lost");
      return fakeAudio;
    },
    onStatus() {}, onSuccess: assert.fail,
    onFailure(error, suffix, state) {
      assert.equal(error.message, "voice lost");
      assert.equal(state.played, 2);
      remaining = suffix;
    },
  });
  await turn();
  context.end(0);
  assert.equal(remaining, undefined);
  context.end(1);
  assert.deepEqual(remaining, ["three"]);
});

test("Stop releases scheduled samples and discards a late worker reply", async () => {
  const context = new AudioClock();
  let complete;
  const media = startPlayback({
    chunks: ["one", "two"], context,
    generate(chunk) {
      return chunk === "one" ? Promise.resolve(fakeAudio) : new Promise((resolve) => { complete = resolve; });
    },
    onStatus() {}, onSuccess: assert.fail, onFailure: assert.fail,
  });
  await turn();
  media.cancel();
  complete(fakeAudio);
  await turn();
  assert.equal(context.nodes.length, 1);
  assert.equal(context.nodes[0].stopped, true);
  assert.equal(context.closed, true);
});
