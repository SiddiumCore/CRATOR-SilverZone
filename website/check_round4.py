"""Offline headless Edge review. Run with conda omr Python after a staging build."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent
PAGES = ["", "features/", "how-it-works/", "download/", "activate/", "privacy/", "terms/", "refund/", "contact/", "about/", "pricing/", "open-source/", "404.html"]


def main():
    output = ROOT / ".review/round4"
    output.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    assert port != 5757
    site = f"http://127.0.0.1:{port}"
    results = dict(layouts=0, inertClicks=0, keyboardActivations=0, sweepRuns=0, fieldHighlights=0, analysisViews=0,
                   buyPanels=0, reducedMotionLayouts=0, filmFixtureRuns=0, checkedResponses=0, screenshots=[],
                   boundaries=[], javascriptErrors=[], consoleErrors=[], outsideRequests=[])
    fixture = ROOT / ".test-runtime/round4-film.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x12353a:s=640x360:r=24", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "6", "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(fixture)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), capture_output=True)
    renderer = """import {readFileSync} from 'node:fs'; import {filmSlot} from './src/film.mjs';
const home=readFileSync('dist/index.html','utf8'); const poster=home.match(/poster="([^"]+)"/)[1];
process.stdout.write(home.replace(/<div class="film-slot film-fallback" data-film-fallback>[\\s\\S]*?<\\/div>/,
filmSlot({ready:true,assets:{'video/crator-film.mp4':'/__film.mp4','video/crator-film-poster.webp':poster}})));
"""
    ready_home = subprocess.run(["node", "--input-type=module", "-e", renderer], cwd=ROOT, check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    with (output / "preview.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "-B", str(ROOT / "preview.py"), "--port", str(port)], stdout=log, stderr=log, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(100):
                try:
                    with urlopen(site + "/", timeout=1):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Local preview failed to start")
                    time.sleep(.05)
            else:
                raise RuntimeError("Local preview did not become ready")

            def local_only(route):
                if route.request.url.startswith(site + "/"):
                    route.continue_()
                else:
                    results["outsideRequests"].append(route.request.url)
                    route.abort()

            def observe(page):
                page.on("pageerror", lambda error: results["javascriptErrors"].append(str(error)))
                page.on("console", lambda msg: results["consoleErrors"].append(msg.text) if msg.type == "error" else None)
                def response_received(response):
                    assert "x-robots-tag" not in response.headers, response.url
                    results["checkedResponses"] += 1
                page.on("response", response_received)

            def screenshot(page, name, locator=None, full=False):
                path = output / f"{name}.png"
                if locator:
                    if locator.evaluate("e => e.tagName === 'DIALOG'"):
                        locator.screenshot(path=str(path))
                    else:
                        for reveal in locator.locator('.reveal.pending').all():
                            reveal.scroll_into_view_if_needed()
                            page.wait_for_timeout(450)
                        locator.evaluate("e => window.scrollTo({top:Math.max(0,e.getBoundingClientRect().top+scrollY-140),behavior:'instant'})")
                        page.wait_for_timeout(450)
                        box = locator.bounding_box()
                        clip = dict(x=box['x'], y=box['y']+page.evaluate('scrollY'), width=box['width'], height=box['height'])
                        page.screenshot(path=str(path), clip=clip, full_page=True)
                else:
                    page.screenshot(path=str(path), full_page=full)
                results["screenshots"].append(path.name)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                try:
                    for width, height in [(1366, 900), (390, 844)]:
                        for theme in ["dark", "light"]:
                            tag = f"{width}-{theme}"
                            context = browser.new_context(viewport=dict(width=width, height=height))
                            context.add_init_script(f"localStorage.setItem('crator-site-theme', '{theme}')")
                            context.route("**/*", local_only)
                            page = context.new_page()
                            observe(page)
                            for route in PAGES:
                                response = page.goto(site + "/" + route, wait_until="networkidle")
                                assert response.status == 200
                                expect(page.locator("html")).to_have_attribute("data-theme", theme)
                                expect(page.locator("h1")).to_have_count(1)
                                assert page.title().strip()
                                assert page.locator('meta[name="description"]').get_attribute("content")
                                canonical = "https://crator.eleway.in/" + ("404/" if route == "404.html" else route)
                                expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", canonical)
                                expect(page.locator(".draft")).to_have_text("Launch preview: business details and legal review pending.")
                                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (route, tag)
                                if width == 390:
                                    page.locator(".menu-toggle").click()
                                controls = page.locator("button[data-sales-cta]")
                                assert controls.count() >= 3
                                for button in controls.all():
                                    expect(button).to_have_attribute("aria-disabled", "true")
                                    before = page.url
                                    button.click(force=True)
                                    assert page.url == before
                                    results["inertClicks"] += 1
                                    button.press("Enter")
                                    assert page.url == before
                                    results["keyboardActivations"] += 1
                                    expect(page.locator("dialog[open]")).to_have_count(0)
                                results["layouts"] += 1
                            robots = context.request.get(site + "/robots.txt")
                            assert robots.text() == "User-agent: *\nAllow: /\nSitemap: https://crator.eleway.in/sitemap.xml\n"
                            sitemap = context.request.get(site + "/sitemap.xml")
                            locations = [node.text for node in ET.fromstring(sitemap.text()).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
                            assert set(locations) == {"https://crator.eleway.in/" + r for r in PAGES if r != "404.html"}
                            assert "x-robots-tag" not in robots.headers and "x-robots-tag" not in sitemap.headers
                            missing = context.request.get(site + "/missing-page")
                            assert missing.status == 404 and "x-robots-tag" not in missing.headers

                            page.goto(site + "/", wait_until="networkidle")
                            expect(page.locator("[data-film-fallback]")).to_be_visible()
                            expect(page.locator("[data-film-toggle]")).to_have_count(0)
                            frame = page.locator(".film-slot").bounding_box()
                            assert abs(frame["width"] / frame["height"] - 16 / 9) < .005
                            assert page.locator("[data-film-fallback] img").evaluate("e => e.complete && e.naturalWidth > 0 && !e.getAnimations().length")
                            screenshot(page, f"hero-{tag}", page.locator(".hero"))
                            expect(page.locator(".read-tile")).to_have_count(5)
                            for tile in page.locator(".read-tile").all():
                                tile.scroll_into_view_if_needed()
                                page.wait_for_timeout(350)
                                assert tile.locator("img").evaluate("e => e.complete && e.naturalWidth > 0")
                                assert tile.locator("img").bounding_box()['y'] + tile.locator("img").bounding_box()['height'] <= tile.locator("figure").bounding_box()['y'] + tile.locator("figure").bounding_box()['height'] + 1
                            screenshot(page, f"reads-{tag}", page.locator("#accuracy"))
                            page.locator("[data-detect-run]").click()
                            page.wait_for_function("()=>Number(document.querySelector('[data-detect]').dataset.scanPosition) > .3")
                            assert page.locator("[data-detect-scan]").evaluate("e => getComputedStyle(e).opacity") == "1"
                            screenshot(page, f"detect-sweep-{tag}", page.locator(".detect-stage"))
                            expect(page.locator("[data-detect]")).to_have_class("detect ready done", timeout=6000)
                            assert page.locator(".found.visible").count() == 8
                            results["sweepRuns"] += 1
                            screenshot(page, f"detect-found-{tag}", page.locator("#your-sheet"))
                            # The SVG shares the image frame and uses the exact app-detected coordinates.
                            for key in ["x", "y", "width", "height"]:
                                assert abs(page.locator(".detect-sheet img").bounding_box()[key] - page.locator(".detect-overlay").bounding_box()[key]) < 1
                            for index, button in enumerate(page.locator("[data-found-item]").all()):
                                button.click()
                                expect(button).to_have_attribute("aria-pressed", "true")
                                expect(page.locator(".found.on")).to_have_count(1)
                                active = page.locator(f'[data-found="{index}"]')
                                page.wait_for_timeout(250)
                                assert active.evaluate("e => getComputedStyle(e).opacity") == "1"
                                screenshot(page, f"detect-field-{index}-{tag}", page.locator(".detect-stage"))
                                results["fieldHighlights"] += 1
                            page.locator('[data-found="0"] .found-box').click(position=dict(x=8, y=8))
                            expect(page.locator('[data-found-item="0"]')).to_have_attribute("aria-pressed", "true")
                            page.locator("#results").scroll_into_view_if_needed()
                            page.wait_for_timeout(400)
                            expect(page.locator("[data-analysis-hint]")).to_be_visible()
                            expect(page.locator(".analysis-invite")).to_have_count(1)
                            screenshot(page, f"analysis-cue-{tag}", page.locator("#results"))
                            for index, opener in enumerate(page.locator("[data-open]").all()):
                                opener.click()
                                dialog = page.locator("[data-analysis]")
                                expect(dialog).to_be_visible()
                                expect(page.locator("[data-analysis-hint]")).to_be_hidden()
                                expect(page.locator(".analysis-invite")).to_have_count(0)
                                for view in ["answers", "sheet", "report"]:
                                    dialog.locator(f'[data-view="{view}"]').click()
                                    expect(dialog.locator(f'[data-panel="{view}"]')).to_be_visible()
                                    if index == 0:
                                        page.wait_for_timeout(450)
                                        screenshot(page, f"analysis-{view}-{tag}", dialog)
                                    results["analysisViews"] += 1
                                page.keyboard.press("Escape")
                                expect(dialog).not_to_be_visible()
                                expect(opener).to_be_focused()
                            for reveal in page.locator(".reveal.pending").all():
                                reveal.scroll_into_view_if_needed()
                                page.wait_for_timeout(450)
                            for index, section in enumerate(page.locator("main > .section").all()):
                                section.scroll_into_view_if_needed()
                                page.wait_for_timeout(350)
                                if section.get_attribute("id") not in ["accuracy", "your-sheet", "results"]:
                                    screenshot(page, f"section-{index}-{tag}", section)
                            page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
                            screenshot(page, f"home-full-{tag}", full=True)
                            bounds = page.locator("main > .hero, main > .home-index, main > .section").evaluate_all("els => els.map(e => ({id:e.id||e.className,top:e.offsetTop,bottom:e.offsetTop+e.offsetHeight,paddingTop:parseFloat(getComputedStyle(e).paddingTop),paddingBottom:parseFloat(getComputedStyle(e).paddingBottom)}))")
                            results["boundaries"].append(dict(width=width, theme=theme, sections=bounds))
                            assert max(b["paddingTop"] + b["paddingBottom"] for b in bounds if b["id"] != "hero") <= 128
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            page.goto(site + "/pricing/", wait_until="networkidle")
                            opener = page.locator("[data-buy-open]")
                            opener.focus()
                            opener.press("Enter")
                            panel = page.locator("#buy-contact")
                            expect(panel).to_be_visible()
                            expect(panel.locator('a[href="mailto:shop.eleway@gmail.com"]')).to_be_visible()
                            expect(panel.locator('a[href="https://wa.me/917838944917"]')).to_be_visible()
                            assert panel.locator('a[href^="https://wa.me"] svg').count() == 1
                            screenshot(page, f"buy-panel-{tag}")
                            page.keyboard.press("Escape")
                            expect(panel).not_to_be_visible()
                            expect(opener).to_be_focused()
                            results["buyPanels"] += 1
                            context.close()
                            print(f"PASS {tag}: 13 pages, scan and 8 fields, 24 analysis views, contact panel", flush=True)

                            context = browser.new_context(viewport=dict(width=width, height=height), reduced_motion="reduce")
                            context.add_init_script(f"localStorage.setItem('crator-site-theme', '{theme}')")
                            context.route("**/*", local_only)
                            page = context.new_page()
                            observe(page)
                            page.goto(site + "/", wait_until="networkidle")
                            page.locator("[data-detect-run]").click()
                            expect(page.locator(".found.visible")).to_have_count(8)
                            assert not page.locator("[data-detect]").evaluate("e => e.classList.contains('scanning')")
                            page.locator(".analysis-invite").scroll_into_view_if_needed()
                            assert page.locator(".analysis-invite").evaluate("e => getComputedStyle(e).animationName") == "none"
                            page.locator("[data-open]").first.click()
                            tabs = page.locator("dialog .segmented")
                            assert tabs.evaluate("e => getComputedStyle(e,'::before').animationName") == "none"
                            assert tabs.evaluate("e => parseFloat(getComputedStyle(e,'::before').paddingTop)") >= 3
                            screenshot(page, f"reduced-tabs-{tag}", page.locator("[data-analysis]"))
                            page.keyboard.press("Escape")
                            results["reducedMotionLayouts"] += 1
                            # Local ready-film fixture only; the staged site and FILM_READY stay unchanged.
                            media_requests = []
                            context.route(site + "/", lambda r: r.fulfill(status=200, body=ready_home, content_type="text/html"))
                            def film_fixture(route):
                                media_requests.append(route.request.url)
                                route.fulfill(status=200, body=fixture.read_bytes(), content_type="video/mp4")
                            context.route(site + "/__film.mp4", film_fixture)
                            page.goto(site + "/", wait_until="networkidle")
                            video = page.locator("[data-film] video")
                            assert video.evaluate("v => v.paused && !v.autoplay && !v.muted && v.preload === 'none'")
                            assert not media_requests
                            screenshot(page, f"film-ready-poster-fixture-{tag}", page.locator(".film-slot"))
                            control = page.locator("[data-film-toggle]")
                            control.focus()
                            control.press("Enter")
                            page.wait_for_function("()=>document.querySelector('[data-film] video').currentTime > .2")
                            assert media_requests
                            assert video.evaluate("v => !v.paused && !v.muted && v.volume === 1")
                            expect(control).to_have_attribute("aria-label", "Pause CRATOR film")
                            control.press("Space")
                            assert video.evaluate("v => v.paused")
                            expect(control).to_have_attribute("aria-label", "Play CRATOR film with sound")
                            results["filmFixtureRuns"] += 1
                            context.close()
                finally:
                    browser.close()
            assert not any(results[name] for name in ["javascriptErrors", "consoleErrors", "outsideRequests"]), results
            results["screenshotCount"] = len(results["screenshots"])
            (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({k:v for k,v in results.items() if k not in ["screenshots", "boundaries"]}, indent=2))
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
