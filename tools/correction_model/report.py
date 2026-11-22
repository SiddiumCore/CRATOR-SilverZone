"""Detection on a synthetic set (h1 = an earlier, h2, val) from evaluate's output, with a decision re-made offline:
a file is marked when, at cell threshold T, a mark has ink >= INK and longest side >= EXT.
Usage: report.py <set> <results.json> [T] [INK] [EXT] [--grid]"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)


def manifest(which):
    import sheets as q

    path = q.H1 / "manifest.json" if which == "h1" else q.WORK / which / "manifest.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    visible = json.loads((q.WORK / "data" / f"{which}_visible.json").read_text(encoding="utf-8"))
    for r in rows:
        r.update(visible.get(r["file"], {}))
    if which == "h1":
        for r in rows:
            # the owner's policy (22 Nov 2026): a stray line of 1.5 mm or more is a correction; only dots are not
            if r.get("small") and r.get("kind") == "stray_line":
                r["small"] = False
    return rows


COLOUR = True  # the coloured-ink backstop counts too (report.py ... --no-colour: the segmenter alone)


def decide(res, t, ink, ext, peak=0.0):
    model = any(m[0] >= ink and m[1] >= ext and (len(m) < 7 or m[6] >= peak) for m in res["grid"][str(t)])
    return model or (COLOUR and bool(res.get("colour")))


def clear(r, which):
    """A correction one can see: its visible part (the crop against its twin's) is at least the policy's size."""
    b = r.get("visible_bbox")
    return bool(b) and r.get("visible_px", 0) >= 25 and max(b[2], b[3]) >= 9


def table(rows, results, key, t, ink, ext, title):
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    print(f"  {title}")
    for g in sorted(groups, key=str):
        items = groups[g]
        hit = sum(1 for r in items if decide(results[r["file"]], t, ink, ext))
        print(f"    {str(g):<16} {hit:>5}/{len(items):<5} {100 * hit / len(items):6.1f}%")


def main():
    global COLOUR
    COLOUR = "--no-colour" not in sys.argv
    which, path = sys.argv[1], sys.argv[2]
    args = [a for a in sys.argv[3:] if not a.startswith("--")]
    t = float(args[0]) if len(args) > 0 else 0.5
    ink = int(args[1]) if len(args) > 1 else 25
    ext = int(args[2]) if len(args) > 2 else 9
    results = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = [r for r in manifest(which) if r["file"] in results]
    twins = [r for r in rows if r["twin"]]
    small = [r for r in rows if r.get("small")]
    corr = [r for r in rows if not r["twin"] and not r.get("small")]
    corr_clear = [r for r in corr if clear(r, which)]
    if "--grid" in sys.argv:
        for tt in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
            for ii, ee in ((25, 9), (40, 12), (60, 15)):
                fa = sum(decide(results[r["file"]], tt, ii, ee) for r in twins)
                hit = sum(decide(results[r["file"]], tt, ii, ee) for r in corr_clear)
                pen = [r for r in corr_clear if r["pen"] == "pencil"]
                hp = sum(decide(results[r["file"]], tt, ii, ee) for r in pen)
                ink_ = [r for r in corr_clear if r["pen"] != "pencil"]
                hi = sum(decide(results[r["file"]], tt, ii, ee) for r in ink_)
                sm = sum(decide(results[r["file"]], tt, ii, ee) for r in small)
                print(f"T {tt} ink {ii} ext {ee}: ink {100 * hi / max(1, len(ink_)):.2f}%  pencil {100 * hp / max(1, len(pen)):.2f}%  "
                      f"all {100 * hit / max(1, len(corr_clear)):.2f}%  twins FA {fa}/{len(twins)}  small {sm}/{len(small)}")
        return
    print(f"{which}: T {t} ink {ink} ext {ext}; corrections {len(corr)} (clear {len(corr_clear)}), small {len(small)}, twins {len(twins)}")
    fa = [r["file"] for r in twins if decide(results[r["file"]], t, ink, ext)]
    print(f"  twins marked (false alarms): {len(fa)}/{len(twins)} = {100 * len(fa) / max(1, len(twins)):.2f}%  {fa[:12]}")
    hit = sum(decide(results[r["file"]], t, ink, ext) for r in corr_clear)
    print(f"  clear corrections found: {hit}/{len(corr_clear)} = {100 * hit / max(1, len(corr_clear)):.2f}%")
    table(corr_clear, results, lambda r: "pencil" if r["pen"] == "pencil" else "ink", t, ink, ext, "by ink")
    table(corr_clear, results, lambda r: r["pen"], t, ink, ext, "by pen")
    table(corr_clear, results, lambda r: r["kind"], t, ink, ext, "by kind")
    table(corr_clear, results, lambda r: r["field"], t, ink, ext, "by field")
    table(corr_clear, results, lambda r: r["batch"], t, ink, ext, "by batch")
    if len(corr_clear) != len(corr):
        unclear = [r for r in corr if not clear(r, which)]
        hit_u = sum(decide(results[r["file"]], t, ink, ext) for r in unclear)
        print(f"  not clear (visible part under the policy's size): {hit_u}/{len(unclear)} found")
    table(small, results, lambda r: r["kind"], t, ink, ext, "small marks (should NOT count)")


if __name__ == "__main__":
    main()
