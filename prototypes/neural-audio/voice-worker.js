/* global ort, createPiperPhonemize */
const BASE = "/neural/cori-medium-v1/";
let voice;
let phonemizer;
let session;
let outputLines;

async function init() {
  const started = performance.now();
  importScripts(BASE + "ort.wasm.min.js", BASE + "piper_phonemize.js");
  ort.env.wasm.wasmPaths = BASE;
  ort.env.wasm.numThreads = self.crossOriginIsolated ? 2 : 1;
  ort.env.wasm.proxy = false;
  const get = async (name) => {
    const response = await fetch(BASE + name);
    if (!response.ok) throw new Error("Voice download is missing. Download Cori again.");
    return response;
  };
  const [config, model, phonemes] = await Promise.all([
    get("cori.onnx.json").then((res) => res.json()),
    get("cori.onnx").then((res) => res.arrayBuffer()),
    createPiperPhonemize({
      locateFile: (name) => BASE + name,
      mainScriptUrlOrBlob: BASE + "piper_phonemize.js",
      print: (line) => outputLines?.push(line),
      printErr: (line) => console.warn("Phonemizer:", line),
    }),
  ]);
  voice = config;
  phonemizer = phonemes;
  session = await ort.InferenceSession.create(model, { executionProviders: ["wasm"] });
  return { initMs: performance.now() - started };
}

function phonemeSentences(text) {
  outputLines = [];
  const status = phonemizer.callMain([
    "--espeak_data", "/espeak-ng-data",
    "--language", voice.espeak.voice,
    "--input", JSON.stringify([{ text }]),
  ]);
  if ((status && status !== 0) || outputLines.length !== 1) {
    throw new Error("Cori could not phonemize a chunk.");
  }
  const { phoneme_ids: ids } = JSON.parse(outputLines[0]);
  outputLines = null;
  // The Piper phonemizer supplies BOS/PAD/EOS and marks each sentence with EOS.
  const end = voice.phoneme_id_map.$[0];
  const sentences = [];
  let start = 0;
  for (let i = 0; i < ids.length; i++) {
    if (ids[i] !== end) continue;
    sentences.push(ids.slice(start, i + 1));
    start = i + 1;
  }
  if (!sentences.length || start !== ids.length) throw new Error("Cori returned incomplete phonemes.");
  return sentences;
}

async function synthesize(text) {
  const started = performance.now();
  const rate = voice.audio.sample_rate;
  const pauseFrames = Math.round(rate * 0.12);
  const { noise_scale, length_scale, noise_w } = voice.inference;
  const parts = [];
  let frames = 0;
  for (const ids of phonemeSentences(text)) {
    const feeds = {
      input: new ort.Tensor("int64", BigInt64Array.from(ids, BigInt), [1, ids.length]),
      input_lengths: new ort.Tensor("int64", BigInt64Array.of(BigInt(ids.length)), [1]),
      scales: new ort.Tensor("float32", Float32Array.of(noise_scale, length_scale, noise_w), [3]),
    };
    let output;
    try {
      ({ output } = await session.run(feeds));
      const samples = output?.data;
      if (samples?.length === 0 || !(samples instanceof Float32Array) ||
          samples.length > rate * 30 || !samples.every(Number.isFinite) ||
          !samples.some((value) => Math.abs(value) > 0.001)) {
        throw new Error("Cori produced invalid audio samples.");
      }
      frames += samples.length + pauseFrames;
      if (frames > rate * 45) throw new Error("Cori returned too much audio for one chunk.");
      parts.push(samples.slice());
    } finally {
      output?.dispose();
      for (const input of Object.values(feeds)) input.dispose();
    }
  }
  const pcm = new Float32Array(frames);
  let cursor = 0;
  for (const part of parts) {
    pcm.set(part, cursor);
    cursor += part.length + pauseFrames;
  }
  return { pcm, rate, generatedMs: performance.now() - started };
}

self.onmessage = async ({ data: { request, text } }) => {
  try {
    const result = request === "init" ? await init() : await synthesize(text);
    self.postMessage(result, result.pcm ? [result.pcm.buffer] : []);
  } catch (error) {
    self.postMessage({ error: error.message || "Local synthesis failed." });
  }
};
