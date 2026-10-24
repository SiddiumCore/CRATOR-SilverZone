---
type: guide
status: current
platforms: [shared]
last_verified: 2026-10-23
tags: [crator, guide/obsidian, guide/llm]
---

# Obsidian and LLM guide

## Open and navigate

1. In Obsidian choose **Open folder as vault** and select the repository root.
2. Bookmark [[Knowledge/CRATOR/CRATOR|CRATOR knowledge home]].
3. Use the Quick Switcher to find a note, Backlinks to see dependencies, and Properties to filter by platform/status.
4. Open Graph view and filter with `path:"Knowledge/CRATOR"`.
5. Use a note’s Local Graph at depth one or two to follow architecture → decision → challenge → runbook relationships.

Useful core features are Graph, Backlinks, Search, Properties, Templates, and Bookmarks. No community plugin is required. Exclude generated/heavy paths from indexing where practical: `.git`, `node_modules`, `build`, `dist`, `__pycache__`, `.pytest_cache`, outputs, `agent_work`, Java `target`, bundled runtimes, and packaged `.app` contents.

## Linking convention

- Use an Obsidian wikilink such as `[[Knowledge/CRATOR/CRATOR|CRATOR]]`; use a path-qualified target when names could collide.
- Use ordinary relative Markdown links for source files when a clickable file reference is useful.
- Link related facts; do not link every note directly to the home page solely to enlarge the graph.
- Keep stable subject names. Put dates in Properties or release records rather than permanent note filenames.

## Give this project to another LLM

Use this instruction:

> Read `Current_Progress.md`, then `Knowledge/CRATOR/CRATOR.md`, `Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done.md`, and `Knowledge/CRATOR/01_Current/Platform Parity Matrix.md`. If the task touches shared or Mac behavior, also read `mac_updates.md` and `macos/Mac_Progress.md`. Follow the linked architecture, ADR, challenge, and runbook notes relevant to the task. Treat source and tests as authoritative, report documentation conflicts, never print secrets, and update the canonical note instead of appending a duplicate handoff.

Since 23 October 2026 the Owner Rules note also holds the standing rules that used to live only in Claude Code
memory (speed budget, no popups, ask before heavy jobs, the Codex workflow, commit trailer, CRLF files). Atlas
copied them there unasked; they were reviewed and corrected with the owner's approval on 2026-10-24. Also read
`Knowledge/CRATOR/01_Current/Open Questions.md`. Setting up a
new PC: [[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]].

The other LLM does not need Obsidian. This vault is portable Markdown stored with the project.

## Do progress files remain necessary?

Yes, but their role becomes smaller. [[Current_Progress]] is the fast current-state bootstrap that prevents an agent from needing the whole vault before acting. Obsidian contains lasting knowledge; [[mac_updates]] carries temporary parity deltas; [[macos/Mac_Progress|Mac Progress]] carries Mac evidence; the full-history file remains archival.
