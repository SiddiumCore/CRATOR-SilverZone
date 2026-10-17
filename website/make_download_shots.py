"""The real CRATOR screen on the Download page: the first-run "Start using CRATOR" dialog, light and dark.

Starts the real agent from source on a spare port with throw-away user data (never 5757, never the owner's data, no
window), shows the dialog as a copy without a licence sees it, fills it with example details (no real person), and
saves WebP variants in website/assets with their manifest entries. Run after `cd web && npm run build`:
    python website/make_download_shots.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "website/assets"
REVIEW = ROOT / "website/.review/download"
PORT = 18841
# Plainly generic: no real school or person, a reserved example.com address, and a number no Indian mobile starts with.
EXAMPLE = {"#licence-institution": "Your School", "#demo-name": "Your Name",
           "#demo-phone": "+91 12345 67890", "#demo-email": "you@example.com"}
AGENT = f"""
import multiprocessing, os, sys
multiprocessing.freeze_support()
sys.path.insert(0, {str(ROOT)!r}); os.chdir({str(ROOT)!r})
import uvicorn
from agent.app import create_app
uvicorn.run(create_app(), host="127.0.0.1", port={PORT}, log_level="warning")
"""


def unlicensed(route):
    response = route.fetch()
    body = response.json()
    body.update({"enforced": True, "state": "unlicensed"})
    route.fulfill(response=response, json=body)


def capture(page, theme):
    page.goto(f"http://127.0.0.1:{PORT}/?agent={PORT}#/process", wait_until="networkidle")
    dialog = page.locator("[role=dialog]").last
    dialog.wait_for()
    for selector, value in EXAMPLE.items():
        page.fill(selector, value)
    dialog.locator("input[type=checkbox]").first.check()
    page.mouse.move(0, 0)
    page.locator(":focus").evaluate("element => element.blur()") if page.locator(":focus").count() else None
    page.wait_for_timeout(400)
    REVIEW.mkdir(parents=True, exist_ok=True)
    path = REVIEW / f"start-{theme}.png"
    # The demo part only: from the dialog's top to just below "10,000 scans or 7 days…" (the licence key part is
    # not a step of the free demo).
    box = dialog.bounding_box()
    note = dialog.get_by_text("10,000 scans or 7 days").bounding_box()
    page.screenshot(path=str(path), clip={"x": box["x"], "y": box["y"], "width": box["width"],
                                          "height": note["y"] + note["height"] + 8 - box["y"]})
    return path


def variants(name, original, widths, quality=82):
    result = []
    for width in widths:
        if width > original.width:
            continue
        height = round(original.height * width / original.width)
        filename = f"{name}-{width}.webp"
        original.resize((width, height), Image.Resampling.LANCZOS).save(OUT / filename, "WEBP", quality=quality, method=6)
        result.append({"file": filename, "width": width, "height": height})
    return result


def main():
    user_data = tempfile.mkdtemp(prefix="crator-download-shots-")
    env = dict(os.environ, CRATOR_USER_DATA=user_data, CRATOR_NO_BROWSER="1",
               CRATOR_DISABLE_UPDATER="1", CRATOR_DEV_ORIGINS=f"http://127.0.0.1:{PORT}")
    agent = subprocess.Popen([sys.executable, "-c", AGENT], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise SystemExit("the agent did not start")
        shots = {}
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            for theme in ("dark", "light"):
                context = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=2,
                                              color_scheme=theme)
                context.add_init_script(f"localStorage.setItem('crator-theme', '{theme}')")
                page = context.new_page()
                page.route("**/api/licence", unlicensed)
                shots[theme] = capture(page, theme)
                context.close()
            browser.close()
    finally:
        agent.terminate()
        agent.wait(timeout=20)
        shutil.rmtree(user_data, ignore_errors=True)
    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    for theme, path in shots.items():
        original = Image.open(path).convert("RGB")
        name = f"download-start-{theme}"
        manifest[name] = {"source": f"real app capture: the first-run dialog, {theme} theme, example details",
                          "crop": None, "variants": variants(name, original, (480, 800, original.width))}
    # This tracked file is CRLF (prepare_assets.py keeps it so).
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\r\n")
    print(json.dumps({name: manifest[name]["variants"] for name in manifest if name.startswith("download-")}, indent=1))


if __name__ == "__main__":
    main()
