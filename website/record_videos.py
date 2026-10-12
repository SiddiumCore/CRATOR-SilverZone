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
import ctypes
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
from recording_timeline import audit_timeline, validate_cadence, load_timeline, write_concat

sys.stdout.reconfigure(encoding="utf-8")
if os.name == "nt":
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "website/.test-runtime/visual-demo"
os.environ.update(CRATOR_GUIDE_WORK=str(WORK), CRATOR_GUIDE_AGENT_PORT="18831", CRATOR_GUIDE_VITE_PORT="18832")
sys.path.insert(0, str(ROOT / "tools/guide"))
from common import PATH_MAP, goto, prefs, session  # noqa: E402
from cap_designer import store as designer_store  # noqa: E402

OUT = ROOT / "website/assets/video"
SHOTS = ROOT / "website/.review/product"
SHOTS.mkdir(parents=True, exist_ok=True)
CAPTURE_ONLY = "--capture-only" in sys.argv
STEADY_RECORDING = "workflow-5000" in sys.argv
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
        if self.folder.resolve().parent != FRAMES.resolve():
            raise ValueError("Unsafe frame folder")
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)
        self.frames = []
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)

    def _frame(self, params):
        path = self.folder / f"{len(self.frames):05d}.jpg"
        path.write_bytes(base64.b64decode(params["data"]))
        self.frames.append((path, params["metadata"]["timestamp"]))
        # Append before acknowledging: even an interrupted capture keeps every timestamp.
        with (self.folder / 'timestamps.jsonl').open('a', encoding='utf-8') as saved:
            saved.write(json.dumps({'file': path.name, 'timestamp': params['metadata']['timestamp']}) + '\n')
        self.cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})

    def start(self):
        if STEADY_RECORDING:
            # A tiny recording indicator keeps Chromium painting even on static app screens.
            # Real timestamps remain authoritative; this does not speed up the recording.
            self.page.evaluate("""() => {
              const dot=document.createElement('i'); dot.id='rec-cadence';
              Object.assign(dot.style,{position:'fixed',right:'3px',bottom:'3px',width:'3px',height:'3px',
                borderRadius:'50%',background:'#0d7480',zIndex:'2147483647',pointerEvents:'none'});
              document.body.append(dot);
              const tick=t=>{if(!dot.isConnected)return; dot.style.opacity=String(.35+.15*Math.sin(t/800));
                requestAnimationFrame(tick);};requestAnimationFrame(tick);
            }""")
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 94, "maxWidth": 2880,
                                                "maxHeight": 1800, "everyNthFrame": 1})
        self.page.wait_for_timeout(400)

    def stop(self, hold=1.2):
        self.page.wait_for_timeout(int(hold * 1000))
        end = time.time()
        self.cdp.send("Page.stopScreencast")
        self.page.wait_for_timeout(300)
        timeline = {'version': 1, 'source': 'cdp-screencast-timestamps', 'steady': STEADY_RECORDING,
                    'endTimestamp': end, 'frames': [{'file': path.name, 'timestamp': stamp} for path, stamp in self.frames]}
        (self.folder / 'timeline.json').write_text(json.dumps(timeline, indent=2) + '\n', encoding='utf-8')
        audit = audit_timeline(timeline)
        (self.folder / "timing.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
        if STEADY_RECORDING:
            self.page.evaluate("document.getElementById('rec-cadence')?.remove()")
            validate_cadence(audit)
        write_concat(self.folder, timeline)
        # A designer clip's poster is its finished step; the others start from their first moments.
        poster = self.frames[-1] if self.name.startswith("designer") else self.frames[min(len(self.frames) - 1, 2)]
        (self.folder / "poster.txt").write_text(poster[0].name, encoding="utf-8")
        if not CAPTURE_ONLY:
            encode(self.name)
            encode(self.name, MOBILE_WIDTH, "-m")


def encode(name, width=WIDTH, suffix=""):
    """MP4 (H.264) and WebM (VP9) at 30 fps and `width` pixels, a WebP poster, and the entry in videos.json.

    suffix "-m": the phone version (MOBILE_WIDTH, no poster of its own), saved as <name>-m.mp4 / .webm.
    """
    folder = FRAMES / name
    timeline = load_timeline(folder)
    audit = audit_timeline(timeline)
    if timeline.get('steady'):
        validate_cadence(audit)
    write_concat(folder, timeline)
    audit_file = 'replay-timing.json' if timeline.get('source') == 'legacy-concat-durations' else 'timing.json'
    (folder / audit_file).write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8')
    out = name + suffix
    scale = (f"fps=30,scale={width}:-2:flags=lanczos:in_range=pc:out_range=tv,format=yuv420p,"
             "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    base = ["ffmpeg", "-y", "-loglevel", "error", "-threads", "2", "-f", "concat", "-safe", "0", "-i", str(folder / "list.txt"), "-filter_threads", "2"]
    base += ["-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-threads", "2"]
    run = dict(check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    subprocess.run(base + ["-vf", scale, "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-profile:v", "high",
                           "-movflags", "+faststart", "-an", str(OUT / f"{out}.mp4")], **run)
    subprocess.run(base + ["-vf", scale, "-c:v", "libvpx-vp9", "-crf", "36", "-b:v", "0", "-row-mt", "1", "-cpu-used", "4",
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
        locator.scroll_into_view_if_needed()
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


def workflow(stills=False, count=300, maximum=False):
    """Choose a template, read 300 distinct sheets, fix a flagged one, then grade the same batch.

    stills: no video and no drawn cursor; save the How it works screens at the same moments instead.
    """
    quiet = dict(check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    batch = WORK / f"scans-{count}"
    if not batch.is_dir() or len(list(batch.glob('Sheet_*.jpg'))) != count:
        subprocess.run([CRATOR_PYTHON, str(MAKE_BATCH), '--count', str(count)], **quiet)
    output = WORK / ("Final Exam 2026 - 5000 synthetic" if maximum else "Final Exam 2026 - Hall B")
    if output.resolve().parent != WORK.resolve():
        raise ValueError("Unsafe workflow output path")
    shutil.rmtree(output, ignore_errors=True)
    store = {"crator-prefs-v2": prefs(templateId="class-test-50-questions", inputDir=None, outputDir=str(output),
                                      workersMode="maximum" if maximum else "custom",
                                      workers=None if maximum else 4, handwriting="off")}
    with session(scale=2, storage=store) as page:
        page.context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
            ("http://127.0.0.1:18831", "http://127.0.0.1:18832")) else route.abort())
        page.route("**/api/pick/folder**", lambda route: route.fulfill(
            content_type="application/json", body=json.dumps({"path": str(batch)})))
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
                               timeout=300000 if maximum else 90000)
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
        subprocess.run([CRATOR_PYTHON, str(MAKE_BATCH), "--count", str(count), "--key", str(output)], **quiet)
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
    """Build the aligned exam sheet in the real designer, using its editable controls."""
    sys.path.insert(0, str(ROOT))
    from website.designer_sheet import design
    target = design()
    by_id = {el['id']: el for el in target['elements']}
    foundation = dict(target, elements=[el for el in target['elements'] if el['type'] in ('box', 'text')])
    storage = designer_store(**{"crator-prefs-v2": prefs(sidebarCollapsed=True),
                               "crator-designer-guides": "false"})
    with session(scale=2, width=1280, height=860, storage=storage) as page:
        page.context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
            ("http://127.0.0.1:18831", "http://127.0.0.1:18832")) else route.abort())
        page.route("**/api/design/start*", lambda route: route.fulfill(content_type="application/json",
            body=json.dumps({"design": foundation, "name": target['name'], "description": "",
                             "templateId": None, "sourceId": None, "builtin": False})))
        captured = []
        page.on('request', lambda request: captured.append(request.post_data_json['design'])
                if '/api/design/layout' in request.url and request.method == 'POST' else None)
        goto(page, "#/templates/design?preset=blank", 1800)
        page.wait_for_selector(".dz-inspector", timeout=20000)
        prepare(page)
        inspector = page.locator(".dz-inspector")
        mouse = Mouse(page, 900, 800)

        def typed(label, value, where=inspector):
            field = where.get_by_label(label, exact=True).first
            mouse.click(field, 350, 100)
            field.fill(str(value))
            field.press('Enter')
            page.wait_for_timeout(240)

        def tab(name):
            mouse.click(inspector.get_by_role('tab', name=name, exact=True), 350, 260)

        def add(label, key):
            mouse.click(page.get_by_role('button', name=label, exact=True).first, 650, 450)
            el = by_id[key]
            tab('Content')
            if el.get('title'): typed('Heading', el['title'])
            if el['type'] == 'choice':
                mouse.click(inspector.get_by_role('button', name='A–D', exact=True), 350)
                mouse.click(inspector.get_by_role('button', name='Down', exact=True), 350)
                tab('Data')
                inspector.get_by_label('Used as', exact=True).select_option('set')
                typed('Column name', el['name'])
            elif el['type'] == 'mcq':
                typed('Questions', el['questions'])
                typed('Blocks across', el['columns'])
            elif el['type'] == 'icr': typed('Boxes', el['boxes'])
            elif el['type'] in ('barcode', 'qr'):
                mouse.click(inspector.get_by_role('button', name='Fixed text', exact=True), 350)
                typed('Fixed text', el['source']['value'])
            if el['type'] == 'icr':
                tab('Data')
                typed('Column name', el['name'])
            tab('Layout')
            if el['type'] in ('id', 'choice', 'mcq'):
                for key2, label2 in [('bubble', 'Bubble diameter'), ('pitch', 'Spacing across'),
                                     ('row', 'Spacing down'), ('blockGap', 'Gap between blocks')]:
                    if key2 in el: typed(label2, round(el[key2], 2))
            if el['type'] in ('barcode', 'qr'): typed('Margin', el['quiet'])
            # The options bar positions the item precisely on the common grid.
            for key2, label2 in [('w','Width'), ('h','Height'), ('size','Code size'), ('x','Left edge'), ('y','Top edge')]:
                if key2 in el:
                    field = page.locator('.dz-options-fields').get_by_label(label2, exact=True)
                    if field.count() and field.is_enabled(): typed(label2, el[key2], page.locator('.dz-options-fields'))
            page.keyboard.press('Escape')
            page.wait_for_timeout(350)

        for name, actions in [('roll', [('Roll number','id1')]), ('sets', [('Choice','choice1')]),
                              ('codes', [('Barcode','barcode1'), ('QR code','qr1')]),
                              ('bubbles', [('Multiple choice','mcq1')]), ('handwriting', [('ICR boxes','icr1')])]:
            rec = Recorder(page, 'designer-' + name)
            rec.start()
            for label, key in actions: add(label, key)
            mouse.to(900, 800, 350)
            rec.stop(1.2)
        page.keyboard.press('Escape')
        page.screenshot(path=str(FRAMES / 'designer-final.png'))
        page.screenshot(path=str(SHOTS / 'designer.png'))
        # Record the actual document submitted by the editor, for repeatable exports and review.
        (FRAMES / 'designer-document.json').write_text(json.dumps(captured[-1], indent=2), encoding='utf-8')
        from PIL import Image
        from src.design.model import lint
        from src.design.render import rasterize, render_pdf_bytes
        document = captured[-1]
        assert not lint(document), lint(document)
        paper = page.locator('.dz-paper-shadow').first
        paper.screenshot(path=str(FRAMES / 'designer-paper.png'))
        # Native print render of the exact document built by the editor, sharp at every website size.
        bgr = rasterize(render_pdf_bytes(document), dpi=220, grayscale=False)[0]
        original = Image.fromarray(bgr[:, :, ::-1]).convert('RGB')
        original.save(FRAMES / 'designer-print.png')
        manifest_path = ROOT / 'website/assets/manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        for name in ('designer', 'codes'):
            image = original if name == 'designer' else original.crop((
                round(original.width * 10 / 210), round(original.height * 18 / 297),
                round(original.width * 200 / 210), round(original.height * 128 / 297)))
            variants = []
            for width in (480, 800, 1200, 1600):
                if width > image.width: continue
                height = round(image.height * width / image.width)
                filename = f'{name}-{width}.webp'
                image.resize((width,height), Image.Resampling.LANCZOS).save(ROOT / 'website/assets' / filename, 'WEBP', quality=78)
                variants.append(dict(file=filename, width=width, height=height))
            manifest[name] = dict(source='real app designer: native print of aligned Science - Class 10 sheet', crop=None, variants=variants)
        manifest_path.write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8', newline='\r\n')


def reencode_shipped():
    """Repair old recordings when the original JPEG frames are unavailable. Limited threads."""
    for path in sorted(OUT.glob('*.mp4')):
        names = sys.argv[sys.argv.index('--reencode-shipped') + 1:]
        if names and path.stem not in names:
            continue
        source = FRAMES / ('original-' + path.name)
        source.parent.mkdir(parents=True, exist_ok=True)
        if not source.exists(): shutil.copyfile(path, source)
        probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
            'stream=color_range', '-of', 'json', str(source)], check=True, capture_output=True, text=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        in_range = 'tv' if json.loads(probe.stdout)['streams'][0].get('color_range') == 'tv' else 'pc'
        common = ['ffmpeg', '-y', '-loglevel', 'error', '-threads', '2', '-i', str(source),
                  '-filter_threads', '2', '-vf', f'scale=in_range={in_range}:out_range=tv,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709', '-pix_fmt', 'yuv420p',
                  '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-threads', '2', '-an']
        for ext, codec in [('mp4', ['-c:v','libx264','-preset','medium','-crf','23','-movflags','+faststart']),
                           ('webm', ['-c:v','libvpx-vp9','-crf','36','-b:v','0','-row-mt','1','-cpu-used','4'])]:
            subprocess.run(common + codec + [str(path.with_suffix('.'+ext))], check=True,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        print('Re-encoded', path.stem, flush=True)


SCENES = {"workflow": workflow, "stills": lambda: workflow(stills=True), "designer": designer}
SCENES['workflow-5000'] = lambda: workflow(count=5000, maximum=True)

if __name__ == "__main__":
    if "--reencode-shipped" in sys.argv:
        reencode_shipped()
        sys.exit()
    if sys.argv[1:2] == ["--encode"]:  # encode again from the frames of the last recording
        for name in sys.argv[2:]:
            encode(name)
            encode(name, MOBILE_WIDTH, "-m")
        sys.exit()
    for scene in [arg for arg in sys.argv[1:] if arg != "--capture-only"] or ['workflow', 'stills', 'designer']:
        print("==", scene, flush=True)
        SCENES[scene]()
