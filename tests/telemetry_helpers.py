"""Synthetic computer and explicit consent; no native identifiers or network."""

import copy
from pathlib import Path

LEGAL = Path(__file__).resolve().parents[1] / "legal"

APP = {"version": "2.0.0", "build": "source", "channel": "development"}
COMPUTER = {
    "os": "windows", "osVersion": "11", "osBuild": "26100", "cpu": "TEST CPU", "cores": 8,
    "ramGb": 16, "gpu": "TEST GPU", "screens": [{"width": 1920, "height": 1080}],
    "language": "en-IN", "timeZone": "Asia/Kolkata", "vm": False, "vmVendor": "",
}


def shipped_legal(name, field="version"):
    """A front-matter field of the bundled legal text, so tests follow the texts the app ships."""
    front = (LEGAL / f"{name}.md").read_text(encoding="utf-8").split("---", 2)[1]
    return next(line.split(": ", 1)[1].strip() for line in front.splitlines() if line.startswith(field + ": "))


def terms():
    return {"version": shipped_legal("terms"), "privacyVersion": shipped_legal("privacy"),
            "acceptedAt": 1800000000, "institution": "TEST School"}


def contact():
    return {"name": "TEST Person", "email": "person@school.test", "phone": "+91 98765 43210"}


def maximal_report():
    from src.licensing.telemetry import NUMBERS, empty_value
    from src.licensing.usage import GUIDE_CHAPTERS, fault_identity, _set

    report = empty_value()
    report.update(day="2027-01-15", app=dict(APP), computer=copy.deepcopy(COMPUTER))
    for name, rule in NUMBERS.items():
        if name.startswith(("use.", "health.")):
            _set(report, name, rule["maximum"])
    report["use"]["guideChapters"] = sorted(GUIDE_CHAPTERS)
    report["health"]["errors"] = [fault_identity(ValueError(), maximal_report)]
    report["health"]["crashes"] = [fault_identity(RuntimeError(), maximal_report)]
    return report
