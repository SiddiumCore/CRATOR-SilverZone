"""Reduce operation results to the schema's numeric counters at agent boundaries."""

from src.licensing import metrics


def batch_started(document):
    if not metrics.recorder:
        return
    meta = document.get("crator") or {}
    fields = meta.get("fields") or []
    zones = meta.get("zones") or []
    metrics.count("use.batches.started")
    metrics.count("use.fieldKinds.bubbleGroups", len(fields) or len(document.get("fieldBlocks") or {}))
    metrics.count("use.fieldKinds.codes", sum(zone.get("kind") in ("barcode", "qr") for zone in zones))
    metrics.count("use.fieldKinds.boxedDigits", sum(zone.get("kind") == "icr" for zone in zones))
    metrics.count("use.fieldKinds.handwritingBoxes", sum(zone.get("kind") == "handwriting" for zone in zones))


def batch_finished(state, result):
    if not metrics.recorder:
        return
    outcome = {"done": "finished", "error": "failed", "stopped": "cancelled"}[state]
    metrics.count("use.batches." + outcome)
    if state == "error":
        metrics.fault(ChildProcessError(), batch_finished)
    metrics.count("use.sheetsRead", int((result.get("counts") or {}).get("total") or 0))
    rate = result.get("rate")
    if isinstance(rate, (int, float)) and rate >= 0:
        metrics.measure("use.sheetsPerMinuteMedian", rate)


def exported(kinds):
    # Requested names never become report properties.
    for kind in ("xlsx", "csv", "pdf", "images"):
        if kind in kinds:
            metrics.count("use.exports." + kind)


def handwriting_counts(folder):
    if not metrics.recorder:
        return
    from src.licensing.store import read_json

    counts = read_json(folder / "reading-counts.json") or {}
    for field, name in (("offline", "use.handwritingOfflineBoxes"), ("ai", "use.readWithAiBoxes")):
        value = counts.get(field, 0)
        if type(value) is int and value >= 0:
            metrics.count(name, value)
