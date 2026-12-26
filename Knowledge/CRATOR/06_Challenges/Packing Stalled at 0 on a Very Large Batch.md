---
type: challenge
status: open
platforms: [windows]
last_verified: 2026-12-26
tags: [crator, challenge, silverzone, google-batch, large-runs, performance]
---

# Challenge: Google batch packing goes back to 0 on a batch of 2,81,180 sheets

- Status: **open.** Two faults proven by running the packer and two found by reading the source (26 December 2026); what
  sends the office PC back to 0 is **not yet confirmed** (waiting for the check below). The fix is being written on branch `wp-pk` (worktree
  `D:\AI_Models\OMR_SILVERZONE\wt\pk`); nothing is merged, built or published.
- Platforms: Windows, SilverZone edition (the Google batch is not in the main CRATOR).
- First seen: 26 December 2026, office PC `the office PC` (32 GB RAM, about 35 GB commit limit in November, 16
  threads, installed CRATOR).

## Symptom and impact

The owner: "the PC worked whole day but the packing is still 0". His photo of Results: `Packing 0/280,918. The sheets
are being packed for Google's batch.` and `281,180 scans moved: 280,918 to Processed_files, 262 to Error_files.`

- The sheets are read and the record is in place; only the AI check has not begun. Nothing was sent to Google, so
  nothing was paid.
- `0/280,918` is printed by `src/generic/ai_batch.py` `prepare_batch` after the record is loaded and the sheets are
  chosen: the stall is after that and before the first sheet is packed.
- The largest batch before it was 1,27,274 sheets.

## What the office PC's report says (26 December 2026, 20:18 IST): read this first

Version 2.8.0; 32 GB RAM, commit limit 40.4 GB; the scans and the batch are on D:, a hard disk.

| Time (IST) | What happened | Known from |
|---|---|---|
| 05:27-05:40 | the record and files in place, packing begins | file times, `state.json` |
| 05:40-07:14 | all scans moved | `moves` |
| 10:34 | the PC went down unexpectedly (power or crash) | Windows events 41, 6008 |
| 11:19 | CRATOR started: packing again from 0 | process start |
| 19:09 | "Packing the sheets for Google stopped with an error", after the bar had filled | `CRATOR.log` |
| 19:14 | Try again: the packed parts deleted, from 0 | `CRATOR.log` |
| 20:18 | **7,751 of 7,751 sheets failed**, no packed part on disk, about 2 sheets a second | `pack.log` |

- **Now:** the scans are not where the move put them (inference, strong: each sheet costs one full reading of the 12
  other batches' plans, which `Locations.find` does only when the scan is not at its new place; reproduced here, 6.2 s a
  sheet with 6 batches, answer "not available"). At this speed a whole pass takes about 36 hours; the pass before took
  under 8, so the scans were most likely still there then. Where they are is being asked
  (`Downloads\CRATOR find scans.ps1`, read only).
- **19:09:** memory is the likely cause, not proven (`pack.log` was overwritten): the packer holds 11.55 GB before it
  keeps any picture, about 14 GB more by the end, with 9.1 GB of the limit free.
- **5. Closing CRATOR does not end the packer** (read in source): `/shutdown` stops the runs and jobs, not the AI batch's
  worker. An unseen packer goes on, and after 20 minutes a new CRATOR can pack into the same files. **Cancel** on the
  batch ends it (and writes the result files as read offline).

- **The scans, 20:29 IST (confirmed):** `D:\Crator_OMR_Wrk\2_output\Processed files (Archive)` holds nothing but
  CRATOR's marker file; of 743 scans looked at in all 181 folders, none is there or in the scans folder. Who emptied it,
  and when, is not known. A folder `DBDL021` with 436 files is in `Z:\ZTemp Taken Folder\Computer 6` (last changed 26
  December, 00:58): probably the same scans, **not proven**. The folders in `Documents\Compressed Files` are CRATOR's
  smaller JPG copies: never put those in place of the scans.
- **Putting them back:** `Downloads\CRATOR put scans back.ps1` compares every scan with the move's plan (name, size, time;
  SHA-256 of three scans a folder) and, with `-Copy`, copies them to where the move put them. It never moves, deletes or
  overwrites, and refuses while the batch is packing, when one scan is missing or different, or without room on D:. Tried
  on made-up batches; not yet run on the office PC. The scans keep their size and time, so CRATOR knows them again.
- **Rule for the office:** the processed scans of a batch stay where CRATOR put them until Results says AI's answers are
  in and the files are written. Only then may they be archived.

Advice given: Cancel this packing (it packs nothing), find the scans and put them back in the same folder only after
that (else the sheets already failed are left out and the rest is sent), and send to AI again only with the fixed version.

## The scans were cut and pasted: links instead of a transfer (26 December 2026, 21:30 IST)

The owner's words: the "taken" data was cut from the Google Drive folder and pasted to the NAS; the transfer needs 9
hours and is to be cancelled. So the scans are divided, also inside one bundle folder:

- cut from: `D:\Google Drive\Computer 1 ... 6\Taken\<bundle folder>\` (same drive as the place CRATOR looks in);
- pasted to: `Z:\ZTemp Taken Folder\Computer 1 ... 6\<bundle folder>\` (the NAS).

`Downloads\CRATOR link scans.cmd` (owner's PC; to be copied to the office PC, double-click) replaces "put scans back".
It copies nothing: for each of the 2,80,918 scans of `moves\plan.jsonl` it finds the file in those 12 folders (then, only
for what is missing, in the whole of `D:\Google Drive`, the NAS folder and `D:\Crator_OMR_Wrk`, or a folder dropped onto
it) and makes a link at `Processed files (Archive)\<folder>\<file>`:

- on D: a hard link (no administrator, no space; stays good if the original is moved or deleted later);
- on the NAS a symbolic link to its network path (one administrator's Yes; if refused, it offers to copy only those).

A file counts only with the same name and size and the same time (two of each folder also by content), else by SHA-256;
CRATOR's smaller copies (`Compressed Files`) are never used. It refuses while the batch is still being packed or the
transfer is not cancelled. It ends with "ALL ... SCANS ARE IN PLACE" or the missing names; it can be run again.

Tried on this PC: five small divided batches (cut-off file, missing file, still packing, second run), and 21,816 sheets
divided between two places: linked in 15 s, then the real 2.8.0 packer packed 21,808 of 21,808. Not tried: symbolic links
made by an administrator, a real NAS, the office PC.

It does not start the packing: that is a paid action (about Rs 8,150), confirmed in Results. 2.8.0 can fail again near the end
(the memory), and leaves out scans it cannot open for a moment (a NAS that drops) without stopping; the fix stops
with words and goes on. 2.8.0's packed parts are not reused by the fix.

**Run on the office PC, 26 December 2026, 21:26 IST** (transfer cancelled, by the owner's answer in the tool). Of 2,80,918
scans: 2,78,012 on D: (`Google Drive\Computer 1\Taken` 78,335, `Computer 2` 81,921, `Computer 3` 1,17,756), 2,898 only on
the NAS (`Computer 6`, 3 bundle folders, 2.8 GB), 8 not found after searching all of `D:\Google Drive`, the NAS folder
and `D:\Crator_OMR_Wrk`. 362 compared by content, none rejected. RESULT: 2,80,910 of 2,80,918 in place: 2,78,012 hard links on D:, 2,898 symbolic links to the NAS (none refused).

**The 8 missing scans are all in MBDL120.** The owner's decision: use CRATOR's own smaller copies for these 8
(`%USERPROFILE%\Documents\Compressed Files\2026.12.26`), low quality accepted. `Downloads\CRATOR add missing
scans.cmd` copies only the names in `CRATOR_missing_scans.txt` to their places, unless a full-size file of the same name is
in one of the Computer folders (it then says so and leaves that one out). The copies are 573 x 810 pixels. Tried here on 8 of
21,816 sheets: all 8 packed; the handwriting is softer but readable. Their answers were read from the full-size scans and do not
change; their correction window is not sent to AI (the scan is not the recorded one), so the local check's Correction
stays. The link tool, run again after this, still names these 8 as missing (another size): expected.

**21:40 IST: every scan of the batch is in place.** The tool's report names the 8 (`MBDL120/MBDL1201245.tif` to `...1252.tif`)
as "already there" (a second run, or put there before it; not known which). The owner: Google balance is above Rs 8,150,
Sleep is off, the NAS stays connected. Only the fixed version is waited for.

**The owner's go (26 December 2026, evening): "Yes"** to build, sign and publish the fixed version once it passes the final
check. For this version only; the next signing needs a new yes. After that, on the office PC: the 8 scans added, update
CRATOR, Results > the batch > Send to AI in a Google batch, once (the paid step, confirmed there by the owner).

**Found while fixing (in 2.8.0 too): paid answers can be dropped.** When Google's answers come back, `merge_answers` skips
every sheet whose scan cannot be found at that moment, so a NAS that is away then loses answers already paid for. Decided
for `wp-pk`: an answer is kept when no scan can be reached and the record still has the fingerprint that was packed; a
different scan at that place is skipped as before. A scan that cannot be reached (network error) while packing stops the
packing with words; Try again goes on.

State of `wp-pk` at 21:30 IST: seven commits (up to 3d96813) read by the main session, no fault found by reading; the two
changes above, the full suite and the final report are still to come. Not merged, not built.

**Until "AI's answers are in", nobody moves, renames or deletes the scans on `D:\Google Drive` or the NAS.**

## Update, 26 December 2026 (evening): it starts over, it is not frozen

The office PC runs 2.8.0. The office user: the packing "had filled once", took 7-8 hours, "and then it came back to
zero". When the owner logged in again it was moving: 6,095/280,918. So about 10 sheets a second there.

3. **Packing has no save point** (read in source). `prepare_batch` deletes every part and begins at 0, and
   `ai_batches._repack` runs it after any stop of CRATOR (sign-out, Windows restart, closing it, a crash) and after an
   error followed by **Try again**. All the hours of packing are lost.
4. **A silent way back to 0** (read in source, not seen happening): when the finished packing's manifest cannot be read
   at that instant (`StateUnread` in `_pack`), the state stays "packing" and everything is packed again.

After the bar is full, the correction windows (about 21,600 here) are packed with no progress shown, so CRATOR looks
stopped when it is not. What caused the reset is to be read from the check (CRATOR's logs, Windows' restarts,
sign-outs, crashes and memory events of 3 days).

## What is proven (real packer, 21,816 sheets made from hard links, this PC, 26 December 2026)

| Scans | Older batches of the same scans folder | Packed |
|---|---|---|
| moved | 0 | 21,808 in 49 s |
| moved | 6 (1,00,000 sheets each) | 21,808 in 49 s |
| where they were read | 3 | about 17,500 in 50 s |
| where they were read | 6 | **92 in 50 s** |

1. **Look-up of the scans.** For a sheet that is not in its own batch's move plan, `sheet_files.Locations.find` asks
   every other batch that moved scans out of the same folder (`_left_elsewhere`). Only `CACHED_BATCHES` = 4 are kept in
   memory, so with more than 4 every sheet reads the others' whole plans from disk again, in 23 threads.
2. **Memory.** `prepare_batch` keeps every packed request until the end (about 50 KB a sheet: about 14 GB at 2.8 lakh),
   on top of about 9 GB for the record and a further peak of about 5 GB while `recorded_matrices` reads it again.
   Extrapolated from 8,000 and 24,000 sheets of a November record; not measured at 2.8 lakh.

## Not explained yet

(Written before the update above.) In the photo the scans had already been moved, and a moved batch packs at full speed here. So fault 1 explains the
office PC only if the packing was caught before the move was planned; fault 2 grows as sheets are packed, so by itself
it does not explain a 0. Do not write either down as the cause before the office PC's report is read.

Ruled out: 2,80,918 queued tasks by themselves (3.7 s).

## The check on the office PC

`Downloads\CRATOR packing check.ps1` on the owner's PC (read only; writes `CRATOR_check.txt` on the Desktop and copies
it): memory and paging, the packing process (processor, memory, bytes read in 10 s), `pack.log`, `state.json`, the
move's record, the earlier batches of the scans folder, `CRATOR.log`. How to read it:

- `ai-batch` process reading many MB in 10 s, more than 4 earlier moves from the same folder, no `moves\plan.jsonl`:
  fault 1.
- Free memory near 0 and many pages read back from disk: fault 2 (memory).
- No `ai-batch` process: the packing is not running; see `pack.log` and `CRATOR.log`.
- What sent it back to 0: Windows events 1074, 6006, 6008, 41 (restart or power), 7002 (sign-out), 2004 (memory ran
  out), 1000 (a program crashed); in CRATOR's logs "Packing a Google batch failed" and `POST /api/runs/ai-batch/check`
  (Try again).

## What not to do meanwhile

(For a packing that works; the present one is to be cancelled, see the report above.) Do not process the folder again (hours of reading, for nothing) and do not forget the batch. Do not sign out of
Windows, restart the PC or close CRATOR while it packs: the packing then starts again from 0 (the reading is kept and
nothing is paid twice, but the hours of packing are lost). Leaving the remote desktop by closing its window is fine.

## Fixed in 2.8.1

- **Root cause:** the packing kept nothing between starts and held everything in memory, so a crash, an error or Try again each cost
  the whole day; once the scans were taken away, every sheet read the lists of all other batches (6.2 s with 6 of them) before it
  failed. What ended it at 19:09 is not proven (its log was written over); memory is likely.
- **Fix:** [[Knowledge/CRATOR/05_Decisions/ADR-074 - Packing Goes On, Little Memory, Says Why It Stops|ADR-074]]. Its first packing of this batch starts from the first sheet: 2.8.0 kept no record.
- **Rule for the office:** the scans, or the links to them, stay where they are until Results says AI's answers are in.

- **Left for the next round:** the screens do not show "Looking through the batch" or "Waiting for the scans" while it packs; "Check now"
  in the very moment a batch finishes leaves a hidden "checking" flag on (the same in 2.8.0: files written, nothing sent twice, no
  screen shows it): clear it when a batch leaves the list; the timing test of the reader's growth.

## Where it stands (26 December 2026, 22:30 IST)

- [x] All 2,80,918 scans are in place on the office PC: links (2,78,012 on D:, 2,898 to the NAS) and 8 smaller copies in MBDL120.
- [x] 2.8.1 published 22:23 IST; the repository is public, as the office PC's update needs.
- [ ] Office PC: Check for updates, Update to v2.8.1.
- [ ] Results, the batch, Send to AI in a Google batch, once (about ₹8,150; the owner confirmed the balance). When the strip already says
  it packs, nothing is clicked: it goes on by itself.
- [ ] Do not update CRATOR while it packs (a new version packs from the first sheet).
- [ ] After "AI's answers are in": use the result files written then. Ask before the scans are archived: many are links.

## Next steps (written before the fix)

1. Read the office PC's report; write the cause here.
2. Review `wp-pk` (now also: a packing cut short continues from what is packed; no silent packing again; progress for
   the windows): old against new packing equal line for line, a packing at 2.8 lakh rows, the steps after the packing
   (about 1,150 to 1,400 Google jobs), the full suite.
3. The owner's go for the build, the signing and the publishing of the next version; then the office PC updates and the
   packing resumes on the batch already read.
4. Before it is sent: Google's prepaid balance. At the measured ₹0.029 a sheet (December 2026) this batch costs about
   ₹8,150.

## Related

`src/generic/ai_batch.py`, `src/generic/sheet_files.py`, `src/generic/handwriting.py` (`recorded_matrices`),
`agent/ai_batches.py`; [[Knowledge/CRATOR/05_Decisions/ADR-051 - Google Batch, Readers Disagree, Batch Names|ADR-051]],
[[Knowledge/CRATOR/05_Decisions/ADR-056 - Large Runs - Start at Once, Finish in Steps|ADR-056]],
[[Knowledge/CRATOR/05_Decisions/ADR-057 - Scans Moved to Processed_files and Error_files, Sheet Count in File Names|ADR-057]].
