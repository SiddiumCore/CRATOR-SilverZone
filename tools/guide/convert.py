"""<work>/raw/<id>.png -> web/src/guide/shots/<id>.webp (a Python with Pillow and WebP, e.g. the conda "omr" one).

python convert.py [id ...]   (default: every PNG in <work>/raw except "_" exploration captures)
Max width 1440 px (the guide shows images at most 720 px wide; x2). Quality 82, method 6; if a file is
over its budget (full window 160 KB, crops 120 KB) the quality steps down to 70 at most.
"""
import sys

from PIL import Image

from paths import RAW, SHOTS as OUT

FULL = {
	"getting-started-window", "getting-started-reconnect", "process-tour", "results-list", "results-review",
	"evaluate-picker", "evaluate-workspace", "evaluate-marking", "evaluate-grading", "evaluate-results-dashboard",
	"templates-gallery", "templates-preview", "tools-compress", "tools-match-report", "settings-page",
	"using-the-guide-overview", "using-the-guide-search",
	# large dialogs, nearly the whole window
	"process-template-picker", "process-test-dialog", "templates-test",
	"drawer-upload", "drawer-workspace", "drawer-arrange", "drawer-outside-frame", "drawer-shortcuts",
	"designer-start", "designer-editor", "designer-issues", "designer-example", "printing-tour",
}


def convert(shot_id):
	src = RAW / f"{shot_id}.png"
	image = Image.open(src).convert("RGB")
	w, h = image.size
	if w > 1440:
		image = image.resize((1440, round(h * 1440 / w)), Image.LANCZOS)
	budget = 160_000 if shot_id in FULL else 120_000
	dst = OUT / f"{shot_id}.webp"
	for quality in (82, 79, 76, 73, 70):
		image.save(dst, "WEBP", quality=quality, method=6)
		size = dst.stat().st_size
		if size <= budget:
			break
	print(f"{shot_id:36s} {w}x{h} -> {image.size[0]}x{image.size[1]}  q{quality}  {size / 1024:.0f} KB{'  OVER BUDGET' if size > budget else ''}")
	return size


if __name__ == "__main__":
	OUT.mkdir(exist_ok=True)
	# Ids starting with "_" are exploration captures (cap_drawer.py drawer-explore), never Guide screenshots.
	ids = sys.argv[1:] or sorted(p.stem for p in RAW.glob("*.png") if not p.stem.startswith("_"))
	for shot_id in ids:
		convert(shot_id)
