# CRATOR macOS packaging

This directory builds a self-contained `CRATOR.app` without changing the
Windows executables, specs, scripts, or `dist/` directory. macOS output is
written only to `macos/dist/`.

## Source launch

Run the setup once, then launch from Finder or Terminal:

```bash
./macos/setup.sh
./macos/run_source.command
```

The setup creates/updates the Conda environment named `omr`. The source launcher
uses that environment, opens the browser UI on `http://127.0.0.1:5757`, and
keeps logs and working data in the user's Library directories. Setup also
compiles the Java helper, so source-mode Access export is available through the
Homebrew JDK configured by the launcher.

## Build the application

```bash
./macos/build_app.sh
```

The script builds the shaded Jackcess helper, creates a small jlink Java
runtime (including its `legal/` notice tree), generates the `.icns`, packages
the Python agent and OMR worker into one executable, bundles zbar and its linked
libraries, a CA certificate store, signs the result, and creates a ZIP. Its
outputs are:

- `macos/dist/CRATOR.app`
- `macos/dist/CRATOR-macOS-<version>-<architecture>.zip`
- `macos/dist/CRATOR-macOS-<architecture>.zip`

The versioned ZIP is the local archive. Upload the stable-name Apple-silicon
copy as `CRATOR-macOS-arm64.zip` on every stable GitHub Release; the website and
assisted updater use its permanent `releases/latest/download/...` URL. Each
latest stable release must contain both `CRATOR.zip` and
`CRATOR-macOS-arm64.zip` before it is published.

The bundle contains only `macos/resources/gemini_config.json`, whose API key is
empty. It intentionally never copies the repository's development
`gemini_config.json`. Users can save their real key into macOS Keychain from
the CRATOR UI.

Build on the CPU architecture being distributed (`arm64` on Apple silicon or
`x86_64` on Intel); Conda, Python, and all compiled wheels must have the same
architecture. A universal application requires two native builds and a later
universal-binary merge, so this script does not pretend an architecture switch
can make an incompatible Python environment universal. The current arm64
Homebrew zbar dependency tree includes two binaries with a macOS 26.0
deployment target, so this build declares 26.0 as its minimum. The verifier
checks every Mach-O target against that declaration.

## Signing for distribution

Without extra settings, the script applies an ad-hoc signature suitable for
local testing. For distribution, provide an installed Developer ID Application
identity:

```bash
CRATOR_CODESIGN_IDENTITY="Developer ID Application: Example (TEAMID)" \
  ./macos/build_app.sh
```

For a Developer-ID build, the script signs the trimmed Java runtime with the
minimal JIT entitlements in `java_runtime.entitlements.plist`, signs the outer
bundle last, and runs the real bundle checks. Notarization and stapling are
release-credential operations and are deliberately left to the release owner.
After notarization, repeat the real Access round-trip and verify the delivered
application with `codesign --verify --deep --strict` and
`spctl --assess --type execute`.

For public distribution, notarize and staple `CRATOR.app` before creating the
two final ZIP files. A notarization ticket cannot be stapled to a ZIP itself;
recreate both archives from the stapled app and then rerun the verification and
clean-download smoke tests.

## Build overrides

The scripts accept these environment overrides when needed:

- `CRATOR_CONDA`, `CRATOR_CONDA_ENV` (defaults to `omr`), or `CRATOR_PYTHON`
- `CRATOR_JAVA_HOME`
- `CRATOR_TARGET_ARCH`
- `CRATOR_CODESIGN_IDENTITY`, optional `CRATOR_ENTITLEMENTS`, and optional
  `CRATOR_JAVA_ENTITLEMENTS`
- `CRATOR_MINIMUM_MACOS` (may only be lowered when every bundled native
  dependency was rebuilt for and verifies against that target)
- `CRATOR_ICON_SOURCE`

The PyInstaller spec additionally accepts explicit paths through
`CRATOR_ACCESS_EXPORT_JAR`, `CRATOR_JAVA_RUNTIME_DIR`,
`CRATOR_ZBAR_LIBRARY`, and `CRATOR_APP_ICON`.

To re-run structural, dependency, signature, Java, and worker-startup checks on
an existing build:

```bash
./macos/verify_bundle.sh ./macos/dist/CRATOR.app
```
