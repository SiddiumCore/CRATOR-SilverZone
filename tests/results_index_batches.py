"""Synthetic batches for the Results index tests, nastier than tests/test_overlay.py's (review 4 of ADR-056 stage 2):
two identity columns with many duplicates, two "Same on every sheet" columns, sheets in error and unaligned, printed
details, unsure handwriting boxes, file names with quotes, % and _, non-ASCII names, the same file name in different
folders, handwriting rows spelled differently. Invented values only."""

import json
import random
from pathlib import Path

from src.generic import runstore
from src.generic.assemble import issue
from src.generic.fields import normalize_crator

PAGE = [1000, 1400]
ROLL = {"id": "roll", "kind": "id", "role": "identity", "rows": 10, "cols": 3, "origin": [10, 10], "bubble": [20, 20], "gap": [30, 30]}
SEAT = {"id": "seat", "kind": "id", "role": "identity", "rows": 10, "cols": 2, "origin": [400, 10], "bubble": [20, 20], "gap": [30, 30]}
ZONES = [
    {"id": "date", "kind": "icr", "name": "Date", "boxes": 8, "charset": "digits", "format": "date-dmy", "rect": [100, 900, 400, 50], "same": True},
    {"id": "centre", "kind": "icr", "name": "Centre", "boxes": 4, "charset": "digits", "rect": [600, 900, 300, 50], "same": True},
    {"id": "z_contact", "kind": "handwriting", "name": "Contact", "engine": "local", "rect": [0, 1100, 1000, 120],
     "outputs": [{"name": "Mobile", "rect": [10, 1110, 400, 50]}, {"name": "Email", "rect": [420, 1110, 500, 50]}]},
    {"id": "z_school", "kind": "handwriting", "name": "School", "engine": "local", "rect": [0, 100, 1000, 70], "flagUnclear": False},
    {"id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "local", "printed": True, "rect": [0, 180, 1000, 180],
     "outputs": [{"name": "Participant_Name_Printed", "rect": [10, 218, 600, 60]}, {"name": "Section_Printed", "rect": [140, 294, 100, 58]}]},
]
COLUMNS = ["Q1", "Q2", "roll", "seat", "Date", "Centre", "Mobile", "Email", "School", "Participant_Name_Printed", "Section_Printed"]
NAMES = ["A.jpg", "a_b.jpg", "50%.jpg", "Élan 1.jpg", "छात्र 01.jpg", "x'y.jpg", "S\"q.jpg", "dup.jpg", "dup.JPG", "B C.jpg", "ÉLAN 1.jpg"]
FOLDERS = ["F1", "F2", "Ä folder", "100%", "a_b"]
ROLLS = ["101", "102", "103", "1?4", "1*5", "", "202", " 101 "]
DATES = ["12112026", "12112026", "12112026", "13112026", "1?112026", ""]
CENTRES = ["0042", "0042", "0043", "0043", "", "00?2"]
WORDS = ["MAPLE", "RIVER", "STONE", "Ünïcode", "?", "", "LEAF*", "1", "50%", "a_b"]


def make_meta():
    """The template as the batch's run snapshot holds it: a batch read before ADR-064 keeps its printed-details zone as
    that version compiled it (raw in the snapshot; its printed values are columns of the batch)."""
    from tests.test_overlay import OLD_PRINTED

    meta = normalize_crator({"fields": [ROLL, SEAT], "zones": ZONES}, PAGE)
    meta["zones"] = [OLD_PRINTED if zone["id"] == "z_printed" else zone for zone in meta["zones"]]
    return meta


def hw_row(rng, path: str, rel: str):
    written = {"path": path, "rel": rel,
               "values": {"Mobile": rng.choice(["9876543210", "98765", ""]), "Email": rng.choice(["a@b.in", "ab", ""]),
                          "School": rng.choice(WORDS), "Participant_Name_Printed": rng.choice(WORDS[:4]), "Section_Printed": rng.choice(["B", ""])},
               "uncertain": rng.sample(["Mobile", "Email", "School"], rng.randint(0, 2)),
               "crossed": rng.sample(["Email", "School"], rng.randint(0, 1)),
               "error": rng.choice(["", "", "", "Unexpected handwriting extraction failure"])}
    if rng.random() < 0.3:
        written["marked"] = ["Participant_Name_Printed"]
    if rng.random() < 0.2:
        written["disagree"] = {"Mobile": "9876500000"}
    if rng.random() < 0.1:
        written["imageChanged"] = True
    if rng.random() < 0.2:
        written["aiBoxed"] = ["Date"]
    return written


def make_record(root: Path, count: int, seed: int, hw: float = 0.6, spelled: float = 0.0, name: str = "") -> Path:
    rng = random.Random(seed)
    out = root / (name or f"batch{seed}")
    folder = out / ".crator"
    (folder / "template").mkdir(parents=True)
    meta = make_meta()
    (folder / "template" / "template.json").write_text(json.dumps({"crator": meta, "pageDimensions": PAGE}), encoding="utf-8")
    (folder / "run.json").write_text(json.dumps({"columns": COLUMNS, "counts": {"total": count}, "intelligenceColumns": ["Q1", "Q2"],
                                                 "intelligenceOn": bool(seed % 2), "templateName": "Synthetic", "pageDimensions": PAGE}), encoding="utf-8")
    hw_rows, edits = [], {}
    scans = root / "scans"
    used = set()
    with (folder / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index in range(count):
            sub = rng.choice(FOLDERS)
            file = rng.choice(NAMES) if rng.random() < 0.5 else f"S{index:04d}.jpg"
            if f"{sub}/{file}".lower() in used:
                file = f"S{index:04d}.jpg"
            rel = f"{sub}/{file}"
            used.add(rel.lower())
            path = scans / sub / file
            status = rng.choice(["ok", "ok", "review", "error"])
            values = {"Q1": rng.choice("ABCD"), "Q2": rng.choice(["A", "B", "AB", ""]), "roll": rng.choice(ROLLS + [str(300 + index)]),
                      "seat": rng.choice(["11", "12", "", "1?"]), "Date": rng.choice(DATES), "Centre": rng.choice(CENTRES),
                      "Mobile": "", "Email": "", "School": "", "Participant_Name_Printed": "", "Section_Printed": ""}
            issues = [issue(rng.choice(["Q1", "Q2", "Date", "Centre"]), rng.choice(["multi", "low_conf", "icr_low"]))] if status != "ok" else []
            if status == "error":
                issues = rng.choice([[], [issue("", "unreadable")], [issue("", "frame_check")]])
            row = {"i": index, "file": file, "rel": rel, "path": str(path), "folder": sub, "status": status,
                   "issues": issues, "values": values, "stats": {"Q1": [1, 40.0, 0]}}
            if status != "error" and rng.random() < 0.9:
                row["M"] = [1, 0, 0, 0, 1, 0, 0, 0, 1]
                row["size"] = [1240, 1754]  # what Evaluate's checked sheets read besides the values
                row["raw"] = {"roll": [[d] for d in values["roll"][:3]]}
            if rng.random() < 0.7:
                smart_status = rng.choice(["ok", "review", "error"])
                row["ai"] = {"values": {"Q1": rng.choice("ABCD"), "Q2": rng.choice("AB")}, "issues": [issue("Q2", "multi")] if smart_status != "ok" else [],
                             "status": smart_status, "light": []}
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            if rng.random() < hw:
                spelled_path = str(path).upper() if rng.random() < spelled else str(path)
                hw_rows.append(hw_row(rng, spelled_path, rel))
            if rng.random() < 0.15:
                entry = {}
                if rng.random() < 0.6:
                    entry["values"] = {rng.choice(["Q1", "roll", "Date", "Centre"]): {"v": rng.choice(["A", "101", "12112026", "0042"]), "at": "x", "from": "", "by": "t"}}
                if rng.random() < 0.5:
                    entry["verified"] = True
                edits[rel] = entry
    if hw_rows:
        runstore.write_handwriting_results(out, hw_rows)
    (folder / "edits.json").write_text(json.dumps(edits, ensure_ascii=False), encoding="utf-8")
    return out


def sheet_rows(out: Path):
    return [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def hw_rows(out: Path):
    path = out / ".crator" / "handwriting.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
