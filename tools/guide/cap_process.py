"""Getting started + Process screenshots."""
import json
import shutil
from contextlib import contextmanager

from common import *

USERDATA = DEMO / "userdata"
REGISTRY = USERDATA / "recent_runs.json"
OUT = WORK / "out"
RUN_IN = WORK / "run_in"
PATH_MAP.insert(0, (str(RUN_IN), r"D:\Scans"))
# SilverZone (11 November 2026): a scans folder of bundle folders, and output folders for the Process shots.
BUNDLE_IN = WORK / "extra_scans" / "1. Input"
BUNDLES = ("EBDL002", "EBDL004", "MBDL003", "MBDL005")
IDLE_ROOT = WORK / "o3" / "CRATOR Results"  # the Ready list shows the output folder's own name
AGAIN_ROOT = WORK / "o4" / "CRATOR Results"
for _root in (IDLE_ROOT, AGAIN_ROOT):
	PATH_MAP.insert(0, (str(_root), r"C:\Users\Teacher\Downloads\CRATOR Results"))

EXAM_PREFS = prefs(templateId="final-exam-2026", inputDir=SCANS_EXAM)
CAL_WIDTH = 1000
HW_MIN_DONE = 25


def wait_process_ready(page):
	page.wait_for_selector(".current-template h2", timeout=15000)
	page.wait_for_selector(".recent-item", timeout=15000)
	wait_images(page)


def bundle_scans() -> str:
	"""The scans folder of four bundle folders (E2_E4_M3_M5), the exam scans shared out among them."""
	if BUNDLE_IN.exists():
		shutil.rmtree(BUNDLE_IN)
	files = sorted(Path(SCANS_EXAM).glob("*.jpg"))
	for index, name in enumerate(BUNDLES):
		folder = BUNDLE_IN / name
		folder.mkdir(parents=True)
		for number, source in enumerate(files[index::len(BUNDLES)], 1):
			shutil.copy2(source, folder / f"{name}_{number:04d}.jpg")
	return str(BUNDLE_IN)


def bundle_prefs(**patch):
	"""The Process screen with the bundle folders and an empty output folder (nothing is started)."""
	if IDLE_ROOT.exists():
		shutil.rmtree(IDLE_ROOT)
	IDLE_ROOT.mkdir(parents=True)
	return prefs(templateId="final-exam-2026", inputDir=bundle_scans(), outputDir=str(IDLE_ROOT), **patch)


def wait_batch_line(page):
	page.wait_for_selector(".batch-line", timeout=15000)


RUN_PANEL = ".sticky-col section.run-panel"
# The class test of the demo with its Name box set to AI (Class and Date stay Offline), so that With AI check shows
# its usual line. A copy, removed afterwards. No AI request is ever made: the dev agent runs with a dummy
# GEMINI_API_KEY and a dead HTTPS_PROXY, and a run with it is stopped while it reads (before Google's part).
AI_TEMPLATE_ID = "class-test-ai"


@contextmanager
def ai_box_template():
	source = USERDATA / "templates" / "class-test-50-questions"
	target = USERDATA / "templates" / AI_TEMPLATE_ID
	if target.exists():
		shutil.rmtree(target)
	shutil.copytree(source, target)
	path = target / "template.json"
	data = json.loads(path.read_text(encoding="utf-8"))
	data["crator"]["id"] = AI_TEMPLATE_ID
	for zone in data["crator"]["zones"]:
		if zone.get("id") == "name":
			zone["engine"] = "gemini"
	path.write_bytes(json.dumps(data, indent=1).encode("utf-8"))
	try:
		yield AI_TEMPLATE_ID
	finally:
		shutil.rmtree(target, ignore_errors=True)


def run_state(page):
	"""The run panel: its title and, for each part, its name, state (wait/run/done/...) and words."""
	return page.evaluate("""(sel) => {
		const p = document.querySelector(sel);
		if (!p) return null;
		const title = p.querySelector('.panel-title h2')?.textContent?.trim() || '';
		const parts = Array.from(p.querySelectorAll('.run-part')).map((li) => ({
			name: li.querySelector('.run-part-name')?.textContent || '',
			state: (li.className.split(' ').find((c) => c !== 'run-part') || ''),
			text: li.innerText.replace(/\\n/g, ' | '),
			rate: !!li.querySelector('.run-part-meta b'),
		}));
		return {title, parts};
	}""", RUN_PANEL)


def wait_run_end(page, timeout=180000):
	"""The run panel says Done (or Stopped, or Stopped with an error)."""
	page.wait_for_function("""(sel) => {
		const t = document.querySelector(sel + ' .panel-title h2')?.textContent?.trim();
		return t === 'Done' || t === 'Stopped' || t === 'Stopped with an error';
	}""", arg=RUN_PANEL, timeout=timeout)
	return run_state(page)["title"]


def getting_started_window():
	# The Results badge counts the most recently opened batch: the Final Exam (with flagged sheets) for this shot.
	registry = save_registry()
	runs = json.loads(registry)
	latest = max(float(item.get("opened") or 0) for item in runs)
	for item in runs:
		if Path(item["dir"]).name == Path(RES_EXAM).name:
			item["opened"] = latest + 1
	runs.sort(key=lambda item: Path(item["dir"]).name != Path(RES_EXAM).name)  # the list keeps the stored order
	REGISTRY.write_text(json.dumps(runs), encoding="utf-8")
	try:
		with session(storage={"crator-prefs-v2": bundle_prefs()}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			wait_batch_line(page)
			page.wait_for_selector(".nav-count", timeout=8000)
			park_mouse(page, 700, 60)
			shot(page, "getting-started-window", settle=800)
	finally:
		restore_registry(registry)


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
	with session(storage={"crator-prefs-v2": bundle_prefs()}) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		wait_batch_line(page)
		park_mouse(page, 1300, 860)
		page.route("**/health", lambda route: route.abort())
		page.wait_for_selector(".reconnect-overlay", timeout=20000)
		page.wait_for_timeout(1200)
		shot(page, "getting-started-reconnect", settle=300)
		page.unroute("**/health")


def process_tour():
	p = bundle_prefs(formats=["csv", "xlsx"], compressJpg=True)
	with session(height=1280, storage={"crator-prefs-v2": p}) as page:
		goto(page, "#/process", 1200)
		wait_process_ready(page)
		wait_batch_line(page)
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
	# AI set up, and a template with a box set to AI: the Handwriting choice as a teacher with a key sees it.
	with ai_box_template() as template_id:
		p = bundle_prefs()
		p["templateId"] = template_id
		# Tall enough for the whole page: the start bar then sits below the panel instead of over it.
		with session(scale=2, height=2300, storage={"crator-prefs-v2": p}, ai=True) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			page.wait_for_function("() => document.body.innerText.includes('Google AI checks every sheet')", timeout=10000)
			print("  main scrollHeight", page.evaluate("document.querySelector('.main').scrollHeight"))
			park_mouse(page, 1430, 2290)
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
	"""A run of 200 sheets of the class test in one bundle folder (batch M12), With AI check (a box set to AI), JPG
	copies and the move on, read with one worker so that the rows can be seen side by side. Stopped right after the
	capture: nothing is sent to Google and no scan is moved."""
	run_root = RUN_IN / "1. Input"
	bundle = run_root / "MBDL012"
	if RUN_IN.exists():
		shutil.rmtree(RUN_IN)
	bundle.mkdir(parents=True)
	n = 0
	for _rep in range(5):
		for f in sorted(Path(SCANS_TEST).glob("*.jpg")):
			n += 1
			shutil.copy2(f, bundle / f"MBDL012_{n:04d}.jpg")
	out = WORK / "o2"
	if out.exists():
		shutil.rmtree(out)
	out.mkdir(parents=True)
	registry = save_registry()
	try:
		with ai_box_template() as template_id:
			p = prefs(templateId=template_id, inputDir=str(run_root), outputDir=str(out), workersMode="custom", workers=1,
				compressJpg=True, moveScans=True, handwritingMode="ai")
			with session(scale=2, height=1000, storage={"crator-prefs-v2": p}, ai=True) as page:
				goto(page, "#/process", 1200)
				wait_process_ready(page)
				wait_batch_line(page)
				page.click("button:has-text('Start processing')")
				check_start(page)
				panel = page.locator(RUN_PANEL).first
				captured = None
				for _ in range(600):
					page.wait_for_timeout(200)
					state = run_state(page)
					if not state:
						continue
					parts = {part["name"]: part for part in state["parts"]}
					reading = parts.get("Reading sheets", {})
					hw = parts.get("Handwriting", {})
					jpg = parts.get("JPG copies", {})
					print("   poll", state["title"], [(name, part["state"], part["rate"]) for name, part in parts.items()])
					# Reading and handwriting running with their speed known (the copies are quicker: by then they are made, or
					# wait for the reading to end to turn any copy of a sheet scanned upside down).
					both = all(part.get("state") == "run" and part.get("rate") for part in (reading, hw)) and jpg.get("state") in ("run", "done")
					if both and state["title"] == "Processing":
						park_mouse(page, 5, 990)
						shot(page, "process-running", settle=100, element=panel, pad=6)
						captured = state
						break
					if reading.get("state") != "run":
						break
				print("  state at capture:", json.dumps(captured)[:900] if captured else "NOT CAPTURED")
				page.click("button:has-text('Stop')")
				print("  ended:", wait_run_end(page))
	finally:
		restore_registry(registry)
		shutil.rmtree(RUN_IN, ignore_errors=True)


def process_finished():
	"""The Final Exam scans in four bundle folders (E2_E4_M3_M5), no handwriting on that template, JPG copies and the
	move on: the run panel when it is done."""
	out = WORK / "o1"
	if out.exists():
		shutil.rmtree(out)
	out.mkdir(parents=True)
	registry = save_registry()
	p = prefs(templateId="final-exam-2026", inputDir=bundle_scans(), outputDir=str(out), handwritingMode="off",
		compressJpg=True, moveScans=True, workersMode="custom", workers=4)
	try:
		with session(scale=2, height=1000, storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			wait_batch_line(page)
			page.click("button:has-text('Start processing')")
			check_start(page)
			title = wait_run_end(page)
			assert title == "Done", title
			page.wait_for_timeout(6000)  # let the success toast (if any) go away
			page.wait_for_function("() => !document.querySelector('.toast')", timeout=15000)
			park_mouse(page, 5, 990)
			panel = page.locator(RUN_PANEL).first
			print("  panel:", panel.inner_text().replace("\n", " | "))
			shot(page, "process-finished", settle=300, element=panel, pad=6)
	finally:
		restore_registry(registry)


def process_replace_warning():
	"""The same bundles processed again into one output folder: the question (11 November 2026). Read with
	handwriting Off (no AI); 30 sheets of the first reading are verified so the message lists them."""
	import agent_client as api

	if AGAIN_ROOT.exists():
		shutil.rmtree(AGAIN_ROOT)
	registry = save_registry()
	p = prefs(templateId="final-exam-2026", inputDir=bundle_scans(), outputDir=str(AGAIN_ROOT), handwriting="off")
	try:
		with session(scale=2, storage={"crator-prefs-v2": p}) as page:
			goto(page, "#/process", 1200)
			wait_process_ready(page)
			wait_batch_line(page)
			page.click("button:has-text('Start processing')")
			check_start(page)
			assert wait_run_end(page) == "Done"
			record = str(AGAIN_ROOT / "Batches" / "E2_E4_M3_M5")
			print("  verify:", api.bulk(record, list(range(30)), "verify")["changed"])
			page.reload()
			wait_process_ready(page)
			wait_batch_line(page)
			page.click("button:has-text('Start processing')")
			page.wait_for_selector(".dialog:has-text('This batch is already in the output folder')", timeout=10000)
			page.wait_for_timeout(600)
			park_mouse(page, 5, 890)
			print("  dialog:", page.inner_text(".dialog").replace("\n", " | "))
			shot(page, "process-replace-warning", settle=300, element=page.locator(".dialog"), pad=10)
			page.click(".dialog button:has-text('Cancel')")
			page.wait_for_timeout(500)
			assert not page.locator(".dialog").count()
	finally:
		restore_registry(registry)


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
