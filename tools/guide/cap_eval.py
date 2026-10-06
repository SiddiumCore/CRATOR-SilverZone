"""Evaluate screenshots."""
import re
import urllib.parse

from common import *
import prep_eval

RES_B = prep_eval.RES_B
SIDE = (115, 600)
KEY = prep_eval.sectionb_key()


def route(dir_, tab):
	return "#/evaluate?" + urllib.parse.urlencode({"dir": dir_, "tab": tab})


def cell(page, q):
	return page.locator(f".key-cell[aria-label='Question {q}']")


def type_key(page):
	"""38 of 50 keyed (14 and 27 skipped, 41-50 open), Q9 two correct options, Q19 counted double."""
	goto(page, route(RES_B, "key"), 1200)
	page.wait_for_selector(".key-cell", timeout=15000)
	cell(page, 1).locator(".key-num").click()
	for q in range(1, 41):
		page.keyboard.press("ArrowRight" if q in (14, 27) else KEY[f"Q{q}"].lower())
		page.wait_for_timeout(30)
	other = "B" if KEY["Q9"] != "B" else "C"
	cell(page, 9).locator(f"button[aria-label='Option {other}']").click(modifiers=["Shift"])
	page.wait_for_timeout(200)
	c20 = cell(page, 19)
	c20.hover()
	c20.locator(".key-more").click()
	page.wait_for_selector(".menu", timeout=5000)
	page.click(".menu button:has-text('Count double')")
	page.wait_for_timeout(300)
	page.evaluate("() => document.activeElement && document.activeElement.blur()")
	page.wait_for_timeout(700)


def evaluate_workspace():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		type_key(page)
		park_mouse(page, *SIDE)
		print("  topbar:", page.inner_text(".topbar").replace("\n", " | "))
		shot(page, "evaluate-workspace", settle=500)


def evaluate_question_menu():
	"""Q19 has weight 1.5, so the menu lists Count double and Clear adjustments."""
	import agent_client as api
	import copy

	ctx = api.call("GET", "/api/eval/context", dir=RES_B)
	config = copy.deepcopy(ctx["config"])
	set_name = next(iter(config["sets"]))
	config["sets"][set_name]["answers"] = {q: v for q, v in KEY.items() if int(q[1:]) <= 40 and q not in ("Q14", "Q27")}
	config["overrides"] = {"Q19": {"weight": 1.5}}
	api.call("POST", "/api/eval/config", {"dir": RES_B, "config": config})
	with session(scale=2, height=1100, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "key"), 1500)
		page.wait_for_selector(".key-cell", timeout=15000)
		page.wait_for_timeout(800)
		c20 = cell(page, 19)
		c20.hover()
		c20.locator(".key-more").click()
		page.wait_for_selector(".menu", timeout=5000)
		page.locator(".menu .scoring-choice", has_text="Bonus: full marks for everyone").hover()
		page.wait_for_selector(".tooltip", timeout=5000)
		page.wait_for_timeout(500)
		print("  menu:", page.inner_text(".menu").replace("\n", " | "))
		clip = union_box(c20.bounding_box(), page.locator(".menu").bounding_box(), page.locator(".tooltip").bounding_box(), pad=14, page=page)
		shot(page, "evaluate-question-menu", settle=200, clip=clip)


def evaluate_quick_entry():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "key"), 1200)
		page.wait_for_selector(".key-cell", timeout=15000)
		page.click("button:has-text('Type answers')")
		page.wait_for_selector(".dialog textarea", timeout=5000)
		page.fill(".dialog textarea", "CABDA BDCCA [AC] B - D")
		page.wait_for_timeout(600)
		park_mouse(page, *SIDE)
		print("  dialog:", page.inner_text(".dialog").replace("\n", " | ")[:600])
		shot(page, "evaluate-quick-entry", settle=300, element=page.locator(".dialog"), pad=10)


# ---- after: python prep_eval.py sectionb (saved key, marking and grading of Section B)

def evaluate_marking():
	with session(height=1520, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "marking"), 1500)
		page.wait_for_selector(".eval-tab[aria-selected=true]", timeout=15000)
		page.wait_for_timeout(1200)
		park_mouse(page, *SIDE)
		print("  body scrollHeight", page.evaluate("document.querySelector('.eval-body').scrollHeight"), "client", page.evaluate("document.querySelector('.eval-body').clientHeight"))
		shot(page, "evaluate-marking", settle=500)


def evaluate_grading():
	"""The whole tab, down to the Student details panel and its preview (the window is made tall enough)."""
	with session(height=1120, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "grading"), 1500)
		page.wait_for_selector(".eval-tab[aria-selected=true]", timeout=15000)
		page.wait_for_selector("#student-details .header-preview-frame img", timeout=20000)
		overflow = page.evaluate("(() => { const body = document.querySelector('.eval-body'); return body.scrollHeight - body.clientHeight; })()")
		page.set_viewport_size({"width": 1440, "height": min(1800, 1120 + max(0, overflow))})
		page.wait_for_timeout(1200)
		park_mouse(page, *SIDE)
		print("  body scrollHeight", page.evaluate("document.querySelector('.eval-body').scrollHeight"), "client", page.evaluate("document.querySelector('.eval-body').clientHeight"))
		shot(page, "evaluate-grading", settle=500)


def evaluate_student_details():
	"""The Student details panel of the graded exam: the ordered list and the live preview of a checked sheet's top."""
	with session(scale=2, height=1000, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_EXAM, "grading"), 1500)
		page.wait_for_selector("#student-details .header-preview-frame img", timeout=20000)
		panel = page.locator("#student-details")
		panel.scroll_into_view_if_needed()
		page.wait_for_timeout(1000)
		park_mouse(page, *SIDE)
		print("  panel:", panel.inner_text().replace("\n", " | ")[:400])
		shot(page, "evaluate-student-details", settle=300, element=panel.locator("section.panel"), pad=6)


def evaluate_results_files():
	with session(scale=2, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "results"), 1500)
		page.wait_for_selector("text=Not graded yet", timeout=15000)
		page.wait_for_timeout(800)
		park_mouse(page, *SIDE)
		panel = page.locator(".eval-body section.panel").first
		shot(page, "evaluate-results-files", settle=300, element=panel, pad=6)


# ---- Final Exam (graded): picker and dashboard

def evaluate_picker():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, "#/evaluate", 1200)
		page.wait_for_selector(".eval-run-card", timeout=10000)
		park_mouse(page, *SIDE)
		shot(page, "evaluate-picker", settle=500)


def open_dashboard(page, height=900):
	goto(page, route(RES_EXAM, "results"), 1500)
	page.wait_for_selector("section.panel:has(h2:text-is('Questions'))", timeout=20000)
	page.wait_for_timeout(1500)


def evaluate_results_dashboard():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		open_dashboard(page)
		bars = page.locator("svg[aria-label='Score distribution'] g:has(rect.chart-bar)")
		heights = [bars.nth(i).locator("rect.chart-bar").bounding_box()["height"] for i in range(bars.count())]
		tallest = heights.index(max(heights))
		target = tallest - 2 if tallest >= 2 else tallest
		print("  bars:", len(heights), "hover index", target)
		box = bars.nth(target).locator("rect.chart-bar").bounding_box()
		page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] - 10)
		page.wait_for_timeout(600)
		print("  readout:", page.inner_text(".chart-readout"))
		shot(page, "evaluate-results-dashboard", settle=500)


def evaluate_results_questions():
	with session(scale=2, height=1100, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(RES_B, "results"), 1500)
		page.wait_for_selector("section.panel:has(h2:text-is('Questions'))", timeout=20000)
		page.wait_for_timeout(1500)
		panel = page.locator("section.panel:has(h2:text-is('Questions'))").first
		panel.scroll_into_view_if_needed()
		row = panel.locator("tr.clickable-row").filter(has=page.locator("td.num.strong", has_text=re.compile(r'^5$'))).first
		print("  miskey rows:", panel.locator("tr:has-text('Possible miskey')").count())
		row.click()
		page.wait_for_timeout(1000)
		panel.scroll_into_view_if_needed()
		page.wait_for_timeout(500)
		park_mouse(page, *SIDE)
		shot(page, "evaluate-results-questions", settle=300, element=panel, pad=6)


def evaluate_student_dialog():
	with session(scale=2, height=1000, storage={"crator-prefs-v2": prefs()}) as page:
		open_dashboard(page)
		panel = page.locator("section.panel:has(h2:text-is('Students'))").first
		panel.scroll_into_view_if_needed()
		page.wait_for_timeout(800)
		rows = panel.locator("tbody tr")
		n = rows.count()
		print("  student rows:", n)
		rows.nth(min(n - 1, 24)).click()
		page.wait_for_selector(".dialog", timeout=10000)
		page.wait_for_timeout(1500)
		park_mouse(page, *SIDE)
		shot(page, "evaluate-student-dialog", settle=300, element=page.locator(".dialog"), pad=10)


def evaluate_checked_sheet():
	"""The student dialog's Checked sheet view (drawn on demand, so the batch need not have written the folder)."""
	with session(scale=2, height=1000, storage={"crator-prefs-v2": prefs()}) as page:
		open_dashboard(page)
		panel = page.locator("section.panel:has(h2:text-is('Students'))").first
		panel.scroll_into_view_if_needed()
		page.wait_for_timeout(800)
		panel.locator("tbody tr").nth(2).click()
		page.wait_for_selector(".dialog", timeout=10000)
		page.locator(".dialog").get_by_role("button", name="Checked sheet", exact=True).click()
		page.wait_for_selector(".checked-sheet-frame .zoom-surface.ready", timeout=20000)
		page.wait_for_timeout(1200)
		park_mouse(page, *SIDE)
		print("  dialog:", page.locator(".dialog-header").inner_text().replace("\n", " | "))
		shot(page, "evaluate-checked-sheet", settle=300, element=page.locator(".dialog"), pad=10)


def evaluate_checked_sheet_detail():
	"""A piece of a checked sheet at full size: boxes, badges and marks on the first answer rows."""
	import agent_client as api

	students = api.call("GET", "/api/eval/students", dir=RES_EXAM, limit=5)["students"]
	query = urllib.parse.urlencode({"dir": RES_EXAM, "index": students[2]["index"]})
	with session(scale=1, width=1600, height=2669) as page:
		page.goto(f"http://127.0.0.1:{AGENT}/api/eval/checked-sheet?{query}", wait_until="load")
		size = page.evaluate("() => { const img = document.images[0]; return [img.naturalWidth, img.naturalHeight]; }")
		page.set_viewport_size({"width": size[0], "height": size[1]})
		page.wait_for_timeout(500)
		box = page.locator("img").bounding_box()
		# The scan starts under the header strip, whose bottom border is a full-width grey line.
		header = page.evaluate("""() => {
			const img = document.images[0];
			const canvas = document.createElement("canvas");
			canvas.width = img.naturalWidth;
			canvas.height = Math.min(img.naturalHeight, 800);
			const context = canvas.getContext("2d");
			context.drawImage(img, 0, 0);
			const edge = (x) => {
				const data = context.getImageData(x, 0, 1, canvas.height).data;
				let last = -1;
				for (let y = 20; y < canvas.height; y++) {
					const line = Math.abs(data[4 * y] - 224) < 8 && Math.abs(data[4 * y + 1] - 229) < 8 && Math.abs(data[4 * y + 2] - 235) < 8;
					if (line) last = y;
					else if (last >= 0) break;
				}
				return last + 1;
			};
			return Math.max(edge(8), edge(img.naturalWidth - 8));
		}""")
		if not 60 <= header <= 400:
			raise RuntimeError(f"the header strip's bottom border was not found (got {header} px): check the clip by eye")
		sheet = size[1] - header
		print("  image:", size, box, "header", header)
		# The answers panel of the exam sheet: the first rows of all four columns, at 1:1.
		clip = {"x": box["x"] + size[0] * 0.075, "y": box["y"] + header + sheet * 0.544, "width": size[0] * 0.85, "height": sheet * 0.13}
		shot(page, "evaluate-checked-sheet-detail", settle=200, clip=clip, keep_paths=True)


def evaluate_sets():
	"""Needs: python make_sets_copy.py make (and remove afterwards)."""
	sets_dir = str(RES / "Final Exam 2026 - Paper types")
	with session(scale=2, height=1000, storage={"crator-prefs-v2": prefs()}) as page:
		goto(page, route(sets_dir, "key"), 1500)
		page.wait_for_selector(".set-chip", timeout=15000)
		page.wait_for_timeout(1200)
		park_mouse(page, *SIDE)
		print("  chips:", [c.replace("\n", " ") for c in page.locator(".set-chip").all_inner_texts()])
		print("  sets panel:", page.locator("aside.eval-key-side").inner_text().replace("\n", " | ")[:600])
		main = page.locator(".eval-key-main section.panel").first.bounding_box()
		bar = page.locator(".set-bar").bounding_box()
		side = page.locator("aside.eval-key-side").bounding_box()
		top = min(main["y"], side["y"])
		bottom = max(bar["y"] + bar["height"] + 120, side["y"] + side["height"])
		clip = {"x": main["x"] - 6, "y": top - 6, "width": side["x"] + side["width"] - main["x"] + 12, "height": bottom - top + 7}
		shot(page, "evaluate-sets", settle=300, clip=clip)


SHOTS = {
	"evaluate-sets": evaluate_sets,
	"evaluate-workspace": evaluate_workspace,
	"evaluate-question-menu": evaluate_question_menu,
	"evaluate-quick-entry": evaluate_quick_entry,
	"evaluate-marking": evaluate_marking,
	"evaluate-grading": evaluate_grading,
	"evaluate-student-details": evaluate_student_details,
	"evaluate-results-files": evaluate_results_files,
	"evaluate-picker": evaluate_picker,
	"evaluate-results-dashboard": evaluate_results_dashboard,
	"evaluate-results-questions": evaluate_results_questions,
	"evaluate-student-dialog": evaluate_student_dialog,
	"evaluate-checked-sheet": evaluate_checked_sheet,
	"evaluate-checked-sheet-detail": evaluate_checked_sheet_detail,
}

if __name__ == "__main__":
	runner(SHOTS)
