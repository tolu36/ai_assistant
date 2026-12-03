"""Measure one synthetic case in a fresh Linux process, then reuse its CPU session."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
from time import perf_counter
import wave


HERE = Path(__file__).resolve().parent
FIXTURES = {"3k": "brief-3k.txt", "10k": "brief-10k.txt", "20k": "brief-20k.txt",
            "voice": "voice-check.txt"}
VOICES = {"af_heart": "en-us", "bf_emma": "en-gb", "bm_george": "en-gb"}
MODEL = "kokoro-v1.0.int8.onnx"
VOICE_PACK = "voices-v1.0.bin"


def verify_assets(directory):
    report = {}
    for line in (HERE / "assets.sha256").read_text(encoding="utf-8").splitlines():
        expected, name = line.split()
        path = directory / name
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {name}: {actual}")
        report[name] = {"sha256": actual, "bytes": path.stat().st_size}
    return report


def peak_rss_mib():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=FIXTURES)
    parser.add_argument("--assets", type=Path, default=HERE / "assets")
    parser.add_argument("--out", type=Path, default=HERE / "out")
    parser.add_argument("--voice", choices=VOICES, default="af_heart")
    parser.add_argument("--warm-runs", type=int, default=2)
    args = parser.parse_args()
    if args.warm_runs < 0:
        parser.error("--warm-runs must be nonnegative")
    if platform.system() != "Linux":
        parser.error("Linux is required for comparable ru_maxrss units")
    # This reads the model before timing, so the cold run measures a new process
    # and session with assets already on disk and potentially in the page cache.
    artifacts = verify_assets(args.assets)
    fixture = HERE / "fixtures" / FIXTURES[args.case]
    payload = fixture.read_bytes()
    paragraphs = payload.decode("utf-8").strip().split("\n\n")
    text = "\n\n".join(paragraphs)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"

    started = perf_counter()
    import numpy as np
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    imported = perf_counter()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(
        str(args.assets / MODEL), sess_options=options, providers=["CPUExecutionProvider"]
    )
    engine = Kokoro.from_session(session, str(args.assets / VOICE_PACK))
    ready = perf_counter()
    language = VOICES[args.voice]
    print(json.dumps({
        "kind": "setup", "case": args.case, "characters": len(text),
        "paragraphs": len(paragraphs), "fixture_sha256": hashlib.sha256(payload).hexdigest(),
        "voice": args.voice, "language": language, "artifacts": artifacts,
        "python": platform.python_version(), "machine": platform.machine(),
        "platform": platform.platform(), "libc": list(platform.libc_ver()),
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "providers": session.get_providers(), "ort_threads": 1, "speed": 1.0,
        "imports_s": round(imported - started, 4), "session_s": round(ready - imported, 4),
        "peak_rss_mib": round(peak_rss_mib(), 2),
    }), flush=True)

    for index in range(1 + args.warm_runs):
        phase = "cold" if index == 0 else f"warm-{index}"
        output = args.out / f"{args.case}-{args.voice}-{phase}.wav"
        temporary = output.with_suffix(".wav.part")
        frames = 0
        inference_s = 0
        run_started = perf_counter()
        try:
            with wave.open(str(temporary), "wb") as wav:
                wav.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
                for paragraph in paragraphs:
                    chunk_started = perf_counter()
                    samples, sample_rate = engine.create(paragraph, voice=args.voice, lang=language)
                    inference_s += perf_counter() - chunk_started
                    if sample_rate != 24_000 or not samples.size or not np.isfinite(samples).all():
                        raise ValueError("Invalid model output")
                    if frames:
                        wav.writeframesraw(bytes(2 * 6000))
                        frames += 6000
                    pcm = np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2")
                    wav.writeframesraw(pcm.tobytes())
                    frames += pcm.size
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)

        complete = perf_counter()
        duration = frames / 24_000
        print(json.dumps({
            "kind": "measurement", "case": args.case, "voice": args.voice, "phase": phase,
            "inference_s": round(inference_s, 4),
            "render_s": round(complete - run_started, 4),
            "total_s": round(complete - (started if index == 0 else run_started), 4),
            "peak_rss_mib": round(peak_rss_mib(), 2),
            "sample_rate_hz": 24_000, "audio_s": round(duration, 4),
            "wav_bytes": output.stat().st_size,
            "rtf": round(inference_s / duration, 5),
            "total_rtf": round((complete - (started if index == 0 else run_started)) / duration, 5),
        }), flush=True)


if __name__ == "__main__":
    main()
