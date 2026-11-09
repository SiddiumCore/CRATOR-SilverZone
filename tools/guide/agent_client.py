"""Tiny client for the Guide dev agent (any Python): python agent_client.py <action> ...

corrections | batch-demo [remove] | verify <i,j> [action] | peek | summary [dir]"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from paths import AGENT_URL as AGENT, DEMO

RES_EXAM = str(DEMO / "results" / "Final Exam 2026 - Class 10")
RES_SECTION_B = DEMO / "results" / "Class Test - Section B"
# A Google batch shown at Google for Section B (Results list, Process recent results). Synthetic: the batch is not
# in the agent's list of waiting batches, so it is never checked and nothing goes to Google. "batch-demo remove"
# takes it away.
BATCH_STATE = RES_SECTION_B / ".crator" / "ai-batch" / "state.json"


def batch_demo():
	"""Names for two batches and Section B's batch at Google: 18 of 40 sheets read, checked 20 s ago."""
	print(call("POST", "/api/runs/label", {"dir": str(RES_SECTION_B), "label": "Section B, Monday's test"}))
	print(call("POST", "/api/runs/label", {"dir": RES_EXAM, "label": "Class 10 final, day 1"}))
	now = time.time()
	sent = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(now - 180))
	state = {
		"format": 1, "id": "guidedemo01", "state": "waiting", "message": "Google is reading the sheets",
		"created": sent, "sent": sent, "origin": "process", "sheets": 40, "notSent": 0,
		"parts": [{"n": 1, "step": "submitted", "sheets": 40, "google": "RUNNING",
		           "googleCounts": {"total": 40, "done": 18}, "lastChecked": now - 20, "nextCheck": now + 10}],
		"lastChecked": now - 20,
	}
	BATCH_STATE.parent.mkdir(parents=True, exist_ok=True)
	BATCH_STATE.write_text(json.dumps(state), encoding="utf-8")


def call(method, path, body=None, **query):
	url = AGENT + path + ("?" + urllib.parse.urlencode(query) if query else "")
	data = json.dumps(body).encode("utf-8") if body is not None else None
	req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
	try:
		with urllib.request.urlopen(req, timeout=120) as resp:
			return json.loads(resp.read().decode("utf-8") or "null")
	except urllib.error.HTTPError as exc:
		raise RuntimeError(f"{exc.code} {exc.read().decode('utf-8', 'replace')[:400]}")


def edit(dir_, i, values, verified=None):
	body = {"dir": dir_, "i": i, "values": values}
	if verified is not None:
		body["verified"] = verified
	return call("POST", "/api/runs/sheet/edit", body)


def bulk(dir_, items, action, values=None):
	body = {"dir": dir_, "action": action, "items": items}
	if values:
		body["values"] = values
	return call("POST", "/api/runs/sheets/bulk", body)


if __name__ == "__main__":
	action = sys.argv[1]
	if action == "corrections":
		for i, values in [(4, {"Q80": "B"}), (22, {"Q15": "A"}), (41, {"Roll_Barcode": "26101287"})]:
			r = edit(RES_EXAM, i, values)
			print(i, values, "->", r["sheet"]["status"], r.get("statusCounts"))
	elif action == "batch-demo":
		if sys.argv[2:3] == ["remove"]:
			BATCH_STATE.unlink(missing_ok=True)
		else:
			batch_demo()
	elif action == "verify":
		items = [int(x) for x in sys.argv[2].split(",")]
		print(bulk(RES_EXAM, items, sys.argv[3] if len(sys.argv) > 3 else "verify"))
	elif action == "peek":
		print(call("GET", "/api/runs/peek", dir=RES_EXAM))
	elif action == "summary":
		s = call("GET", "/api/runs/summary", dir=sys.argv[2] if len(sys.argv) > 2 else RES_EXAM)
		print(json.dumps({k: s[k] for k in s if k in ("statusCounts", "issueCounts", "reviewedCount")}))
