"""Tiny client for the Guide dev agent (any Python): python agent_client.py <action> ..."""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

from paths import AGENT_URL as AGENT, DEMO

RES_EXAM = str(DEMO / "results" / "Final Exam 2026 - Class 10")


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
	elif action == "verify":
		items = [int(x) for x in sys.argv[2].split(",")]
		print(bulk(RES_EXAM, items, sys.argv[3] if len(sys.argv) > 3 else "verify"))
	elif action == "peek":
		print(call("GET", "/api/runs/peek", dir=RES_EXAM))
	elif action == "summary":
		s = call("GET", "/api/runs/summary", dir=sys.argv[2] if len(sys.argv) > 2 else RES_EXAM)
		print(json.dumps({k: s[k] for k in s if k in ("statusCounts", "issueCounts", "reviewedCount")}))
