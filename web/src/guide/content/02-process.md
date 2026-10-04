---
id: process
title: Process sheets
icon: Play
summary: Every control of the Process screen - template, test on samples, calibration, folders, result files, handwriting, workers, live progress, the finished panel and errors.
keywords: [process, run, start processing, scan, batch, read sheets, OMR run, test, calibrate, output folder, workers, handwriting, progress]
---

## What the Process screen is for {#process-overview}
<!-- keywords: process screen, run a batch, read scans, process sheets -->

**Process** turns a folder of scanned sheets into results. You choose a template and the scans folder, test the template on a few real sheets, and start. CRATOR reads every bubble, barcode, QR code and ICR box (and handwriting, if you switch it on), then writes the CSV and Excel files into the results folder and tells you how many sheets need a human look.

Process is the screen CRATOR opens on. Your choices (template, folders, file types, handwriting, workers) are remembered for next time.

## A quick tour {#process-tour}
<!-- keywords: layout, panels, overview, screen parts -->

![The Process screen: Template, Sheets and Output panels on the left with the start bar below; the run panel and Recent results on the right](shot:process-tour)

| Part | Where | What it does |
|---|---|---|
| **Template** panel | Left, top | Shows the template in use. **Test on samples** and **Change** are in its header. |
| **Sheets** panel | Left | **Scanned sheets folder** and **Save results to**. |
| **Output** panel | Left | Result files (CSV, Excel, Access), **Read handwriting** (when the template has handwriting boxes), **Workers**, and **Use defaults**. |
| Start bar | Left, bottom | The template name, "scans folder → results folder", and **Start processing** (or **Stop** while running). |
| Run panel | Right, top | **Ready** before a run, live progress during a run, then **Finished**, **Stopped** or **Stopped with an error**. |
| **Recent results** | Right | The last five batches; click one to open it in Results. |

The small **?** next to the title **Process sheets** opens this chapter of the guide.

## Template panel {#process-template}
<!-- keywords: template panel, current template, which template, sheet layout -->

The template tells CRATOR where everything sits on the sheet: the corner markers, the bubble blocks and the zones (barcodes, QR codes, ICR boxes, handwriting, image crops). Choose the template that matches the printed sheet exactly.

### The current template {#process-template-card}
<!-- keywords: template card, thumbnail, template facts, questions count, badges, built-in -->

The panel shows:

- a picture of the sheet, with a magnifier button (**Preview larger**) in its corner;
- the template's name and its facts, for example "50 questions · 3 barcodes · 1 handwriting" (question count, then barcode, QR, ICR and handwriting zones; a template without questions shows its number of fields);
- its description, if it has one;
- the tip "Tip: test on 5 sheets after changing a template. It takes a second and shows exactly what a full run will read."

The panel header has two buttons:

| Button | What it does |
|---|---|
| **Test on samples** | Opens **Test on sample sheets** to read a few real sheets with this template. See [Test on sample sheets](guide:process-test). |
| **Change** | Opens **Choose a template**. See [Choose a template](guide:process-template-change). |

Both are unavailable while a run is going ("Wait for the current run to finish"). **Test on samples** is also unavailable when the template has a problem.

### Choose a template {#process-template-change}
<!-- keywords: change template, choose template, pick template, select template, search templates, template picker, manage templates -->

Click **Change** to open **Choose a template**: "The template tells CRATOR where every bubble, barcode and handwriting box is on the sheet."

![Choose a template: the search box and the template cards, with the template in use marked In use](shot:process-template-picker)

- **Search templates**: type part of a name or description (for example `100` or `survey`) to narrow the cards. If nothing matches you see "No templates match. Try another name, or create a template in the Templates screen."
- **Click a card** (or press [[Enter]] or [[Space]] on it) to use that template. The window closes and the Template panel shows your choice. While you point at a card it says **Use this template**.
- **In use** marks the template that is selected now.
- **Preview larger** (the magnifier on a card) opens the sheet full size. See [Preview a template larger](guide:process-template-preview).
- **Manage templates** closes the window and opens the Templates screen. **Close** (or [[Esc]]) closes it without changing anything.

Each card shows small badges:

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

Handwriting in a test: boxes read offline are read in the test too (whatever the **Read handwriting** switch says), so you can check them. Boxes read by Gemini are never sent in a test, so a test costs nothing; their values stay blank.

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

**Unclear-mark sensitivity** (0 to 40, default 8): "Which marks are sent to you for checking: marks read but closer than this to the darkness threshold are flagged for review. Higher = more cautious." It is the same setting as **Unclear-mark sensitivity** in the drawer's template settings.

- Raise it if light or half-erased marks slip through without a flag.
- Lower it if clean sheets are flagged "Unclear mark" too often.

It changes only which marks are flagged, not which bubble is read as marked. To read fainter marks, use **Light marks**.

### Light marks {#process-calibrate-light-marks}
<!-- keywords: light marks, faint marks, thin circle, sensitive, very sensitive, marked but blank, not read -->

**Light marks** (**Standard**, **Sensitive**, **Very sensitive**; default **Standard**), on its own row of the bar: "What counts as a mark: how faint a mark may be and still be read." The example bubbles next to the buttons show, from the strongest mark to the faintest, which ones the chosen level reads (teal border, up to a teal line). Choose **Sensitive** when you can see a light answer on a sample scan (a thin pen circle, a faint tick) but its value says "blank": the samples are read again and the answer appears, flagged "Light mark: read because Light marks is set to Sensitive". A higher level only fills answers that would be blank and flags each one, so nothing changes unseen. See [Light marks](guide:drawer-light-marks).

### Save, discard or use defaults {#process-calibrate-save}
<!-- keywords: save calibration, discard, calibrated copy, built-in copy, use defaults calibration -->

As soon as the offset, the Unclear-mark sensitivity or the Light marks level differs from the template, two buttons appear:

- **Discard**: "Goes back to the calibration saved in the template."
- **Save calibration**: writes the offset, the Unclear-mark sensitivity and the Light marks level into the template. For your own template you see "Calibration saved". A built-in template stays unchanged: CRATOR saves a copy named, for example, "Silverzone Olympiad (calibrated)" and says "Saved as "Silverzone Olympiad (calibrated)". Built-in templates stay unchanged, so the calibration was saved as your own copy." The Process screen switches to the saved template.

**Use defaults** (top right of the bar) sets the offset back to 0, the Unclear-mark sensitivity to 8 and Light marks to Standard, with **Undo**. If the template's saved Unclear-mark sensitivity is not 8 or its Light marks level is not Standard, this is an unsaved change: click **Save calibration** to keep it.

## Sheets panel {#process-sheets}
<!-- keywords: sheets panel, folders, input, output, scans folder -->

"Scans can be JPG, PNG, TIFF, BMP or WEBP; sub-folders are included". Both folders are chosen with **Browse**, which opens your system's folder window. Both are locked while a run is going.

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

The help line under it says "Results in this folder are replaced when you run again." Processing into a folder that already has results replaces them once the new run finishes. If the old results were corrected, verified or graded, CRATOR asks first: see [Replacing reviewed results](guide:process-replace-warning).

### The default results folder {#process-output-default}
<!-- keywords: default output, Downloads, CRATOR Results, default folder -->

With **Save results to** empty, results go to a folder named after the scans folder inside **Downloads > CRATOR Results** ("Default: a folder named after the input, inside Downloads > CRATOR Results."). The grey text in the box shows the full path.

| Scans folder | Default results folder |
|---|---|
| `D:\Scans\Final Exam` | `C:\Users\<you>\Downloads\CRATOR Results\Final Exam` |
| `E:\Class 10 Maths` | `C:\Users\<you>\Downloads\CRATOR Results\Class 10 Maths` |

Until you choose a scans folder the box says "Choose an input folder first".

> [!TIP]
> To keep the results of an earlier run, choose a different results folder before processing the same scans again (for example `Final Exam - run 2`).

## Output panel {#process-output}
<!-- keywords: output panel, output settings, formats, handwriting, workers -->

The Output panel decides which files are written, whether handwriting is read, and how many workers read the sheets. All its controls are locked while a run is going ("Settings are locked while sheets are being processed"). The same result files and workers are also in [Settings > Processing defaults](guide:settings-processing); both places change the same setting.

### Result files: CSV, Excel, Access {#process-formats}
<!-- keywords: CSV, Excel, xlsx, Access, accdb, formats, file types, output files -->

| Option | Default | What you get |
|---|---|---|
| **CSV** | Always on (cannot be turned off) | `<folder>.csv`: one row per sheet, every value as text (leading zeros kept), readable by any program. |
| **Excel (.xlsx)** | On | `<folder>.xlsx`: the same table with coloured cells (yellow needs review, red error, blue edited) and a **Run info** sheet. |
| **Access (.accdb)** | Off | `<folder>.accdb`: the same table as an Access database. Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

Columns: `File`, then the template's columns in order, then `Status`, `Review Notes`, `Folder`, `File Path`.

If Access cannot be created, CSV and Excel are still written, a file ending in `_ACCESS_EXPORT_WARNING.txt` explains why, and the finished panel may show "Access database was not created: ...".

### Read handwriting {#process-handwriting}
<!-- keywords: handwriting, read handwriting, Gemini, offline, contact details, name, email, mobile, free text, switch -->

![The Output panel of a template with handwriting boxes: the result file boxes, the Read handwriting switch with its explanation, Workers and Use defaults](shot:process-output-panel)

This switch appears only when the template has handwriting boxes (free handwriting such as a name or an e-mail address). Its label tells you how those boxes are read:

| Label | The template's handwriting boxes are read |
|---|---|
| **Read handwriting offline** | On this computer, by CRATOR's own handwriting reader. No internet, no cost. |
| **Read handwriting with Gemini** | By Google Gemini over the internet, with your Gemini API key. |
| **Read handwriting (Gemini and offline)** | Some boxes by each. |

The line under the switch explains what will happen:

- Gemini boxes: "Gemini runs alongside bubble reading in its own process and uses your API key."
- Offline boxes: "Offline zones are read on this computer by 4 reader processes beside the bubble workers, so slightly fewer workers are recommended." (the number depends on your computer).
- Gemini boxes without a key: "Needs a Gemini API key in gemini_config.json." on Windows, or "Needs a Gemini API key. Add one in Settings." on a Mac. See [Gemini handwriting](guide:settings-gemini).

With the switch off, the handwriting columns stay blank. Everything else is always read: bubbles, barcodes, QR codes, ICR boxes (one character per box) and image crops do not depend on this switch.

Handwriting that CRATOR is not sure about is flagged "Handwriting unclear" so the sheet shows up for review (unless the box's **Flag unclear handwriting for review** option is turned off in the template). The offline reader flags a value only when it is unsure of letters or digits, not because of spaces, dots, apostrophes, commas or hyphens in a name or free-text box.

### Why handwriting is off by default {#process-handwriting-why}
<!-- keywords: handwriting off, why off, default off, cost, slow -->

**Read handwriting** starts switched off because:

- Gemini requests are paid by the owner of the API key and need the internet.
- Offline reading takes real processor time: it reserves several reader processes, so fewer workers are left for bubbles.
- Many batches only need the answers and the roll number.
- Nothing is lost by waiting: the Results screen can read the handwriting later, without reading the bubbles again (see below).

Switch it on when you need the handwritten values in the same run. CRATOR remembers your choice; **Use defaults** turns it off again.

### Speed with handwriting {#process-handwriting-speed}
<!-- keywords: handwriting speed, slow handwriting, how long, Gemini speed, offline speed -->

- Bubble reading never waits for handwriting: the two run side by side in separate processes, and the run finishes when both are done.
- **Offline**: one reader process keeps up with roughly 700 sheets per minute that have four handwriting boxes. CRATOR uses a quarter of your processors for this (between 2 and 8 reader processes), so the bubble workers' recommended number drops a little.
- **Gemini**: the speed depends on your internet connection, on Google, and on **Gemini requests at once** in [Settings](guide:settings-gemini-concurrency) (default 8). It is usually slower than bubble reading, so the bubble count reaches the total first and the run panel shows **Writing results** while the handwriting bar catches up.

### Skipped handwriting? Read it later in Results {#process-handwriting-later}
<!-- keywords: read handwriting later, after processing, forgot handwriting, results read handwriting -->

If you processed with handwriting off, open the batch in [Results](app:results). When the template saved with the batch has handwriting boxes that were not read yet, the top bar has **Read handwriting**: it reads only those boxes for every sheet, without reading the bubbles again, and updates the result files.

Other states of the same button:

- **Retry handwriting (n)**: handwriting was read, but failed on n sheets. It reads only those sheets again.
- **Continue reading handwriting (n left)**: a reading stopped part-way, for example after **Stop handwriting only** during processing or **Stop reading** on the Results screen. It reads only the sheets not read yet, including any that failed. Sheets already read are kept and are not read again (for Gemini boxes, not paid for again).
- No button: every sheet was read.

Once a reading has finished, **Read handwriting again…** in the top bar's **More actions** menu (the three dots) reads every sheet again; for Gemini boxes that means paid requests again for every sheet.

See [Read handwriting after processing](guide:results-read-handwriting).

It always uses the template saved with the batch. Boxes you add to the template afterwards are not read this way; process the batch again for that.

### Workers {#process-workers}
<!-- keywords: workers, threads, cores, CPU, speed, parallel, how many workers, recommended -->

**Workers** is how many sheets CRATOR reads at the same time. Help line: "Up to 15 on this computer. More workers = faster, as long as the computer stays responsive." (the number depends on your computer).

- **Range**: 1 up to the maximum for this computer. The maximum is the number of logical processors minus one for the system, minus what handwriting reading needs when it is switched on. Click **−** / **+**, or type a number and press [[Enter]]; [[↑]] and [[↓]] in the box step by one ([[Shift]] with an arrow steps by ten).
- **Default**: the number CRATOR recommends for this computer: about two thirds of the maximum, at least 8 and at most 20 (never above the maximum). Switching handwriting on can lower it.
- CRATOR never uses more than the maximum, even if a higher number was saved earlier.

| Computer | Maximum | Recommended |
|---|---|---|
| 8 logical processors | 7 | 7 |
| 16 logical processors | 15 | 10 |
| 16 logical processors, offline handwriting on | 11 | 8 |
| 28 logical processors | 27 | 18 |

When to change it: lower it if the computer becomes slow to use during a run (for example while you work in other programs); raise it towards the maximum on a computer that does nothing else.

### Use defaults {#process-use-defaults}
<!-- keywords: use defaults, reset output, restore output settings -->

**Use defaults** at the top right of the Output panel ("Puts the output settings back to their default values.") sets:

- result files: **CSV** and **Excel (.xlsx)** on, **Access (.accdb)** off;
- **Read handwriting**: off (only considered when the template has handwriting boxes);
- **Workers**: the recommended number for this computer.

It does not change the template or the folders. "Defaults restored" appears with **Undo**. The link is greyed out when everything already uses the defaults ("Already using the defaults") and while a run is going.

## Start processing {#process-start}
<!-- keywords: start, start processing, run, begin, go -->

The start bar at the bottom left shows the template name and "scans folder → results folder" (or "Choose the scanned sheets folder to begin").

**Start processing** is available when a template without problems, a scans folder and a results folder are set, and nothing is running. When you click it, CRATOR:

1. checks that a Gemini key exists if Gemini boxes will be read;
2. checks whether the results folder already holds reviewed or graded results and asks before replacing them;
3. starts reading. The run panel switches to live progress.

If something is wrong, a red message appears above the start bar; see [Troubleshooting](guide:process-troubleshooting).

### Replacing reviewed results {#process-replace-warning}
<!-- keywords: replace results, overwrite, process and replace, existing results, corrected sheets, verified, graded, .crator.prev, backup -->

If the results folder already has results with corrected sheets, verified sheets or grading settings, CRATOR asks:

![The warning before replacing results that were corrected, verified or graded](shot:process-replace-warning)

**Replace the results in this folder?** *This output folder already has results with 12 corrected sheets, 30 verified, grading settings. Processing again replaces them; the previous results are kept as a backup (.crator.prev) until the next run. To keep both, choose another output folder.*

- **Process and replace**: processes and, when the run finishes, replaces the old results (including the corrections, verified marks and grading settings, which belong to the old results).
- **Cancel**: nothing happens. Choose another folder in **Save results to** to keep both.

The previous results are kept once, in `.crator.prev`, until the next run into the same folder. A run that is stopped or fails never replaces the old results.

Results without any review or grading work are replaced without asking.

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
<!-- keywords: handwriting progress, stop handwriting only, Gemini progress, failed handwriting, what was read is kept, continue reading handwriting -->

When handwriting is read in the same run, a **Handwriting** row shows "260 / 400" (and "· 3 failed" if some sheets could not be read) with its own bar.

**Stop handwriting only** (under the handwriting bar while it is reading) stops handwriting reading but lets bubble reading finish. The handwriting read before the stop is kept: those sheets get their handwriting values in the result files, and the cells of the sheets not reached yet stay blank. The finished panel says, for example, "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest."

On the Results screen the batch then offers **Continue reading handwriting (n left)**, which reads only the sheets that were not read: the sheets already read are not read again, so Gemini boxes are not paid for twice. If the stop came before any sheet was read, the panel says "Handwriting reading did not finish; its columns were left blank." and Results offers **Read handwriting** instead. A handwriting process that ends early by itself (for example after an error) is treated the same way as a stop. See [Skipped handwriting? Read it later in Results](guide:process-handwriting-later).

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

- "400 sheets in 6s at about 3,900 sheets per minute (5 × 2 workers)." The workers part shows how CRATOR split the workers into processes × threads per process (batches of fewer than 48 sheets, or fewer than 4 workers, run in one process).

| Button | What it does |
|---|---|
| **Review 8 flagged sheets** | Shown when sheets need review or have errors. Opens Results for this batch with the **Needs attention** filter. |
| **Browse results** | Shown instead when nothing is flagged. Opens Results for this batch. |
| **Grade with an answer key** | Opens Evaluate for this batch. |
| **Open folder** | Opens the results folder in your file manager. |
| **Open Excel** | Opens the Excel file (when Excel was written). |

### What the counts mean {#process-counts}
<!-- keywords: OK, need review, errors, counts meaning, flagged, status -->

| Count | Meaning |
|---|---|
| **OK** | Every field was read clearly. |
| **Need review** | At least one problem: multiple marks, an unclear mark, a light mark read because of the template's Light marks setting, an incomplete ID, a value in the wrong format, a code not read, a required field left blank, a duplicate roll number, or unclear handwriting. |
| **Errors** | CRATOR could not read the sheet properly: the corner markers were not found, or the image could not be read. You can still check and type its values on the Results screen. |

The counts include handwriting: a sheet whose handwriting is unclear counts under **Need review**. The same numbers appear in the Results list and the CSV `Status` column, and the Results badge in the sidebar shows **Need review** plus **Errors**.

### Warnings after a run {#process-warnings}
<!-- keywords: warning, handwriting could not be read, Access database was not created, handwriting did not finish -->

Yellow notes under the summary line point out partial problems. The results are still complete otherwise.

| Warning | What to do |
|---|---|
| "Handwriting could not be read on 3 sheet(s); those cells are blank. The Results screen offers Retry handwriting for sheets that can be read again." | Use **Retry handwriting (n)** on the Results screen, or type the values while reviewing. |
| "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest." | You clicked **Stop handwriting only**, or the handwriting process ended early. The values read so far are in the results. Use **Continue reading handwriting (n left)** on the Results screen to read the other sheets. |
| "Handwriting reading did not finish; its columns were left blank." | Handwriting stopped before any sheet was read. Use **Read handwriting** on the Results screen. |
| "Handwriting reading stopped early; completed handwriting was kept and the rest left blank." | The stop (or an error of the handwriting process) came just as the reading finished. The handwriting that was read is in the results; if the Results screen offers **Retry handwriting (n)** or **Continue reading handwriting (n left)**, use it for the rest. |
| "Access database was not created: ..." | Install Microsoft Access or the Microsoft Access Database Engine, then click **Save result files** on the Results screen (with **Access (.accdb)** still ticked). Or untick **Access (.accdb)** if you do not need it. When the reason is "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again.", close the `.accdb` file in Access (or make it writable) and click **Save result files**. |

## Stopped, or stopped with an error {#process-stopped}
<!-- keywords: stopped with an error, error, failed run, recent logs, show recent logs, log -->

- **Stopped**: you clicked **Stop**. Start again to process the folder from the beginning.
- **Stopped with an error**: the run could not finish. The panel shows the error, or "Processing ended unexpectedly. The recent log lines below usually say why."

**Show recent logs** loads the last lines (at most 20) that the reading process wrote, labelled `[OMR]` for bubble reading and `[Gemini]` for the handwriting process. **Refresh recent logs** loads them again. These lines help when you ask for support.

## Recent results {#process-recent}
<!-- keywords: recent results, last runs, previous batches, history -->

When nothing is running, **Recent results** lists the five newest batches: name, "400 sheets · 4 Oct 2026, 10:15", and a badge with the number of sheets to review (or **OK**). Click one to open it on the Results screen. **All results** opens the full list. Before your first run it says "Finished runs appear here for quick review."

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
2. Set **Workers** to the maximum shown in the help line, if nobody uses the computer.
3. Leave handwriting off if you do not need it now; read it later from Results.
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
| "This template reads handwriting with Gemini, which needs a Gemini API key in gemini_config.json (Settings shows where). Add it there, or turn handwriting off." (Windows) or "This template reads handwriting with Gemini, which needs a Gemini API key. Add it in Settings, or turn handwriting off." (Mac) | **Read handwriting** is on, the template has Gemini boxes and no key is set. | Turn **Read handwriting** off, or add a key (Windows: `gemini_config.json`, whose place Settings shows; Mac: Settings). See [Gemini handwriting](guide:settings-gemini). |
| "Handwriting reading with Gemini is on, but no Gemini API key is configured." | Same, checked by the agent. | Same. |
| "This template reads handwriting offline, but the offline reader is not installed (onnxruntime). Turn handwriting off or reinstall CRATOR." | Parts of CRATOR are missing. | Turn handwriting off for now and reinstall CRATOR. |
| "This template has no fields or zones yet. Add them in the Templates screen first." | The template is empty. | Open it on the Templates screen and add bubble blocks or zones. |
| "Template '...' was not found. Choose a template first." | The template was deleted. | Click **Change** and choose another. |
| "Sheet processing is already running for this session." | A run is still going. | Wait, or click **Stop**. |
| "CRATOR is shutting down and cannot start new work." | **Exit CRATOR** was clicked. | Start CRATOR again. |
| "Folder picker failed" | The system folder window could not open. | Try again; restart CRATOR if it keeps failing. |

Other situations:

- **Many sheets flagged "Unclear mark" on the same fields.** The boxes sit slightly off: [calibrate](guide:process-calibrate) on sample sheets, then process again.
- **Many Errors ("Alignment markers not found").** Check that all four corner markers are on the scans and not cut off, that the right template is chosen, and that the sheets were printed at 100 %. See [Tips for good scans](guide:getting-started-scan-tips).
- **Wrong template chosen.** Process the batch again with the right template, into a new results folder.
- **The computer is slow during a run.** Lower **Workers** for the next run.
- **Start processing stays grey.** A scans folder is missing, the template has a problem, or a run is still going.
- **The run seems stuck at the last sheets.** The panel says **Writing results** while the files are written; with handwriting on, it waits for the handwriting bar to finish.
