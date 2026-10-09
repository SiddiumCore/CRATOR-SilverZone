"""Synthetic computer and explicit consent; no native identifiers or network."""

import copy

APP = {"version": "1.2.0", "build": "source", "channel": "development"}
COMPUTER = {
    "os": "windows", "osVersion": "11", "osBuild": "26100", "cpu": "TEST CPU", "cores": 8,
    "ramGb": 16, "gpu": "TEST GPU", "screens": [{"width": 1920, "height": 1080}],
    "language": "en-IN", "timeZone": "Asia/Kolkata", "vm": False, "vmVendor": "",
}


def terms():
    return {"version": "2026-10-2", "privacyVersion": "2026-10-2", "acceptedAt": 1800000000, "institution": "TEST School"}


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
