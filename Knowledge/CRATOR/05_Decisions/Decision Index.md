---
type: map
status: current
platforms: [shared, windows, macos]
last_verified: 2026-11-15
tags: [crator, map/decisions]
---

# Decision index

- [[Knowledge/CRATOR/05_Decisions/ADR-001 - Local Browser UI and Loopback Agent|ADR-001 — Local browser UI and loopback agent]]
- [[Knowledge/CRATOR/05_Decisions/ADR-002 - Single Main OMR Template|ADR-002 — Single Main OMR template]] (superseded by ADR-011)
- [[Knowledge/CRATOR/05_Decisions/ADR-003 - Independent OMR and Gemini Processes|ADR-003 — Independent OMR and Gemini processes]]
- [[Knowledge/CRATOR/05_Decisions/ADR-004 - Runtime CPU Budget|ADR-004 — Runtime CPU budget]]
- [[Knowledge/CRATOR/05_Decisions/ADR-005 - Platform Credential Policy|ADR-005 — Platform credential policy]]
- [[Knowledge/CRATOR/05_Decisions/ADR-006 - Manifest Based Windows Updates|ADR-006 — Manifest-based Windows updates]]
- [[Knowledge/CRATOR/05_Decisions/ADR-007 - Assisted macOS Updates|ADR-007 — Assisted macOS updates]]
- [[Knowledge/CRATOR/05_Decisions/ADR-008 - Lazy Matplotlib Loading|ADR-008 — Lazy Matplotlib loading]]
- [[Knowledge/CRATOR/05_Decisions/ADR-009 - Platform Specific Access Export|ADR-009 — Platform-specific Access export]]
- [[Knowledge/CRATOR/05_Decisions/ADR-010 - Progress First UI and On Demand Logs|ADR-010 — Progress-first UI and on-demand logs]]
- [[Knowledge/CRATOR/05_Decisions/ADR-011 - Generic Template Model and Library|ADR-011 — Generic template model and library]]
- [[Knowledge/CRATOR/05_Decisions/ADR-012 - Hybrid Process and Thread Runner|ADR-012 — Hybrid process × thread runner]]
- [[Knowledge/CRATOR/05_Decisions/ADR-013 - Zone Codes and ICR|ADR-013 — Zone codes (barcode/QR) and ICR]]
- [[Knowledge/CRATOR/05_Decisions/ADR-014 - Run Record and Output Contract|ADR-014 — Run record and output contract]]
- [[Knowledge/CRATOR/05_Decisions/ADR-015 - Template Drawer Vision|ADR-015 — Template drawer vision]]
- [[Knowledge/CRATOR/05_Decisions/ADR-016 - Post Run Evaluation|ADR-016 — Post-run evaluation]]
- [[Knowledge/CRATOR/05_Decisions/ADR-017 - Sheet Designer and Printing|ADR-017 — Sheet designer and printing]]
- [[Knowledge/CRATOR/05_Decisions/ADR-018 - Sample Sheet Calibration|ADR-018 — Calibration on sample sheets]]
- [[Knowledge/CRATOR/05_Decisions/ADR-019 - Light Marks Setting|ADR-019 — Light marks setting]]
- [[Knowledge/CRATOR/05_Decisions/ADR-020 - In-app Guide|ADR-020 — In-app Guide]]
- [[Knowledge/CRATOR/05_Decisions/ADR-021 - Checked Sheets|ADR-021 — Checked sheets]]
- [[Knowledge/CRATOR/05_Decisions/ADR-022 - Boxed ICR Review Rule|ADR-022 — Boxed ICR review rule and expected values]]
- [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023 — Offline-first handwriting, AI optional]]
- [[Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine|ADR-024 — CRATOR's own sheet engine]]
- [[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025 — Licensing and demo]]
- [[Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check|ADR-026 — Release build and tamper check]]
- [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027 — Ink is counted only inside the printed ring]] (amends ADR-019)
- [[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo|ADR-028 — Self-serve free demo, no demo request form]] (amends ADR-025)
- [[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline|ADR-029 — Lifetime licence: activate once, then no internet]] (amends ADR-025)
- [[Knowledge/CRATOR/05_Decisions/ADR-030 - Second Mark Setting|ADR-030 — Second mark setting (Ignore it / Flag if strong / Always flag)]]
- [[Knowledge/CRATOR/05_Decisions/ADR-031 - Demo Contact Details|ADR-031 — The free demo asks for contact details; GST and billing optional]] (amends ADR-028)
- [[Knowledge/CRATOR/05_Decisions/ADR-032 - macOS 2.0 Build and Release|ADR-032 — macOS 2.0: Nuitka payload, native launcher, owner-signed release]] (supersedes the 1.1 PyInstaller Mac build)
- [[Knowledge/CRATOR/05_Decisions/ADR-033 - OpenCV Without FFmpeg on macOS|ADR-033 — The Mac app uses OpenCV built without FFmpeg]]
- [[Knowledge/CRATOR/05_Decisions/ADR-034 - Centre Look for One- and Two-bubble Questions|ADR-034 — A filled one- or two-bubble question is read from its centre, and flagged]] (builds on ADR-027)
- [[Knowledge/CRATOR/05_Decisions/ADR-035 - Wrong Marker Frames Refused or Flagged|ADR-035 — A sheet lined up by wrong corner marks is refused, or flagged when unsure]]
- [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036: Cashfree checkout and automatic GST invoices, built and closed until the owner opens them]] (amends the Launch Plan's Razorpay phase 9)
- [[Knowledge/CRATOR/05_Decisions/ADR-037 - Frozen Windows Launcher|ADR-037: The Windows launcher is frozen; a changed launcher ships only on purpose]] (builds on ADR-006 and ADR-026)
- [[Knowledge/CRATOR/05_Decisions/ADR-038 - Marker Size Hint per Batch|ADR-038: Each batch tries its own marker size first]] (builds on ADR-024)
- [[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039: The in-house (SilverZone) edition is a separate project: no licence, own update feed, Error column]]
- [[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040: Second mark "Decide": the team's marking policy answers every question]] (builds on ADR-030)
- [[Knowledge/CRATOR/05_Decisions/ADR-041 - Marker Repair and Upright Crop Check|ADR-041: A corner matched on a filled bubble is repaired; upright sheets with many vertical lines pass the crop check]] (builds on ADR-024, ADR-035)
- [[Knowledge/CRATOR/05_Decisions/ADR-042 - AI Key in Settings and Unsure-only AI|ADR-042: The AI key is pasted where it is needed; instructions for AI; only unsure sheets go to AI]] (builds on ADR-023)
- [[Knowledge/CRATOR/05_Decisions/ADR-043 - Empty Printed Box and Keyboard Review|ADR-043: An empty printed box is blank in a taller zone; the Layers can be put in any order; review with Enter]] (builds on ADR-023, ADR-042)
- [[Knowledge/CRATOR/05_Decisions/ADR-044 - Intelligence Switch|ADR-044: Both readings of every Decide sheet; an Intelligence switch on Results; "normal|intelligent" cells]] (builds on ADR-040; SilverZone only; amended 4 November 2026: one reading per result file, on at first, Save readings)
- [[Knowledge/CRATOR/05_Decisions/ADR-045 - Field Review Flag and Unclear-mark Sensitivity 10|ADR-045: "Flag for review" on a bubble block; Unclear-mark sensitivity 10; plain words for both reading settings]] (builds on ADR-019; default 10 withdrawn the same evening)
- [[Knowledge/CRATOR/05_Decisions/ADR-046 - Reading Inside the Printed Circle|ADR-046: Drawer templates read inside the printed circle; faint and doubtful marks are shown; alike blank questions are never unclear]] (builds on ADR-019, ADR-040, ADR-044; decision 4 superseded by ADR-047)
- [[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047: Decide writes doubt into the answer (BC) for the ERP; a cross counts]] (SilverZone only; supersedes ADR-046 decision 4 and ADR-040's cross rule; itself superseded by ADR-048)
- [[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048: Decide gives final answers without review; a doubtful mark is judged by its pencil lines (the smear test)]] (SilverZone only; supersedes ADR-047 decisions 1, 2 and 5)
- [[Knowledge/CRATOR/05_Decisions/ADR-049 - E-mail and Mobile Check, Value Boxes, Whole List|ADR-049: An e-mail address and a mobile number are checked; a box for each value lets a contact band be read offline first; Results lists every sheet]] (builds on ADR-023, ADR-042, ADR-048; the Handwriting To Check column is SilverZone only)
- [[Knowledge/CRATOR/05_Decisions/ADR-050 - Blank Boxes, Long Dash, AI Cost per Sheet|ADR-050: Blank boxes are no longer "unclear" for a scanner streak or a box's side; a long dash means "none"; what AI costs a sheet, old way against new; a sheet sent to AI gets all its values from AI]] (amends ADR-049, ADR-042's unsure-only pass and the empty-box rule of 1 November 2026)
- [[Knowledge/CRATOR/05_Decisions/ADR-051 - Google Batch, Readers Disagree, Batch Names|ADR-051: AI in a Google batch at half price for every sheet's boxes set to AI, checked every 2 minutes; a sure mobile number AI reads differently is flagged; a batch can be named]] (builds on ADR-050; the SilverZone Process defaults are not to be ported)
- [[Knowledge/CRATOR/05_Decisions/ADR-052 - Result Columns in Any Order and Any Title|ADR-052: every result column, CRATOR's own (File, Error, File Path ...) too, can be moved and given another title in the files, in Results and in the drawer's Columns; the Layers follow the order saved for the template]] (builds on the column order of 1 November 2026; to be ported without Error and Handwriting To Check)
- [[Knowledge/CRATOR/05_Decisions/ADR-053 - AI Key Saved, Template Sheet, One Window|ADR-053: the AI key pasted in Settings is saved as text and read back; a template's sheet can be changed in the drawer, lined up as a batch lines up a sheet; one folder window at a time, in front; a browser tab only when CRATOR is started, and none after Exit]] (builds on ADR-026 and the drawer; the main CRATOR has the same code)
- [[Knowledge/CRATOR/05_Decisions/ADR-054 - Bundle Batches, Shared Output Folders, JPG Copies on Process|ADR-054: a batch is named after its bundle folders (E2-E4_M3; a folder that is not a bundle stops it); its files go to the output folder's CSV, Excel and Access folders, its record to Batches; JPG copies in Compressed Files are made on the Process screen, beside the reading or alone]] (SilverZone only; not in Update_this.md, at the owner's word)
- [[Knowledge/CRATOR/05_Decisions/ADR-055 - Printed Details Corrected by Hand|ADR-055: printed details (name, class, section, parent) are read offline; a sheet a student wrote on (pen, pencil, writing beside or above, a struck word) goes to AI, which says what was corrected; the corrected value replaces the print, the Correction column names it, orange in Excel]] (SilverZone only; of that day only the drawer's rename fix is in Update_this.md, item 36)
- [[Knowledge/CRATOR/05_Decisions/ADR-056 - Large Runs - Start at Once, Finish in Steps|ADR-056: Large runs: the run starts at once (Preparing, Stop at any moment), the record is written as the sheets are read, the result files are written in steps by a finish process of their own; Results at 1 lakh sheets reads a per-batch index on this computer and fetches only the rows in view]] (builds on ADR-012, ADR-054, ADR-033; for the main CRATOR all but the bundle plan, Update_this.md items 37, 38 and 43)
- [[Knowledge/CRATOR/05_Decisions/ADR-057 - Scans Moved to Processed_files and Error_files, Sheet Count in File Names|ADR-057: the scans a run read are moved to Processed_files and Error_files when it is done (switch on by default, Try again / Move now); the batch's sheet count is in its result file names]] (SilverZone only; its generic bugs are Update_this.md item 44)
- [[Knowledge/CRATOR/05_Decisions/ADR-058 - Column Order Kept in the Template, Ticks, Left-out Columns, Safe Saves|ADR-058: the column order is kept in the template and never undone by an older tab (a revision and a merge); ticks move columns together; columns can be left out of the result files; an import can replace a template]] (builds on ADR-052; Update_this.md item 39, without the owner's order and the team columns' warnings)
- [[Knowledge/CRATOR/05_Decisions/ADR-059 - Handwriting Read Faster and on the Graphics Card|ADR-059: offline handwriting faster on the processor with every reading unchanged, and on the graphics card checked against the processor (Automatic / Off, the speed probe, a wrong card's readings read again); Settings' This computer's graphics card panel with Check now (item 36)]] (step 1 in Update_this.md item 40 now; the card after it has run here for some weeks, with its panel, item 45)
- [[Knowledge/CRATOR/05_Decisions/ADR-060 - Results Index Made Safe Under Load, Failure and Change|ADR-060: the Results index made safe under load, failure and change: "preparing" is never an answer that something was done, one version per list, a damaged or unwritable index dealt with, corrections written beside a reading being added]] (review 4 of ADR-056 stage 2; Update_this.md item 38)
- [[Knowledge/CRATOR/05_Decisions/ADR-061 - Printed Values Read Once, a Value Not Read|ADR-061: a value can be set "Do not read this value"; a printed value ticked "read it once" is read once per print and given to the sheets with the same print, only where the processor reads (never while the graphics card reads)]] (Do not read this value: Update_this.md item 41; reading once is SilverZone only)
- [[Knowledge/CRATOR/05_Decisions/ADR-062 - E-mail Letter Settled by the Parent's Name, AI E-mails Tidied|ADR-062: one doubtful letter of an e-mail address settled by the parent's name (never added, left out or swayed); AI's e-mail addresses tidied, AI's own reading kept beside]] (Update_this.md item 42: the tidying now, the letter rule after it has run here)
- [[Knowledge/CRATOR/05_Decisions/ADR-063 - Sheets Scanned Upside Down Read Upright|ADR-063: sheets scanned upside down are read, copied and shown upright (the turn found while the sheet is straightened and folded into its matrix; JPG copies upright)]] (generic)
- [[Knowledge/CRATOR/05_Decisions/ADR-064 - Printed Details Not Read, the Correction Window|ADR-064: printed details are not read any more; a correction window, checked by the bubble reading on every sheet, gives the Correction column (Handwriting Off too); read once removed]] (SilverZone only)
- [[Knowledge/CRATOR/05_Decisions/ADR-065 - Correction Check - What Counts as Writing and How It Is Found|ADR-065: the correction check: corrections only by default (handwriting, a line along printed text, letters over print, a circle round a detail; the any-mark policy P1 kept), found by a small learned print-versus-writing finder and boosted trees fitted on the owner's sheets labelled mark by mark (all kept on his PC), red never ignored; measured by nested cross-validation with the whole precision / recall curve for the owner's choice]] (SilverZone only)

- [[Knowledge/CRATOR/05_Decisions/ADR-067 - The Process Tab Made Plain|ADR-067: the Process tab made plain: one handwriting choice (With AI check / Without AI / Don't read) whose request and worker split come from one plan, the run in one panel with one clock until the last part (Google's answers included), each part's speed and time left, what it waits for; a folder for the JPG copies]] (generic choice and panel; the copies folder SilverZone only)
- [[Knowledge/CRATOR/05_Decisions/ADR-068 - Corrected Values of the Printed Details|ADR-068: the whole corrected value of five printed details in columns right after Correction: the verdict's request unchanged, a values request of its own (the same picture) for the sheets AI marks, in a second Google round or at once after a reading with AI; a value AI cannot read named in Handwriting To Check; print boxes name their value columns; a re-read of the handwriting keeps AI's verdict]] (SilverZone only)
- [[Knowledge/CRATOR/05_Decisions/ADR-069 - Cells Name a Column by Its Title in the Files|ADR-069: a cell of the result files that names a column (Handwriting To Check, Review Notes) names it by its title in the files when it has one, as the header does, in every writer; without titles the files as before; inside CRATOR the column keeps its name]] (generic)
- [[Knowledge/CRATOR/05_Decisions/ADR-070 - Corrections Only Runs|ADR-070: a template with no handwriting box whose correction window is checked with AI ("corrections only") sends its flagged windows to AI with With AI check as a template with boxes does (the Google batch and its values round, or at once); the Process screen's Corrections choice; the owner's Corrections_Only template; the merge into his old files designed, not built]] (SilverZone only)

Use [[Knowledge/CRATOR/99_Templates/ADR Template|ADR Template]] for new decisions. Supersede decisions explicitly; do not silently rewrite historical rationale.
