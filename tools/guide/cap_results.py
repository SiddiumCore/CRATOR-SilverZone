"""Results screenshots (Final Exam batch with 3 corrections applied by `python agent_client.py corrections`;
`results-list` also needs `agent_client.py batch-demo`: two named batches, Section B's Google batch at Google)."""
import urllib.parse

from common import *

SIDE = (115, 600)  # empty sidebar area: no hover effects


def review_route(filter_="all"):
	q = {"dir": RES_EXAM}
	if filter_ != "all":
		q["filter"] = filter_
	return "#/results?" + urllib.parse.urlencode(q)


def open_review(page, filter_="all", sheet=None, settle=2200):
	goto(page, review_route(filter_), 1200)
	page.wait_for_selector(".review-table tbody tr", timeout=15000)
	if sheet:
		page.click(f".review-table tbody tr:has-text('{sheet}') td.sticky-col-1")
		page.wait_for_selector(".field-editor", timeout=10000)
		page.wait_for_timeout(settle)
		wait_images(page)


def zoom_out(page, steps=2):
	for _ in range(steps):
		page.click(".review-sheet-pane .viewer button[aria-label='Zoom out']")
		page.wait_for_timeout(250)
	page.wait_for_timeout(600)


def align_table(page, sheet, rows_above=9):
	"""Scroll the table so the open row sits in the middle, with no row cut at the top."""
	page.evaluate(
		"""([name, above]) => {
			const t = document.querySelector('.review-table');
			const rows = Array.from(t.querySelectorAll('tbody tr'));
			const row = rows.find((r) => r.textContent.includes(name));
			const index = Math.max(0, rows.indexOf(row) - above);
			const head = t.querySelector('thead').getBoundingClientRect().height;
			t.scrollTop = 0;
			const top = rows[index].getBoundingClientRect().top - t.querySelector('tbody').getBoundingClientRect().top;
			t.scrollTop = top;
			t.scrollLeft = 0;
		}""",
		[sheet, rows_above],
	)
	page.wait_for_timeout(300)


def results_list():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, "#/results", 1200)
		page.wait_for_selector(".runs-table tbody tr", timeout=10000)
		page.click("button[aria-label^='More actions for'][aria-label*='Section B']")
		page.wait_for_selector(".menu", timeout=5000)
		park_mouse(page, 700, 700)
		shot(page, "results-list", settle=500)


def results_review():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "all", "EXAM_023.jpg")
		zoom_out(page)
		align_table(page, "EXAM_023.jpg")
		park_mouse(page, *SIDE)
		shot(page, "results-review", settle=600)


def results_filters():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "attention")
		page.wait_for_timeout(800)
		chip = page.locator(".chip-row .chip", has_text="Unclear marks")
		chip.hover()
		page.wait_for_selector(".tooltip", timeout=5000)
		page.wait_for_timeout(500)
		pane = page.locator(".review-table-pane").bounding_box()
		toolbar = page.locator(".review-toolbar").bounding_box()
		tip = page.locator(".tooltip").bounding_box()
		rows_bottom = toolbar["y"] + toolbar["height"] + 34 + 33 * 4
		region = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": rows_bottom - pane["y"]}
		clip = union_box(region, tip, pad=0, page=page)
		clip["height"] += 6
		shot(page, "results-filters", settle=200, clip=clip)


def results_table():
	with session(scale=2, width=2000, height=900, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "attention", "EXAM_023.jpg")
		# Show the question columns around the corrected Q15 and the double marks in Q19 / Q23.
		page.evaluate("""() => {
			const t = document.querySelector('.review-table');
			const head = Array.from(t.querySelectorAll('thead th')).find((th) => th.textContent.trim() === 'Q14');
			const sticky = t.querySelector('thead th.sticky-col-2');
			const s = sticky.getBoundingClientRect();
			t.scrollLeft = 0;
			const h = head.getBoundingClientRect();
			t.scrollLeft = h.left - s.right;
		}""")
		page.wait_for_timeout(400)
		last = page.locator(".review-table tbody tr").last.locator(".status-cell")
		last.hover()
		page.wait_for_selector(".tooltip", timeout=5000)
		page.wait_for_timeout(500)
		pane = page.locator(".review-table-pane").bounding_box()
		table = page.locator(".review-table table").bounding_box()
		tip = page.locator(".tooltip").bounding_box()
		bottom = max(table["y"] + table["height"], tip["y"] + tip["height"]) + 10
		clip = union_box({"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": bottom - pane["y"]}, tip, pad=0, page=page)
		shot(page, "results-table", settle=200, clip=clip)


def results_viewer():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "multi", "EXAM_023.jpg")
		zoom_out(page)
		park_mouse(page, *SIDE)
		viewer = page.locator(".review-sheet-pane .viewer")
		shot(page, "results-viewer", settle=500, element=viewer, pad=0)


def results_field_editor():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "multi", "EXAM_023.jpg")
		park_mouse(page, *SIDE)
		editor = page.locator(".field-editor").bounding_box()
		chip = page.locator(".editor-chip.edited").first.bounding_box()
		print("  editor", editor, "edited chip", chip)
		bottom = min(editor["y"] + editor["height"], chip["y"] + chip["height"] + 53)
		clip = {"x": editor["x"] - 6, "y": editor["y"] - 6, "width": editor["width"] + 12, "height": bottom - editor["y"] + 6}
		vw = page.viewport_size
		clip["width"] = min(clip["width"], vw["width"] - clip["x"])
		shot(page, "results-field-editor", settle=300, clip=clip)


def tick_range(page, first, last):
	page.click(f".review-table tbody tr:nth-child({first}) td.select-cell")
	page.wait_for_timeout(200)
	page.keyboard.down("Shift")
	page.click(f".review-table tbody tr:nth-child({last}) td.select-cell")
	page.keyboard.up("Shift")
	page.wait_for_selector(".bulk-bar", timeout=5000)
	page.wait_for_timeout(400)


def results_bulk_bar():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "all")
		page.wait_for_timeout(600)
		tick_range(page, 1, 25)
		page.evaluate("() => { document.querySelector('.review-table').scrollTop = 0; }")
		page.wait_for_timeout(300)
		park_mouse(page, *SIDE)
		print("  bar:", page.inner_text(".bulk-bar").replace("\n", " | "))
		main = page.locator(".main").bounding_box()
		table_top = page.locator(".review-table").bounding_box()
		clip = {"x": main["x"], "y": 0, "width": main["width"], "height": table_top["y"] + 34 + 33 * 6}
		shot(page, "results-bulk-bar", settle=300, clip=clip)


def results_set_value():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		open_review(page, "all")
		page.wait_for_timeout(600)
		tick_range(page, 1, 40)
		page.click(".bulk-bar button:has-text('Set value')")
		page.wait_for_selector(".dialog select#bulk-set-column", timeout=5000)
		page.select_option(".dialog select#bulk-set-column", "Set")
		page.wait_for_timeout(300)
		page.click(".dialog .option-bubble:has-text('B')")
		page.wait_for_timeout(400)
		park_mouse(page, *SIDE)
		print("  dialog:", page.inner_text(".dialog").replace("\n", " | "))
		shot(page, "results-set-value", settle=300, element=page.locator(".dialog"), pad=10)


def results_hw_ai():
	"""A batch read offline whose template has a box only AI can read: the AI line under the top bar.

	Made for the shot and removed after it: a copy of the class test template whose Class and
	Test_Date boxes are one AI box holding both values, and 8 class-test scans processed offline
	(the results list is put back as it was). AI shows as set up (common.session(ai=True)); nothing
	is sent anywhere.
	"""
	import shutil

	import agent_client as api

	work = WORK / "hw_ai"
	if work.exists():
		shutil.rmtree(work)
	run_in = work / "in" / "Class Test - Section C"
	run_in.mkdir(parents=True)
	for path in sorted(Path(SCANS_TEST).glob("*.jpg"))[:8]:
		shutil.copy2(path, run_in / path.name)
	out = work / "out" / "Class Test - Section C"
	PATH_MAP.insert(0, (str(work / "out"), r"C:\Users\Teacher\Downloads\CRATOR Results"))
	PATH_MAP.insert(0, (str(work / "in"), r"D:\Scans"))
	registry = (DEMO / "userdata" / "recent_runs.json").read_text(encoding="utf-8")
	template_id = api.call("POST", "/api/templates/class-test-50-questions/duplicate", {"name": "Class Test - contact box"})["template"]["id"]
	try:
		document = api.call("GET", f"/api/templates/{template_id}")["document"]
		zones = [zone for zone in document["crator"]["zones"] if zone["name"] not in ("Class", "Test_Date")]
		zones.append({"id": "hw_class_date", "kind": "handwriting", "name": "Class and date", "engine": "gemini", "rect": [326, 273, 891, 72],
		              "outputs": [{"name": "Class", "hint": "class or section"}, {"name": "Test_Date", "hint": "date of the test"}]})
		document["crator"]["zones"] = zones
		api.call("POST", "/api/templates", {"document": document, "id": template_id})
		p = prefs(templateId=template_id, inputDir=str(run_in), outputDir=str(out), handwriting="local")
		with session(storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			page.wait_for_selector(".current-template h2", timeout=15000)
			page.click("button:has-text('Start processing')")
			page.wait_for_function("() => (document.querySelector('.sticky-col section.panel')?.innerText || '').includes('Finished')", timeout=180000)
		with session(scale=2, storage={"crator-prefs-v2": p}, ai=True) as page:
			goto(page, "#/results?" + urllib.parse.urlencode({"dir": str(out)}), 1200)
			page.wait_for_selector(".review-table tbody tr", timeout=15000)
			page.wait_for_selector(".hw-strip", timeout=10000)
			page.wait_for_timeout(1500)
			wait_images(page)
			park_mouse(page, *SIDE)
			print("  line:", page.inner_text(".hw-strip").replace("\n", " | "))
			top = page.locator(".topbar").bounding_box()
			strip = page.locator(".hw-strip").bounding_box()
			clip = {"x": top["x"], "y": top["y"], "width": top["width"], "height": strip["y"] + strip["height"] + 56 - top["y"]}
			shot(page, "results-hw-ai", settle=300, clip=clip)
	finally:
		api.call("DELETE", f"/api/templates/{template_id}")
		(DEMO / "userdata" / "recent_runs.json").write_text(registry, encoding="utf-8")
		shutil.rmtree(work, ignore_errors=True)


SHOTS = {
	"results-hw-ai": results_hw_ai,
	"results-list": results_list,
	"results-review": results_review,
	"results-filters": results_filters,
	"results-table": results_table,
	"results-viewer": results_viewer,
	"results-field-editor": results_field_editor,
	"results-bulk-bar": results_bulk_bar,
	"results-set-value": results_set_value,
}

if __name__ == "__main__":
	runner(SHOTS)
