// Publisher files downloaded and verified on the device before use.
const ANNA_ASSETS = (() => {
  const version = "anna-pocket-18m-v1";
  const cachePrefix = "personal-ai-assistant-voice-anna-";
  const base = "/_anna/" + version + "/";
  const pocket = "https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/resolve/0fc18535ef60b43603130f82832a2b6dbbe6b04b/languages/english_18m_2026-10/";
  const phonon = "https://cdn.jsdelivr.net/npm/phonon-tts@0.8.4/";
  const files = {
    "model.safetensors": [pocket + "model.safetensors", 111728528, "599329dcea2f2a8d17b575e1c6e11b78822453c9073040d55c26faadf4883188", "application/octet-stream"],
    "anna.safetensors": [pocket + "embeddings/anna.safetensors", 5081496, "d4c2f3660183b58d6fedd428ad59ba07ff4ea9f26a16295aba127e281c746450", "application/octet-stream"],
    "tokenizer.json": [pocket + "tokenizer.json", 245020, "f498428e1eafee50492f7be13dc9bfafcfc12e508cd0eb1b01c92ecd5d8c6687", "application/json"],
    "runtime/stt.js": [phonon + "stt.js", 6617, "89ecdeb52411b3b630aa70b0952adde77c347692a6ca81868378d266d6b57571", "text/javascript"],
    "runtime/index.js": [phonon + "index.js", 13857, "c10070adeff5883037aab6b21baf2cfb274af89c2d74bf0fa182523af8995bee", "text/javascript"],
    "runtime/client.js": [phonon + "client.js", 4946, "11effb4d55c3640acb9ee05d9462f36c468a0f834fdce104aa68056448af1460", "text/javascript"],
    "runtime/worker.js": [phonon + "worker.js", 20781, "cb075b75c5242a455f46390a77ac82c4429278ba1f2f1b5c6501f42f371d7a05", "text/javascript"],
    "runtime/fetch.js": [phonon + "fetch.js", 4622, "fe28ae73b476a1b014098843335141efad3a943c98939a72d2d907ee4596582c", "text/javascript"],
    "runtime/wav.js": [phonon + "wav.js", 1519, "ffe180a940387cf3e5259e68b0a052934b9860034d2f9c82527c986e132d9ce1", "text/javascript"],
    "runtime/hub.js": [phonon + "hub.js", 5694, "eb500b1096901747d3fd57d2ebd687b4ea22a1432eeb73c4db655964ec8fcdfe", "text/javascript"],
    "runtime/device.js": [phonon + "device.js", 3251, "db390629ec99f1ac53c4fa03a69f687adb11e0c4c53373184387f331e3b4ec38", "text/javascript"],
    "runtime/simd.js": [phonon + "simd.js", 894, "002ae86d173038fe83449b623510c2e697f3837e3a9f39c2c7445525efd9fb3b", "text/javascript"],
    "runtime/threads.js": [phonon + "threads.js", 1664, "19782737d03b71e028b7924d80cd5d14820f23e28ca352e65975c1a0dfccea0f", "text/javascript"],
    "runtime/gpu/engine.js": [phonon + "gpu/engine.js", 18455, "1560b9112ff420168dd86e4019b08aab38e6583d4cd26c15f32ceb085d65419c", "text/javascript"],
    "runtime/gpu/gguf.js": [phonon + "gpu/gguf.js", 4048, "bd3f277d0357c0b7ba1e16edae38a5d6fba43980293ef1ae0e2986160046f126", "text/javascript"],
    "runtime/gpu/dispatch.js": [phonon + "gpu/dispatch.js", 4609, "40eb25be815281defcd79e57e25379d382f8cf7df971578dd9dae6f86605a2c4", "text/javascript"],
    "runtime/gpu/support.js": [phonon + "gpu/support.js", 5751, "411844132da76bfb9b3418b1b8513b2bca484e1a803dcb4ca47a1fc6483f2840", "text/javascript"],
    "runtime/gpu/weights.js": [phonon + "gpu/weights.js", 11577, "4d43f102d7650ec5bcffcd0887b714c5461b7f8c547b2e9e77d3e4461fdbf7a6", "text/javascript"],
    "runtime/gpu/lm.js": [phonon + "gpu/lm.js", 8782, "7fddcd2b848c963161c8e62c0dd88f912d3377b1c1190947f19811c0b9570145", "text/javascript"],
    "runtime/gpu/codec.js": [phonon + "gpu/codec.js", 8873, "9d8a060cf9dc4d7830d064bbfad063a2d30f73cd00023a909b16a1eb492cef6f", "text/javascript"],
    "runtime/gpu/kernels.js": [phonon + "gpu/kernels.js", 48371, "cd2b5c534fb84021ac4e7567782ee64619de3feb1c0a40b815b7fb01740d0e49", "text/javascript"],
    "runtime/wasm/phonon_tts.js": [phonon + "wasm/phonon_tts.js", 38107, "2fdfd3986937b3ec5bfc5895590b7a9b7da27c74bfaaa3da6bf2327a67051e9e", "text/javascript"],
    "runtime/wasm/phonon_tts_bg.wasm": [phonon + "wasm/phonon_tts_bg.wasm", 5197685, "694c149b29e19bd4e2e7815a31a1a980de504a78962a3a04411e77c9899a9345", "application/wasm"],
    "runtime/wasm/phonon_tts_simd_bg.wasm": [phonon + "wasm/phonon_tts_simd_bg.wasm", 5178431, "ecea2213974e3be5e69561c453bc7ee7199d8d1692f252bfab58d62d45c9142e", "application/wasm"],
  };
  return {
    files, base, cachePrefix,
    cacheName: cachePrefix + "pocket-18m-v1",
    workerPath: base + "runtime/worker.js",
    totalBytes: Object.values(files).reduce((total, [, bytes]) => total + bytes, 0),
  };
})();
