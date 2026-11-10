---
id: process
title: Process sheets
icon: Play
summary: Every control of the Process screen - template, test on samples, calibration, folders, dated results folders, result files, handwriting (As set in the template, Offline only or Off), processing performance, live progress, the finished panel and errors.
keywords: [process, run, start processing, scan, batch, read sheets, OMR run, test, calibrate, output folder, dated folder, workers, processing performance, handwriting, as set in the template, offline only, offline, ai, progress]
---

## What the Process screen is for {#process-overview}
<!-- keywords: process screen, run a batch, read scans, process sheets -->

**Process** turns a folder of scanned sheets into results. You choose a template and the scans folder, test the template on a few real sheets, and start. CRATOR reads every bubble, barcode, QR code and ICR box, and the handwriting boxes (each the way it is set in the template: on this computer, or with AI), then writes the CSV and Excel files into the results folder and tells you how many sheets need a human look.

Process is the screen CRATOR opens on. Your choices (template, folders, file types, handwriting, processing performance) are remembered for next time.

## A quick tour {#process-tour}
<!-- keywords: layout, panels, overview, screen parts -->

![The Process screen: Template, Sheets (with Name) and Output panels on the left with the start bar below; the Ready checklist and Recent results on the right, one batch with its AI progress](shot:process-tour)

| Part | Where | What it does |
|---|---|---|
| **Template** panel | Left, top | Shows the template in use and what it reads. **Test on samples** and **Change** are in its header. |
| **Sheets** panel | Left | **Scanned sheets folder**, **Save results to**, and whether a new run replaces the previous results or gets a new dated folder. |
| **Output** panel | Left | Result files (CSV, Excel, Access), **Handwriting** (when the template has handwriting boxes), **Processing performance**, and **Use defaults**. |
| Start bar | Left, bottom | The template name, "scans folder → results folder", and **Start processing** (or **Stop** while running). |
| Run panel | Right, top | **Ready** with a checklist before a run, live progress during a run, then **Finished**, **Stopped** or **Stopped with an error**. |
| **Recent results** | Right | The last five batches; click one to open it in Results. |

The small **?** next to the title **Process sheets** opens this chapter of the guide.

## Template panel {#process-template}
<!-- keywords: template panel, current template, which template, sheet layout -->

The template tells CRATOR where everything sits on the sheet: the corner markers, the bubble blocks and the zones (barcodes, QR codes, ICR boxes, handwriting, image crops). Choose the template that matches the printed sheet exactly.

### The current template {#process-template-card}
<!-- keywords: template card, thumbnail, template facts, questions count, badges, built-in -->

The panel shows:

- a picture of the sheet, with a magnifier button (**Preview larger**) in its corner;
- the template's name and what it reads as small chips, for example **50 questions**, **3 barcodes**, **1 handwriting box** (in this order: questions, barcodes, QR codes, ICR boxes counted by character box, handwriting boxes; a template with none of these shows its number of fields, for example **4 fields**);
- its description, if it has one;
- the tip "Tip: test on 5 sheets after changing a template. It takes a second and shows exactly what a full run will read."

The panel header has two buttons:

| Button | What it does |
|---|---|
| **Test on samples** | Opens **Test on sample sheets** to read a few real sheets with this template. See [Test on sample sheets](guide:process-test). |
| **Change** | Opens **Choose a template**. See [Choose a template](guide:process-template-change). |

Both are unavailable while a run is going ("Wait for the current run to finish"). **Test on samples** is also unavailable when the template has a problem.

### How marks are read {#process-reading}
<!-- keywords: light marks, second mark, decide, marking rules, ignore it, flag if strong, always flag, reading settings, defaults -->

Under the current template, click **How marks are read** to open or close the settings. It starts closed and shows one line with your choices: **Light marks: Standard · Second mark: Decide (every answer by the marking rules)** with the defaults, or for example **Light marks: Standard · Second mark: Flag if strong** with another choice. CRATOR remembers whether you left it open or closed in this browser. The Process screen, sample test window and drawer share that choice.

![How marks are read opened: Light marks and Second mark with word captions under each example](shot:process-reading)

The section has two settings with pictures from a test scan:

- **Light marks**: "How faint a mark can be and still count. It only fills in blank answers." Choose **Standard**, **Sensitive** or **Very sensitive**. With **Decide** a line under the levels says "With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off). The marking rules read faint marks in questions themselves." See [Light marks](guide:drawer-light-marks).
- **Second mark**: "When a question has more than one mark, or a mark that is hard to judge." Choose **Decide** (the default), **Ignore it**, **Flag if strong** or **Always flag**. See [Second mark](guide:drawer-second-mark).

A choice saves immediately with the template. The status changes from **Saving...** to **Saved**. Both controls are unavailable during saving and while sheets are being processed. **Test on samples** and future batches use the saved settings. Each run keeps its own template for later re-reads.

For a built-in template, a change is saved as your own copy and that copy is selected for processing. **Use defaults** restores Light marks to **Standard** and Second mark to **Decide**; the message offers **Undo**.

Each picture says what happens: **Counted**, **Left out** or **Shown to you**. For a pair, **Counted** means the darker answer is kept. **Shown to you** means you check the question. With **Decide** a pair says **Fill only** (the second mark is left out) or **Both count** (the answer has both letters). The lines below the pictures show the number counted or shown, for example **Counts 7 of these 13 example marks.**, **Shows you 3 of these 6 examples.** or, with Decide, **Counts both marks in 3 of these 6 examples and never shows you the question.**

### Choose a template {#process-template-change}
<!-- keywords: change template, choose template, pick template, select template, search templates, template picker, manage templates -->

Click **Change** to open **Choose a template**: "The template tells CRATOR where every bubble, barcode and handwriting box is on the sheet."

![Choose a template: the search box and the template cards, with the template in use marked In use](shot:process-template-picker)

- **Search templates**: type part of a name or description (for example `100` or `survey`) to narrow the cards. If nothing matches you see "No templates match. Try another name, or create a template in the Templates screen."
- **Click a card** (or press [[Enter]] or [[Space]] on it) to use that template. The window closes and the Template panel shows your choice. While you point at a card it says **Use this template**.
- **In use** marks the template that is selected now.
- **Preview larger** (the magnifier on a card) opens the sheet full size. See [Preview a template larger](guide:process-template-preview).
- **Manage templates** closes the window and opens the Templates screen. **Close** (or [[Esc]]) closes it without changing anything.

Each card shows the template's facts in one line (for example "50 questions · 3 barcodes · 1 handwriting box") and small badges:

| Badge | Meaning |
|---|---|
| **Built-in** | Comes with CRATOR; cannot be changed (calibrating or editing it saves your own copy). |
| **Designed** / **Drawn** / **Imported** / **Custom** | Your own template: made in the designer, drawn on a scan, imported from a file, or other. |
| Barcode icon | The template reads one or more barcodes. |
| QR icon | The template reads QR codes. |
| Signature icon | The template has handwriting or ICR boxes. |
| Pen nib icon | The template has a printable design (made in the designer). |

### Preview a template larger {#process-template-preview}
<!-- keywords: preview, zoom template, larger, lightbox, full size, use this template -->

The magnifier on the template picture (**Preview larger**: "Opens the sheet full size. Scroll to zoom, drag to move.") opens a large preview of the sheet.

- Scroll to zoom at the pointer, drag to move, double-click to switch between fit and 100 %.
- The buttons at the bottom zoom out, show the zoom level (click it for 100 %), zoom in and fit to the window.
- **Previous** and **Next** (or [[←]] and [[→]]) step through the templates (opened from **Choose a template**: only those matching the search); "3 of 7" shows where you are.
- The header shows the template's facts and badges, and **In use** for the selected one.
- **Use this template** selects the shown template for processing (opened from the Template panel, "Template selected for processing" confirms it; opened from **Choose a template**, the window also closes). It is unavailable while a run is going, or when the template has a problem.
- **Close** or [[Esc]] closes the preview.

### No template, or a template that cannot be used {#process-template-problems}
<!-- keywords: no template yet, create a template, template problem, cannot be used, warning on template -->

- **No template yet**: shown when the library is empty. Click **Create a template** to open the Templates screen and draw or design one.
- **A template with a problem** (its file cannot be read or is not valid) shows a warning line with the reason under its name. **Start processing** and **Test on samples** stay unavailable, and choosing it in the picker shows "“name” cannot be used" with the reason. Open it on the Templates screen to fix it, or choose another template.
- If the template list cannot be read, a message "Templates could not be loaded" appears with the reason.

## Test on sample sheets {#process-test}
<!-- keywords: test, test on samples, sample sheets, try template, check template, preview results, dry run -->

**Test on samples** reads a few real sheets "with exactly the same engine as a full run, so you can confirm the template before processing thousands." Use it every time you change the template, the scanner or the print run. Running a test changes nothing on disk; only **Save calibration** changes the template.

![Test on sample sheets: the sample list with status badges, the scan with the read marks, and the values read](shot:process-test-dialog)

### Run a test {#process-test-run}
<!-- keywords: sample folder, number of sheets, run test, how many sample sheets -->

| Control | What it does |
|---|---|
| **Sample folder** | The folder to take sample sheets from. It starts as your **Scanned sheets folder**. **Browse** picks another one; the folder you pick here also becomes the Process screen's **Scanned sheets folder**. |
| **Sheets** | How many sheets to read: 1 to 12 (default 5). |
| **Run test** | Reads the sheets. CRATOR picks sheets spread evenly through the folder, so you see the start, middle and end of the batch. |

Before the first test the window says "Pick a few filled sheets". Use filled sheets, not blank ones: a blank sheet cannot show whether marks are read.

### Read the test result {#process-test-result}
<!-- keywords: test result, OK need review errors, ms per sheet, values list, scan viewer, colours, teal bubble -->

After **Run test**:

- **Badges**: "5 OK", "1 needs review", "1 error", and "About 40 ms per sheet on one thread (full runs use every core)." (your numbers will differ).
- **Sample list** (left): every sample sheet with its status (**OK**, **Needs review**, **Error**). Click one to show it.
- **Scan** (middle): the sheet as CRATOR aligned it. Bubbles read as marked are filled in teal. A field with a problem has an amber box (dashed amber for an unclear or light mark). Zones show their name and the value read. Scroll to zoom, drag to move; the buttons zoom out, zoom in, **Fit page** and **Zoom to selected field**.
- **Values** (right): every column of the template with the value read, or "blank", and any problem in words (for example "Multiple marks" or "Code not read"). Problems that concern the whole sheet are listed at the top.

Click a value in the list, or a field on the scan, to select it: the scan zooms to that field. If a sheet's corner markers were not found, the scan says "Alignment markers were not found on this sheet, so it is shown unaligned."

Handwriting in a test is read box by box, as a run with the **Handwriting** choice of the Output panel would read it, and a line under the badges says how:

| Choice | The test | The line says |
|---|---|---|
| **As set in the template** | Boxes set to Offline are read on this computer; boxes set to AI are read with AI: one request per sample sheet. Testing the same sheets again (for example after a calibration change) reuses the answers, so it costs nothing more. Until AI is set up, the boxes set to AI are read as a run without AI reads them: offline when they hold one value, left blank when they hold several. | "The boxes set to AI were read with AI, as set in the template: one request per sample sheet (testing the same sheets again reuses the answers)." and, when the template also has boxes set to Offline, "The boxes set to Offline were read offline." If AI cannot answer for some sheets, it adds why. Without AI: "AI is not set up on this computer, so the boxes set to AI were read offline, as a run reads them." (a box that holds several values: "AI is not set up on this computer, so “Contact details” stays blank: it holds several values, which only AI can read."). With no box set to AI: "Handwriting read offline, as set in the template." |
| **Offline only** | Reads on this computer every box that holds one value or has a box for each value, boxes set to AI too; a box that holds several values without a box for each stays blank. | "Handwriting read offline: Offline only is chosen on the Process screen." (and, for example, "“Contact details” holds several values, which only AI can read: it stays blank.") |
| **Off** | Reads no handwriting. | "Handwriting is not read: Off is chosen on the Process screen." |

So a test sends a box to AI only when that box is set to AI, **As set in the template** is chosen and AI is set up. Then a note under **Run test** says so before you start ("The boxes set to AI are read with AI, as set in the template: one request per sample sheet. Choose Offline only on the Process screen to test without AI."). A box set to Offline is never sent to AI. Moving the boxes while calibrating reuses the AI answers of the same sheets; moving a zone itself (in the drawer) reads it again.

What to look for:

- The teal marks sit exactly on the bubbles the student filled, on every sample.
- Roll numbers, barcodes and other codes are read correctly.
- No field is flagged on every sheet. A flag on every sheet usually means the boxes sit slightly off the bubbles: [calibrate](guide:process-calibrate).

### Looks right - process all {#process-test-proceed}
<!-- keywords: process all, looks right, proceed, start from test -->

When the test looks right, click **Looks right - process all**. The window closes and processing starts on the whole **Scanned sheets folder**, with the settings of the Process screen (just like **Start processing**).

- The button appears once a test has run and a scans folder is chosen.
- It is unavailable while a calibration change is not saved ("Save the calibration first").

**Close** (or [[Esc]], or the cross) closes the window without processing.

## Calibration {#process-calibrate}
<!-- keywords: calibrate, calibration, offset, shift, boxes off bubbles, misaligned, nudge, auto-calibrate, unclear-mark sensitivity, flag sensitivity, light marks, scanner shift -->

Different scanners and printers can shift the printed content by a few pixels relative to the corner markers. The template is still right, but every box sits a little off the bubbles, so marks are read less clearly and are flagged as unclear on every sheet. Calibration moves all boxes of the template at once to fix this.

The **Calibrate** bar appears in the test window after a test, for templates saved in the library. (A template that is still being drawn is adjusted in the drawer instead.)

![The Calibrate bar: Use defaults, Auto-calibrate, the four move arrows with the current offset, Unclear-mark sensitivity, Discard and Save calibration after a change, and Light marks with its example bubbles](shot:process-calibrate)

Every change is applied to the same sample sheets straight away (after a short pause), so you see the effect before you save.

### When to calibrate {#process-calibrate-when}
<!-- keywords: when calibrate, unclear marks everywhere, boxes shifted, new scanner -->

- The teal marks or the boxes on the scan sit visibly beside the bubbles, in the same direction on every sample sheet.
- The same fields are flagged "Unclear mark" on most sample sheets.
- You changed scanner, printer or print shop for this batch.

Do not calibrate to fix one bad sheet; that is a review job.

### Auto-calibrate {#process-calibrate-auto}
<!-- keywords: auto calibrate, automatic, find offset -->

**Auto-calibrate** searches for the position where the filled marks on the sample sheets line up best with the bubbles, and moves the boxes there. It takes about a second for five sheets. It then says either:

- "The boxes already sit on the marks. No change needed." (very small differences are ignored, because marks are never perfectly centred), or
- "Moved the boxes 6 px right, 4 px up (marks read 12% more clearly)." If it adds "The search reached its limit; check the result and run it again if needed.", click **Auto-calibrate** once more.

Auto-calibrate needs filled sheets; it works from the marks.

### Move every box by hand {#process-calibrate-nudge}
<!-- keywords: nudge, move left, move right, move up, move down, arrows, pixels -->

The four arrow buttons (**Move left**, **Move up**, **Move down**, **Move right**) move every box by 2 pixels of the template page. The text next to them shows the total, for example "4 px right, 2 px up", or "not moved". The offset can go up to 40 pixels in each direction; an arrow is greyed out at the limit.

> [!EXAMPLE]
> On every sample the teal marks sit just to the left of the printed bubbles. Click **Move right** twice ("4 px right") and watch the marks settle on the bubbles.

### Unclear-mark sensitivity {#process-calibrate-sensitivity}
<!-- keywords: unclear-mark sensitivity, unclear mark sensitivity, flag sensitivity, low confidence, unclear mark threshold, cautious, margin, too many flags, too few flags -->

**Unclear-mark sensitivity** (0 to 40, default 8): "Asks you to check a mark that is almost on the line between filled and empty. It never changes an answer. Higher means more to check." With **Decide** its tooltip adds "With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off)." It is the same setting as **Unclear-mark sensitivity** in the drawer's template settings.

- Raise it if light or half-erased marks slip through without a flag.
- Lower it if clean sheets are flagged "Unclear mark" too often.

It changes only which marks are flagged, not which bubble is read as marked. To read fainter marks, use **Light marks**.

### Light marks {#process-calibrate-light-marks}
<!-- keywords: light marks, faint marks, thin circle, sensitive, very sensitive, marked but blank, not read -->

Open **How marks are read** in the Calibrate bar to see **Light marks** (**Standard**, **Sensitive**, **Very sensitive**; default **Standard**): "How faint a mark can be and still count. It only fills in blank answers." Each example says **Counted** or **Left out**. The line below says, for example, **Counts 7 of these 13 example marks.** Choose **Sensitive** when you can see a light answer on a sample scan but its value says "blank". The same samples are read again and any extra answers are shown to you to check. See [Light marks](guide:drawer-light-marks).

You can also change **Second mark** here. Its pictures say **Fill only** or **Both count** with **Decide**, **Counted** for a darker answer kept, or **Shown to you** for a question to check. See [Second mark](guide:drawer-second-mark).

### Save, discard or use defaults {#process-calibrate-save}
<!-- keywords: save calibration, discard, calibrated copy, built-in copy, use defaults calibration -->

As soon as the offset, Unclear-mark sensitivity, Light marks or Second mark differs from the template, two buttons appear:

- **Discard**: "Goes back to the calibration saved in the template."
- **Save calibration**: writes the offset, Unclear-mark sensitivity, Light marks and Second mark choices into the template. For your own template you see "Calibration saved". A built-in template stays unchanged: CRATOR saves a copy named, for example, "Olympiad, 50 questions (calibrated)" and says "Saved as "Olympiad, 50 questions (calibrated)". Built-in templates stay unchanged, so the calibration was saved as your own copy." The Process screen switches to the saved template.

**Use defaults** (top right of the bar) sets the offset to 0, Unclear-mark sensitivity to 8, Light marks to **Standard** and Second mark to **Decide**, with **Undo**. If any saved setting differs from these defaults, click **Save calibration** to keep the change.

## Sheets panel {#process-sheets}
<!-- keywords: sheets panel, folders, input, output, scans folder -->

"Scans can be JPG, PNG, TIFF, BMP or WEBP; sub-folders are included". Both folders are chosen with **Browse**, which opens your system's folder window. Both are locked while a run is going.

The folder window opens in front of the browser, over the middle of the CRATOR window; it can take a moment to appear. One folder window opens at a time: while it is open, every **Browse** button shows a spinner and waits, and other buttons that open one say "The folder window is already open. Choose a folder there, or close it first." Choose the folder (or click **Cancel** in the folder window) and the buttons are free again.

### Scanned sheets folder {#process-input-folder}
<!-- keywords: input folder, scans folder, scanned sheets folder, choose folder, browse, sub-folders -->

The folder that holds the scans. Every image in it and in all its sub-folders is read, sorted by folder and file name. Files named `omr_marker.jpg` are skipped. CRATOR never changes or adds anything in this folder.

> [!EXAMPLE]
> `D:\Scans\Final Exam` with sub-folders `Section A`, `Section B` and `Section C`: all three sections are processed in one run, and the `Folder` column of the results tells you which section each sheet came from.

### Save results to {#process-output-folder}
<!-- keywords: output folder, results folder, save results to, where results go, clear output -->

The results folder. Leave it empty to use the default (below), or click **Browse** to choose a folder. The cross (**Clear**) next to a chosen folder goes back to the default.

Rules:

- It cannot be the scans folder or a folder inside it.
- On Windows the full path must be shorter than 180 characters.
- The result files are named after this folder (for example `Final Exam.csv` and `Final Exam.xlsx`).

The help line under it says "Results in this folder are replaced when you run again." When the folder already has results, CRATOR asks first and offers a new folder beside it: see [When the folder already has results](guide:process-replace-warning). To keep every run instead, choose **New dated folder for each run** (below).

### Replace previous results, or a new dated folder for each run {#process-output-dated}
<!-- keywords: new dated folder, dated folder, keep previous results, replace previous results, each run new folder, date and time folder, history -->

Under **Save results to** you choose what happens when you process again:

| Option | What happens |
|---|---|
| **Replace previous results** (default) | Each run writes into the results folder itself. When it already has results CRATOR asks first, offering a new folder beside it; replaced results are kept as a backup in `.crator.prev`. |
| **New dated folder for each run** | Each run writes into a new folder inside the results folder, named after the scans folder with the date and time of the run, for example `Final Exam 2026-10-05 14.30`. Nothing is replaced, so CRATOR does not ask. |

With **New dated folder for each run**, the help line shows the name the next run gets ("Each run gets a new folder inside it, for example “Final Exam 2026-10-05 14.30”. Earlier results are kept."), and the start bar shows it after the arrow. A second run in the same minute gets " (2)" added. The result files are named after the dated folder (for example `Final Exam 2026-10-05 14.30.csv`), every dated folder appears on its own in **Recent results** and on the Results screen, and each can be graded on its own. The folder path must still be shorter than 180 characters on Windows, so keep the results folder short (for example `D:\Results`).

### The default results folder {#process-output-default}
<!-- keywords: default output, Downloads, CRATOR Results, default folder -->

With **Save results to** empty, results go to a folder named after the scans folder inside **Downloads > CRATOR Results** ("Default: a folder named after the input, inside Downloads > CRATOR Results."). The grey text in the box shows the full path.

**Name (optional)**, under the scans folder: a name for this batch, for example *Delhi schools, day 2*. The Results screen lists the batch by this name, with its folder under it, so you can tell your batches apart. The folder and the result files keep their names. You can change the name later on the Results screen (see [Name a batch](guide:results-batch-name)).

| Scans folder | Default results folder |
|---|---|
| `D:\Scans\Final Exam` | `C:\Users\<you>\Downloads\CRATOR Results\Final Exam` |
| `E:\Class 10 Maths` | `C:\Users\<you>\Downloads\CRATOR Results\Class 10 Maths` |

Until you choose a scans folder the box says "Choose an input folder first", and the help line "Choose the scanned sheets folder first. Results then go to a folder named after it, inside Downloads > CRATOR Results, unless you choose another folder here."

> [!TIP]
> To keep the results of an earlier run, choose **New dated folder for each run**, or a different results folder before processing the same scans again (for example `Final Exam - run 2`).

## Output panel {#process-output}
<!-- keywords: output panel, output settings, formats, handwriting, workers -->

The Output panel decides which files are written, how handwriting is read, and how many workers read the sheets. All its controls are locked while a run is going ("Settings are locked while sheets are being processed"). The same result files, handwriting choice and processing performance are also in [Settings > Processing defaults](guide:settings-processing); both places change the same setting.

### Result files: CSV, Excel, Access {#process-formats}
<!-- keywords: CSV, Excel, xlsx, Access, accdb, formats, file types, output files -->

| Option | Default | What you get |
|---|---|---|
| **CSV** | Always on (cannot be turned off) | `<folder>.csv`: one row per sheet, every value as text (leading zeros kept), readable by any program. |
| **Excel (.xlsx)** | On | `<folder>.xlsx`: the same table with coloured cells (yellow needs review, red error, blue edited) and a **Run info** sheet. |
| **Access (.accdb)** | Off | `<folder>.accdb`: the same table as an Access database. Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

Columns, unless the template sets another order or other titles (**Column order** on the Results screen or **Columns** in the drawer: every column can be moved and renamed, see [Column order](guide:results-column-order)): `File`, then the template's columns (in the order of the drawer's **Layers** list: top to bottom, or as arranged there by dragging; or the order saved for the template), then `Error`, `Status`, `Review Notes`, `Folder`, `File Path`. With Second mark **Decide**, each question holds one answer, from the reading the Results screen's **Intelligence** switch shows (on for a new batch: the marking rules' answers), and `Status` and `Review Notes` are of that reading too (see [Intelligence](guide:results-intelligence)). `Error` is 1 for a sheet that goes to a person (the image could not be opened, the corner markers were not found, or the alignment is unsure) and 0 for every other sheet; an Error row leaves its bubble answers blank, while codes and handwriting stay so you can find the sheet. For a template with handwriting or ICR boxes, the last column is `Handwriting To Check`: the box values of the sheet that are still flagged after reading (and after AI, when it was used), for example `Email_ID, Mobile_Number`, blank when there are none; no other column moves for it.

If Access cannot be created, CSV and Excel are still written, a file ending in `_ACCESS_EXPORT_WARNING.txt` explains why, and the finished panel may show "Access database was not created: ...".

### Handwriting: As set in the template, Offline only or Off {#process-handwriting}
<!-- keywords: handwriting, read handwriting, as set in the template, offline only, offline, ai, off, per box, read with, box setting, side panel, contact details, name, email, mobile, free text, several values, left blank -->

![The Output panel of a template whose handwriting boxes are all set to Offline, with AI set up: the result files, Handwriting with As set in the template chosen and its explanation, Read offline first, then send to AI with When the batch is done on Google batch, half price, Processing performance and Use defaults](shot:process-output-panel)

**Handwriting** appears only when the template has handwriting boxes (free handwriting such as a name or an e-mail address). Each box is read the way it is set in the template; Offline only stops a run from using AI.

Every handwriting box has its own **Read with** setting in the template, **Offline** or **AI**: in the side panel of the [drawer](guide:drawer-zone-handwriting) or on the Data tab of the [designer](guide:designer-handwriting). The choice here decides what this run does with it:

| Choice | Boxes set to Offline | Boxes set to AI |
|---|---|---|
| **As set in the template** (default) | Read on this computer. Free; nothing leaves the computer. | Read with AI: one request per sheet, using your AI key. Until AI is set up: read offline when the box holds one value or has a box for each value, left blank otherwise. |
| **Offline only** | Read on this computer. | No AI this run: read offline when the box holds one value or has a box for each value, left blank otherwise. |
| **Off** | Not read: the column stays blank. | Not read: the columns stay blank. |

A box set to Offline is never sent to AI, whatever you choose here. When no box of the template is set to AI, **As set in the template** and **Offline only** read exactly the same, so only **As set in the template** and **Off** are shown.

Point at a choice for a short explanation. The line under the choice says what will happen, for example:

- Every box set to Offline: "Every handwriting box on this template is set to Offline: read on this computer by 7 reader processes beside the bubble workers. Free; nothing leaves this computer." (the number depends on your computer).
- Boxes set to Offline and boxes set to AI, with AI set up: "Boxes set to Offline are read on this computer; boxes set to AI are read with AI: one request per sheet, using your AI key." (every box set to AI: "Every handwriting box on this template is set to AI: read with AI beside bubble reading, one request per sheet, using your AI key.")
- Boxes set to AI while AI is not set up: "AI is not set up, so the boxes set to AI are read offline. Add an AI key to read them with AI." The link opens a pop-up with the key box (see [Set up AI (optional)](guide:settings-gemini)); you stay on the Process screen. When a box set to AI holds several values, the line names it: "AI is not set up: boxes set to AI that hold one value are read offline, and “Contact details” (several values) stays blank."
- **Offline only**: "No AI this run: boxes set to Offline, and boxes set to AI that hold one value or have a box for each value, are read on this computer by 7 reader processes beside the bubble workers. Free; nothing leaves this computer."
- **Off**: "Handwriting columns stay blank. You can read them later on the Results screen."

**Read offline first, then send to AI** (a switch under the choice, on by default; shown when a box can be read offline and Handwriting is not **Off**): "Every handwriting box is read offline first, free. Then AI reads the sheets, as chosen below." With it on, the run reads like **Offline only** (the line under the choice starts "First, no AI: ..."; a box that holds several values stays blank unless each value has its own box). Under it, **When the batch is done** chooses what happens next, even if you leave the Process screen:

- **Google batch, half price** (the default): every sheet's boxes set to AI go to Google in one batch, at half the price of reading them now (boxes set to Offline send only their unsure values). Google answers within minutes to hours (at most a day; 2,726 sheets took about 7 minutes in November 2026); CRATOR asks every 30 seconds while Google reads, lays AI's answers over the offline readings as each part comes in, and only then writes the result files, so no half-read file reaches anyone. You can process the next batch meanwhile and follow them all on the Results screen (see [Google batch: AI at half price](guide:results-google-batch)). The finished panel says "Sent to AI in a Google batch, at half price. CRATOR asks Google every 30 seconds while it reads; Results shows how far it is, and the result files are written when the answers are in." If nothing could be sent (for example no AI key), it says why, and the result files are written at once with the offline readings.
- **Unsure sheets now**: only the sheets with unsure handwriting go to AI, at once and at the full price (see [Read only unsure handwriting with AI](guide:results-handwriting-unsure-ai)). The finished panel says "The unsure handwriting is being read with AI now; Results shows its progress.", or why nothing was sent (for example "This batch has no unsure or crossed-out handwriting boxes to read with AI.").
- **Later, from Results**: nothing goes to AI by itself; the Results screen offers both.

Without an AI key the switch still reads offline and says "This computer has no AI key yet: the batch is read offline, and nothing goes to AI until a key is added." with **Add an AI key**. "Unsure" includes an e-mail address or a mobile number that is not in its form, when the template checks it (see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)); AI is sent the picture of the whole handwriting box, so it also reads writing that ran past a value's own box, and it reads every value of a sheet's boxes set to AI, the sure ones too. What AI cannot read either stays flagged, and the result files list it in their last column, `Handwriting To Check`. CRATOR remembers the switch and the choice; **Use defaults** puts back **Read offline first** with **Google batch, half price**.

Bubbles, barcodes, QR codes, ICR boxes (one character per box) and image crops are always read, whatever you choose.

Handwriting that CRATOR is not sure about is flagged "Handwriting unclear" so the sheet shows up for review (unless the box's **Flag unclear handwriting for review** option is turned off in the template). The offline reader flags a value only when it is unsure of letters or digits, not because of spaces, dots, apostrophes, commas or hyphens in a name or free-text box.

### Boxes that hold several values {#process-handwriting-several}
<!-- keywords: several values, contact band, only ai can read, left blank, set up ai, offline unavailable -->

The offline reader reads one value per box. A box that holds several values (for example the contact band of the built-in **Olympiad, 50 questions** template: parent's name, mobile number, e-mail and WhatsApp name in one box) is always set to AI, and only AI can read it, unless each value has its own box inside it: then the offline reader reads each value from its own box (see [Several values: a box for each value](guide:drawer-value-boxes)), and the rest of this section does not apply to it. The template is never changed for this; CRATOR only decides, for each run, which boxes a reader can read.

- With **Offline only**, such a box is left blank, and a line under the choice names it: "“Contact details” holds several values, which only AI can read: it stays blank." (two boxes: "“A” and “B” hold …"; more: "3 boxes (“A”, “B”, “C”) hold …"). When AI is set up it adds "Choose As set in the template to read it with AI." The finished panel repeats it: "The handwriting box “Contact details” was left blank: it holds several values, which only AI can read."
- With **As set in the template** while AI is not set up, it is left blank too (see the line above), and the finished panel says, for example, "AI is not set up on this computer, so “Class” was read offline and “Contact details” was left blank (it holds several values, which only AI can read)."
- When every handwriting box of the template holds several values and AI is set up, **Offline only** is greyed out (pointing at it says "No handwriting box on this template can be read offline: it holds several values."); if it was chosen before, **Off** is selected instead.
- When every box holds several values and AI is not set up, there is nothing to choose: the panel says, for example, "“Contact details” holds several values, which only AI can read, so its columns are left blank. Add an AI key to read it." The link opens the key pop-up.

### Why As set in the template is the default {#process-handwriting-why}
<!-- keywords: as set in the template default, why, default handwriting, offline only, cost, privacy, no internet -->

Whoever makes the template decides, box by box, which reader suits it: **Offline** is free, needs no internet and sends nothing anywhere, and it reads names, classes, dates and numbers in their own boxes well; **AI** is for writing that is hard to read and for a box that holds several values. **As set in the template** follows that. Choose **Offline only** for a batch that must not use AI (no internet, or no cost): the boxes set to AI that hold one value are then read offline. Choose **Off** when you only need the answers and the roll number (the Results screen can read the handwriting later, without reading the bubbles again). CRATOR remembers your choice; **Use defaults** sets it back to **As set in the template**. (A choice saved by an earlier version of CRATOR became **As set in the template** once.)

### Speed with handwriting {#process-handwriting-speed}
<!-- keywords: handwriting speed, slow handwriting, how long, AI speed, offline speed -->

- Bubble reading never waits for handwriting: the two run side by side in separate processes, and the run finishes when both are done.
- **Boxes read offline**: one reader process keeps up with roughly 700 sheets per minute that have four handwriting boxes. CRATOR uses a quarter of your processors for this (between 2 and 8 reader processes), so **Balanced** uses a few fewer workers for bubbles.
- **Boxes read with AI**: the speed depends on your internet connection, on the AI service, and on **AI requests at once** in [Settings](guide:settings-gemini-concurrency) (default 8). It is usually slower than bubble reading, so the bubble count reaches the total first and the run panel shows **Writing results** while the handwriting bar catches up.

### Skipped handwriting? Read it later in Results {#process-handwriting-later}
<!-- keywords: read handwriting later, after processing, forgot handwriting, results read handwriting -->

If you processed with **Off**, open the batch in [Results](app:results). When the template saved with the batch has handwriting boxes that were not read yet, the top bar has **Read handwriting**: it reads only those boxes for every sheet, offline, without reading the bubbles again, and updates the result files. Boxes that hold several values are not read this way (only AI can read them: the line under the Results top bar offers **Read with AI**).

Other states of the same button:

- **Retry handwriting (n)**: handwriting was read, but failed on n sheets. It reads only those sheets again.
- **Continue reading handwriting (n left)**: a reading stopped part-way, for example after **Stop handwriting only** during processing or **Stop reading** on the Results screen. It reads only the sheets not read yet, including any that failed. Sheets already read are kept and are not read again (with AI, not paid for again).
- No button: every sheet was read.

Retry and Continue use the reader the batch was processed with: each box as set in the template for a batch processed with **As set in the template** while AI was set up, offline for a batch processed with **Offline only**, **Off**, or without AI set up. So a reading on the Results screen never sends a box to AI you did not choose (batches processed with an earlier CRATOR version are read as their template says). Once a reading has finished, the top bar's **More actions** menu (the three dots) has **Read handwriting again offline…** and **Read the boxes set to AI with AI…**, which read every sheet again; with AI that means a new request for every sheet.

See [Read handwriting after processing](guide:results-read-handwriting).

It always uses the template saved with the batch. Boxes you add to the template afterwards are not read this way; process the batch again for that.

### Processing performance {#process-workers}
<!-- keywords: workers, threads, cores, CPU, speed, parallel, how many workers, recommended, balanced, maximum, custom, processing performance -->

**Processing performance** sets how many sheets CRATOR reads at the same time (workers):

| Option | What it does |
|---|---|
| **Balanced** (default) | The number of workers CRATOR recommends for this computer and template: fast, and the computer stays responsive. The line under it shows the number, for example "Uses 18 workers." |
| **Maximum** | Every worker this computer can run, for example "Uses 27 workers, the most this computer supports." Fastest on a computer that does nothing else; other programs may feel slow during the run. |
| **Custom** | Choose the number yourself: a box with **−** / **+** appears beside the choice, from 1 up to the maximum ("Up to 27 workers on this computer."). It starts from the number that was in use. Type a number and press [[Enter]]; [[↑]] and [[↓]] in the box step by one ([[Shift]] with an arrow steps by ten). |

Point at an option for a short explanation.

- **The maximum** is the number of logical processors minus one for the system, minus what handwriting reading needs: offline reader processes when boxes are read offline, a little headroom when boxes are read with AI. The line then says so, for example (offline, 28 logical processors) "Uses 13 workers (some processors are kept for reading handwriting offline).", "Uses 20 workers, the most while also reading handwriting offline." and "Up to 20 workers on this computer while it is also reading handwriting offline."
- **Balanced** is about two thirds of the maximum, at least 8 and at most 20 (never above the maximum). It follows the template and the handwriting choice: switching handwriting to **Offline only** can lower it.
- CRATOR never uses more than the maximum, even if a higher **Custom** number was saved earlier.

| Computer | Maximum | Balanced |
|---|---|---|
| 8 logical processors | 7 | 7 |
| 16 logical processors | 15 | 10 |
| 16 logical processors, handwriting read offline | 11 | 8 |
| 28 logical processors | 27 | 18 |

When to change it: keep **Balanced** for everyday batches; choose **Maximum** on a computer that does nothing else during the run; use **Custom** with a lower number if the computer becomes slow to use during a run (for example while you work in other programs).

### Use defaults {#process-use-defaults}
<!-- keywords: use defaults, reset output, restore output settings -->

**Use defaults** at the top right of the Output panel ("Puts the output settings back to their default values.") sets:

- result files: **CSV** and **Excel (.xlsx)** on, **Access (.accdb)** off;
- **Handwriting**: **As set in the template** (only considered when the template has handwriting boxes);
- **Processing performance**: **Balanced**.

It does not change the template, the folders or the choice under **Save results to**. "Defaults restored" appears with **Undo**. The link is greyed out when everything already uses the defaults ("Already using the defaults") and while a run is going.

## Start processing {#process-start}
<!-- keywords: start, start processing, run, begin, go -->

The start bar at the bottom left shows the template name and "scans folder → results folder" (or "Choose the scanned sheets folder to begin"). With **New dated folder for each run**, the name after the arrow is the dated folder the run will make.

**Start processing** is available when a template without problems, a scans folder and a results folder are set, and nothing is running. When you click it, CRATOR:

1. checks whether the results folder already holds reviewed or graded results and asks before replacing them (not with **New dated folder for each run**, which replaces nothing);
2. looks for the AI key when a box set to AI is to be read with AI (without one, those boxes are read offline, or left blank when they hold several values without a box for each: a run never fails for lack of a key), and checks that the offline reader is installed when a box is read offline;
3. starts reading. The run panel switches to live progress.

### The Ready panel {#process-ready}
<!-- keywords: ready, checklist, before you start, nothing is running, template chosen, folder chosen -->

Before a run, the run panel is **Ready** ("Nothing is running") with a short checklist of what the run needs:

| Line | Ticked when | It shows |
|---|---|---|
| **Template** | A template without problems is chosen. | Its name (or "Not chosen", with **Choose**). A template with a problem shows a red warning sign and "name: cannot be used". |
| **Scanned sheets folder** | A scans folder is chosen. | The folder's name (or "Not chosen", with **Choose**, which opens the folder window). |
| **Results folder** | A results folder is known, and (on Windows) its path is short enough. | The folder's name, "(default)" when it is the default folder, or "New dated folder in name" with **New dated folder for each run**. Before a scans folder is chosen: "Follows the scanned sheets folder". When the path would be longer than 180 characters (with the dated folder added, when there is one), a red sign and, for example, "Path too long for Windows once the dated folder is added: shorten it by 12 characters.". |

When all three are ticked, **Start processing** is available.

If something is wrong, a red message appears above the start bar; see [Troubleshooting](guide:process-troubleshooting).

### When the folder already has results {#process-replace-warning}
<!-- keywords: replace results, overwrite, process and replace, existing results, new folder, (2), corrected sheets, verified, graded, .crator.prev, backup, two bundles -->

If the results folder already has results, whatever they are, CRATOR says what is there before it processes, for example:

**This folder already has results** *“Exam” holds the results of 1,289 sheets from the scans folder “EBSR002”, processed 1 Nov 2026, 2:30 pm with “Testing it now”. They include 12 corrected sheets, 30 verified, grading settings. Processing into it replaces those results and their files; they are kept as a backup only until the next run. To keep both, save this batch to a new folder beside it, “Exam (2)”.*

- **Save to “Exam (2)”** (the main button): this batch goes to a new folder beside the chosen one, named after it with the next free number ("(2)", "(3)" ...). The old results stay as they are. Only this run goes there: **Save results to** keeps the folder you chose.
- **Replace them**: processes into the folder and, when the run finishes, replaces the old results (including any corrections, verified marks and grading settings, which belong to the old results).
- **Cancel**: nothing happens.

This keeps a second bundle from replacing the first one's files when both are processed into the same folder by mistake: the message names the scans folder the existing results came from. The previous results are kept once, in `.crator.prev`, until the next run into the same folder; a run that is stopped or fails never replaces them. With **New dated folder for each run** nothing is replaced, so the question never comes.

## Live progress {#process-progress}
<!-- keywords: progress, sheets per minute, rate, time left, ETA, elapsed, speed, remaining -->

![The run panel during processing: sheets done, the progress bar, Sheets / min, Time left and Elapsed, and the handwriting bar](shot:process-running)

While a run is going, the run panel shows:

| Item | Meaning |
|---|---|
| Title | **Processing**, then **Writing results** once every sheet is read (the files are being written), or **Stopping** after you click **Stop**. The template name is under it. |
| "128 of 400 sheets" | Sheets read so far, out of all sheets found in the folder. |
| Progress bar | The same as a bar. It moves back and forth until the total is known. |
| **Sheets / min** | The current speed, measured over the last few seconds. |
| **Time left** | The remaining sheets divided by the current speed. Shows "-" until the speed is known and while results are written. |
| **Elapsed** | Time since you clicked start. |
| Status line | What happens now, for example "Writing result files", "Writing Excel workbook" or "Creating Microsoft Access database". |

The whole screen is locked during the run: the template, folders and output settings cannot change until it ends.

### Handwriting progress and Stop handwriting only {#process-progress-handwriting}
<!-- keywords: handwriting progress, stop handwriting only, AI progress, offline progress, failed handwriting, what was read is kept, continue reading handwriting -->

When handwriting is read in the same run, a **Handwriting (offline)**, **Handwriting (AI)** or **Handwriting (AI and offline)** row shows "260 / 400" (and "· 3 failed" if some sheets could not be read) with its own bar.

**Stop handwriting only** (under the handwriting bar while it is reading) stops handwriting reading but lets bubble reading finish. The handwriting read before the stop is kept: those sheets get their handwriting values in the result files, and the cells of the sheets not reached yet stay blank. The finished panel says, for example, "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest."

On the Results screen the batch then offers **Continue reading handwriting (n left)**, which reads only the sheets that were not read: the sheets already read are not read again, so with AI they are not paid for twice. If the stop came before any sheet was read, the panel says "Handwriting reading did not finish; its columns were left blank." and Results offers **Read handwriting** instead. A handwriting process that ends early by itself (for example after an error) is treated the same way as a stop. See [Skipped handwriting? Read it later in Results](guide:process-handwriting-later).

### Stop {#process-stop}
<!-- keywords: stop, cancel run, abort, interrupt -->

**Stop** (red, in place of **Start processing**) stops the whole run: bubble reading and handwriting. The panel shows **Stopping**, then **Stopped**: "Processing was stopped. Start again to process the folder from the beginning."

- A stopped run does not continue later: starting again processes the whole folder from the first sheet.
- Results that were already in the results folder stay exactly as they were.

### Leaving the screen during a run {#process-leave}
<!-- keywords: leave screen, switch screen, close browser, background, come back, reload page -->

The run continues if you open another screen, reload the page or close the browser tab. When you come back to Process while it is still going, the run panel picks it up again. **Elapsed** keeps counting from the real start of the run, and **Sheets / min** reappears after a few seconds. If it finished meanwhile, the run panel shows **Ready** and the batch is listed under **Recent results** (and the Results badge shows its flagged sheets).

**Exit CRATOR** in the sidebar does stop the run.

## The finished panel {#process-finished}
<!-- keywords: finished, done, complete, results ready, counts, review flagged sheets, browse results, grade, open folder, open Excel -->

![The finished panel: OK, Need review and Errors, the speed line, and the buttons to review, grade and open the files](shot:process-finished)

When the run ends, the panel shows **Finished** with the template name, three counts, a summary line and buttons:

- "400 sheets in 6s at about 3,900 sheets per minute (5 × 2 workers)." (a run shorter than a second says "in under a second"). The workers part shows how CRATOR split the workers into processes × threads per process (batches of fewer than 48 sheets, or fewer than 4 workers, run in one process). When the workers do not divide evenly it says, for example, "(9 workers in 4 processes)": every worker is used, and some processes read with one thread more.

| Button | What it does |
|---|---|
| **Review 8 flagged sheets** | Shown when sheets need review or have errors. Opens Results for this batch with the **Needs attention** filter. |
| **Browse results** | Shown instead when nothing is flagged. Opens Results for this batch. |
| **Grade with an answer key** | Opens Evaluate for this batch. |
| **Open folder** | Opens the results folder in your file manager. |
| **Open Excel** | Opens the Excel file (when Excel was written). |

If the counts cannot be read at that moment (for example another program holds the batch's files open), the panel still says **Finished**, with "Processing finished. The sheet counts could not be read here; open the results to see them." and **Browse results**.

### What the counts mean {#process-counts}
<!-- keywords: OK, need review, errors, counts meaning, flagged, status -->

| Count | Meaning |
|---|---|
| **OK** | Every field was read clearly. |
| **Need review** | At least one problem: multiple marks, an unclear mark, a light mark read because of the template's Light marks setting, an incomplete ID, a value in the wrong format, a code not read, a required field left blank, a duplicate roll number, unclear handwriting, or a handwritten date that is not a real date. |
| **Errors** | CRATOR could not read the sheet properly: the corner markers were not found, or the image could not be read. You can still check and type its values on the Results screen. |

The counts include handwriting: a sheet whose handwriting is unclear counts under **Need review**. The same numbers appear in the Results list and the CSV `Status` column, and the Results badge in the sidebar shows **Need review** plus **Errors**.

### Warnings after a run {#process-warnings}
<!-- keywords: warning, handwriting could not be read, Access database was not created, handwriting did not finish, file is open in another program, previous results, excel open -->

Yellow notes under the summary line point out partial problems. The results are still complete otherwise.

| Warning | What to do |
|---|---|
| "Handwriting could not be read on 3 sheet(s); those cells are blank. The Results screen offers Retry handwriting for sheets that can be read again." | Use **Retry handwriting (n)** on the Results screen, or type the values while reviewing. With AI, check the internet connection first. |
| "The handwriting box “Contact details” was left blank: it holds several values, which only AI can read." | The run used **Offline only**, and this box holds several values. Process with **As set in the template** (AI set up), use **Read the boxes set to AI with AI** on the Results screen, or type the values while reviewing. See [Boxes that hold several values](guide:process-handwriting-several). |
| "AI is not set up on this computer, so “Class” was read offline and “Contact details” was left blank (it holds several values, which only AI can read)." | **As set in the template** was chosen, but no AI key is set up, so the boxes set to AI were read as **Offline only** reads them. Set up AI (see [Set up AI (optional)](guide:settings-gemini)), then use **Read the boxes set to AI with AI** on the Results screen. |
| "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest." | You clicked **Stop handwriting only**, or the handwriting process ended early. The values read so far are in the results. Use **Continue reading handwriting (n left)** on the Results screen to read the other sheets. |
| "Handwriting reading did not finish; its columns were left blank." | Handwriting stopped before any sheet was read. Use **Read handwriting** on the Results screen. |
| "Handwriting reading stopped early; completed handwriting was kept and the rest left blank." | The stop (or an error of the handwriting process) came just as the reading finished. The handwriting that was read is in the results; if the Results screen offers **Retry handwriting (n)** or **Continue reading handwriting (n left)**, use it for the rest. |
| "Access database was not created: ..." | Install Microsoft Access or the Microsoft Access Database Engine, then click **Save result files** on the Results screen (with **Access (.accdb)** still ticked). Or untick **Access (.accdb)** if you do not need it. When the reason is "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again.", close the `.accdb` file in Access (or make it writable) and click **Save result files**. |
| "Final Exam.xlsx is open in another program (Excel?), so it still has the previous results. Close it, then click Save result files on the Results screen." | Every sheet was read and the run is saved; only that file (here the Excel file, or the CSV) could not be replaced while it was open. Close it, then click **Save result files** on the Results screen to write it with the new results. |

## Stopped, or stopped with an error {#process-stopped}
<!-- keywords: stopped with an error, error, failed run, recent logs, show recent logs, log -->

- **Stopped**: you clicked **Stop**. Start again to process the folder from the beginning.
- **Stopped with an error**: the run could not finish. The panel shows the error, or "Processing ended unexpectedly. The recent log lines below usually say why."

**Show recent logs** loads the last lines (at most 20) that the reading process wrote, labelled `[OMR]` for bubble reading and `[Handwriting]` for the handwriting process. **Refresh recent logs** loads them again. These lines help when you ask for support.

## Recent results {#process-recent}
<!-- keywords: recent results, last runs, previous batches, history -->

When nothing is running, **Recent results** lists the five newest batches: name, "400 sheets · 4 Oct 2026, 10:15", a badge with the number of sheets to review (or **OK**), and an arrow that shows the row opens. Click one to open it on the Results screen. **All results** (with its arrow) opens the full list. Before your first run it says "Finished runs appear here for quick review."

## Common tasks {#process-tasks}
<!-- keywords: how to, tasks, examples, process a batch, reprocess -->

### Process a new batch {#process-task-new-batch}
<!-- keywords: new batch, first batch, process folder -->

1. **Change** → choose the template that matches the printed sheet.
2. **Browse** next to **Scanned sheets folder** → choose the scans.
3. Check **Save results to** (empty = the default folder).
4. **Test on samples** → **Run test**. Calibrate if needed.
5. **Looks right - process all**.
6. When it finishes, **Review N flagged sheets**.

### Process the same scans again after fixing the template {#process-task-reprocess}
<!-- keywords: reprocess, run again, process again, fix template, new zone -->

> [!EXAMPLE]
> You added a QR code zone to "Final Exam 2026" after processing. To read it, process the batch again: keep the same folders and click **Start processing**.

If you already corrected or verified sheets in that batch, CRATOR warns before replacing those results (the corrections belong to the old results). To keep them, process into a new results folder (for example `Final Exam - with QR`) and compare.

### Process a large batch overnight {#process-task-overnight}
<!-- keywords: large batch, overnight, thousands, many sheets -->

1. Test on 12 sample sheets first (**Sheets** 12).
2. Choose **Processing performance** **Maximum**, if nobody uses the computer.
3. Choose **Handwriting** **Off** if you do not need it now; read it later from Results.
4. Start. You can close the browser; the run continues. Do not click **Exit CRATOR**, and keep the computer from sleeping.

## Troubleshooting {#process-troubleshooting}
<!-- keywords: error, problem, not working, cannot start, failed, message, fix -->

Messages that can appear above the start bar or in the run panel:

| Message | Why | Fix |
|---|---|---|
| "No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in the input folder." | The folder (and its sub-folders) has no scans of those types. | Choose the right folder; convert PDFs or other formats to images first. |
| "Sheet output folder cannot be the input folder or inside the input folder. Pick a separate output folder." | **Save results to** points into the scans folder. | Clear it (use the default) or choose a folder elsewhere. |
| "The output folder path is too long for Windows. Pick a shorter folder (under 180 characters)." | Windows limits path length. | Choose a folder closer to the drive root, for example `D:\Results\Exam`. |
| "Choose a full output folder path (for example D:\Results\Exam)." | The results folder is not a full path. | Choose it with **Browse**. |
| "Given input directory does not exist: '...'" | The scans folder was moved, renamed or is on a drive that is not connected. | Reconnect the drive or choose the folder again. |
| "This template reads handwriting offline, but the offline reader is not installed (onnxruntime). Turn handwriting off or reinstall CRATOR." | Parts of CRATOR are missing. | Choose **Off** for **Handwriting** for now, and reinstall CRATOR. |
| "The output folder path is too long for Windows once the new dated folder is added (“Final Exam 2026-10-05 14.30” adds 28 characters). Pick a results folder whose path is under 152 characters (this one has 160), or choose Replace previous results." | With **New dated folder for each run** the dated folder name counts too. | Choose a results folder with a shorter path (the message says how long it may be), for example `D:\Results`, or choose **Replace previous results**. |
| "This template has no fields or zones yet. Add them in the Templates screen first." | The template is empty. | Open it on the Templates screen and add bubble blocks or zones. |
| "Template '...' was not found. Choose a template first." | The template was deleted. | Click **Change** and choose another. |
| "Sheet processing is already running for this session." | A run is still going. | Wait, or click **Stop**. |
| "CRATOR is shutting down and cannot start new work." | **Exit CRATOR** was clicked. | Start CRATOR again. |
| "Folder picker failed" | The system folder window could not open. | Try again; restart CRATOR if it keeps failing. |
| "The folder window is already open" | A folder window is open, from this or another CRATOR tab. | Choose a folder in it, or close it, then try again. |

Other situations:

- **Many sheets flagged "Unclear mark" on the same fields.** The boxes sit slightly off: [calibrate](guide:process-calibrate) on sample sheets, then process again.
- **Many Errors ("Alignment markers not found").** Check that all four corner markers are on the scans and not cut off, that the right template is chosen, and that the sheets were printed at 100 %. See [Tips for good scans](guide:getting-started-scan-tips).
- **Wrong template chosen.** Process the batch again with the right template, into a new results folder.
- **The computer is slow during a run.** Choose **Balanced**, or **Custom** with a lower number, for the next run.
- **Start processing stays grey.** A scans folder is missing, the template has a problem, or a run is still going.
- **The run seems stuck at the last sheets.** The panel says **Writing results** while the files are written; when handwriting is read, it waits for the handwriting bar to finish.
- **Handwriting columns are blank.** **Handwriting** was **Off**, the box holds several values without a box for each (only AI can read it; see [Boxes that hold several values](guide:process-handwriting-several)), or the reading failed on those sheets (see the finished panel's warnings).
