"""Agent-only event sink. A runner or a build with licensing off has no recorder."""

from src.build_info import licensing_enforced

recorder = None


def enabled():
    return bool(recorder and licensing_enforced() and recorder.enabled())


def count(name, amount=1):
    if recorder and licensing_enforced():
        recorder.count(name, amount)


def measure(name, value):
    if recorder and licensing_enforced():
        recorder.measure(name, value)


def fault(error, location, *, crash=False):
    if recorder and licensing_enforced():
        recorder.fault(error, location, crash=crash)
