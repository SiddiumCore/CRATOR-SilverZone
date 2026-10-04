"""Evaluate states for the screenshots (any Python, dev agent running): python prep_eval.py key | sectionb | exam | sectiona [Qn]"""
import collections
import copy
import json
import sys
import time
from pathlib import Path

import agent_client as api
from paths import DEMO, PRISTINE

RES_B = str(DEMO / "results" / "Class Test - Section B")
RES_EXAM = api.RES_EXAM
CBSE = [{"min": 91, "grade": "A1"}, {"min": 81, "grade": "A2"}, {"min": 71, "grade": "B1"}, {"min": 61, "grade": "B2"},
        {"min": 51, "grade": "C1"}, {"min": 41, "grade": "C2"}, {"min": 33, "grade": "D"}, {"min": 0, "grade": "E"}]


def sectionb_key():
	"""The most common single answer per question (the demo students were generated around a hidden key)."""
	counts = collections.defaultdict(collections.Counter)
	with open(Path(RES_B) / ".crator" / "sheets.jsonl", encoding="utf-8") as handle:
		for line in handle:
			sheet = json.loads(line)
			for q in range(1, 51):
				value = sheet["values"].get(f"Q{q}", "")
				if len(value) == 1:
					counts[f"Q{q}"][value] += 1
	return {f"Q{q}": counts[f"Q{q}"].most_common(1)[0][0] for q in range(1, 51)}


def save_sectionb():
	ctx = api.call("GET", "/api/eval/context", dir=RES_B)
	config = copy.deepcopy(ctx["config"])
	set_name = next(iter(config["sets"]))
	config["sets"][set_name]["answers"] = sectionb_key()
	config["marks"] = {"correct": 4, "wrong": -1, "blank": 0, "multi": "wrong"}
	config["sections"] = [
		{"name": "Section A", "questions": [f"Q{q}" for q in range(1, 41)], "marks": None, "ownMarks": False,
		 "partial": "none", "attemptLimit": None, "cap": None, "floor": None},
		{"name": "Section B", "questions": [f"Q{q}" for q in range(41, 51)],
		 "marks": {"correct": 4, "wrong": 0, "blank": 0, "multi": "wrong"}, "ownMarks": True,
		 "partial": "none", "attemptLimit": 5, "cap": None, "floor": None},
	]
	config["overrides"] = {"Q17": {"drop": True}, "Q23": {"bonus": "all"}}
	config["grading"] = {"bands": CBSE}
	config["pass"] = dict(config.get("pass") or {}, percent=33)
	config["ranking"] = dict(config["ranking"], method="standard", tieBreak=["fewerWrong", "moreCorrect"])
	saved = api.call("POST", "/api/eval/config", {"dir": RES_B, "config": config})
	print("section B saved; set", set_name, "studentColumns", saved["config"].get("studentColumns"), "warnings", saved["warnings"])


PRISTINE_EXAM = PRISTINE / "results" / "Final Exam 2026 - Class 10" / ".crator" / "evaluation.json"
RES_A = str(DEMO / "results" / "Class Test - Section A")


def run_grading(dir_, config, evaluated_at=None):
	job = api.call("POST", "/api/eval/run", {"dir": dir_, "config": config, "formats": ["xlsx"], "report": True, "studentReports": False})
	job_id = job.get("id") or job.get("job", {}).get("id")
	wait_job(job_id)
	if evaluated_at:
		path = Path(dir_) / ".crator" / "evaluation_summary.json"
		record = json.loads(path.read_text(encoding="utf-8"))
		record["evaluatedAt"] = evaluated_at
		path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


def regrade_exam():
	"""The demo's own keys (no miskey), CBSE grades and a 33% pass mark."""
	ctx = api.call("GET", "/api/eval/context", dir=RES_EXAM)
	config = copy.deepcopy(ctx["config"])
	pristine = json.loads(PRISTINE_EXAM.read_text(encoding="utf-8"))
	for name, keyset in config["sets"].items():
		keyset["answers"] = pristine["sets"][name]["answers"]
	config["grading"] = {"bands": CBSE}
	config["pass"] = dict(config.get("pass") or {}, percent=33)
	run_grading(RES_EXAM, config, "2026-10-03T11:24:37")


def grade_section_a(miskey="Q5"):
	"""Section A graded with one question keyed wrong (for the Possible miskey example)."""
	ctx = api.call("GET", "/api/eval/context", dir=RES_A)
	config = copy.deepcopy(ctx["config"])
	set_name = next(iter(config["sets"]))
	key = sectionb_key()
	true = key[miskey]
	key[miskey] = "ABCD"[("ABCD".index(true) + 2) % 4]
	print("section A", miskey, true, "->", key[miskey])
	config["sets"][set_name]["answers"] = key
	run_grading(RES_A, config, "2026-10-01T15:02:11")
	result = api.call("GET", "/api/eval/result", dir=RES_A)
	for item in result["items"]:
		if item["flags"]:
			print(" ", item["question"], item["flags"], item.get("miskeyOptions"))


def wait_job(job_id):
	for _ in range(240):
		state = api.call("GET", f"/api/jobs/{job_id}")
		if state.get("state") not in ("running", "queued"):
			print("grading:", state.get("state"), state.get("error"))
			break
		time.sleep(0.5)


if __name__ == "__main__":
	action = sys.argv[1]
	if action == "key":
		print(json.dumps(sectionb_key()))
	elif action == "sectionb":
		save_sectionb()
	elif action == "exam":
		regrade_exam()
	elif action == "sectiona":
		grade_section_a(sys.argv[2] if len(sys.argv) > 2 else "Q5")
