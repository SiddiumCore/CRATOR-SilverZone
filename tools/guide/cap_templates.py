"""Templates screenshots."""
from common import *

P = prefs(templateId="final-exam-2026", inputDir=SCANS_TEST)
CARD = "Class Test - 50 questions"


def wait_gallery(page):
	page.wait_for_selector(".tpl-grid .tpl-card", timeout=15000)
	page.wait_for_timeout(600)
	wait_images(page)


def card(page, name):
	return page.locator(".tpl-card", has=page.locator(f"h3.tpl-name[title='{name}']")).first


def templates_gallery():
	with session(height=1000, storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/templates", 1200)
		wait_gallery(page)
		park_mouse(page, 115, 600)
		print("  main scrollHeight", page.evaluate("document.querySelector('.main').scrollHeight"))
		shot(page, "templates-gallery", settle=600)


def templates_preview():
	with session(storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/templates", 1200)
		wait_gallery(page)
		page.click("button[aria-label='Preview Quick test - 50 questions larger']")
		page.wait_for_timeout(1500)
		wait_images(page)
		page.wait_for_timeout(800)
		park_mouse(page, 40, 450)
		print("  lightbox text:", page.inner_text(".lightbox-details").replace("\n", " | ") if page.locator(".lightbox-details").count() else "?")
		shot(page, "templates-preview", settle=500)


def templates_card_menu():
	with session(scale=2, storage={"crator-prefs-v2": P}) as page:
		goto(page, "#/templates", 1200)
		wait_gallery(page)
		page.click(".segmented button:has-text('My templates'), [role=radiogroup] button:has-text('My templates'), button:has-text('My templates')")
		page.wait_for_timeout(800)
		wait_images(page)
		c = card(page, CARD)
		c.locator("button[aria-label='Template actions']").click()
		page.wait_for_selector(".menu", timeout=5000)
		item = page.locator(".menu button:has-text('Test on sample sheets')")
		item.hover()
		page.wait_for_timeout(1200)  # a hover tooltip must not show
		if page.locator(".tooltip").count():
			print("  WARNING tooltip visible")
		clip = union_box(c.bounding_box(), page.locator(".menu").bounding_box(), pad=16, page=page)
		shot(page, "templates-card-menu", settle=200, clip=clip)


def open_card_test(page):
	goto(page, "#/templates", 1200)
	wait_gallery(page)
	c = card(page, CARD)
	c.locator("button[aria-label='Template actions']").click()
	page.wait_for_selector(".menu", timeout=5000)
	page.click(".menu button:has-text('Test on sample sheets')")
	page.wait_for_selector(".dialog .test-setup", timeout=8000)
	page.click(".dialog button:has-text('Run test')")
	page.wait_for_selector(".dialog .test-item", timeout=60000)
	page.wait_for_timeout(1500)
	wait_images(page)


def templates_test():
	with session(height=1080, storage={"crator-prefs-v2": P}) as page:
		open_card_test(page)
		items = page.locator(".dialog .test-item")
		print("  samples:", [items.nth(i).inner_text().replace("\n", " ") for i in range(items.count())])
		park_mouse(page, 5, 1075)
		shot(page, "templates-test", settle=500, element=page.locator(".dialog"), pad=10)


def templates_calibrate():
	with session(scale=2, width=1000, storage={"crator-prefs-v2": P}) as page:
		open_card_test(page)
		page.click(".dialog button[aria-label='Move right']")
		page.wait_for_selector(".dialog .calibrate-save", timeout=8000)
		page.wait_for_timeout(2500)
		print("  offset:", page.inner_text(".dialog .nudge-value"))
		park_mouse(page, 5, 890)
		shot(page, "templates-calibrate", settle=500, element=page.locator(".dialog .calibrate-bar"), pad=6)
		page.click(".dialog button:has-text('Discard')")
		page.wait_for_timeout(400)


SHOTS = {
	"templates-gallery": templates_gallery,
	"templates-preview": templates_preview,
	"templates-card-menu": templates_card_menu,
	"templates-test": templates_test,
	"templates-calibrate": templates_calibrate,
}

if __name__ == "__main__":
	runner(SHOTS)
