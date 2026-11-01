---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-01
tags: [crator, decision/adr, handwriting, ai, ui, edition]
---

# ADR-042: The AI key is pasted where it is needed; instructions for AI; only unsure sheets go to AI

- Status: built and tested in source on 1 November 2026 (owner's items 4-7 of that day; to be ported to the main
  CRATOR, see `Update_this.md`).
- Date: 2026-11-01
- Platforms: shared (Windows key storage below; the Mac already used the Keychain)
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]]

## Context

Owner, 1 November 2026: "Instead of tell the user to put the API key in the predetermined file, make an option that
user can paste the API key in a field, the key should be masked by default but with a toggle view." AI read blank
boxes as problems until a hint said the field may be empty. Hints were two boxes side by side, one per value, and he
asked for one shared instruction ("all the instructions goes in one") and whether per-value instructions cost more. He
wanted a cost-saving switch that reads everything offline and sends only unsure sheets to AI, optionally by itself
after the batch, and, without a key, the AI buttons to lead to the key instead of being greyed out, "if possible a pop
up".

## Decision

1. **Key box** (`web/src/components/AiKey.tsx`): masked input with an eye button (Show/Hide the key), used by Settings
   on Windows and Mac and by one pop-up, **Add an AI key**, opened from the drawer's and the designer's **AI (most
   accurate)**, the Process screen's links and Results' AI actions (each continues what was asked once saved). It saves
   through `PUT /gemini/settings` (Windows Credential Manager, Mac Keychain).
2. **Newest key wins on Windows** (`agent/app.py get_gemini_api_key`): the environment first, then whichever of the
   stored credential (`LastWritten`) and `gemini_config.json` (modification time) was saved last. The file used to win
   always, which would have hidden a pasted key; the owner's daily file rotation still replaces an older pasted key.
3. **AI instructions** (`src/generic/handwriting.py`): the rules tell AI that any zone may be blank on purpose (an
   empty string, not listed as uncertain); the template's `handwritingInstructions` (up to 2,000 characters) go once
   into each sheet's request after the rules; each value's instructions (`outputs[].hint`, now up to 1,000 characters)
   stay beside its key. An empty or cut answer names its `finishReason` in the error. The drawer stacks each value's
   **Field name** above its expandable **Custom instructions**, and shows **Instructions for every AI box** (the
   template's text) on every handwriting box set to AI.
4. **Unsure sheets to AI** (Process): the switch **Send unsure sheets to AI (cost saving)** runs the batch with the
   offline reader (`handwritingEngine=local`); Results lists the unsure sheets and its existing **Read with AI**
   (`engine=ai-unsure`) reads only those boxes. **Send them to AI automatically when the batch is done** (off by default,
   needs a key) sends `aiUnsureAfter=true`: the agent starts the same job when the run is done
   (`api.start_handwriting`, factored out of `POST /runs/handwriting`), so it happens even if the screen is left; the
   run status carries `aiUnsure` (started, job id, or the reason nothing was sent).
5. Choosing AI without a key sets the box to AI anyway (saved with the template) and opens the pop-up; until a key is
   added the box is read offline (several values: left blank), and the panel says so with **Add AI key**.

## Cost

Per-value and template instructions add text to the one request a sheet already makes (about one token per four
characters); they never add a request. A picture costs far more than a few sentences.

## Validation

- `tests/test_ai_instructions.py` (blank rule, instructions once, limits, empty/cut answers), `tests/test_ai_key_precedence.py`
  (newest wins, environment first; stand-ins only), `tests/test_handwriting_choice.py` (the after-batch AI pass started,
  not asked, refused without a key; the AI step is a stand-in). No request was sent to Google.
- Headless browser against an isolated agent with the key endpoint answered by the test: 23 checks (Settings key box,
  eye, save; drawer values, shared instructions saved in the template, AI chosen without a key; Process switch,
  automatic choice, pop-up).

## Related

`agent/app.py`, `agent/api.py`, `src/generic/handwriting.py`, `src/generic/fields.py`, `src/generic/review.py`,
`web/src/components/AiKey.tsx`, `web/src/pages/SettingsPage.tsx`, `ProcessPage.tsx`, `ResultsPage.tsx`,
`web/src/editor/Inspector.tsx`, `web/src/designer/Inspector.tsx`; Guide: settings, process, results, drawer, designer.
