---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-14
tags: [crator, decision/adr, handwriting, ai, offline-reader, email, silverzone]
---

# ADR-062: One doubtful letter of an e-mail address settled by the parent's name; AI's e-mail addresses tidied

- Status: built and tested in source on 14 November 2026 (branch `wp-g`, from `wp-a` at `4bb6f30`). The tidying
  (decision 2) is generic and ready to port; the letter rule (decision 1) after it has run in SilverZone (see
  "For the main CRATOR").
- Builds on [[Knowledge/CRATOR/05_Decisions/ADR-049 - E-mail and Mobile Check, Value Boxes, Whole List|ADR-049]]
  (value boxes, the e-mail check), [[Knowledge/CRATOR/05_Decisions/ADR-050 - Blank Boxes, Long Dash, AI Cost per Sheet|ADR-050]]
  and [[Knowledge/CRATOR/05_Decisions/ADR-051 - Google Batch, Readers Disagree, Batch Names|ADR-051]] (every value of a
  sheet from AI; the Google batch; `merge_ai_answer`), [[Knowledge/CRATOR/05_Decisions/ADR-059 - Handwriting Read Faster and on the Graphics Card|ADR-059]]
  (the graphics card gives the processor's readings).

## Context

Owner, 14 November 2026: in the contact box, the e-mail address often matches the parent's name; on one sheet a letter
of the address that could be read two ways was read the wrong way, though the name has the right letter. "Ai can take
reference from that, a little bit, but not sway by it ... There is a possibility that the email is a little different
from the name, because most of the emails are unavailable ... if this change makes it for the worse then leave it.
Perform tests." In his example the address also had a letter the name has not: copying the name would have been wrong.

The study (real data in the session scratchpad only):

- **Offline readings** of MBDL001, EBDL002, EBDL004 (7,117 sheets read): an e-mail address on 2,175; a word of the
  parent's name in it as it is on 799, differing only by look-alike letters on 141, by other small edits on 350,
  unrelated on 871. Every one of the 141 and the reader's candidates looked at: putting the name's letter in wherever
  the two differ by a look-alike pair helped 29 and spoiled 11 (mostly a misread name); limited to letters the offline
  reader itself hesitated on, it changed 67 values (38 right, 2 wrong, 23 wrong before and after), all of them values
  already flagged: the offline reader alone gains nothing that reaches the result files.
- **AI told to use the name** (paid test, owner's go; 397 sheets, each read twice with today's instructions and twice
  with a sentence added to the e-mail value's instructions, Google batch, Rs 39.85): the readings were the same twice
  in each arm, so every difference came from the wording; it changed 29 e-mail addresses: 6 better (2 through the
  name), 10 worse (7 of them silently), the rest undecidable or wrong both ways; it also changed 9 parents' names.
  **Rejected.**
- **Three readings agreeing** (decision 1), measured on every sheet of the three batches where it could act (1,370,
  read once more by AI, Rs 26.39): 7 changes, 7 right, none on 300+ control sheets (an address equal to the name,
  unrelated, or near it with other edits). With looser thresholds: 9 (0.02 / 0.95) and 11 (0.01 / 0.99), no wrong one,
  2 undecidable.
- **AI's e-mail answers** (1,507 held): about 9% hold a space (one address written with gaps, or continued on the line
  below) and go to the result files with it; the e-mail check ignores spaces. Misspelt gmail domains (gamil, gmial,
  g-mail ...) are kept as written in 48 answers and corrected by AI in about 8: AI is not consistent, and the offline
  reader already snaps such domains.

Paid tests in all: Rs 66.24 (owner's limit Rs 300).

## Decisions

### 1. A doubtful letter settled by another value (`src/generic/name_hint.py`)

- **Switched on per value in the template**: `outputs[].hintFrom` names the value that lends the hint (his template:
  `Email_ID_Handwritten` takes it from `Parent's_Name_Handwritten`). Kept only for a value of kind E-mail address with
  its own box (the offline reader reads it) in a zone set to AI that holds the lender (AI reads both in one request);
  anything else is dropped, never refused (`fields.normalize_zone` -> `name_hint.keep_hint_from`). The drawer offers
  it under the value's kind of text: **No letter from another value** / **Settle a doubtful letter from …**; renaming
  the lender keeps the link (`web/src/editor/HintFromField.tsx`).
- **The offline reader keeps the doubtful letters** of an e-mail value with `hintFrom`, and of no other value: a
  letter with look-alikes read below 0.90, and its look-alikes at least 0.05 sure at the frame where it was read best
  (`name_hint.letter_doubts`; `CharProbs`, a plain list to everything else). The reading gives such a value the
  reader's text kind `email_hint` (`name_hint.reader_charsets`, `HINTED_CHARSET`): the e-mail table, read and
  repaired as `email`, whose outputs (`HintedOutputs`) tell `handwriting_local.decode_merged` to keep them. They are
  kept in the row (`doubts: {column: {raw, at: [[index, letter, others]]}}`). A template without `hintFrom` reads,
  decodes and guards every line as before and records nothing new (WP-D's review, 14 November 2026: keeping them for
  every e-mail line had sent lines back from the graphics card for nothing).
- **The rule** (`name_hint.letter_from`, `settle`, run in `handwriting.merge_ai_answer` for the unsure pass and the
  Google batch): one letter of AI's e-mail is replaced by the name's when AI was sure of both readings; the name is one
  person (no `/`, `&`, `+`, `and`, comma); a word of the name of 5+ letters fits the part before the `@` in exactly one
  place with exactly one letter different and the rest equal; the two letters are a known look-alike pair (22 pairs,
  letters only); and the offline reader read AI's letter there (aligned by an edit alignment of the two readings) with
  the name's among its other letters. Never a letter added or dropped, a digit, a dot, or anything after the `@`; one
  change per value; a value corrected or a sheet verified is not asked, so never touched; merging twice gives the same
  row. Nothing happens when AI reads at once, with Offline only, or in the drawer's Test (no offline reading).
- **Every change is written down**: the row keeps `hints: {column: {by, at, was, now}}`; `load_run` and the overlay
  (`name_hint.notes`) add a sheet note, code `hw_hint`, *Letter settled by another value: Email_ID has "s" where AI read
  "c", as in Parent_Name*: in Review Notes, not a problem (`assemble.INFORMATION`), never in Handwriting To Check
  (a sheet note: no column). `assemble.OWN_COLUMN` (`pr_marked`) is what Review Notes leaves out (its own column says
  it), so INFORMATION no longer means "not in Review Notes" (`export.notes_for`; web `saveQueue.ts`, `fileColumns.ts`).
- **The graphics card records the processor's doubtful letters**: for a line of a value with `hintFrom`,
  `near_decision` also counts it near when a letter with look-alikes is within the card guard's eps of 0.90 (doubtful
  or not: a margin of its own, so it holds should 0.90 and the reader's own threshold, equal today and pinned by a
  test, ever part), when one of a doubtful letter's look-alikes is within eps of 0.05, or when two frames of the
  letter are about as sure (which frame is "best"). Such a line is read again on the processor (ADR-059).

### 2. AI's e-mail addresses tidied (`src/generic/value_checks.py`; owner: "Yes remove spaces, you can also clean the data. yes write gmail.com")

For every value of kind E-mail address read by AI, wherever AI's answer is laid over: AI as set in the template (at
once), the unsure pass, a Google batch (and its sheets read now), and the drawer's Test (`tidy_email`, `tidy_emails`):

- **Spaces** are taken out when what remains is one address in form with exactly one `@`; otherwise (two addresses,
  an address and a note, words) the value stays exactly as AI gave it and the check lists it as before.
- **Dots and dashes** are cut from the ends of the address.
- **A misspelt gmail domain** is written `gmail.com`: the offline reader's repair (`handwriting_local.fix_email`: the
  nearest known provider within max(1, its length / 4) edits) when that provider is gmail.com and only gmail.com
  (`gmail_domain`). Where the two differ: the offline reader snaps to any of its 14 providers and inserts the dot before
  the ending first; for AI's answers only gmail.com is a target, a domain with a digit is never changed (`85gmail.com`:
  the digits belong to the name), a known provider is never changed (`ymail.com`), nor `email.com`, `mail.com` or
  `gmx.com` (real providers one or two letters away), and gmail must be the single nearest provider. `PROVIDERS` is the
  offline reader's list, kept equal by a test.
- **AI's own reading is kept** beside the tidied (or settled) value: `aiRead: {column: as AI gave it}` in the row
  (`keep_ai_reading`); the sheet's detail on Results shows *As read by the AI: …* under the value
  (`/api/runs/sheet` `aiRead`; `ResultsPage.tsx`). A value asked again and laid over unchanged loses its entry.
- **Not done**, measured on the same answers: a comma read as a dot (1 answer, undecidable); keeping only the last
  `@` (4: 1 right, 1 wrong: two addresses joined into one valid-looking address, 1 no effect, 1 undecidable); an `@`
  put before a known domain (23: 9 right, 3 wrong silently, 10 no effect, 1 undecidable); other domains snapped (non-gmail
  providers, digits before `gmail` dropped twice, `yahoo.co.uk` made `.co.in`: 3 wrong, 4 undecidable on `email.com` /
  `mail.com`). Each made a right address wrong or was undecidable.

## Validation (real data only in the session scratchpad)

- **Replay of the paid answers** through the branch's own code (the 1,482 sheets with AI answers read offline by the
  branch with `hintFrom`, then every answer laid over with `merge_ai_answer`): exactly the 7 measured changes; merging
  twice gives the same rows; the rows read with and without `hintFrom` are identical but for `doubts` (1,482 of 1,482).
- **Tidying, on all 1,507 AI e-mail answers held**: 164 values change (spaces 127, gmail 25, both 8, ends 4), every one
  looked at against its scan in the study: none worse; 3 are still not addresses after it (an end cut, still listed).
  Unchanged as measured: two addresses with "OR", two `@`, `yahoo.co.uk`, `80gmail` / `31gmail`, `email.com` and
  `mail.com` domains (spaces before them taken out only), `yahoo!.com`, a comma. With the tidying on, the letter rule
  still makes exactly the same 7 changes.
- **The graphics card** (RTX 4060, DirectML, 4 readers), with the guard of ADR-059 item 32 (EPS 0.016, checks'
  limit 0.005; merged from `wp-d` 2ab6390), every sheet read on the card (none beside it, so two runs read the same
  lines): MBDL001 597 and EBDL004 607 sheets, 16,757 lines (EBDL002's 278 stay on the processor, the card pays off
  from 300).
  - **Without `hintFrom`**: `wp-d` 2ab6390, the branch with 2ab6390's `handwriting_local.py`, and the branch send back
    exactly the same lines (near 829 and 977, read again 1,906 and 2,240, on all three); the branch's rows are those
    of the branch with 2ab6390's reader byte for byte, and none holds `doubts`.
  - **With `hintFrom`**: every row read on the card is the processor's byte for byte, the doubtful letters too (966
    rows hold some); near 890 and 1,054, read again 2,037 and 2,396: about 7% more lines read again (24.7% of the lines
    -> 26.5%), paid only by a template that sets it. The rows differ from those read without `hintFrom` only in
    `doubts`. The new margins follow ADR-059's rule (a decision is at least EPS from its threshold; a value moves by
    less than EPS / 2): a letter with look-alikes against 0.90 and a look-alike against 0.05 are one value each, the
    two best frames of a letter are two.
  - Before WP-D's review the doubtful letters were worked out for every e-mail line, and a template without
    `hintFrom` paid for them too (WP-D's 448 sheets: lines read again 18.09% -> 18.48%). Recording every other letter
    instead of the look-alikes only had cost about 20% (measured at EPS 0.01), so only look-alikes are kept: the rule
    uses no other.
- **Size**: 90 bytes of `doubts` a row on these e-mail-heavy sheets (1,187 of 1,482 rows hold some, 112 bytes each);
  for 1 lakh sheets of the owner's kind (an e-mail on 31% of sheets, doubts on 80% of those): about 2.8 MB.
- **Without `hintFrom`** (the three batches whole, 7,138 sheets, the template the launch readings were made with, 4
  reader processes): `handwriting.jsonl` byte for byte the launch reading on all three; the result files written from
  the same records (bubble reading plus that handwriting) by launch (`97f0290`), by the base (`4bb6f30`) and by the
  branch: CSV byte for byte, the Excel workbook's parts byte for byte (its document properties hold the time it was
  written), 2,727 + 1,986 + 2,425 rows.
- **Tests**: `tests/test_name_hint.py` (51: the template rule; every guard on invented names; settle and merge,
  twice the same; a generated test of 4,000 random names and addresses: the output differs from the input in at most
  one position before the `@`, by a look-alike pair, case kept; notes in Review Notes, status OK, not in Handwriting To
  Check, overlay = load_run, the Results index = load_run (`aiRead` and the note); the Google batch packs `hints` and
  its merge settles; the unsure pass end to end with a stand-in for AI, its result files and the sheet's `aiRead`; the
  reading gives the reader the hinted values only with `hintFrom`; the reader's doubtful letters, the guard (the
  doubtful decision guarded with LOW_CONFIDENCE moved; 0.90 pinned equal to it), a plain e-mail line decoded and
  guarded as before, a trip between processes, two lines; the fake card with and without noise, and with every frame
  of every batch moved by 0.0079 with no batch checked, records exactly the processor's rows, doubts included, while
  moved by 0.03 it is seen to differ), `tests/test_email_tidy.py`
  (66: spaces, ends, gmail.com and every case that must not change; the providers equal the offline reader's; AI's
  reading kept and dropped; the merge; the record; AI at once and the drawer's Test alike), `web/tests/NameHint.test.ts`.
- **Headless UI** (private agent, port 5821, AI blocked): the drawer list, save without and with it, the rename; Results:
  status OK, the note among the reasons and in Review Notes, Handwriting To Check blank, the e-mail cell not marked,
  *As read by the AI* under the e-mail and not under a value AI gave as it is: 20 checks.

## Consequences

- With `hintFrom` set, about 1 e-mail address per 1,000 sheets of the owner's kind is corrected with no AI cost; each
  correction is in Review Notes. Rows with `doubts` grow by about 110 bytes.
- AI's e-mail addresses with spaces (about 9% of them) and misspelt gmail domains go to the result files as working
  addresses; the e-mail check then flags fewer of them, and the Results screen still shows what AI gave.
- On the card, lines of an e-mail value with `hintFrom` near the new thresholds are read again on the processor: a
  little less card speed, no reading changed. Without `hintFrom` the card reads again exactly what it read before.
- Not done: the WhatsApp username (free text, unchecked) and the mobile number (digits, its own disagreement flag) take
  no hint.

## Related

`src/generic/name_hint.py`, `value_checks.py` (`tidy_email`, `gmail_domain`, `keep_ai_reading`), `fields.py`
(`hintFrom`, `email_columns`), `handwriting_local.py` (`decode_merged`, `near_decision`, `assemble_rows`),
`handwriting.py` (`merge_ai_answer`, `LocalZoneReader` `hinted`, the reading's rows, AI at once), `ai_batch.py` (manifest `hints`, `email`),
`review.py` (the drawer's Test), `runstore.py` / `overlay.py` (the note, `aiRead`), `assemble.py` (`hw_hint`,
`OWN_COLUMN`), `export.py` (`notes_for`), `agent/api.py` (`/api/runs/sheet`); web `editor/HintFromField.tsx`,
`editor/Inspector.tsx`, `pages/ResultsPage.tsx`, `lib/saveQueue.ts`, `lib/fileColumns.ts`; Guide: drawer (Kind of text
and the e-mail check; A doubtful letter of the e-mail address from another value), Results (the field editor),
Reference (issue codes). His template: `set_hint_from.py` for the integration step (dry run with the diff; a backup is
required to write).

## For the main CRATOR

- **Port now** (generic: any template's value of kind E-mail address read by AI): decision 2 whole: `tidy_email` and
  its parts, applied where AI's answer is laid over (AI at once, the unsure-AI pass, the drawer's Test; the Google
  batch is SilverZone only), `aiRead` in the row and *As read by the AI* on Results, with its tests. Also the split of
  `INFORMATION` and `OWN_COLUMN` (behaviour unchanged without new notes).
- **Port later**, after it has run in SilverZone for some weeks: decision 1 (`hintFrom`, the doubtful letters, the rule
  and its note, the card guard's two lines). In the main CRATOR any template may name, for an e-mail value with its own
  box, another value of the same AI zone as its lender; the drawer offers it only there.
