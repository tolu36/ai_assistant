"""Benchmark Piper with cached assets and the real Daily Brief app imported."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
from time import monotonic, process_time, sleep
import wave

from benchmark import peak_rss_mib


HERE = Path(__file__).resolve().parent
VOICES = ("en_GB-cori-medium", "en_GB-cori-high", "en_GB-alba-medium")
CASES = ("8031", "8668", "10000", "audition")


def log(**fields):
    print(json.dumps(fields), flush=True)


def verify_voice(model):
    folder = model.parent
    for line in (HERE / "piper-voices.sha256").read_text().splitlines():
        expected, name = line.split()
        path = folder.parent / name
        if path.parent != folder:
            continue
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch: {path.name}")


def run(args):
    started = monotonic()
    cpu_started = process_time()
    import app.aws_lambda  # noqa: F401
    from app.services.brief_audio import SECTION_ORDER, split_speech_text
    import onnxruntime as ort
    from piper_tts import PiperVoice
    from piper_tts.config import PiperConfig, SynthesisConfig

    imported = monotonic()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    config = PiperConfig.from_dict(json.loads(Path(f"{args.model}.json").read_text()))
    engine = PiperVoice(
        ort.InferenceSession(str(args.model), sess_options=options, providers=["CPUExecutionProvider"]),
        config,
    )
    ready = monotonic()
    if args.case == "audition":
        sample = (HERE / "fixtures/voice-check.txt").read_text().strip()
        sections = {"audition": sample}
    else:
        fixture = HERE / "fixtures" / f"piper-{args.case}.json"
        sections = json.loads(fixture.read_text())
        assert tuple(sections) == SECTION_ORDER
        assert sum(map(len, sections.values())) == int(args.case)

    chunks = {
        key: split_speech_text(text, 1100) for key, text in sections.items()
    }
    assert all(0 < len(text) <= 1100 for texts in chunks.values() for text in texts)
    log(kind="setup", case=args.case, voice=args.voice, libc=platform.libc_ver(),
        python=platform.python_version(), ort=ort.__version__, affinity=sorted(os.sched_getaffinity(0)),
        section_chars={key: len(text) for key, text in sections.items()},
        submitted_chars=sum(len(text) for texts in chunks.values() for text in texts),
        imports_s=round(imported - started, 3), session_s=round(ready - imported, 3),
        rss_mib=round(peak_rss_mib(), 2))
    synth = SynthesisConfig(sentence_silence=0.15)
    for index in range(1 + args.warm_runs):
        phase = f"warm-{index}" if index else "cold"
        folder = args.out / phase
        folder.mkdir(parents=True, exist_ok=True)
        run_started = monotonic() if index else started
        run_cpu_started = process_time() if index else cpu_started
        audio_s = total_bytes = largest = count = 0
        for section, texts in chunks.items():
            for number, text in enumerate(texts, 1):
                output = folder / f"{section}-{number:03d}.wav"
                with wave.open(str(output), "wb") as wav:
                    engine.synthesize_wav(text, wav, syn_config=synth)
                with wave.open(str(output), "rb") as wav:
                    assert wav.getnchannels() == 1 and wav.getsampwidth() == 2 and wav.getnframes()
                    audio_s += wav.getnframes() / wav.getframerate()
                size = output.stat().st_size
                largest = max(largest, size)
                total_bytes += size
                count += 1
        wall_s = monotonic() - run_started
        log(kind="measurement", case=args.case, voice=args.voice, phase=phase,
            wall_s=round(wall_s, 3), cpu_s=round(process_time() - run_cpu_started, 3),
            peak_rss_mib=round(peak_rss_mib(), 2), sample_rate_hz=config.sample_rate,
            audio_s=round(audio_s, 3), wav_bytes=total_bytes, largest_chunk_bytes=largest,
            chunks=count, rtf=round(wall_s / audio_s, 4))


def read_rss(pid):
    status = Path(f"/proc/{pid}/status")
    try:
        lines = status.read_text().splitlines()
    except FileNotFoundError:
        return 0
    return next((int(line.split()[1]) for line in lines if line.startswith("VmRSS:")), 0)


def supervise(args):
    verify_voice(args.model)
    # Run one worker on a single logical CPU for 29 ms of each 100 ms period.
    # This is a CPU duty-cycle approximation. The RSS watchdog is not a cgroup.
    cpu = min(os.sched_getaffinity(0)) if args.cpu is None else args.cpu
    os.sched_setaffinity(0, {cpu})
    env = os.environ | {
        "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "AWS_EC2_METADATA_DISABLED": "true", "PYTHONDONTWRITEBYTECODE": "1",
    }
    cmd = [sys.executable, __file__, args.case, "--voice", args.voice, "--assets",
           str(args.assets), "--out", str(args.out), "--warm-runs", str(args.warm_runs),
           "--worker"]
    started = monotonic()
    process = subprocess.Popen(cmd, env=env)
    rss_max = 0
    stop_reason = None
    try:
        while process.poll() is None:
            sleep(0.1 * args.cpu_share)
            process.send_signal(signal.SIGSTOP)
            rss_max = max(rss_max, read_rss(process.pid))
            if rss_max + read_rss(os.getpid()) > 512 * 1024:
                stop_reason = "RSS watchdog exceeded 512 MiB including supervisor"
                break
            if monotonic() - started >= args.deadline:
                stop_reason = "wall-clock watchdog expired"
                break
            sleep(0.1 * (1 - args.cpu_share))
            process.send_signal(signal.SIGCONT)
    finally:
        if process.poll() is None:
            process.kill()
        result = process.wait()
    log(kind="watchdog", case=args.case, voice=args.voice, cpu=cpu, cpu_share=args.cpu_share,
        worker_sampled_peak_mib=round(rss_max / 1024, 2),
        supervisor_rss_mib=round(read_rss(os.getpid()) / 1024, 2),
        exit=result, reason=stop_reason)
    return result


def main():
    limits = argparse.ArgumentParser(description=__doc__)
    limits.add_argument("case", choices=CASES)
    limits.add_argument("--voice", choices=VOICES, default=VOICES[0])
    limits.add_argument("--assets", type=Path, required=True)
    limits.add_argument("--out", type=Path, required=True)
    limits.add_argument("--warm-runs", type=int, default=1)
    limits.add_argument("--cpu", type=int)
    limits.add_argument("--cpu-share", type=float, default=0.29)
    limits.add_argument("--deadline", type=float, default=600)
    limits.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = limits.parse_args()
    if not 0 < args.cpu_share <= 1 or args.warm_runs < 0 or args.deadline <= 0:
        limits.error("CPU share must be in (0, 1], warm runs nonnegative, deadline positive")
    args.model = args.assets / args.voice / f"{args.voice}.onnx"
    if args.worker:
        run(args)
        return 0
    return supervise(args)


if __name__ == "__main__":
    raise SystemExit(main())
