# Kokoro-82M feasibility for Daily Brief

**No-go on the current 512 MiB / 300-second Lambda.** Keep browser/device speech as the Mistral-independent audio path. Kokoro synthesizes locally from pinned weights, including British English, so it can avoid a TTS API subscription or an always-running service. This build requires a different packaging/runtime path and exceeds the current memory allocation in local testing. A Lambda container would solve the packaging problem alone. The existing fallback is the smaller change for one user. The Piper spot check below is a viable follow-up if cached neural speech is essential.

## Application baseline

Reviewed `main` at `7271b70b79ab98c6e819a8bd95582dc1a8675b03`. The Python 3.11 x86_64 SAM function serves FastAPI via Mangum and receives two EventBridge Scheduler events. The default Toronto schedule prepares at 8:45 a.m. and sends at 9:00 a.m. Preparation saves the brief to history before invoking audio generation. On this baseline, sending can enter preparation and calls `ensure_brief_audio` again, refusing to notify if audio is unavailable. Issue #2 owns delivery continuity. CPU synthesis belongs outside the notification and text-save critical path. [Lambda entry point](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/app/aws_lambda.py#L43-L100), [SAM globals](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/deploy/aws/template.yaml#L108-L115), [scheduler](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/deploy/aws/template.yaml#L229-L259), [Issue #2](https://github.com/tolu36/ai_assistant/issues/2).

Audio generation normalizes each brief section, splits it into chunks and calls Voxtral through Mistral. The cache stores independently playable chunks and publishes a JSON manifest last, keyed by brief history ID. Hosted storage is Cloudflare R2 through the S3-compatible API, with a local file fallback and seven-day default retention. The manifest already records provider, model, response format and per-chunk MIME type. The server's existing read endpoints load saved artifacts independently of the live key. The write path and browser manifest/play flow still gate on live Mistral availability in this baseline. Issue #5 owns provider-neutral playback and fallback. [Audio cache](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/app/services/brief_audio.py#L383-L548), [audio routes](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/app/routes/tts.py), [browser playback](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/app/static/app.js#L645-L718), [Issue #5](https://github.com/tolu36/ai_assistant/issues/5).

## Measurement setup

The standalone runs used an AMD EPYC 9V74 x86_64 Cloud host, Debian glibc 2.41 and CPython 3.12.14. Each process ran one CPU execution thread on a designated logical CPU. The host cgroup allowed four CPU equivalents and 16 GiB of memory. Independent cases ran concurrently on different logical CPUs, and some overlap with the container check may add timing variance. These are local measurements, with no Lambda invocation, app imports, R2 upload or codec in the timed interval. All three brief fixtures use the US English `af_heart` voice, normal speed, paragraph-sized inputs and 24 kHz mono PCM output. See the [procedure and metric definitions](README.md).

## Brief measurements

| Synthetic brief | Phase | Total | Inference | Peak RSS | Audio duration | WAV bytes | Inference RTF |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,936 characters | cold | 330.11 s | 329.33 s | 1,082.37 MiB | 199.07 s | 9,555,180 | 1.654 |
| 2,936 characters | warm 1 | 269.42 s | 269.38 s | 1,230.62 MiB | 199.07 s | 9,555,180 | 1.353 |
| 2,936 characters | warm 2 | 265.89 s | 265.85 s | 1,230.62 MiB | 199.07 s | 9,555,180 | 1.336 |
| 9,990 characters | cold | 954.21 s | 953.01 s | 1,101.67 MiB | 661.27 s | 31,740,844 | 1.441 |
| 9,990 characters | cold, deadline checkpoint | in progress at 307 s | — | ≥1,067.05 MiB | 161.96 s partial | 7,773,996 partial | — |
| 20,059 characters | cold, deadline checkpoint | in progress at 307 s | — | ≥1,066.09 MiB | 161.96 s partial | 7,773,996 partial | — |

The 307-second checkpoints were observed with `ps` from process launch and `stat` on the incomplete files. Duration at the checkpoint is the number of bytes beyond the 44-byte WAV header divided by 48,000 bytes/s. The files were still being written and the reported RSS is the sampled resident memory, a lower bound for each run's high-water mark. The 10k warm pass and 20k cold pass were incomplete when the monitoring session was interrupted. The 20k process was still in its cold pass at 1,239 seconds since launch, with 41,238,348 bytes of incomplete PCM WAV (about 859 seconds of audio). A warm pass could not be measured for the 20k case. The long fixtures share the same opening paragraphs, so equal partial output sizes at this checkpoint are expected. The three short-brief WAVs were byte-identical. The short brief's cold init took 0.74 s, including 0.23 s for imports and 0.51 s for session/voice setup. Offline FFmpeg 7.1.5 encoding at 48 kb/s produced a 1,195,004-byte MP3 for the 3k cold WAV and a 3,968,156-byte MP3 for the 10k cold WAV. See [3k raw data](evidence/3k.jsonl), [10k raw data](evidence/10k.jsonl) and [20k raw data](evidence/20k.jsonl).

### Newer ONNX Runtime spot check

A separate pinned environment with ONNX Runtime 1.32.0 kept the same Kokoro wrapper, NumPy and eSpeak versions. With the original INT8 export, the 495-character voice fixture took **28.13 s** cold at **614.49 MiB RSS** and the 2,936-character brief took **123.77 s** cold at **1,094.07 MiB RSS**. The latter produced 199.30 seconds of audio at inference RTF 0.618. It was faster than the primary stack while still exceeding 512 MiB. The package with the original assets was **278,271,750 B (265.4 MiB)** unpacked, above the ZIP limit before application dependencies. The new wheel also requires at least glibc 2.28.

The publisher's larger INT8 export from `model-files-v1.1` failed session creation on ONNX Runtime 1.23.2 because the CPU provider lacked the graph's `ConvInteger` implementation. With ONNX Runtime 1.32.0, that export completed the same 495-character fixture in **111.86 s** cold at **642.06 MiB RSS**. These spot checks do not establish a performance ranking across machines or voices. [New runtime and original model](evidence/ort-1.32-3k.jsonl), [short voice measurement](evidence/ort-1.32-voice.jsonl), [new runtime and newer export](evidence/ort-1.32-new-export-voice.jsonl), [ONNX Runtime 1.32.0 wheels](https://pypi.org/project/onnxruntime/1.32.0/#files).

## Lambda fit

| Constraint | Evidence and implications |
| --- | --- |
| Current ZIP build and ABI | The Makefile selects `manylinux2014_x86_64` for Python 3.11 native packages. A binary-only pip download of `onnxruntime==1.23.2` with those tags failed. The x86_64 CPython 3.11 upstream wheel is tagged `manylinux_2_27` / `manylinux_2_28`, while Lambda's Python 3.11 uses Amazon Linux 2 with glibc 2.26. The same version's CPython 3.12 native libraries reference `GLIBC_2.27`, and they loaded and synthesized in the local Python 3.12 Lambda base image on AL2023 (glibc 2.34). |
| Size | A clean, no-bytecode install of the lock and the two verified data files yielded **281,420,497 B (268.4 MiB) unpacked**, including **120,575,669 B (115.0 MiB)** for the model and voices. The deflated ZIP was **141,017,547 B (134.5 MiB)**. This excludes the application, its existing packages, and an MP3 encoder. The 50 MiB direct ZIP limit can be avoided by staging through S3. The 250 MiB unpacked cap includes layers, and this TTS package alone exceeds it. |
| On-demand asset load | Fetching only the INT8 model and voices into the default 512 MiB `/tmp` on startup can reduce ZIP size. It adds a cold download of about 115 MiB, storage/transfer dependency and failure modes. It leaves the native wheel and memory constraints in place. |
| Container | A Lambda image allows up to 10 GB uncompressed, so the measured dependency and asset payload can fit by size. A later image would need an AL2023-compatible build, measured app/codec overhead, and ECR access/storage. Images do not increase a function's allocated memory or timeout. |
| Audio response | Keep the existing section/chunk manifest pattern for cached playback. Even the 2,936-character WAV exceeds the buffered synchronous Lambda response limit of 6 MiB, especially after binary encoding in the response envelope. WAV trades bandwidth/storage for simpler generation. MP3 lowers bytes but adds an encoder, packaging and processing. |

[project Makefile](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/Makefile), [ONNX Runtime wheels](https://pypi.org/project/onnxruntime/1.23.2/#files), [Lambda Python runtimes](https://docs.aws.amazon.com/lambda/latest/dg/lambda-python.html), [AWS glibc comparison](https://docs.aws.amazon.com/linux/al2023/ug/glibc-gcc-and-binutils.html), [Lambda quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html).

The local AL2023 container completed the 2,936-character brief in **334.15 s**, peaking at **1,088.89 MiB RSS**. The Docker command requested 512 MiB and 0.29 CPU, but the rootless daemon reported that it had no cgroup support. The effective limits read from inside the container were the host's 16 GiB and four CPUs. This was an ABI and synthesis check. It did not test whether a correctly enforced 512 MiB cap kills the process. [AL2023 raw metrics](evidence/al2023-3k.jsonl).

The Debian benchmark pins one full logical CPU per process. Lambda allocates CPU proportionally to configured memory and cites one vCPU at 1,769 MiB. At 512 MiB the allocation is roughly 0.29 vCPU equivalent by that relationship. The host timings are useful for feasibility screening. A conversion by dividing by 0.29 would be an unverified Lambda prediction. The 300 seconds also covers any in-invocation brief work and cache writes, and daily separated invocations cannot depend on session reuse. [Lambda quotas and CPU allocation](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html).

## Voice options and playback

The upstream voice card rates US English `af_heart` A, British English `bf_emma` B− and `bm_george` C. The ratings describe estimates of training-data quality and coverage. The eight British options include four female and four male voices. All three selected voices completed the same 495-character voice fixture in this environment.

| Voice | Locale | Cold total | Duration | WAV bytes | Peak PCM level |
| --- | --- | ---: | ---: | ---: | ---: |
| `af_heart` | US English | 72.32 s | 43.57 s | 2,091,500 | −2.5 dBFS |
| `bf_emma` | British English | 82.61 s | 39.20 s | 1,881,580 | −2.2 dBFS |
| `bm_george` | British English | 87.85 s | 45.49 s | 2,183,660 | −3.6 dBFS |

`ffprobe` confirmed 24 kHz mono PCM for each file and FFmpeg 7.1.5 `volumedetect` reported peaks below full scale. Those checks establish playable signal and represent three samples, with no human intelligibility score.

The upstream card also flags weak short utterances, rushing on long utterances and a preferred span around 100–200 tokens. Paragraph boundaries and pronunciation of proper names, tickers, currencies and decimals deserve particular attention in a news and finance brief. [Upstream voice card](https://huggingface.co/hexgrad/Kokoro-82M/blob/f3ff3571791e39611d31c381e3a41a3af07b4987/VOICES.md).

The eSpeak NG frontend produced phonemes in both dialects for the sample's dates, numbers and tickers. In spot checks, `BXR` was spelled out and the decimal digits of `1.25%` and `4,023.50` were preserved in both dialects. `C$0.75` came out as “C dollar zero point seven five”, and `Nguyen` was approximated as `nˈuːjɛn`. These are frontend observations. The voice samples support a human review of the final waveform, including accent, prosody, names and chunk joins. This session could generate and inspect waveforms but its audio interface could not play them back for a listening judgment. No subjective quality or parity claim was made against Voxtral or Android.

| Option | Trade-off for this brief |
| --- | --- |
| Existing Android/browser speech | Runs on demand from the readable brief with no app-funded TTS call or server compute. The JS sets rate and pitch and leaves voice choice to the platform default. Quality, accent, offline support and long-section behaviour vary with the actual browser/engine. A local voice is identifiable via Web Speech `SpeechSynthesisVoice.localService` or Android `Voice.isNetworkConnectionRequired()`. Verify the selected voice in airplane mode on the user's device before relying on offline use, and check long-section continuation and pause/resume. This API plays speech directly and exposes no encoded file for the app's cache. |
| Kokoro ONNX | Uses a fixed, portable selection of neural voices and can prebuild cached files. The tested stack has the resource and packaging penalties above and needs human voice acceptance. |
| Piper as a secondary candidate | If consistent cached neural speech is essential, Piper with British English `en_GB-alba-medium` is a practical engine to evaluate next. The local spot check below completed the longest fixture in 113 seconds and used 440 MiB RSS. The engine is GPL-3.0-or-later, with per-voice terms. The Alba dataset's listed license is CC BY 4.0. Retain source attribution and review model terms before redistribution. The full app, Lambda runtime and target-device voice quality remain to be validated. |

[current browser implementation](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/app/static/app.js#L486-L516), [Web Speech voice locality](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService), [Android embedded voices](https://developer.android.com/reference/android/speech/tts/TextToSpeech.Engine), [Piper](https://github.com/OHF-Voice/piper1-gpl), [Piper voice licensing guide](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md), [Alba model card and artifacts](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_GB/alba/medium).

### Piper spot check

Piper 1.8.0 used the same host, Python, NumPy and ONNX Runtime versions, a separate virtual environment, and one CPU thread. A fresh `PiperVoice` used `InferenceSession(..., providers=["CPUExecutionProvider"])` with one intra-op and one inter-op thread, parsed its voice config with `PiperConfig.from_dict`, and called `synthesize_wav` on each whole fixture at default voice settings. Piper uses a different model, voice and segmentation from the Kokoro runs.

| Synthetic brief | Cold total | Synthesis and WAV write | Peak RSS | PCM duration | WAV bytes | RTF including WAV write |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,936 characters | 19.29 s | 18.48 s | 403.20 MiB | 188.30 s | 8,304,172 | 0.098 |
| 20,059 characters | 112.75 s | 112.10 s | 439.83 MiB | 1,237.50 s | 54,573,612 | 0.091 |

The clean Piper runtime, voice and config total **248,158,065 B (236.7 MiB)** unpacked without the application. That leaves about 13.3 MiB under the ZIP cap. The tested Piper build shares Kokoro's incompatible ONNX Runtime wheel on Python 3.11/AL2. The 20k run also leaves only about 72 MiB process-memory headroom before app and runtime overhead at 512 MiB, and it ran on a full logical CPU. This is evidence for a faster alternative, with deployment fit still open. [Piper evidence and asset hashes](evidence/piper.jsonl), [pinned Alba voice and configuration](https://huggingface.co/rhasspy/piper-voices/tree/9642c3d66c983be64ac78d7c95eaa30aee17f638/en/en_GB/alba/medium).

## Cost at one brief per day

Use the repository's default AWS Region, US East (Ohio), and x86 on-demand Lambda. At published first-tier rates as of December 3, 2026, compute is $0.0000166667 per GB-s and requests are $0.20 per million. The allowance is 400,000 GB-s and one million requests per month, shared with other qualifying usage. The estimates use 30 audio attempts, memory in GiB (`MemorySize / 1024`), and no retries or provisioned concurrency. Billable compute is approximately `30 × allocated GiB × billed seconds`. A separate worker adds 30 requests, or $0.000006 before allowances. Work inside the existing preparation invocation instead changes its billed duration; the baseline paid-provider call duration was not measured. [Repository region](https://github.com/tolu36/ai_assistant/blob/7271b70b79ab98c6e819a8bd95582dc1a8675b03/scripts/deploy_aws_app.py#L10), [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/), [Ohio public price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/us-east-2/index.json).

| Billed-time scenario per attempt | Allocation | GB-s / 30 days | Compute before allowances |
| --- | ---: | ---: | ---: |
| 60 s optional audio budget | 512 MiB | 900 | $0.015 |
| 300 s on every timeout, across any of the tested brief sizes | 512 MiB | 4,500 | $0.075 |
| 300 s on a hypothetical larger worker | 2,048 MiB | 18,000 | $0.30 |

These are scenarios, including spending on attempts that can fail. Each scenario's marginal Lambda bill could be $0 if the account has sufficient unused allowance. The project's $0 incremental target cannot be confirmed from public rates alone. A private ECR image adds potential storage spend (AWS quotes $0.10/GB-month, so 0.5 GB of billable storage would be $0.05/month outside any allowance). S3 model storage/requests, R2 storage and operations, AWS outbound data, retries, and additional logs are excluded. Reusing the existing R2 cache keeps storage small for this usage. For example seven retained copies of the measured short brief would be about 67 MB in WAV or 8.4 MB as 48 kb/s MP3 before manifest/chunk overhead. R2 Standard includes 10 GB-month, one million Class A operations and ten million Class B operations per month. No account quotas or usage were accessed. [ECR pricing](https://aws.amazon.com/ecr/pricing/), [R2 pricing](https://developers.cloudflare.com/r2/pricing/).

## Lead handoff

Keep Issue #5's near-term path on cached playback and browser/device fallback. If the user later needs a consistent prebuilt neural voice, require a human A/B check on the target Android device, a reproducible AL2023 build with measured end-to-end memory/time headroom, and account-confirmed cost headroom before changing AWS. Keep any optional synthesis bounded and outside notification delivery. A faster Kokoro export or Piper would need its own measurements. No deployment or paid inference was performed.
