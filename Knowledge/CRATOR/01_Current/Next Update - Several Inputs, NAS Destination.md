---
type: status
status: planned
platforms: [windows]
last_verified: 2026-12-26
tags: [crator, status/planned, silverzone, process, output, network, large-runs]
---

# Next update: several inputs, and a destination on the NAS that may disconnect

**Noted only (26 December 2026). Nothing is started.** The owner: "Don't start this now, note it down", and "If this
update clashes with any of our rules, or you have any question, please ask us first". Do not begin before the questions
below are answered and the owner says go. It comes after 2.8.1.

## The owner's words

1. "Add the option to allow multiple input."
2. "The final destination drive might be in the NAS and it might disconnect due to internet disconnection, So recognize
   when this happens and make a backup for it, So it may be able to continue from where it left off."

Why: on 26 December 2026 the scans of one batch lay in the folders of several computers
(`Google Drive\Computer N\Taken\<bundle>` and `<NAS>\Computer N\<bundle>`), see
[[Knowledge/CRATOR/06_Challenges/Packing Stalled at 0 on a Very Large Batch|the challenge note]].

## 1. Several input folders

**Today:** one scans folder a run. The run record holds one `inputDir`; a sheet's `rel` path below it is its key in the
record, the readings and the Google batch.

**Where it meets a rule**

| Rule today | What it means here |
|---|---|
| A batch is named after the bundles directly in its scans folder ([[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process\|ADR-054]]) | One batch of many folders gets a very long name; the path of `Batches\<batch>` must stay under 180 characters |
| "A bundle given twice counts once" (ADR-054) | The same bundle in two computers' folders would merge silently, and sheets of the same name would collide in the record, Processed_files and Compressed Files |
| Scans move to `<scans>/Processed_files` and `<scans>/Error_files`, at the same place below the folder ([[Knowledge/CRATOR/05_Decisions/ADR-057 - Scans Moved to Processed_files and Error_files, Sheet Count in File Names\|ADR-057]]) | With several inputs: each input's own, or one common place that keeps the computer's name |
| One window at a time for a scans folder (ADR-057) | Holds for every folder of the list, checked together before Start |

**Questions for the owner**

- Q1. One batch for all the chosen folders, or a batch for each folder, run one after the other? (Suggested: a batch for each
  folder, in a queue: a fault then costs one folder, and names stay short.)
- Q2. The same bundle in two folders: stop before Start and name both? (Suggested: yes, never merge silently.)
- Q3. Processed_files and Error_files: in each input folder, or one common place? (Suggested: in each input folder.)

## 2. The destination on the NAS disconnects

**Today**

- The record is written in the output folder (`Batches\<batch>\.crator.new`, `sheets.partial.jsonl`) and takes its place at the end.
  What a reading does when that drive goes away in the middle has not been tested: test it first.
- A reading that is stopped or crashes starts again from its first sheet: keeping what was read is an open decision since October
  (E5 in [[Knowledge/CRATOR/06_Challenges/Inspection 2026-10-24 Findings|Inspection findings]]; "must cost no speed").
- The move of the scans stops after 20 device errors in a row, keeps what moved, and goes on with Try again or at the next start
  (ADR-057).
- From 2.8.1 the packing for Google waits a minute for scans that are out of reach, stops with words and goes on from there (ADR-074).
  That is about scans, not about the output folder.

**Where it meets a rule**

| Rule today | What it means here |
|---|---|
| "Each file is in one place"; a scan leaves its old place only after its copy was compared (ADR-057) | A backup of the scans would be a second copy. Not needed: until the copy on the NAS is checked, the scan is still in the input folder |
| Space | A batch like today's holds about 270 GB of scans (2.8 GB for 2,898); the office PC's disks had less than 200 GB free each |
| Lists of a batch (SQLite) are never kept on a network folder (ADR-056) | Stays so |
| One writer for a batch, by a lock file in its folder (ADR-056) | A lock on the NAS is lost when it disconnects: it must be taken again, and the batch checked, before writing goes on |
| Real student data only where it is needed | A backup on the PC must be removed when it is no longer needed |

**Questions for the owner**

- Q4. "Final destination": the output folder with the result files, the folder for the processed scans, or both? And the backup: the results and
  CRATOR's record only (small), kept on the PC's own disk? (Suggested: both destinations are watched; the backup holds the results
  and the record, never the scans.)
- Q5. May the PC's copy be deleted by itself once everything on the NAS has been checked? (Suggested: yes.)
- Q6. Should a reading also go on after a power cut or a crash of the PC, not only after a disconnection? It needs the same work (E5).
  (Suggested: yes.)

## Must hold when it is built

- Never "the file is missing" for a drive that is only out of reach (ADR-074: Windows says which).
- Nothing written twice, nothing overwritten on the NAS that is not proven to be this batch's own.
- No loss of reading speed without the owner's word; measured on a batch of 2.8 lakh rows.
- What the screen says in plain words: disconnected, working on the PC's own copy, connected again, copied and checked.
- Tested with a real network folder that is cut off in the middle, not only with Windows' error numbers.

For the main CRATOR: `Update_this.md`, items 53 and 54 (planned).
