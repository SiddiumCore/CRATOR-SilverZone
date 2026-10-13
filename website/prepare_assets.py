"""Prepare the inspected, anonymous real-app captures the Features and How it works pages show, plus logo and
social image. The How it works screens come from `record_videos.py stills`."""
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "website/assets"
SHOTS = ROOT / "website/.review/product"
OUT.mkdir(parents=True, exist_ok=True)
# Crops are expressed in the 1440 x 900 viewport, multiplied by device scale 2.
SPEC = {
    "choose": ("choose", None),
    "folder": ("folder", None),
    "reading": ("reading", None),
    "review-done": ("review-done", None),
    "results": ("results", None),
    "designer": ("designer", (490, 105, 1420, 865)),
    "review-crop": ("review", (700, 110, 1430, 510)),
    "rules": ("rules", (250, 120, 1080, 370)),
    "codes": ("codes", (520, 210, 1100, 580)),
    "reports": ("results", (255, 115, 1420, 800)),
}
# make_hero_sheet.py and make_class.py register their own images: keep every entry this script does not make.
manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))


def variants(name, original, widths, quality=76):
    result = []
    for width in sorted(set(widths)):
        if width > original.width:
            continue
        height = round(original.height * width / original.width)
        resized = original.resize((width, height), Image.Resampling.LANCZOS)
        filename = f"{name}-{width}.webp"
        resized.save(OUT / filename, "WEBP", quality=quality, method=6)
        result.append({"file": filename, "width": width, "height": height})
    return result


for name, (source, crop) in SPEC.items():
    # record_videos.py designer owns these regenerated images and their common-grid sheet.
    if name in ('designer', 'codes') and manifest[name]['source'].startswith('real app designer:'):
        continue
    original = Image.open(SHOTS / f"{source}.png").convert("RGB")
    if crop:
        original = original.crop(tuple(n * 2 for n in crop))
    widths = (480, 960, 1440) if crop is None else (480, 800, 1200, 1600)  # never upscaled (see variants)
    manifest[name] = {"source": f"headless capture: {source}.png", "crop": list(crop) if crop else None,
                      "variants": variants(name, original, widths)}
logo = Image.open(ROOT / "web/public/logo.png").convert("RGB")
logo.resize((96, 96), Image.Resampling.LANCZOS).save(OUT / "logo.webp", "WEBP", quality=85)
logo.resize((64, 64), Image.Resampling.LANCZOS).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (64, 64)])
# social.webp is made by make_social.py from the built hero.
# This tracked file was CRLF in the original checkout.
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\r\n")
print(json.dumps({name: sum((OUT / item["file"]).stat().st_size for item in record["variants"])
                  for name, record in manifest.items()}, indent=2))
