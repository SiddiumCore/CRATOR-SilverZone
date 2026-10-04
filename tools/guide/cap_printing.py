"""Print screenshots (built-in designed templates, synthetic class lists)."""
import json
import shutil

from common import *

P = prefs()
PRINT_OUT = WORK / "print_out"
PATH_MAP.insert(0, (str(PRINT_OUT), r"D:\Exams\Printed sheets"))
LIST_OK = WORK / "class-list.csv"
CHECK_H = 1420
DONE_H = 820
LIST_BAD = WORK / "class-list-errors.csv"
NAMES = ["Aarav Mehta", "Isha Kapoor", "Kabir Sen", "Meera Pillai", "Rohan Bhat", "Sanya Kulkarni", "Vivaan Arora",
         "Zoya Qureshi", "Arjun Menon", "Diya Chopra", "Neel Varma", "Tara Bose"]


def write_lists():
	rows = ["Roll,Name,Paper_Type"] + [f"{26010101 + i},{NAMES[i]},{['AA', 'BB', 'CC', 'DD'][i % 4]}" for i in range(12)]
	LIST_OK.write_text("\n".join(rows) + "\n", encoding="utf-8")
	bad = ["Roll,Name"]
	for i in range(10):
		roll = "" if i in (6, 8) else ("260101044" if i == 3 else str(26010101 + i))
		bad.append(f"{roll},{NAMES[i]}")
	LIST_BAD.write_text("\n".join(bad) + "\n", encoding="utf-8")


def open_print(page, template):
	goto(page, f"#/templates/print/{template}", 1500)
	page.wait_for_selector(".pr-settings", timeout=20000)
	page.wait_for_timeout(800)


def wait_ready(page):
	page.wait_for_function("() => !document.querySelector('.pr-section-head .spinner, .pr-preview-spinner')", timeout=30000)
	page.wait_for_function("() => { const i = document.querySelector('.pr-paper img'); return i && i.complete && i.naturalWidth > 0 && !i.classList.contains('loading'); }", timeout=30000)
	page.wait_for_timeout(800)


def section(page, title):
	return page.locator(".pr-section", has=page.locator("h2", has_text=title)).first


def use_list(page, path):
	page.locator(".pr-settings button:has-text('From a list')").click()
	page.wait_for_timeout(400)
	page.set_input_files(".pr-settings input[type=file]", str(path))
	page.wait_for_selector(".pr-file", timeout=15000)
	page.wait_for_timeout(1500)


def printing_tour():
	with session(storage={"crator-prefs-v2": P}) as page:
		open_print(page, "designer-jee-pattern")
		page.locator(".preset-row .chip", has_text="100").first.click()
		wait_ready(page)
		park_mouse(page, 115, 600)
		print("  settings:", page.inner_text(".pr-settings").replace("\n", " | ")[:500])
		shot(page, "printing-tour", settle=500)


def printing_list():
	write_lists()
	with session(scale=2, height=1000, storage={"crator-prefs-v2": P}) as page:
		open_print(page, "designer-jee-pattern")
		use_list(page, LIST_OK)
		wait_ready(page)
		park_mouse(page, 115, 600)
		sec = section(page, "What to print")
		print("  section:", sec.inner_text().replace("\n", " | "))
		shot(page, "printing-list", settle=300, element=sec, pad=4)


def printing_serials():
	with session(scale=2, storage={"crator-prefs-v2": P}) as page:
		open_print(page, "designer-jee-pattern")
		page.locator(".preset-row .chip", has_text="100").first.click()
		wait_ready(page)
		park_mouse(page, 115, 600)
		sec = section(page, "Serial numbers")
		print("  section:", sec.inner_text().replace("\n", " | "))
		shot(page, "printing-serials", settle=300, element=sec, pad=4)


def printing_check():
	write_lists()
	with session(scale=2, height=CHECK_H, storage={"crator-prefs-v2": P}) as page:
		open_print(page, "designer-jee-pattern")
		use_list(page, LIST_BAD)
		page.wait_for_selector(".pr-issues", timeout=20000)
		page.wait_for_function("() => !document.querySelector('.pr-section-head .spinner')", timeout=30000)
		page.wait_for_timeout(1000)
		sec = section(page, "Check")
		sec.scroll_into_view_if_needed()
		page.wait_for_timeout(400)
		print("  layout:", page.evaluate("() => [document.querySelector('.pr-settings').scrollHeight, document.querySelector('.pr-settings').clientHeight]"))
		park_mouse(page, 115, 600)
		print("  check:", sec.inner_text().replace("\n", " | "))
		print("  footer:", page.inner_text(".pr-footer").replace("\n", " | "))
		clip = union_box(sec.bounding_box(), page.locator(".pr-footer").bounding_box(), pad=4, page=page)
		shot(page, "printing-check", settle=300, clip=clip)


def printing_done():
	if PRINT_OUT.exists():
		shutil.rmtree(PRINT_OUT)
	PRINT_OUT.mkdir()
	with session(scale=2, height=DONE_H, storage={"crator-prefs-v2": P}) as page:
		page.route("**/api/pick/folder", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"path": str(PRINT_OUT)})))
		open_print(page, "designer-quick-test-50")
		page.locator(".preset-row .chip", has_text="10").first.click()
		wait_ready(page)
		section(page, "Save to").locator("button:has-text('Change')").click()
		page.wait_for_timeout(600)
		page.locator(".pr-footer button:has-text('Generate PDF')").click()
		page.wait_for_selector(".pr-done", timeout=120000)
		page.wait_for_timeout(500)
		page.wait_for_function("() => !document.querySelector('.toast')", timeout=15000)
		park_mouse(page, 115, 600)
		save = section(page, "Save to")
		save.scroll_into_view_if_needed()
		page.wait_for_timeout(300)
		print("  done:", page.inner_text(".pr-done").replace("\n", " | "))
		clip = union_box(save.bounding_box(), page.locator(".pr-footer").bounding_box(), pad=4, page=page)
		shot(page, "printing-done", settle=300, clip=clip)
	print("  files:", [p.name for p in PRINT_OUT.iterdir()])


SHOTS = {
	"printing-tour": printing_tour,
	"printing-list": printing_list,
	"printing-serials": printing_serials,
	"printing-check": printing_check,
	"printing-done": printing_done,
}

if __name__ == "__main__":
	runner(SHOTS)
