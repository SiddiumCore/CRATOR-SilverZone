---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-09-17
tags: [crator, decision/adr]
---

# ADR-001 — Local browser UI and loopback agent

## Context

CRATOR needs a modern UI while processing local folders and packaged native dependencies.

## Decision

Use a React browser UI backed by a FastAPI agent bound to `127.0.0.1:5757`. Serve the same UI locally and from GitHub Pages, with explicit allowed-origin protections.

## Consequences

Native path/picker actions stay in the agent; Pages remains static. Shutdown, port ownership, duplicate starts, and origin validation are product concerns. Tkinter dialogs must not return.

