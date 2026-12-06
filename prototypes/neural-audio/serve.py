"""Loopback-only development overlay for the existing Daily Brief PWA."""

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ASSETS = HERE / ".assets"
VERSION = "cori-medium-v1"
VOICE = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
         "a6a610ca99eea18a5730d7db5b46ad129b80d5ac/en/en_GB/cori/medium/en_GB-cori-medium.onnx")
BENCHMARK = "5161fa3ce76c83f25be75af5419b9fe814be2f04"
DOWNLOADS = {
    "cori.onnx": (VOICE, "2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995"),
    "cori.onnx.json": (VOICE + ".json", "7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac"),
    "ort.tgz": ("https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz",
                "e293551f9d36d003e293d0f2937fee7b3dfdcef76d71d1449b55e2d4157c7aea"),
    "piper.tgz": ("https://registry.npmjs.org/@diffusionstudio/piper-wasm/-/piper-wasm-1.0.0.tgz",
                  "e5be7f15b3ec42b09fca3616db2ce3e2cf83faacc9c291c400ccf48a9d85c803"),
}
ARCHIVES = {
    "ort.tgz": ("dist", ("ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm")),
    "piper.tgz": ("build", ("piper_phonemize.js", "piper_phonemize.wasm", "piper_phonemize.data")),
}
FIXTURES = {
    "piper-8031.json": "50912b2c5189525cefbf4caa26d0de4c6f94d8a4773bdde4d24628dc2cdfc529",
    "piper-8668.json": "01ae2dd2e5e6d9b0b7c2f08f4ae488581d2c5c683e8f56dcd23ed70d1d7ee207",
}
JSON_STUBS = {
    "/brief/morning": {},
    "/brief/history": [],
    "/notifications/status": {},
    "/preferences": {},
    "/status": {},
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected, label):
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch for {label}")
    return data


def prepare(download_dir):
    files = {}
    for name, (url, expected) in DOWNLOADS.items():
        print(f"Verifying {name}", flush=True)
        if download_dir:
            source = (download_dir / name).read_bytes()
        else:
            with urlopen(url, timeout=90) as response:
                source = response.read(100_000_000)
        checked(source, expected, name)
        if name in ARCHIVES:
            folder, members = ARCHIVES[name]
            with tarfile.open(fileobj=io.BytesIO(source), mode="r:gz") as archive:
                for member in members:
                    with archive.extractfile(f"package/{folder}/{member}") as stream:
                        files[member] = stream.read()
        else:
            files[name] = source

    for name, expected in FIXTURES.items():
        data = subprocess.check_output(
            ["git", "show", f"{BENCHMARK}:benchmarks/kokoro/fixtures/{name}"], cwd=ROOT
        )
        files[name] = checked(data, expected, name)

    ASSETS.mkdir(exist_ok=True)
    for name, data in files.items():
        (ASSETS / name).write_bytes(data)
    index = {
        name: {"bytes": len(data), "sha256": digest(data)}
        for name, data in sorted(files.items())
    }
    temp = ASSETS / "manifest.tmp"
    temp.write_text(json.dumps({"version": VERSION, "files": index}), encoding="utf-8")
    temp.replace(ASSETS / "manifest.json")
    print(f"{VERSION}: {sum(info['bytes'] for info in index.values()):,} bytes ready.")


class PrototypeHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def log_message(self, *_args):
        pass

    def end_headers(self):
        # Only this loopback prototype origin is isolated. The deployed PWA does not use this handler.
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
                         "worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def respond(self, data, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
            html = html.replace("</body>", '<script src="/neural/demo.js"></script></body>')
            self.respond(html.encode(), "text/html; charset=utf-8")
        elif path in JSON_STUBS:
            self.respond(json.dumps(JSON_STUBS[path]).encode(), "application/json")
        else:
            super().do_GET()

    def translate_path(self, raw):
        path = unquote(urlsplit(raw).path)
        if path == "/service-worker.js":
            return str(HERE / "service-worker.js")
        if path == "/manifest.webmanifest":
            return str(ROOT / "app/static/manifest.webmanifest")
        if path in ("/neural/demo.js", "/neural/player.js", "/neural/voice-worker.js"):
            return str(HERE / path.rsplit("/", 1)[1])
        if path == "/neural/manifest.json":
            return str(ASSETS / "manifest.json")
        prefix = f"/neural/{VERSION}/"
        if path.startswith(prefix) and path.removeprefix(prefix) in {
            "cori.onnx", "cori.onnx.json", *FIXTURES,
            *(member for _, members in ARCHIVES.values() for member in members),
        }:
            return str(ASSETS / path.removeprefix(prefix))
        if path.startswith("/static/"):
            static = ROOT / "app/static"
            target = (static / path.removeprefix("/static/")).resolve()
            if target.is_file() and static in target.parents:
                return str(target)
        return os.devnull + "-unmapped"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--download-dir", type=Path, help="Use an existing copy of the four upstream downloads.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.download_dir)
        return
    if not (ASSETS / "manifest.json").is_file():
        parser.error("Run --prepare before starting the prototype.")
    print(f"Local Daily Brief PWA at http://localhost:{args.port}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), PrototypeHandler) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
