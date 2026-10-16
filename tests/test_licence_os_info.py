"""The operating-system facts a licence request sends (FINDINGS F15): the licence server accepts at most 40
characters each, so a Mac sends its macOS version and build instead of the long Darwin kernel banner."""

from __future__ import annotations

import platform
import subprocess
import sys
from types import SimpleNamespace

from src.licensing.client import os_info

BANNER = "Darwin Kernel Version 27.0.0: Mon Sep  1 21:14:52 PDT 2026; root:xnu-12377.1.9~3/RELEASE_ARM64_T6000"


def test_windows_sends_what_it_always_sent(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "release", lambda: "10")
    monkeypatch.setattr(platform, "version", lambda: "10.0.26200")
    assert os_info() == {"name": "windows", "version": "10", "build": "10.0.26200"}


def test_mac_sends_the_macos_version_and_build(monkeypatch):
    calls = []

    def sw_vers(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout="26A434\n")

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform, "version", lambda: BANNER)
    monkeypatch.setattr(platform, "mac_ver", lambda: ("27.0.1", ("", "", ""), "arm64"))
    monkeypatch.setattr(subprocess, "run", sw_vers)
    assert os_info() == {"name": "macos", "version": "27.0.1", "build": "26A434"}
    assert calls == [["/usr/bin/sw_vers", "-buildVersion"]]


def test_mac_without_sw_vers_falls_back_to_short_values(monkeypatch):
    def missing(command, **kwargs):
        raise FileNotFoundError(command[0])

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform, "version", lambda: BANNER)
    monkeypatch.setattr(platform, "mac_ver", lambda: ("", ("", "", ""), ""))
    monkeypatch.setattr(platform, "release", lambda: "27.0.0")
    monkeypatch.setattr(subprocess, "run", missing)
    info = os_info()
    assert info == {"name": "macos", "version": "27.0.0", "build": "27.0.0"}
    assert all(len(value) <= 40 for value in info.values())
