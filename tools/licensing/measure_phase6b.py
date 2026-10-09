"""Offline synthetic-payload and staged-model measurements; never records model keys."""

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from licensing.tools.build_integrity import build_integrity
from licensing.tools.encrypt_models import encrypt_models
from src import build_info
from src.generic import model_assets
from src.licensing.integrity import INTEGRITY_PATH, verify_payload, verify_runner
from tests.release_helpers import signed


def elapsed(call):
    start = time.perf_counter()
    result = call()
    return (time.perf_counter() - start) * 1000, result


def measure(folder):
    root = folder / "payload"
    root.mkdir()
    block = bytes(range(256)) * 16384  # 4 MiB; 100 files = 400 MiB.
    for index in range(100):
        (root / f"native-{index:03}.dll").write_bytes(block)
    (root / "CRATORRunner.exe").write_bytes(block)
    ui = root / "CRATOR_Files/ui/assets"
    ui.mkdir(parents=True)
    for index in range(500):
        (ui / f"asset-{index:03}.js").write_bytes(b"/* TEST UI */" * 128)
    manifest = build_integrity(root, "2.0.0", "TEST-measure", "test-rel-a")
    raw, signature = signed(json.loads(manifest.read_bytes()))
    manifest.write_bytes(raw)
    (root / (INTEGRITY_PATH + ".sig")).write_bytes(signature)
    os.environ["CRATOR_RELEASE_TEST_KEYS"] = "1"
    timings = []
    for _ in range(6):
        duration, result = elapsed(lambda: verify_payload(root))
        assert result.ok
        timings.append(duration)
    runner_ms, result = elapsed(lambda: verify_runner(root, root / "CRATORRunner.exe"))
    assert result.ok
    inventory = json.loads(manifest.read_bytes())["files"]
    report = {
        "integrity": {"files": len(inventory), "bytes": sum(item["size"] for item in inventory),
                      "first_ms": timings[0], "warm_ms": timings[1:], "warm_median_ms": statistics.median(timings[1:]),
                      "runner_self_ms": runner_ms},
        "cache_note": "First pass follows inventory creation/signing and is cache-populated; cold cache was not forced.",
        "models": [],
    }
    models = folder / "models"
    shutil.copytree(REPO / "src/generic/models", models)
    build_info.BUILD_ID = "TEST-measure"
    build_info.MODEL_KEY = encrypt_models(models, folder, build_info.BUILD_ID)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    import base64

    cipher = AESGCM(base64.b64decode(build_info.MODEL_KEY))
    for encrypted in sorted(models.rglob("*.onnx.enc")):
        plain = Path(str(encrypted)[:-4])
        name = plain.relative_to(models).as_posix()
        raw = encrypted.read_bytes()
        nonce, ciphertext = raw[9:21], raw[21:]
        aad = model_assets.model_aad(build_info.BUILD_ID, name)
        decrypt_ms = []
        load_ms = []
        for _ in range(7):
            duration, _ = elapsed(lambda: cipher.decrypt(nonce, ciphertext, aad))
            decrypt_ms.append(duration)
            model_assets._DECRYPTED.clear()
            duration, decrypted = elapsed(lambda: model_assets.load_model_bytes(plain, relative_name=name))
            load_ms.append(duration)
        report["models"].append({"name": name, "bytes": len(decrypted),
                                  "decrypt_median_ms": statistics.median(decrypt_ms),
                                  "read_decrypt_median_ms": statistics.median(load_ms)})
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    work = REPO / "agent_work"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="TEST-phase6b-", dir=work) as folder:
        report = measure(Path(folder))
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
