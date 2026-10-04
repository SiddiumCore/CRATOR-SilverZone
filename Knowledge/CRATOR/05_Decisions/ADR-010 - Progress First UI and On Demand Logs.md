---
type: decision
status: accepted
platforms: [shared, windows, macos]
last_verified: 2026-09-17
tags: [crator, decision/ui, decision/logging]
---

# ADR-010 — Progress-first UI and on-demand logs

## Decision

Progress cards, output state, warnings, and structured errors are CRATOR's live
operational interface. The current browser must not continuously stream, replay,
or buffer raw process logs while the diagnostic drawer is closed.

When requested, the agent returns one bounded snapshot of at most 20 useful
lines shared fairly across OMR, Gemini, and JPG sources. Lines are source-labeled.
The user explicitly refreshes the snapshot when newer information is needed.
Starting/restoring another session clears the prior snapshot.

Worker diagnostic files remain on disk and continue receiving output. The UI
does not clear or truncate them. The legacy SSE endpoint remains for version
compatibility. If the Pages UI detects an old agent without the new tail route,
it opens that stream only after the user asks, retains at most 20 lines, and
closes it promptly after the initial replay becomes idle.

## Rationale

The previous drawer was visually collapsed but still opened an SSE connection,
replayed logs from byte zero, retained 500 lines in React state, and rerendered
the page for each line. That work provided no normal user value after independent
progress bars became authoritative.

An explicit bounded snapshot preserves troubleshooting evidence while removing
hidden browser/network/render churn. It improves UI and agent responsiveness on
verbose runs; it is not expected to materially increase OMR or Gemini throughput
because their separate workers and progress-log writing remain necessary.

## Consequences

- A running snapshot does not live-follow. Use **Refresh recent logs**.
- Main failures/warnings must remain visible without opening diagnostics.
- The agent reads only a bounded file tail and clamps caller limits.
- JPG in-memory diagnostic history is bounded and normal progress polling omits
  message history while retaining one error summary.
- Windows and macOS share this behavior. It passed both platform candidate
  gates for `v1.1.2`; this behavior has no pending item in [[mac_updates]]
  (the queue now holds unrelated generic-platform work).
