"""Sheet designer screenshots (built-in starters)."""
import json

from common import *

P = prefs()
BASE_STORE = {"crator-prefs-v2": P, "crator-designer-rail-expanded": "true", "crator-designer-guides": "true", "crator-designer-snap": "true"}


def store(**extra):
	items = dict(BASE_STORE)
	items.update(extra)
	return items


def open_designer(page, preset):
	goto(page, f"#/templates/design?preset={preset}", 1500)
	page.wait_for_selector(".dz-inspector", timeout=20000)
	page.wait_for_selector("svg [data-el], .dz-root", timeout=20000)
	page.wait_for_timeout(1500)
	wait_images(page)


def fit(page):
	page.keyboard.press("Control+0")
	page.wait_for_timeout(600)


def click_el(page, el_id):
	box = page.locator(f"g[data-el='{el_id}']").first.bounding_box()
	page.mouse.click(box["x"] + min(12, box["width"] / 2), box["y"] + min(12, box["height"] / 2))
	page.wait_for_timeout(700)


def inspector_pane(page):
	return page.locator(".dz-inspector .ws-split-pane").first


def designer_start():
	with session(storage=store()) as page:
		goto(page, "#/templates/design", 1500)
		page.wait_for_selector(".dz-start-card", timeout=15000)
		page.wait_for_timeout(1500)
		wait_images(page)
		print("  cards:", page.locator(".dz-start-card").count(), "skeletons:", page.locator(".skeleton").count())
		park_mouse(page, 115, 600)
		shot(page, "designer-start", settle=500)


def designer_editor():
	with session(storage=store()) as page:
		open_designer(page, "designer-quick-test-50")
		fit(page)
		click_el(page, "answers")
		park_mouse(page, 115, 600)
		print("  status:", page.inner_text(".dz-center .ws-status, .dz-center [class*=status]")[:200] if page.locator(".dz-center .ws-status").count() else "?")
		shot(page, "designer-editor", settle=500)


def designer_page_settings():
	with session(scale=2, height=1250, storage=store(**{"crator-designer-layers-height": "120"})) as page:
		open_designer(page, "designer-quick-test-50")
		page.keyboard.press("Escape")
		page.wait_for_timeout(500)
		page.evaluate("() => { const s = document.querySelector('.dz-inspector-scroll'); if (s) s.scrollTop = 0; }")
		park_mouse(page, 115, 600)
		print("  inspector:", inspector_pane(page).inner_text().replace("\n", " | ")[:300])
		pane = inspector_pane(page).bounding_box()
		content = page.evaluate("() => document.querySelector('.dz-inspector-scroll').scrollHeight")
		print("  pane", pane, "content", content)
		area = page.locator(".dz-inspector-scroll textarea").last.bounding_box()
		clip = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": min(pane["height"], area["y"] + area["height"] + 20 - pane["y"])}
		shot(page, "designer-page-settings", settle=300, clip=clip)


def designer_palette_flyout():
	with session(scale=2, width=1920, storage=store(**{"crator-designer-rail-expanded": "false"})) as page:
		open_designer(page, "blank")
		page.locator("[data-rail-group]").first.click()
		page.wait_for_selector(".dz-flyout", timeout=5000)
		page.wait_for_timeout(500)
		page.locator(".dz-flyout-item", has_text="Multiple choice").first.hover()
		page.wait_for_timeout(1200)
		rail = page.locator(".dz-rail-wrap").bounding_box()
		fly = page.locator(".dz-flyout").bounding_box()
		print("  flyout:", page.inner_text(".dz-flyout").replace("\n", " | "))
		if page.locator(".tooltip").count():
			print("  note: tooltip visible")
		clip = {"x": rail["x"], "y": rail["y"], "width": fly["x"] + fly["width"] + 60 - rail["x"], "height": rail["height"]}
		shot(page, "designer-palette-flyout", settle=200, clip=clip)


def designer_inspector_mcq():
	with session(scale=2, height=1000, storage=store(**{"crator-designer-layers-height": "200"})) as page:
		open_designer(page, "designer-quick-test-50")
		click_el(page, "answers")
		page.evaluate("() => { const s = document.querySelector('.dz-inspector-scroll'); if (s) s.scrollTop = 0; }")
		park_mouse(page, 115, 600)
		print("  inspector:", inspector_pane(page).inner_text().replace("\n", " | ")[:400])
		pane = inspector_pane(page).bounding_box()
		stop = page.locator(".dz-inspector :text-is('Statements (surveys)')").first.bounding_box()
		shot(page, "designer-inspector-mcq", settle=300, clip={"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": stop["y"] - 20 - pane["y"]})


def designer_code_source():
	with session(scale=2, height=1000, storage=store(**{"crator-designer-layers-height": "200"})) as page:
		open_designer(page, "designer-survey-20")
		click_el(page, "code")
		page.evaluate("() => { const s = document.querySelector('.dz-inspector-scroll'); if (s) s.scrollTop = 0; }")
		park_mouse(page, 115, 600)
		print("  inspector:", inspector_pane(page).inner_text().replace("\n", " | ")[:500])
		shot(page, "designer-code-source", settle=300, element=inspector_pane(page), pad=0)


def designer_issues():
	with session(storage=store(**{"crator-designer-layers-height": "560"})) as page:
		open_designer(page, "designer-quick-test-50")
		fit(page)
		page.keyboard.press("Escape")
		page.wait_for_timeout(400)
		page.fill("input[aria-label='Marker size']", "14")
		page.keyboard.press("Enter")
		page.wait_for_timeout(1500)
		click_el(page, "footer")
		page.fill("input[aria-label='Font size']", "5")
		page.keyboard.press("Enter")
		page.wait_for_timeout(1500)
		page.keyboard.press("Escape")
		page.wait_for_timeout(400)
		page.locator(".dz-lower-tabs [role=tab]", has_text="Issues").click()
		page.wait_for_timeout(1200)
		page.evaluate("() => { const s = document.querySelector('.dz-inspector-scroll'); if (s) s.scrollTop = 0; }")
		page.wait_for_timeout(300)
		park_mouse(page, 115, 600)
		print("  issues:", page.locator(".dz-inspector .ws-split-pane").nth(1).inner_text().replace("\n", " | ")[:1200])
		shot(page, "designer-issues", settle=500)


EXAMPLE = {
	"design": {
		"version": 1,
		"page": {"size": "A4", "width": 210.0, "height": 297.0, "orientation": "portrait", "margin": 6.0},
		"markers": {"size": 9.0, "inset": 6.0},
		"theme": {"ink": "#1F2937", "accent": "#D7263D", "bubbleLabels": "inside", "font": "Helvetica"},
		"name": "Unit test 3",
		"elements": [
			{"id": "text1", "type": "text", "x": 20, "y": 7, "w": 150, "h": 8, "text": "UNIT TEST 3 · MATHEMATICS", "fontSize": 15, "bold": True},
			{"id": "id1", "type": "id", "x": 20, "y": 22, "title": "ROLL NUMBER", "name": "Roll"},
			{"id": "choice1", "type": "choice", "x": 70, "y": 22, "title": "PAPER TYPE", "name": "Paper_Type", "options": ["AA", "BB", "CC", "DD"], "role": "set"},
			{"id": "handwriting1", "type": "handwriting", "x": 70, "y": 40, "w": 110, "title": "CANDIDATE NAME", "name": "Name", "engine": "local", "charset": "name"},
			{"id": "mcq1", "type": "mcq", "x": 20, "y": 110, "title": "ANSWERS", "questions": 60, "start": 1, "columns": 3},
			{"id": "instructions1", "type": "instructions", "x": 143, "y": 110, "w": 55, "h": 50, "title": "INSTRUCTIONS", "markingGuide": True},
		],
	},
	"name": "Unit test 3", "description": "", "templateId": None, "sourceId": None, "builtin": False,
}


def designer_example():
	"""The worked example, opened as the blank start would open it (the start answer carries the finished elements)."""
	with session(scale=2, storage=store(**{"crator-designer-guides": "false"})) as page:
		def start(route):
			if "preset=" in route.request.url or "templateId=" in route.request.url:
				return route.continue_()
			route.fulfill(status=200, content_type="application/json", body=json.dumps(EXAMPLE))
		page.route("**/api/design/start*", start)
		open_designer(page, "blank")
		fit(page)
		page.keyboard.press("Escape")
		page.wait_for_timeout(1500)
		page.locator(".dz-lower-tabs [role=tab]", has_text="Issues").click()
		page.wait_for_timeout(800)
		print("  issues:", page.locator(".dz-inspector .ws-split-pane").nth(1).inner_text().replace("\n", " | ")[:600])
		park_mouse(page, 115, 600)
		paper = page.locator(".dz-paper-shadow").bounding_box()
		print("  paper box", paper)
		shot(page, "designer-example", settle=400, clip=union_box(paper, pad=18, page=page))


SHOTS = {
	"designer-start": designer_start,
	"designer-editor": designer_editor,
	"designer-page-settings": designer_page_settings,
	"designer-palette-flyout": designer_palette_flyout,
	"designer-inspector-mcq": designer_inspector_mcq,
	"designer-code-source": designer_code_source,
	"designer-issues": designer_issues,
	"designer-example": designer_example,
}

if __name__ == "__main__":
	runner(SHOTS)
