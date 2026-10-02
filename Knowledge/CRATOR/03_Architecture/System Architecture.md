---
type: architecture
status: current
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, architecture/system]
---

# System architecture

```text
Browser / GitHub Pages UI
          |
          | HTTP on loopback
          v
FastAPI agent — 127.0.0.1:5757
  |       |        |          |
  |       |        |          +-- updater/platform services
  |       |        +------------- JPG/file tools
  |       +---------------------- Gemini worker
  +------------------------------ OMR worker
                   |
                   v
          CSV + Access + progress
```

The React UI and FastAPI contract are shared. The agent validates paths, reserves jobs atomically, launches workers, tracks independent progress, finalizes outputs, serves UI assets, and shuts down descendants.

Windows packages a launcher and a separate runner. macOS packages one `.app`; frozen workers re-enter its signed executable with `--crator-worker`. Platform adapters own native pickers, writable resources, credentials, Access export, process control, and updater behavior.

Shared code should contain behavior; platform guards should be narrow. See [[Knowledge/CRATOR/03_Architecture/Platform Integration|Platform Integration]] and [[Knowledge/CRATOR/07_Reference/Source Map|Source Map]].

