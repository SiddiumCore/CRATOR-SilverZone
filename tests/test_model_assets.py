"""Real staged model encryption and byte-identical inference on repository samples."""

import base64
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pytest

from licensing.tools.encrypt_models import encrypt_models
from src import build_info
from src.generic import correction_marks, handwriting_local as hw, icr, model_assets as assets
from tools.write_build_info import main as write_build_info

REPO = Path(__file__).resolve().parents[1]
MODEL_ROOT = REPO / "src/generic/models"


@pytest.fixture(scope="module")
def staged_models(tmp_path_factory):
    stage = tmp_path_factory.mktemp("TEST-model-stage")
    models = stage / "models"
    shutil.copytree(MODEL_ROOT, models)
    key = encrypt_models(models, stage, "TEST-model-build")
    return models, key


@pytest.fixture
def encrypted_models(staged_models, monkeypatch):
    models, key = staged_models
    monkeypatch.setattr(build_info, "MODEL_KEY", key)
    monkeypatch.setattr(build_info, "BUILD_ID", "TEST-model-build")
    return models


@pytest.mark.parametrize("name", list(icr.MODEL_FILES.values()) + ["ppocr/PP-OCRv6_small_rec.onnx", correction_marks.MODEL_NAME])
def test_every_model_round_trips(encrypted_models, name):
    original = MODEL_ROOT / name
    path = encrypted_models / name
    assert not path.exists()
    assert assets.encrypted_path(path).stat().st_size == original.stat().st_size + 37
    assert assets.load_model_bytes(path, relative_name=name) == original.read_bytes()


@pytest.mark.parametrize("model", list(icr.MODEL_FILES))
def test_encrypted_icr_identical_outputs_on_repository_glyphs(encrypted_models, model):
    from tests.test_icr_glyphs_data import load

    images, _ = load()
    glyphs = images[:8]
    if model == "class":
        glyphs = [cv2.resize(image, (64, 32)) for image in glyphs]
    blob = np.asarray(glyphs, dtype=np.float32)[:, None] / 255.0
    plain = icr.BoxedIcr.load(MODEL_ROOT)
    encrypted = icr.BoxedIcr.load(encrypted_models)
    np.testing.assert_array_equal(plain._forward(model, blob, 8), encrypted._forward(model, blob, 8))
    assert plain._net(model) is plain._net(model)
    assert encrypted._net(model) is encrypted._net(model)
    assert plain._net(model) is not encrypted._net(model)


def test_encrypted_ppocr_identical_outputs_on_repository_samples(encrypted_models):
    from tests.test_icr_handwriting_local import _field

    plain = hw.LocalTextReader.load(MODEL_ROOT / "ppocr")
    encrypted = hw.LocalTextReader.load(encrypted_models / "ppocr")
    for text in ("9876543210", "Sunita Sharma", "ravi.kumar12@gmail.com"):
        line = _field(text, box=False)
        prepared = plain._prepare(line)
        width = max(hw.MIN_WIDTH, int(np.ceil(prepared.shape[1] / 32.0) * 32))
        batch = np.zeros((1, 3, hw.REC_HEIGHT, width), np.float32)
        batch[0, :, :, :prepared.shape[1]] = prepared[None]
        a = plain.session.run(None, {plain.input_name: batch})[0]
        b = encrypted.session.run(None, {encrypted.input_name: batch})[0]
        np.testing.assert_array_equal(a, b)
    assert hw.available(encrypted_models / "ppocr") and icr.BoxedIcr.available(encrypted_models)


def test_encrypted_correction_model_identical_outputs(encrypted_models):
    """The correction check's segmenter (ADR-065): the same answer from the plain and the encrypted file."""
    rng = np.random.default_rng(7)
    crop = np.full((120, 400, 3), 236, np.uint8)
    cv2.polylines(crop, [np.array([(40, 30), (60, 70), (80, 30), (100, 70)], np.int32)], False, (150, 40, 30), 3, cv2.LINE_AA)
    crop = np.clip(crop.astype(np.int16) + rng.integers(-3, 4, crop.shape), 0, 255).astype(np.uint8)
    prepared = correction_marks.prepare(None, crop.shape[:2], [])
    x, _ink = correction_marks.model_input(crop, [], prepared)
    plain = correction_marks.load_session(MODEL_ROOT)
    encrypted = correction_marks.load_session(encrypted_models)
    np.testing.assert_array_equal(plain.run(None, {"x": x})[0], encrypted.run(None, {"x": x})[0])
    assert correction_marks.available(encrypted_models)


@pytest.mark.parametrize("attack", ["wrong_key", "flipped_byte", "missing_key", "wrong_build", "renamed"])
def test_bad_encrypted_model_is_a_clear_load_error(encrypted_models, tmp_path, monkeypatch, attack):
    name = "icr_digits.onnx"
    path = tmp_path / name
    target = assets.encrypted_path(path)
    target.write_bytes(assets.encrypted_path(encrypted_models / name).read_bytes())
    if attack == "wrong_key":
        monkeypatch.setattr(build_info, "MODEL_KEY", base64.b64encode(bytes(32)).decode("ascii"))
    elif attack == "missing_key":
        monkeypatch.setattr(build_info, "MODEL_KEY", None)
    elif attack == "wrong_build":
        monkeypatch.setattr(build_info, "BUILD_ID", "another-build")
    elif attack == "flipped_byte":
        raw = bytearray(target.read_bytes())
        raw[-1] ^= 1
        target.write_bytes(raw)
    else:
        name = "renamed.onnx"
    with pytest.raises(assets.ModelFileError) as error:
        assets.load_model_bytes(path, relative_name=name)
    assert str(error.value) == assets.DAMAGED_MODEL
    assert str(tmp_path) not in str(error.value)


def test_ppocr_missing_key_fails_at_load(staged_models, monkeypatch):
    monkeypatch.setattr(build_info, "MODEL_KEY", None)
    with pytest.raises(assets.ModelFileError, match="A CRATOR model file is damaged"):
        hw.LocalTextReader.load(staged_models[0] / "ppocr")


def test_icr_missing_key_fails_at_load(staged_models, monkeypatch):
    monkeypatch.setattr(build_info, "MODEL_KEY", None)
    previous = dict(icr._MODEL_BYTES)
    icr._MODEL_BYTES.clear()
    try:
        with pytest.raises(assets.ModelFileError, match="A CRATOR model file is damaged"):
            icr.BoxedIcr.load(staged_models[0])
    finally:
        icr._MODEL_BYTES.update(previous)


def test_authenticated_decryption_once_across_threads(encrypted_models, tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    path = tmp_path / "icr_digits.onnx"
    shutil.copyfile(assets.encrypted_path(encrypted_models / path.name), assets.encrypted_path(path))
    decrypt = AESGCM.decrypt
    calls = []

    def counted(self, *args, **kwargs):
        calls.append(1)
        return decrypt(self, *args, **kwargs)

    monkeypatch.setattr(AESGCM, "decrypt", counted)
    with ThreadPoolExecutor(max_workers=4) as pool:
        outputs = list(pool.map(lambda _: assets.load_model_bytes(path, relative_name=path.name), range(8)))
    assert len(calls) == 1 and all(item is outputs[0] for item in outputs)


def test_source_plain_and_missing_key_with_plain_sibling_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, "MODEL_KEY", None)
    path = tmp_path / "TEST.onnx"
    path.write_bytes(b"TEST plain")
    assets.encrypted_path(path).write_bytes(b"TEST encrypted unused")
    assert assets.load_model_bytes(path, relative_name=path.name) == b"TEST plain"


def test_encryptor_refuses_repository_sources_and_outside_stage(tmp_path):
    before = {path: path.stat().st_size for path in MODEL_ROOT.rglob("*.onnx")}
    with pytest.raises(ValueError):
        encrypt_models(MODEL_ROOT, REPO, "TEST")
    with pytest.raises(ValueError):
        encrypt_models(MODEL_ROOT, tmp_path, "TEST")
    assert {path: path.stat().st_size for path in before} == before


def test_encryptor_refuses_another_checkout_source_tree(tmp_path):
    checkout = tmp_path / "TEST-repository"
    models = checkout / "src/generic/models"
    models.mkdir(parents=True)
    (checkout / ".git").write_text("TEST worktree marker")
    plain = models / "TEST.onnx"
    plain.write_bytes(b"TEST model")
    with pytest.raises(ValueError):
        encrypt_models(models, models.parent, "TEST")
    assert plain.read_bytes() == b"TEST model"


def test_encryptor_cli_prints_only_one_build_key(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "TEST.onnx").write_bytes(b"TEST staged model")
    result = subprocess.run(
        [sys.executable, str(REPO / "licensing/tools/encrypt_models.py"), "--models", str(models),
         "--staging-root", str(tmp_path), "--build-id", "TEST"], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 1 and len(base64.b64decode(lines[0], validate=True)) == 32
    assert not (models / "TEST.onnx").exists()
    assert (models / "TEST.onnx.enc").is_file()


def test_plain_source_preflight_does_not_scan_models(monkeypatch):
    monkeypatch.setattr(build_info, "MODEL_KEY", None)
    monkeypatch.setattr(assets, "is_packaged", lambda: False)
    monkeypatch.setattr(assets, "models_root", lambda: pytest.fail("source preflight must stay lazy"))
    assets.validate_encrypted_models()


def test_model_key_only_written_to_staged_build_info(tmp_path):
    from tests.test_build_info import ARGS

    key = base64.b64encode(bytes(range(32))).decode("ascii")
    target = tmp_path / "build_info.py"
    write_build_info(ARGS + ["--model-key", key, "--output", str(target)])
    assert f"MODEL_KEY = {key!r}" in target.read_text()
    assert build_info.MODEL_KEY is None
    with pytest.raises(SystemExit):
        write_build_info(ARGS + ["--model-key", key])


@pytest.mark.parametrize("key", ["bad", base64.b64encode(bytes(31)).decode("ascii")])
def test_model_writer_rejects_invalid_key(tmp_path, key):
    from tests.test_build_info import ARGS

    target = tmp_path / "build_info.py"
    with pytest.raises(SystemExit):
        write_build_info(ARGS + ["--model-key", key, "--output", str(target)])
    assert not target.exists()


def test_encrypted_preflight_before_processing(encrypted_models, monkeypatch):
    monkeypatch.setattr(assets, "models_root", lambda: encrypted_models)
    assets.validate_encrypted_models()
    monkeypatch.setattr(build_info, "MODEL_KEY", base64.b64encode(bytes(32)).decode("ascii"))
    with pytest.raises(assets.ModelFileError):
        assets.validate_encrypted_models()


def test_workers_decrypt_only_their_required_model_group(encrypted_models, monkeypatch):
    monkeypatch.setattr(assets, "models_root", lambda: encrypted_models)
    seen = []
    monkeypatch.setattr(assets, "load_model_bytes", lambda path, *, relative_name: seen.append(relative_name))
    assets.validate_encrypted_models(group="icr")
    assert set(seen) == set(icr.MODEL_FILES.values())
    seen.clear()
    assets.validate_encrypted_models(group="ppocr")
    assert seen == ["ppocr/PP-OCRv6_small_rec.onnx"]
    seen.clear()
    assets.validate_encrypted_models(group="correction")
    assert seen == [correction_marks.MODEL_NAME]
