"""Check every moving and clickable part of Home in a real browser, headlessly, and keep screenshots as evidence.

    python website/review_artifacts.py [--site http://127.0.0.1:18788] [--out website/.review/home]

Run with a Python that has Playwright, against `website/preview.py` serving a fresh build. It checks, in light and
dark, on a desktop and on three phone widths: the static film fallback, every designer tab,
Auto-detect, every student's Analysis dialog and its three views, reduced motion, no sideways scrolling and no
console errors. It writes checks.json and exits with an error if any check fails.
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--site", default="http://127.0.0.1:18788")
parser.add_argument("--out", type=Path, default=ROOT / "website/.review/home")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
results = []


def check(name, ok, detail=""):
    results.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)


def page_for(browser, width, height, scheme, **extra):
    context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, **extra)
    context.add_init_script(f"localStorage.setItem('crator-site-theme', '{scheme}')")
    context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(args.site + "/") else r.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.goto(args.site + "/", wait_until="networkidle")
    return context, page, errors


def desktop(browser, scheme):
    context, page, errors = page_for(browser, 1440, 900, scheme)
    tag = f"1440-{scheme}"
    check(f"hero shows the static film fallback ({scheme})", page.locator('[data-film-fallback]').count() == 1)
    page.locator('.hero').screenshot(path=str(args.out / f'hero-{tag}.png'))

    for name in ("designer-roll", "designer-sets", "designer-codes", "designer-bubbles", "designer-handwriting"):
        tab = page.locator(f"[data-clip-name='{name}']")
        tab.scroll_into_view_if_needed()
        tab.click()
        page.wait_for_timeout(1200)
        source = page.evaluate("document.querySelector('[data-designer] video').currentSrc.split('/').pop()")
        playing = page.evaluate("!document.querySelector('[data-designer] video').paused")
        check(f"tab plays {name} ({scheme})", source.startswith(name + ".") and playing, source)
    page.locator("#design").screenshot(path=str(args.out / f"designer-{tag}.png"))

    run = page.locator("[data-detect-run]")
    run.scroll_into_view_if_needed()
    run.click()
    page.wait_for_timeout(3800)
    found = page.evaluate("[document.querySelectorAll('[data-found].visible').length, document.querySelectorAll('[data-found]').length]")
    check(f"Auto-detect draws every field ({scheme})", found[0] == found[1] > 0, f"{found[0]} of {found[1]}")
    page.locator("[data-detect]").screenshot(path=str(args.out / f"detect-{tag}.png"))
    rolls = page.evaluate("[...document.querySelectorAll('[data-open]')].map(b => b.dataset.open)")
    for roll in rolls:
        button = page.locator(f"[data-open='{roll}']")
        button.scroll_into_view_if_needed()
        button.click()
        page.wait_for_timeout(900)
        cells = page.evaluate("document.querySelectorAll('.analysis-dialog .verdict').length")
        images = []
        for view in ("sheet", "report"):
            page.locator(f".analysis-dialog [data-view='{view}']").click()
            page.wait_for_function(f"() => document.querySelector(\".analysis-dialog [data-panel='{view}'] img\").naturalWidth > 0",
                                   timeout=10000)
            images.append(view)
        if roll == "24115307":
            page.locator(".analysis-dialog [data-view='answers']").click()
            page.wait_for_timeout(1200)
            page.screenshot(path=str(args.out / f"analysis-{tag}.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        closed = not page.evaluate("document.querySelector('.analysis-dialog').open")
        focus = page.evaluate("document.activeElement.dataset.open || ''")
        check(f"Analysis {roll}: 40 answers, sheet and report load, Esc closes, focus returns ({scheme})",
              cells == 40 and images == ["sheet", "report"] and closed and focus == roll)
    check(f"no console errors on desktop ({scheme})", not errors, "; ".join(errors[:3]))
    context.close()


def phone(browser, width, scheme):
    context, page, errors = page_for(browser, width, 800, scheme, is_mobile=True, has_touch=True, device_scale_factor=2)
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    check(f"{width} px: no sideways scrolling ({scheme})", overflow == 0, str(overflow))
    table = page.evaluate("(() => { const t = document.querySelector('.table-wrap'); return t.scrollWidth - t.clientWidth; })()")
    check(f"{width} px: the class table fits with its Analysis buttons ({scheme})", table == 0, str(table))
    order = page.evaluate("document.querySelector('.detect-stage').getBoundingClientRect().top < document.querySelector('.detect-list').getBoundingClientRect().top")
    check(f"{width} px: the try-it sheet comes before the list ({scheme})", order)
    button = page.locator("[data-open='24115307']")
    button.scroll_into_view_if_needed()
    button.tap()
    page.wait_for_timeout(1200)
    box = page.evaluate("JSON.parse(JSON.stringify(document.querySelector('.analysis-dialog').getBoundingClientRect()))")
    check(f"{width} px: the Analysis dialog sits inside the screen ({scheme})", box["left"] >= 0 and box["right"] <= width,
          f"{box['left']:.0f} to {box['right']:.0f}")
    page.screenshot(path=str(args.out / f"analysis-{width}-{scheme}.png"))
    check(f"no console errors at {width} px ({scheme})", not errors, "; ".join(errors[:3]))
    context.close()


def reduced(browser):
    context, page, errors = page_for(browser, 1440, 900, "light", reduced_motion="reduce")
    page.wait_for_timeout(800)
    static = page.locator('[data-film-fallback]').count() == 1
    check("reduced motion: the film fallback stays static", static)
    page.screenshot(path=str(args.out / "reduced-motion.png"))
    context.close()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel='msedge', headless=True)
    for scheme in ("light", "dark"):
        desktop(browser, scheme)
        for width in (360, 390, 430):
            phone(browser, width, scheme)
    reduced(browser)
    browser.close()

(args.out / "checks.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
failed = [r for r in results if not r["ok"]]
print(f"{len(results) - len(failed)} of {len(results)} checks passed")
sys.exit(1 if failed else 0)
