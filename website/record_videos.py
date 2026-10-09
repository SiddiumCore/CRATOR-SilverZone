"""Record the website's videos from the real CRATOR app (headless, synthetic demo data only).

Prerequisites, all on test ports and never 5757:
  1. website/capture_demo.py has built the anonymous demo in website/.test-runtime/visual-demo;
  2. the guide dev agent (tools/guide/dev_agent.py) and Vite run on ports 18831 / 18832.

    python website/record_videos.py [scene ...]
    python website/record_videos.py --encode <video name> ...    (again from the last recording's frames)

The workflow scene makes its sheets and answer key with website/make_batch.py, run by CRATOR_PYTHON (the
CRATOR development Python; default: this interpreter).

Frames come from Chrome's screencast at 2x and are encoded with ffmpeg (H.264 MP4 and VP9 WebM) at 30 fps.
A drawn cursor follows the real mouse, which moves on eased paths and clicks real buttons.
"""
import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "website/.test-runtime/visual-demo"
os.environ.update(CRATOR_GUIDE_WORK=str(WORK), CRATOR_GUIDE_AGENT_PORT="18831", CRATOR_GUIDE_VITE_PORT="18832")
sys.path.insert(0, str(ROOT / "tools/guide"))
from common import PATH_MAP, goto, prefs, session  # noqa: E402
from cap_designer import store as designer_store  # noqa: E402

OUT = ROOT / "website/assets/video"
SHOTS = ROOT / "website/.review/product"
WIDTH = 2400  # the widest the site shows a video is about 1,180 CSS pixels: sharp on a 2x screen
MOBILE_WIDTH = 1200  # phones: about 380 CSS pixels wide at up to 3x
POSTER_WIDTH = 1600
CRATOR_PYTHON = os.environ.get("CRATOR_PYTHON", sys.executable)
MAKE_BATCH = ROOT / "website/make_batch.py"
BATCH = WORK / "scans-300"
FRAMES = ROOT / "website/.test-runtime/frames"
OUT.mkdir(parents=True, exist_ok=True)
PATH_MAP.insert(0, (str(WORK), r"D:\Exam"))

# A visible cursor and click ring (videos only), plus continuous masking of the temporary demo paths.
OVERLAY = r"""
(maps, showCursor) => {
  const style = document.createElement('style');
  style.textContent = `#rec-cursor{position:fixed;left:0;top:0;width:26px;height:26px;z-index:2147483647;
    pointer-events:none;transform:translate(-100px,-100px);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
    #rec-cursor svg{width:100%;height:100%}
    .rec-click{position:fixed;width:38px;height:38px;margin:-19px 0 0 -19px;border-radius:50%;
    border:2.5px solid #0d7480;z-index:2147483646;pointer-events:none;animation:rec-ring .55s ease-out forwards}
    @keyframes rec-ring{from{opacity:.95;transform:scale(.35)}to{opacity:0;transform:scale(1.5)}}`;
  const cursor = document.createElement('div');
  cursor.id = 'rec-cursor';
  cursor.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 2.5v17.2l4.6-4.4 3 6.6 3-1.4-3-6.4h6.3z"' +
    ' fill="#15181b" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  const mount = () => { if (!document.body) return requestAnimationFrame(mount);
    document.head.appendChild(style); document.body.appendChild(cursor); };
  if (showCursor) mount();
  if (showCursor) addEventListener('mousemove', e => { cursor.style.transform = `translate(${e.clientX - 4}px, ${e.clientY - 2}px)`; }, true);
  if (showCursor) addEventListener('mousedown', e => { const r = document.createElement('div'); r.className = 'rec-click';
    r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; document.body.appendChild(r);
    setTimeout(() => r.remove(), 700); }, true);
  const fix = s => { let out = s; for (const [a, b] of maps) out = out.split(a).join(b); return out; };
  const sweep = () => {
    const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const fixed = fix(node.nodeValue); if (fixed !== node.nodeValue) node.nodeValue = fixed; }
    document.querySelectorAll('input, [title]').forEach(el => {
      if (el.value) { const v = fix(el.value); if (v !== el.value) el.value = v; }
      const t = el.getAttribute('title'); if (t) { const f = fix(t); if (f !== t) el.setAttribute('title', f); } });
  };
  setInterval(sweep, 60);
}
"""


class Recorder:
    def __init__(self, page, name):
        self.page, self.name = page, name
        self.folder = FRAMES / name
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)
        self.frames = []
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)

    def _frame(self, params):
        path = self.folder / f"{len(self.frames):05d}.jpg"
        path.write_bytes(base64.b64decode(params["data"]))
        self.frames.append((path, params["metadata"]["timestamp"]))
        self.cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})

    def start(self):
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 94, "maxWidth": 2880,
                                                "maxHeight": 1800, "everyNthFrame": 1})
        self.page.wait_for_timeout(400)

    def stop(self, hold=1.2):
        self.page.wait_for_timeout(int(hold * 1000))
        end = time.time()
        self.cdp.send("Page.stopScreencast")
        self.page.wait_for_timeout(300)
        lines = []
        for index, (path, stamp) in enumerate(self.frames):
            following = self.frames[index + 1][1] if index + 1 < len(self.frames) else end
            lines.append(f"file '{path.as_posix()}'\nduration {max(following - stamp, 1 / 60):.4f}")
        # ffmpeg's concat ends the video one "previous frame duration" after the last entry: end on two short
        # repeats of the last frame, so the hold above is counted once.
        last = self.frames[-1][0].as_posix()
        lines += [f"file '{last}'\nduration 0.0333", f"file '{last}'"]
        (self.folder / "list.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        # A designer clip's poster is its finished step; the others start from their first moments.
        poster = self.frames[-1] if self.name.startswith("designer") else self.frames[min(len(self.frames) - 1, 2)]
        (self.folder / "poster.txt").write_text(poster[0].name, encoding="utf-8")
        encode(self.name)
        encode(self.name, MOBILE_WIDTH, "-m")


def encode(name, width=WIDTH, suffix=""):
    """MP4 (H.264) and WebM (VP9) at 30 fps and `width` pixels, a WebP poster, and the entry in videos.json.

    suffix "-m": the phone version (MOBILE_WIDTH, no poster of its own), saved as <name>-m.mp4 / .webm.
    """
    folder = FRAMES / name
    out = name + suffix
    scale = f"fps=30,scale={width}:-2:flags=lanczos,format=yuv420p"
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(folder / "list.txt")]
    run = dict(check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    subprocess.run(base + ["-vf", scale, "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-profile:v", "high",
                           "-movflags", "+faststart", "-an", str(OUT / f"{out}.mp4")], **run)
    subprocess.run(base + ["-vf", scale, "-c:v", "libvpx-vp9", "-crf", "36", "-b:v", "0", "-row-mt", "1",
                           "-an", str(OUT / f"{out}.webm")], **run)
    named = folder / "poster.txt"
    poster = folder / named.read_text(encoding="utf-8").strip() if named.exists() else sorted(folder.glob("*.jpg"))[2]
    if not suffix:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(poster), "-vf", f"scale={POSTER_WIDTH}:-2:flags=lanczos",
                        "-quality", "78", str(OUT / f"{name}-poster.webp")], **run)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:format=duration", "-of", "json", str(OUT / f"{out}.mp4")],
                           capture_output=True, text=True, **run)
    info = json.loads(probe.stdout)
    manifest_path = OUT / "videos.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest[out] = {"width": info["streams"][0]["width"], "height": info["streams"][0]["height"],
                      "duration": round(float(info["format"]["duration"]), 2)}
    manifest_path.write_text(json.dumps(dict(sorted(manifest.items())), indent=1) + "\n", encoding="utf-8", newline="\n")
    sizes = {ext: (OUT / f"{out}.{ext}").stat().st_size for ext in ("mp4", "webm")}
    print(f"{out}: {manifest[out]}, {sizes}", flush=True)


class Mouse:
    """Eased cursor movement so the recording looks like a calm human hand."""

    def __init__(self, page, x=1300.0, y=820.0):
        self.page, self.x, self.y = page, x, y
        page.mouse.move(self.x, self.y)

    def to(self, x, y, ms=750):
        steps = max(12, int(ms / 16))
        sx, sy = self.x, self.y
        for i in range(1, steps + 1):
            t = i / steps
            e = 0.5 - math.cos(math.pi * t) / 2
            self.page.mouse.move(sx + (x - sx) * e, sy + (y - sy) * e)
            self.page.wait_for_timeout(14)
        self.x, self.y = x, y

    def at(self, locator, ms=750, dx=0.5, dy=0.5):
        box = locator.bounding_box()
        self.to(box["x"] + box["width"] * dx, box["y"] + box["height"] * dy, ms)
        return box

    def click(self, locator, ms=750, pause=260, dx=0.5, dy=0.5):
        self.at(locator, ms, dx, dy)
        self.page.wait_for_timeout(180)
        self.page.mouse.down()
        self.page.wait_for_timeout(90)
        self.page.mouse.up()
        self.page.wait_for_timeout(pause)


def prepare(page, cursor=True):
    maps = [[a, b] for a, b in PATH_MAP]
    page.evaluate(f"([maps, cursor]) => ({OVERLAY})(maps, cursor)", [maps, cursor])
    page.add_init_script(f"({OVERLAY})({json.dumps(maps)}, {json.dumps(cursor)})")


def workflow(stills=False):
    """Choose a template, read 300 distinct sheets, fix a flagged one, then grade the same batch.

    stills: no video and no drawn cursor; save the How it works screens at the same moments instead.
    """
    quiet = dict(check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not BATCH.is_dir():
        subprocess.run([CRATOR_PYTHON, str(MAKE_BATCH)], **quiet)
    output = WORK / "Final Exam 2026 - Hall B"
    shutil.rmtree(output, ignore_errors=True)
    store = {"crator-prefs-v2": prefs(templateId="class-test-50-questions", inputDir=None, outputDir=str(output),
                                      workersMode="custom", workers=4, handwriting="off")}
    with session(scale=2, storage=store) as page:
        page.route("**/api/pick/folder**", lambda route: route.fulfill(
            content_type="application/json", body=json.dumps({"path": str(BATCH)})))
        goto(page, "#/process", 1500)
        prepare(page, cursor=not stills)
        mouse = Mouse(page)
        rec = None if stills else Recorder(page, "workflow")

        def snap(name):
            if stills:
                if name != "choose":
                    mouse.to(1430, 890, 200)  # off every button, so nothing shows a hover state
                page.wait_for_timeout(700)
                page.screenshot(path=str(SHOTS / f"{name}.png"))

        if rec:
            rec.start()
        page.wait_for_timeout(900)
        mouse.click(page.get_by_role("button", name="Change").first)
        page.wait_for_selector(".dialog .tpl-card")
        page.wait_for_timeout(700)
        # Pick the card thumbnail that sits directly above the "Final Exam 2026" label.
        label = page.locator(".dialog").get_by_text("Final Exam 2026", exact=True).first.bounding_box()
        actions = page.locator(".dialog .tpl-card")
        centre = label["x"] + label["width"] / 2

        def distance(box):
            if not box:
                return 1e9
            return abs(box["x"] + box["width"] / 2 - centre) + abs(label["y"] - (box["y"] + box["height"])) * 0.2

        choice = min(actions.all(), key=lambda button: distance(button.bounding_box()))
        mouse.at(page.locator(".dialog .tpl-card").nth(1), 700)
        page.wait_for_timeout(350)
        if stills:
            mouse.at(choice, 500)
            snap("choose")
        mouse.click(choice, 800, 900)
        mouse.click(page.get_by_role("button", name="Browse").first, 800, 900)
        snap("folder")
        mouse.click(page.get_by_role("button", name="Start processing"), 800)
        page.wait_for_function("() => /Finished/.test(document.querySelector('.sticky-col')?.innerText || '')",
                               timeout=90000)
        mouse.at(page.locator(".sticky-col section.panel").first, 900, 0.5, 0.3)
        page.wait_for_timeout(2000)
        snap("reading")
        mouse.click(page.get_by_role("button", name=re.compile(r"Review \d+ flagged sheet")), 900, 1500)
        page.wait_for_selector(".review-table tbody tr", timeout=15000)
        flagged = page.locator(".review-table tbody tr:has-text('Sheet_007.jpg') td.sticky-col-1").first
        mouse.click(flagged, 900, 1500)
        page.wait_for_selector(".field-editor", timeout=10000)
        page.wait_for_timeout(900)
        snap("review")
        option = page.locator(".field-editor").get_by_role("button", name="B", exact=True).first
        mouse.click(option, 900, 600)
        snap("review-done")
        mouse.click(page.get_by_role("button", name="Mark verified (V)"), 800, 1100)
        # The answer key a teacher would type or import on the Evaluate page.
        subprocess.run([CRATOR_PYTHON, str(MAKE_BATCH), "--key", str(output)], **quiet)
        mouse.click(page.locator(".topbar-actions").get_by_role("button", name="Grade", exact=True), 900, 1800)
        mouse.click(page.locator(".topbar-actions").get_by_role("button", name="Grade", exact=True), 900)
        page.get_by_text("Score distribution").first.wait_for(timeout=60000)
        page.wait_for_timeout(1200)
        snap("results")
        if stills:
            return
        mouse.at(page.locator(".panel").filter(has_text="Score distribution").first, 1000, 0.45, 0.6)
        page.wait_for_timeout(1600)
        for _ in range(16):
            page.mouse.wheel(0, 40)
            page.wait_for_timeout(30)
        page.wait_for_timeout(1400)
        rec.stop(1.2)


def designer():
    """One session builds a test sheet in the designer; each step is its own short clip."""
    storage = designer_store(**{"crator-prefs-v2": prefs(sidebarCollapsed=True)})
    with session(scale=2, width=1280, height=860, storage=storage) as page:
        goto(page, "#/templates/design?preset=blank", 1800)
        page.wait_for_selector(".dz-inspector", timeout=20000)
        page.wait_for_timeout(1200)
        prepare(page)
        inspector = page.locator(".dz-inspector")
        rail = lambda label: page.get_by_role("button", name=label, exact=True).first  # noqa: E731
        # Not recorded: the sheet's title line.
        rail("Text").click()
        inspector.locator("textarea").first.fill("UNIT TEST  ·  SCIENCE")
        size = inspector.get_by_label("Font size", exact=True)
        size.fill("15")
        size.press("Enter")
        inspector.get_by_role("button", name="Bold").first.click()
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
        mouse = Mouse(page, 905, 470)  # empty canvas beside the sheet: no tooltip

        def typed(label, text):
            field = inspector.get_by_label(label, exact=True)
            mouse.click(field, 700, 200)
            page.keyboard.press("Control+A")
            page.keyboard.type(text, delay=85)
            page.keyboard.press("Enter")

        def clip(name, steps):
            rec = Recorder(page, f"designer-{name}")
            rec.start()
            page.wait_for_timeout(500)
            steps()
            rec.stop(1.6)
            mouse.to(905, 470, 300)

        def roll():
            mouse.click(rail("Roll number"), 900, 1400)

        def sets():
            mouse.click(rail("Choice"), 900, 900)
            typed("Heading", "SET")
            mouse.click(inspector.get_by_role("button", name="A–D", exact=True), 700, 1000)

        def codes():
            mouse.click(rail("Barcode"), 900, 1100)
            mouse.click(rail("QR code"), 800, 1200)

        def bubbles():
            mouse.click(rail("Multiple choice"), 900, 900)
            # Drag the new block below the header row, clear of the roll number grid.
            block = page.locator("g[data-el='mcq1']").first.bounding_box()
            roll_box = page.locator("g[data-el='id1']").first.bounding_box()
            grab_x, grab_y = block["x"] + block["width"] / 2, block["y"] + 6
            mouse.to(grab_x, grab_y, 800)
            page.wait_for_timeout(200)
            page.mouse.down()
            mouse.to(grab_x + 2, grab_y + (roll_box["y"] + roll_box["height"] + 12 - block["y"]), 900)
            page.mouse.up()
            page.wait_for_timeout(500)
            more = inspector.get_by_label("Blocks across", exact=True).locator("xpath=following-sibling::button[1]")
            mouse.click(more, 800, 600)
            mouse.click(more, 300, 800)
            typed("Questions", "60")
            page.wait_for_timeout(900)

        def handwriting():
            mouse.click(rail("ICR boxes"), 900, 900)
            typed("Heading", "MOBILE NUMBER")
            page.wait_for_timeout(700)

        for name, steps in (("roll", roll), ("sets", sets), ("codes", codes), ("bubbles", bubbles),
                            ("handwriting", handwriting)):
            clip(name, steps)
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        page.screenshot(path=str(FRAMES / "designer-final.png"))


def autodetect():
    """An existing (filled) sheet in the template drawer: one click on Auto-detect finds its fields."""
    sheet = WORK / "Unit test - Mathematics.jpg"
    shutil.copyfile(ROOT / "website/.test-runtime/hero-full.jpg", sheet)
    with session(scale=2, width=1280, height=860, storage={"crator-prefs-v2": prefs(sidebarCollapsed=True)}) as page:
        goto(page, "#/templates/draw", 1500)
        prepare(page)
        page.set_input_files("input[type=file]", str(sheet))
        page.wait_for_selector("img[alt='Aligned sheet']", timeout=60000)
        page.wait_for_timeout(800)
        page.get_by_role("button", name="Start drawing").click()
        page.get_by_role("button", name="Auto-detect").wait_for(timeout=20000)
        page.wait_for_timeout(1500)
        mouse = Mouse(page, 900, 640)
        rec = Recorder(page, "autodetect")
        rec.start()
        page.wait_for_timeout(700)
        mouse.click(page.get_by_role("button", name="Auto-detect"), 1000, 600)
        page.wait_for_selector(".toast", timeout=60000)
        page.wait_for_timeout(1200)
        mouse.to(600, 690, 1200)  # blank paper: no tooltip
        page.wait_for_timeout(2600)
        rec.stop(1.0)


SCENES = {"workflow": workflow, "stills": lambda: workflow(stills=True), "designer": designer, "autodetect": autodetect}

if __name__ == "__main__":
    if sys.argv[1:2] == ["--encode"]:  # encode again from the frames of the last recording
        for name in sys.argv[2:]:
            encode(name)
            encode(name, MOBILE_WIDTH, "-m")
        sys.exit()
    for scene in sys.argv[1:] or list(SCENES):
        print("==", scene, flush=True)
        SCENES[scene]()
