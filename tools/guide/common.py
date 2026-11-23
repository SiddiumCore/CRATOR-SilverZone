"""Shared helpers for the Guide screenshot scripts (run with a Python that has Playwright).

Folders and ports come from paths.py; the dev agent (dev_agent.py) and Vite must be running.
Screens show the synthetic demo only; PATH_MAP rewrites the temporary demo paths into the
paths a teacher would see, and cosmetic() warns if a machine-specific path is still visible.
"""
from __future__ import annotations

import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright, Page, BrowserContext

from paths import AGENT, DEMO, RAW, REPO, VITE, WORK

RAW.mkdir(parents=True, exist_ok=True)
BASE = f"http://127.0.0.1:{VITE}/?agent={AGENT}"

SCANS_EXAM = str(DEMO / "scans" / "Final Exam 2026 - Class 10")
SCANS_TEST = str(DEMO / "scans" / "Class Test - Section B")
RES = DEMO / "results"
RES_EXAM = str(RES / "Final Exam 2026 - Class 10")
RES_TEST = str(RES / "Class Test - Section B")

# Cosmetic path display: the demo lives in a temp folder; screenshots show the
# paths a teacher would see (the folder names stay exactly as they are).
PATH_MAP = [
    (str(DEMO / "scans"), r"D:\Scans"),
    (str(WORK / "extra_scans"), r"D:\Scans"),
    (str(RES), r"C:\Users\Teacher\Downloads\CRATOR Results"),
    (str(WORK / "out"), r"C:\Users\Teacher\Downloads\CRATOR Results"),
    (str(WORK / "o1"), r"C:\Users\Teacher\Downloads\CRATOR Results"),
    (str(WORK / "o2"), r"C:\Users\Teacher\Downloads\CRATOR Results"),
    (str(DEMO / "userdata"), r"C:\Users\Teacher\AppData\Roaming\CRATOR"),
    # Settings shows the key file the agent reads (configPath): show where a packaged CRATOR keeps it.
    (str(REPO / "gemini_config.json"), r"C:\CRATOR\CRATOR_Files\gemini_config.json"),
    (str(Path.home()), r"C:\Users\Teacher"),
]

COSMETIC_JS = r"""
([maps, leakWords]) => {
	const rep = (s) => { let out = s; for (const [a, b] of maps) out = out.split(a).join(b); return out; };
	const mid = (text, max) => {
		if (!text || text.length <= max) return text;
		const keep = Math.floor((max - 1) / 2);
		return text.slice(0, keep) + "\u2026" + text.slice(text.length - keep);
	};
	let changed = 0;
	// Middle-truncated paths (title holds the full path, text holds the shortened form).
	document.querySelectorAll("[title]").forEach((el) => {
		const t = el.getAttribute("title");
		const r = rep(t);
		if (r === t) return;
		el.setAttribute("title", r);
		const txt = el.textContent || "";
		if (el.children.length === 0 && txt.includes("\u2026") && mid(t, txt.length + 1) === txt) {
			el.textContent = mid(r, txt.length + 1);
			changed++;
		}
	});
	const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
	let node;
	while ((node = walker.nextNode())) {
		const r = rep(node.nodeValue);
		if (r !== node.nodeValue) { node.nodeValue = r; changed++; }
	}
	document.querySelectorAll("input, textarea").forEach((el) => {
		const r = rep(el.value);
		if (r !== el.value) { el.value = r; changed++; }
		const p = el.getAttribute("placeholder");
		if (p && rep(p) !== p) { el.setAttribute("placeholder", rep(p)); changed++; }
	});
	const body = document.body.innerText;
	const leaks = leakWords.filter((w) => body.includes(w));
	return { changed, leaks };
}
"""

# Text that must not stay visible after the path rewrite (machine-specific folders).
LEAK_WORDS = [word for word in (Path.home().name, str(WORK), str(REPO), "AppData\\Local\\Temp") if word and word != "Teacher"]

UPDATER_OK = {
    "state": "idle", "latestVersion": "2.0.0", "updateAvailable": False, "message": "", "error": "",
    "assetSize": 0, "bytesDownloaded": 0, "downloadPercent": 0, "currentVersion": "2.0.0", "appId": "crator-omr",
    "busy": False, "packaged": True, "supported": True, "platform": "windows", "installMode": "automatic", "assetName": "CRATOR.zip",
}


# The earlier screens' handwriting choice (As set in the template / Offline only / Off) as the one choice of the
# Process screen since ADR-067 (With AI check / Without AI / Don't read), for the scripts that still pass it.
HANDWRITING_MODES = {"template": "ai", "local": "computer", "off": "off"}


def prefs(**patch):
    """Stored preferences of the current screens (handwritingRules 6: no once-only change and no notice)."""
    if "handwriting" in patch:
        legacy = patch.pop("handwriting")
        patch.setdefault("handwritingMode", HANDWRITING_MODES[legacy])
    base = {"templateId": "final-exam-2026", "inputDir": None, "outputDir": None, "formats": ["csv", "xlsx"],
            "handwritingMode": "ai", "aiWhen": "batch", "workersMode": "balanced", "workers": None, "outputMode": "replace",
            "infoThreads": 8, "sidebarCollapsed": False, "handwritingRules": 6}
    base.update(patch)
    return base


# GET /gemini/settings as the screens see it: AI not set up (the default experience), or set up with a key
# pasted in Settings (stored in Windows Credential Manager; 1 November 2026, before: the key file).
AI_OFF = {"configured": False, "source": "none", "model": "gemini-3.1-flash-lite", "configPath": str(REPO / "gemini_config.json")}
AI_ON = {"configured": True, "source": "windows_credential", "model": "gemini-3.1-flash-lite", "configPath": str(REPO / "gemini_config.json")}


@contextmanager
def session(scale: float = 1, width: int = 1440, height: int = 900, dark: bool = False, storage: dict | None = None,
            updater: bool = True, headless: bool = True, ai: bool = False, channel: str | None = None):
    """``ai``: whether AI handwriting shows as set up. The agent is never asked (a key file on
    the capture machine must not change the shots); no AI request is ever made."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, channel=channel)
        context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                      color_scheme="dark" if dark else "light")
        items = {"crator-theme": "dark" if dark else "light"}
        items.update(storage or {})
        script = "".join(
            f"if (!sessionStorage.getItem('__init')) localStorage.setItem({json.dumps(k)}, {json.dumps(v if isinstance(v, str) else json.dumps(v))});"
            for k, v in items.items()
        ) + "sessionStorage.setItem('__init', '1');"
        context.add_init_script(script)
        if updater:
            body = json.dumps(UPDATER_OK)
            context.route("**/updater/status", lambda route: route.fulfill(status=200, content_type="application/json", body=body))
            context.route("**/updater/check", lambda route: route.fulfill(status=200, content_type="application/json", body=body))
        ai_body = json.dumps(AI_ON if ai else AI_OFF)
        context.route("**/gemini/settings", lambda route: route.fulfill(status=200, content_type="application/json", body=ai_body))
        page = context.new_page()
        errors: list[str] = []
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        try:
            yield page
        finally:
            if errors:
                print("  page errors:")
                for item in errors[:20]:
                    print("    ", item[:300])
            browser.close()


def goto(page: Page, route: str, settle: int = 600):
    page.goto(BASE + route, wait_until="networkidle")
    page.wait_for_timeout(settle)


def wait_images(page: Page, timeout: int = 15000):
    page.wait_for_function(
        "() => Array.from(document.images).every((img) => img.complete && (img.naturalWidth > 0 || !img.getAttribute('src')))",
        timeout=timeout,
    )


def cosmetic(page: Page):
    result = page.evaluate(COSMETIC_JS, [[[a, b] for a, b in PATH_MAP], LEAK_WORDS])
    if result["leaks"]:
        print("  WARNING leaks in page text:", result["leaks"])
    return result


def park_mouse(page: Page, x: int = 1430, y: int = 890):
    page.mouse.move(x, y)


def shot(page: Page, shot_id: str, settle: int = 400, clip: dict | None = None, element=None, pad: int = 6,
         keep_paths: bool = False):
    page.wait_for_timeout(settle)
    if not keep_paths:
        cosmetic(page)
    out = RAW / f"{shot_id}.png"
    if element is not None:
        box = element.bounding_box()
        assert box, f"no box for {shot_id}"
        vw = page.viewport_size
        x0 = max(0, box["x"] - pad)
        y0 = max(0, box["y"] - pad)
        x1 = min(vw["width"], box["x"] + box["width"] + pad)
        y1 = min(vw["height"], box["y"] + box["height"] + pad)
        clip = {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}
    page.screenshot(path=str(out), clip=clip)
    print("  saved", out.name, clip or "full")
    return out


def union_box(*boxes, pad=6, page: Page | None = None):
    x0 = min(b["x"] for b in boxes) - pad
    y0 = min(b["y"] for b in boxes) - pad
    x1 = max(b["x"] + b["width"] for b in boxes) + pad
    y1 = max(b["y"] + b["height"] for b in boxes) + pad
    if page is not None:
        vw = page.viewport_size
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(vw["width"], x1), min(vw["height"], y1)
    return {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}


def runner(shots: dict):
    names = sys.argv[1:] or list(shots)
    for name in names:
        print("==", name)
        t = time.time()
        try:
            shots[name]()
        except Exception as exc:  # keep going with the others
            print("  FAILED", name, "->", str(exc).splitlines()[0] if str(exc) else repr(exc))
        print(f"  ({time.time() - t:.1f}s)")
