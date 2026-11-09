"""Getting started + Process screenshots."""
import json
import re
import shutil

from common import *

USERDATA = DEMO / "userdata"
REGISTRY = USERDATA / "recent_runs.json"
OUT = WORK / "out"
RUN_IN = WORK / "run_in"
PATH_MAP.insert(0, (str(RUN_IN), r"D:\Scans"))

EXAM_PREFS = prefs(templateId="final-exam-2026", inputDir=SCANS_EXAM)
CAL_WIDTH = 1000
HW_MIN_DONE = 25


def wait_process_ready(page):
	page.wait_for_selector(".current-template h2", timeout=15000)
	page.wait_for_selector(".recent-item", timeout=15000)
	wait_images(page)


def getting_started_window():
	with session(storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		page.wait_for_selector(".nav-count", timeout=8000)
		park_mouse(page, 700, 60)
		shot(page, "getting-started-window", settle=800)


def getting_started_sidebar_footer():
	with session(scale=2, storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		goto(page, "#/process", 1200)
		page.wait_for_selector(".sidebar-footer .btn", timeout=8000)
		park_mouse(page, 900, 400)
		foot = page.locator(".sidebar-footer").bounding_box()
		side = page.locator(".sidebar").bounding_box()
		clip = {"x": side["x"], "y": foot["y"] - 10, "width": side["width"], "height": side["y"] + side["height"] - (foot["y"] - 10)}
		shot(page, "getting-started-sidebar-footer", settle=600, clip=clip)


def getting_started_reconnect():
	with session(storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		park_mouse(page, 1300, 860)
		page.route("**/health", lambda route: route.abort())
		page.wait_for_selector(".reconnect-overlay", timeout=20000)
		page.wait_for_timeout(1200)
		shot(page, "getting-started-reconnect", settle=300)
		page.unroute("**/health")


def process_tour():
	p = prefs(templateId="final-exam-2026", inputDir=SCANS_EXAM, outputDir=None, formats=["csv", "xlsx"])
	with session(height=1280, storage={"crator-prefs-v2": p}) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		park_mouse(page, 1300, 1260)
		print("  main scrollHeight", page.evaluate("document.querySelector('.main').scrollHeight"))
		shot(page, "process-tour", settle=800)


def process_template_picker():
	with session(height=1080, storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		goto(page, "#/process", 1000)
		wait_process_ready(page)
		page.click("button:has-text('Change')")
		page.wait_for_selector(".dialog .tpl-card", timeout=8000)
		page.wait_for_timeout(800)
		wait_images(page)
		park_mouse(page, 5, 1075)
		dialog = page.locator(".dialog")
		print("  dialog box", dialog.bounding_box())
		shot(page, "process-template-picker", settle=600, element=dialog, pad=10)


def process_reading():
	with session(scale=2, height=1180, storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		goto(page, "#/process", 1000)
		wait_process_ready(page)
		page.locator(".reading-toggle").click()
		section = page.locator(".reading-settings")
		section.scroll_into_view_if_needed()
		wait_images(page)
		park_mouse(page, 5, 1175)
		shot(page, "process-reading", settle=400, element=section, pad=6)


def open_test(page, count=5):
	page.click("button:has-text('Test on samples')")
	page.wait_for_selector(".dialog .test-setup", timeout=8000)
	if count != 5:
		page.fill(".dialog input[aria-label='Number of sample sheets']", str(count))
		page.keyboard.press("Enter")
	page.click(".dialog button:has-text('Run test')")
	page.wait_for_selector(".dialog .test-item", timeout=30000)
	page.wait_for_timeout(800)


def pick_flagged(page):
	items = page.locator(".dialog .test-item")
	n = items.count()
	texts = [items.nth(i).inner_text().replace("\n", " ") for i in range(n)]
	print("  samples:", texts)
	for i, t in enumerate(texts):
		if "Needs review" in t:
			items.nth(i).click()
			page.wait_for_timeout(700)
			return True
	return False


def test_dialog_flow(page):
	goto(page, "#/process", 1000)
	wait_process_ready(page)
	open_test(page, 5)
	if not pick_flagged(page):
		page.click(".dialog button:has-text('Close')")
		page.wait_for_timeout(400)
		open_test(page, 12)
		assert pick_flagged(page), "no flagged sample"
	page.click(".dialog .values-row.has-issue")
	page.wait_for_timeout(1500)
	wait_images(page)


def process_test_dialog():
	with session(height=1080, storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		test_dialog_flow(page)
		for _ in range(4):
			page.click(".dialog button[aria-label='Zoom out']")
			page.wait_for_timeout(250)
		page.wait_for_timeout(800)
		park_mouse(page, 5, 1075)
		dialog = page.locator(".dialog")
		print("  dialog box", dialog.bounding_box())
		shot(page, "process-test-dialog", settle=600, element=dialog, pad=10)


def process_calibrate():
	with session(scale=2, width=CAL_WIDTH, storage={"crator-prefs-v2": EXAM_PREFS}) as page:
		test_dialog_flow(page)
		page.click(".dialog button[aria-label='Move right']")
		page.wait_for_timeout(300)
		page.click(".dialog button[aria-label='Move right']")
		page.wait_for_selector(".dialog .calibrate-save", timeout=8000)
		page.wait_for_timeout(2500)  # automatic re-test
		page.wait_for_function("() => !document.querySelector('.dialog .btn.loading, .dialog [aria-busy=true]')", timeout=15000)
		print("  offset:", page.inner_text(".dialog .nudge-value"))
		park_mouse(page, 5, 890)
		bar = page.locator(".dialog .calibrate-bar")
		print("  bar box", bar.bounding_box())
		shot(page, "process-calibrate", settle=500, element=bar, pad=6)
		page.click(".dialog button:has-text('Discard')")
		page.wait_for_timeout(500)


def process_output_panel():
	# AI set up, so Read offline first, then send to AI and When the batch is done show as a teacher with a key sees them.
	p = prefs(templateId="class-test-50-questions", inputDir=SCANS_TEST)
	with session(scale=2, height=1700, storage={"crator-prefs-v2": p}, ai=True) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		page.wait_for_function("() => document.body.innerText.includes('reader processes')", timeout=10000)
		park_mouse(page, 1430, 1690)
		panel = page.locator("section.panel", has=page.locator("h2", has_text="Output")).first
		shot(page, "process-output-panel", settle=600, element=panel, pad=6)


def check_start(page):
	page.wait_for_timeout(1500)
	err = page.locator(".notice.error")
	if err.count():
		raise RuntimeError("start failed: " + err.first.inner_text())


def save_registry():
	return REGISTRY.read_text(encoding="utf-8")


def restore_registry(text):
	REGISTRY.write_text(text, encoding="utf-8")


def process_running():
	src = Path(SCANS_TEST)
	run_in = RUN_IN / "Class Test - Section B"
	if run_in.exists():
		shutil.rmtree(run_in)
	run_in.mkdir(parents=True)
	n = 0
	for rep in range(5):
		for f in sorted(src.glob("*.jpg")):
			n += 1
			shutil.copy2(f, run_in / f"CT_{n:03d}.jpg")
	out = WORK / "o2" / "Class Test - Section B"
	if out.parent.exists():
		shutil.rmtree(out.parent)
	registry = save_registry()
	p = prefs(templateId="class-test-50-questions", inputDir=str(run_in), outputDir=str(out), workersMode="custom", workers=1)
	try:
		with session(scale=2, storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			page.click("button:has-text('Start processing')")
			check_start(page)
			panel = page.locator(".sticky-col section.panel").first
			best = None
			for _ in range(120):
				page.wait_for_timeout(250)
				info = page.evaluate("""() => {
					const p = document.querySelector('.sticky-col section.panel');
					if (!p) return null;
					const t = p.querySelector('.panel-title h2, .panel-title')?.textContent || '';
					return {title: t, text: p.innerText};
				}""")
				if not info:
					continue
				txt = info["text"]
				has_rate = "Sheets / min" in txt and not txt.split("Sheets / min")[0].strip().endswith("-")
				try:
					done = int(txt.split("Class Test - 50 questions")[1].strip().split("\n")[0].replace(",", ""))
				except (IndexError, ValueError):
					done = 0
				# "Handwriting (offline)  260 / 400": the reader is named after the label.
				found = re.search(r"Handwriting(?: \((?:offline|AI)\))?\s+([\d,]+)\s*/", txt)
				hw = int(found.group(1).replace(",", "")) if found else -1
				print("   poll", done, hw, has_rate)
				if "Handwriting" in txt and has_rate and done >= HW_MIN_DONE and 0 < hw < 180 and ("Processing" in info["title"] or "Writing results" in info["title"]):
					park_mouse(page, 5, 890)
					shot(page, "process-running", settle=150, element=panel, pad=6)
					best = info
					break
			print("  state at capture:", json.dumps(best)[:400] if best else "NOT CAPTURED")
			page.wait_for_function("() => document.body.innerText.includes('Finished') || document.body.innerText.includes('Stopped')", timeout=180000)
	finally:
		restore_registry(registry)


def process_finished():
	out = WORK / "o1" / "Final Exam 2026 - Class 10"
	if out.parent.exists():
		shutil.rmtree(out.parent)
	registry = save_registry()
	p = prefs(templateId="final-exam-2026", inputDir=SCANS_EXAM, outputDir=str(out), handwriting="off")
	try:
		with session(scale=2, storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			page.click("button:has-text('Start processing')")
			check_start(page)
			page.wait_for_function("() => document.querySelector('.sticky-col section.panel')?.innerText.includes('Finished')", timeout=180000)
			page.wait_for_timeout(6000)  # let the success toast (if any) go away
			page.wait_for_function("() => !document.querySelector('.toast')", timeout=15000)
			park_mouse(page, 5, 890)
			panel = page.locator(".sticky-col section.panel").first
			print("  panel:", panel.inner_text().replace("\n", " | "))
			shot(page, "process-finished", settle=300, element=panel, pad=6)
	finally:
		restore_registry(registry)


def process_replace_warning():
	import agent_client as api

	items = list(range(30))
	print("  verify:", api.bulk(RES_EXAM, items, "verify")["changed"])
	print("  peek:", api.call("GET", "/api/runs/peek", dir=RES_EXAM))
	p = prefs(templateId="final-exam-2026", inputDir=SCANS_EXAM, outputDir=RES_EXAM)
	try:
		with session(scale=2, storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			page.click("button:has-text('Start processing')")
			page.wait_for_selector(".dialog:has-text('Replace the results in this folder?')", timeout=10000)
			page.wait_for_timeout(600)
			park_mouse(page, 5, 890)
			print("  dialog:", page.inner_text(".dialog").replace("\n", " | "))
			shot(page, "process-replace-warning", settle=300, element=page.locator(".dialog"), pad=10)
			page.click(".dialog button:has-text('Cancel')")
			page.wait_for_timeout(500)
			assert not page.locator(".dialog").count()
	finally:
		print("  unverify:", api.bulk(RES_EXAM, items, "unverify")["changed"])


SHOTS = {
	"process-reading": process_reading,
	"process-replace-warning": process_replace_warning,
	"getting-started-window": getting_started_window,
	"getting-started-sidebar-footer": getting_started_sidebar_footer,
	"getting-started-reconnect": getting_started_reconnect,
	"process-tour": process_tour,
	"process-template-picker": process_template_picker,
	"process-test-dialog": process_test_dialog,
	"process-calibrate": process_calibrate,
	"process-output-panel": process_output_panel,
	"process-running": process_running,
	"process-finished": process_finished,
}

if __name__ == "__main__":
	runner(SHOTS)
