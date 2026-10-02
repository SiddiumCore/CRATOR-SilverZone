---
type: architecture
status: current
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, architecture/gemini]
---

# Gemini contact pipeline

```text
discover sheet
  -> marker-align/crop lower contact band
  -> request structured four-field response
  -> validate and checkpoint per sheet
  -> retry failed/missing/corrupt/ambiguous legacy records
  -> merge by normalized, symlink-aware source path
  -> leave failed contacts blank
  -> finalize CSV and Access
```

The four fields are `Parent_Name`, `Mobile_No`, `Email`, and `Whatsapp_Username`. Only the contact band is sent, reducing image use. The configured model is recorded in runtime configuration, not hard-coded into documentation as a secret-bearing object.

Combined mode is governed by [[Knowledge/CRATOR/03_Architecture/Process and Concurrency Model|Process and Concurrency Model]]. Standalone mode reuses durable successful checkpoints and retries only work that is not trustworthy. Cancellation is honored during request work, merge, and Access finalization.

Credentials follow [[Knowledge/CRATOR/07_Reference/Configuration and Secrets|Configuration and Secrets]]. A failed sheet is data-quality status, not a reason to discard successful OMR rows.

