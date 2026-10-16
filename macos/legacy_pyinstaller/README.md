# Retired: the PyInstaller-era Mac build (CRATOR 1.1.x)

These files built and verified the 1.1.x `CRATOR.app` with PyInstaller. They were retired on
15 October 2026, when OMR CRATOR 2.0.0 moved to the compiled (Nuitka) release build in
`macos/release/` (same protection as Windows: compiled code, signed tamper check, encrypted models).

Nothing in the repository runs them any more. They are kept only so nothing is deleted without the
owner's decision; delete this folder once you are happy with the 2.0.0 Mac release.

| File | Replaced by |
| --- | --- |
| `CRATOR-macOS.spec`, `build_app.sh`, `runtime_hook.py`, `create_icon.sh` | `macos/release/build_release_mac.py` (`build.sh`) |
| `verify_bundle.sh`, `smoke_candidate.py` | `macos/release/gates/` (`run_gates.sh`) |
| `setup.sh`, `environment.yml`, `requirements-macos.txt` | `macos/release/make_build_env.sh`, `requirements-mac-*.txt` |
| `java_runtime.entitlements.plist` | `macos/release/entitlements-java.plist` |
| `access_export/fetch_runtime.sh` (Temurin JRE) | the builder's pinned Temurin JDK + jlink step |
| `resources/gemini_config.json` (blank seed) | none: like Windows 2.0, no Gemini file ships; the Mac key lives in the Keychain |
