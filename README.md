# CRATOR — OMR studio

CRATOR reads scanned bubble answer sheets fast and accurately, grades them and explains the results. It runs
entirely on the user's computer: a local Python agent does the work and a browser UI drives it (Windows `.exe`,
and a macOS app built from `macos/`).

## What it does

- **Templates:** draw on a scan of an existing sheet (auto-detects bubble grids, roll numbers, barcodes/QR,
  boxed characters) or design a new printable sheet and print it with serial numbers and per-student barcodes.
- **Processing:** thousands of sheets a minute (about 5,300/min on a 20-core desktop), roll numbers, answers,
  barcodes/QR, boxed characters (ICR) and handwriting (Gemini or an offline reader), with every uncertain value
  flagged and explained.
- **Results:** a review grid with the reason each sheet needs a look, one-click corrections, bulk verify,
  audited edits, CSV/Excel (Access optional) exports.
- **Evaluate:** answer keys per paper set, negative/partial marking, sections, grades and ranks, an analysis
  report (hard questions, possible miskeys) and a report card for every student.
- **Guide:** an in-app user guide (F1) covering every screen, button and option.

## Run from source (Windows)

```powershell
conda run -n omr python -m agent.run_server      # the local agent on http://127.0.0.1:5757 (serves web/dist)
cd web; npm run dev                               # optional: the UI with hot reload
```
Python dependencies: `requirements.txt` (`requirements.dev.txt` for tests and builds); UI: `web/package.json`.

## Test and build

```powershell
conda run -n omr python -m pytest -q tests        # the generic-platform gate
cd web; npx tsc --noEmit -p .; npm run build      # type check and production UI build
.\agent\build_with_ui.bat                         # canonical Windows release build -> dist\CRATOR.zip
```
Release procedure and smoke tests: `Current_Progress.md` ("Required release practice") and
`Knowledge/CRATOR/04_Runbooks/Test and Release Gates.md`.

## Documentation

- `Current_Progress.md` — the current handoff: design, behaviour, release state and rules.
- `Knowledge/CRATOR/` — the Obsidian knowledge base (architecture, decisions, runbooks, challenges).
- `mac_updates.md` — changes still to be replicated and verified on macOS.
- The in-app guide (`web/src/guide/content/*.md`).

## Licence notices

CRATOR includes open-source components; their licences and notices are listed in `THIRD_PARTY_NOTICES.md`.
