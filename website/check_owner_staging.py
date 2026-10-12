"""Short offline Edge pass for the owner's staging build. Uses only a local preview."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent
PAGES = ["", "features/", "how-it-works/", "download/", "activate/", "privacy/",
         "terms/", "refund/", "contact/", "about/", "pricing/", "open-source/", "404.html"]


def main():
    output = ROOT / ".review" / "owner-staging"
    output.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    assert port != 5757
    site = f"http://127.0.0.1:{port}"
    results = dict(layouts=0, inertClicks=0, keyboardActivations=0, speedPanels=0,
                   noindexResponses=0, horizontalScroll=0, javascriptErrors=[],
                   consoleErrors=[], dialogs=[], outsideRequests=[])
    with (output / "preview.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "-B", str(ROOT / "preview.py"), "--port", str(port)],
                                  stdout=log, stderr=log,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(100):
                try:
                    with urlopen(site + "/", timeout=1):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Local preview failed to start")
                    time.sleep(0.05)
            else:
                raise RuntimeError("Local preview did not become ready")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                try:
                    for width, height in [(1366, 900), (390, 844)]:
                        for theme in ["dark", "light"]:
                            context = browser.new_context(viewport=dict(width=width, height=height))
                            context.add_init_script(f"localStorage.setItem('crator-site-theme', '{theme}')")

                            def route_request(route):
                                if route.request.url.startswith(site + "/"):
                                    route.continue_()
                                else:
                                    results["outsideRequests"].append(route.request.url)
                                    route.abort()

                            context.route("**/*", route_request)
                            page = context.new_page()
                            page.on("pageerror", lambda error: results["javascriptErrors"].append(str(error)))
                            page.on("console", lambda message: results["consoleErrors"].append(message.text)
                                    if message.type == "error" else None)

                            def dialog_open(dialog):
                                results["dialogs"].append(dialog.type)
                                dialog.dismiss()

                            def response_received(response):
                                assert response.headers.get("x-robots-tag") == "noindex, nofollow", response.url
                                results["noindexResponses"] += 1

                            page.on("dialog", dialog_open)
                            page.on("response", response_received)
                            for route in PAGES:
                                response = page.goto(site + "/" + route, wait_until="networkidle")
                                assert response.status == 200
                                expect(page.locator("html")).to_have_attribute("data-theme", theme)
                                expect(page.locator("h1")).to_have_count(1)
                                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (route, width, theme)
                                if width == 390:
                                    page.locator(".menu-toggle").click()
                                controls = page.locator("button[data-sales-cta]")
                                assert controls.count() >= 3
                                for index in range(controls.count()):
                                    button = controls.nth(index)
                                    expect(button).to_have_attribute("type", "button")
                                    expect(button).to_have_attribute("aria-disabled", "true")
                                    expect(button).to_have_attribute("title", "Coming soon")
                                    before = page.url
                                    # aria-disabled is intentional; send a real click despite Playwright's enabled check.
                                    button.click(force=True)
                                    assert page.url == before
                                    expect(page.locator("dialog[open]")).to_have_count(0)
                                    results["inertClicks"] += 1
                                    button.press("Enter")
                                    assert page.url == before
                                    expect(page.locator("dialog[open]")).to_have_count(0)
                                    results["keyboardActivations"] += 1
                                if width == 390:
                                    page.locator(".menu-toggle").click()
                                if not route:
                                    expect(page.locator("h1")).to_have_text("Over 6,000 OMR sheets a minute. On just one PC.")
                                    assert page.locator("[data-hero]").get_attribute("data-rate") == "6225"
                                    text = page.locator("#speed").inner_text()
                                    assert "6,225" in text and "3,73,500" in text
                                    page.locator("[data-speed-open]").first.click()
                                    panel = page.locator("#timed-pc")
                                    expect(panel).to_be_visible()
                                    details = dict(panel.locator("dl > div").evaluate_all(
                                        "els => els.map(el => [el.querySelector('dt').textContent, el.querySelector('dd').textContent])"))
                                    assert details["Sheet"] == "100 questions, with a barcode, roll number and set"
                                    assert details["Batch"] == "5,000 sheets (the walkthrough video)"
                                    assert details["Workers"] == "27 (Maximum); 12 processes \u00d7 2 threads"
                                    assert details["Timing"] == "Reading time CRATOR showed in the walkthrough video, recorded while the screen was being captured"
                                    assert details["Date"] == "13 October 2026"
                                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                                    page.screenshot(path=str(output / f"panel-{width}-{theme}.png"))
                                    panel.locator("[data-speed-close]").click()
                                    page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
                                    page.screenshot(path=str(output / f"home-{width}-{theme}.png"))
                                    results["speedPanels"] += 1
                                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (route, width, theme)
                                results["layouts"] += 1
                            context.close()
                    context = browser.new_context()
                    context.route("**/*", route_request)
                    response = context.request.get(site + "/robots.txt")
                    assert response.headers["x-robots-tag"] == "noindex, nofollow"
                    assert response.text() == "User-agent: *\nDisallow: /\n"
                    response = context.request.get(site + "/missing-page")
                    assert response.status == 404 and response.headers["x-robots-tag"] == "noindex, nofollow"
                    results["robotsTxt"] = True
                    results["noindex404"] = True
                    context.close()
                finally:
                    browser.close()
            assert not any(results[name] for name in ["javascriptErrors", "consoleErrors", "dialogs", "outsideRequests"]), results
            (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(results, indent=2))
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
