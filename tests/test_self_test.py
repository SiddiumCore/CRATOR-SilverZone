"""The packaged-app self-test (src/utils/self_test.py) passes from source and reports failures."""

import json

from src.utils import self_test


def test_agent_self_test_passes_from_source():
    report = self_test.run("agent")
    failed = [c for c in report["checks"] if not c["ok"]]
    assert report["ok"], failed
    names = {c["check"] for c in report["checks"]}
    # the checks that guard against modules a frozen build can miss
    assert {"imports", "processors", "reportlab_barcodes", "pdf_fonts", "designs", "icr", "offline_handwriting", "handwriting_plan"} <= names


def test_runner_self_test_passes_from_source():
    report = self_test.run("runner")
    assert report["ok"], [c for c in report["checks"] if not c["ok"]]


def test_compiled_import_inventory_cannot_silently_shrink(monkeypatch):
    monkeypatch.setattr(self_test, "is_packaged", lambda: True)
    monkeypatch.setattr(self_test, "PACKAGED_MODULES", ("src.engine", "src.engine.template"))
    assert self_test._modules("src.engine") == ["src.engine", "src.engine.template"]
    monkeypatch.setattr(self_test, "PACKAGED_MODULES", ())
    import pytest

    with pytest.raises(RuntimeError, match="inventory is missing"):
        self_test._modules("src.engine")


def test_reportlab_barcode_registry_loads_every_symbology():
    # The registry imports code93, usps, ... from strings: the module behind the client-PC error.
    detail = self_test.check_reportlab_barcodes("agent")
    assert "symbologies" in detail
    import reportlab.graphics.barcode.code93  # noqa: F401


def test_failed_check_gives_a_report_and_a_non_zero_exit(tmp_path, monkeypatch):
    def broken(kind):
        raise ModuleNotFoundError("No module named 'reportlab.graphics.barcode.code93'")

    broken.__name__ = "check_broken"
    monkeypatch.setitem(self_test.CHECKS, "runner", [self_test.check_zxing, broken])
    out = tmp_path / "report.json"
    assert self_test.main("runner", [str(out)]) == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert [c["check"] for c in report["checks"]] == ["zxing", "broken"]
    assert "code93" in report["checks"][1]["detail"]
