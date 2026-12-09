---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-12-09
tags: [crator, decision/adr, ai, google-batch, results, cost, release, signing]
---

# ADR-071: AI's answers said plainly on Results, no easy way to pay twice, and unattended signing

- Status: built and tested in source on 9 December 2026 (branch `wp-g` from `launch` 378da78 = 2.6.2; work package WP-G),
  for SilverZone 2.6.3.
- Scope: the words, the agent's guard, the question before a re-send and the sheets AI could not read are **generic**
  (the main CRATOR has Google batches too: `Update_this.md` item 51). "Listed in Handwriting To Check" is SilverZone's
  column (the main CRATOR says what its own files hold). Unattended signing is the in-house publish script.
- Builds on ADR-051 (Google batch), ADR-056 (Results index), ADR-066/068 (correction windows and their values), ADR-070
  (corrections only).

## Context: 8 December 2026, the office PC

A bundle of 90,846 sheets (66 error sheets: scan problems), the owner's template with its contact box read offline,
**With AI check**, **After the reading**. From the records he sent (`run.json`, the batch's `state.json`, the agent log;
counts and costs only):

1. The Google batch `8b5791af60b9` finished at 08:56 UTC: 90,779 sheets read, 1 read at once, **1 sheet failed**,
   17,532 correction windows checked, $28.32.
2. 14:56:44 IST, on the review screen of that run: `POST /api/runs/handwriting` (`engine: ai-unsure`). Finished 09:36 UTC:
   **6,930 sheets read at once at the full price** (no cost recorded; about Rs 320).
3. 15:11:09 IST: `POST /api/runs/ai-batch`, a **second Google batch of the whole run** (`942480cffa6d`, 90,780 sheets
   again, 444 parts merged, $27.93), until the prepaid credit ran out (the last 4 parts refused with HTTP 402 and
   retried). Its record replaced the first batch's in `run.json`, so the run itself no longer said what the first cost.

About Rs 3,000 paid for answers the run already had. The owner: "anyone can make this simple mistake as crator said /
It still said errors hai read with ai / ... that's why i told you to better communicate to the user."

### Reproduced on 2.6.2 (a private agent, the stand-in Google)

A run in that state (contact box set to AI and read offline, the batch done, 1 sheet failed at Google and at once, 3
error sheets, 4 values AI read not in their form), Results in headless Edge, every request recorded:

- Top bar: `23 OK` `4 to review` `3 errors` (no tooltip on the errors).
- Strip (closable with ×): *AI's answers in. AI read 26 sheets (78 values from AI). 1 sheet Google did not answer was
  read at once, at the full price. 1 sheet could not be read with AI and keeps its offline readings. Cost about ₹0.05.*
- Right under it: *4 handwriting boxes on 4 sheets are unsure, crossed out or not in their form.* with two buttons,
  **Google batch** and **Read with AI**.
- ⋯ menu: *Send to AI in a Google batch (half price)…*, *Read handwriting again offline…*, *Read the boxes set to AI
  with AI…*.
- **Google batch** → *Send this batch to AI in a Google batch?* (no word that AI already read it, no count, no cost;
  focus on **Send to Google**, so Enter sends) → `POST /api/runs/ai-batch {dir, infoThreads, formats}` → the stand-in
  Google received **all 27 sheets again, the same keys as the first batch**, and the new record replaced the first.
- **Read with AI** → *Read 4 unsure handwriting boxes with AI? This sends 4 AI requests (one per sheet with unsure
  boxes), paid by the AI key's account…* (no word that AI already read them, no cost; focus on **Read with AI**) →
  `POST /api/runs/handwriting {…, engine: "ai-unsure"}`: the sheets still unsure **after** AI read them.
- *Read the boxes set to AI with AI…* → *This sends up to 27 AI requests* → every sheet again at the full price.

Nothing in the screen counted error sheets as a reason to read with AI: `batch_columns` and `unsure_columns` leave
them out, and the strip's count never held them. But the error count sat beside a strip that offered **Read with AI**
and **Google batch**, so the screen read as "errors are here, read with AI".

## Lessons

- **What the screen said.** After the batch, the review screen still showed unsure values with **Google batch** and
  **Read with AI** beside them, next to *N errors*; the only sentence saying AI had read the run was in a strip that
  could be closed for good, and none of the questions said the sheets already had AI's answers, how many would be sent,
  or what it would cost. Enter confirmed.
- **Why it misled.** It offered the same buttons before and after AI had read the run. "Unsure" after a batch means
  AI's own doubts, a person's job, but it was worded as before the batch, so it read as "not done yet, send it". The
  errors (scan problems) beside it looked like more of the same. A paid action whose question names neither the count
  nor the money is an easy click, and nothing stopped a second full batch.
- **The rule from now on.** A paid AI action says what it sends, how many sheets and about what it costs; on a run that
  already has AI's answers it also says what AI already did (when, sheets, cost) and that these sheets already have
  answers, it is never a plain button, its question's default is Cancel, and the agent refuses it unless the request
  says so (`resend: true`). Error sheets are scan problems: never counted or shown as a reason to read with AI. A
  record of what AI read is never overwritten without keeping the earlier one.

## Decision

1. **What AI already read** (`src/generic/ai_resend.py` `answers_in`, the summary's `aiDone`): from the run's `run.json`
   only: the Google batch's record (`handwriting.aiBatch`, any sheet or window answered; mode "now" for a run's windows
   read at once), the unsure sheets read at once (`handwriting.aiUnsure`), and the boxes set to AI read by a reading
   (`handwriting.ai` with an AI engine). Each with when, how many sheets and the cost (measured for a batch; *about*,
   one request a sheet at the full price, where CRATOR recorded none).
2. **Results says so** (`web/src/pages/ResultsPage.tsx`, words in `web/src/lib/aiResend.ts`): a green notice **AI's
   answers are in.** stays as long as the run has them: *Google batch of 8 Dec 2026, 2:26 pm: AI read 90,779 sheets,
   ₹2,662 ($28.32).*, the unsure sheets and a reading likewise, the sheets AI could not read, the correction windows'
   lines, and for error sheets *The 66 error sheets are scan problems (corner markers not found, alignment unsure, image
   not opened): AI cannot read them. Correct them here or scan them again.* It replaces the finished batch's closable
   strip. The errors count has a tooltip saying the same. The unsure line becomes *4 handwriting boxes on 4 sheets are
   still unsure after AI read them: AI's own doubts, listed in Handwriting To Check for a person.*, with no button; the
   "only AI can read" line is not shown.
3. **The sheets AI could not read** are offered on their own: the notice's button **Read this sheet with AI (about
   ₹1)** / **Read these N sheets with AI (about ₹X)** (`aiBatch.failedRead` from the finished state's failed keys,
   `agent/ai_batches.py` `failed_sheets`/`failed_read`). `POST /api/runs/ai-batch {failed: true}` starts a batch of mode
   "failed": only those sheets are packed (`only.json` in the batch folder, read by `ai_batch.prepare_batch`: their
   boxes, and the window of a sheet whose window or values failed, which is asked again, then its values), read at once
   at the full price (`at_once`), never sent to Google; its counts and cost are **added** to the run's record of the batch
   (`added_to_record`: same id and date, `failedRead` says what this reading did). It needs no `resend`: those sheets
   have no answer. Only a finished (done) batch offers it; a cancelled one left its sheets on purpose.
4. **Paying again is never a plain button.** After AI's answers, the ⋯ menu keeps the sends, marked *(paid)*: **Send
   the whole batch to Google again (paid)…**, **Read the unsure sheets with AI again (paid)…**, **Read the boxes set to
   AI with AI again (paid)…**. Each first asks the agent (`GET /api/runs/ai-resend?what=batch|unsure|template`, read
   only) and then the question (`resendQuestion`): what AI already did, *These sheets already have AI's answers: you
   would pay again for answers the batch already has.*, *This sends 90,780 sheets and about 17,532 correction windows to
   Google again, in a new Google batch: about ₹2,800.*; **Cancel** has the focus (the shared dialog's `danger`), the red
   button names the count and the cost. A yes sends the same request as before plus `resend: true`.
5. **The agent's guard** (`agent/api.py` `refuse_resend`): `POST /api/runs/ai-batch`, and `POST /api/runs/handwriting`
   when it would ask AI (an AI zone) about every sheet again (`again`) or the unsure sheets (`ai-unsure`), are refused
   with 409 on a run with AI's answers unless the body says `resend: true`: *Not sent. AI has already read this batch: a
   Google batch on 8 Dec 2026, 14:26 read 90,779 sheets (₹2,662). These sheets already have AI's answers; this would send
   90,780 sheets and about 17,532 correction windows to AI again, about ₹2,800. To pay for that anyway, confirm it on the
   Results screen (a request must say resend: true).* Continue and Retry (no `again`) read only sheets without a reading:
   never refused. The Process screen's own sends (`app.start_run` → `begin_ai_batch`, `start_handwriting`) are calls
   inside the agent, never guarded: a run just processed has no AI answer. A batch sent again keeps the earlier batch's
   record under `aiBatch.earlier`.
6. **Estimates** (`src/generic/ai_batch.py`): the product's price (`PRICES`, `cost_usd`) for `REQUEST_TOKENS` a request
   (1,600 in, 80 out: the office PC's batch of 8 December, 1,545 and 77 a request, rounded up), half in a Google batch;
   rupees at `INR_PER_USD` 94 (the rate the screens already use, `web/src/lib/aiBatch.ts`), **rounded up** to two
   significant figures (`about_rupees`: 2,625 → 2,700) because Google billed about Rs 99 a dollar; a spent cost is
   rounded, not up (`spent_rupees`). A full re-send counts the sheets exactly (the index, `count_sheets` with
   `batch_columns`) and takes its windows and values from the earlier batch (the index does not hold the finder's
   flags); the unsure sheets from the index; a reading every sheet read.
7. **Unattended signing** (owner, 9 December 2026: "make the signing automatic ... i am sleeping ... I have saved the key
   in the environment variable named CRATOR_Signing"): `tools/nuitka/release_build.py` `release_passphrase` uses the
   passphrase saved in `CRATOR_Signing` (this process's environment, then the user's in `HKCU\Environment`) without
   asking, stops at once with a clear message when none of them opens the key, and asks as before (three tries) when it
   is not set. `build/nuitka/Publish-CRATOR.ps1 -Unattended`: no Read-Host anywhere (nor after a stop, nor at the end),
   the variable required, removed from the script's environment at once and set only around the signing step, a log
   (`publish-unattended-<time>.log`, a transcript plus each program's output) next to the build's evidence, the
   passphrase replaced by `[passphrase removed]` should anything print it; exit 0 or 1. Every check is kept. Without the
   switch the script's steps, questions and pauses are as before, with one consequence the owner should know: while
   the variable is saved, `release_build.py --sign` finds it, so a publish without the switch signs without asking too
   (remove the variable to be asked).

## What did not change (proved against 2.6.2)

Readings, files, the Process tab, first sends, the batch flow and corrections only. The same flows on a 2.6.2 tree
(`378da78`) and on wp-g, the stand-in Google: a run read offline sent the Process screen's way and the Results way, a run
with a correction window and its values round, a corrections-only run as a Google batch and at once: every request line
uploaded (by key, SHA-256), every request read at once, `results.csv`, `handwriting.jsonl`, the run's record and the
batch's state: **0 differences** (scratchpad `team/wp-g/proof`). Results on a run without AI's answers: the same strip,
menu, questions and request bodies as 2.6.2, no extra request; only the errors count's new tooltip.

## Known, not changed

- A Check now asked in the instant a batch finishes can leave that finished batch "checking" in the agent's memory (it
  is already off the waiting list): nothing shows it. Seen in a new test, left as it was (the batch flow stays as it
  was); the test waits on the state.
- The owner's second batch of 8 December (`942480cffa6d`) is still in his `state.json` with 4 parts refused for credit;
  when credit is back it finishes and its record will keep the first one under `earlier` only if 2.6.3 finishes it.
- After a confirmed re-send cancelled before any answer, Results no longer names the earlier batch's sheets AI could not
  read and no longer offers them on their own: that offer comes from a done batch only, and the cancelled one is now the
  run's batch. Reading them takes a paid re-send. Seen in WP-REL2's headless check of 2.6.3; accepted as a known limit
  on 9 December 2026, not for 2.6.3.

## Verification

`tests/test_ai_resend.py` (the 8 December state, the words, the refusals and that nothing is sent, a confirmed re-send,
the unsure sheets again, the failed sheets on their own, first sends, the numbers), `tests/test_release_signing_env.py`
(a TEST key: the variable right, wrong (no prompt), only in the user's environment, absent (asked); the publish script
as text and parsed), `web/tests/AiResend.test.tsx` (the words, the question, Cancel focused); a headless check of Results
in the 8 December state on wp-g; a dry run of `Publish-CRATOR.ps1 -Unattended` in a scratch copy (stub build step and
`gh`, a TEST value in its own environment): no prompt, stopped at the expected step with exit 1, the log next to the
evidence with every step and a program's stderr, the TEST value replaced.
