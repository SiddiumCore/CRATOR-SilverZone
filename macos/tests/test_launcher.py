"""macos/launcher.py: what the compiled app prepares before any shared CRATOR code runs."""

import os
import ssl
import sys
from pathlib import Path

import pytest

from macos import launcher

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS entry points")


@pytest.fixture
def packaged(monkeypatch):
    monkeypatch.setattr(launcher, "_is_packaged", lambda: True)


@pytest.fixture
def clean_environment(monkeypatch, tmp_path):
    for name in ("MPLCONFIGDIR", "MPLBACKEND", "SSL_CERT_FILE", "CRATOR_CA_STORE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(launcher, "CACHE_ROOT", tmp_path / "Caches" / "org.crator.omr")
    monkeypatch.setattr(launcher, "LOG_ROOT", tmp_path / "Logs" / "CRATOR")
    return tmp_path


def test_matplotlib_uses_one_persistent_cache_and_agg(clean_environment):
    launcher._configure_matplotlib_cache()
    assert os.environ["MPLBACKEND"] == "Agg"
    assert Path(os.environ["MPLCONFIGDIR"]) == clean_environment / "Caches/org.crator.omr/matplotlib"
    assert Path(os.environ["MPLCONFIGDIR"]).is_dir()


def test_matplotlib_keeps_a_cache_folder_already_chosen(clean_environment, monkeypatch):
    monkeypatch.setenv("MPLCONFIGDIR", str(clean_environment / "chosen"))
    launcher._configure_matplotlib_cache()
    assert os.environ["MPLCONFIGDIR"] == str(clean_environment / "chosen")


def test_matplotlib_cache_failure_never_stops_crator(clean_environment, monkeypatch):
    blocker = clean_environment / "Caches"
    blocker.write_text("a file where the cache folder should go", encoding="utf-8")
    launcher._configure_matplotlib_cache()
    assert "MPLCONFIGDIR" not in os.environ  # Matplotlib then uses its own fallback


def test_source_runs_keep_the_environments_certificate_store(clean_environment):
    assert launcher.configure_certificates() is None
    assert "SSL_CERT_FILE" not in os.environ


def test_app_combines_bundled_and_macos_certificates(clean_environment, packaged):
    store = launcher.configure_certificates()
    assert store == clean_environment / "Caches/org.crator.omr/ca-certificates.pem"
    assert os.environ["SSL_CERT_FILE"] == str(store) == os.environ["CRATOR_CA_STORE"]
    text = store.read_text(encoding="ascii", errors="replace")
    import certifi

    assert text.startswith(Path(certifi.where()).read_text(encoding="ascii", errors="replace").rstrip("\n"))
    assert text.count("-----BEGIN CERTIFICATE-----") > Path(certifi.where()).read_text().count("BEGIN CERTIFICATE")
    context = ssl.create_default_context(cafile=str(store))
    assert len(context.get_ca_certs()) >= 100


def test_workers_reuse_the_agents_store(clean_environment, packaged, monkeypatch):
    store = clean_environment / "store.pem"
    store.write_text("TEST", encoding="ascii")
    monkeypatch.setenv("SSL_CERT_FILE", str(store))
    monkeypatch.setenv("CRATOR_CA_STORE", str(store))
    monkeypatch.setattr(launcher, "_system_certificates", lambda: pytest.fail("workers must not rebuild the store"))
    assert launcher.configure_certificates() == store


def test_unreadable_macos_certificates_fall_back_to_the_bundled_list(clean_environment, packaged, monkeypatch):
    monkeypatch.setattr(launcher, "_system_certificates", lambda: b"")
    import certifi

    assert launcher.configure_certificates() == Path(certifi.where())
    assert os.environ["SSL_CERT_FILE"] == certifi.where()


def test_a_store_openssl_cannot_load_is_never_used(clean_environment, packaged, monkeypatch):
    monkeypatch.setattr(launcher, "_system_certificates",
                        lambda: b"-----BEGIN CERTIFICATE-----\nnot a certificate\n-----END CERTIFICATE-----\n")
    import certifi

    assert launcher.configure_certificates() == Path(certifi.where())


def test_configure_environment_creates_the_log_folder(clean_environment):
    launcher.configure_environment()
    assert (clean_environment / "Logs/CRATOR").is_dir()


def test_agent_entry_runs_the_mac_self_test_without_starting_the_agent(clean_environment, monkeypatch, tmp_path):
    import macos.self_test as mac_self_test

    monkeypatch.setattr(sys, "argv", ["CRATOR", "--mac-self-test", str(tmp_path / "report.json")])
    monkeypatch.setattr(mac_self_test, "run", lambda network=False, keychain=False: {"kind": "mac", "ok": True, "checks": []})
    monkeypatch.setattr("agent.run_server.main", lambda: pytest.fail("the agent must not start"))
    with pytest.raises(SystemExit) as exit_info:
        launcher.agent_main()
    assert exit_info.value.code == 0
    assert (tmp_path / "report.json").is_file()


def test_runner_entry_hands_over_to_main(clean_environment, monkeypatch):
    calls = []
    monkeypatch.setattr("main.main", lambda: calls.append("runner"))
    launcher.runner_main()
    assert calls == ["runner"]


def test_source_worker_flag_runs_main_with_the_remaining_arguments(clean_environment, monkeypatch):
    seen = []
    monkeypatch.setattr("main.main", lambda: seen.append(list(sys.argv[1:])))
    monkeypatch.setattr(sys, "argv", ["launcher.py", "--crator-worker", "-i", "in", "--outputDir", "out"])
    launcher.main()
    assert seen == [["-i", "in", "--outputDir", "out"]]
