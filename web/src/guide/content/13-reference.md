---
id: reference
title: Reference
icon: BookOpen
summary: Glossary, every review flag and how to fix it, field types and value formats, every output file and its columns, the .crator folder, and supported scans.
keywords: [reference, glossary, terms, issue codes, flags, columns, files, csv columns, excel, crator folder, formats, limits]
---

## Glossary {#reference-glossary}
<!-- keywords: glossary, terms, definitions, what is, meaning, words -->

The words used across CRATOR and this guide.

| Term | Meaning |
|---|---|
| **Agent** | The CRATOR program running on your computer. The screens you see talk to it; it reads the scans and writes the files. The sidebar shows **Agent connected** while it answers. |
| **AI** | An optional second reader for the handwriting boxes set to AI in the template, over the internet with your own key: more accurate on messy writing, and it reads boxes that hold several values. Used only once it is set up, with **With AI check** on the Process screen or from the Results screen; see [Set up AI (optional)](guide:settings-gemini). |
| **Answer key** | The correct answers used for grading, entered on the Evaluate screen. |
| **Batch** | One folder of scans processed together, and the results it produced. |
| **Bubble** | One circle (or box) a student fills in. |
| **Calibration** | A small shift of every box of a template, set in **Test on samples**, so the boxes sit exactly on the bubbles of your printed sheets. |
| **Column** | One value in the result files (`Q1`, `Roll_No`, `Paper_Type` …). Each answer of a field is a column, unless the field is combined into one value. |
| **Corner marker** (marker) | The black squares, circles or targets printed in the corners of the sheet. CRATOR uses them to line every scan up with the template. |
| **Error** | A sheet status: the sheet could not be read at all (markers not found, or the image could not be opened). |
| **Field** | A block of bubbles on the template: a set of questions, a roll number grid, a name grid, a paper type box. |
| **Flag** | A reason for a person to look at a value (multiple marks, unclear mark, duplicate ID …). A sheet with at least one flag *needs review*. |
| **Frame** | The rectangle between the centres of the four corner markers. Bubbles are read inside it. |
| **Handwriting zone** | A box of free handwriting (name, e-mail), set in the template to be read by the offline reader on this computer or with AI (once AI is set up). |
| **ICR** | Reading of handwritten characters written one per printed box (a mobile number in boxes), done offline. |
| **Light marks** | A template setting: what counts as a mark, that is how faint a mark may be and still be read (**Standard**, **Sensitive** or **Very sensitive**). Default **Standard**. Answers read only because of a higher level are flagged *Light mark*. With Second mark **Decide** it reads roll numbers and other codes, and the standard reading (Intelligence off). |
| **Needs attention** | The Results filter that lists every sheet that needs review or has an error. |
| **Offline** (handwriting) | Handwriting read on this computer by CRATOR's own reader: free, nothing leaves the computer. The default for a new handwriting box; **Without AI** on the Process screen reads every box this way. It reads one value per box. |
| **Overlay** | What CRATOR draws over the scan in the viewer: bubbles read as marked, fields, zones and their colours. |
| **Paper type** / **set** | The version of the question paper a student has (A, B, C, D or AA, BB, CC, DD). Each set can have its own answer key. |
| **Output folder** | The folder every batch is processed into: its **CSV**, **Excel** and **Access** folders hold the result files, **Compressed Files** the JPG copies (unless **Save JPG copies in** names another folder), **Batches** each batch's own folder. |
| **Batch name** | A batch's name after its bundle folders, for example `E2-E4_M3`: subject letter and bundle number, consecutive bundles as a range. It names the batch's files and its folder in **Batches**. |
| **Results folder** | A batch's own folder, with its `.crator` folder: `Batches\<batch name>` in the output folder (for a batch processed before 11 November 2026, the folder with all its result files). |
| **Results list** | The list of batches on the Results screen. |
| **Role** (*Used as*) | What a field is for: **Question**, **Student ID**, **Answer-key set** or **Information**. |
| **Run record** | The `.crator` folder inside a results folder: everything CRATOR needs to show, correct, re-export and grade the batch. |
| **Scan** / **sheet** | One image file of one answer sheet. |
| **Second mark** | What happens when a question has more than one mark: **Decide** (default), **Ignore it**, **Flag if strong** or **Always flag**. **Decide** answers every question by the team's marking rules. Bubbles filled alike all count. A bubble under about two thirds as filled as the darkest does not count, and neither does a crossed-out one or the tail of a tick; a bubble that is the only one marked always counts. See [Decide: which marks count](guide:drawer-decide-rules). **Ignore it** keeps a clearly darker answer; close marks and visible crossed-out answers are shown to you. **Always flag** also looks for small second marks, but can miss very small or faint ones. A cross hidden inside a filled bubble can be missed with every choice. See [Second mark](guide:drawer-second-mark). |
| **Status** | *OK*, *Needs review* or *Error* for each sheet (plus *Verified* once a reviewer checked it). |
| **Template** | The description of a sheet: where every field and zone sits, what each bubble means, and how the sheet is lined up. |
| **Unclear-mark sensitivity** | Which marks are sent to you for checking: how close to the line between marked and empty a bubble must be to be flagged as an unclear mark. Default 8. A question read blank whose bubbles all look alike is never unclear. It never changes what is read (Light marks and Second mark decide that). |
| **Verify** | Mark a sheet as checked by a person: its remaining flags are cleared. |
| **With AI check** | The default **Handwriting** choice on the Process screen: the handwriting is read on this computer, then Google AI checks it at half price, and the result files come a few minutes after the reading. See [Handwriting](guide:process-handwriting). |
| **Workers** | How many sheets CRATOR reads at the same time (**Processing performance** in Settings: **Balanced**, **Maximum** or **Custom**). |
| **Zone** | A rectangle on the template read by something other than bubble reading: barcode, QR code, ICR boxes, handwriting, or an image crop. |

## Sheet status {#reference-status}
<!-- keywords: status, ok, needs review, error, verified, status rules -->

| Status | When | In the result files |
|---|---|---|
| **OK** | No flag. | `OK` |
| **Needs review** | At least one flag. | `Needs review` |
| **Error** | The sheet could not be read: markers not found, or the image could not be opened. It stays an error until a reviewer types a value into it or verifies it. | `Error` |
| **Verified** | A reviewer verified the sheet: all its flags are cleared and it counts as OK. | `OK`, with *Verified by reviewer* in *Review Notes* |

A sheet with an error that a reviewer has typed values into, but not verified, becomes *Needs review* (the *Alignment markers not found* reason stays until it is verified).

## Review issue codes {#reference-issue-codes}
<!-- keywords: issue codes, flags, reasons, multi, low_conf, light_mark, centre_mark, frame_check, icr_low, icr_date, icr_differs, incomplete, invalid, unread, duplicate, blank, no_markers, unreadable, review notes -->

Every flag has a code (used in links, for example `filter=multi`), a wording on the Results screen (in the reasons list and the Status tooltip, with a short form in the Status column) and a text written to the *Review Notes* column of the result files.

| Code | On the Results screen | In *Review Notes* | Filter |
|---|---|---|---|
| `no_markers` | *Corner markers not found (sheet not read)* (short: *Markers not found*) | *Alignment markers not found* | **Errors** |
| `unreadable` | *Image could not be opened* (short: *Image not opened*) | *Image could not be read* | **Errors** |
| `frame_check` | *Alignment unsure*, with the reason in the field editor | *Alignment unsure: the corner marks are far from square and the page only partly matches the template; check that the answers line up* (or *…the template has no picture to compare…*, or *Alignment unsure: the print on this sheet does not match the template, so it is probably another form and the answers read from it are wrong; type them from the scan, or process the sheet with its own form's template*) | **Alignment unsure** |
| `duplicate` | *Same ID as another sheet* (short: *Duplicate ID*) | *Duplicate ID: 21045789 also on scan_0412.jpg* | **Duplicate IDs** |
| `multi` | *More than one bubble marked* (short: *Multiple marks*) | *Multiple marks: AB* (or *position 3* in a roll number grid) | **Multiple marks** |
| `unread` | *Barcode or QR code not read* (short: *Code not read*) | *Code not read* | **Codes not read** |
| `incomplete` | *Blank position in an ID or number* (short: *Incomplete ID*) | *Incomplete: blank position inside the value* (ICR boxes: *Incomplete: box 4 empty* or *Incomplete: 9 of 10 boxes filled*) | **Incomplete IDs** |
| `icr_date` | *Not a valid date* (short: *Invalid date*) | *Not a valid date: month 17* (or *day 31 in April*, *year 2075 is in the future*, *box 3 empty*) | **Invalid dates** |
| `hw_format` | *Not an e-mail address* or *Not a mobile number*, with the reading in brackets | *Not an e-mail address: rahul.sharma@gmai* (or *Not a mobile number: 961234567*) | **Not an e-mail or mobile** |
| `hw_disagree` | *AI and the offline reader read different numbers* (short: *Readers disagree*), with the offline reading in brackets | *AI and the offline reader read different numbers: offline read 9876543210* (AI's number is in the cell) | **Readers disagree** |
| `pr_marked` | *Printed details written on, check for a correction* (short: *Printed details written on*) | Not in the Review Notes: `Correction` is `1` | **Printed details written on** |
| `cr_unclear` | *Corrected by hand, not clear enough to read* | *Name_Corrected: Corrected by hand, not clear enough to read* (the column is blank and named in `Handwriting To Check`) | **Corrected value unclear** |
| `hw_hint` | *Letter settled by another value*, with the letters in brackets | *Letter settled by another value: Email_ID has "s" where AI read "c", as in Parent_Name* | None |
| `icr_differs` | *Differs from what most sheets read* (short: *Differs from other sheets*) | *Differs from other sheets: 13112023; most sheets have 13112025* | **Differs from other sheets** |
| `invalid` | *Doesn't match the expected format* (short: *Wrong format*) | *Invalid value: '…' does not match the expected format* | **Wrong format** |
| `blank` | *Required answer left blank* (short: *Required blank*) | *Required but blank* | **Required blanks** |
| `icr_low` | *Unclear handwriting* | *Handwriting unclear* (ICR boxes name the box: *Handwriting unclear: box 7 is 7 or 1*) | **Unclear handwriting** |
| `hw_crossed` | *Possibly crossed out or overwritten* | *possibly crossed out or overwritten* | **Possibly crossed out** |
| `low_conf` | *Unclear mark (light or partly filled)* (short: *Unclear mark*) | *Unclear mark* | **Unclear marks** |
| `light_mark` | *Light mark, read because Light marks is set to Sensitive* (short: *Light mark*) | *Light mark: read because Light marks is set to Sensitive* (in a roll number grid with *position 4,* first) | **Light marks** |
| `centre_mark` | *Read from the bubble's centre (a filled bubble in a one- or two-bubble question)* (short: *Read from centre*) | *Read from the bubble's centre* (in a joined grid: *Read from the bubble's centre: position 1*) | **Read from centre** |

The rows are in the order the Results screen ranks them, most important first.

### When each flag is raised and how to fix it {#reference-issue-fixes}
<!-- keywords: why flagged, how to fix flag, cause of flag, fix multiple marks, fix duplicate -->

| Code | When it is raised | How to fix |
|---|---|---|
| `no_markers` | The four corner markers could not be found, or the marks found clearly do not line up the sheet with its template (status *Error*). | Rescan, or type the values by hand and verify. See [Corner markers not found](guide:troubleshooting-markers). |
| `unreadable` | The file could not be opened as an image (status *Error*). | Check, re-copy or rescan the file. |
| `frame_check` | The corner marks are far from square (more than 5° at a corner, or opposite edges more than 8% different), and the page only partly matches the template or there is no template picture to compare (status *Error*). Or other print stands where the template has its bubbles: probably a sheet of another form (see [A sheet printed on another form](guide:troubleshooting-other-form)). Answers are kept for checking but left blank in the result files until the sheet is verified or corrected. | Check the answers against the sheet; rescan flat and straight. See [Alignment unsure](guide:troubleshooting-alignment-unsure). |
| `duplicate` | The same value in a **Student ID** field on two or more sheets (up to three other files are named). Values with `?` or `*` are not compared. Verified sheets are not flagged. | Correct the misread ID (both flags then go), or verify both sheets if it is genuine. |
| `multi` | Two or more bubbles marked in an answer that allows one (**Several marks allowed** off). In a roll number or name grid, a column with two marks. **Always flag** can add a lighter second mark. With **Decide** (the default) only the case of a code combined into one value is raised (a position of a roll number, paper type, name or date). Not raised in a block whose **Flag unclear or double marks for review** is off. | Click the right bubble, or type the right value. If several marks are allowed on purpose, turn on **Several marks allowed** in the template. |
| `unread` | A barcode or QR code could not be read and the zone has **Flag sheets where the code cannot be read** on (the default). | Type the code; improve the zone or the scan quality for future batches. See [A barcode or QR code is not read](guide:troubleshooting-barcode). |
| `incomplete` | A roll number, date or numeric answer grid has an empty column between filled ones (shown as `?`). An ICR row has an empty box between written ones (shown as `?`), or, with **Expected value** set to **Every box filled**, fewer filled boxes than boxes. The ICR cases are not raised for zones with **Flag unclear handwriting for review** off, except **Every box filled**. | Type the full value from the scan. |
| `icr_date` | An ICR zone whose **Expected value** is a date reads a date that does not exist, a year before 1900 or after next year (8 boxes), or has an empty box. Raised even with **Flag unclear handwriting for review** off. | Type the date from the scan, or verify the sheet if the student really wrote that date. |
| `icr_differs` | An ICR zone with **Same on every sheet** reads a complete value that differs from the one most sheets of the batch have (more than half of them, and at least 3). | Type the value from the scan, or verify the sheet if the student really wrote something else. |
| `invalid` | A combined value does not match the field's **Expected format (optional)**. | Correct the value, or fix the expected format in the template. |
| `blank` | A field with **Flag when left blank** has nothing marked, or an ICR box with **Flag when left blank** is empty. | Fill it in from the scan, or verify if it really is empty. |
| `icr_low` | The handwriting or ICR reader was not sure of some letters or digits (the offline handwriting reader flags anything under 90% sure; for the ICR thresholds see [Many sheets are under Unclear handwriting](guide:troubleshooting-unclear-handwriting)), or the AI reader marked the box as hard to read. Not raised for zones with **Flag unclear handwriting for review** off. | Check and type the text, or verify. See [Many sheets are under Unclear handwriting](guide:troubleshooting-unclear-handwriting). |
| `low_conf` | A bubble's darkness is close to the line between marked and empty (closer than the **Unclear-mark sensitivity**, default 8; never for a question read blank whose bubbles all look alike). With Second mark **Decide**, the standard reading also raises it for a faint mark (an erased answer, a smudge, a dot) beside an answer or in a question read blank. When the default reads two marks, **Ignore it** also flags a second mark at 62% to below 67% of the strongest mark's darkness. Crossing ink beyond the strongest ring keeps Multiple marks. A single default mark keeps exactly its usual value and flags under Ignore it. With too few clean exterior references or an unreliable ring, it keeps the usual marked options. **Always flag** flags a remaining row too messy to separate. Those flags apply even at sensitivity 0. Not raised with *Multiple marks*, nor by the intelligent reading of **Decide**, nor in a block whose **Flag unclear or double marks for review** is off. | Check the scan; correct it or verify the sheet. If most sheets have it, calibrate the template or adjust the sensitivity. |
| `light_mark` | An answer was read only because the template's **Light marks** is **Sensitive** or **Very sensitive**: **Standard** would have left it blank. With Second mark **Flag if strong**, a higher level never changes an answer Standard reads. **Always flag** can add a lighter second mark as *Multiple marks*. | Check the scan: if the faint mark is a real answer, verify the sheet; if it is a smudge or an erased answer, correct the value. If most of them are wrong, set **Light marks** back to a lower level. |
| `frame_check` | The corner marks are far from square, and the page only partly matches the template or there is no template picture to compare, or the sheet is printed on another form (status *Error*). Answers are kept for checking but left blank in the result files until the sheet is verified or corrected. | Check the answers against the sheet; rescan flat and straight. See [Alignment unsure](guide:troubleshooting-alignment-unsure). |
| `centre_mark` | A question with only one or two bubbles (such as **Absent**, or a two-choice stream) was blank to every other look, but the centre of its bubble is almost completely filled (95% or more). With one or two bubbles there is no unmarked neighbour to compare with, and a reading box larger than the printed bubble dilutes a fill, so such a fill used to read blank. Two filled centres give *Multiple marks* too. Bold printed letters, ticks, dots and thin crosses are never read this way. | Check the scan: if the bubble is filled, verify the sheet; otherwise clear the value. Drawing one- and two-bubble fields tight around the printed bubble (the field's size fields) lets the usual look read them. |
| `pr_marked` | The template's correction window holds a correction: handwriting (a value written beside, above, below or over a printed detail, or a note), a line through printed text, an X over a value, letters over print or a circle round a detail, in pen, pencil or red ink; not a tick, an underline alone or a stray stroke (see [The correction window](guide:drawer-printed-details)). A note for the sheet, not a problem: `Correction` is `1`. | Compare the print with the scan; if the student corrected a detail, correct your records. The note stays. |
| `cr_unclear` | AI said the sheet's printed details were corrected and this detail was corrected, but could not read its corrected value for sure (or the mark only circles or strikes it), or its answer named the detail and the values request gave no value for it (see [The correction window](guide:drawer-printed-details)). The corrected-value column is blank and named in `Handwriting To Check`. | Read the corrected value on the scan and type it, or verify the sheet. |
| `hw_hint` | One doubtful letter of an e-mail address was taken from the value set under **Settle a doubtful letter from** (see [A doubtful letter of the e-mail address from another value](guide:drawer-hint-from)). A note for the sheet, not a problem. | Nothing to do; to check it, compare the letter with the scan. The note stays. |

The **Edited** filter is not a flag: it lists sheets a reviewer corrected or verified.

Correcting a field removes that field's flags; verifying a sheet removes all of them. *Printed details written on* stays (a note for the sheet, not a flag). Duplicate IDs are checked again across the whole batch after every change.

## Field types and their values {#reference-field-kinds}
<!-- keywords: field types, kinds, questions, true false, integer, matrix, numeric, roll id, name grid, date, single choice, custom grid -->

The **Type** of a bubble field decides its default options, its direction, its role and whether its answers are combined into one value. All of these can be changed after choosing the type.

| Type | Drawer tool | Default options | Each answer is a | Used as | Value written |
|---|---|---|---|---|---|
| **Questions** | Questions | A B C D | Row (options across) | Question | One column per question: `B`, blank, or `AB` for a double mark. |
| **True / False** | True / False | T F | Row | Question | `T`, `F` or blank. |
| **Integer (0-9 per question)** | | 0 to 9 | Row | Question | One digit per question. |
| **Matrix match** | Matrix | P Q R S T, several marks allowed | Row | Question | The marked options in order: `PR`. |
| **Numeric answer** | Numeric | 0 to 9 in each column | Column (options down) | Question | One number, columns combined: `125`, or `12.5` with a decimal point. |
| **Roll / ID number** | Roll / ID | 0 to 9 in each column | Column | Student ID | One number, columns combined: `21045789`. |
| **Name grid** | Name grid | A to Z in each column | Column | Information | One name, columns combined; empty columns become spaces: `ASHA RAO`. |
| **Date** | Date | Digits per column (format DDMMYYYY, DDMMYY, MMDDYYYY or YYYYMMDD) | Column | Information | Digits combined, no separators: `03102026`. |
| **Single choice** | Choice | A B C D | Row | Information | The option chosen. Can be combined into one value (a paper type `BB`). |
| **Custom grid** | | A B C D | Row | Information | One column per answer. |

### How values are written {#reference-value-format}
<!-- keywords: value format, question mark, asterisk, star, blank value, joined, combined, decimal point, spaces -->

- **Blank** answer: an empty value.
- **One answer**: the option as printed in **Values** (`B`, `T`, `7`).
- **Several marks** (allowed or not): the marked options in printed order, no separator (`AC`). On a field that allows one answer, this is flagged *Multiple marks*.
- **Combined fields** (roll number, name, date, numeric answer, a combined paper type) give one value, one character per column:
  - an empty column between filled ones becomes `?` (a space in a name grid), flagged *Incomplete* on digit grids,
  - a column with two marks becomes `*`, flagged *Multiple marks*,
  - empty columns at the start or end are left out,
  - a numeric answer can include a decimal point at a set column (**Digits before the point** in the drawer: "3 = the point is printed after the third column. Leave blank for a whole number."),
  - name grids: repeated spaces become one, and spaces at the ends are removed.
- **Barcode / QR code**: the decoded text; blank when not read.
- **ICR boxes**: the characters read; an empty box between filled ones becomes `?` for digits (a space for letters).
- **Handwriting**: the text read, one column per value.
- **Image crop**: the path of the saved picture, for example `zone_images/Photo/000001_scan_0001.jpg`.

All values are kept as text in every file, so leading zeros (`00457`) are never lost.

### Roles (Used as) {#reference-roles}
<!-- keywords: role, used as, question, student id, answer-key set, information -->

| Role | Used for |
|---|---|
| **Question** | Scored when grading. |
| **Student ID** | Searched in Results, checked for duplicates, and shown as a student column in grading. |
| **Answer-key set** | Tells grading which answer key to use for the sheet (paper type, set, booklet code). |
| **Information** | Copied to the results (gender, class, stream, name …), not scored. |

### Zone kinds {#reference-zone-kinds}
<!-- keywords: zones, barcode zone, qr zone, icr boxes, handwriting zone, image crop -->

| Zone | Reads | Notes |
|---|---|---|
| **Barcode** | Code 128, Code 39, EAN, UPC, ITF, Codabar, Data Matrix, PDF417, Aztec and more (**Barcode type**, default *Any common barcode*). | Flags *Code not read* unless **Flag sheets where the code cannot be read** is off. |
| **QR code** | QR codes. | Same flag option as barcodes. |
| **ICR boxes** | One handwritten character per box: **Digits 0-9**, **Capital letters** or **Letters and digits**. | Read offline, very fast. |
| **Handwriting** | Free handwriting, read **Offline (on this computer)** or with **AI (most accurate)**. Every zone has a **Kind of text**: *Name (letters)*, *Mobile number*, *Number (digits)*, *E-mail address*, *Letters and digits (username, code)*, *Any text*; an e-mail address and a mobile number can be checked against their form. | AI can return several values from one box; offline reading gives one value per box, so draw one zone for each value, or give each value its own box inside a zone set to AI. Each box is read the way it is set; the Process screen's **Offline only** stops a run from using AI, and **Off** reads none. |
| **Image crop** | Nothing: the area is saved as a picture for every sheet (a photo, a signature). | Saved in the `zone_images` folder of the results folder. |

Zones are cut from the original scan, so they may lie outside the marker frame, up to half a page beyond it on each side.

## Output files {#reference-output-files}
<!-- keywords: output files, result files, what files, csv, xlsx, mdb, accdb, pdf, files in results folder -->

Files are named after the batch (`<batch>`, for example `E2_E4_M3_M5`); the result files and **Save readings** add the batch's number of sheets, errors included (`<batch>_<sheets>`, for example `E2_E4_M3_M5_1928`; a batch processed before 14 November 2026 has no number). The result files go to the output folder's folder for their type; the rest to the batch's own folder, `Batches\<batch>`. Every file is written under a temporary name and then swapped in, so a failure never leaves a half-written file next to a good one.

| File | Made by | When |
|---|---|---|
| `CSV\<batch>_<sheets>.csv` | Processing, **Save result files** | Always. |
| `Excel\<batch>_<sheets>.xlsx` | Processing, **Save result files** | When **Excel (.xlsx)** is ticked (on by default). |
| `Access\<batch>_<sheets>.mdb` | Processing, **Save result files** | When **Access (.mdb)** is ticked (off by default) and Access or its database engine is installed. An Access 2002-2003 database. A batch processed before 23 November 2026 has an `.accdb` here until its files are written again, which replaces it with the `.mdb`. |
| `Access\<batch>_<sheets>_ACCESS_EXPORT_WARNING.txt` | Processing, **Save result files** | Only when the Access file could not be created; explains what to install. Removed once an Access file is created. |
| `CSV\<batch> - 25 selected - 2026-10-04 14.05.31.csv` and `Excel\... .xlsx` | **Export selected** on the Results screen | Each time you use it; never overwrites a file. |
| `Excel\<batch>_<sheets> - Intelligent - 2026-11-04 15.30.12.xlsx` and `CSV\... .csv`, `<batch>_<sheets> - Standard - ...` | **Save readings** on the Results screen (batches read with **Decide**) | Each time you use it, for the answers and files ticked; never overwrites a file. |
| `<scans folder>\Processed_files\…`, `<scans folder>\Error_files\…` (or the folders chosen) | Processing with **Move the scans out when the batch is done** | The scans moved after the batch: read ones to **Processed_files**, not read ones to **Error_files**, each in its folder (see [Scans after reading](guide:process-scans-after)). A hidden `.crator-folder` file marks each. |
| `Batches\<batch>\.crator\moves\` | Moving the scans | Where each scan went, written before anything moves, so a move cut short goes on when CRATOR starts again. |
| `Compressed Files\<bundle folder>\…jpg` (or `<the folder chosen>\<bundle folder>\…jpg`) | Processing with **Compress scans to JPG** | JPG copies of the TIFF and JPEG scans, in the folder chosen in **Save JPG copies in** when one is. |
| `<folder>_Results.xlsx` | Grading | When **Excel results** is ticked (on by default). |
| `<folder>_Results.csv` | Grading | When **CSV** is ticked in the grading files. |
| `<folder>_Analysis.pdf` | Grading | When **Analysis PDF** is ticked (on by default). |
| `<folder>_Student_Reports.pdf` | Grading | When **Student report cards (PDF)** is ticked. |
| `Batches\<batch>\zone_images\<zone>\…jpg` | Processing | When the template has image crop zones. |
| `Batches\<batch>\.crator\` | Processing, review, grading | Always: the run record (see below). |
| `Batches\<batch>\.crator.prev\` | Processing | After processing the same batch again (**Replace it**): the previous run record. |

The grading files (`<batch>_Results.xlsx` ...) go to the batch's own folder in **Batches** unless you choose another in **Save files in** on the Evaluate screen; they are named after the batch.

A batch processed before 11 November 2026 (CRATOR 2.3.2 and earlier) keeps every file in its own results folder, named after that folder (`Exam-Oct\Exam-Oct.csv`, `Exam-Oct\.crator\` ...); CRATOR keeps reading and writing it there. See [Save files in](guide:evaluate-results-folder) and [Grading files](guide:evaluate-files).

### Columns of the result files {#reference-result-columns}
<!-- keywords: csv columns, excel columns, file column, status column, review notes, folder, file path, column order, column titles, rename columns, columns left out -->

The CSV, Excel and Access files have the same columns, rows and values. In this order and under these titles unless the template or the batch sets others (every column can be moved, renamed and left out of the files: see [Column order](guide:results-column-order)):

| Column | Content |
|---|---|
| `File` | The scan's file name. |
| *Template columns* | Every column of the template, in template order (questions, ID, name, set, barcodes, handwriting …). |
| `Error` | `1` for a sheet that goes to a person (the image could not be opened, the corner markers were not found, or the alignment is unsure), `0` otherwise (a number in Excel). An Error row leaves its bubble answers blank. |
| `Status` | `OK`, `Needs review` or `Error`. |
| `Review Notes` | Every flag (*Q12: Multiple marks: AB*), then *Edited: Q12, Roll_No* for corrected columns, then *Verified by reviewer*, separated by `;`. |
| `Folder` | The name of the sub-folder the scan was in. |
| `File Path` | The full path of the scan. |
| `Handwriting To Check` | Only for a template with handwriting or ICR boxes, last by default: the box values of the sheet that are still flagged after reading (after AI too, when it was used), in the template's column order, for example `Email_ID, Mobile_Number`; blank when none. The team's list of handwriting to fix. |
| `Correction` | Only for a template with a correction window ([The correction window](guide:drawer-printed-details)), after `Handwriting To Check` by default: `1` for a sheet a student wrote on in the printed details, for the team to check; `0` for a sheet checked and not written on, whatever **Handwriting** is set to (with **Check with AI**, AI's answer decides for the sheets the check found a mark on, when **With AI check** sent them to Google); blank for a sheet that could not be checked (corner markers not found, or the check failed on it). A number in Excel, like `Error` (an empty cell when blank). A batch processed before this version keeps what its own check wrote (blank with **Handwriting** **Off**). |
| `Name_Corrected`, `Class_Corrected`, `Section_Corrected`, `Subject_Corrected`, `Parent_Name_Corrected` (as the template names them) | Only for a correction window whose print boxes name corrected values, right after `Correction` by default: the whole value of that detail after the correction (the printed value with the handwritten change, in capitals), read by AI on a sheet whose `Correction` AI made `1`. Blank when that detail was not corrected, when no AI was used or AI gave no answer; blank and named in `Handwriting To Check` when AI could not read it for sure. A correction only of the school, serial number, paper type or a code has no value. |

Rows follow the order the scans were read (folder by folder, file names sorted), whatever the number of workers.

- **CSV**: UTF-8 with a byte order mark (so Excel shows names in any language correctly), every value in quotes.
- **Excel**: a *Results* sheet (header row and file column frozen, filter buttons on the header, every value stored as text) and a *Run info* sheet: *Template*, *Input folder*, *Output folder*, *Started*, *Sheets*, *OK*, *Needs review*, *Errors* and *Processing speed (sheets/min)*; for a batch read with Second mark **Decide** also *Answers*: *Intelligent: by the marking rules (Intelligence on)* or *Standard reading (Intelligence off)*.
- **Access**: an Access 2002-2003 database (`.mdb`) with one table named `FRMDATA`, every column a long text (Memo). A column name Access does not allow is adjusted. It holds at most 255 columns and 2 GB, as before.

### Excel colours {#reference-excel-colours}
<!-- keywords: excel colours, yellow cells, amber cells, red cells, blue cells, highlighted cells -->

In the *Results* sheet of `<folder>.xlsx`:

| Colour | Meaning |
|---|---|
| Light yellow | A value with a flag, or the `Status` (and `Handwriting To Check`) of a sheet that needs review. |
| Light red | A flagged value or the `Status` on a sheet with an error. |
| Light blue | A value a reviewer corrected. |
| Light orange | A `Correction` of `1`: the sheet's printed details were written on. |

### Export selected files {#reference-selected-files}
<!-- keywords: export selected, selected sheets file, subset export -->

Same columns as the full result files, only the selected sheets, in batch order. The *Run info* sheet adds *Selection* (*25 of 1,289 sheets*) and *Exported* (date and time). With Second mark **Decide** they hold the reading the **Intelligence** switch shows. **Save readings** files have the full batch in the reading named in the file name, and their *Run info* adds *Exported* and *Answers*.

### Grading workbook {#reference-grading-workbook}
<!-- keywords: results workbook, grading excel, rank, responses sheet, question analysis, summary sheet, answer key sheet, settings sheet -->

`<folder>_Results.xlsx` has six sheets:

| Sheet | Content |
|---|---|
| **Results** | One row per student, ranked: *Rank* (with the group and *Group Rank* when ranking by group), the student columns, *File*, *Set*, *Correct*, *Wrong* and *Blank* (with several sections: *Correct*, *Wrong*, *Blank* and *Marks* for each section, under the section's name), *Total*, *Max*, *Percent*, *Percentile*, *Grade* (when grades are set), *Result* (Pass/Fail, when a pass mark is set) and *Flags*. |
| **Responses** | Every answer of every student, coloured: green correct, red wrong, grey blank, amber multiple marks, blue partial or bonus, white *Not scored*. A legend sits on the first row. |
| **Question Analysis** | Per question: *Question*, *Section*, *Key*, *Max*, *Difficulty (p)*, *Discrimination (D)*, *Point-biserial*, *Upper 27% p*, *Lower 27% p*, the share choosing each option (the key highlighted), *Blank %*, *Multi %* and *Flags*. |
| **Summary** | Sheet counts, score statistics (mean, median, standard deviation, quartiles …), pass/fail, reliability (KR-20, Cronbach's alpha), grade distribution, sections and percentage bands, plus notes from grading. |
| **Answer Key** | Each question's answer per set, its section, marks and any bonus, drop or weight. |
| **Settings** | The marking scheme in words. |

**Flags** in the Results sheet: *OMR review pending* (the sheet still needed review), *Absent / unreadable*, *Unknown or unkeyed set (not scored)*, *Set unreadable or not marked (default set used)*, *Grace marks*.

**Question flags** in Question Analysis: *Too easy (p > 0.90)*, *Too hard (p < 0.30)*, *Low discrimination (D < 0.20)*, *Negative discrimination*, *Possible miskey*, *Distractor chosen by < 5%*, *Dropped*, *Bonus*, *No answer key*. The statistical ones need at least 10 graded students.

### Grading CSV {#reference-grading-csv}
<!-- keywords: grading csv, results csv columns -->

`<folder>_Results.csv` has one row per student, ranked, with the columns *Rank*, (*Group*, *Group Rank* when ranking by group), the student columns, *File*, *Set*, one *Marks* column per section (named after it, for example *Section A Marks*), *Correct*, *Wrong*, *Blank*, *Total*, *Max*, *Percent*, *Percentile*, *Grade*, *Result* and *Flags*.

### Report PDFs {#reference-report-pdfs}
<!-- keywords: analysis pdf, report cards, student reports, pdf report -->

- **Analysis PDF** (`<folder>_Analysis.pdf`, A4): a cover with key figures, the score distribution and *At a glance* notes; percentage bands and grades with test statistics and reliability (KR-20 and Cronbach's alpha); section performance; the merit list (top 25); questions to review; item analysis (difficulty against discrimination, with a table); answer-choice charts per question; the marking scheme with the notes from grading; and the full results table.
- **Student report cards** (`<folder>_Student_Reports.pdf`): a report card for each ranked student, in rank order (absent students and students with an unknown set get none).

> [!NOTE]
> The PDFs use a standard Western font. Names written in other scripts (Devanagari, for example) may show as boxes in the PDFs; the Excel and CSV files keep them correctly.

## The .crator folder (run record) {#reference-run-record}
<!-- keywords: .crator, crator folder, hidden folder, run record, what is crator folder, can i delete -->

Every batch's own folder (`Batches\<batch>` in the output folder) contains a `.crator` folder. It holds everything CRATOR needs to show the batch in Results, keep your corrections, rewrite the result files, read handwriting later and grade. The CSV and Excel files are always rebuilt from it, into the output folder's **CSV** and **Excel** folders.

> [!WARNING]
> Keep `.crator` next to the result files. Without it the CSV and Excel files stay as plain files, but the batch can no longer be opened in Results, corrected, graded or have its handwriting read.

### What each file is {#reference-run-record-files}
<!-- keywords: run.json, sheets.jsonl, edits.json, audit.jsonl, handwriting.jsonl, evaluation.json, counts.json -->

| File | What it holds |
|---|---|
| `run.json` | The run summary: scans folder, results folder, template name, columns, counts at the end of processing, workers and speed, and how handwriting was read (the choice, which boxes were read offline and which with AI, and any box left blank because only AI can read it). |
| `sheets.jsonl` | What was read from every sheet: values, flags, how sure each bubble was, how the scan lines up with the template, and the scan's file size and time (reading handwriting again reuses how it lines up only while the scan is unchanged). Never changed after processing. |
| `template\` | A copy of the template exactly as it was used, with its marker image and reference picture. Results, handwriting reading and grading all use this copy. |
| `counts.json` | The current OK / review / error counts, for the results list and the sidebar badge. Rebuilt automatically. |
| `edits.json` | Reviewer corrections and verified marks. |
| `audit.jsonl` | The history of every correction and verification: when, which sheet, which column, from what, to what. |
| `handwriting.jsonl` | The handwriting values read, which boxes were unclear, and which sheets failed. |
| `handwriting.checkpoint.jsonl` | Progress of handwriting reading, so a retry or **Continue reading handwriting** only reads the sheets not done yet (also after a reading was stopped). |
| `handwriting_template\` | The copy of the template the handwriting reader used (after a reading started from Results). |
| `handwriting.log` | What happened during the last handwriting reading started from Results. |
| `evaluation.json` | The grading settings: answer keys, marking, grades, ranking. |
| `evaluation_result.json` | The full result of the last grading (the dashboard and student list on the Evaluate screen). |
| `evaluation_summary.json` | A short record of the last grading: when, the summary figures, the files written, the folder they were saved in and any notes. |

### What is safe to move, copy or delete {#reference-run-record-safe}
<!-- keywords: move results, copy results, delete files, safe to delete, another computer, backup -->

| You want to | What happens |
|---|---|
| **Move or copy the whole output folder** (with **Batches**, **CSV**, **Excel** and **Access**; for an older batch, its results folder with `.crator`), for example to a backup drive or another computer | Safe. Open the batch there with **Open results folder** (its folder in **Batches**). Values, corrections and grading come along. The scans are shown only if they are still at the same place (on another computer, the same drive and folder path). |
| **Move, rename or delete the scans** after processing | The results, corrections and grading still work, but the viewer says *The scan could not be shown*, and **Read handwriting** cannot run (it needs the original scans folder). Keep the scans where they were until you are done reviewing. |
| **Delete the CSV, Excel or Access files** | Safe: click **Save result files** in Results to write them again. |
| **Delete grading files** (`_Results.xlsx`, PDFs) | Safe: grade again to write them. |
| **Delete `.crator.prev`** | Safe: it is only the backup of the run before the last re-run. |
| **Delete a `.crator.new` folder** | Only appears while a batch is being processed into the folder. If one is left after a crash, it is safe to delete when nothing is processing. |
| **Delete `audit.jsonl`** | CRATOR keeps working; only the history of changes is lost. |
| **Delete `edits.json`** | Every correction and verified mark is lost. |
| **Delete `evaluation.json`** | The grading settings (answer keys) are lost. |
| **Delete `.crator`** | The batch can no longer be opened in Results (see the warning above). |
| **Edit files inside `.crator` by hand** | Not supported. |

## Supported scans {#reference-scans}
<!-- keywords: supported formats, file types, jpg, png, tiff, bmp, webp, pdf, dpi, resolution, scan size -->

### Scans for processing {#reference-scans-batch}
<!-- keywords: batch formats, processing formats, sub-folders, multi-page tiff, pdf not supported -->

- **Formats**: JPG/JPEG, PNG, TIFF, BMP and WEBP. Colour or grey; sheets are read in grey.
- **One sheet per file.** A multi-page TIFF is read as its first page only. PDF files are not processed: save the pages as images first.
- **Sub-folders** are included. Files are processed folder by folder, in name order; the `Folder` column of the results says which sub-folder a sheet came from.
- **Skipped**: other file types, files named `omr_marker.jpg`, Mac system files and folders (such as `._` files, `.DS_Store` and `__MACOSX`) and `.crator` folders.
- **Resolution**: 150-300 dpi works best. Higher resolutions work but are slower to open; **Compress scans to JPG** on Process makes compact copies.
- **Bundle folders**: the scans folder holds one folder per bundle (`MBDL001`), or is a bundle's folder itself; see [Batch names](guide:process-batch-name).
- **Output folder**: must not be the scans folder or inside it. On Windows the path of `Batches\<batch name>` in it must be under 180 characters.

### Files for drawing a template {#reference-scans-drawer}
<!-- keywords: upload sheet, drawer formats, pdf template, 80 MB, megapixels -->

- **Formats**: JPG, PNG, TIFF, BMP, WEBP or PDF (PDF pages are rendered at 200 dpi). Multi-page files show a page picker.
- **Limits**: 80 MB per file, 80 megapixels per page.
- A blank or a filled sheet both work; 150-300 dpi works best.

## Limits and defaults at a glance {#reference-limits}
<!-- keywords: limits, defaults, maximum, how many, numbers -->

| Item | Value |
|---|---|
| Batches in the results list | 60 most recent |
| Sheets shown in the Results table at once | 400 (bulk actions can cover all matching sheets) |
| Typed value saves itself after | 0.5 seconds |
| **Undo** button after a bulk action | About 7 seconds; the last 20 bulk actions are remembered until CRATOR closes |
| **Light marks** | Default Standard (Standard, Sensitive, Very sensitive) |
| **Second mark** | Default Decide (Decide, Ignore it, Flag if strong, Always flag) |
| **Unclear-mark sensitivity** | Default 8 (0 to 40) |
| Offline handwriting and ICR: flagged below | 90% sure of a character |
| **AI requests at once** | Default 8 (1 to 268; each reading sends at most 7,000 requests a minute; shown once AI is set up) |
| **Handwriting** (Process screen) | Default **With AI check** (With AI check, Without AI, Don’t read) |
| **When AI checks the handwriting** (Settings) | Default **After the reading** (After the reading, During the reading) |
| **Processing performance** (Settings) | Default **Balanced** (Balanced, Maximum, Custom: 1 up to the computer's maximum) |
| **Test on samples** | 1 to 12 sheets |
| Template upload | 80 MB, 80 megapixels per page |
| Zones outside the marker frame | Up to half a page on each side |
| Result files by default | CSV and Excel (Access off) |
| Grading files by default | Excel results and Analysis PDF |
| Default output folder | Downloads > CRATOR Results |
| A batch's files | (output folder) > CSV, Excel, Access > (batch name).csv, .xlsx, .mdb (.accdb before 23 November 2026); its own folder (output folder) > Batches > (batch name); " (2)" for a copy kept with **Keep both** |
| JPG copies | (output folder) > Compressed Files > (bundle folder), or (the folder chosen) > (bundle folder); beside the reading 4 images at a time on most computers (up to 16 logical processors with handwriting read on this computer: one per 4 processors, at a lower priority), every processor but one (at most 8) alone |
