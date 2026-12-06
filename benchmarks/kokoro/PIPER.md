# Piper feasibility for complete Daily Brief narration

**NO-GO on the existing 512 MiB Lambda.** The complete deployment ZIP is 295.55 MiB uncompressed, above the 250 MiB Lambda limit. The lead also set a 120-second audio budget and a 400 MiB combined peak-memory target. Keep full device narration available, hosted synthesis on hold and 9 AM delivery independent. [Lead decision on PR #18](https://github.com/tolu36/ai_assistant/pull/18#issuecomment-7446066390)

## Measurements

Reused [PR #10's benchmark directory, fixture corpus and Linux measurement approach](RESULTS.md#piper-spot-check). The synthetic fixtures contain exactly 8,031, 8,668 and 10,000 Unicode characters in the four section strings. The existing 1,100-character section chunker adds a few spaces around abbreviations and decimals, resulting in 8,034, 8,672 and 10,003 submitted characters. These fixtures avoid the existing oversized-sentence defect. [Lead's seven-date aggregate](https://github.com/tolu36/ai_assistant/pull/18#issuecomment-7445932535)

| Script | Phase | Wall time | CPU time | Worker peak RSS | Chunks | Audio | Total WAV |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8,031 | Cold | 186.96 s | 58.09 s | 400.74 MiB | 10 | 526.06 s | 23.20 MB |
| 8,031 | Warm | 185.69 s | 57.25 s | 421.24 MiB | 10 | 527.47 s | 23.26 MB |
| 8,668 | Cold | 198.49 s | 61.56 s | 397.27 MiB | 10 | 566.75 s | 24.99 MB |
| 8,668 | Warm | 200.37 s | 61.85 s | 441.39 MiB | 10 | 566.34 s | 24.98 MB |
| 10,000 | Cold | 230.67 s | 71.66 s | 399.25 MiB | 11 | 652.69 s | 28.78 MB |

Both target sizes missed the 120-second audio budget cold and warm. The 8,668-character run reached 441.39 MiB worker high-water RSS warm. The nearby watchdog sample plus watchdog RSS was about 458 MiB. That leaves no demonstrated safe margin for the production invocation.

The x86_64 AL2 Lambda image ran Python 3.11.18, glibc 2.26, Piper 1.9.0 and ONNX Runtime 1.16.3. The worker imports the complete app and creates a one-thread CPU session. The cold metric includes imports, session creation, synthesis and disk writes with the model already on disk. A warm run reuses that process and session. Fixtures ran concurrently on separate logical CPUs. Results exclude text prep, Lambda service startup and R2 network time. [Raw measurements](evidence/piper-daily-brief.jsonl)

The image runner uses rootless Docker without cgroup enforcement. The requested 512 MiB / 0.29 vCPU container exposed the host's 16 GiB and four-CPU cgroup. An independent watchdog therefore pins the worker to one CPU, lets it run for 29 ms out of each 100 ms, and stops it if sampled worker plus watchdog RSS exceeds 512 MiB. Worker high-water RSS is logged separately. This approximates Lambda's published CPU share at 512 MiB. It does not measure a Lambda-wide memory ceiling, page-cache accounting, R2 buffers or actual service startup. [AWS CPU and memory limits](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)

## Deployment package

The existing Makefile produced 83,957,723 bytes (80.07 MiB) of app/dependencies. The CPU Piper overlay brought it to 246,673,768 bytes (235.25 MiB) before the voice. Cori Medium, config and card add 63,229,509 bytes (60.30 MiB). The tested ZIP contains **309,903,277 bytes (295.55 MiB) uncompressed** and **168,242,746 bytes (160.45 MiB) compressed**. The uncompressed limit is exceeded by 45.55 MiB even using WAV with no encoder. Direct upload also exceeds 50 MB. Uploading through S3 does not lift the uncompressed ceiling. The package uses the existing ZIP build and an import-only Piper overlay. [Makefile](../../Makefile) · [AWS ZIP limits](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)

## British English voices and rights

| Voice | Same short audition fixture | Training and license |
| --- | --- | --- |
| **Cori Medium** | 43.90 s audio, 5.49 s to generate cold on one full host CPU. The main benchmark voice. | British English RP. Fine-tuned from the from-scratch Hi-Fi TTS reader 92 model, using the same Cori Samuel recordings. Both stages use CC BY 4.0. Credit Cori Samuel, Hi-Fi TTS/NVIDIA and the dataset paper. [Voice card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/cori/medium/MODEL_CARD) · [Base card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_US/hifi_tts_92/medium/MODEL_CARD) · [Hi-Fi TTS](https://www.openslr.org/109/) |
| **Cori High** | 44.01 s audio, 31.99 s generation. Same reader, larger model. | Trained from scratch on Cori Samuel's LibriVox recordings. The pinned card identifies them as public domain. Retain the card and identify the reader and trainer. [Voice card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/cori/high/MODEL_CARD) · [Trainer notes](https://brycebeattie.com/files/tts/) |
| **Alba Medium** | 48.89 s audio, 6.55 s generation. Slower Scottish English reading of the same script. | The pinned retrain uses CC BY 4.0 Alba data and the CC BY 4.0 Hi-Fi TTS reader 92 base. The old PR #10 revision had a different lineage. Credit both sources. [Voice card](https://huggingface.co/rhasspy/piper-voices/blob/a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/alba/medium/MODEL_CARD) · [Alba dataset](https://datashare.ed.ac.uk/handle/10283/3270) |

The shared script has names, currencies, percentages, acronyms and a question. All produced valid audio and private MP3 audition copies. Cori Medium is the first audition choice for an RP voice at lower compute cost. Alba gives a slower cadence and a different accent. Pronunciation and naturalness still need a human listening pass on the Samsung device. The private samples are delivered in chat.

Piper 1.9.0 is GPL-3.0-or-later. ONNX Runtime and eSpeak NG have separate notices. GPL generally covers the code rather than the speech generated by running it. Piper grants no separate rights over the voice weights. The pinned dataset chains avoid known noncommercial or resulting-speech restrictions. The cards do not resolve whether dataset obligations extend to weights or speech. Keep the cards, corpus credits and code notices, and clear model redistribution and corresponding-source obligations before shipping an engine or voice to users. No weights, audio or binaries are committed. [Piper engine](https://github.com/OHF-Voice/piper1-gpl/tree/v1.9.0) · [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md) · [Piper training chains](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md) · [GNU on generated output](https://www.gnu.org/licenses/gpl-faq.html#GPLOutput)

## R2 cache, playback and cost

All three cold runs passed the cache probe with real model-produced WAV bytes. It wrote each chunk with audio/wav, published the manifest last, returned byte-identical content through the authenticated Lambda proxy route, and returned 401 without credentials and 404 for an unavailable saved brief. The largest cold WAV was 3,316,326 bytes, or 4,421,958 bytes after the Lambda base64/JSON envelope, below 6 MiB. The largest warm WAV was 3,326,566 bytes, which also fits by encoded size. These chunks exceed the earlier provisional 1 MiB raw planning target. Chromium 156 decoded the largest cold chunk and its HTML Audio playback clock advanced. The existing frontend suite passed all 11 player/fallback tests. Samsung and live R2 were outside this check.

The cache probe uses the real Lambda handler, cache and authenticated route with an in-memory R2-compatible object store. Existing playback uses independent Blob URLs and HTML Audio, with built-in device speech as fallback. Preserve private cache access and the seven-day retention window. No AWS or R2 service was contacted. [Cache](../../app/services/brief_audio.py#L451) · [Route](../../app/routes/tts.py#L82) · [Player](../../app/static/app.js#L673) · [Retention](../../docs/daily-brief-retention.md)

Assuming 31 existing prepare invocations per month, 512 MiB x86 on-demand in Ohio, the two cold timings model approximately 2,898–3,077 GB-seconds of added synthesis compute, or **$0.048–$0.051/month gross** at $0.0000166667 per GB-second. With 20% repeated work, the compute estimate is **$0.058–$0.062/month gross**. The estimate covers synthesis time. Playback duration and R2 latency are excluded. A hard 300-second attempt every day would be 4,650 GB-seconds, or about $0.078 gross. A complete 8,668-character WAV day is about 25 MB, so seven copies use about 175 MB before cleanup lag. One upload and one full play per day would move up to 1.55 GB/month outbound from AWS across R2 uploads and playback, before overhead and replays. At ten chunks plus one manifest, model 341 R2 PUTs, 651 R2 GETs including repeated manifest lookups, and 341 new playback HTTP calls per month before status polling, cleanup, and retries. R2 Standard includes 10 GB-month, 1M Class A, 10M Class B and free R2 egress. AWS compute, AWS requests, AWS internet transfer and R2 are account-shared, and actual headroom was not checked. [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [AWS internet transfer pricing](https://aws.amazon.com/ec2/pricing/on-demand/#Data_Transfer) · [R2 pricing](https://developers.cloudflare.com/r2/pricing/)

## Samsung on-device path

**Feasible for a PWA prototype. Samsung performance remains unverified.** The installed Daily Brief is a PWA using Web Speech. The repository has no native Android target. An app-controlled Web Worker could phonemize locally, run a Piper-compatible ONNX model with WASM SIMD and queue chunks through the existing player. Start single-threaded. WASM threading also needs cross-origin isolation and browser support. Confirm phoneme alignment with the pinned model, especially with Sherpa v2, which separates phonemization from inference. [PWA registration](../../app/static/app.js#L120) · [Sherpa WASM build](https://k2-fsa.github.io/sherpa/onnx/tts/wasm/build.html) · [Sherpa v2 phonemizer](https://k2-fsa.github.io/sherpa/onnx/faqs/update-v1.x-to-v2.x-espeak-ng.html) · [ONNX Web flags](https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html)

Cori Medium needs 60.30 MiB for its voice, config and card before the WASM runtime and phonemizer. Use an opt-in, versioned and hash-checked Wi-Fi download. Check storage, request persistence where supported, and handle eviction and removal. With the assets and selected brief on the phone, new audio can be generated in airplane mode with no cloud inference or always-on PC. Keep built-in device reading available. [Browser storage and eviction](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria)

An ARM64 Android wrapper could also own a native engine and stream PCM. Piper Kotlin and Sherpa have Android examples. An APK would require a new signed native target, a review of GPL/source and model-distribution obligations, and native ABI and page-size checks. [Piper Kotlin](https://github.com/piper-tts-apps/piper-kotlin) · [Sherpa Android example](https://github.com/k2-fsa/sherpa-onnx/tree/master/android/SherpaOnnxTts) · [Android page sizes](https://developer.android.com/guide/practices/page-sizes)

On the actual Samsung, test both exact fixtures in airplane mode after download. Measure download and storage, cold/warm first speech, playback gaps, real-time factor, memory, heat and battery. Verify stop/resume, names and tickers, eviction recovery, fallback, and seven-day locally stored brief/audio cleanup. Proposed UX targets are first speech within 3 seconds warm or 8 seconds cold, real-time factor below 1 and no audible gaps caused by synthesis. This qualification did not run an APK, a WASM prototype or Samsung hardware.

## Reproduction

From the repository root, use a fresh directory outside the checkout. The inputs are pinned below. Keep the Docker container offline during all benchmark and cache runs.

```bash
piper_work="$(mktemp -d)"
mkdir -p "$piper_work"/{base,assets,runs}
make build-AssistantFunction ARTIFACTS_DIR="$piper_work/base"
cp -a "$piper_work/base" "$piper_work/full"
python3 -m pip install --no-compile --no-deps --require-hashes --only-binary=:all: \
    --platform manylinux2014_x86_64 --implementation cp --python-version 3.11 \
    --target "$piper_work/full" -r benchmarks/kokoro/requirements-piper.txt

voices_rev=a6a610ca99eea18a5730d7db5b46ad129b80d5ac
voices_url="https://huggingface.co/rhasspy/piper-voices/resolve/$voices_rev/en/en_GB"
for spec in cori/medium cori/high alba/medium; do
    voice="en_GB-${spec%/*}-${spec#*/}"
    mkdir -p "$piper_work/assets/$voice"
    for file in MODEL_CARD "$voice.onnx" "$voice.onnx.json"; do
        curl -fsSL "$voices_url/$spec/$file" -o "$piper_work/assets/$voice/$file"
    done
done
(cd "$piper_work/assets" && sha256sum -c "$OLDPWD/benchmarks/kokoro/piper-voices.sha256")
image=public.ecr.aws/lambda/python@sha256:063915278211f0558fdd2f5ea21e3431596af7a3e1e113684b61159500e3239c
docker pull --platform linux/amd64 "$image"

run_piper() {
    docker run --rm --platform linux/amd64 --network none \
        -e PYTHONPATH=/var/task -e AWS_EC2_METADATA_DISABLED=true \
        -v "$piper_work/full:/var/task:ro" -v "$PWD/benchmarks/kokoro:/bench:ro" \
        -v "$piper_work/assets:/assets:ro" -v "$piper_work/runs:/out" \
        --entrypoint /var/lang/bin/python3.11 "$image" "$@"
}
run_piper /bench/benchmark_piper.py 8031 --assets /assets --out /out/8031
run_piper /bench/benchmark_piper.py 8668 --assets /assets --out /out/8668
run_piper /bench/benchmark_piper.py 10000 --assets /assets --out /out/10000 --warm-runs 0
run_piper /bench/check_piper_cache.py /bench/fixtures/piper-8668.json /out/8668/cold

for voice in en_GB-cori-medium en_GB-cori-high en_GB-alba-medium; do
    run_piper /bench/benchmark_piper.py audition --voice "$voice" --assets /assets \
        --out "/out/$voice" --cpu-share 1 --warm-runs 0
done
```

For the ZIP measurement, add the three files from the selected voice folder under the deployment directory's voices folder and archive the application tree. Sum the ZIP entries' uncompressed byte sizes. The original app Makefile has unpinned dependencies, so exact app size will vary. The added Piper wheels and voice inputs are hash-pinned. The benchmark's WAV timing excludes the MP3 conversion used only to make the private audition clips easier to play.
