---
type: reference
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, reference/tests]
---

# Test samples and expected results

Baseline inputs are `inputs/Input_1.jpeg` and `inputs/Input_2.jpeg` with the current production template/marker.

Expected OMR-only result:

- two rows in deterministic input order;
- 65 ordered columns;
- `Template Used=Main` for both;
- all `F001`–`F050` answer fields populated on each current sample;
- four blank Gemini contact fields when extraction is disabled;
- non-empty Access file matching CSV fields/values;
- equivalent values at one and multiple OMR workers.

Additional release tests cover marker alignment, bounded light marks, lazy Matplotlib and level-6 plot size, Finder metadata, checkpoint resume, symlink/Unicode path matching, atomic JPG/Access output, duplicate-start rejection, finalizer cancellation, updater behavior, UI/assets, shutdown, and released port.

Do not make paid Gemini calls unless the requested validation requires them. When used, never record the key or private prompt payload in this vault.

