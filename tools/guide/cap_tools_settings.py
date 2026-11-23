"""Tools + Settings screenshots."""
import json
import shutil

from common import *

JPG_OUT = WORK / "jpg_out"
PATH_MAP.insert(0, (str(JPG_OUT), r"D:\Scans\Compressed"))


def mock_picker(page, answers):
	queue = list(answers)

	def handle(route):
		path = queue.pop(0) if queue else answers[-1]
		route.fulfill(status=200, content_type="application/json", body=json.dumps({"path": path}))

	page.route("**/api/pick/folder", handle)


def tools_compress():
	if JPG_OUT.exists():
		shutil.rmtree(JPG_OUT)
	JPG_OUT.mkdir()
	try:
		with session(storage={"crator-prefs-v2": prefs()}) as page:
			mock_picker(page, [SCANS_EXAM, str(JPG_OUT)])
			goto(page, "#/tools", 1000)
			page.locator("button:has-text('Browse')").nth(0).click()
			page.wait_for_timeout(400)
			page.locator("button:has-text('Browse')").nth(1).click()
			page.wait_for_timeout(400)
			page.click("button:has-text('Start compression')")
			page.wait_for_selector("text=Compression finished.", timeout=180000)
			page.wait_for_timeout(1500)
			page.wait_for_function("() => !document.querySelector('.toast')", timeout=15000)
			park_mouse(page, 115, 600)
			print("  progress:", page.locator("section.panel", has=page.locator("h2", has_text="Progress")).inner_text().replace("\n", " | "))
			shot(page, "tools-compress", settle=400)
	finally:
		n = sum(1 for _ in JPG_OUT.rglob("*.jpg"))
		print("  compressed files written:", n)
		shutil.rmtree(JPG_OUT, ignore_errors=True)


def tools_match_report():
	with session(storage={"crator-prefs-v2": prefs()}) as page:
		mock_picker(page, [str(DEMO / "scans")])
		goto(page, "#/tools", 1000)
		page.click("button:has-text('File name check')")
		page.wait_for_timeout(500)
		page.locator("button:has-text('Browse')").nth(0).click()
		page.wait_for_timeout(400)
		page.click("button:has-text('Run check')")
		page.wait_for_selector("text=Folders", timeout=60000)
		page.wait_for_timeout(1200)
		park_mouse(page, 115, 600)
		shot(page, "tools-match-report", settle=400)


def settings_page():
	# The whole page, down to Templates (Licence, Legal information and Updates came first in 2026; Processing defaults
	# holds the handwriting choice since ADR-067).
	with session(height=2040) as page:
		page.evaluate("() => 0")
		goto(page, "#/settings", 1500)
		page.wait_for_selector("text=AI handwriting (optional)", timeout=10000)
		park_mouse(page, 115, 600)
		print("  main scrollHeight", page.evaluate("document.querySelector('.main').scrollHeight"))
		shot(page, "settings-page", settle=600)


def ai_panel(page, shot_id):
	goto(page, "#/settings", 1500)
	page.wait_for_selector("text=AI handwriting (optional)", timeout=10000)
	panel = page.locator("section.panel", has=page.locator("h2", has_text="AI handwriting")).first
	panel.scroll_into_view_if_needed()
	page.wait_for_timeout(400)
	park_mouse(page, 115, 600)
	shot(page, shot_id, settle=400, element=panel, pad=6)


def settings_gemini():
	"""The AI panel before AI is set up: the key box (masked, with the eye button)."""
	with session(scale=2) as page:
		ai_panel(page, "settings-gemini")


def settings_ai_on():
	"""The AI panel once AI is set up (a key pasted in Settings)."""
	with session(scale=2, ai=True) as page:
		ai_panel(page, "settings-ai-on")


SHOTS = {
	# "tools-compress": JPG compression moved to the Process screen (11 November 2026).
	"tools-match-report": tools_match_report,
	"settings-page": settings_page,
	"settings-gemini": settings_gemini,
	"settings-ai-on": settings_ai_on,
}

if __name__ == "__main__":
	runner(SHOTS)
