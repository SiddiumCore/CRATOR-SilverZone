"""API tests: evaluation (keys, scoring job, dashboard data), designer and printing."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_generic_api import ORIGIN, _inputs, _wait_done


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _wait_job(client, job: dict, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = client.get(f"/api/jobs/{job['id']}").json()
        if current["state"] not in ("queued", "running"):
            return current
        time.sleep(0.2)
    raise AssertionError(f"job did not finish: {job}")


def _run(client, folder: Path, output: Path, template_id: str = "olympiad-50") -> None:
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    started = client.post(
        f"/session/{session_id}/run",
        data={"templateId": template_id, "inputDirPath": str(folder), "outputDirPath": str(output), "numThreads": "2", "outputFormats": "csv"},
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status


def test_evaluation_flow(client, tmp_path):
    folder = _inputs(tmp_path)
    output = tmp_path / "results"
    _run(client, folder, output)
    context = client.get("/api/eval/context", params={"dir": str(output)}).json()
    assert len(context["questions"]) == 50
    assert context["saved"] is False
    assert context["config"]["setColumn"] == "Test P1"

    # Use the first sheet as the master key.
    master = client.post("/api/eval/key-from-sheet", json={"dir": str(output), "file": "Input_1.jpeg"}, headers=ORIGIN).json()
    assert master["answers"]["F001"] == "C"
    config = context["config"]
    set_value = client.get("/api/runs/sheets", params={"dir": str(output)}).json()["sheets"][0]["values"]["Test P1"]
    config["sets"] = {set_value or "A": {"answers": master["answers"], "map": {}}}
    config["defaultSet"] = set_value or "A"
    config["marks"] = {"correct": 4, "wrong": -1, "blank": 0, "multi": "wrong"}
    config["grading"] = {"bands": [{"min": 90, "grade": "A"}, {"min": 0, "grade": "B"}]}

    checked = client.post("/api/eval/validate", json={"dir": str(output), "config": config}, headers=ORIGIN).json()
    assert checked["ok"], checked

    job = client.post("/api/eval/run", json={"dir": str(output), "config": config, "formats": ["xlsx", "csv"], "report": True}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    paths = done["result"]["paths"]
    assert Path(paths["xlsx"]).is_file() and Path(paths["pdf"]).is_file() and Path(paths["csv"]).is_file()

    result = client.get("/api/eval/result", params={"dir": str(output)}).json()
    assert result["summary"]["counts"]
    assert len(result["items"]) == 50
    students = client.get("/api/eval/students", params={"dir": str(output)}).json()
    assert students["total"] == 2
    top = students["students"][0]
    assert top["file"] == "Input_1.jpeg" and top["rank"] == 1
    assert top["total"] == top["max"] == 200 and top["grade"] == "A"
    detail = client.get("/api/eval/student", params={"dir": str(output), "index": top["index"]}).json()
    assert len(detail["questions"]) == 50

    # Saved config + summary survive a reload of the screen.
    again = client.get("/api/eval/context", params={"dir": str(output)}).json()
    assert again["saved"] is True and again["last"]["paths"]["xlsx"] == paths["xlsx"]

    # Key template round-trip.
    template = client.get("/api/eval/key-template", params={"dir": str(output)})
    assert template.status_code == 200 and template.content[:2] == b"PK"
    imported = client.post(
        "/api/eval/key-import",
        data={"dir": str(output)},
        files={"file": ("key.xlsx", template.content, "application/octet-stream")},
        headers=ORIGIN,
    )
    assert imported.status_code == 200, imported.text
    answers = next(iter(imported.json()["sets"].values()))["answers"]
    assert answers["F001"] == "C"


def test_evaluation_refuses_unknown_folder(client, tmp_path):
    assert client.get("/api/eval/context", params={"dir": str(tmp_path)}).status_code == 403
    response = client.post("/api/eval/run", json={"dir": str(tmp_path)}, headers=ORIGIN)
    assert response.status_code == 403


def test_designer_save_and_print(client, tmp_path):
    started = client.get("/api/design/start", params={"preset": "designer-standard-exam-100"}).json()
    design = started["design"]
    laid = client.post("/api/design/layout", json={"design": design}, headers=ORIGIN).json()
    assert laid["ok"] and laid["layout"]["elements"]
    assert all(item["level"] != "error" for item in laid["lint"])
    preview = client.post("/api/design/preview", json={"design": design, "width": 400}, headers=ORIGIN)
    assert preview.status_code == 200 and preview.content[:4] == b"\x89PNG"

    saved = client.post("/api/design/save", json={"design": design, "name": "Board exam"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template = saved.json()["template"]
    assert template["hasDesign"] and template["questions"] == 100 and not template["builtin"]
    template_id = template["id"]

    # Re-open and update in place.
    reopened = client.get("/api/design/start", params={"templateId": template_id}).json()
    assert reopened["templateId"] == template_id
    reopened["design"]["elements"] = [el for el in reopened["design"]["elements"] if el["type"] != "signature"]
    updated = client.post("/api/design/save", json={"design": reopened["design"], "name": "Board exam", "templateId": template_id}, headers=ORIGIN)
    assert updated.status_code == 200 and updated.json()["template"]["id"] == template_id

    # Data list -> plan -> preview -> PDF.
    csv_data = "Roll,Name\n00012345,ASHA\n00012346,RAVI\n"
    uploaded = client.post("/api/print/data", files={"file": ("list.csv", csv_data.encode(), "text/csv")}, headers=ORIGIN).json()
    assert uploaded["count"] == 2 and uploaded["columns"] == ["Roll", "Name"]
    plan = client.post("/api/print/plan", json={"templateId": template_id, "dataId": uploaded["dataId"], "copies": 2}, headers=ORIGIN).json()
    assert plan["pages"] == 4
    assert not [w for w in plan["warnings"] if w["level"] == "error"], plan["warnings"]
    page = client.post("/api/print/preview", json={"templateId": template_id, "dataId": uploaded["dataId"], "copies": 2, "page": 3, "width": 300}, headers=ORIGIN)
    assert page.status_code == 200 and page.content[:4] == b"\x89PNG"
    job = client.post(
        "/api/print/start",
        json={"templateId": template_id, "dataId": uploaded["dataId"], "copies": 1, "outputDir": str(tmp_path / "print"), "fileName": "batch"},
        headers=ORIGIN,
    ).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    pdf = Path(done["result"]["path"])
    assert pdf.is_file() and pdf.read_bytes()[:4] == b"%PDF" and done["result"]["pages"] == 2
    assert client.post("/api/print/open", json={"path": str(tmp_path / "other.pdf")}, headers=ORIGIN).status_code == 404

    # The printed sheet reads back through the saved template (barcode from the Roll column).
    from src.design.render import rasterize
    import cv2

    sheets = tmp_path / "printed"
    sheets.mkdir()
    for index, image in enumerate(rasterize(pdf.read_bytes(), dpi=200, grayscale=True)):
        cv2.imwrite(str(sheets / f"p{index + 1}.jpg"), image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    tested = client.post("/api/templates/test", json={"templateId": template_id, "inputDir": str(sheets), "count": 2}, headers=ORIGIN)
    assert tested.status_code == 200, tested.text
    values = [sheet["values"] for sheet in tested.json()["sheets"]]
    assert any("00012345" in str(row.values()) for row in values), values
    assert all(sheet["aligned"] for sheet in tested.json()["sheets"])


def test_print_refuses_scanned_template(client):
    response = client.post("/api/print/plan", json={"templateId": "olympiad-50"}, headers=ORIGIN)
    assert response.status_code == 400 and "scanned" in response.json()["detail"]


def test_design_asset_upload(client):
    import cv2
    import numpy as np

    image = np.full((40, 120, 3), 255, np.uint8)
    cv2.putText(image, "LOGO", (5, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
    ok, encoded = cv2.imencode(".png", image)
    uploaded = client.post("/api/design/asset", files={"file": ("school logo.png", encoded.tobytes(), "image/png")}, headers=ORIGIN)
    assert uploaded.status_code == 200, uploaded.text
    name = uploaded.json()["asset"]
    assert name.endswith(".png") and " " not in name
    assert client.get(f"/api/design/asset/{name}").status_code == 200
    assert client.get("/api/design/asset/..%2Fsecret.png").status_code == 404
    bad = client.post("/api/design/asset", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=ORIGIN)
    assert bad.status_code == 400


def test_saving_the_design_again_keeps_the_place_of_crators_own_result_columns(client, tmp_path):
    """The Results screen's Column order saved for a designed template (owner, 10 November 2026) is not
    in the design: saving the design again keeps it, as it keeps the reading settings."""
    design = client.get("/api/design/start", params={"preset": "designer-standard-exam-100"}).json()["design"]
    template_id = client.post("/api/design/save", json={"design": design, "name": "Ordered exam"}, headers=ORIGIN).json()["template"]["id"]
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    layout = [{"fixed": "path"}, {"fixed": "file"}, {"fixed": "error"}]
    document["crator"]["resultLayout"] = layout
    assert client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN).status_code == 200
    reopened = client.get("/api/design/start", params={"templateId": template_id}).json()
    updated = client.post("/api/design/save", json={"design": reopened["design"], "name": "Ordered exam", "templateId": template_id}, headers=ORIGIN)
    assert updated.status_code == 200, updated.text
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["resultLayout"] == layout


def test_saving_the_design_again_keeps_the_columns_left_out_of_the_result_files(client, tmp_path):
    """Column order's left-out columns (owner, 14 November 2026) are not in the design either: kept like the order."""
    design = client.get("/api/design/start", params={"preset": "designer-standard-exam-100"}).json()["design"]
    template_id = client.post("/api/design/save", json={"design": design, "name": "Exam without paths"}, headers=ORIGIN).json()["template"]["id"]
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    document["crator"]["resultHidden"] = {"fixed": ["path", "folder"]}
    assert client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN).status_code == 200
    reopened = client.get("/api/design/start", params={"templateId": template_id}).json()
    updated = client.post("/api/design/save", json={"design": reopened["design"], "name": "Exam without paths", "templateId": template_id}, headers=ORIGIN)
    assert updated.status_code == 200, updated.text
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["resultHidden"] == {"fixed": ["path", "folder"]}
