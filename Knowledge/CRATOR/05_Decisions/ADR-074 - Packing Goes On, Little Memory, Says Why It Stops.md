---
type: decision
status: accepted
platforms: [windows]
last_verified: 2026-12-26
tags: [crator, decision/adr, silverzone, google-batch, large-runs, performance, memory]
---

# ADR-074: Packing for Google at lakhs of sheets: it goes on, keeps little in memory, and says why it stops

- Status: accepted, 26 December 2026; in 2.8.1 (build `2.8.1-aa3200b-20261226T162843Z`, source `aa3200b`).
- Builds on ADR-051 (the Google batch), ADR-056 (large records are streamed), ADR-057 (where a scan is now), ADR-066 and
  ADR-068 (correction windows and their values), ADR-070, ADR-071.

## Context

An office PC (32 GB RAM, commit limit 40.4 GB, 16 threads, scans on a hard disk, 2.8.0) read one batch of 2,81,180 sheets.
Its packing for Google went back to 0 twice in one day: after the PC went down, and at Try again after it had "stopped with an
error". Then every sheet failed, because the scans had been taken away. The owner saw "Packing 0/280,918".

Found in 2.8.0:

1. **Nothing packed was kept.** Every start deleted the parts and began at the first sheet.
2. **Memory.** The whole record, its matrices and every packed request were held until the end. Measured at 2,80,778 sheets:
   9.42 GB at the first count, 15.81 GB after 500 sheets; about 14 GB more by the end (computed: 50 KB a sheet).
3. **Other batches' lists.** A scan not at its new place, or a scan of a batch that was not moved, asked every other batch
   that read the same folder. Only 4 lists of moves are kept, so with more of them each sheet read them all again: 6.2 s a
   sheet with 6 other batches.
4. **Scans not there** were packed as "not available", one by one, for hours. A folder on the network that goes away for a
   moment would have left out all its sheets. Answers that came in while the scans were away were thrown away, and paid for.
5. **The worker outlived CRATOR**, and a second packing could write into the same files.
6. **An unreadable list of packed sheets** meant packing again; after parts were at Google that could send them twice.
7. **The reason was lost**: the log was written over by the next try, and the screen said only "an error".

## Decision

- **A packing goes on from what it packed** (`src/generic/packed_parts.py`). Each packed request is noted in `packed.jsonl`
  with a digest of its line and of what it was made from. A later packing of the same batch checks the parts against it and
  packs only the rest. A sheet corrected, verified or scanned again meanwhile, or another template, setting or version of
  CRATOR: made again. Never trusted: half a line, a part that is shorter or different. A failed sheet is never noted as done.
- **Little in memory** (`src/generic/ai_batch.py`). The record is read a sheet at a time and only what the packing uses is
  kept; at most 4 requests a thread wait to be written, each let go once written.
- **Other batches are asked only when they must be** (`src/generic/sheet_files.py`). A scan at its place with its own
  fingerprint asks nobody. Work on a whole batch keeps every list it read (`every_batch_kept`); the agent keeps its cap of 4.
- **Not there is not the same as out of reach.** Windows says which. Not there: the sheet is left out with its reason, but
  when more than half of up to 200 sheets looked at are missing, the packing stops and names the folder (batches under 20
  sheets as before; looked at again after 200, 400, 800... missing in a row). Out of reach (a network folder or drive that is
  away): waited for one minute, then it stops with words. Try again goes on. A link is the scan it leads to.
- **A scan is read whole before it is opened**: OpenCV makes a page that is grey from there on of a file cut short.
- **A paid answer is laid while its scan is away**, for all three kinds of answers, when the sheet's row still has the scan
  that was packed (`scanAway`, one line in the log). Another scan at the place, a row read again from another scan, a sheet
  verified or in error: left out, as before.
- **One packing at a time, and it ends with CRATOR** (`agent/worker_job.py`, a byte lock in the batch's folder). The run's
  lock is let go by Windows with its holder. A lock file still being deleted is waited for at most a second.
- **Never packed or sent again for a list that cannot be read**: it is read again; when it is lost after parts were sent,
  the batch stops with words and sends nothing.
- **It says what it does**: a message from the first moment (in the batch's state; see Consequences), the count from what is already packed and through the windows,
  why it stopped, the sheets left out for each reason, and the last three logs kept (`pack.1.log` to `pack.3.log`).

What is asked, sent and merged is the same: the request lines are equal byte for byte.

## Evidence

- 2.8.0 against the new packing by key: 21,808 requests; 2,915 and 2,933 with correction windows and moved, changed, touched
  and gone scans; 359 windows alone. Every line and every entry equal.
- 21,808 sheets with 6 other batches: 92 in 50 s before, all in 25 s now. Without other batches: 44.1 s and 2.63 GB before,
  30.5 s and 0.90 GB now.
- 2,80,778 sheets (the picture encoding stubbed, 50 KB a request, 8 threads, this PC's SSD): first count at 40 s (97 s
  before), 1.3 to 1.5 GB while packing, 2.64 GB at most. Cut at 1,70,000: 48 s to check them, then on from there. All scans
  gone, 6 other batches: stops with the folder's name after 48 s.
- A merge on that batch: 86 s instead of 173 to 190 s, the same file byte for byte.
- Tests: `test_packing_goes_on.py`, `test_packing_many_moves.py`, `test_packing_in_the_agent.py`, `test_packing_out_of_reach.py`.

## Not proven

- What ended the packing at 19:09 (its log was written over); memory is likely.
- The speed on the office's hard disk or over its network. No real network folder was tried, only Windows' errors for one;
  symbolic links are not allowed on this PC, so only hard links were tried.
- A sheet whose drive letter is gone, or whose folder refuses access, counts as "not there", not as "out of reach".

## Consequences

- The first packing with the new version of a batch packed by 2.8.0 starts from the first sheet: 2.8.0 kept no record.
- An update of CRATOR in the middle of a packing makes it start from the first sheet: the version is part of the digest.
- **The screens do not show the packing's messages yet.** While it packs, Results shows "Packing for Google" and then the
  count, with fixed words beside it; "Looking through the batch", "Checking what was packed before" and "Waiting for the
  scans" are only in the batch's state and in `pack.log`. Why it stopped is shown. To show them, and the sheets left out for
  each reason: `batch.message` in the "packing" case of `web/src/lib/aiBatch.ts` and a build of the UI (proposed, not done).

## Do not regress

- Never delete what is packed before it is proven wrong. Never note a failed sheet as done.
- Never hold a batch's requests, record or matrices whole. A new step over all sheets is measured at 2.8 lakh rows.
- Nothing asked for each sheet may read another batch's files again and again.
- Never treat "cannot be read just now" or "cannot be reached" as "not there", "not packed" or "not sent".
- A packing that stops says why, in words, and keeps its log.
