---
type: reference
status: current
platforms: [windows, macos]
last_verified: 2026-10-23
tags: [crator, reference/workspace]
---

# Workspace and local files

## In-house edition folder (27 October 2026)

This copy is `D:\AI_Models\OMR_SILVERZONE\OMR_launch`, a separate project ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]): remote `origin` =
private `https://github.com/SiddiumCore/CRATOR-SilverZone` (branch `launch`), no remote to `SiddiumCore/OMR`. The
team's policy workbook `OMR_Junior_Senior_Decision_Workbook_Final.xlsx` is committed at the repository root. The
owner backs the folder up to his Drive. The section below describes the product folder this copy came from.

## The project folder (product)

- One folder on each computer: Windows `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch`, Mac
  `~/Documents/OMR_CRATOR_GENERIC_MODE/OMR_launch`. It is a complete git repository whose remote is the private
  `https://github.com/SiddiumCore/OMR` (default branch `launch`). Working rule (pull first, push when done, a branch
  instead of a new folder): [[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]].
- On Windows the folder was a git worktree of `OMR` until 16 October 2026. Its `.git` is now a full copy of
  `OMR\.git`; `.git/worktree-pointer.backup` keeps the old pointer text (no longer used).
- Branches: `launch` is the only line of work. `launch-p0`, `launch-upd`, `launch-web`, `own-engine`, `ringfix` and
  `site` (the website) are merged into `launch` and kept as history. `master` is the 1.2.0 line; its one commit not
  in `launch` (`e8c531b`, Claude settings) has the same change on `launch` (`147af15`). On GitHub only, `main` holds
  the old `docs/` folder (Pages off) and the v1.x releases: leave them.

## Local-only files

Git ignores these, so GitHub does not carry them between the computers: each computer has its own, and they need
the owner's own backup. On Windows (16 October 2026, copied from the retired `OMR` and `OMR_site`):

| Path | What it is |
| --- | --- |
| `gemini_config.json` | The Windows AI key file. Never commit it and never copy it to the Mac. |
| `outputs/` | Results of app runs from 4 to 6 October 2026. |
| `.obsidian/` | Obsidian settings for opening the repository folder as a vault. |
| `Motion_as_kit/` | The owner's motion-graphics reference kit (ignored since 16 October 2026, so it is never committed by accident and the readability check skips it). Its `app/node_modules` was not copied (`bun install` restores it from `bun.lock`). |
| `To_get_Idea.mp4` | The owner's reference video. |
| `website/.review/` | Website review screenshots and evidence (owner, staging, product, rounds 2 and 4). |
| `website/.test-runtime/` | Website test runtime: visual-demo results and logs, round-4 scripts and test films. Tests regenerate parts of it. |
| `dist/` | Release copies and evidence (2.0.0 installer, ZIP, package and evidence folder). |

Rebuildable, safe to lose: every `node_modules/`, `__pycache__/`, `.pytest_cache/`, `website/dist/`, `agent_work/`
(per-run scratch folders) and `agent/CRATOR.log*`. The Mac build folders (`macos/dist/`, `macos/build/`, the Access
helper's build output) belong to the Mac.

## Sibling folders (not part of the repository)

In `D:\AI_Models\OMR_CRATOR_GENERIC_MODE`, next to `OMR_launch`:

- `CRATOR_Film`: the narrated CRATOR film (motion as code: three.js, bun). `out/` holds the owner's preferred
  American-voice film (v1 and v2 masters, the v2 web copy and poster); the project files are the Indian-voice
  version. Read its Obsidian vault `Film Brain/` (start at `00 Home.md`) before making a new film. The website's
  hero film and poster are copies inside `website/` (claim W22 in `website/LEGAL_CLAIMS.md`).
- `CRATOR_Tutorial`: the finished tutorial video in `out/` (4:04), recorded from v1.2.0 (`a801d14`), so it shows the
  app before 2.0. The raw recordings were deleted on 15 October 2026, so a new tutorial needs a fresh recording. Its
  README's rebuild step 1 (a detached worktree of the retired `OMR` folder) no longer applies under the one-folder
  rule.
- Outside the project folder: the owner's secrets in `C:\Users\Siddh\Documents\CRATOR-secrets\` (names only:
  [[Knowledge/CRATOR/07_Reference/Configuration and Secrets|Configuration and Secrets]]) and his real batches in
  `C:\Users\Siddh\Downloads\Test\` (read-only). Conda environments and tools:
  [[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]].
- `OMR` and `OMR_site` are retired. On 16 October 2026 they held nothing that is not in `OMR_launch` or on GitHub,
  except rebuildable files and old Mac 1.1.1 build outputs that the Mac can rebuild (the v1.1.2 Mac ZIP is on the
  private repository's GitHub releases).
