"""Template drawer screenshots (blurred EBSR fixture)."""
from common import *

# The repository's blurred EBSR test fixture (school, student and contact details blurred).
FIXTURE = str(REPO / "tests" / "fixtures" / "ebsr" / "ebsr_filled.jpg")
P = prefs()


def upload(page):
	goto(page, "#/templates/draw", 1200)
	page.set_input_files("input[type=file]", FIXTURE)
	page.wait_for_selector("img[alt='Aligned sheet']", timeout=60000)
	page.wait_for_function("() => { const i = document.querySelector(\"img[alt='Aligned sheet']\"); return i && i.complete && i.naturalWidth > 0; }", timeout=30000)
	page.wait_for_timeout(800)


def start_drawing(page, autodetect=True):
	upload(page)
	page.click("button:has-text('Start drawing')")
	page.wait_for_selector(".ed-stage", timeout=30000)
	page.wait_for_timeout(1500)
	wait_images(page)
	if autodetect:
		page.click(".topbar button:has-text('Auto-detect')")
		page.wait_for_selector(".toast", timeout=60000)
		print("  toast:", page.inner_text(".toast").replace("\n", " | "))
		page.wait_for_function("() => !document.querySelector('.toast')", timeout=30000)
		page.wait_for_timeout(500)


def page_point(page, px, py):
	box = page.evaluate(
		"() => { const s = document.querySelector('.ed-stage'); const r = s.getBoundingClientRect();"
		" return {x: r.x, y: r.y, w: r.width, pw: s.offsetWidth}; }"
	)
	scale = box["w"] / box["pw"]
	return box["x"] + px * scale, box["y"] + py * scale


def drag_page(page, a, b):
	x1, y1 = page_point(page, *a)
	x2, y2 = page_point(page, *b)
	page.mouse.move(x1, y1)
	page.mouse.down()
	page.mouse.move((x1 + x2) / 2, (y1 + y2) / 2, steps=6)
	page.mouse.move(x2, y2, steps=8)
	page.mouse.up()
	page.wait_for_timeout(800)


def layers(page):
	return [t.replace("\n", " · ") for t in page.locator(".ws-layer .ws-layer-text").all_inner_texts()]


def layer(page, name):
	return page.locator(".ws-layer", has=page.locator(".ws-layer-name", has_text=name)).first


def fit(page):
	page.click(".ws-status button[aria-label='Fit the sheet']")
	page.wait_for_timeout(600)


def drawer_explore():
	with session(storage={"crator-prefs-v2": P}) as page:
		start_drawing(page)
		print("  layers:", layers(page))
		print("  stage:", page.evaluate("(() => { const s = document.querySelector('.ed-stage'); return [s.offsetWidth, s.offsetHeight]; })()"))
		park_mouse(page, 115, 600)
		shot(page, "_drawer_explore", settle=500)


def drawer_upload():
	with session(height=1240, storage={"crator-prefs-v2": P}) as page:
		upload(page)
		page.wait_for_timeout(400)
		park_mouse(page, 115, 600)
		print("  main scroll", page.evaluate("[document.querySelector('.main').scrollTop, document.querySelector('.main').scrollHeight]"))
		shot(page, "drawer-upload", settle=500)


def drawer_workspace():
	# The Template panel (nothing selected) is longer than the properties pane since the
	# Light marks setting: with the default split (280 px of layers) the pane would end
	# inside its example bubbles. 286 px cuts it cleanly after the level's description.
	with session(storage={"crator-prefs-v2": P, "crator-drawer-layers-height": "286"}) as page:
		start_drawing(page)
		fit(page)
		park_mouse(page, 115, 600)
		shot(page, "drawer-workspace", settle=500)


def drawer_light_marks():
	"""Template settings > Reading: Light marks on Sensitive and the Second mark pictures."""
	storage = {"crator-prefs-v2": P, "crator-drawer-layers-height": "150"}
	with session(scale=2, height=1500, storage=storage) as page:
		start_drawing(page, autodetect=False)
		page.keyboard.press("Escape")
		section = page.locator(".inspector-section", has=page.locator("h4", has_text="Reading")).first
		section.scroll_into_view_if_needed()
		section.locator(".segmented button:text-is('Sensitive')").click()
		section.locator(".second-mark .segmented button:text-is('Always flag')").click()
		page.wait_for_timeout(500)
		wait_images(page)
		park_mouse(page, 5, 995)
		shot(page, "drawer-light-marks", settle=400, element=section, pad=0)


def drawer_tool_rail():
	with session(scale=2, storage={"crator-prefs-v2": P}) as page:
		start_drawing(page)
		page.click(".ws-rail-toggle")
		page.wait_for_timeout(600)
		item = page.locator(".ws-rail-item[aria-label='Questions']").first
		item.hover()
		page.wait_for_selector(".tooltip", timeout=5000)
		page.wait_for_timeout(1000)
		rail = page.locator(".ws-rail").bounding_box()
		tip = page.locator(".tooltip").bounding_box()
		clip = union_box(rail, tip, pad=8, page=page)
		clip["x"] = rail["x"]
		clip["width"] = tip["x"] + tip["width"] + 12 - rail["x"]
		shot(page, "drawer-tool-rail", settle=200, clip=clip)
		page.click(".ws-rail-toggle")  # back to names shown (remembered)
		page.wait_for_timeout(300)


def drawer_field_panel():
	with session(scale=2, height=1100, storage={"crator-prefs-v2": P, "crator-drawer-layers-height": "150"}) as page:
		start_drawing(page)
		layer(page, "Questions 11").locator(".ws-layer-main").click()
		page.wait_for_timeout(800)
		park_mouse(page, 115, 600)
		pane = page.locator(".editor-side .ws-split-pane").first.bounding_box()
		line = page.locator(".editor-side .inspector :text('Q11, Q12')").first.bounding_box()
		clip = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": line["y"] + line["height"] + 14 - pane["y"]}
		shot(page, "drawer-field-panel", settle=300, clip=clip)


def drawer_paper_type():
	with session(scale=2, height=1000, storage={"crator-prefs-v2": P}) as page:
		start_drawing(page, autodetect=False)
		page.keyboard.press("c")
		page.wait_for_timeout(300)
		drag_page(page, (45, 640), (235, 815))
		park_mouse(page, 115, 600)
		insp = page.locator(".editor-side .inspector")
		print("  inspector:", insp.inner_text().replace("\n", " | ")[:700])
		pane = page.locator(".editor-side .ws-split-pane").first.bounding_box()
		nxt = page.locator(".editor-side .inspector :text-is('Bubble values')").first.bounding_box()
		clip = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": nxt["y"] - pane["y"] - 14}
		shot(page, "drawer-paper-type", settle=300, clip=clip)


def drawer_zone_panel():
	with session(scale=2, height=1180, storage={"crator-prefs-v2": P, "crator-drawer-layers-height": "150"}) as page:
		start_drawing(page, autodetect=False)
		page.keyboard.press("w")
		page.wait_for_timeout(300)
		drag_page(page, (40, 100), (600, 190))
		page.fill("input[aria-label='Zone name']", "Student_Name")
		page.keyboard.press("Enter")
		page.wait_for_timeout(500)
		page.locator(".editor-side .inspector button:has-text('Offline')").click()
		page.wait_for_timeout(400)
		page.select_option(".editor-side .inspector select:near(:text('Kind of text'))", label="Name (letters)")
		page.wait_for_timeout(600)
		insp = page.locator(".editor-side .inspector")
		print("  inspector:", insp.inner_text().replace("\n", " | ")[:1200])
		park_mouse(page, 115, 600)
		pane = page.locator(".editor-side .ws-split-pane").first.bounding_box()
		last = page.locator(".editor-side .inspector button:has-text('Delete')").last.bounding_box()
		clip = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": min(pane["height"], last["y"] + last["height"] + 16 - pane["y"])}
		shot(page, "drawer-zone-panel", settle=300, clip=clip)


def zoom_label(page):
	return int(page.inner_text(".ws-zoom-value").strip().rstrip("%"))


def drawer_outside_frame():
	with session(width=1920, storage={"crator-prefs-v2": P}) as page:
		start_drawing(page)
		fit(page)
		canvas_box = page.locator(".ed-canvas").bounding_box()
		page.mouse.move(canvas_box["x"] + canvas_box["width"] / 2, canvas_box["y"] + canvas_box["height"] - 66)
		page.keyboard.down("Control")
		for _ in range(40):
			if zoom_label(page) >= 76:
				break
			page.mouse.wheel(0, -15)
			page.wait_for_timeout(120)
		page.keyboard.up("Control")
		page.wait_for_timeout(500)
		print("  zoom:", zoom_label(page))
		park_mouse(page, 115, 600)
		shot(page, "drawer-outside-frame", settle=400, element=page.locator(".ed-canvas"), pad=0)


def drawer_arrange():
	with session(storage={"crator-prefs-v2": P}) as page:
		start_drawing(page)
		fit(page)
		layer(page, "Questions 1-10").locator(".ws-layer-main").click()
		page.wait_for_timeout(300)
		layer(page, "Questions 41-50").locator(".ws-layer-main").click(modifiers=["Shift"])
		page.wait_for_timeout(800)
		park_mouse(page, 115, 600)
		print("  options:", page.inner_text(".ws-options").replace("\n", " | "))
		shot(page, "drawer-arrange", settle=400)


def drawer_layers():
	with session(scale=2, height=1000, storage={"crator-prefs-v2": P, "crator-drawer-layers-height": "590"}) as page:
		start_drawing(page)
		layer(page, "barcode_1").locator(".ws-layer-toggle").first.click()
		page.wait_for_timeout(300)
		layer(page, "barcode_2").locator(".ws-layer-toggle").nth(1).click()
		page.wait_for_timeout(300)
		layer(page, "Questions 1-10").locator(".ws-layer-main").click()
		page.wait_for_timeout(600)
		park_mouse(page, 115, 600)
		pane = page.locator(".editor-side .ws-split-pane").nth(1).bounding_box()
		last = page.locator(".ws-layer").last.bounding_box()
		clip = {"x": pane["x"], "y": pane["y"], "width": pane["width"], "height": last["y"] + last["height"] + 8 - pane["y"]}
		shot(page, "drawer-layers", settle=300, clip=clip)


def drawer_shortcuts():
	with session(scale=2, height=1000, storage={"crator-prefs-v2": P}) as page:
		start_drawing(page)
		page.click(".ws-options button[aria-label='Keyboard shortcuts']")
		page.wait_for_selector(".dialog", timeout=5000)
		page.wait_for_timeout(600)
		park_mouse(page, 5, 990)
		shot(page, "drawer-shortcuts", settle=300, element=page.locator(".dialog"), pad=10)


SHOTS = {
	"drawer-explore": drawer_explore,
	"drawer-upload": drawer_upload,
	"drawer-workspace": drawer_workspace,
	"drawer-light-marks": drawer_light_marks,
	"drawer-tool-rail": drawer_tool_rail,
	"drawer-field-panel": drawer_field_panel,
	"drawer-paper-type": drawer_paper_type,
	"drawer-zone-panel": drawer_zone_panel,
	"drawer-outside-frame": drawer_outside_frame,
	"drawer-arrange": drawer_arrange,
	"drawer-layers": drawer_layers,
	"drawer-shortcuts": drawer_shortcuts,
}

if __name__ == "__main__":
	runner(SHOTS)
