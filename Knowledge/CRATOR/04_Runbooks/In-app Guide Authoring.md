---
type: runbook
status: current
platforms: [shared]
last_verified: 2026-12-22
tags: [crator, runbook/guide, documentation]
---

# In-app Guide authoring

How to change the user guide shown at `#/guide`: the chapter format, linking
from screens, the content check, and how the screenshots are made from
synthetic data. Design and rationale: [[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020]].
Rule: any change to a screen, button, option, label, shortcut or message
updates its chapter (and screenshot) in the same change
([[Knowledge/CRATOR/00_Governance/Documentation Contract|Documentation Contract]]).

## Where things live

| What | Where |
|---|---|
| Chapters | `web/src/guide/content/NN-<chapter-id>.md` (14: `using-the-guide`, `getting-started`, `process`, `results`, `evaluate`, `templates`, `drawer`, `designer`, `printing`, `tools`, `settings`, `shortcuts`, `troubleshooting`, `reference`) |
| Screenshots | `web/src/guide/shots/<chapter-id>-<name>.webp` (65; `.png`/`.jpg` also load, WebP wins) |
| Parser / renderer / search | `parse.ts`, `markdown.tsx`, `search.ts` |
| Allowed icons | `GUIDE_ICON_NAMES` in `content.ts` |
| Content check | `checks.ts` (dev console) or `node tools/guide/check_content.mjs` |
| Links from screens, F1 | `GuideLink.tsx` (`GuideLink`, `guideChapterFor`, `guideOpensInNewTab`) |
| Screenshot tooling | `tools/guide/` |

## Chapter format (contract)

Checked against `parse.ts` and `checks.ts` on 4 October 2026. "Check" means the
dev content check reports it with file and line.

**File and front matter**

```markdown
---
id: results                    # = the file name without its number (check)
title: Review results          # navigation and page title
icon: ListChecks               # one of GUIDE_ICON_NAMES (check)
summary: One sentence describing what this chapter covers.
keywords: [flagged, needs review, verify]   # extra search words; YAML "- item" lines also work
---
```

- File name `NN-<chapter-id>.md`; `NN` sets the order. A `#` after a space
  starts a comment, as in YAML. Missing `id`, `title` or `summary`, or an
  unreadable line, is reported.

**Body**

| Element | Write | Notes |
|---|---|---|
| Section | `## Title {#results-filters}` | Every `##` and `###` needs `{#id}`: a–z, 0–9, `-`, starting with `<chapter-id>-`; ids are global (check). A section is the unit of search results and deep links. |
| Sub-section | `### Title {#results-filter-multi}` | Anchored too. `####` is a plain heading. No `#` (the title comes from the front matter; check). |
| Search words | `<!-- keywords: paper type, AA, BB -->` right after a heading | Hidden; boosts that section (before the first `##`: the chapter). |
| Emphasis | `**Use defaults**` for exact UI labels, `*italic*`, `` `BB` `` for values, file and column names | |
| Links | `[text](guide:results-filters)`, `[text](app:templates)`, `[text](https://…)` | `app:` takes the hash route without `#/`; its first segment must be `process`, `results`, `evaluate`, `templates`, `tools`, `settings` or `guide`. Unknown ids, `#anchor` links and other targets are reported and shown as plain text (check). |
| Lists | `- item`, `1. item` | One nested level, indented two spaces. |
| Tables | GitHub pipe tables with a header row | Cells beyond the header are dropped (check). |
| Keys | `[[Ctrl+S]]`, `[[Shift+0]]`, `[[?]]`, `[[Esc]]` | Split on `+`; `[[Ctrl++]]` is the plus key. Write Ctrl; the Mac note lives in the shortcuts chapter. |
| Callouts | `> [!TIP]` then `> text` lines | `TIP`, `NOTE`, `WARNING`, `EXAMPLE`; anything else shows as a note (check). |
| Screenshot | `![What to look at](shot:results-filters)` on its own line | Caption required; id starts with the chapter id; an image inside a sentence shows as a small link (check). A missing file shows "Screenshot not added yet" (reported as not captured yet). Roughly 3–8 per chapter. |

Not allowed: raw HTML (shown as text; a line starting with a tag is
reported) and emoji (check). The parser also tolerates fenced code blocks,
horizontal rules, plain quotes, HTML entities such as `&rarr;`, tabs and CRLF;
it never throws, and anything it does not recognise stays plain text.

**Writing rules**

- Audience: teachers, exam coordinators and office staff. Plain words, short
  sentences, second person ("Click **Grade**"). Say what a control is for, when
  to use it and what happens, with a concrete example where it helps.
- Cover every button, option, toggle, menu item, filter, column, badge and
  shortcut of the screen with its exact label from the code; read the code for
  labels, defaults and limits, never guess.
- Per screen: what it is for → quick tour (screenshot) → each panel and control
  in order (tables for "control | what it does") → common tasks step by step →
  troubleshooting.
- One vocabulary: template, scan / sheet, batch, results folder, answer key,
  set, field, zone, marker (corner marker), frame, flag / needs review, verify.

## Linking from the app

- Put `<GuideLink id="<section-id>" title="<section title>" />` beside a page
  title or panel; pass `newTab` on screens that hold unsaved work.
- A new route needs `guideChapterFor` (F1 target) and, if it holds unsaved
  work, `guideOpensInNewTab` in `GuideLink.tsx`. An id that does not exist yet
  but starts with a chapter id opens that chapter.

## Check and ship

1. `node tools/guide/check_content.mjs` → "no problems" (exit 0). It bundles the
   real `parse.ts` and `checks.ts` with `web`'s esbuild (run `npm ci` in `web/`
   once); `--content <dir> --shots <dir>` checks a draft copy. The same messages
   appear in the browser console under `npm run dev`. Baseline 4 October 2026:
   14 chapters, 597 ids, 65 screenshots, no problems.
2. Then the UI gate in [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]]:
   `tsc`, `npm run build`, `web/dist` → `docs`.

## Screenshots

**Rules:** synthetic demo data only (never a real batch, the owner's folders or
the real `%APPDATA%\CRATOR`); the drawer chapter uses the repository's blurred
EBSR fixture. Window 1440×900 at device scale 1 for full windows, scale 2 for
crops (a panel, dialog or menu, cropped to the element with a few pixels of
padding); light theme unless the chapter needs dark; mouse parked, no toasts
or hover tooltips unless the shot is about them; images loaded first. Convert
to WebP at quality 82, method 6, at most 1440 px wide (shown at most 720 px,
2×), stepping the quality down to 70 when over budget (160 KB full window,
120 KB crop). Open and look at every image before committing: no spinners,
blank or half-loaded areas, cut-off menus, wrong states, machine paths or real
data.

**Tools** (`tools/guide/`, all folders and ports from `paths.py`):

| Script | Python | Does |
|---|---|---|
| `make_guide_demo.py [--out D] [--font F]` | conda `omr` | Synthetic demo into `<work>/demo-pristine`: two designer templates, 64 exam and 40 class-test scans (made-up names, seeded), both processed, the exam graded (4 sections, +4/−1). Needs handwriting-style fonts: Windows Segoe Print / Ink Free / Segoe Script by default, else `--font`. Replaces only a folder it made. |
| `make_copy.py` | any | Resets `<work>/demo` from the pristine copy, rewriting absolute paths. |
| `prep_data.py` | conda `omr` | Adds the clean "Class Test - Section A" batch, daytime dates and the results-list order (agent stopped). |
| `dev_agent.py [--log-opens]` | conda `omr` | The real agent on `CRATOR_GUIDE_AGENT_PORT` (5780) with `CRATOR_USER_DATA=<work>/demo/userdata`, the Vite origin allowed and the updater off; `--log-opens` logs Explorer/Finder opens to `<work>/opened.log`. |
| `agent_client.py corrections` | any | Three reviewer corrections on the exam batch (Results shots). |
| `agent_client.py batch-demo [remove]` | any | Names two batches (*Class 10 final, day 1*, *Section B, Monday's test*) and gives Section B a Google batch at Google, 18 of 40 sheets read (a synthetic `state.json`: never checked, nothing goes to Google) for `results-list` and `process-tour`; `remove` takes the batch away. |
| `prep_eval.py key \| sectionb \| exam \| sectiona [Qn]` | any | Evaluate states through the agent API (saved Section B key and marking; exam regraded with CBSE grades; Section A graded with one question miskeyed). |
| `make_sets_copy.py make \| remove`, `ungrade.py` | any | Paper-type (AA–DD) copy for `evaluate-sets`; class tests back to "not graded". |
| `cap_<screen>.py [shot-id …]` | Playwright | One script per area (`process` incl. getting started, `results`, `templates`, `tools_settings`, `drawer`, `designer`, `printing`, `eval`, `guide`); with no ids it captures all of that script's shots into `<work>/raw/<id>.png`. Comments in each script name the state a group of shots needs. |
| `convert.py [id …]` | conda `omr` (Pillow WebP) | `<work>/raw/*.png` → `web/src/guide/shots/*.webp` with the size rules above. |
| `check_content.mjs` | Node | The content check above. |

Capture helpers (`common.py`) stub the updater, preload preferences, rewrite
the temporary demo paths to
the paths a teacher would see (`D:\Scans`, `C:\Users\Teacher\…`) and warn when
a machine path is still visible; scripts that would open a native folder dialog
answer `/api/pick/folder` themselves. The screenshots are Windows-styled by
design.

**Procedure** (PowerShell; `$omr` = the conda `omr` Python, `$pw` = a Python
with Playwright; the round-3 captures used Playwright 1.63 for Python with
Chromium, installed once with `python -m venv <dir>`, `pip install playwright`,
`python -m playwright install chromium`):

```powershell
$env:CRATOR_GUIDE_WORK = "$env:TEMP\crator-guide"     # optional; also CRATOR_GUIDE_AGENT_PORT / CRATOR_GUIDE_VITE_PORT
& $omr tools\guide\make_guide_demo.py                 # 12 s measured on the i7-14700K
& $omr tools\guide\make_copy.py
& $omr tools\guide\prep_data.py
Start-Process $omr 'tools\guide\dev_agent.py --log-opens'
# in a second terminal (same CRATOR_GUIDE_* values): cd web; npx vite --port 5300 --strictPort --host 127.0.0.1
& $omr tools\guide\agent_client.py corrections
& $omr tools\guide\agent_client.py batch-demo            # results-list, process-tour; batch-demo remove after
& $pw tools\guide\cap_process.py                      # then cap_results, cap_templates, cap_tools_settings,
                                                      # cap_drawer, cap_designer, cap_printing, cap_eval
& $omr tools\guide\convert.py                         # or: convert.py <id> <id> for re-shot ids only
& $pw tools\guide\cap_guide.py                        # last: it photographs the Guide with the new shots
& $omr tools\guide\convert.py using-the-guide-overview using-the-guide-search using-the-guide-print
node tools\guide\check_content.mjs
```

Shot-specific notes: `process-reading` is `cap_process.py process-reading` (the shared
How marks are read section opened). `drawer-light-marks` is `cap_drawer.py drawer-light-marks`
(How marks are read opened, Light marks on Sensitive, Second mark on Always flag, scale 2, element crop).
`drawer-workspace` sets the layers pane to 150 px (`crator-drawer-layers-height`)
to show the collapsed reading summary and Unclear-mark sensitivity.
Set `CRATOR_GUIDE_DRAWER_FIXTURE` to a generated Guide demo scan for synthetic-only drawer captures;
otherwise the capture uses the repository's blurred fixture. `check_reading.py` checks the shared
section in headless Edge with generated demo sheets and storage blocked. Run `prep_data.py` (agent stopped), then with the
agent running `agent_client.py corrections`, before any capture, including
`cap_process.py`, so the Results badge reads 11 in every shot (the Results
chapter uses this number). `process-finished` shows a run that has just
finished and keeps its own counts.

**In a worktree whose `web/node_modules` is a junction, Vite refuses the app's fonts** (403, "outside of Vite serving allow
list") and every shot silently comes out in Segoe UI (found 22 December 2026). Start Vite with a scratch config that spreads
`web/vite.config.ts` and adds the worktree and the junction's target to `server.fs.allow` (`--config <file>`), and look for
403s in the capture's page errors before converting.

To undo state changes, stop the agent and run `make_copy.py` and `prep_data.py`
again. Stop the agent and Vite when done (find them with `Get-NetTCPConnection -LocalPort
<port>`). Re-shoot only the screens that changed and convert only those ids.

Reproducibility (checked 4 October 2026): the generator reproduces the demo
used for the committed shots (exam 64 sheets: 54 ok, 9 review, 1 error; class
test 40: 39 ok, 1 review; class-test scans byte-identical). The exam scans
differ in pixels only because round 3 stopped printing the designer's empty
LOGO placeholder; a fresh capture is consistent with the current app.
