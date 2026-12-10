/* global ANNA_ASSETS, createLocalVoice */
const anna = createLocalVoice({
  assets: ANNA_ASSETS,
  name: "Anna",
  preference: "personal_ai_assistant_read_anna",
  createEngine() {
    const base = ANNA_ASSETS.base;
    const stop = new AbortController();
    let engine;
    const ready = import(base + "runtime/index.js").then(async ({ PhononTTS }) => {
      stop.signal.throwIfAborted();
      const voice = await PhononTTS.load({
        lang: "en", device: "cpu", threads: 1, quant: "f32", cache: false,
        workerUrl: ANNA_ASSETS.workerPath,
        model: {
          config: "/static/anna-config.json?v=1",
          tokenizer: base + "tokenizer.json",
          weights: { f32: base + "model.safetensors" },
          voices: { anna: base + "anna.safetensors" },
          defaultVoice: "anna",
        },
      });
      if (stop.signal.aborted) voice.dispose();
      stop.signal.throwIfAborted();
      engine = voice;
    });
    return {
      async generate(text) {
        const signal = AbortSignal.any([stop.signal, AbortSignal.timeout(25000)]);
        let rejectOnAbort;
        const interrupted = new Promise((_, reject) => {
          rejectOnAbort = () => reject(signal.reason);
          signal.addEventListener("abort", rejectOnAbort, { once: true });
        });
        try {
          await Promise.race([ready, interrupted]);
          signal.throwIfAborted();
          const pcm = await Promise.race([engine.synth(text, { signal }), interrupted]);
          if (!pcm.length) throw new Error("Anna returned no audio.");
          return { pcm, rate: engine.sampleRate };
        } finally {
          signal.removeEventListener("abort", rejectOnAbort);
        }
      },
      dispose() {
        stop.abort();
        engine?.dispose();
      },
    };
  },
});
