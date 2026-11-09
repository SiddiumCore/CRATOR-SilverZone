---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-09
tags: [crator, decision/adr, handwriting, ai, batch, cost, results]
---

# ADR-051: AI in a Google batch at half price for every sheet's boxes set to AI; a sure mobile number AI reads differently is flagged; a batch can be named

- Status: built and tested in source on 9 November 2026 (the owner's message of that night and his four answers);
  checked against Google's real Batch API (see Validation). The main CRATOR gets only the batch names and the
  readers-disagree flag (`Update_this.md` item 31): owner, 9 November 2026 (afternoon), "Do you think we should offer
  batch processing in the main crator? i think this will be too much over complicated"; agreed (about ₹46 saved on
  2,000 sheets at a school's volume, against result files written later, more states to explain and the customer's
  own key). The Google batch and the SilverZone defaults (decision 7) stay in this edition.
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-050 - Blank Boxes, Long Dash, AI Cost per Sheet|ADR-050]] (every value
  of a sheet sent, what a sheet costs) and the unsure-AI pass of ADR-042.

## Context

After ADR-050 the owner wrote (9 November 2026): "We make that option for mobile numbers and the rest we can handle
with AI by default", "Can I give a name to the output in the results tab so that I can keep a tab on what's done?",
"I really liked the Google's batch idea, it cuts the cost in half, and with this we can set all the boxes to AI by
default", "you can follow how ZODO does it ... with all the challenges it overcame", "I want that CRATOR pings the
google for batch results every two minutes for each result and someone can manually ping too", "so that I can just
scan multiple batches and wait in the results page for the AI result to come". He has about 15 lakh sheets.

Asked four questions, he answered: AI reads **only the boxes set to AI** on every sheet; a mobile number the readers
disagree on keeps **AI's number** in the cell; the result files are **written when AI's answers are in**; a batch that
fails or expires, and sheets Google does not answer, are **read at once at the full price**.

## What Google's documentation says (read 9 November 2026)

- Batch is 50% of the standard price: `gemini-3.1-flash-lite` $0.125 per million input tokens (text, image) and $0.75
  per million output tokens, against $0.25 and $1.50. Target turnaround 24 hours, "in majority of cases, it is much
  quicker". A job running or pending for more than 48 hours expires, with no results.
- File input (JSONL, one `{"key": ..., "request": GenerateContentRequest}` a line, uploaded with the Files API's
  resumable upload), up to 2 GB a file and 20 GB of files a project; files are deleted after 48 hours.
- At most 100 batches at once; **batch enqueued tokens** per model: 10 million on Tier 1 (about 6,500 of the owner's
  sheets), 500 million on Tier 2, 1 billion on Tier 3. More is refused (HTTP 429).
- The pages disagree on names: states `JOB_STATE_*` (guide) and `BATCH_STATE_*` (reference), at `metadata.state` or
  `state`; the answer file at `response.responsesFile`, `metadata.output.responsesFile`, `output.responsesFile` or
  `dest.fileName`. No page shows an answer line; the guide's parser reads `response` or `error`.

## What ZODO taught (its Provider Batch, read the same night)

ZODO's batch has one paid run on record (12 pages, May 2026); the rest is tested with mocks. Built in here from its
gaps: answers matched by key, never by order; a duplicate key keeps the first good answer (ZODO: the last line won
silently); `PARTIALLY_SUCCEEDED` and both state prefixes treated as finished (ZODO polled such a job forever);
`finishReason` and a blocked prompt name the failure (ZODO dumped the envelope as an answer); usage counted on every
answer line; requests checked for size and a large batch split (ZODO had only a request count); request files kept in
the run's own record folder (ZODO's temporary folder was cleared by later runs); checking resumes by itself after a
restart (ZODO needed a click); the agent's stop never cancels a batch (ZODO cancelled on Ctrl+C); a job created just
before a stop is found again by its name instead of being paid twice (ZODO left an orphan); Google's files are deleted
after use (ZODO kept them by default).

## Decisions

1. **A Google batch reads every sheet's boxes set to AI** (`handwriting_plan.batch_columns`): every value of the
   handwriting zones set to AI on every sheet, plus the flagged values of zones set to Offline and of boxed-character
   fields (as the unsure pass asks them); never a value corrected on Results, a verified sheet or a sheet that could
   not be read. One request per sheet, byte for byte the request **Read with AI** sends (`handwriting.ZoneRequest`;
   `post_generate` is the ordinary request).
2. **Packing** (`src/generic/ai_batch.py` `prepare_batch`, the worker's `--hwEngine ai-batch --aiBatchDir`): the boxes
   are cut as the unsure pass cuts them (the straightening the run recorded is reused), each sheet is a line with key
   `s<number>`; a part (one Google job) holds at most 250 sheets (about 12 MB) and up to 4 parts upload side by side:
   one upload from the owner's PC runs at about 120 KB/s and four at once at about 400 KB/s (measured; 1,000 sheets as
   one 50 MB file took 6.5 minutes to upload). A part always fits in Tier 1's queue alone; a request over 18 MB is not
   sent. The manifest (what was asked of each sheet, its scan's fingerprint, the JSON keys, the run's `created`) is
   written last.
3. **The agent's batches** (`agent/ai_batches.py`): Google is asked every 2 minutes for each waiting batch (the owner's
   interval; `CHECK_EVERY`), and **Check now** asks at once. Steps are saved one by one in `.crator/ai-batch/state.json`
   (upload, create, check, download, merge); only the step holding the run's lock writes it, so a click never writes
   an older copy over a newer one (Check now is a signal, Cancel a mark file). Parts upload, and their jobs are created,
   up to 4 at a time. A job is named (and saved) before it is created; a creation whose answer never came (the
   connection dropped, CRATOR stopped) is looked up by its name at the next check, never created twice. Google's queue full (429) is not a failure:
   the part waits and is sent at a later check. An upload older than 40 hours is sent again. The runs whose batch is
   not finished are listed in the local data folder (`ai_batches.json`) and checked again at every start; the Results
   list never drops them.
4. **Answers**: the answer file is read by key (`ai_batch.read_answer_file`, `parse_answers`); sheets without a good
   answer (no line, an error line, no or unreadable JSON) and every sheet of a job that failed, expired, or whose
   answers Google had deleted are read at once with the same request, at the full price (the owner's choice;
   `realtime_answers`, each answer saved as it arrives so a stop never pays twice). The answers are laid over the
   offline readings with the unsure pass's rules (`handwriting.merge_ai_answer`), with what changed meanwhile: a value
   corrected keeps the correction, a sheet verified or whose scan was replaced keeps what it had. Merging twice gives
   the same readings (a stop between writing and noting it).
5. **Mobile numbers the readers disagree on**: where the offline reader was sure of a mobile number (a value of kind
   *Mobile number*, `fields.mobile_columns`) and AI reads another number, AI's number goes in the cell and the value
   is flagged `hw_disagree` ("AI and the offline reader read different numbers: offline read 7012345648"); the same
   number written another way (spaces, +91, a leading 0: `value_checks.mobile_digits`) is not a disagreement. For
   every AI reading (the batch and **Read with AI**). Evidence: on 1,000 MBDL001 sheets AI changed 13 mobile numbers
   the offline reader was sure of: 7 to a wrong number, 3 to the right one, 3 undecidable; on names, e-mail and
   WhatsApp it fixed 22 and spoiled 2 (ADR-050's run).
6. **Result files when AI is in**: a batch sent from the Process screen writes no result files at processing (the
   previous run's files in the folder are removed, so none stands in meanwhile); they are written, with every format
   the batch has, when the last answer is in, or when the batch is cancelled. A batch that cannot be sent (no key,
   nothing to ask) writes them at once. **Save result files** still gives the offline version early.
7. **SilverZone defaults** (owner: "set all the boxes to AI by default"; not to be ported): the Process screen reads
   offline first and sends every batch to Google when it is done (**When the batch is done: Google batch, half
   price**); **Unsure sheets now** and **Later, from Results** remain.
8. **A batch's name** (`runstore.set_label`, `POST /runs/label`; Process **Name (optional)**, Results **Rename…** and
   the pencil at the top of a batch): stored in `run.json` as `label`; the list shows it with the folder under it; the
   folder and the result files keep their names. The list keeps 200 results (was 60).

## Amendment, 9 November 2026 (afternoon): faster, and how far each batch is

The owner ran MBDL001 (2,726 sheets) and wrote: the screen still said "Sending 2,726 sheets to Google" after the
sheets were sent; "can we make this process any faster? the answers coming and the overlapping"; "there should be an
indicator ... how much is done and how much is left". A backup had been running during the morning's tests.

His batch's record: 11 parts; uploads at 1.15 MB/s (138 MB in 120 s); parts 1-4 were up at 45 s but started at Google
only at 130 s, after the last upload; Google answered within 1-4 minutes; the answers were laid over the readings one
part at a time, 8 seconds each (each part loaded and wrote the whole run); done in 7 minutes, nothing failed. Upload
speed with the line free: one upload 444 KB/s (http.client's 8 KB blocks), 1,056 KB/s with 1 MB blocks, four at once
1,241 KB/s, eight at once 1,062 KB/s.

Changes (`agent/ai_batches.py` `_send_parts`, `_check_parts`, `_merge_parts`; `gemini_batch.UPLOAD_BLOCK`,
`find_batches`; `ai_batch.part_counts`, `NOW_FILE`):

- uploads send 1 MB blocks; each part starts at Google as soon as its upload is done (a part is named and saved as
  `sending` first; one that got no answer is looked up by its name at the next check); still 4 at a time and 250
  sheets a part: four fill the owner's line and hold up best when it is busy (the morning, during the backup: one
  upload 127 KB/s, four 406 KB/s);
- Google is asked every 30 seconds while a part is new (`CHECK_FAST`, its first `FAST_FOR` half hour), then every 2
  minutes; parts are checked and their answers downloaded side by side; the answers of every part that is in are laid
  over the readings in one go (one load and one write of the run), and what Google did not answer is read at once in
  one go too;
- the screens say where the sheets are (`brief` `stages`: sent, read by Google, in, and the parts at each step): the
  Results list's AI column ("Sending · 7/11 parts at Google", "At Google · 1,800/2,726 read") with a bar, the review's
  strip a line of steps (Packed, Sent, Read by Google, In, Result files) with a bar, the Process screen's recent
  results "AI 45%"; the review shows AI's answers of each part as it comes in.

Found by repeating the tests: Windows refuses to replace a file another thread has open for reading at that instant
(the list of waiting batches while the checking thread read it; the readings while the Results screen reads them), so
a Check now could fail, or a batch stop with "Something went wrong": every replace in the batch code is now tried
again for up to about 5 seconds (`ai_batch.replace_file`; the Results list too).

Real batch, the same 1,000 MBDL001 sheets: all parts up and at Google in 34-41 s, done in 2 min 52 s (9 min 38 s in
the morning, during the backup); the same answers and cost ($0.2427).

## Consequences

- At batch price a sheet costs about 2.3 paise (measured ₹0.023; ADR-050's 4.6 paise halved), every sheet sent: 15
  lakh sheets about ₹34,000 (against ₹58,000-69,000 read at once), plus the few sheets Google does not answer at the
  full price. The answers come later: in the tests Google read 1,000 sheets in under 3 minutes; it promises a day.
- The pictures still have to go up: about 50 KB a sheet, so 15 lakh sheets are about 75 GB; at the owner's line (about
  1.2 MB/s with four uploads at once when nothing else uses it; 400 KB/s during a backup) about 17 hours of uploading
  in all, spread over the batches (reading at once sends the same bytes).
- A run's handwriting cannot be read again while its batch waits (409); its sheets can be reviewed and corrected.
- Processing the same folder again cancels its waiting batch at Google; a batch whose run changed under it is
  cancelled at its next check.
- Closing CRATOR never cancels a batch; Google keeps the answers 2 days, so CRATOR closed longer than that reads those
  sheets again at the full price.
- The `hw_disagree` flag adds about 13 values per 1,000 MBDL001 sheets to `Handwriting To Check`.

## Validation

- Tests: `tests/test_ai_batch.py` (a local stand-in for Google: queue full, a dropped line and an error line read now,
  a correction made while waiting, files written when in, Google's files deleted; expiry; cancel; a job adopted after
  a stop; no key and Try again; started twice; checks every interval without a click; processing again; every format
  rewritten; the selection rule; the disagreement rule and its idempotence; every spelling of state and answer file;
  answer-file parsing), `tests/test_handwriting_choice.py` (the Process choice: files held back and the name kept; no
  key writes files at once; an unknown choice refused), `tests/test_value_checks.py` (the sure mobile number AI read
  differently is now flagged), `web/tests/AiBatch.test.ts`.
- Real Google batches through the agent's code (isolated user data, the owner's key; 9 November 2026):
  - 20 MBDL001 sheets: uploaded, created, PENDING, RUNNING, answered in 4 min 10 s; every line matched by key; 1,536
    tokens in and 65 out a sheet (as an ordinary request), $0.0048; 79 of 80 values the same as the ordinary request's
    (one letter differs: AI is not exactly alike twice). Google's input file deleted after use; the job found again by
    its name (`GET batches`: `operations`, `metadata.displayName`).
  - 1,000 MBDL001 sheets (the sample of ADR-050, as one 50 MB part): upload 6 min 37 s, Google 2 min 43 s, download
    and merge 18 s; 1,000 of 1,000 answered; 1,534,331 tokens in, 67,838 out: $0.2427 (about ₹22.8, ₹0.023 a sheet).
    Scored against the eye verdicts: 3,772 values right, **34 wrong and not flagged** (41 with yesterday's pass, 35 with
    AI for every sheet read at once), 113 flagged, 81 not decidable; 3,964 of 4,000 values the same as AI for every
    sheet read at once. The readers-disagree flag fired 14 times: 8 where AI was wrong and the offline reading right, 3
    where AI was right, 3 undecidable.
  - Google's own errors, seen and handled: a deleted file is 403 PERMISSION_DENIED "... or it may not exist" (not a
    refused key: `GoogleError.gone`); creating a batch from it 404 NOT_FOUND "Requested entity was not found." (the
    file is uploaded again); an unknown batch name 400 "Could not parse the batch name".

## Related

`src/generic/ai_batch.py`, `src/generic/gemini_batch.py`, `agent/ai_batches.py`, `src/generic/handwriting.py`
(`ZoneRequest`, `post_generate`, `answer_values`, `merge_ai_answer`, `asked_zones`, `snapshot_aligner`),
`src/generic/handwriting_plan.py` (`batch_columns`), `src/generic/value_checks.py` (`mobile_digits`),
`src/generic/fields.py` (`mobile_columns`), `src/generic/runstore.py` (`hw_disagree`, `set_label`), `agent/api.py`
(`/runs/ai-batch`, `/runs/ai-batch/check`, `/runs/ai-batch/cancel`, `/ai-batches`, `/runs/label`), `agent/app.py`
(`aiAfter`, `runLabel`), `agent/registry.py`, `main.py`; web: `components/AiBatch.tsx`, `lib/aiBatch.ts`, the Results
and Process pages; Guide: Process (Read offline first, then send to AI; Name), Results (Google batch: AI at half price;
Name a batch; the list's AI column; row menu), Settings (cost), Reference (`hw_disagree`).
