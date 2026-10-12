"""Make the 1200 x 630 social preview from the built Home hero (finished reading state), headless.

    python website/make_social.py --site http://127.0.0.1:18788

Run with a Python that has Playwright, after `npm run build` and with website/preview.py serving dist.
"""
import argparse
import io
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--site", default="http://127.0.0.1:18788")
options = parser.parse_args()

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                                  reduced_motion="reduce")
    page = context.new_page()
    context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).netloc == urlsplit(options.site).netloc else route.abort())
    page.goto(options.site + "/", wait_until="networkidle")
    page.evaluate("document.querySelector('.draft')?.remove()")
    page.wait_for_timeout(400)
    hero = page.locator(".hero").bounding_box()
    shot = page.screenshot(clip={"x": 0, "y": hero["y"] + 24, "width": 1440, "height": 756})
    browser.close()

image = Image.open(io.BytesIO(shot)).convert("RGB").resize((1200, 630), Image.LANCZOS)
image.save(ROOT / "website/assets/social.webp", quality=86, method=6)
print("social.webp", image.size)
