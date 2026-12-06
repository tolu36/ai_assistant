// The browser downloads these immutable publisher artifacts only on request.
const CORI_ASSETS = (() => {
  const version = "cori-medium-v1";
  const cachePrefix = "personal-ai-assistant-voice-";
  const voice = "https://huggingface.co/rhasspy/piper-voices/resolve/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/cori/medium/en_GB-cori-medium.onnx";
  const ort = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.22.0/dist/";
  const piper = "https://raw.githubusercontent.com/diffusionstudio/piper-wasm/022edba0455ef024574747e1134ef893f1d71b76/build/";
  const files = {
    "cori.onnx": [voice, 63221984, "2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995", "application/octet-stream"],
    "cori.onnx.json": [voice + ".json", 6354, "7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac", "application/json"],
    "ort.wasm.min.js": [ort + "ort.wasm.min.js", 48327, "65e09376df69107e881b5c34d2d37aed333a366b6d941073ec518168e269b87d", "text/javascript"],
    "ort-wasm-simd-threaded.mjs": [ort + "ort-wasm-simd-threaded.mjs", 20856, "30dd851d9c00622940500f71ddd2ff8820c5cb65270816080175b958705385a8", "text/javascript"],
    "ort-wasm-simd-threaded.wasm": [ort + "ort-wasm-simd-threaded.wasm", 11210254, "71aef04959c5c1b6de461b6538e2058e306610034a85aad2742d0c7fd4533fe4", "application/wasm"],
    "piper_phonemize.js": [piper + "piper_phonemize.js", 120714, "fef0c2fc442d24fdef5c7c7cc37d5da2314407640fe11ab1bfe347c723dff19b", "text/javascript"],
    "piper_phonemize.wasm": [piper + "piper_phonemize.wasm", 635212, "b777cd107a91d2bcc6a1ea46f2c26a662a7407394fe84589198aeaa83dd7a9d6", "application/wasm"],
    "piper_phonemize.data": [piper + "piper_phonemize.data", 18077249, "29f1025eb23a5b5c192cd14a6efbce4509402ff265405072ee6f7d1a09b78f8c", "application/octet-stream"],
  };
  return {
    files,
    base: "/_cori/" + version + "/",
    cachePrefix: cachePrefix + "cori-",
    cacheName: cachePrefix + version,
    workerPath: "/cori-worker.js?v=" + version,
    totalBytes: Object.values(files).reduce((total, [, bytes]) => total + bytes, 0),
  };
})();
