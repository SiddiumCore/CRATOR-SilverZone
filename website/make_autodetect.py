"""What the template drawer's Auto-detect finds on the hero sheet, for the Home page's try-it demo.

    python website/make_autodetect.py [agent port, default 18831]

Asks a running CRATOR agent (the guide dev agent on a test port, never 5757) exactly what the drawer asks:
upload the full hero page (website/.test-runtime/hero-full.jpg, made by make_hero_sheet.py), align it by
its corner markers, then Auto-detect. The fields and zones it returns are mapped from the aligned frame
onto the hero image the website shows and written to website/src/autodetect.json.
"""
import json
import sys
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "website/.test-runtime/hero-full.jpg"
HERO = json.loads((ROOT / "website/src/hero-sheet.json").read_text(encoding="utf-8"))
OUT = ROOT / "website/src/autodetect.json"
CROP_MM = 3.0  # make_hero_sheet.py crops the page 3 mm in from the left and top
SCALE = 2400 / 210.0


def call(base, path, body=None, form=None):
    if form is not None:
        boundary = uuid.uuid4().hex
        name, data = form
        payload = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                   f"Content-Type: image/jpeg\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(base + path, payload, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        request = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18831
    if port == 5757:
        sys.exit("Use a test agent, not the owner's CRATOR on 5757.")
    base = f"http://127.0.0.1:{port}"
    draft = call(base, "/api/drawer/document", form=("Unit test - Mathematics.jpg", SHEET.read_bytes()))
    align = call(base, f"/api/drawer/{draft['draftId']}/align", {"page": 0, "mode": "markers"})
    if not align.get("found"):
        sys.exit(f"Markers not found: {align.get('message')}")
    found = call(base, "/api/drawer/autodetect", {"draftId": draft["draftId"]})
    width, height = align["pageDimensions"]  # the aligned frame between the marker centres
    centres = sorted(align["centres"], key=lambda c: (c[1], c[0]))
    top = sorted(centres[:2], key=lambda c: c[0])
    bottom = sorted(centres[2:], key=lambda c: c[0])
    left_x, right_x = (top[0][0] + bottom[0][0]) / 2, (top[1][0] + bottom[1][0]) / 2
    top_y, bottom_y = (top[0][1] + top[1][1]) / 2, (bottom[0][1] + bottom[1][1]) / 2
    offset = CROP_MM * SCALE
    sx, sy = (right_x - left_x) / width, (bottom_y - top_y) / height

    def to_hero(x, y, w, h):
        """Aligned-frame pixels to hero-image pixels (the page is straight, so the map is a scale and a shift)."""
        return [round(left_x + x * sx - offset, 1), round(top_y + y * sy - offset, 1), round(w * sx, 1), round(h * sy, 1)]

    items = []
    for field in found["fields"]:
        (x, y), (bw, bh) = field["origin"], field["bubble"]
        rect = [x, y, (field["cols"] - 1) * field["colGap"] + bw, (field["rows"] - 1) * field["rowGap"] + bh]
        labels = field.get("labels") if isinstance(field.get("labels"), dict) else {}
        items.append({"kind": field["kind"], "name": field["name"], "rect": to_hero(*rect), "rows": field["rows"],
                      "cols": field["cols"], "values": field["values"], "start": labels.get("start"),
                      "confidence": field.get("confidence")})
    for zone in found["zones"]:
        items.append({"kind": zone["kind"], "name": zone["name"], "rect": to_hero(*zone["rect"]), "value": zone.get("value"),
                      "boxes": zone.get("boxes"), "symbology": zone.get("symbology")})
    OUT.write_text(json.dumps({"image": [HERO["width"], HERO["height"]], "items": items,
                               "stats": found.get("stats")}, indent=1) + "\n", encoding="utf-8", newline="\n")
    for item in items:
        print(item["kind"], item["name"], item["rect"], item.get("value") or "")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
