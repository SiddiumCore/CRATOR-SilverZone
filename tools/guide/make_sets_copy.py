"""A copy of the exam batch whose set field is a two-column paper type (AA, BB, CC, DD), for the
evaluate-sets screenshot. python make_sets_copy.py make | remove
"""
import json
import shutil
import sys
from pathlib import Path

from paths import DEMO, REPO

RES = DEMO / "results"
SRC = RES / "Final Exam 2026 - Class 10"
DST = RES / "Final Exam 2026 - Paper types"
REGISTRY = DEMO / "userdata" / "recent_runs.json"
CRATOR = DST / ".crator"


def make():
	sys.path.insert(0, str(REPO))
	from src.engine.template_documents import read_template, template_file, write_template, LOCKED_NAME

	if DST.exists():
		shutil.rmtree(DST)
	shutil.copytree(SRC, DST)
	for name in ("evaluation_result.json", "evaluation_summary.json"):
		(CRATOR / name).unlink(missing_ok=True)
	for path in DST.glob("*_Results.*"):
		path.unlink()
	for path in DST.glob("*_Analysis.pdf"):
		path.unlink()
	old, new = json.dumps(str(SRC))[1:-1], json.dumps(str(DST))[1:-1]
	for name in ("run.json", "sheets.jsonl"):
		path = CRATOR / name
		path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8", newline="")
	# The set field becomes a paper type marked once per column (read joined: AA, BB ...).
	tpath = template_file(CRATOR / "template")
	template = read_template(tpath)
	for field in template["crator"]["fields"]:
		if field.get("id") == "set":
			field["cols"] = 2
			field["join"] = {"column": "Set", "trim": True, "blank": "?", "multi": "*", "literals": {}}
			field.pop("labels", None)
	write_template(tpath.parent, template, protect=True if tpath.name == LOCKED_NAME else None)
	lines = []
	for line in (CRATOR / "sheets.jsonl").read_text(encoding="utf-8").splitlines():
		if not line.strip():
			continue
		sheet = json.loads(line)
		value = sheet["values"].get("Set", "")
		if len(value) == 1:
			sheet["values"]["Set"] = value * 2
		lines.append(json.dumps(sheet, ensure_ascii=False))
	(CRATOR / "sheets.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
	epath = CRATOR / "evaluation.json"
	config = json.loads(epath.read_text(encoding="utf-8"))
	sets = config["sets"]
	cc = dict(list(sets["C"]["answers"].items())[:62])
	config["sets"] = {
		"AA": {"answers": sets["A"]["answers"], "map": {}},
		"BB": {"answers": sets["B"]["answers"], "map": {}},
		"CC": {"answers": cc, "map": {}},
		"DD": {"answers": {}, "map": {}},
	}
	config["setColumn"] = "Set"
	config["defaultSet"] = None
	epath.write_text(json.dumps(config, indent=1, ensure_ascii=False), encoding="utf-8")
	entries = json.loads(REGISTRY.read_text(encoding="utf-8"))
	entries = [item for item in entries if Path(item["dir"]) != DST] + [{"dir": str(DST), "opened": 1791000000.0}]
	REGISTRY.write_text(json.dumps(entries, indent=1, ensure_ascii=False), encoding="utf-8")
	print("made", DST)


def remove():
	entries = json.loads(REGISTRY.read_text(encoding="utf-8"))
	REGISTRY.write_text(json.dumps([item for item in entries if Path(item["dir"]) != DST], indent=1, ensure_ascii=False), encoding="utf-8")
	shutil.rmtree(DST, ignore_errors=True)
	print("removed", DST)


if __name__ == "__main__":
	make() if sys.argv[1] == "make" else remove()
