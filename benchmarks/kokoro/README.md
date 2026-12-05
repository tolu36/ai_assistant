# Kokoro-82M CPU benchmark

[Issue #4](https://github.com/tolu36/ai_assistant/issues/4) · [Roadmap](https://github.com/tolu36/ai_assistant/issues/1) · [Lead dispatch](https://github.com/tolu36/ai_assistant/issues/4#issuecomment-7389833953)

This isolated benchmark reads committed synthetic text and writes mono 24 kHz PCM WAV files locally. It uses the CPU ONNX execution provider without a GPU, PyTorch, a hosted TTS API or an audio encoder. See [the decision and measurements](RESULTS.md).

## Reproduce on Linux x86_64

Use CPython 3.12 in a fresh virtual environment and a Linux distribution compatible with the ONNX Runtime wheel (`manylinux_2_27` / `manylinux_2_28`). The lock file pins every Python dependency and its allowed PyPI archive hashes. Run from the repository root.

```bash
cd benchmarks/kokoro
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
.venv/bin/python -m pip check

mkdir -p assets out
release=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
curl --fail --show-error --location "$release/kokoro-v1.0.int8.onnx" -o assets/kokoro-v1.0.int8.onnx
curl --fail --show-error --location "$release/voices-v1.0.bin" -o assets/voices-v1.0.bin
(cd assets && sha256sum --check ../assets.sha256)

set -o pipefail
for case in 3k 10k 20k; do
    .venv/bin/python benchmark.py "$case" | tee "out/$case.jsonl" || break
done

for voice in af_heart bf_emma bm_george; do
    .venv/bin/python benchmark.py voice --voice "$voice" --warm-runs 0 |
        tee "out/$voice.jsonl" || break
done
```

The assets are hash-checked again by the harness before each process's timed region. Timing defaults to one inference thread and two warm repetitions per brief. Prefix the Python command with `taskset -c N` to pin a single logical CPU, choosing an ID from `taskset -pc $$`. The 10k and 20k cases can run for several minutes per pass. For a deadline-only check, prefix a fresh run with `timeout 300s` and set `--warm-runs 0`; an exit status of 124 records a cutoff, and a leftover `.wav.part` is incomplete. A valid WAV has the `.wav` suffix and a completed measurement record.

Each fixture uses a prefix of the same fictional brief corpus, ending at a paragraph boundary. Longer cases add varied synthetic items in a recurring editorial structure. The character count includes paragraph separators and excludes the file's final newline. Each paragraph is sent to Kokoro's own phoneme batching, and the harness inserts 250 ms between paragraphs. WAV samples are written incrementally so the benchmark does not hold the entire brief in memory. The benchmark offers one US voice and two British voices for repeatable comparison.

- `imports_s` times NumPy, ONNX Runtime and Kokoro imports. `session_s` covers ONNX session and tokenizer/voice initialization.
- `inference_s` includes phonemization and model calls. `render_s` adds sample validation, PCM conversion, file writes and publication. Cold `total_s` also includes imports and session initialization. The benchmark verifies model hashes before timing, so a cold run starts with a fresh Python process and session with assets already on disk and potentially in page cache. It excludes OS/Python interpreter startup, Lambda bootstrap, asset downloads, application startup, uploads and MP3 encoding.
- `peak_rss_mib` is the Linux process high-water mark at each checkpoint, cumulative within a process. Later warm records include the cold run's peak. `rtf` is inference seconds divided by audio seconds, where 1.0 is real time. `total_rtf` uses total elapsed time instead.

For a size comparison with the existing MP3 format, optionally encode completed cold WAV files with system FFmpeg. FFmpeg is outside the pinned inference environment.

```bash
for case in 3k 10k 20k; do
    time ffmpeg -hide_banner -loglevel error -n -i "out/$case-af_heart-cold.wav" \
        -codec:a libmp3lame -b:a 48k "out/$case-af_heart-cold.mp3"
done
wc -c out/*-cold.{wav,mp3}
```

To reproduce the unpacked package count and compressed ZIP size, build a clean target directory using the same lock file. The numbers cover the inference stack and model/voice assets.

```bash
package=$(mktemp -d)
.venv/bin/python -m pip install --only-binary=:all: --require-hashes --no-compile \
    -r requirements.txt --target "$package/code"
cp assets/kokoro-v1.0.int8.onnx assets/voices-v1.0.bin "$package/code/"
.venv/bin/python - "$package" <<'PY'
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(sys.argv[1]) / "code"
paths = sorted(p for p in root.rglob("*") if p.is_file())
archive = root.parent / "kokoro.zip"
with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zipped:
    for path in paths:
        zipped.write(path, path.relative_to(root))
print("files:", len(paths), "unzipped bytes:", sum(p.stat().st_size for p in paths),
      "zip bytes:", archive.stat().st_size)
PY
```

## Artifacts, support and licensing

| Artifact in the ONNX publisher's `model-files-v1.0` release | Size |
| --- | ---: |
| FP32 ONNX | 325,532,387 B (310.5 MiB) |
| CPU FP16 ONNX | 177,464,787 B (169.2 MiB) |
| **INT8 ONNX, benchmarked** | **92,361,271 B (88.1 MiB)** |
| **54-voice NumPy bundle, benchmarked** | **28,214,398 B (26.9 MiB)** |

The benchmark uses the smaller original v1.0 release. The publisher's newer export also called `kokoro-v1.0.int8.onnx` is 114,119,327 bytes and has a different hash and graph contract. [Original ONNX release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0), [newer ONNX export](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1), [pinned asset hashes](assets.sha256).

- The ONNX publisher documents the wrapper as **MIT** and the Kokoro model as **Apache-2.0**. The upstream voice embeddings, including `af_heart`, `bf_emma`, and `bm_george`, are published in the same Apache-2.0 model repository. The converted voice bundle has no separate license declaration in the ONNX release. This evaluation relies on that upstream grant and the documented provenance, and keeps all binaries out of Git. For any redistribution, preserve upstream license and attribution material, review the converted bundle's provenance, and retain the upstream model card's CC BY training-data credits. The selected English voices have no separate restrictions listed in the upstream voice card. [ONNX wrapper license](https://github.com/thewh1teagle/kokoro-onnx#license), [pinned upstream model card and attribution](https://huggingface.co/hexgrad/Kokoro-82M/blob/f3ff3571791e39611d31c381e3a41a3af07b4987/README.md), [pinned voice card](https://huggingface.co/hexgrad/Kokoro-82M/blob/f3ff3571791e39611d31c381e3a41a3af07b4987/VOICES.md), [pinned voice files](https://huggingface.co/hexgrad/Kokoro-82M/tree/f3ff3571791e39611d31c381e3a41a3af07b4987/voices).
- The tested stack is `kokoro-onnx 0.6.1` (MIT), `onnxruntime 1.23.2` (MIT with third-party notices), `numpy 2.2.6` (BSD-3-Clause with bundled third-party notices), `phonemizer 3.4.0` (GPL-3.0-or-later) and `espeakng-loader 0.2.4` (MIT loader bundling GPL-3.0-or-later eSpeak NG code/data). Personal local use is distinct from distributing an integrated package. Review dependency and source/notice obligations before distributing any container or ZIP. [Wrapper](https://pypi.org/project/kokoro-onnx/0.6.1/), [ONNX Runtime](https://github.com/microsoft/onnxruntime/tree/v1.23.2), [NumPy](https://github.com/numpy/numpy/blob/v2.2.6/LICENSE.txt), [Phonemizer license](https://github.com/bootphon/phonemizer/blob/master/LICENSE), [loader license](https://github.com/thewh1teagle/espeakng-loader/blob/main/LICENSE), [eSpeak NG licensing](https://github.com/espeak-ng/espeak-ng#license-information).
- The pack contains 20 US English voices, 8 British English, 5 Japanese, 8 Mandarin Chinese, 3 Spanish, 1 French, 4 Hindi, 2 Italian and 3 Brazilian Portuguese. Only `en-us` and `en-gb` via eSpeak NG are exercised here. Voice availability does not establish usable grapheme-to-phoneme coverage or voice quality in another language. The upstream Python pipeline uses Misaki with language-specific support and explicitly warns about thin non-English coverage. [Voice card](https://huggingface.co/hexgrad/Kokoro-82M/blob/f3ff3571791e39611d31c381e3a41a3af07b4987/VOICES.md), [Misaki](https://github.com/hexgrad/misaki).

## Local AL2023 compatibility check

To check the native dependencies on AL2023 without AWS, use the package directory above with the same public Python 3.12 Lambda base image used in this evaluation. The container runs the benchmark directly with networking disabled.

```bash
image=public.ecr.aws/lambda/python@sha256:f7d432007df1f8c1091c66b21e8ce3983820b1b753ab725b625b292ddfbd1965
docker run --rm --platform linux/amd64 --network none \
    --entrypoint /var/lang/bin/python3.12 -e PYTHONPATH=/deps -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD:/benchmark:ro" -v "$package/code:/deps:ro" -v "$PWD/out:/out" \
    "$image" /benchmark/benchmark.py 3k --warm-runs 0 --assets /deps --out /out/al2023
```

For a local resource-limit experiment, use Docker with working cgroups before adding `--memory 512m --memory-swap 512m --cpus 0.29`. From inside the container, verify `memory.max` is 536870912 and `cpu.max` is 29000 / 100000 (or an equivalent period and quota). An inspected Docker configuration alone does not establish effective limits.

For the complete Daily Brief follow-up using the pinned Piper runtime, see [Piper feasibility](PIPER.md).
