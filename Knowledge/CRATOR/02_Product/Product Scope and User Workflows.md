---
type: product
status: current
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, product/workflow]
---

# Product scope and user workflows

CRATOR is a local OMR application with a browser UI and local agent. The user may select OMR, Gemini contact extraction, JPG compression, and file-name matching without installing Python.

## Primary flows

1. **OMR only** — select sheets and output; write CSV and Access results.
2. **OMR plus Gemini** — OMR and contact extraction run separately; a finalizer merges results after both terminate.
3. **Standalone contact extraction** — enrich earlier OMR results using checkpoint/resume.
4. **JPG compression** — compress/convert supported images with deterministic collision handling and atomic output publication.
5. **File matching** — compare file names while excluding known system metadata rather than legitimate hidden content.
6. **Template maintenance** — use the current `Main` template; on Mac, Advanced settings can open the active writable templates folder.

## UI promises

- Gemini extraction starts selected by default; turning it off leaves its four output columns blank.
- Tool cards and output buttons appear only for selected tools.
- OMR, Gemini, and JPG progress remain independently understandable when speeds differ.
- Step highlighting is guidance, not a workflow lock.
- Advanced settings contains thread/concurrency controls and the Mac-only template-folder action.
- The download surface shows explicit Windows and Apple Silicon macOS downloads.

See [[Knowledge/CRATOR/02_Product/Output Data Contract|Output Data Contract]] and [[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]].

