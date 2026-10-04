"""Using-the-guide screenshots (the guide page itself). Capture after the other shots are converted."""
from common import *

P = prefs()


def using_the_guide_overview():
	with session(storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/guide?s=process", 1500)
		page.wait_for_selector(".gd-article", timeout=15000)
		page.wait_for_timeout(2500)
		page.wait_for_function(
			"""() => Array.from(document.images).filter((img) => {
				const r = img.getBoundingClientRect();
				return r.bottom > 0 && r.top < innerHeight && r.width > 0;
			}).every((img) => img.complete && img.naturalWidth > 0)""",
			timeout=15000,
		)
		print("  images in view:", page.evaluate("Array.from(document.images).filter((i) => { const r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.width > 0; }).map((i) => i.getAttribute('src')).join(', ')"))
		park_mouse(page, 115, 600)
		missing = page.locator(".gd-shot-missing").count()
		print("  missing shot placeholders visible on page:", missing)
		shot(page, "using-the-guide-overview", settle=500)


def using_the_guide_search():
	with session(storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/guide?s=evaluate", 1500)
		page.wait_for_selector(".gd-search-input", timeout=15000)
		page.click(".gd-search-input")
		page.keyboard.type("answer key", delay=40)
		page.wait_for_selector(".gd-result", timeout=8000)
		page.wait_for_timeout(1200)
		park_mouse(page, 115, 600)
		print("  results head:", page.inner_text(".gd-results-head").replace("\n", " | "))
		shot(page, "using-the-guide-search", settle=400)


def using_the_guide_print():
	with session(scale=2, width=1180, storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/guide?s=process", 1500)
		page.wait_for_selector(".gd-article", timeout=15000)
		page.wait_for_timeout(800)
		page.click(".gd-topbar button:has-text('Print')")
		page.wait_for_selector(".menu", timeout=5000)
		page.wait_for_timeout(400)
		park_mouse(page, 900, 600)
		menu = page.locator(".menu").bounding_box()
		button = page.locator(".gd-topbar button:has-text('Print')").bounding_box()
		vw = page.viewport_size
		search = page.locator(".gd-search").bounding_box()
		x0 = search["x"] - 16
		clip = {"x": x0, "y": 0, "width": vw["width"] - x0, "height": max(menu["y"] + menu["height"], page.locator(".gd-article h1").first.bounding_box()["y"] + page.locator(".gd-article h1").first.bounding_box()["height"]) + 3}
		shot(page, "using-the-guide-print", settle=200, clip=clip)


SHOTS = {
	"using-the-guide-overview": using_the_guide_overview,
	"using-the-guide-search": using_the_guide_search,
	"using-the-guide-print": using_the_guide_print,
}

if __name__ == "__main__":
	runner(SHOTS)
