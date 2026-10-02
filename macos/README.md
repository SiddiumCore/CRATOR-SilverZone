# CRATOR for macOS

The macOS-specific integration, packaging, and verification layer lives in this
directory. It builds the same canonical shared `agent/`, `src/`, templates, and
React UI used by Windows, while the existing Windows build files and
`dist/CRATOR.zip` remain unchanged.

## Run the finished application

Open `macos/dist/CRATOR.app` in Finder. The application starts the local agent
on `http://127.0.0.1:5757` and opens the CRATOR UI in the default browser.
The ZIP beside it contains the same application.

The locally built artifact is ad-hoc signed. On another Mac, Finder may require
**Control-click → Open** for the first launch. A public download should instead
be signed with an Apple Developer ID, notarized, and stapled by the release
owner.

This checked artifact is native Apple Silicon (`arm64`) and, because two current
Homebrew native libraries target macOS 26, declares macOS 26.0 or newer. An
Intel or older-macOS release must be rebuilt and tested on that target; changing
an architecture/minimum-version variable alone does not convert compiled
dependencies.

## Run from source

The setup script creates and populates the requested Conda environment named
`omr`, builds the Java Access helper, and checks the native dependencies:

```bash
./macos/setup.sh
conda activate omr
./macos/run_source.command
```

`run_source.command` also opens the browser UI. Conda is used for Python and all
Python packages; Homebrew supplies the Mac build/runtime toolchain (`zbar`,
OpenJDK 17, and Maven).

## First-run data and credentials

- Active editable templates: `~/Library/Application Support/CRATOR/resources/templates/`
- Other app state: `~/Library/Application Support/CRATOR/`
- Reusable diagnostic font cache: `~/Library/Caches/org.crator.omr/matplotlib/`
- Logs: `~/Library/Logs/CRATOR/`
- Default result folders: `~/Downloads/CRATOR-Outputs` and
  `~/Downloads/CRATOR-Compressed-JPG`
- Gemini key: macOS login Keychain through native Security.framework APIs,
  service `CRATOR/GeminiAPIKey`

The Mac bundle intentionally contains an empty Gemini configuration. To use
contact extraction, open **Advanced settings**, enter the key, and choose
**Save key**. Fresh Mac installs start with Gemini unselected until a key is
configured. Keys supplied through `GEMINI_API_KEY`/`GOOGLE_API_KEY` are managed
outside the UI and have highest priority.

The template directory is hidden by Finder's normal Library presentation. Use
**Advanced settings → Open Templates Folder** to reveal the active writable
copy. Do not edit the seed copy inside `CRATOR.app`; application replacement
may overwrite it and changing a signed bundle invalidates its signature.

Normal OMR processing and template preview do not initialize Matplotlib.
Level-6 developer diagnostic plots load it only when requested, then reuse the
per-user cache above. Creating this cache does not require a permission prompt.

## Included runtime features

- Main-template OMR with bounded multiprocessing
- Combined, equal-priority OMR and Gemini worker processes
- Standalone Gemini contact extraction with checkpoint/resume
- CSV plus real `.accdb` output through bundled Java/Jackcess
- JPG/TIF compression
- File-name match/inspection
- Template JSON editing, validation, image preview, and Finder folder access
- Read-only layout-calibration mode
- Native Finder folder picker and output opening
- Mac metadata filtering (`.DS_Store`, AppleDouble, `__MACOSX`)
- Whole-process-group cancellation and shutdown cleanup

No Microsoft Access, system Java, system zbar, or Python installation is needed
to run the finished `.app`.

The Mac build has an assisted updater. It checks the same latest stable GitHub
Release as Windows, requires the exact asset `CRATOR-macOS-arm64.zip`, downloads
and SHA-256-verifies it into `~/Downloads`, and opens the ZIP. Quit CRATOR,
extract it, then replace `CRATOR.app` in Applications. The running app bundle is
never modified in place, and user templates and Keychain credentials remain
outside it.

This is intentionally not yet unattended self-replacement. A smooth automatic
Mac updater should be introduced only after Developer ID signing and
notarization are part of every release; Sparkle 2 is the recommended next step.
Setting `CRATOR_DISABLE_UPDATER=1` still disables update checks for diagnostics.

## Build and verify

```bash
./macos/build_app.sh
./macos/verify_bundle.sh ./macos/dist/CRATOR.app
```

See `PACKAGING.md` for signing options and `Mac_Progress.md` for the detailed
port and validation record. Windows-side changes awaiting real-Mac validation
are listed in the repository-root `mac_updates.md`.
