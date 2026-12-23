---
id: process
title: Process sheets
icon: Play
summary: Every control of the Process screen - template, test on samples, calibration, folders, batch names from the bundle folders, the output folder's CSV, Excel and Access folders, JPG copies of the scans and where they are saved, result files, handwriting (With AI check, Without AI or Don’t read), the run panel with one clock and a row for each part, the finished panel and errors.
keywords: [process, run, start processing, scan, batch, read sheets, OMR run, test, calibrate, output folder, bundle, bundle folder, batch name, MBDL, compress, jpg copies, compressed files, save jpg copies in, handwriting, with ai check, without ai, don't read, ai, google, progress, clock, time left]
---

## What the Process screen is for {#process-overview}
<!-- keywords: process screen, run a batch, read scans, process sheets -->

**Process** turns a folder of scanned bundles into results. You choose a template and the scans folder, test the template on a few real sheets, and start. CRATOR reads every bubble, barcode, QR code and ICR box, and the handwriting (on this computer, with a check by Google AI if you choose it), then writes the CSV, Excel and Access files, named after the batch's bundles (for example `E2-E4_M3`), into the output folder's **CSV**, **Excel** and **Access** folders, and tells you how many sheets need a human look. It can also make JPG copies of the scans at the same time, or only the copies (see [What to do](guide:process-what-to-do)).

Process is the screen CRATOR opens on. Your choices (template, folders, file types, handwriting) are remembered for next time. How many sheets are read at the same time is set in [Settings](guide:settings-workers).

## A quick tour {#process-tour}
<!-- keywords: layout, panels, overview, screen parts -->

![The Process screen: the Template panel and the Sheets panel (What to do with both ticks, Save JPG copies in, the batch name E2_E4_M3_M5 and Scans after reading) on the left with the start bar below; the Ready checklist with the batch name and the JPG copies folder, and Recent results, on the right](shot:process-tour)

| Part | Where | What it does |
|---|---|---|
| **Template** panel | Left, top | Shows the template in use and what it reads. **Test on samples** and **Change** are in its header. |
| **Sheets** panel | Left | **Scanned sheets folder**, **What to do** (read the sheets, compress scans to JPG, or both), **Save JPG copies in** (when JPG copies are made), the batch name, **Name (optional)** and **Output folder**. |
| **Output** panel | Left | Result files (CSV, Excel, Access), **Handwriting** (when the template has handwriting boxes), and **Use defaults**. Shown when the sheets are read. |
| Start bar | Left, bottom | The template name, "scans folder → batch name", and **Start processing** (**Start compression** when only JPG copies are made; **Stop** while running). |
| Run panel | Right, top | **Ready** with a checklist before a run. From Start, the run: one clock for the whole run and a row for each part (reading, handwriting, JPG copies, AI check, result files, moving the scans), then **Done**, **Stopped** or **Stopped with an error** (for a while after the run, see [Leaving the screen during a run](guide:process-leave)). |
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

![How marks are read opened: Light marks with the line for Decide, and Second mark on Decide with its one line, with word captions under each example](shot:process-reading)

The section has two settings with pictures from a test scan:

- **Light marks**: "How faint a mark can be and still count. It only fills in blank answers." Choose **Standard**, **Sensitive** or **Very sensitive**. With **Decide** a line under the levels says "With Decide: used for roll numbers and other codes only; the marking rules read the questions." See [Light marks](guide:drawer-light-marks).
- **Second mark**: "When a question has more than one mark, or a mark that is hard to judge." Choose **Decide** (the default), **Ignore it**, **Flag if strong** or **Always flag**. With **Decide** the line under it says "Answers every question by the team's marking rules, and never stops to ask. The Guide lists the rules." In short: bubbles filled alike all count; a clearly lighter one, a crossed-out one and the tail of a tick do not. The rules are in [Decide: which marks count](guide:drawer-decide-rules), the other choices in [Second mark](guide:drawer-second-mark).

A choice saves immediately with the template. The status changes from **Saving...** to **Saved**. Both controls are unavailable during saving and while sheets are being processed. **Test on samples** and future batches use the saved settings. Each run keeps its own template for later re-reads.

For a built-in template, a change is saved as your own copy and that copy is selected for processing. **Use defaults** restores Light marks to **Standard** and Second mark to **Decide**; the message offers **Undo**.

Each picture says what happens: **Counted**, **Left out** or **Shown to you**. For a pair, **Counted** means the darker answer is kept. **Shown to you** means you check the question. With **Decide** a pair says **One counts** (the bubble with the teal circle; the other mark is left out) or **Both count** (the answer has both letters), and pointing at it says why. The lines below the pictures show the number counted or shown, for example **Counts 7 of these 13 example marks.**, **Shows you 5 of these 8 examples.** or, with Decide, **Counts both marks in 2 of these 8 examples and never shows you the question.**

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

### These scans do not look like this template {#process-template-other-form}
<!-- keywords: wrong template, wrong folder, another form, different form, scans do not look like this template, warning before start, check the folder, use that template -->

When a template and a scans folder are chosen, CRATOR looks at the first sheet of the folder in the background. If that sheet does not fit the template, it looks at four more, spread over the folder, so one odd sheet does not raise a warning. If the sheets do not match, a yellow note appears under the template, for example:

> **These scans do not look like this template.** None of the 5 sheets looked at matches “Annual exam”. If you start anyway, nearly all sheets become errors, with no answers in the result files, and a few may get wrong answers. They look like sheets of “Quick test 50”. Choose another template, or check that this is the right folder.

- **What to do**: click **Change** and choose the template of these sheets, or choose the right scans folder. When other templates of your list fit, the note names them (at most three, your own before the built-in ones). When it names one, **Use that template** chooses it for you.
- **You can still start.** The note does not block **Start processing**, and you do not have to wait for it. The **Template** line of the Ready panel shows a yellow sign as long as the note is there.
- **Several bundle folders**: CRATOR looks into each of them (at most 12, spread over the batch). When only some do not match, the note says *Some of these scans do not look like this template* and names those folders. Check them, or process them on their own with their own template.
- **After a change** CRATOR looks again: when you choose a folder or template (also the same one again), and when you come back to CRATOR after moving scans in Explorer.
- **No note** means that the sheets looked at match, or that CRATOR cannot tell: for example a template without a picture of its sheet, very pale scans, or a slow network drive. It is not a promise that every sheet matches. **Test on samples** shows what is read.

The look takes about a second, uses no AI and no internet, and changes nothing in the scans folder. During the run every sheet is checked in the same way: see [A sheet printed on another form](guide:troubleshooting-other-form).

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

Handwriting in a test is read with the **Handwriting** choice of the Output panel, so the test shows what the result files will hold. A line under the badges says how it was read:

| Choice | The test | The line says |
|---|---|---|
| **With AI check** | The boxes set to AI are read with AI at once: one request per sample sheet. Testing the same sheets again (for example after a calibration change) uses the same answers, so it costs nothing more. The boxes set to Offline are read on this computer. | "The boxes set to AI were read with AI: one request per sample sheet (testing the same sheets again reuses the answers).", and "The boxes set to Offline were read on this computer." when the template has some. With no box set to AI: "Handwriting read on this computer, as set in the template." Without an AI key, the test reads as a run without a key reads: "AI is not set up on this computer, so the boxes set to AI were read on this computer, as a run reads them." |
| **Without AI** | Every box is read on this computer, the boxes set to AI too. A box that holds several values stays empty, unless each value has a box of its own. | "Handwriting read on this computer: Without AI is chosen on the Process screen." |
| **Don’t read** | No handwriting is read. | "Handwriting is not read: Don’t read is chosen on the Process screen." |

So a test sends a box to AI only when that box is set to AI, **With AI check** is chosen and this computer has an AI key. A note under **Run test** then says so before you start: "The boxes set to AI are read with AI: one request per sample sheet. Choose Without AI on the Process screen to test without AI." A box set to Offline is never sent to AI by a test. Moving the boxes while calibrating uses the AI answers of the same sheets again; moving a zone itself (in the drawer) reads it again.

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

You can also change **Second mark** here. Its pictures say **One counts** or **Both count** with **Decide**, **Counted** for a darker answer kept, or **Shown to you** for a question to check. See [Second mark](guide:drawer-second-mark).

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

The folder that holds the scans: one folder per bundle, as they come from the scanner (see [Batch names](guide:process-batch-name)). Every image in it and in all its sub-folders is read, sorted by folder and file name. Files named `omr_marker.jpg` are skipped, and so are the folders **Processed_files** and **Error_files** (any capitals, at any depth): they hold scans an earlier batch moved there. When the batch is done, CRATOR moves the scans it read out of this folder (see [Scans after reading](guide:process-scans-after)); with that switch off it changes nothing here.

> [!EXAMPLE]
> `D:\OMR_Crator_Process\1. Input` with the bundle folders `EBDL002`, `EBDL004`, `MBDL003` and `MBDL005`: all four bundles are processed in one run as the batch `E2_E4_M3_M5`, and the `Folder` column of the results tells you which bundle each sheet came from.

### What to do: read the sheets, compress scans to JPG {#process-what-to-do}
<!-- keywords: what to do, read the sheets, compress scans to jpg, jpg copies, compressed files, compress only, smaller copies, upload, workers, at the same time -->

Two ticks under the scans folder say what **Start** does with it:

| Tick | What it does |
|---|---|
| **Read the sheets** (on by default) | Reads every sheet and writes the result files, as described in this chapter. |
| **Compress scans to JPG** (off by default) | Makes a small JPG copy of every TIFF and JPEG scan, one folder per bundle, for example `Compressed Files\EBDL002\EBDL0020001.jpg`. They go to the output folder's **Compressed Files** folder, or to the folder chosen in **Save JPG copies in** (see [Where the JPG copies are saved](guide:process-copies-folder)). The scans are not changed. |

Tick both to read the sheets and make the copies at the same time. CRATOR shares the computer between the two by itself; you do not choose the number:

- Beside a reading that reads handwriting on this computer, on a computer with up to 16 logical processors: one image at a time for every 4 processors (at most 4), at a lower priority, so the copies use only the time the reading leaves.
- Otherwise: the copies get workers of their own (4 on most computers), and the sheets are read with that many fewer workers.

Tick only **Compress scans to JPG** to make only the copies: then the copies use every processor but one (at most 8 images at a time), the **Output** panel is hidden, the template is not needed, and the button says **Start compression**. One tick always stays on: the last one ticked cannot be taken off.

What each copy is:

- The image is made smaller to fit within 1440 × 810 pixels (a portrait A4 scan becomes about 573 × 810), keeping its proportions and its DPI, and saved as a JPG of quality 50 in colour. A copy is a small fraction of the scan's size.
- The sub-folders of each bundle are kept. When you chose a single bundle's folder (for example `EBDL002`), every copy goes under a folder of its name, its own folders too: `Compressed Files\EBDL002\Part 1\...`. Scans lying directly in any other scans folder go to a folder of that folder's name.
- Only `.tif`, `.tiff`, `.jpg` and `.jpeg` files are copied; files named `omr_marker.jpg` are skipped.
- A copy has the scan's name with `.jpg`. When two scans in one folder would give the same name (`S001.tif` and `S001.jpg`), one of them becomes `S001_2.jpg`.
- Each copy is written completely or not at all: a stopped or failed image never leaves a half-written JPG. A copy of the same name made earlier (the same bundle again) is replaced.

> [!WARNING]
> The copies are much smaller than the scans. Keep the original scans: barcodes, QR codes, ICR boxes and handwriting need full-size images, so CRATOR always reads the originals.

### Where the JPG copies are saved {#process-copies-folder}
<!-- keywords: save jpg copies in, jpg folder, copies folder, compressed files, another folder, another drive, network folder, where are the jpg copies, default -->

When **Compress scans to JPG** is ticked, **Save JPG copies in** appears under it:

- Empty, it shows "Compressed Files in the output folder (default)": the copies go to the output folder's **Compressed Files** folder.
- **Browse** opens the folder window "Choose where the JPG copies are saved": choose another folder, on another drive or a network folder too. CRATOR remembers it on this computer.
- The cross (**Clear**) next to a chosen folder goes back to the default.

The line under it says "One folder per bundle. The scans themselves are not changed." A chosen folder holds the bundle folders directly, for example `D:\JPG copies\EBDL002\EBDL0020001.jpg`. Making only the copies (**Compress scans to JPG** alone) uses the same folder.

Some folders cannot hold the copies. A warning under the box, **Choose another folder for the JPG copies**, then says why, and **Start** waits until you choose another:

| Folder | The warning says |
|---|---|
| The scans folder, or a folder inside it | "The JPG copies cannot be saved in the scanned sheets folder or a folder inside it: they would be read as scans next time. Choose another folder." |
| A folder that holds the scans folder | "The scanned sheets folder is inside “…”: choose a folder for the JPG copies outside it." |
| The output folder itself | "“…” is the output folder: it holds the CSV, Excel, Access and Batches folders. Choose a folder inside it, such as Compressed Files, or another folder." |
| A folder the scans are moved to after reading (**Processed_files**, **Error_files**, the chosen ones too), or a folder inside one | "“…” is where the scans are moved after reading: choose another folder for the JPG copies." |
| CRATOR's own record of a batch (`.crator`) | "“…” is CRATOR's own record of a batch: choose another folder for the JPG copies." |
| A **Batches**, **CSV**, **Excel** or **Access** folder of an output folder | "“…” is a folder CRATOR makes for the result files: choose another folder for the JPG copies." |
| A path that is not complete | "Choose a full folder path for the JPG copies (for example D:\JPG copies)." |

A **Compressed Files** folder, of this output folder or another, can be chosen.

If the folder goes away during a run (a USB drive is pulled out, a network folder is lost), the error of the copies that could not be saved is shown under the **JPG copies** row; the reading goes on. The **Ready** panel lists the folder as **JPG copies**. Nothing else in CRATOR uses the copies: Results, handwriting, AI and grading always read the original scans.

### Batch names {#process-batch-name}
<!-- keywords: batch name, bundle, bundle folder, MBDL001, EBDL002, BDL, subject letter, bundle number, range, which bundles were scanned, file name, E2-E4_M3, naming -->

SilverZone keeps the sheets in bundles by subject, and each bundle is scanned into a folder named after it: `MBDL001` is **M**athematics (the first letter is the subject), **BDL** (bundle), number **001**. A batch is named after the bundles in its scans folder, and its result files after the batch and its number of sheets (`E2_E4_M3_M5_1928.csv`: 1,928 sheets, errors included), so the **CSV** folder shows which bundles have been done and how many sheets each batch had:

- by subject letter, in alphabetical order, then by bundle number, without the leading zeros;
- consecutive bundle numbers as a range, `E2-E4` (bundles 2, 3 and 4); two in a row too, `E8-E9`;
- the groups joined by `_`.

| Bundle folders in the scans folder | Batch name |
|---|---|
| `EBDL002`, `EBDL004`, `MBDL003`, `MBDL005` | `E2_E4_M3_M5` |
| `EBDL002` … `EBDL004`, `EBDL008`, `EBDL009`, `EBDL015` … `EBDL017`, `MBDL003`, `MBDL005` … `MBDL007` | `E2-E4_E8-E9_E15-E17_M3_M5-M7` |
| `MBDL005` chosen as the scans folder itself (its scans directly inside, or in folders of its own such as `Part 1`) | `M5` |

A bundle folder's name is the subject's letter, `BDL`, then the bundle number (capitals or not; a space, `-` or `_` may come before the number): `MBDL001`, `ebdl017` and `MBDL-7` are bundle folders; `MBDL005 (2)`, `Part 1`, `M5`, `Rescan` and `1. Input` are not. A bundle folder may hold folders of its own, such as `Part 1` (they belong to it), and a folder with no scans in it is not counted.

Under the ticks, the Sheets panel shows the name before you start: "Batch name **E2_E4_M3_M5** · 4 bundles, 4 sheets · result files E2_E4_M3_M5_4". The name comes from the bundle folders at once; the sheets are counted meanwhile ("4 bundles, counting sheets: 34,000…"), the result files' name follows once they are counted, and **Start processing** does not wait for the count. The start bar shows the batch name after the arrow, and the **Ready** panel lists it. Inside CRATOR (the Results list, **Batches**, the question below) the batch keeps its name without the count, so the same bundles scanned again with another number of sheets are still the same batch.

### When the scans folder cannot be processed yet {#process-batch-problems}
<!-- keywords: not a bundle folder, cannot be processed yet, sheets lie directly, outside the bundle folders, rename folder, not ready, refused -->

A batch is not started when its name would not show its bundles. The Sheets panel then says **This folder cannot be processed yet** with the reason, **Start processing** is greyed out, and the **Ready** panel shows "Batch name: Not ready: see the scanned sheets folder above.":

| Message | Fix |
|---|---|
| "“Rescan” in “1. Input” is not a bundle folder: a bundle folder is named after its subject and number, for example MBDL001 or EBDL002. Rename or move it, then start again." (several such folders are named, then counted: "and 2 more") | Rename the folder to its bundle's name, or move it out of the scans folder. |
| "3 sheets lie directly in “1. Input”, outside the bundle folders. Move them into the bundle's folder, then start again." | Move the scans into their bundle's folder. |
| "“1. Input” is not a bundle folder, so the results cannot be named after its bundles. Put the sheets in a folder named after their bundle (for example MBDL001), or choose the folder that holds the bundle folders." | The scans lie in a folder that is not a bundle and has no bundle folders. |

Only reading is refused: **Compress scans to JPG** alone works on any folder.

### Scans after reading {#process-scans-after}
<!-- keywords: processed_files, error_files, move scans, cut, scans after reading, what is not done, processed folder, error folder, move the scans out, try again, move now, leftover scans -->

**Move the scans out when the batch is done** (on by default; shown when the sheets are read) keeps the scans folder for what is still to do. When a batch is done, CRATOR moves:

| Sheet | Goes to |
|---|---|
| Read (also a sheet without a barcode, or one that needs review) | **Processed_files** |
| Not read: corner marks not found, sheet not straight or printed on another form ("Alignment unsure"), or the picture could not be opened | **Error_files** |

Each scan keeps the folder it was in: `1. Input\EBDL002\EBDL0020001.jpg` becomes `1. Input\Processed_files\EBDL002\EBDL0020001.jpg`. When you chose a single bundle's folder as the scans folder, its name stays below: `EBDL002\Processed_files\EBDL002\...`. When every sheet of a folder has moved, its other files (notes, `Thumbs.db`) go with them to **Processed_files** and the empty folder is removed; the scans folder itself always stays.

**Processed_files folder** and **Error_files folder**: empty means a folder of that name inside the scans folder. **Browse** chooses another place (another drive too); CRATOR remembers it. A chosen folder must be directly in the scans folder or outside it, the two must be different, and neither can be one of CRATOR's own folders; otherwise **Choose other folders** says why and **Start** waits. The result files keep showing where each sheet was scanned (**File Path**, **Folder**); CRATOR finds the moved pictures by itself (Results, handwriting, AI, grading).

What stays where it is, and why:

- A scan CRATOR did not read: one added while the batch was read, a sheet of a stopped run, a PDF or other format CRATOR does not read. A folder that still holds one keeps all its files.
- A scan open in another program, or that CRATOR may not remove (no permission): it stays, with the reason, and **Try again** moves it later. A read-only scan is moved as Explorer moves it (the copy keeps the read-only attribute).
- A scan changed since it was read, a link to another folder, or one whose new path would be too long for Windows (a folder over 247 characters, a file over 259): it stays for good, with the reason, and no **Try again** is offered for it; everything else moves.
- A sheet whose file could not be looked at when it was read: the batch has no record of what its scan was, so a file of that name is never moved on its name alone. It stays for good, "with no record of what it was when it was read".
- A name already taken in **Processed_files** or **Error_files** is never overwritten: the scan gets a number, `EBDL0020001 (2).jpg`. Every file saved under a number is counted, and **List** on the line opens a list of them and of the other files that went with their folders.
- If the drive of the scanned sheets folder goes away while the scans move, the move stops ("The drive of the scanned sheets folder is not available ...") and **Try again** goes on later.

Nothing moves when the run is stopped (while it prepares, reads or writes the result files) or ends with an error, when its result files could not be written, when only JPG copies are made, or when the scans folder is itself inside a **Processed_files** or **Error_files** folder ("This folder is inside “Processed_files”: its scans are read, and stay where they are."). While the scans of a batch are being moved, another run on the same scans folder waits: "CRATOR is still moving the scans of batch E2 out of this folder (40,312 of 100,000). Start again when that is done." On the same drive this takes about half a minute for 1,00,000 scans; to another drive each scan is copied, checked and then removed, which takes longer. The moving goes on in the background (Results opens at once), and after a stop of CRATOR it goes on when CRATOR starts again.

If another program (a backup or a virus scanner) holds CRATOR's record of a move open for a moment, the line says "The record of this move cannot be read just now (another program has it open); it is read again in a moment." and looks again. A move is never shown as stopped for that, and a run on its scans folder still waits while it moves.

### Output folder {#process-output-folder}
<!-- keywords: output folder, results folder, save results to, where results go, clear output, CSV folder, Excel folder, Access folder, Batches, Compressed Files, shared folders -->

One folder for every batch, for example `D:\OMR_Crator_Process\2. Output`. Leave it empty to use the default (below), or click **Browse** to choose a folder. The cross (**Clear**) next to a chosen folder goes back to the default. Each batch adds its files to it:

```
2. Output\
  CSV\               E2_E4_M3_M5_1928.csv     E5-E7_M8_2425.csv   (one file per batch)
  Excel\             E2_E4_M3_M5_1928.xlsx    E5-E7_M8_2425.xlsx
  Access\            E2_E4_M3_M5_1928.mdb     E5-E7_M8_2425.mdb
  Compressed Files\  EBDL002\ EBDL004\ MBDL003\ MBDL005\ EBDL005\ ...
  Batches\           E2_E4_M3_M5\  E5-E7_M8\   (CRATOR's record of each batch)
```

- **CSV**, **Excel** and **Access** hold the result files, one per batch, named after its bundles and its number of sheets. Each folder is made when it is first needed: **Excel** when Excel files are ticked, **Access** when Access is (see [Result files](guide:process-formats)).
- **Compressed Files** holds the JPG copies, when **Compress scans to JPG** is ticked and **Save JPG copies in** is left empty (see [Where the JPG copies are saved](guide:process-copies-folder)).
- **Batches** holds CRATOR's record of each batch (its `.crator` folder and the pictures of image crops): what the Results screen opens to show, correct and save the batch again. Leave it there; the result files are written again from it.

Rules:

- It cannot be the scans folder or a folder inside it.
- It cannot be one of CRATOR's own folders: `.crator` or `.crator.prev` (a batch's record and its backup), or the **CSV**, **Excel**, **Access**, **Compressed Files** or **Batches** folder of an output folder, or a folder inside them. The Sheets panel then says **Choose another output folder**, for example "“.crator.prev” is CRATOR's own record of a batch (or its backup), not an output folder. Choose the folder above it, “Output”.", and **Start** is greyed out.
- On Windows the path of `Batches\<batch name>` in it must be shorter than 180 characters, so keep the output folder short when a batch has many bundles.

> [!TIP]
> In the folder window, **Select Folder** takes the folder highlighted in the list, if one is, not the folder you are in. To choose the folder you are in, click an empty spot in the list first (nothing highlighted), then **Select Folder**.

The line under it says "The CSV, Excel, Access and Batches folders are made here." When only JPG copies are made, it says "The JPG copies go to its Compressed Files folder, unless you choose another folder above." When the same bundles were processed into it before, CRATOR asks first: see [When the batch is already in the output folder](guide:process-replace-warning).

Batches processed before 11 November 2026 (CRATOR 2.3.2 and earlier) keep their result files in their own results folder, beside their record; the Results screen opens and saves them there, as before.

### The default output folder {#process-output-default}
<!-- keywords: default output, Downloads, CRATOR Results, default folder -->

With **Output folder** empty, every batch goes to **Downloads > CRATOR Results** (the line under it ends with "Default: Downloads › CRATOR Results."). The grey text in the box shows the full path.

**Name (optional)**, under the batch name: a name for this batch, for example *Delhi schools, day 2*. The line under it says "Shown on Results, to tell your batches apart.": the Results screen lists the batch by this name, with its folder under it. The folder and the result files keep the bundle name. You can change the name later on the Results screen (see [Name a batch](guide:results-batch-name)). It is shown when the sheets are read.

> [!TIP]
> To keep an earlier batch's results when you process the same bundles again, choose **Keep both** when CRATOR asks: the new one is saved as `E2_E4_M3_M5 (2)`, its files `E2_E4_M3_M5 (2)_12.csv` (12 sheets).

## Output panel {#process-output}
<!-- keywords: output panel, output settings, formats, handwriting -->

The Output panel decides which files are written and how handwriting is read. All its controls are locked while a run is going ("Settings are locked while sheets are being processed"). The same result files and handwriting choice are also in [Settings > Processing defaults](guide:settings-processing); both places change the same setting. How many sheets are read at the same time is set only in Settings (see [Processing performance](guide:process-workers)).

### Result files: CSV, Excel, Access {#process-formats}
<!-- keywords: CSV, Excel, xlsx, Access, mdb, accdb, Access 2002-2003, ERP, formats, file types, output files -->

| Option | Default | What you get |
|---|---|---|
| **CSV** | Always on (cannot be turned off) | `CSV\<batch>.csv` in the output folder: one row per sheet, every value as text (leading zeros kept), readable by any program. |
| **Excel (.xlsx)** | On | `Excel\<batch>.xlsx`: the same table with coloured cells (yellow needs review, red error, blue edited, orange a `Correction` of 1) and a **Run info** sheet. |
| **Access (.mdb)** | Off | `Access\<batch>.mdb`: the same table as an Access database, in the Access 2002-2003 format (`.mdb`) that the ERP reads. Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

Each type goes to its own folder in the output folder (**CSV**, **Excel**, **Access**), made when it is first needed.

Columns, unless the template sets another order or other titles (**Column order** on the Results screen or **Columns** in the drawer: every column can be moved, renamed and left out of the files, see [Column order](guide:results-column-order)): `File`, then the template's columns (in the order of the drawer's **Layers** list: top to bottom, or as arranged there by dragging; or the order saved for the template), then `Error`, `Status`, `Review Notes`, `Folder`, `File Path`. With Second mark **Decide**, each question holds one answer, from the reading the Results screen's **Intelligence** switch shows (on for a new batch: the marking rules' answers), and `Status` and `Review Notes` are of that reading too (see [Intelligence](guide:results-intelligence)). `Error` is 1 for a sheet that goes to a person (the image could not be opened, the corner markers were not found, or the alignment is unsure) and 0 for every other sheet; an Error row leaves its bubble answers blank, while codes and handwriting stay so you can find the sheet. For a template with handwriting or ICR boxes, the last column is `Handwriting To Check`: the box values of the sheet that are still flagged after reading (and after AI, when it was used), for example `Email_ID, Mobile_Number` (a column given another title in the files is named by that title), blank when there are none; no other column moves for it. A template whose printed details are checked for corrections (see [Printed details](guide:drawer-printed-details)) has `Correction` after it: `1` for a sheet a student wrote on in the printed details, for your team to check, and `0` for every other sheet, like `Error`; the sheet does not need review for it. When the window's print boxes name corrected values, their columns come right after `Correction` (for example `Name_Corrected`, `Class_Corrected`, `Section_Corrected`, `Subject_Corrected`, `Parent_Name_Corrected`): the whole corrected value AI read, blank when that detail was not corrected; one AI could not read for sure is blank and named in `Handwriting To Check`.

If Access cannot be created, CSV and Excel are still written, a file ending in `_ACCESS_EXPORT_WARNING.txt` in the **Access** folder explains why, and the finished panel may show "Access database was not created: ...".

Batches processed before 23 November 2026 have an `.accdb` file instead (for example `Access\E2_E4_M3_M5_1928.accdb`). The Results screen still lists and opens it (**Open Access database**). The next time that batch's files are written with Access ticked (**Save result files**, a new column order, a handwriting reading), CRATOR writes the `.mdb` and removes that `.accdb`, which held the same batch's earlier results; processing the same bundles again with **Replace it** removes it too, as it removes the rest of the replaced batch's files. A file of another name is never touched. If the `.accdb` is open in Access, it is left in place and the notes say so: close it and click **Save result files** again.

### Handwriting: With AI check, Without AI or Don’t read {#process-handwriting}
<!-- keywords: handwriting, read handwriting, with ai check, without ai, don't read, recommended, ai, google, paid, free, on this computer, read with, box setting, contact details, name, email, mobile, several values, unclear, ai key, as set in the template, offline only, read offline first, when the batch is done, google batch, unsure sheets now -->

![The Output panel of a template with handwriting boxes, with an AI key on this computer: Result files, and Handwriting with its three choices, With AI check (Recommended) chosen, Without AI and Don’t read, each with its line; Use defaults at the top right](shot:process-output-panel)

**Handwriting** appears when the template has handwriting boxes (free handwriting such as a name, a mobile number or an e-mail address); a template with only a correction window checked with AI shows **Corrections** instead (see [Corrections: a template with only a correction window](guide:process-corrections-only)). It has three choices, each with one line under it:

| Choice | The line under it | What the run does |
|---|---|---|
| **With AI check** (marked **Recommended**; the default) | "Google AI checks every sheet. Paid; files a few minutes later." | The handwriting is read on this computer first. When the reading is done, Google AI checks it, at half price. The result files are written when Google's answers are in, usually a few minutes later. |
| **Without AI** | "Free. Nothing is sent from this computer." | The handwriting is read on this computer only. Nothing is sent and nothing is paid. The result files are written at once. |
| **Don’t read** | "Handwriting columns stay empty." | No handwriting is read. You can read it later on the Results screen (see [Skipped handwriting? Read it later in Results](guide:process-handwriting-later)). |

Bubbles, barcodes, QR codes, ICR boxes (one character per box), image crops and the check of the printed details are read in every case.

What **With AI check** sends:

- Each handwriting box has its own **Read with** setting in the template, **Offline** or **AI** (in the side panel of the [drawer](guide:drawer-zone-handwriting), or on the Data tab of the [designer](guide:designer-handwriting)). Google reads every value of the boxes set to AI, the clear ones too, and only the unclear values of the boxes set to Offline. On a template with no box set to AI only unclear values are sent, and the line under the choice says "Google AI checks the unclear values. Paid; files a few minutes later."
- With a correction window set to **Check with AI**, the window of each sheet where the check found a mark goes too, and Google's answer becomes the sheet's `Correction`; for a sheet AI says yes to, a second request reads the corrected values of the details named in the window's print boxes (see [The correction window](guide:drawer-printed-details)).
- It costs about 2.3 paise a sheet with one contact box (see [What is sent, and what it costs](guide:settings-gemini-cost)).
- While Google reads, the **AI check (Google)** row of the run panel shows how far it is (see [AI check (Google)](guide:process-progress-ai)). You can start the next batch meanwhile: this one finishes by itself, and Results shows it.
- In Settings, **When AI checks the handwriting** can be set to **During the reading**: AI then reads the boxes set to AI while the sheets are read, at full price; the correction windows (and their corrected values) are read at once right after the reading, and the files are written when that is done. The line under **With AI check** then says "Google AI reads every sheet during the reading. Paid." (on a template with no box set to AI: "No box on this template is set to AI: nothing is sent during the reading."). See [When AI checks the handwriting](guide:settings-ai-when).

Without an AI key on this computer, **With AI check** is greyed out and its line says "Needs an AI key on this computer." with the link **Add an AI key**. The link opens a small window with the key box: "With AI check needs an AI key on this computer. Until one is added, handwriting is read on this computer only." (see [Set up AI (optional)](guide:settings-gemini)); you stay on the Process screen. Until a key is added, **Without AI** is shown chosen and a run reads that way. Your choice is kept: once a key is added, **With AI check** is chosen again by itself.

Notes under the choices, one line each, appear only when they apply:

- "“Contact details” stays empty: only AI can read it." when **Without AI** would leave a box empty (see [Boxes that hold several values](guide:process-handwriting-several)).
- "Corrections are checked without AI." when the template's correction window is set to **Check with AI** but this run does not send the windows to Google: **Without AI**, **Don’t read**, or **During the reading** on a template with no box set to AI. The check on this computer then decides the `Correction`, and the corrected-value columns stay blank (see [The correction window](guide:drawer-printed-details)).

Handwriting that CRATOR is not sure about is flagged "Handwriting unclear", so the sheet shows up for review (unless the box's **Flag unclear handwriting for review** option is turned off in the template). The reader on this computer flags a value only when it is not sure of letters or digits, not because of spaces, dots, apostrophes, commas or hyphens in a name or free-text box. An e-mail address or a mobile number that is not in its form counts as unclear too, when the template checks it (see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)). Google is sent the picture of the whole handwriting box, so it also reads writing that ran past a value's own box. What Google cannot read either stays flagged, and the result files list it in their last column, `Handwriting To Check`.

CRATOR remembers your choice; **Use defaults** puts back **With AI check**.

> [!NOTE]
> A choice saved by CRATOR 2.5.0 or earlier is changed once, when this version's Process screen first opens (see [Where preferences are kept](guide:settings-storage)); every run reads as before. Only **Unsure sheets now** is no longer offered: it became **With AI check**, and the Process screen says so once, "Your handwriting setting changed": "“Unsure sheets now” is no longer offered here: the sheets now go to Google AI after the reading, at half price. Results still offers Read with AI." **Got it** closes the note.

### Corrections: a template with only a correction window {#process-corrections-only}
<!-- keywords: corrections only, correction window only, no handwriting box, old sheets, read again, corrected values only, Correction column, corrections choice, check the corrections with ai -->

A template with no handwriting or ICR box whose correction window is set to **Check with AI** (for example a template made to add `Correction` and the corrected values to sheets read before, with nothing else read again) shows the same three choices under the title **Corrections**:

| Choice | The line under it | What the run does |
|---|---|---|
| **With AI check** | "Google AI checks the corrections. Paid; files a few minutes later." | The check on this computer looks at every sheet's window; the windows where it finds a mark go to Google after the reading, and Google's answer becomes the sheet's `Correction`; for a sheet AI says yes to, a second request reads the corrected values. Exactly as on a template with boxes. The result files are written when Google's answers are in. With **During the reading** in Settings the line says "Google AI checks the corrections right after the reading. Paid." and the windows are read at once right after the reading. |
| **Without AI** | "Free. The corrections are checked on this computer." | The check on this computer decides the `Correction`; the corrected-value columns stay blank. The files are written at once. |
| **Don’t read** | "As Without AI: this template has no handwriting box." | The same as **Without AI**. |

The run panel's **AI check (Google)** row counts the windows sent (*windows*, not sheets) and says "Google is checking the correction windows. Usually a few minutes"; when it is done, how many corrections it found. The result files have `Handwriting To Check` for the corrected values AI could not read for sure. When no window has a mark, nothing goes to Google and the files are written at once.

### Boxes that hold several values {#process-handwriting-several}
<!-- keywords: several values, contact band, only ai can read, stays empty, left blank, set up ai, value boxes, every box here needs ai -->

The reader on this computer reads one value per box. A box that holds several values (for example the contact band of the built-in **Olympiad, 50 questions** template: parent's name, mobile number, e-mail and WhatsApp name in one box) is always set to AI. Only AI can read it, unless each value has its own box inside it: then the reader on this computer reads each value from its own box (see [Several values: a box for each value](guide:drawer-value-boxes)), and the rest of this section does not apply to it. The template is never changed for this.

- **With AI check**: Google reads the box. Its columns are filled when Google's answers are in.
- **Without AI**: the box stays empty, and a note under the choices names it: "“Contact details” stays empty: only AI can read it." (two boxes: "“A” and “B” stay empty: only AI can read them."; three or more: "3 boxes (“A”, “B”, “C”) stay empty: only AI can read them."). The finished panel says it again: "The handwriting box “Contact details” was left blank: it holds several values, which only AI can read."
- No AI key on this computer: the run reads as **Without AI**, so the box stays empty too. The finished panel says, for example, "AI is not set up on this computer, so “Class” was read offline and “Contact details” was left blank (it holds several values, which only AI can read)."
- When every handwriting box of the template holds several values, nothing can be read on this computer: **Without AI** is greyed out, with the line "Every box here needs AI: nothing is read on this computer." (if it was your choice, **Don’t read** is shown chosen), and **With AI check** says "Google AI reads every sheet during the reading. Paid.": AI reads the boxes while the sheets are read.

### Which choice to use {#process-handwriting-why}
<!-- keywords: which handwriting choice, recommended, default, cost, privacy, no internet, free, paid, why -->

- **With AI check** (the default) for everyday batches. The handwriting is read on this computer and then checked by Google at half price: Google corrects many values the reader on this computer got wrong, and it reads boxes that hold several values.
- **Without AI** for a batch that must not leave this computer (no internet, or no cost).
- **Don’t read** when you only need the answers and the roll numbers now. The Results screen can read the handwriting later, without reading the bubbles again.

None of these changes the template. Whoever makes the template decides, box by box, which boxes may go to AI (**Read with**); the choice here decides whether AI is used in this run.

### Speed with handwriting {#process-handwriting-speed}
<!-- keywords: handwriting speed, slow handwriting, how long, AI speed, google speed, reader processes -->

- Bubble reading never waits for handwriting: the two run side by side, each with its own row in the run panel, and the run is done when both are.
- **Read on this computer**: CRATOR keeps part of the processors for the handwriting readers (3 in 8 on a computer with up to 16 logical processors, at least 2; on a larger computer a quarter, from 2 to 8), so the bubbles are read with a few fewer workers. When the bubbles and the JPG copies are done, the handwriting readers take over the free processors. On a graphics card CRATOR can use, the handwriting is read there (see [Read handwriting on the graphics card](guide:settings-handwriting-card)).
- **Checked by Google** (**With AI check**): Google usually answers within a few minutes (2,726 sheets took about 7 minutes in November 2026), at most within a day.
- **Read with AI during the reading** (**During the reading** in Settings): the speed depends on your internet connection, on Google, and on **AI requests at once** in [Settings](guide:settings-gemini-concurrency) (default 8). It is usually slower than bubble reading, so the **Reading sheets** row finishes first and the **Handwriting** row catches up.

### Skipped handwriting? Read it later in Results {#process-handwriting-later}
<!-- keywords: read handwriting later, after processing, forgot handwriting, results read handwriting, don't read -->

If you processed with **Don’t read**, open the batch in [Results](app:results). When the template saved with the batch has handwriting boxes that were not read yet, the top bar has **Read handwriting**: it reads only those boxes for every sheet, on this computer, without reading the bubbles again, and updates the result files. Boxes that hold several values are not read this way (only AI can read them: the line under the Results top bar offers **Read with AI**).

Other states of the same button:

- **Retry handwriting (n)**: handwriting was read, but failed on n sheets. It reads only those sheets again.
- **Continue reading handwriting (n left)**: a reading stopped part-way, for example after **Stop handwriting only** during processing or **Stop reading** on the Results screen. It reads only the sheets not read yet, including any that failed. Sheets already read are kept and are not read again (with AI, not paid for again).
- No button: every sheet was read.

Retry and Continue use the reader the batch was processed with: AI for the boxes set to AI only for a batch processed with **With AI check** and **During the reading** (in Settings) while this computer had an AI key; the reader on this computer for every other batch, also one checked by Google after its reading. So a reading on the Results screen never sends a box to AI you did not choose (batches processed with an earlier CRATOR version are read as their template says). Once a reading has finished, the top bar's **More actions** menu (the three dots) has **Read handwriting again offline…** and **Read the boxes set to AI with AI…**, which read every sheet again; with AI that means a new request for every sheet.

See [Read handwriting after processing](guide:results-read-handwriting).

It always uses the template saved with the batch. Boxes you add to the template afterwards are not read this way; process the batch again for that.

### Processing performance is in Settings {#process-workers}
<!-- keywords: workers, threads, cores, CPU, speed, parallel, how many workers, balanced, maximum, custom, processing performance, where is processing performance -->

**Processing performance** (how many sheets CRATOR reads at the same time: **Balanced**, **Maximum** or **Custom**) is set in **Settings > Processing defaults**. The Process screen does not show it; every run uses the setting. See [Processing performance](guide:settings-workers).

### Use defaults {#process-use-defaults}
<!-- keywords: use defaults, reset output, restore output settings -->

**Use defaults** at the top right of the Output panel ("Puts the output settings back to their default values.") sets:

- result files: **CSV** and **Excel (.xlsx)** on, **Access (.mdb)** off;
- **Handwriting**: **With AI check** (only considered when the template has handwriting boxes).

It does not change the template, the folders, the ticks under **What to do** or **Save JPG copies in**. "Defaults restored" appears with **Undo**. The link is greyed out when everything already uses the defaults ("Already using the defaults") and while a run is going.

## Start processing {#process-start}
<!-- keywords: start, start processing, run, begin, go -->

The start bar at the bottom left shows the template name and "scans folder → batch name" (or "Choose the scanned sheets folder to begin"; "not ready" after the arrow when the folder cannot be processed yet). When only JPG copies are made it says **JPG copies of the scans** and "scans folder → Compressed Files" (or the name of the folder chosen in **Save JPG copies in**).

**Start processing** is available when a template without problems, a scans folder that makes a batch name, and an output folder are set, and nothing is running. When you click it, CRATOR:

1. looks at the scans folder again (a folder may have changed meanwhile), and asks first when the output folder already has this batch (see below);
2. looks for the AI key when the handwriting is to be checked or read with AI (without one, the handwriting is read on this computer only: a run never fails for lack of a key), and checks that the reader on this computer is installed;
3. starts the run at once: the run panel shows **Preparing** while CRATOR finds every sheet in the folder ("Finding sheets: 34,000 found"; a few seconds for a lakh of sheets on this computer's disk, longer on a network folder), then starts reading, and the JPG copies when **Compress scans to JPG** is ticked. Its clock starts at your click. **Stop** works from the first moment: a run stopped while it is preparing leaves nothing in the output folder.

**Start compression** (only **Compress scans to JPG** ticked) needs a scans folder and a place for the copies (the output folder, or the folder chosen in **Save JPG copies in**), and starts the copies at once.

### The Ready panel {#process-ready}
<!-- keywords: ready, checklist, before you start, nothing is running, template chosen, folder chosen, jpg copies folder -->

Before a run, the run panel is **Ready** ("Nothing is running") with a short checklist of what the run needs:

| Line | Ticked when | It shows |
|---|---|---|
| **Template** | A template without problems is chosen. | Its name (or "Not chosen", with **Choose**). A template with a problem shows a red warning sign and "name: cannot be used". A yellow sign and "name: these scans do not look like it" is only a warning: you can start (see [These scans do not look like this template](guide:process-template-other-form)). |
| **Scanned sheets folder** | A scans folder is chosen. | The folder's name (or "Not chosen", with **Choose**, which opens the folder window). |
| **Batch name** | The scans folder makes a batch name (when the sheets are read). | The name, for example `E2_E4_M3_M5`, or a red sign and "Not ready: see the scanned sheets folder above." |
| **Scans after reading** | The scans can be moved as chosen (shown when the sheets are read). | "Moved to Processed_files and Error_files", "Left where they are", or a red sign: "Choose other folders", "Waiting: the last batch's scans are being moved". |
| **Output folder** | An output folder is known, and (on Windows) the path of the batch's record is short enough. | The folder's name, "(default)" when it is the default folder. When the path of `Batches\<batch name>` would be longer than 180 characters, a red sign and, for example, "Path too long for Windows with this batch's name: shorten it by 12 characters.". |
| **JPG copies** | The copies' folder can be used (shown when **Compress scans to JPG** is ticked). | "Compressed Files (default)", or the chosen folder's name, or a red sign and "Choose another folder: see Save JPG copies in." (see [Where the JPG copies are saved](guide:process-copies-folder)). |

**Template** is listed only when the sheets are read. When every line is ticked, **Start processing** is available.

If something is wrong, a red message appears above the start bar; see [Troubleshooting](guide:process-troubleshooting).

### When the batch is already in the output folder {#process-replace-warning}
<!-- keywords: replace results, overwrite, same bundles again, process again, existing results, keep both, (2), corrected sheets, verified, graded, .crator.prev, backup -->

When the output folder already has a batch of the same name (the same bundles processed again, or only its CSV, Excel or Access file is there), CRATOR asks each time before it processes, and says what is there, for example:

**This batch is already in the output folder** *“E2_E4_M3_M5” holds the results of 1,289 sheets from the scans folder “1. Input”, processed 11 Nov 2026, 2:30 pm with “Junior paper”. They include 12 corrected sheets, 30 verified. Replacing it writes this batch’s results over its CSV, Excel and Access files; the earlier results are kept as a backup only until the next run. To keep both, save this batch as “E2_E4_M3_M5 (2)”.*

![The question before processing a batch the output folder already has: what E2_E4_M3_M5 holds, Cancel, Replace it and Keep both: save as “E2_E4_M3_M5 (2)”](shot:process-replace-warning)

- **Keep both: save as “E2_E4_M3_M5 (2)”** (the main button): this batch gets the next free name ("(2)", "(3)" ...), its files the count of its own sheets: `CSV\E2_E4_M3_M5 (2)_12.csv` and so on, and `Batches\E2_E4_M3_M5 (2)`. The earlier batch stays as it is.
- **Replace it**: processes the batch under its own name and, when the run finishes, replaces the earlier results and files (including any corrections, verified marks and grading settings, which belong to the earlier results). When the number of sheets changed, the earlier files (`E2_E4_M3_M5_1289.csv`) are removed once the new ones (`E2_E4_M3_M5_1301.csv`) are written; one open in another program is named in the finished panel instead.
- **Cancel**: nothing happens.

When only result files are there (its folder in **Batches** was removed), the message says "“E2_E4_M3_M5” already has result files in the output folder’s CSV, Excel or Access folder." The earlier results are kept once, in `.crator.prev` in its **Batches** folder, until the next run of the same batch; a run that is stopped or fails never replaces them.

## The run panel: one clock, a row for each part {#process-progress}
<!-- keywords: progress, processing panel, run panel, clock, elapsed, in all, time left, speed, sheets a minute, images a minute, rate, ETA, remaining, parts, rows, stuck, waiting, working out the speed -->

![The run panel during a run: Processing with the batch, the number of sheets and the template, the clock at the top right; Reading sheets and Handwriting with their counts, bars, speeds and time left; JPG copies all made, waiting for the reading to end; below them AI check (Google), Result files and Moving the scans, each saying what it waits for](shot:process-running)

From your click on **Start processing** (or **Start compression**) the run panel at the top right shows the run, to its end and for a while after it (see [Leaving the screen during a run](guide:process-leave)). Its title says what is happening:

| Title | When |
|---|---|
| **Preparing** | The sheets are being found. |
| **Processing** | The sheets are being read. |
| **Finishing** | Every sheet is read; the last parts are being done (JPG copies, packing for Google, the result files). |
| **Sending to Google** | The reading is done; only the AI check is left, and the sheets are being packed and sent to Google (see [AI check (Google)](guide:process-progress-ai)). |
| **Waiting for Google** | Google is reading the sheets, or its answers are being put in. |
| **Making JPG copies** | Only JPG copies are made (**Compress scans to JPG** alone). |
| **Done** | Every part is done (with a green tick; see [The finished panel](guide:process-finished)). |
| **Stopping**, **Stopped**, **Stopped with an error** | See [Stop](guide:process-stop) and [Stopped, or stopped with an error](guide:process-stopped). |

Under the title: the batch's name, the number of sheets and the template, for example "M1 · 2,727 sheets · Final_Template".

**The clock** at the top right ("1:52", or "1:04:10" past an hour) runs from your click on Start until the last part is done, with the label "elapsed". Then it stops and its label says "in all": the time from Start to the end of the last part. With **With AI check** that includes Google's answers and the result files written with them.

Under it there is one row for each part of the run, in the order they run, and only the parts this run has: **Reading sheets**, **Handwriting**, **JPG copies**, **AI check (Google)**, **Result files**, **Moving the scans**. Each row has:

- an icon: a dashed ring while it waits, a turning ring while it runs, a green tick when it is done, a square when it was stopped, a warning sign when something went wrong;
- its count at the right, for example "1,840 / 2,727" (a row that is done shows the total);
- while it runs, a thin bar, its speed at the left ("**1,020** sheets a minute"; "images a minute" for the JPG copies, "scans a minute" for moving the scans) and the time left at the right ("about 45 s left", "about 2 min 10 s left", "about 14 min left"). Until the speed is known it says "Working out the speed…";
- when it is done, the time it took ("Done in 2 min 41 s", "Done in 12 s", "Done in 1 h 4 min") and, at the right, a note or its average speed ("1,016 a minute");
- a line of words: what it does now, or, in grey, what it waits for.

The speed is measured over the last 30 seconds. When you open the screen during a run, each row starts from its own average since it started, until it has 30 seconds of its own. The time left is rounded: to 5 seconds under a minute, to 10 seconds under 10 minutes, then to whole minutes.

| Row | What its line says |
|---|---|
| **Reading sheets** | While the sheets are found, the agent's line ("Finding sheets: 34,000 found", "Found 300 sheets; preparing the output folder"), or "Finding the sheets". At the last sheet, "Saving the readings". When done, the note says how many sheets were scanned upside down: "3 upside down, read upright" (see [Sheets scanned upside down](guide:process-upside-down)). |
| **Handwriting** | "Starts with the reading" while it waits; then where it is read (see [The Handwriting row and Stop handwriting only](guide:process-progress-handwriting)). When done, how many sheets could not be read: "3 could not be read". |
| **JPG copies** | See [JPG copies](guide:process-copies). |
| **AI check (Google)** | See [AI check (Google)](guide:process-progress-ai). |
| **Result files** | "After the reading and handwriting" while it waits (with the AI check: "Written when AI's answers are in"). Then the finishing steps ("Keeping the handwriting read", "Checking the batch", "Writing the result files", "Writing the Access database") with the sheets written; with the AI check, "Checking the batch. Then written when AI's answers are in", and "Writing the result files" once the answers are in. When done, the files written: "CSV, Excel, Access". If they could not be written: "The result files were not written: …" (see [Warnings after a run](guide:process-warnings)). |
| **Moving the scans** | "At the end" while it waits, or "Starts when the JPG copies are done"; then how many scans are moved, with "scans a minute". When done: "2,727 to Processed_files" (", 13 to Error_files"), with the buttons **Processed_files** and **Error_files**, which open those folders. See [Scans after reading](guide:process-scans-after). |

So the panel never looks stuck: when a part is done, the other rows show which part is running, how far it is and what the next one waits for. **Stop** in the start bar stops the whole run (see [Stop](guide:process-stop)); the buttons on a row stop only that part.

The whole screen is locked during the run: the template, folders and output settings cannot change until the reading is done. While only the AI check is left, you can already start the next batch.

### The Handwriting row and Stop handwriting only {#process-progress-handwriting}
<!-- keywords: handwriting progress, handwriting row, stop handwriting only, AI progress, failed handwriting, what was read is kept, continue reading handwriting, graphics card, processor -->

When handwriting is read in the same run, the **Handwriting** row shows its count ("1,610 / 2,727"), its own bar, its speed and the time left. A line on the row says where it is read (see [Read handwriting on the graphics card](guide:settings-handwriting-card)):

| Line | Meaning |
|---|---|
| "Reading handwriting on the graphics card (NVIDIA GeForce RTX 4060)" | The graphics card reads the handwriting, with the card's name. |
| "Reading handwriting on the processor" | No graphics card is used: the computer has none CRATOR can use. |
| "Reading handwriting on the processor (150 sheets: the graphics card pays off from about 300 sheets)" | A small reading is read on the processor: there the card would not be faster. |
| "Reading handwriting on the processor (turned off in Settings)" | **Read handwriting on the graphics card** is **Off** in Settings. |
| "Reading handwriting on the processor (the graphics card is in use by another reading)" | Another reading is using the card at the moment. |
| "The graphics card stopped (the graphics card stopped answering); reading continues on the processor" | The card stopped working during the run, for example after a driver reset. The words in brackets say what happened. The sheets the card had not finished are read again on the processor; nothing is lost. |
| "The graphics card gave a wrong answer (...); what it read is read again on the processor, and reading continues on the processor" | The card computed wrongly. Every sheet it had read without its batch checked is read again on the processor ("Reading again on the processor: N sheets"); the readings are the processor's. |

On the graphics card the readings are checked against the processor's all the time; what the checks guarantee, and the one case they cannot rule out, is in [Read handwriting on the graphics card](guide:settings-handwriting-card).

**Stop handwriting only** (on the Handwriting row while it is reading) stops the handwriting reading but lets the bubble reading finish. The row then says "Stopped: what was read is kept". Those sheets get their handwriting values in the result files, and the cells of the sheets not reached yet stay empty. The finished panel says, for example, "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest."

On the Results screen the batch then offers **Continue reading handwriting (n left)**, which reads only the sheets that were not read: the sheets already read are not read again, so with AI they are not paid for twice. If the stop came before any sheet was read, the panel says "Handwriting reading did not finish; its columns were left blank." and Results offers **Read handwriting** instead. A handwriting process that ends early by itself (for example after an error) is treated the same way as a stop. See [Skipped handwriting? Read it later in Results](guide:process-handwriting-later).

### AI check (Google) {#process-progress-ai}
<!-- keywords: ai check, google, waiting for google, packing, sending, google is reading, putting ai's answers in, half price, start the next batch, corrections found, files later, queue is full, nothing was sent -->

With **With AI check** (and **When AI checks the handwriting** on **After the reading** in Settings), the run has an **AI check (Google)** row. It says "Starts when the reading and handwriting are done", then:

| The row says | What happens |
|---|---|
| "Packing the sheets for Google" | CRATOR cuts each sheet's handwriting boxes (and correction windows) from the scans and packs them; the count shows the sheets packed. |
| "Sending to Google: 18 MB of 46 MB" | The packed sheets go up to Google. If Google cannot be reached, or its queue is full, the row says so ("Google could not be reached; CRATOR tries again at the next check", "Google's queue is full: sent when there is room"); nothing is lost and nothing is paid twice. |
| "Google is reading. Usually a few minutes" | Google reads the sheets; the count is Google's own count of the sheets read. CRATOR asks every 30 seconds. |
| "Google is reading the corrected values (a second round for the sheets AI marked). Usually a few minutes" | With a correction window whose print boxes name corrected values: once AI's answers on the windows are in, the windows AI said yes to go to Google again, with the question how each detail reads after the correction; the count is of those sheets. The files wait for these answers too, and so does the clock. |
| "Putting AI's answers in" | Google's answers are laid over the readings of this computer; the count shows the sheets done. Then the **Result files** row writes the files. |

When it is done, the row says how long it took and, when correction windows were sent, how many corrections Google found ("64 corrections found"); or "Nothing to send".

With **During the reading** in Settings, the row is called **AI check** and comes after the reading: the correction windows of the sheets where the check found a mark are read at once ("Checking 300 correction windows with AI now"), then the corrected values of those AI said yes to ("Reading the corrected values of 64 sheets with AI now"); the count is of the windows read, the title **Checking with AI**, and the files are written when it is done.

When the reading is done and only the AI check is left, the title is **Sending to Google**, then **Waiting for Google**, and a note says: "The reading is done. You can start the next batch; this one finishes by itself, and Results shows it." **Start** can be used again. The batch is already on the Results screen, where you can review it while Google reads; the Results list shows how far Google is, and so does **Recent results** ("AI 45%"); see [Google batch: AI at half price](guide:results-google-batch). The result files are written when Google's answers are in, so no half-checked file reaches anyone; the clock runs until then.

If the batch is cancelled on the Results screen, the row says "Cancelled on the Results screen". If the AI batch stops (for example the AI key was removed), the row says why, or "The AI batch stopped: the Results screen offers Try again.". If nothing could be sent at all, the row shows a warning, "Nothing was sent to Google: …" with the reason and "The result files were written with this computer's readings.", and the run is still **Done**.

### Stop {#process-stop}
<!-- keywords: stop, cancel run, abort, interrupt, stop jpg copies, stop handwriting only -->

**Stop** (red, in place of **Start processing**) stops the whole run: the bubble reading, the handwriting and the JPG copies. The panel shows **Stopping**, then **Stopped**: "Processing was stopped. Start again to process the folder from the beginning."

- A stopped run does not continue later: starting again processes the whole folder from the first sheet.
- Results that were already in the output folder stay exactly as they were, and no scan is moved: the **Moving the scans** row says "Nothing was moved", the **Result files** row "Not written".
- To stop only one part, use the button on its row: **Stop JPG copies** or **Stop handwriting only**.
- When every sheet is already read and the run only waits to put its results in place (the line says *Waiting: every sheet is read; the result files of this batch are being written by Save result files ...*), **Stop** first asks: stopping then throws this reading away, and every sheet would have to be read again. Click **Keep waiting** to let it finish.
- While the title is **Sending to Google** or **Waiting for Google**, the reading is done and there is no Stop for it on Process. To stop Google, use **Cancel** on the batch's strip on the Results screen (see [Google batch: AI at half price](guide:results-google-batch)): the answers already in are used, and the result files are written with what there is.

## JPG copies {#process-copies}
<!-- keywords: jpg copies row, compressed files, compression progress, stop jpg copies, open compressed files, compression finished, turned upright, making jpg copies -->

When **Compress scans to JPG** is ticked, the run panel has a **JPG copies** row. Its line says:

- "Starts when the sheets are found", then "Finding the TIFF and JPEG scans";
- while they are made: the count ("2,105 / 2,727"), "images a minute" and the time left, with **Stop JPG copies**, which stops only the copies ("Stopping"). The button is there only while images are being copied;
- when all are made while the sheets are still read: "All made. Waiting for the reading to end, to turn any copy of a sheet scanned upside down", then, if there are such sheets, "Turning 1 copy upright (scanned upside down)" (see [Sheets scanned upside down](guide:process-upside-down));
- when done: "Done in 3 min 08 s" (the time until the row ended, the wait for the reading included), the note "1 turned upright" when that happened, or else the copies made a minute (counted to the last copy made), and **Open**, which opens the folder of the copies;
- "No TIFF or JPEG scans in that folder" when there is nothing to copy.

An image that could not be copied (for example a damaged file) shows the last error under the row in warning colour; the other images are still copied. When the copies are stopped, the copies made so far stay; images being copied at that moment are not kept. The scans are never changed.

When only JPG copies are made (**Compress scans to JPG** alone), the panel's title is **Making JPG copies**, then **Done**, and it has only this row. Those copies keep each scan the way it was scanned.

### Leaving the screen during a run {#process-leave}
<!-- keywords: leave screen, switch screen, close browser, background, come back, reload page -->

The run continues if you open another screen, reload the page or close the browser tab. When you come back to Process while it is still going, the run panel picks it up again: the clock keeps counting from the real start of the run, and each row shows its count, its speed and its time left again. When it is done, the batch is also listed under **Recent results** (and the Results badge shows its flagged sheets).

A run started in this window is shown again when you come back to Process after it ended, for 30 minutes after its end, so that you can follow it to the end; for a day when it sent the handwriting to Google, which may still be reading it. After that the **Ready** list comes back, so that an old run does not hide it. After the page is reloaded, or CRATOR is started again, a finished run is not shown again: **Recent results** and the Results screen have it. A new Start always shows the new run.

**Exit CRATOR** in the sidebar does stop the run. A batch that Google is reading goes on: CRATOR checks on it again when it is opened (see [Google batch: AI at half price](guide:results-google-batch)).

## The finished panel {#process-finished}
<!-- keywords: finished, done, complete, results ready, counts, review flagged sheets, browse results, grade, open folder, open Excel, in all, each part's time, read with workers -->

![The run panel when the run is done: Done with the time in all; OK, Need review and Errors; Reading sheets, JPG copies with Open, Result files with the files written, and Moving the scans with the Processed_files and Error_files buttons, each with its time; the workers line; and the buttons to review, grade and open the files](shot:process-finished)

When the last part is done, the title says **Done** and the clock shows the time "in all". Under it:

- the three counts, **OK**, **Need review** and **Errors** (see [What the counts mean](guide:process-counts));
- every row with the time it took and its note or average speed;
- a small line with how the sheets were read, for example "Read with 5 × 2 workers." (processes × threads per process; batches of fewer than 48 sheets, or fewer than 4 workers, run in one process). When the workers do not divide evenly it says, for example, "Read with 9 workers in 4 processes.": every worker is used, and some processes read with one thread more;
- any warnings (see [Warnings after a run](guide:process-warnings));
- the buttons:

| Button | What it does |
|---|---|
| **Review 8 flagged sheets** | Shown when sheets need review or have errors. Opens Results for this batch with the **Needs attention** filter. |
| **Browse results** | Shown instead when nothing is flagged. Opens Results for this batch. |
| **Grade with an answer key** | Opens Evaluate for this batch. |
| **Open folder** | Opens the results folder in your file manager. |
| **Open Excel** | Opens the Excel file (when Excel was written). |

If the counts cannot be read at that moment (for example another program holds the batch's files open), the panel says "The sheet counts could not be read here; open the results to see them.", with **Browse results**.

With **Move the scans out when the batch is done** on, a move that went well is only the **Moving the scans** row. A **Scans after reading** panel appears under the run panel only when something needs doing: scans that stayed in the scanned sheets folder, a move cut short, a move's record that cannot be read just now, or a scans folder inside **Processed_files**. It lists the scans that stayed with their reasons ("12 scans stayed in the scanned sheets folder: 12 open in another program."), with **Try again** when it can still move them. A move that was cut short (CRATOR stopped, the computer went off, a drive was full) says so, as "Not every scan was moved", with **Try again**; it never holds up a run of that folder. It also says when other files went with their folders ("2 other files went with their folders.") or a file got a number ("1 file got a number (“name (2)”): the name was taken there."), with **List**, which opens the list of those files.

The Results screen shows the whole line for the batch, also after a move that went well.

### What the counts mean {#process-counts}
<!-- keywords: OK, need review, errors, counts meaning, flagged, status -->

| Count | Meaning |
|---|---|
| **OK** | Every field was read clearly. |
| **Need review** | At least one problem: multiple marks, an unclear mark, a light mark read because of the template's Light marks setting, an incomplete ID, a value in the wrong format, a code not read, a required field left blank, a duplicate roll number, unclear handwriting, or a handwritten date that is not a real date. |
| **Errors** | CRATOR could not read the sheet properly: the corner markers were not found, the alignment is unsure, the sheet is printed on another form than the template, or the image could not be read. You can still check and type its values on the Results screen. |

The counts include handwriting: a sheet whose handwriting is unclear counts under **Need review**. The same numbers appear in the Results list and the CSV `Status` column, and the Results badge in the sidebar shows **Need review** plus **Errors**.

### Sheets scanned upside down {#process-upside-down}
<!-- keywords: upside down, turned, rotated, 180 degrees, wrong way up, read upright, orientation, jpg copy upright -->

A sheet scanned upside down (turned half a turn) is read as if it had been scanned upright: its bubbles, codes, handwriting and printed details. After the corner markers are found, CRATOR compares the sheet with the template's picture of its sheet, the right way up and turned. Only when the turned way clearly matches does it read the scan turned, and only when that reading clearly matches the right way up does it keep it. A sheet that is upright is never turned. A sheet that does not clearly match either way is read as it was scanned, as before; if it turns out to be printed on another form, it is an error (see [A sheet printed on another form](guide:troubleshooting-other-form)).

When some sheets were turned, the **Reading sheets** row says so when it is done, for example "3 upside down, read upright", and the **JPG copies** row counts the copies turned upright ("3 turned upright"). In Results such a sheet is shown upright and says *Scanned upside down: read and shown upright*. Its JPG copy, made with the run, is saved upright too (see [JPG copies](guide:process-copies)). The scan file itself is never changed; the move to Processed_files moves it as it is.

The test needs the template's picture of its sheet (every template made in the drawer or the designer has one). Sheets turned a quarter turn are not turned: they are refused as before (the frame has the wrong shape).

### Warnings after a run {#process-warnings}
<!-- keywords: warning, handwriting could not be read, Access database was not created, handwriting did not finish, file is open in another program, previous results, excel open -->

Yellow notes in the finished panel point out partial problems. The results are still complete otherwise.

| Warning | What to do |
|---|---|
| "Handwriting could not be read on 3 sheet(s); those cells are blank. The Results screen offers Retry handwriting for sheets that can be read again." | Use **Retry handwriting (n)** on the Results screen, or type the values while reviewing. With AI, check the internet connection first. |
| "The handwriting box “Contact details” was left blank: it holds several values, which only AI can read." | The run used **Without AI**, and this box holds several values. Process with **With AI check**, use **Read the boxes set to AI with AI** on the Results screen, or type the values while reviewing. See [Boxes that hold several values](guide:process-handwriting-several). |
| "AI is not set up on this computer, so “Class” was read offline and “Contact details” was left blank (it holds several values, which only AI can read)." | **With AI check** was your choice, but this computer has no AI key, so the handwriting was read as **Without AI** reads it. Set up AI (see [Set up AI (optional)](guide:settings-gemini)), then use **Read the boxes set to AI with AI** on the Results screen. |
| "Handwriting reading stopped after 260 sheet(s); what was read is kept. Continue reading handwriting on the Results screen reads the rest." | You clicked **Stop handwriting only**, or the handwriting process ended early. The values read so far are in the results. Use **Continue reading handwriting (n left)** on the Results screen to read the other sheets. |
| "Handwriting reading did not finish; its columns were left blank." | Handwriting stopped before any sheet was read. Use **Read handwriting** on the Results screen. |
| "Handwriting reading stopped early; completed handwriting was kept and the rest left blank." | The stop (or an error of the handwriting process) came just as the reading finished. The handwriting that was read is in the results; if the Results screen offers **Retry handwriting (n)** or **Continue reading handwriting (n left)**, use it for the rest. |
| "Access database was not created: ..." | Install Microsoft Access or the Microsoft Access Database Engine, then click **Save result files** on the Results screen (with **Access (.mdb)** still ticked). Or untick **Access (.mdb)** if you do not need it. When the reason is "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again.", close the `.mdb` file in Access (or make it writable) and click **Save result files**. |
| "The result files were not written (writing the result files): ... The sheets are read and saved: open the batch in Results and click Save result files to write them." | Every sheet was read and the batch is in **Results**; only its result files could not be written (the reason follows the step: for example a full disk, or the run was stopped while the files were written). Fix the reason, then click **Save result files** on the Results screen. |
| "The scans were not moved: they are still in the scanned sheets folder. Once the result files are written, Move now on the Results screen moves them." | Shown with the line above when **Move the scans out when the batch is done** was on: scans move only after a batch is done. Click **Save result files**, then **Move now** on the Results screen. |
| "The result files of the batch this run replaced were not removed: the result files were being written at that moment. Delete those with the old number of sheets in the output folder's CSV, Excel and Access folders." | You chose **Replace it** for the same bundles with another number of sheets, and the batch's files were being written by **Save result files** (in another window) when the run ended. The new files are written; delete the old ones (for example `E2_E4_1900.csv` beside `E2_E4_1928.csv`). |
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
3. Check the batch name under the ticks (the bundles you scanned), **Compress scans to JPG** if you want JPG copies (and **Save JPG copies in**: empty = Compressed Files in the output folder), and **Output folder** (empty = the default folder).
4. **Test on samples** → **Run test**. Calibrate if needed.
5. **Looks right - process all**.
6. When it finishes, **Review N flagged sheets**.

### Process the same scans again after fixing the template {#process-task-reprocess}
<!-- keywords: reprocess, run again, process again, fix template, new zone -->

> [!EXAMPLE]
> You added a QR code zone to "Final Exam 2026" after processing. To read it, process the batch again: keep the same folders and click **Start processing**.

CRATOR asks first, because the output folder already has this batch: **Replace it** to replace it, or **Keep both** to save the new reading as `E2_E4_M3_M5 (2)` and compare. If you already corrected or verified sheets in that batch, the message says so (the corrections belong to the earlier results).

### Process a large batch overnight {#process-task-overnight}
<!-- keywords: large batch, overnight, thousands, many sheets -->

1. Test on 12 sample sheets first (**Sheets** 12).
2. In **Settings**, choose **Processing performance** **Maximum**, if nobody uses the computer.
3. Choose **Handwriting** **Don’t read** if you do not need it now; read it later from Results.
4. Start. You can close the browser; the run continues. Do not click **Exit CRATOR**, and keep the computer from sleeping.

## Troubleshooting {#process-troubleshooting}
<!-- keywords: error, problem, not working, cannot start, failed, message, fix -->

Messages that can appear above the start bar or in the run panel:

| Message | Why | Fix |
|---|---|---|
| "No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in the input folder." | The folder (and its sub-folders) has no scans of those types. | Choose the right folder; convert PDFs or other formats to images first. |
| "Sheet output folder cannot be the input folder or inside the input folder. Pick a separate output folder." | **Output folder** points into the scans folder. | Clear it (use the default) or choose a folder elsewhere. |
| "The output folder path is too long for Windows with this batch's name, “E2_E4_M3_M5” (190 characters with “Batches”, at most 180). Process fewer bundles at a time, or choose an output folder with a shorter path." | The batch's record goes to `Batches\<batch name>` in the output folder, and Windows limits path length. | Choose an output folder closer to the drive root, for example `D:\Output`, or process fewer bundles at a time. |
| "“Rescan” in “1. Input” is not a bundle folder ..." or "... sheets lie directly in “1. Input”, outside the bundle folders ..." | The batch could not be named after its bundles. | See [When the scans folder cannot be processed yet](guide:process-batch-problems). |
| "CRATOR is still moving the scans of batch E2 out of this folder (40,312 of 100,000). Start again when that is done." | The last batch's scans are still being moved to **Processed_files** / **Error_files**; a run now would read them again. | Wait a moment (the Ready panel shows it), then start. |
| "CRATOR cannot read its list of scans being moved just now (another program has it open). Start again in a moment." | Another program (a backup or a virus scanner) holds CRATOR's list of moves open, so CRATOR cannot tell whether this folder's scans are being moved. | Start again in a moment. If it keeps coming back, let that program leave CRATOR's data folder alone. |
| "These scans are being read in another CRATOR window. Start again when that is done." (or "JPG copies of these scans are being made in another CRATOR window ...") | Another browser tab or window reads the same scans folder. | Wait for it, or stop it there. One window at a time reads a scans folder. |
| "The Processed_files folder must be directly in the scanned sheets folder, or outside it." (and other reasons under **Choose other folders**) | The folder chosen for the moved scans cannot be used. | Choose another folder, or clear it to use the one inside the scans folder. See [Scans after reading](guide:process-scans-after). |
| "12 scans of batch E2 could not be moved and are still in this folder: a run now reads them again. Use Try again on the Results screen first." | Some scans of the last batch were open in another program (or read-only) when it was moved. | Close them and use **Try again** on the Results screen (or the finished panel), then start. |
| "The scans folder now holds the bundles E2_E5, not E2_E4. Check it and start again." | The scans folder changed after CRATOR asked about the batch. | Check the folder, then click **Start processing** again. |
| "“.crator.prev” is CRATOR's own record of a batch (or its backup), not an output folder. Choose the folder above it, “Output”." (or "“CSV” is a folder CRATOR makes inside the output folder ...") | The folder chosen in **Browse** is one of CRATOR's own folders, often because it was highlighted in the folder window. | **Browse** again and choose the folder the message names; click an empty spot in the list before **Select Folder**. |
| "JPG compression is already running." | JPG copies are still being made. | Wait for them, or stop them with **Stop JPG copies** on their row. |
| "The scans folder is inside “Compressed Files”, where the JPGs are saved: choose the folder with the original scans." | The scans folder is a folder of copies. | Choose the folder with the original scans. |
| "Choose a full output folder path (for example D:\Results\Exam)." | The results folder is not a full path. | Choose it with **Browse**. |
| "Given input directory does not exist: '...'" | The scans folder was moved, renamed or is on a drive that is not connected. | Reconnect the drive or choose the folder again. |
| "This template reads handwriting offline, but the offline reader is not installed (onnxruntime). Turn handwriting off or reinstall CRATOR." | Parts of CRATOR are missing. | Choose **Don’t read** for **Handwriting** for now, and reinstall CRATOR. |
| "This template has no fields or zones yet. Add them in the Templates screen first." | The template is empty. | Open it on the Templates screen and add bubble blocks or zones. |
| "Template '...' was not found. Choose a template first." | The template was deleted. | Click **Change** and choose another. |
| "Sheet processing is already running for this session." | A run is still going. | Wait, or click **Stop**. |
| "This batch is being processed in another CRATOR window or on another computer. Start again when that run has ended, or choose another output folder." | The same batch (the same output folder) is being processed elsewhere at this moment. | Wait for that run to end, or choose another output folder. |
| "CRATOR is shutting down and cannot start new work." | **Exit CRATOR** was clicked. | Start CRATOR again. |
| "Folder picker failed" | The system folder window could not open. | Try again; restart CRATOR if it keeps failing. |
| "The folder window is already open" | A folder window is open, from this or another CRATOR tab. | Choose a folder in it, or close it, then try again. |

Other situations:

- **Many sheets flagged "Unclear mark" on the same fields.** The boxes sit slightly off: [calibrate](guide:process-calibrate) on sample sheets, then process again.
- **Many Errors ("Alignment markers not found").** Check that all four corner markers are on the scans and not cut off, that the right template is chosen, and that the sheets were printed at 100 %. See [Tips for good scans](guide:getting-started-scan-tips).
- **Wrong template chosen.** Process the batch again with the right template: **Replace it** when CRATOR asks.
- **The computer is slow during a run.** In **Settings > Processing defaults**, choose **Balanced**, or **Custom** with a lower number, for the next run (see [Processing performance](guide:settings-workers)).
- **Start processing stays grey.** A scans folder is missing, it cannot be processed yet (see [When the scans folder cannot be processed yet](guide:process-batch-problems)), the template has a problem, or a run is still going.
- **The run seems stuck.** Look at the rows of the run panel: when the sheets are read, the **Handwriting**, **JPG copies**, **AI check (Google)** or **Result files** row is still going, with its own count and time left, and a part that waits says what for. The clock runs until the last part is done. The batch is in **Results** from the moment its sheets are read, before its files are written.
- **Handwriting columns are blank.** **Handwriting** was **Don’t read**, the box holds several values without a box for each (only AI can read it; see [Boxes that hold several values](guide:process-handwriting-several)), or the reading failed on those sheets (see the finished panel's warnings).
