"""Optimise inspected guide screenshots and compose icons from the existing logo."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "website/assets"
OUT.mkdir(parents=True, exist_ok=True)
SHOTS = ROOT / "web/src/guide/shots"
SPEC = {
    "designer": ("designer-editor.webp", None),
    "review": ("results-review.webp", (675, 120, 1440, 520)),
    "evaluation": ("evaluate-results-dashboard.webp", (255, 310, 1420, 810)),
}
manifest = {}
for name, (source, crop) in SPEC.items():
    original = Image.open(SHOTS / source).convert("RGB")
    if crop:
        original = original.crop(crop)
    variants = []
    for width in sorted(set((480, 960, 1440, original.width))):
        if width > original.width:
            continue
        height = round(original.height * width / original.width)
        resized = original.resize((width, height), Image.Resampling.LANCZOS)
        filename = f"{name}-{width}.webp"
        resized.save(OUT / filename, "WEBP", quality=78, method=6)
        variants.append({"file": filename, "width": width, "height": height})
    manifest[name] = {"source": source, "crop": crop, "variants": variants}
logo = Image.open(ROOT / "web/public/logo.png").convert("RGB")
logo.resize((96, 96), Image.Resampling.LANCZOS).save(OUT / "logo.webp", "WEBP", quality=85)
logo.resize((64, 64), Image.Resampling.LANCZOS).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (64, 64)])
preview = Image.new("RGB", (1200, 630), "#f4f5f7")
draw = ImageDraw.Draw(preview)
font = lambda size: ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", size)
bold = lambda size: ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", size)
preview.paste(logo.resize((160, 160), Image.Resampling.LANCZOS), (70, 65))
draw.text((255, 90), "CRATOR", font=bold(66), fill="#14181d")
draw.text((75, 280), "Read OMR sheets on your own PC.", font=bold(50), fill="#14181d")
draw.text((75, 365), "Results in minutes. Data stays with your school.", font=font(34), fill="#434c56")
draw.rounded_rectangle((75, 460, 475, 530), 12, fill="#0d7480")
draw.text((102, 469), "Design. Read. Review.", font=bold(32), fill="white")
preview.save(OUT / "social.webp", "WEBP", quality=85, method=6)
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({p.name: p.stat().st_size for p in OUT.iterdir() if p.is_file()}, indent=2))
