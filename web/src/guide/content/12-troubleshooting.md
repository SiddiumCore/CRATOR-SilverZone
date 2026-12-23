---
id: troubleshooting
title: Troubleshooting and questions
icon: Question
summary: Answers to the questions people ask most, from sheets that are always flagged to lost connections, open Excel files and starting over.
keywords: [problem, help, faq, error, not working, flagged, fix, why, question, troubleshoot]
---

## A badly erased answer is flagged as two marks {#troubleshooting-erased-second}
<!-- keywords: erased answer, badly erased, two marks, second mark, ignore it -->

With **Second mark: Decide** (the default), turn **Intelligence** on in Results: the marking rules leave out what an eraser leaves (see [Decide: which marks count](guide:drawer-decide-rules)). To check close cases yourself instead, open [How marks are read](guide:process-reading), choose **Second mark: Ignore it**, then test on samples. A clearly lighter erased mark is left out. Marks close in darkness and visibly crossed-out answers are still shown to you; check those sheets. Keep **Flag if strong** when students cross out answers instead of erasing them: a cross hidden inside a filled bubble can look like a darker answer.

## A crossed-out answer still counts {#troubleshooting-crossed-out}
<!-- keywords: crossed out, crossed answer, cancelled answer, two letters, AB, both answers, X, line through, scribbled out, wrong answer, student changed the answer -->

A student filled two bubbles and crossed one out, but the answer has both letters. With **Second mark: Decide** a crossed-out bubble does not count beside another marked one, so check these points:

- **Intelligence** is off for this batch. The standard reading shows every mark: turn the switch on in Results.
- The batch was read with CRATOR 2.6.3 or earlier, when a crossed-out filled bubble still counted. See [An older batch still has the old answers](guide:troubleshooting-old-answers).
- The cross is too small. The lines should come out of the bubble clearly on both sides. An X inside a filled bubble, very short ends, or a small X in pencil beside the bubble can be missed (see [Decide: which marks count](guide:drawer-decide-rules)).
- The batch's template has another **Second mark** choice. **Ignore it**, **Flag if strong** and **Always flag** show you the question instead of deciding it.

To correct one answer, click the right bubble in Results.

## How to use this page {#troubleshooting-start}
<!-- keywords: faq, questions, help, where to start -->

Each question below has its own heading, so searching for the words you see on screen (for example *unknown set* or *markers not found*) takes you straight to the answer. The questions are grouped:

- sheets that get flagged,
- scans and alignment,
- results and files,
- handwriting,
- grading,
- speed, connection and errors.

> [!TIP]
> Before processing a large batch with a new or changed template, click **Test on samples** on the Process screen. It reads a few real sheets with exactly the same engine as a full run, and most of the problems on this page show up there in seconds.

## Sheets that get flagged {#troubleshooting-flagged}
<!-- keywords: flagged, needs review, too many flags, why flagged -->

A flag means CRATOR wants a person to look at a value. The Results screen shows the reason next to each sheet; [Review issue codes](guide:reference-issue-codes) explains every reason. The questions below cover the cases that flag many sheets at once, which usually point to a template setting.

### My paper type / set (AA, BB, CC, DD) sheets are always flagged {#troubleshooting-paper-type}
<!-- keywords: paper type, set, AA BB CC DD, booklet, test paper type, always flagged, multiple marks, B B, set code, series, version -->

**The situation.** The sheet has a *Test paper type* box with two columns of bubbles A, B, C, D. Students mark the same letter in both columns (A A, B B, C C or D D), and you want one value: `AA`, `BB`, `CC` or `DD`. Every sheet comes out flagged under **Multiple marks**.

**Why.** The block is being read across its rows: each row is taken as one answer with two options (left column, right column). A student who writes B B marks both bubbles in row B, which is two marks in one answer, so every sheet is flagged.

**The fix: read each column down, and join the columns.** In the template (open it in the drawer):

1. Draw **one** block over both columns with the **Choice** tool, so it is **4 rows × 2 columns**. (If you already have one block over both columns, select it. If auto-detect made two separate one-column blocks, delete them and draw one.)
2. In the field panel set:

| Setting | Value |
|---|---|
| **Type** | **Single choice** |
| **Used as** | **Answer-key set** |
| **Each answer is a** | **Column (options down)** |
| **Values** | `A B C D` |
| **Combine into one value** | On |
| **Column name** | `Paper_Type` |

Or do it in one click: with the block selected, click the **Paper type / set (AA, BB …)** chip under **Type**. It applies exactly these settings (it keeps your field name if it already contains *paper*, *set*, *booklet* or *type*; otherwise it names the column `Paper_Type`). See [Paper type / set quick setup](guide:drawer-paper-type) for a picture.

3. Save the template and click **Test on samples**: a sheet marked B B now reads `BB` with no flag.
4. Process the batch again with the corrected template. Batches already processed keep the template they were read with (see [Results don't show my new template change](guide:troubleshooting-template-change)).

On the Evaluate screen the set column is then `Paper_Type` and the sets are offered as `AA`, `BB`, `CC`, `DD`: the first set is named `AA`, and **Add set** adds the next one (`BB`, then `CC`, then `DD`). Each sheet is graded with the key of the set marked on it (see [Answer-key sets](guide:evaluate-sets)).

> [!NOTE]
> **Combine into one value** only appears when **Used as** is not *Question*. Set **Used as** to **Answer-key set** first if you do not see it.

> [!EXAMPLE]
> A 50-question test with four paper types. One 4 × 2 *Single choice* block, *Column (options down)*, values A B C D, combined into `Paper_Type`, used as *Answer-key set*. A student who marks C in both columns gets `CC` and is graded with set CC. A student who marks C and D gets `CD`, and one who marks only one column gets `C`: neither matches a set, so those sheets are reported as an unknown set (or graded with the set you choose under *If the set is blank or unreadable*). Correct them in Results first if you can read the intended set on the scan.

This is verified by an automated test that reads a real sample sheet both ways: read down the columns and joined, it gives `BB` with no flag; read across the rows, it is flagged as *Multiple marks*.

### Many sheets are under Unclear handwriting {#troubleshooting-unclear-handwriting}
<!-- keywords: unclear handwriting, handwriting flagged, icr, names flagged, too many unclear, offline reader, ai uncertain -->

**What it means.** A handwriting box (read offline or with AI) or an ICR box was read, but the reader was not sure of some of the letters or digits. The value is filled in; the flag asks you to check it against the scan.

- **Offline reader**: a value is flagged when the reader is less than 90% sure of at least one letter or digit, or when the box has writing but nothing could be read. A zone drawn taller than its printed box (to take in the tails of g and y) is not flagged when the box itself is empty: the box's own sides and border are not taken for writing. Ink inside the box (a stray mark, a letter tail from the line above reaching in, print showing through from the back) still flags it; **Read with AI** on the unsure boxes clears the ones AI finds empty. A box holding only a dash or a line for "none" reads as `-`, not flagged.
- **AI**: a value is flagged when the AI reader reports that box as hard to read.
- **ICR boxes**: a value is flagged when the reader is less than 90% sure of at least one character, or when its two digit readers read a box differently. With **Expected value** set to **Every box filled** a digit is accepted from 85% when both readers agree, and a **Class (1 to 12)** box from 70%. The reason names the box and the other likely reading, for example *box 7 is 7 or 1* (or *class 4 or 9*), so you only need to look at that box. In a zone whose **Expected value** is a date, a 1 is accepted from 60% (see below).

**ICR dates and mobile numbers.** On a real batch of 1,289 sheets, digits the reader was 85-90% sure of were wrong about 1 time in 15, so a flagged ICR value is worth a glance even when it looks right at first sight. Two things reduce the flags without letting more wrong values through:

- Set the zone's **Expected value** in the template (see [Expected value](guide:drawer-zone-icr)). For a date, CRATOR then checks that the date exists and flags impossible dates precisely (*Not a valid date: month 17*); because of that check, a 1 the reader hesitates over (handwritten 1s vary a lot) is accepted. On that batch the date of examination went from 945 flagged sheets to 772, and correct dates that were flagged anyway from 63% to 45%, with no more wrong dates slipping through. For a mobile number choose **Every box filled**: a number with a missing digit is then flagged as *9 of 10 boxes filled*.
- Since this version CRATOR also finds the printed boxes of a date row reliably (boxes a few pixels apart, dashes between the groups). On that batch 59 more dates were read exactly right. Process the batch again to apply it.
- For a date every student writes the same (the date of the examination), tick **Same on every sheet**: a sheet that reads the common date is not flagged, and a sheet that reads another date is flagged *Differs from other sheets* (see [Same on every sheet](guide:drawer-icr-same)).
- For a class box choose **Class (1 to 12)**: `IV`, `4th`, `04` and `4A` are then read as `4` instead of being flagged.

**Measured on that batch (1,289 sheets, October 2026).** With a 10-box mobile number (**Every box filled**), a one-box class (**Class (1 to 12)**) and an 8-box exam date (**Date: day, month, year** with **Same on every sheet**), 45% of the sheets needed no check, against none before; mobile numbers were flagged on 38% of the sheets (71% before), classes on 10% and dates on 26%. On 400 hand-checked values from that batch, no wrong value was left unflagged.

**Recent improvement.** The offline reader no longer flags a name or free-text value only because of the gap between words, or a dot, apostrophe, comma or hyphen (as in *R. K. D'Souza-Rao*). Only unsure letters or digits flag it now. On a batch of 1,289 sheets this took the flagged names from 88 down to 29, and those 29 were real problems (misreads, shifted or crossed-out names).

**To apply it to a batch read before the improvement:** open the batch in Results and choose **Read handwriting again offline…** in the **⋯** (*More actions*) menu of the top bar. It reads every sheet again on this computer, with the template saved with the batch, at no cost. Your typed corrections are kept. (**Read the boxes set to AI with AI…** would send a paid request for every sheet.)

**To work through the flags quickly:** click the **Unclear handwriting** chip. Each sheet opens zoomed to its handwriting box; type the right text if needed, press [[Enter]], or press [[V]] if the reading is right (click the scan or the table first: in the value box [[V]] types a letter).

**Printed details** (a name, class or section printed on the sheet, inside a correction window): they are never read; a sheet a student wrote on has `1` in the `Correction` column and is listed under **Printed details written on**; it is not in `Handwriting To Check`; with **Check with AI** its window goes to AI, with **With AI check**, only for a yes or no (see [The correction window](guide:drawer-printed-details)). A note such as "Absent" counts too (it is handwriting): the team finds nothing to correct. A tick or a stray mark does not count.

**If a box does not need checking at all** (for example a "remarks" line you never use), open the template, select the zone and turn off **Flag unclear handwriting for review** (see [Flag unclear handwriting](guide:drawer-flag-unclear)). *Off: the text is still read and saved, but an unsure reading does not send the sheet to review.* The setting applies to batches processed after you save the template.

> [!TIP]
> For offline boxes, set **Kind of text** to what the box holds (*Name (letters)*, *Mobile number*, *E-mail address* …). It limits what the reader may return, which removes most misreads, such as an O read in a mobile number. For an e-mail address or a mobile number, keep its check ticked: a reading that is cut short (part of it written outside the box) is then flagged and sent to AI with the unsure sheets (see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)).

### Multiple marks or unclear marks {#troubleshooting-marks}
<!-- keywords: multiple marks, double mark, unclear marks, light marks, faint pencil, thin circle, faint pen, marked but blank, erased, low confidence, sensitivity -->

**Multiple marks**: two or more bubbles are marked in an answer that allows only one. Usually a student changed their mind and did not erase well enough, or really marked two answers. Open the sheet, look at the zoomed answer and click the right bubble (or **Clear**).

If every sheet has multiple marks on the same field, the field is probably set up wrongly:

- A field where several answers are allowed on purpose (matrix match, multiple-correct questions) needs **Several marks allowed** turned on.
- A block read across the wrong way (see [the paper type question](guide:troubleshooting-paper-type)).

**Unclear marks**: a mark is close to the line between marked and empty (light pencil, a half-erased answer, a smudge). Check it and click the right bubble, or press [[V]] if it was read correctly.

If a large share of sheets have unclear marks:

- The boxes may sit slightly off the bubbles on every sheet. Open **Test on samples**, look at a few sheets, and use **Auto-calibrate** or the arrow buttons under **Calibrate**, then **Save calibration** (see [Calibrate a template](guide:templates-calibrate)).
- The template's **Unclear-mark sensitivity** (in the drawer's template settings, and in the Calibrate bar of the test window) decides how close to the line a mark must be to be flagged. The default is 8. Higher is more cautious and flags more; lower flags less. Change it in small steps and test on samples.
- The flags are all in a block another part of the sheet already gives, for example a paper type the barcode also holds: untick that block's **Flag unclear or double marks for review** in the drawer (see [Several marks and blank answers](guide:drawer-field-flags)).

Both changes apply to batches processed afterwards.

**A light mark comes out blank**: a student marked very lightly, for example a thin pen circle inside the bubble or a faint tick, and the answer is read as blank although you can see it on the scan. Set the template's [Light marks](guide:drawer-light-marks) to **Sensitive**: for any saved template in the Calibrate bar of **Test on samples**, where you see the result on the same sheets before you save, or for a drawn template also in the drawer's template settings. Answers read that way are flagged **Light marks** so you check them. **Unclear-mark sensitivity** does not help here: it never changes what is read, only which marks that are read get flagged.

### Duplicate IDs {#troubleshooting-duplicate-ids}
<!-- keywords: duplicate id, same roll number, duplicate roll, two sheets same id -->

A value in a field used as **Student ID** (for example the roll number grid) is the same on two or more sheets of the batch. The reason says which other files have it: *Same ID as another sheet (21045789 also on scan_0412.jpg)*.

- **One of them was misread or mis-marked**: open the wrong sheet, type the correct ID and press [[Enter]]. When the values differ, the flag disappears from both sheets.
- **The same student really has two sheets** (for example a re-test): verify both sheets. Verifying one sheet clears only its own flag; the other stays flagged until it is verified or corrected too.

Incomplete values (with `?`) and values with a double mark (`*`) are not compared, and only fields used as **Student ID** are checked.

### Incomplete IDs (a ? in the roll number) {#troubleshooting-incomplete-ids}
<!-- keywords: incomplete id, question mark, ? in roll number, missing digit, star in id, asterisk -->

In a roll number, date or numeric answer grid, a column inside the value has no mark, so the value is shown with `?` in that place (`12?45`). A `*` means that column has two marks. Leading and trailing empty columns are simply left out. Look at the scan, type the full value and press [[Enter]].

ICR boxes are listed here too: an empty box between written ones (*box 4 empty*, shown as `?`), or, when the zone's **Expected value** is **Every box filled**, a row with fewer filled boxes than boxes (*9 of 10 boxes filled*). A date zone with an empty box is listed under **Invalid dates** instead.

### Required blanks {#troubleshooting-required-blank}
<!-- keywords: required blank, left blank, empty field, flag when left blank -->

The field (or ICR box) is set to **Flag when left blank** in the template and nothing was marked (the ICR box is empty). Fill it in from the scan if it is visible, or verify the sheet if the student really left it empty. If the field may be left empty, turn **Flag when left blank** off in the template (for new batches).

### Wrong format (doesn't match the expected format) {#troubleshooting-invalid-value}
<!-- keywords: invalid value, wrong format, does not match the expected format, pattern, regular expression -->

The reason reads *Doesn't match the expected format* (*Wrong format* in the Status column, *Invalid value* in the result files). The field has an **Expected format (optional)** in the template (for example `^\d{8}$` for an 8-digit roll number) and the value read does not match it. These sheets are listed under the **Wrong format** chip (and under **Needs attention**). Correct the value, or fix the expected format in the template if it is wrong.

### Invalid dates (not a valid date) {#troubleshooting-invalid-date}
<!-- keywords: invalid date, not a valid date, month 13, day 31, year in the future, 2075, date boxes, icr date -->

An ICR zone whose **Expected value** is a date (see [Expected value](guide:drawer-zone-icr)) holds something that is not a real date. The reason says what is wrong: *month 17*, *day 31 in April*, *29 February 2023 is not in a leap year*, *year 2075 is in the future* (a year after next year), *year 1899 is before 1900*, or *box 3 empty*. Usually one digit was misread (a 1 read as a 7 turns month 11 into 17) or the student skipped a box. Look at the boxes on the scan and type the date; if the student really wrote that date, verify the sheet.

If every sheet is flagged, check the order: a date written DD MM YYYY needs **Date: day, month, year**, one written MM DD YYYY needs **Date: month, day, year**.

## Scans and alignment {#troubleshooting-scans}
<!-- keywords: scans, scanning, alignment, markers, image problems -->

### Alignment unsure {#troubleshooting-alignment-unsure}
<!-- keywords: alignment unsure, frame_check, skewed sheet, wrong corner marks -->

The corner marks are far from square, and the page only partly matches the template or there is no template picture to compare. The sheet is an **Error** (`Error` 1 in the result files): its answers are kept on screen for you to check, but left blank in the result files until you verify or correct the sheet.

Usual causes are a phone photo taken at a steep angle, a curled or folded sheet, a sheet of another design, or a dark square near a corner. Check the answers against the sheet; rescan flat and straight. A sheet that clearly does not match is not read at all and shows *Alignment markers not found*.

### A sheet printed on another form {#troubleshooting-other-form}
<!-- keywords: another form, different form, wrong form, other form, wrong template, print does not match, mixed sheets, all sheets are errors, probably another form -->

Forms of one family often have the same corner marks, so a sheet of another form lines up well, but its bubbles stand in other places. CRATOR therefore compares the print of the sheet with the template's picture. When other print stands where the template has its bubbles, the sheet is an **Error** and listed under **Alignment unsure**, with the reason *the print on this sheet does not match the template, so it is probably another form and the answers read from it are wrong*. Its answers are blank in the result files (`Error` 1), and its scan goes to **Error_files** with the other errors.

- **One or a few sheets**: they were mixed into the wrong bundle. Put them in a folder of their own and process that folder with the template of their form. Do not mark such a sheet as verified: that would put its wrong answers into the result files.
- **Nearly all sheets**: the template or the folder is the wrong one. See [A batch processed with the wrong template](guide:troubleshooting-wrong-template) for what to do. The Process screen warns about this before the start: see [These scans do not look like this template](guide:process-template-other-form).

Pale, dirty or folded sheets of the right form are read as before. The comparison needs corner markers, bubbles and the template's picture of its sheet; without them nothing is compared. It finds most sheets of another form, but not all: when the other form is empty where the template has its bubbles, or its bubbles happen to stand in the same places, the sheet is still read.

### A batch processed with the wrong template {#troubleshooting-wrong-template}
<!-- keywords: wrong template, wrong form, process again, start again, right template, put the scans back, move the scans back, processed_files, error_files, all sheets are errors, wrong answers -->

Do not use the result files of such a batch. Most of its sheets are errors with blank answers, but some may have been read all the same, with wrong answers. So process **all** its sheets again:

1. **Put the scans back**, if they were moved out after the run. In Explorer, open **Processed_files**, select the folders of this batch (only the folders), cut them, and paste them into the scanned sheets folder. Do the same with **Error_files**. A bundle that is in both becomes one folder again. (Both folders are inside the scanned sheets folder, unless you chose another place; the finished panel and Results have buttons that open them.)
2. On **Process**, choose the same scanned sheets folder and, with **Change**, the right template. The yellow note under the template should be gone.
3. Click **Start processing**. The batch has the same name as before, so CRATOR asks: choose **Replace it**. The new results take the place of the wrong ones.

Do not choose only **Error_files** as the scanned sheets folder: the sheets that were read with the wrong template are in **Processed_files** and would keep their wrong answers.

### Corner markers not found {#troubleshooting-markers}
<!-- keywords: corner markers not found, alignment markers not found, markers missing, error sheets, could not find four corner markers, unaligned -->

CRATOR lines every scan up with the template using the printed corner markers. When it cannot find all four, or the marks found clearly do not line up the sheet with its template, the sheet is an **Error**: the Status column says *Markers not found*, the sheet panel says *Corner markers not found (sheet not read)*, the result files say *Alignment markers not found*, and the sheet is listed under **Errors**. Nothing can be read from it, and the viewer shows it unaligned.

Common causes:

- A marker is cut off: the scanner cropped the page, the sheet was placed crooked, or a corner is folded or torn.
- A marker is covered by a stamp, a staple, ink or a shadow.
- The scan is very skewed, very small (low resolution) or a phone photo on a dark table.
- The sheet is not the one the template was made for.

What to do:

1. Look at the scan in the viewer: you can usually see which corner is the problem.
2. Rescan the sheet flat and straight with all four markers fully visible (150-300 dpi works best), put it in a folder and process that folder, or
3. Type the values by hand in Results and verify the sheet (the editor says *You can still type the values by hand and mark the sheet verified.*).

If **most** sheets fail, the template is the problem rather than the scans: open **Test on samples** to confirm, and check the template's alignment.

**When drawing a template**, the drawer says *Could not find four corner markers (...)* and suggests what to do: for a phone photo choose **Photo with markers**; for a sheet without corner marks choose **Page edges** or **Already aligned**; a straighter scan also helps. See [Alignment](guide:drawer-alignment).

**When designing a sheet**, keep the corner markers large enough (they cannot be made smaller than 6 mm) and keep the clear space around them empty; the designer does not let elements touch it. See [Corner markers](guide:designer-markers).

### A barcode or QR code is not read {#troubleshooting-barcode}
<!-- keywords: barcode not read, qr not read, codes not read, unread barcode, scan barcode -->

The sheet is under **Codes not read** and the barcode column is blank. Check:

- **The zone covers the whole code**, with a little white space around it, on every sheet. Printed codes can move a little between sheets. In the template, select the zone and click **Read code**: it reads the code on the reference sheet and fits the zone to it.
- **Barcode type**: if a specific type is chosen and the sheets carry another, nothing is read. Choose **Any common barcode** when unsure.
- **Scan quality**: thin bars need a sharp scan. Scan at 300 dpi, avoid heavy JPG compression, and make sure the code is not crossed out, stamped or creased.

For the few sheets that still fail, search the file in Results and type the code by hand. If some sheets legitimately have no code, turn off **Flag sheets where the code cannot be read** for that zone (for new batches).

### "Image could not be opened" {#troubleshooting-unreadable}
<!-- keywords: image could not be opened, image not opened, image could not be read, unreadable, corrupt file, damaged image -->

The file could not be opened as an image (damaged, empty, or not really an image although it has an image extension). The Status column says *Image not opened* (*Image could not be read* in the result files) and the sheet is listed under **Errors**. Open the file yourself to check it, rescan or re-copy it, and process it again, or type its values by hand.

### The boxes sit off the bubbles on every sheet {#troubleshooting-offset}
<!-- keywords: offset, boxes off bubbles, misaligned overlay, shifted, calibrate, auto-calibrate -->

If the overlay is shifted the same way on every sheet (a common result of a different printer or scanner), calibrate the template: **Test on samples** > **Calibrate** > **Auto-calibrate** (or move every box with the arrows), check a few sheets, then **Save calibration**. A built-in template is copied first, because built-in templates cannot be changed. Process the batch again afterwards.

### "No sheet images were found" {#troubleshooting-no-images}
<!-- keywords: no sheet images found, empty folder, pdf scans, wrong folder -->

*No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in the input folder.* The scans folder (and its sub-folders) has no image files CRATOR can read. PDF files are not processed: export the pages as images first (most scanner software can save JPG or TIFF directly). See [Supported scans](guide:reference-scans).

## Results and files {#troubleshooting-results}
<!-- keywords: results, files, csv, excel, output -->

### Results don't show my new template change {#troubleshooting-template-change}
<!-- keywords: template change not applied, old template, edited template, new box not read, template saved with the run, re-process -->

Each batch keeps a copy of the template **as it was when the batch was processed** (in its `.crator` folder). The Results screen, **Read handwriting** and grading all use that copy, so the batch always matches what was read. Changing the template in the library afterwards (a new box, a renamed column, a different setting) does not change batches already processed.

To apply a template change to scans you already processed:

1. Save the changed template and check it with **Test on samples**.
2. On the Process screen, choose the same scans folder and the same template, and click **Start processing**.
3. The output folder already has this batch: CRATOR says what it holds and offers **Keep both** (the new one is saved as “E2_E4_M3_M5 (2)”) or **Replace it** (see [When the batch is already in the output folder](guide:process-replace-warning)).

> [!WARNING]
> Processing again into the same results folder replaces reviewer corrections. Finish reviewing after the final processing, not before.

### An older batch still has the old answers {#troubleshooting-old-answers}
<!-- keywords: old batch, old answers, new rules, marking rules changed, read again, reprocess, crossed out still counts, free, no cost, without ai, processed_files, update -->

An update can change the marking rules (see [Decide: which marks count](guide:drawer-decide-rules)). Batches that were already read keep their answers. Opening, saving or grading an old batch does not change them. To get the answers of the new rules, read the sheets again:

1. On the Process screen, choose the folder where the scans are now. After a run they are usually in **Processed_files** inside the scans folder; you can choose that folder itself. Its scans stay where they are.
2. Choose the same template, with **Second mark** on **Decide**.
3. Under **Handwriting** choose **Without AI**. Nothing is sent to Google and nothing is paid. **Don’t read** is free too and faster, when you only need the answers.
4. Click **Start processing**. CRATOR says that the output folder already has this batch. Choose **Keep both**: the new reading is saved as, for example, “E2_E4_M3_M5 (2)”.
5. If you grade in CRATOR, grade the new batch.

> [!WARNING]
> Reading again without AI does not bring back what AI read before: in the new batch the handwriting is read on this computer, and the corrected values of the printed details stay blank. They are still in the earlier batch, so do not choose **Replace it** for a batch AI has read. **With AI check** would send the sheets to Google again, and you would pay again.

### My corrections are not in the CSV or Excel file {#troubleshooting-corrections-missing}
<!-- keywords: corrections missing, excel not updated, csv old values, edits not exported -->

Corrections are saved as you make them, but the result files are only rewritten when you click **Save result files** on the Results screen (they are also rewritten after **Read handwriting**). Click it, then reopen the file. Grading always uses the corrections, with or without this step.

### "Excel file is open" errors {#troubleshooting-file-open}
<!-- keywords: file is open, permission denied, access is denied, close excel, cannot write, locked file -->

Windows does not let a program replace a file that is open in Excel (or Access). Whenever CRATOR rewrites a file you have open, that file cannot be replaced:

| Where | What you see |
|---|---|
| **Save result files** on the Results screen | *A result file is open in another program (Excel?). Close it and try again.* |
| **Export selected** | *The results folder cannot be written to (is a file open in Excel?). Close it and try again.* |
| End of processing | The run finishes and is saved, but the open file keeps its previous results, with the warning *Final Exam.xlsx is open in another program (Excel?), so it still has the previous results. Close it, then click Save result files on the Results screen.* Close the file and click **Save result files**. |
| Grading | If the Excel or CSV results file is open, grading stops (**Grading failed**) with a message that mentions the file and *Access is denied* or *Permission denied*. If a PDF is open, grading finishes without it and the notes say *The analysis PDF could not be written: ...*. |

Close the file in Excel and try again. Nothing is lost:

- Files are written under a temporary name first and then swapped in, so the old file is never left half-written.
- If processing stopped while writing the files, the sheets were already read and saved. Open the batch in Results and click **Save result files** once Excel is closed.

### Where are my results? {#troubleshooting-where-results}
<!-- keywords: where are results, find results, output folder, downloads, crator results folder -->

Unless you chose an **Output folder** on the Process screen, results go to **Downloads > CRATOR Results**: the files in its **CSV**, **Excel** and **Access** folders, named after the batch's bundles and its number of sheets (for example `CSV\E2_E4_M3_M5_1928.csv`; batches processed before 14 November 2026 without the number), and the batch's own folder in **Batches**. The scans themselves are in **Processed_files** and **Error_files** after a run (see [Scans after reading](guide:process-scans-after)). A batch processed before 11 November 2026 is in a folder named after its scans folder, for example `Downloads\CRATOR Results\Exam-Oct`.

The quickest ways to open the folder:

- Results screen, folder icon > **Open results folder**,
- the results list, **⋯** > **Open folder**,
- the finished-run panel on the Process screen, **Open folder**.

The files are named after the folder (`Exam-Oct.csv`, `Exam-Oct.xlsx` …). See [Output files](guide:reference-output-files) for every file.

### A batch is missing from the results list {#troubleshooting-missing-run}
<!-- keywords: missing from list, batch gone, results disappeared, list empty -->

The list leaves out folders that were deleted, moved or renamed, and folders whose `.crator` folder is missing. It also keeps only the 60 most recent batches. If the folder still exists, click **Open results folder** on the results list and choose it.

### How do I start over? {#troubleshooting-start-over}
<!-- keywords: start over, reset, redo, begin again, undo all corrections, re-process, restore previous results, crator.prev -->

Pick the case that fits:

- **Undo all corrections on a batch, keep the reading**: in Results tick the header checkbox (and **Select all N matching**), then **⋯ > Revert corrections…**. Values go back to what was read from the scans and verified marks are removed.
- **Read the scans again** (for example after changing the template): process the same scans into the same results folder. The batch is replaced; CRATOR asks first when there is review or grading work in it.
- **Take a batch off the list**: results list, **⋯ > Remove from list**. Files are kept.
- **Delete a batch completely**: delete its results folder in File Explorer.

A run you stop (or one that fails) never touches the results already in the folder: the new results are only swapped in when a run completes. After a completed re-run, the previous run record is kept as a backup in the `.crator.prev` folder until the next run.

> [!NOTE]
> To go back to the previous results after a re-run: close CRATOR, rename the `.crator` folder (for example to `.crator.replaced`), rename `.crator.prev` to `.crator`, start CRATOR, open the batch and click **Save result files**.

### Access database was not created {#troubleshooting-access}
<!-- keywords: access not created, mdb missing, accdb missing, access export skipped, microsoft access database engine, could not be replaced, open in another program, read-only mdb, older accdb left -->

The Access file needs Microsoft Access or the free Microsoft Access Database Engine on Windows (on a Mac, the complete CRATOR app). Without it, the finished panel says *Access database was not created: ...*, and a text file named `<folder>_ACCESS_EXPORT_WARNING.txt` in the results folder explains what to install. The CSV and Excel files are created as usual. Install the engine, then click **Save result files** in Results.

When the reason is *The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again.*, the `.mdb` file in the **Access** folder is open in Access (or read-only). The same message appears on the finished panel, after **Save result files** and after reading handwriting in Results; the CSV and Excel files are still updated, and on the Results screen the message also says when the Access file in the folder is the older one. Close the database (or make the file writable) and click **Save result files**.

When the notes say *The older Access file ... .accdb could not be removed (it is open in another program or read-only), so it was left beside the new ... .mdb*, the batch was processed before 23 November 2026 and its old `.accdb` is open in Access. The new `.mdb` is written and current. Close the `.accdb` and click **Save result files** to have it removed, or delete it yourself.

## Handwriting {#troubleshooting-handwriting}
<!-- keywords: handwriting, ai, offline reader, names, contact details -->

### The handwriting columns are blank {#troubleshooting-handwriting-blank}
<!-- keywords: handwriting blank, names empty, mobile empty, contact columns empty, stop handwriting only, continue reading handwriting -->

If the batch was processed with **Handwriting** set to **Don’t read**, open it in Results and click **Read handwriting**: it reads the handwriting boxes of the whole batch on this computer without reading the bubbles again, and keeps your corrections. See [Read handwriting after processing](guide:results-read-handwriting).

If one box's columns are blank on every sheet, that box probably holds several values (a parent's name, a mobile number and an e-mail address in one box): only AI reads such a box, so **Without AI**, or **With AI check** without an AI key on this computer, leaves it blank. Results says so in a line under the top bar, with **Read with AI** once AI is set up (see [Boxes only AI can read](guide:results-handwriting-ai) and [Set up AI (optional)](guide:settings-gemini)). Or give each value its own box inside the zone in the template (see [Several values: a box for each value](guide:drawer-value-boxes)), or draw one zone per value, so the offline reader can read them.

If only some sheets are blank, their reading failed (the finished panel says *Handwriting could not be read on N sheet(s)*). Click **Retry handwriting (n)** in Results. If a reading stopped part-way, the button is **Continue reading handwriting (n left)**: it reads only the sheets not read yet.

If you clicked **Stop handwriting only** during processing (or the handwriting process ended early), the sheets read before the stop keep their handwriting and the rest are blank. The finished panel says *Handwriting reading stopped after N sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest.* Click **Continue reading handwriting (n left)** in Results: the sheets already read are not read again, so with AI they are not paid for twice. When the stop came before any sheet was read, the panel says *Handwriting reading did not finish; its columns were left blank.* and Results offers **Read handwriting**.

### Handwriting is read on the processor although the computer has a graphics card {#troubleshooting-handwriting-card}
<!-- keywords: graphics card not used, GPU not used, handwriting slow, reading on the processor, graphics card stopped -->

The line on the **Handwriting** row of the Process screen says why, in brackets. **Settings > Read handwriting on the graphics card** says which card CRATOR found, whether it can use it and why not; after updating the graphics driver, press **Check now** there to test the card in about a minute without starting a run (see [This computer's graphics card, and Check now](guide:settings-graphics-check)).

| Line | What to do |
|---|---|
| "(turned off in Settings)" | Set **Read handwriting on the graphics card** to **Automatic** in [Settings](guide:settings-handwriting-card). |
| "(the graphics card is in use by another reading)" | Another reading had the card first. Nothing to do: this reading uses the processor; it only takes longer. |
| "(no graphics card this reader can use was found)" | Windows shows no graphics card CRATOR can use. Either the computer has none, or its driver is not installed (Device Manager then shows only "Microsoft Basic Display Adapter"), or the computer is being used through Remote Desktop. Install the card's driver, or run CRATOR at the computer itself. |
| "(the graphics card could not be used)" | The card or its driver refused the reader (for example a driver too old for DirectML). Update the graphics driver, then press **Check now** in Settings. |
| "(the graphics card reader did not start)" | The part of CRATOR that drives the card did not start in time. Process again; if it repeats, set **Read handwriting on the graphics card** to **Off**. |
| "The graphics card stopped (...); reading continues on the processor" | The words in brackets say why: the card or its driver failed, stopped answering, became much slower (for example out of memory), or the run was slower with the card than without it ("this run was slower with the card than without it"; graphics built into the processor often is). Update the graphics driver; close programs that use the card (games, video editors) during a run. |
| "The graphics card gave a wrong answer (...); what it read is read again on the processor, and reading continues on the processor" | The card computed wrongly (its answer was not numbers that add up, or differed from the processor's on a batch checked). CRATOR stopped using it for this reading and read again on the processor every sheet it had read without a check. Update the graphics driver; if it happens again, set **Off**. |
| "(150 sheets: the graphics card pays off from about 300 sheets)" | A small reading: on so few sheets the card's start and its checks take longer than it saves. Nothing to do. |
| "Reading handwriting on the processor" with nothing in brackets | This installation reads on the processor only (it has no graphics card part). |

On the processor a reading only takes longer. What the graphics card's checks guarantee, and the one case they cannot rule out, is in [Read handwriting on the graphics card](guide:settings-handwriting-card).

### Read handwriting fails or is not offered {#troubleshooting-handwriting-fails}
<!-- keywords: read handwriting error, no ai key, input folder not available, no handwriting zones, read with ai not offered -->

| Message | What to do |
|---|---|
| *No AI key is set up on this computer. Set up AI in Settings, or read the handwriting offline.* | The batch reads its boxes set to AI with AI (it was processed with **With AI check** and **During the reading** while AI was set up, or read with AI here) and the key is gone. Set up AI again (see [Set up AI (optional)](guide:settings-gemini)), or choose **Read handwriting again offline…** in the **⋯** menu. |
| *No handwriting box of this run can be read offline: each holds several values, which only AI can read.* | Read it with AI (**Read with AI**, once AI is set up), or type the values while reviewing. |
| *The offline handwriting reader is not installed (onnxruntime).* | Parts of CRATOR are missing: reinstall CRATOR. |
| *The scans of this batch are no longer where they were read or moved to: ...* | Put the scans back where they were processed from, or where CRATOR moved them (**Processed_files**, **Error_files**). |
| *This run's template has no handwriting zones.* | The batch's template had no handwriting boxes when it was processed. Add them to the template and process the batch again. |
| *Handwriting extraction stopped with an error. See .crator/handwriting.log in the results folder.* | Open that log file for the cause. |
| **Read with AI** is not shown | It appears only for a batch read offline whose template has a box set to AI that holds several values without a box for each, and only once AI is set up (otherwise the line offers **Add an AI key**). To read the boxes set to AI with AI anyway, use **Read the boxes set to AI with AI…** in the **⋯** menu. Boxes set to Offline are always read offline: to read one with AI, set it to AI in the template and process the batch again. |
| *The template saved with this run could not be read.* | The `.crator\template` folder is damaged or missing; copy the whole results folder back from a backup. |

While a reading of the batch is still running (it continues if you leave Results), the top bar shows its progress (for example *Reading 640/1,289*) and **Stop reading** instead of the button, also after you come back to the batch. Wait for it to finish, or stop it and continue later.

The button is also not shown when every sheet has already been read; **Read handwriting again…** in the **⋯** (*More actions*) menu re-reads everything. Sheets whose corner markers were not found cannot have their handwriting read either: type those values by hand.

## Grading {#troubleshooting-grading}
<!-- keywords: grading, evaluate, answer key, scoring -->

### Grading says "unknown set" {#troubleshooting-unknown-set}
<!-- keywords: unknown set, unkeyed set, not scored, set not found, scored zero, default set, no answer key yet -->

Each sheet is graded with the answer key of the set marked on it (read from the field chosen under **Which field tells the set?**). A sheet is reported as an **unknown set**, scored 0 and left out of ranks and statistics when:

- the set read on it is blank, unreadable or matches no set you created (for example the sheet says `CD`, or `B` while your sets are `AA`–`DD`), and **If the set is blank or unreadable** is set to **Report it (score 0)**,
- its set exists but has no answers yet (the notes then say *N sheets use set BB, which has no answer key yet; they are scored 0 and flagged*).

To fix it:

1. Make sure there is a set for every value the sheets carry, named exactly as the sheet reads it (upper or lower case does not matter). With a joined paper type the names are `AA`, `BB`, `CC`, `DD`; **Add set** offers them in order.
2. Enter the answers for every set in use.
3. Correct the set column on sheets that were misread: in Results, filter or search, tick the sheets and use **Set value…** on the set column.
4. Optionally choose a set under **If the set is blank or unreadable** (**Use set AA**, for example); those students are graded with it and flagged *Set unreadable or not marked (default set used)*. See [If the set is blank or unreadable](guide:evaluate-sets-default).
5. Grade again.

If the paper type itself is read wrongly (two marks on every sheet), see [the paper type question](guide:troubleshooting-paper-type).

### Some students are missing from the grades {#troubleshooting-absent}
<!-- keywords: absent, excluded, not graded, missing students, error sheets in grading -->

Sheets with the status **Error** (markers not found, image unreadable) have no answers. Depending on **Unreadable sheets** in the grading settings they are left out (**Leave out**, the default; counted as *Excluded (OMR errors)*) or listed as *Absent / unreadable* with a total of 0 and no rank (**Count as absent**). Fix or type those sheets in Results first, then grade again. Sheets that still need review are graded with their current values and flagged *OMR review pending* in the results file.

## Speed, connection and errors {#troubleshooting-system}
<!-- keywords: slow, speed, connection, crash, error page -->

### Processing is slow {#troubleshooting-slow}
<!-- keywords: slow processing, speed up, faster, workers, sheets per minute, takes long -->

- **Processing performance** in **Settings > Processing defaults**: **Balanced** uses the number of workers chosen for your computer, **Maximum** every worker it can run (fastest when nothing else runs), and **Custom** a number of your own. See [Processing performance](guide:settings-workers).
- **Close other heavy programs** while a large batch runs.
- **Copy the scans to this computer** first. Reading thousands of files from a network share or a slow USB stick can be the slowest part.
- **Shrink very large scans**: big TIFF files take longer to open. **Compress scans to JPG** on Process makes compact copies, one folder per bundle (see [What to do](guide:process-what-to-do)); test the copies on a few sheets before reading them instead of the originals.
- **Handwriting**: it is read in its own process beside bubble reading, and the run finishes only when it is done. Read on this computer, it uses a few reader processes, so fewer workers read the bubbles; checked by Google, the result files come a few minutes after the reading. For the fastest answers, process with **Handwriting** set to **Don’t read** and use **Read handwriting** in Results later. During a run, **Stop handwriting only** (on the Handwriting row) stops the handwriting part and lets bubble reading finish; the sheets read so far keep their handwriting, and **Continue reading handwriting (n left)** in Results reads the rest later.
- **Test on samples** shows *About N ms per sheet on one thread*, a quick way to compare templates.

The Processing panel shows one clock for the whole run, and each part's speed and time left. The first seconds of a large batch are slower while the worker processes start.

### The agent connection was lost {#troubleshooting-connection}
<!-- keywords: reconnecting, connection lost, agent stopped, connecting, agent not running, offline -->

CRATOR runs as a small program on your computer (the *agent*) with the screens in a browser window. If the screens cannot reach it for a few seconds, a card says *Reconnecting to CRATOR… The local agent stopped answering. Your unsaved work on this page is kept; it continues as soon as CRATOR is back.* The sidebar shows **Connecting** instead of **Agent connected**.

- If CRATOR is busy with something large (a big export or report), wait: it reconnects by itself.
- If you closed CRATOR, or the computer went to sleep, start CRATOR again. The page reconnects automatically and your unsaved work on the page is still there.

If the agent was not running when the page was first opened, the page shows *Start CRATOR on this computer* with download links instead. Start CRATOR (CRATOR.exe on Windows, OMR CRATOR on a Mac) and keep the page open. After **Exit CRATOR** the tab says **CRATOR is closed** and stays closed: start CRATOR again and it opens a new tab (or click **Use this tab again**). See also [The connection to CRATOR](guide:getting-started-connection).

### Folder windows and browser tabs {#troubleshooting-windows-tabs}
<!-- keywords: folder window, browse, popup, pop-up, behind the browser, several windows, already open, many tabs, new tab, two tabs -->

- **The folder window.** **Browse** opens one folder window at a time, in front of the browser. While it is open every **Browse** button shows a spinner; choose a folder there or click **Cancel** in it. If another button says "The folder window is already open", it is open from this or another CRATOR tab: look for it on the taskbar. (In version 2.3.2 and earlier a window could open behind the browser, and each extra click opened another one after the first was closed.)
- **Browser tabs.** CRATOR opens a tab when you start it, once it is ready; starting it again while it runs opens one tab again, so you can get CRATOR back after closing its tab. It opens no tab after an update (the tab you updated from reloads) and none for a quick double click. Close any CRATOR tab you do not need; they all show the same CRATOR.

### "Could not store the Gemini API key securely" {#troubleshooting-ai-key-store}
<!-- keywords: api key, ai key, could not store, objects of type bytes, unicode, credential manager, key not saved -->

Up to version 2.3.2, pasting the AI key in **Settings** on Windows failed with "Could not store the Gemini API key securely: Objects of type 'bytes' can not be converted to Unicode." Update CRATOR and paste the key again; until then the key file works (see [Add, replace or remove the key](guide:settings-gemini-windows)). If Settings says "Windows did not keep the key exactly as it was pasted. Paste it again.", paste the key again.

### "This screen ran into a problem" {#troubleshooting-screen-error}
<!-- keywords: screen ran into a problem, crash, reload, blank screen -->

One screen failed while the rest of CRATOR still works. *Your files and saved work are safe.* Click **Reload**, or pick another screen in the sidebar. If it happens again in the same place, note what you clicked and the message shown, and report it.

### "Processing could not start" and other start messages {#troubleshooting-start-errors}
<!-- keywords: processing could not start, ai key needed, start error, template problem -->

| Message | What to do |
|---|---|
| *This template reads handwriting offline, but the offline reader is not installed (onnxruntime). Turn handwriting off or reinstall CRATOR.* | Choose **Off** for **Handwriting**, or reinstall CRATOR. |
| *Sheet output folder cannot be the input folder or inside the input folder. Pick a separate output folder.* | Choose a results folder outside the scans folder. |
| *The output folder path is too long for Windows with this batch's name, “E2_E4_M3_M5” (190 characters with “Batches”, at most 180) ...* | Choose an output folder with a shorter path, for example `D:\Output`, or process fewer bundles at a time. |
| *No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in the input folder.* | See ["No sheet images were found"](guide:troubleshooting-no-images). |
| *This template has no fields or zones yet. Add them in the Templates screen first.* | Finish the template first. |
| *Processing was stopped. Start again to process the folder from the beginning.* | A stopped run does not continue where it left off; the previous results in the folder are untouched. |

When a run stops with an error, **Show recent logs** in the run panel shows the last lines CRATOR wrote, which usually say why.
