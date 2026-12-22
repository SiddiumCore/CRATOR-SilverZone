---
type: governance
status: current
platforms: [shared, windows, macos]
last_verified: 2026-12-22
tags: [crator, governance/rules]
---

# Owner rules and definition of done

## In-house (SilverZone) edition: rules that override the product rules below (owner, 27 October 2026)

- This folder, `D:\AI_Models\OMR_SILVERZONE\OMR_launch`, is its own project: "This is a seperate project and only this
  copy of this will remain for this project." Its git remote `origin` is the private
  `https://github.com/SiddiumCore/CRATOR-SilverZone` (branch `launch`). **Never push to, pull from or re-add
  `SiddiumCore/OMR`, and never publish to `SiddiumCore/CRATOR-releases` or the website** from here; the rules below
  about the product repository, the Mac app, the website, the shop and the Mac parity queue do not apply to this
  edition. The owner also backs the folder up to his Drive himself.
- Only the knowledge vault of this folder is updated for this edition ("only update the knowledge vault in this one").
- A build of this edition contains no licence key and works on any PC without activation ([[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]); it contains no
  Gemini key either (ADR-026 still applies).
- Every bubble answer is decided by the team's workbook `OMR_Junior_Senior_Decision_Workbook_Final.xlsx` (sheet
  "Decision Review", Final Decision; Junior and Senior alike; the correct option ignored) ([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]])
  and the owner's later decisions, which win over the workbook. The latest are those of 22 December 2026: "don't take
  the crossed option only take the filled circle", "if two bubbles are filled fully then select both", "give the
  prefrence to the dark" ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]). Only error
  sheets (unreadable, markers not found, alignment unsure) go to people, with `Error` 1 and blank answers.
- The PC may be busy with the owner's other work: ask before running the real batches or benchmarks (owner,
  27 October 2026: "first lets make it perfect and then we will test or improve on benchmarks").

## Non-negotiable working rules

- **One project folder, synced through GitHub (owner, 16 October 2026).** The whole project lives in one
  folder, `OMR_launch` (Windows `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch`, Mac
  `~/Documents/OMR_CRATOR_GENERIC_MODE/OMR_launch`), a complete git repository whose remote is the private
  `https://github.com/SiddiumCore/OMR` (default branch `launch`; its old `main` and v1.x releases are left
  alone). Pull before starting work and push when done, on both computers. The old `OMR` and `OMR_site`
  folders are retired. Builds are not committed: they go to GitHub release files or stay in `dist/`.
- **Never create a new folder (worktree, copy or clone) for a piece of work.** Use a git branch in the same
  folder and merge it back; GitHub now carries everything between the computers.
- Things the owner keeps local only (never committed): `Motion_as_kit/` (Mac), `gemini_config.json`,
  `outputs/`, `.obsidian/` and other ignored files.
- Implement and test requested source work, but do not build a release EXE, app, or ZIP unless explicitly requested.
- Run bounded [[Knowledge/CRATOR/04_Runbooks/Safe Cleanup|safe cleanup]] before every requested build. Preserve the previous known-good release until the replacement passes.
- Do not delete uncertain files. Present a review list to the owner instead.
- Every release handoff must include exact GitHub tag, asset names, upload steps, Pages steps when relevant, and platform-specific first-run/update notes.
- Every UI source change requires `npm run build` and complete `web/dist` → `docs` synchronization. Hashed assets move as a set.
- Any change to a screen, button, option, label, shortcut or message updates its in-app Guide chapter (and its screenshot, captured with synthetic demo data only) in the same change ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Real student data never appears in documentation, Guide screenshots or demo data; screenshots use the synthetic `tools/guide` demo (the drawer chapter uses the blurred EBSR test fixture).
- Do not reveal, print, log, hash-with-value, or copy a Gemini secret into documentation.
- No Windows package contains a Gemini key (owner, 17 October 2026, keeping 2.0 as built): the release build, the
  installer builder and the updater refuse a `gemini_config.json` ([[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026]]).
  Customers add their own key; an installed copy reads `%APPDATA%\CRATOR\settings\gemini_config.json`, which
  updates never touch. (Until 1.x every Windows ZIP carried the owner's key.)
- A Mac bundle has a blank seed and uses environment/Keychain credentials. Never copy the Windows/source key into the Mac artifact.
- OMR and Gemini remain independent, equal-priority processes. Do not lower Gemini CPU priority.
- Per-sheet Gemini failure leaves four blank contact fields but does not prevent final CSV/Access creation for successful OMR work.
- Preserve single-template `Main` behavior, marker calibration, CSV/Access schema, text identifiers, and current two-sheet baseline.
  - Note (2026-10-23, Atlas): since
    [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011]] the former `Main`
    template is the built-in `olympiad-50`; its expected values are in
    [[Knowledge/CRATOR/07_Reference/Test Samples and Expected Results|Test Samples and Expected Results]].
- Every shared Windows change is reviewed for Mac parity. Work that cannot be tested on Windows is documented in [[mac_updates]] with exact Mac tests.
- Do not restore continuous or unbounded browser log streaming. Keep progress
  and structured errors visible, preserve diagnostic files, and expose only the
  bounded on-demand recent-log view defined by [[Knowledge/CRATOR/05_Decisions/ADR-010 - Progress First UI and On Demand Logs|ADR-010]].

## Standing owner rules carried over from agent memory (recorded 23 October 2026)

Atlas (the Hermes assistant) copied these rules here unasked on 23 October 2026; they were reviewed and corrected
with the owner's approval on 2026-10-24. Until then most of them lived only in Claude Code's memory folder
(`C:\Users\Siddh\.claude\projects\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR-launch\memory\`) or in the owner's chat
messages. Each rule names its source: the memory file (by name) or the owner's message (date in IST). Most of the
wording is the memory files', not the owner's. Where a rule quotes the owner, the quoted words are his own, checked
against the Claude Code transcripts or his feature brief on 24 October 2026. They apply to every agent (Claude,
Codex, Atlas or any other).

### Git and the project folder

- At the start of a session run `git -C OMR_launch pull`; stop and tell the owner if it cannot fast-forward or log
  in. At the end commit and `git push`. **Never force-push or rewrite history.** Never copy the folder between
  computers: git-ignored local files (`gemini_config.json`, `outputs/`, `Motion_as_kit/`, `website/.review/`) differ
  on each. (memory `one-project-folder`, owner 16 October 2026)
- Commits end with `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>`. Source and the UI build
  (`web/dist` mirrored to `docs`, keeping `docs/contact_info_extraction_plan.md`) go in **separate commits**.
  (memory `crator-hard-rules`)
- Some files are stored CRLF in git (for example `src/design/model.py`, `print_jobs.py`, `PrintPage.tsx`,
  `agent/app.py`): edit them with tools that preserve line endings (Python `open(..., newline="")`) and check
  `git ls-files --eol` before committing. (memory `crator-hard-rules`)

### Money, keys and paid services

- Never call Gemini (paid) unless the owner explicitly asks for it; never store API keys or passphrases the owner
  shares in files or memory (the release passphrase is typed only into the publish script's hidden prompt). (memory
  `crator-hard-rules`) Pass API keys only as environment variables. (memory `crator-tts-voice`)
- When the owner approves Gemini for a task, use **only `gemini-3.1-flash-lite`** (memory: his key is paid and every
  model costs money). Never test other Gemini models. Do not suggest a free-tier key for real student data (Google
  may use free-tier content to improve its products). (memory `codex-for-data-work`, owner 8 October 2026)
- Bulk data and labelling work goes to **Codex** (the owner's subscription), not the paid API. Owner, 8 October
  2026, about training data: "why even spend money on the api if we have codex". Start small (for example 200
  items with hidden known-answer controls), check speed and accuracy, then scale; brief Codex with exact rules and
  privacy limits (counts only in its replies); verify its output independently. (memory `codex-for-data-work`)
- **Never flip the production shop switches** (`SHOP_OPEN`, `CHECKOUT_OPEN`, `INVOICES_ON`) without the owner's
  explicit go, and do not reopen the settled shop choices in
  [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]]. (memory
  `cashfree-shop-status`, 17 October 2026)

### Real student data

- Real student data (the owner's folders under `C:\Users\Siddh\Downloads\Test\`, for example `EBSR002`, `Input`,
  `Output`; all read-only and outside the project) must never reach repository files, docs, screenshots or
  fixtures; use synthetic demo data or the blurred `tests/fixtures/ebsr`. When working with real sheets, report counts
  only; crops go to scratch and are deleted after use. (memory `crator-hard-rules`, `validate-on-many-sheet-designs`)
- Exception the owner chose on 6 October 2026: reader models **trained** on his real sheets and linked spreadsheets
  may ship in CRATOR for all clients (weights only). The training data, crops and labels themselves never enter the
  repository, docs or screenshots; keep them in scratch and delete them after use. (memory `crator-hard-rules`)

### Reading speed and accuracy (the product's "forte")

- Owner's feature brief (`Understand this Repo. Read the know.txt`, in the folder above the repository): "None of
  the below update should decrease the speed or accuracy of the program." "Remember the forte of our program is
  speed and accuracy. this is must."
- Owner, 17 October 2026 (00:31 IST), "Speed requirement for F23 and F24": reading speed must not drop by more than
  2%. "Measure old against new on my sheets and on the benchmark, and include numbers in your report. If F24's page
  check costs more than that. do it on a smaller image or only when the straightening looks unusual." For any change
  to reading, straightening or the runner: alternate old and new runs of `tools/bench_speed.py` (same scans, same
  workers, idle PC, best of 2 or more each) on the owner's batches and the benchmark set, and report sheets/min and
  the % change. If a check costs too much, make it cheaper (a smaller image, or run it only when something looks
  unusual) rather than accept the cost. (memory `reading-speed-budget`)
- Owner, 24 October 2026, on saving each sheet during a run (inspection E5): "Saving each sheet should not at all
  increase the delay and lower the speed, if it does think of another solution". A reliability feature on the
  per-sheet path must cost nothing measurable; first look for a design with no per-sheet cost (keep in memory and
  recover at the failure point) and measure it with `tools/bench_speed.py`, old against new.
- Reading changes must hold for every customer's sheets, never fitted to the owner's batch. Owner, 12 October 2026:
  "please make sure, these changes are not suited to this dataset only, which can be the case and then i get
  problems from the customers because its tailored fit to these sheets" and "its okay if it takes time, i want the
  work to be perfect, i want no complaints when i send it to customers". Before committing a reading change,
  compare old and new engines on every
  sample design in `samples/`, the Guide demo sets, the harsh synthetic sheets (shadow, JPEG 60, shifts, black and
  pink rings), each with the template as given, with the drawer's 1.44x boxes and 3 px off, plus the owner's EBSR and
  EBJR batches (counts only). Look at every class of changed answer. When unsure, a look should decline and fall back
  to the old behaviour. (memory `validate-on-many-sheet-designs`; the scripts it names lived in a lost scratchpad, see
  [[Knowledge/CRATOR/04_Runbooks/Recreate CRATOR from Scratch|Recreate CRATOR from Scratch]])

### The owner's machine and screen

- **Ask before anything that loads the whole machine** (speed benchmarks with many workers, large batch runs, model
  training): say what will run and for how long, then wait for "the PC is free". Light checks (unit tests, `tsc`, a
  few-second single-thread timing) are fine. The owner uses this PC (i7-14700K, RTX 4060) while agents work; on
  7 October 2026 he rejected a 5-minute 24-worker benchmark: "sorry i want doing some work in the background". (memory
  `ask-before-heavy-benchmarks`)
- **Nothing an agent runs in the background may appear on the owner's screen**: no dialogs, message boxes, console
  windows, browser windows or UAC prompts. Start child processes with `CREATE_NO_WINDOW`; run native GUI executables
  on a private desktop (`tests/test_launcher.py::start_hidden`); browsers headless; installers
  `/VERYSILENT /SUPPRESSMSGBOXES`; never trigger UAC unattended. On 9 October 2026 the launcher tests had flashed
  CRATOR's "could not start" dialog about 15 times per run (fixed in `6aff20c`). (memory `no-popups-on-owner-screen`)
- Do not run the "impeccable" npx/CLI scripts in this repository. (memory `crator-hard-rules`)

### Facts and research

- Before relying on any fact about an outside service, price, tool licence, law or API behaviour, check the current
  **primary source** (the vendor's own docs, licence file, official gazette), not a search summary and not memory.
  Quote the URL when stating the fact; for plan decisions keep a fact table (claim, source, date checked). On
  9 October 2026 a search summary wrongly said Inno Setup must be bought for commercial use; its licence says it is
  free for any purpose. (memory `verify-facts-online`)

### Working style and division of labour

- Owner, 4 October 2026: keep doing the work and don't stop; finish what he asked for without pausing for
  confirmation unless a decision is genuinely his. He reviews every screen and sends numbered rounds of change
  requests ("Fix these then i will tell you more", "Make no mistakes"). Verify every change for real: pytest, `tsc`,
  browser checks in light and dark, a final QA pass and an independent code review before committing; fix every
  defect found inside the request. Defects found outside the request go to the owner first as a numbered list of
  proposed edits, and only the ones he approves are made (his firm rule of 24 October 2026: no unrequested edits to
  project files; propose first). Report concrete numbers. When he asks why something is there, give a plain
  explanation and, if the thing is confusing, propose a UX fix. (memory `owner-working-style`, 4 October 2026;
  reworded on 2026-10-24 to match the 24 October 2026 rule)
- Since 8 October 2026 the lead agent plans in fine detail, **Codex writes the code**, separate Codex sessions test
  it, and the lead agent supervises, runs the gates, commits and reports (owner, 8 October 2026: "You will be the
  brain, you will report to me, You have GPT to do all your WOrk. Make it work on extra high. I want no mistakes.").
  Command:
  `codex exec -m gpt-6.1-sol -c model_reasoning_effort="xhigh" -s danger-full-access --skip-git-repo-check -C <OMR_launch> -o <report.md> - < brief.md`
  (fallback model `gpt-5.6-sol`; if the model is refused, compare `codex --version` with
  `npm view @openai/codex version`). Builders work only in `OMR_launch`, on `launch` or a branch merged back.
  (memory `codex-builds-launch`)
- Review rule (owner, 9 October 2026): "quality, speed and accuracy, and everything that you do is more important to
  me than a little usage spent ... I like how you right code, and remember no mistakes and no slippage". Review
  **every Codex change line by line as soon as each task finishes**, not in one sweep at the end, and fix or send
  back anything below standard before committing. (memory `codex-builds-launch`)
- **Taste-critical design is done by the lead agent itself, not Codex.** Owner, 13 October 2026: "I need you to
  redesign the admin panel, not codex. I don't like the way it looks, all green. i trust you."; 17 October 2026, on
  the website's Download page: "make this page yourself not codex". On 5 October 2026, about a cluttered reference
  UI: "i don't want my UI looking like that, it goofy and overcluttered".

### Inspections and code reviews (owner, 24 October 2026)

- On the inspection `inspection.md`, verbatim: "think for each fix, did we have a good reason for this or not. If you
  genuinely think the finding is right, fix it, fixing it should not break anything, document everything. Make no
  mistakes. If you have question ask me." Check every finding against the code, git history, this vault and his
  chats first; deliberate choices stay, with the reason written down
  ([[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]).
- Verbatim: "Also please ensure not to put any limits that hinders the user experiance in any way. If it does, then
  don't put the limit". No new caps, refusals, clamps or waits on the user's path as part of a fix: a warning instead
  of an error, a lazy structure instead of a page cap.

### Public material and media

- Owner, 9 October 2026, when the built-in SilverZone template was renamed: "rename it, no mention of SilverZone
  anywhere." No SilverZone mention in the app, website, film or Guide.
- Owner, 5 October 2026: "remove ( Author: Udayraj Deshmukh Github: https://github.com/Udayraj123) from everywhere,
  its not the same software anymore." Since [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024]] no
  OMRChecker code ships; do not reintroduce upstream attribution.
- Default narrator for CRATOR films and tutorials: **Bodi** (`en-us-bodi`, Gemini 3.8 Flash TTS, director's-notes
  method). Owner, 4 October 2026, after hearing both versions: "I liked the american voice". Offer an Indian voice
  (`en-in-storyteller-11`) only if asked. Read `CRATOR_Film/Film Brain/` (start at `00 Home.md`) before making any
  film. (memory `crator-tts-voice`, `crator-dev-environment`)

## Definition of done for source changes

- Scope and platform impact are understood.
- Focused tests and compilation pass; relevant negative/failure paths are exercised.
- Windows behavior is not silently changed by a Mac-only feature; platform guards are tested.
- Relevant vault notes, ADRs, or challenge records are updated without duplicating current facts.
- The Guide chapters (and screenshots) of every changed screen are updated; `node tools/guide/check_content.mjs` reports no problems.
- UI builds are synchronized when UI source changed.
- No release build is produced unless requested.

## Additional definition of done for a release

- Version is strictly newer and consistent in package metadata.
- Safe cleanup, source tests, build, archive audit, packaged smoke tests, and shutdown/port-release checks pass.
- No Windows package contains a Gemini config (the build and installer refuse one); Mac blank-seed/Keychain policy is verified.
- Both required platform assets are ready before publishing a shared stable tag, or the release explicitly remains unpublished.
- Exact hashes, sizes, validation evidence, and GitHub instructions are recorded.
- Actual-Mac claims come only from a Mac run, never inference from Windows.
