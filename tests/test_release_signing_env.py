"""Unattended signing (owner, 9 December 2026: "can you please make the signing automatic ... i am sleeping ... I have saved
the key in the environment variable named CRATOR_Signing").

``release_build.release_passphrase`` uses a passphrase saved in CRATOR_Signing without asking, stops at once when it does
not open the key, and asks as before when none is saved. A TEST key with its own TEST passphrase only: the real variable's
value is never read here (the user-environment lookup is replaced in every test, and the process variable is set or
removed by the test), and never printed. ``Publish-CRATOR.ps1 -Unattended`` is checked as text: it is never run here.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from tools.nuitka import release_build as build

TEST_PASSPHRASE = "TEST-only-signing-passphrase"
ROOT = Path(__file__).resolve().parents[1]
PUBLISH = ROOT / "build" / "nuitka" / "Publish-CRATOR.ps1"


@pytest.fixture()
def key_bytes() -> bytes:
    return ed25519.Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(TEST_PASSPHRASE.encode()))


@pytest.fixture()
def user_environment(monkeypatch):
    """The user's saved variables as this test sets them: the real HKCU\\Environment is never read."""
    saved = {}

    def lookup(name):
        return saved.get(name)

    monkeypatch.setattr(build, "user_environment", lookup)
    monkeypatch.delenv(build.SIGNING_VARIABLE, raising=False)
    return saved


def _never_asked(_prompt):
    raise AssertionError("a saved passphrase must never lead to a prompt")


def test_the_variable_set_right_signs_without_asking(key_bytes, user_environment, monkeypatch, capsys):
    monkeypatch.setenv(build.SIGNING_VARIABLE, TEST_PASSPHRASE)
    assert build.release_passphrase(key_bytes, ask=_never_asked) == TEST_PASSPHRASE
    out = capsys.readouterr()
    assert "Using the release-key passphrase saved in the environment variable CRATOR_Signing." in out.out
    assert TEST_PASSPHRASE not in out.out + out.err


def test_the_variable_saved_for_the_user_only_is_found_in_the_registry(key_bytes, user_environment):
    """A window opened before the variable was saved: the user's environment (the registry) has it."""
    user_environment[build.SIGNING_VARIABLE] = TEST_PASSPHRASE
    assert build.release_passphrase(key_bytes, ask=_never_asked) == TEST_PASSPHRASE


def test_the_variable_set_wrong_stops_at_once_without_a_prompt(key_bytes, user_environment, monkeypatch, capsys):
    monkeypatch.setenv(build.SIGNING_VARIABLE, "TEST-wrong-passphrase")
    user_environment[build.SIGNING_VARIABLE] = "TEST-also-wrong"
    with pytest.raises(ValueError) as refused:
        build.release_passphrase(key_bytes, ask=_never_asked)
    words = str(refused.value)
    assert words.startswith("The passphrase saved in the environment variable CRATOR_Signing does not open the release key.")
    assert "Nothing was signed." in words
    out = capsys.readouterr()
    assert "TEST-wrong-passphrase" not in words + out.out + out.err and "TEST-also-wrong" not in words + out.out + out.err


def test_a_process_copy_windows_expanded_falls_back_to_the_saved_value(key_bytes, user_environment, monkeypatch):
    """The process's copy differs from the saved one (it started before a change, or Windows expanded a %): the saved one."""
    monkeypatch.setenv(build.SIGNING_VARIABLE, "TEST-stale-copy")
    user_environment[build.SIGNING_VARIABLE] = TEST_PASSPHRASE
    assert build.release_passphrase(key_bytes, ask=_never_asked) == TEST_PASSPHRASE


def test_without_the_variable_it_asks_as_before(key_bytes, user_environment, capsys):
    answers = iter(["TEST-typo", TEST_PASSPHRASE])
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return next(answers)

    assert build.release_passphrase(key_bytes, ask=ask) == TEST_PASSPHRASE
    assert prompts == ["Release-key passphrase (hidden while you type or paste): "] * 2
    assert "That passphrase does not open the release key. Try again." in capsys.readouterr().out


def test_without_the_variable_three_wrong_answers_stop(key_bytes, user_environment):
    with pytest.raises(ValueError, match="could not be opened with that passphrase"):
        build.release_passphrase(key_bytes, ask=lambda _prompt: "TEST-wrong")


def test_sign_pending_takes_its_passphrase_from_release_passphrase():
    """sign_pending has no prompt of its own any more: release_passphrase is the only place a passphrase comes from."""
    import inspect

    source = inspect.getsource(build.sign_pending)
    assert "release_passphrase(key_bytes)" in source and "getpass" not in source


# ---------------------------------------------------------------- Publish-CRATOR.ps1 -Unattended (checked as text)


def _publish() -> str:
    return PUBLISH.read_bytes().decode("ascii")  # Windows PowerShell 5.1 reads a file without a BOM as ANSI: ASCII only


def test_publish_without_the_switch_pauses_and_asks_as_before():
    text = _publish()
    lines = text.splitlines()
    pauses = [number for number, line in enumerate(lines) if "Read-Host" in line]
    assert len(pauses) == 3  # after a stop, before the upload, at the end
    for number in pauses:
        # In an else of "if ($Unattended)", or after the unattended run has ended ("exit 0" just before).
        guarded = any("} else {" in lines[at] or "exit 0" in lines[at] for at in range(max(0, number - 3), number))
        assert guarded, lines[number]
    assert "if ($Unattended) {\n    Close-Log\n    exit 0\n}\nRead-Host 'Press Enter to close'" in text
    assert "Step \"1/4  Sign CRATOR $version - type or paste your release-key passphrase and press Enter (it stays hidden)\"" in text
    # Every check is still there.
    for check in ("gh auth status", "gh release view", "publish_checks.py') verify", "smoke_release.py", "Missing after signing",
                  "gh release download", "GitHub does not hold the new release.json yet"):
        assert check in text, check


def test_publish_unattended_needs_the_variable_and_gives_it_to_the_signing_step_only():
    text = _publish()
    assert re.search(r"param\(\s*\[switch\]\$Unattended\s*\)", text)
    assert "[Environment]::GetEnvironmentVariable('CRATOR_Signing', 'User')" in text
    assert "Stop-Publish 'Unattended publishing needs the release-key passphrase in the user environment variable CRATOR_Signing" in text
    # Removed from this process at once; set only around the signing step and removed after it (and at the end).
    first_removal = text.index("Remove-Item Env:CRATOR_Signing")
    assert first_removal < text.index("Start-Transcript")
    assert text.count("$env:CRATOR_Signing = $secret") == 1
    signing = text.index("$env:CRATOR_Signing = $secret")
    assert text.index("Remove-Item Env:CRATOR_Signing", signing) < text.index("Step '2/4  Check the signed copy'")
    # The passphrase is never written out: never in a Write-Host, never on a command line.
    for line in text.splitlines():
        if "$secret" in line:
            assert not re.search(r"Write-Host|Write-Output|Add-Content|Out-File|Set-Content|--", line), line
    # A log next to the evidence, the passphrase taken out should a program ever print it; exit 0 / 1, no pause.
    assert "publish-unattended-{0:yyyyMMdd-HHmmss}.log" in text and "Move-Item $log $moved -Force" in text
    assert "$text.Replace($secret, '[passphrase removed]')" in text
    assert text.rstrip().endswith("Read-Host 'Press Enter to close'") and "    Close-Log\n    exit 0\n}" in text


def test_publish_unattended_signs_in_a_child_powershell_and_the_interactive_call_is_unchanged():
    """Review of 9 December 2026: run in this PowerShell under 2>&1, build_release.ps1 ('Stop') died at the first warning a
    program printed on stderr. Unattended, it runs in a child powershell.exe -File (which inherits CRATOR_Signing); a script
    is never run in-process under Invoke-Logged; without the switch the call is the one 2.6.2 had."""
    text = _publish()
    sign = ("-SignPending $pending.FullName -ReleaseKeyFile $key -Installer")
    child = ("Invoke-Logged { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "
             "(Join-Path $repo 'build\\nuitka\\build_release.ps1') " + sign + " }")
    assert text.count(child) == 1
    assert text.count("        & (Join-Path $repo 'build\\nuitka\\build_release.ps1') " + sign + "\n") == 1
    assert text.index("$env:CRATOR_Signing = $secret") < text.index(child) < text.index("Remove-Item Env:CRATOR_Signing", text.index(child))
    logged = [line.strip() for line in text.splitlines() if "Invoke-Logged {" in line]
    assert len(logged) == 4
    for line in logged:
        # Programs only: python and gh run under 'Continue' here; a .ps1 runs in its own powershell.exe.
        assert re.match(r"Invoke-Logged \{( & (powershell\.exe -NoProfile -ExecutionPolicy Bypass -File|\$python|gh) |$)", line), line
        assert ".ps1" not in line or "powershell.exe" in line, line


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell")
def test_publish_parses_in_windows_powershell():
    command = ("$errors = $null; [System.Management.Automation.Language.Parser]::ParseFile("
               f"'{PUBLISH}', [ref]$null, [ref]$errors) | Out-Null; $errors.Count")
    found = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)
    assert found.returncode == 0 and found.stdout.strip() == "0", found.stdout + found.stderr
