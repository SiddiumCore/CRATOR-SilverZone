---
id: templates
title: Templates
icon: SquaresFour
summary: The template library - choosing the template for processing, previewing, creating, importing, exporting, testing on sample sheets and calibrating.
keywords: [template, templates, library, gallery, layout, sheet layout, answer sheet, form, built-in, my templates, import, export, zip, duplicate, copy, delete, calibrate, calibration, test, sample sheets, in use, light marks]
---

A template tells CRATOR where everything is on your answer sheet: every bubble block, barcode, QR code, box row and handwriting area. CRATOR reads every scan with the template you choose, so the template is the first thing to get right. This chapter covers the **Templates** screen: the library of templates, choosing one for processing, creating, importing and exporting templates, and testing and calibrating a template on a few real sheets.

![The Templates screen with built-in templates and the one in use](shot:templates-gallery)

## What a template is {#templates-what}
<!-- keywords: template meaning, what is a template, layout, map, coordinates, explained -->

Think of a template as a transparent overlay laid on top of every scan. It marks the places CRATOR must read and says what each place means. A template contains:

| Part | In plain words | Example |
|---|---|---|
| Fields (bubble blocks) | Rectangular grids of bubbles and what each bubble means | 50 questions with options A B C D; a 6-digit roll number grid |
| Zones | Rectangles read by something other than bubble reading | A barcode, a QR code, a row of boxes with a handwritten mobile number, a name written by hand, a photo area |
| Alignment | How each scan is straightened and lined up before reading | Four printed corner markers |
| Reading settings | How faint a mark may be, what happens to a lighter second mark, and how cautious CRATOR is about unclear marks | Light marks Standard, Second mark Decide and Unclear-mark sensitivity 8 (the defaults) |
| Reference image | A picture of the sheet, aligned, shown in the editor and in previews | The scan you drew the template on |

Templates made in the sheet designer also contain the printable design of the sheet, so you can print more copies.

### Fields (bubble blocks) {#templates-fields}
<!-- keywords: field, bubble block, grid, questions block, roll number grid, role -->

A field is one rectangular grid of bubbles. CRATOR knows its position, the bubble size, the number of rows and columns, the spacing between bubbles, and the value of each bubble (A B C D, 0 to 9, T F ...). Each field also has a role that says how it is used:

- **Question**: graded in [Evaluate](app:evaluate). Example: questions 1 to 50.
- **Student ID**: identifies the student. Example: the roll number. CRATOR also flags two sheets with the same ID.
- **Answer-key set**: tells Evaluate which answer key to use. Example: paper type AA, BB, CC or DD (see [Sets](guide:evaluate-sets)).
- **Information**: just saved in the results. Example: gender, stream, class.

You set all of this in the template drawer, see [The field panel](guide:drawer-field-panel), or in the [sheet designer](guide:designer-overview).

### Zones {#templates-zones}
<!-- keywords: zone, barcode zone, qr zone, icr, handwriting, image crop -->

A zone is a rectangle on the sheet that is read in another way:

- **Barcode** and **QR code**: the code is decoded on every sheet.
- **ICR boxes**: a row of boxes with one handwritten character each (a mobile number, a date). Read offline on this computer.
- **Handwriting**: free handwriting such as a name or e-mail, each box set to be read offline on this computer or with AI (once AI is set up). **Handwriting** on the Process screen decides whether AI is used in a run (see [Handwriting: With AI check, Without AI or Don’t read](guide:process-handwriting)).
- **Image crop**: the area is saved as a picture for every sheet (a photo or a signature).

Zones are explained in detail in [Zones](guide:drawer-zones).

### Corner markers and the frame {#templates-markers}
<!-- keywords: marker, corner marker, alignment marks, frame, crop, straighten -->

Most answer sheets have a printed mark near each corner: a square, a solid circle or a target. CRATOR finds these four corner markers on every scan, straightens the scan and scales it so the area between the markers (the frame) always has the same size. That is why one template works for thousands of scans, even when the scanner fed a sheet slightly crooked. Templates for sheets without markers can use the page edges instead, see [Step 2: choose how sheets are aligned](guide:drawer-alignment).

Bubble blocks always lie inside the frame. Zones may also lie outside it, for example a mobile number box printed below the bottom markers.

### Output columns {#templates-columns}
<!-- keywords: columns, csv columns, excel columns, output, Q1, column names -->

Every answer the template reads becomes a column in the results (the CSV and Excel files and the Results screen):

- Each question gives one column named after its label: `Q1`, `Q2` ... `Q50`.
- A field whose answers are combined gives one column, for example `Roll No` with the value `204517`.
- Each zone gives one column named after the zone, for example `barcode_1` or `Student_Name`. A handwriting zone that holds several values gives one column per value (such a box is read with AI, or offline too when each value has its own box).

The template drawer shows the count in its top bar, for example "50 questions · 53 columns".

## The Templates screen {#templates-screen}
<!-- keywords: templates page, templates screen, gallery, tour, overview -->

Open it with **Templates** in the sidebar. From top to bottom:

| Control | What it does |
|---|---|
| **Import** | Adds a template from a `.zip` or `template.json` file. See [Import](guide:templates-import). |
| **New template** | Opens a menu: **Draw on a scanned template** or **Design a new template**. See [Creating a new template](guide:templates-new). |
| **All** / **My templates** / **Built-in** | Shows all templates, only the ones you made or imported, or only the ones that come with CRATOR. |
| **Search templates** | Filters the cards by name and description as you type. |
| Folder button (**Open my templates folder**) | Opens the folder on this computer where your templates are stored. |
| Template cards | One card per template. Click a card to use it for processing. The **⋯** button opens the template actions menu. |

Built-in templates are listed first, then your own, each group sorted by name. The small **?** next to the title **Templates** opens this chapter of the guide.

## Built-in templates and your templates {#templates-builtin}
<!-- keywords: built-in, read-only, starter, preset, my templates, own templates, copy -->

CRATOR comes with ready-made built-in templates. They currently are: **JEE pattern**, **Quick test - 50 questions**, **Standard exam - 100 questions** and **Survey - 20 statements** (designer starters you can print and use), and **Olympiad, 50 questions** (drawn from a scan of an existing sheet).

Built-in templates are read-only, so an update of CRATOR can never break a sheet you rely on, and you can never break a built-in by accident. To change one, use **Copy and edit** in its menu: CRATOR makes your own copy and opens it. Calibrating a built-in also saves your own copy, named for example "Quick test - 50 questions (calibrated)".

Your templates are the ones you drew, designed, imported, duplicated or calibrated. Only these can be edited in place and deleted.

## Template cards {#templates-cards}
<!-- keywords: card, thumbnail, badges, facts, problem, warning -->

Each card shows a picture of the sheet, the template name, a line of facts and badges.

- **Facts line**: what the template reads, for example "50 questions · 3 barcodes · 1 handwriting box" (in this order: questions, barcodes, QR codes, ICR boxes counted by character box, handwriting boxes). When there is nothing of that kind to list, it shows the number of fields instead, for example "4 fields". The Process screen shows the same facts as small chips.
- **Badges**:

| Badge | Meaning |
|---|---|
| **Built-in** | Comes with CRATOR; read-only. |
| **Designed** | Made in the sheet designer (you can print it). |
| **Drawn** | Drawn on a scan in the template drawer. |
| **Imported** | Converted from an older template file without CRATOR settings. |
| Barcode icon | Has barcode zones. |
| QR icon | Has QR code zones. |
| Signature icon | Has handwriting or ICR zones. |
| Pen icon | Has a printable design. |

- **Warning line**: a card with a red warning has a problem that stops it from being used, for example two fields that write the same column. The warning says what is wrong. **Use for processing** and **Test on sample sheets** are not available for it; open it with **Edit** to fix it, or delete it. See [A card says the template cannot be used](guide:templates-trouble-problem).

### Choosing the template for processing {#templates-use}
<!-- keywords: use template, select template, in use, use for processing, choose template, process with -->

Click a card (or focus it with [[Tab]] and press [[Enter]] or [[Space]]). CRATOR:

1. marks it **In use** (the badge on the picture),
2. shows "Template selected for processing",
3. opens the [Process](app:process) screen with this template chosen.

While you hover over a card, the picture shows what a click does: "Use for processing". The **⋯** menu item **Use for processing** and the **Use this template** button in the large preview do the same. Only one template is in use at a time; CRATOR remembers it the next time you open the program. You can also change the template on the Process screen itself, see [Template](guide:process-template).

> [!NOTE]
> A click that only closes an open menu does not choose the card. Clicks on the **⋯** button and the zoom button never choose the card either.

### Previewing a template larger {#templates-preview}
<!-- keywords: preview, zoom, lightbox, enlarge, full size, magnify, look closer -->

Click the magnifier button at the top right of a card's picture (**Preview larger**), or choose **Preview larger** in the **⋯** menu. The sheet opens full size over the screen, with its facts and badges at the top.

![The large preview of a template with the zoom controls at the bottom](shot:templates-preview)

| Control | What it does |
|---|---|
| Mouse wheel | Zooms in or out at the pointer. |
| Drag | Moves the picture when zoomed in. |
| Double-click | Switches between fitting the window and 100%. |
| **Zoom out** ([[Ctrl+-]]), **Zoom in** ([[Ctrl+=]]) | Zoom in steps. |
| Percentage (**Actual size**) | Shows the picture at 100%. |
| **Fit to window** ([[Ctrl+0]]) | Shows the whole sheet again. |
| **Previous** ([[←]]) / **Next** ([[→]]), "2 of 5" | Steps through the templates shown on the screen (after search and filter). |
| **Use this template** | Chooses this template for processing (same as clicking its card). Not available when the template has a problem. |
| **Close** ([[Esc]]) | Closes the preview. Clicking the dark area around the preview also closes it. |

The preview shows the template's reference image when it has one (the aligned sheet), otherwise its thumbnail.

## Searching and filtering {#templates-search}
<!-- keywords: search, find template, filter, scope, my templates, built-in only -->

- Type in **Search templates** to keep only the cards whose name or description contains the text. Example: `olympiad` or `50`. Tip: write a useful description in the drawer's template settings so search finds it.
- Use **All**, **My templates** or **Built-in** to narrow the list.
- When nothing matches you see "No templates match - Try another search or scope." When there are no templates at all you see "No templates yet" with buttons to draw or design one.

## Creating a new template {#templates-new}
<!-- keywords: new template, create template, make template, draw on a scanned template, design a new template, which one -->

Click **New template** and choose:

| Choice | Use it when | What happens |
|---|---|---|
| **Draw on a scanned template** | You already have printed answer sheets (from a printer, a publisher or an older system) and want CRATOR to read them. | You upload a scan or PDF of the sheet and draw boxes over it. See [Template drawer](guide:drawer-overview). |
| **Design a new template** | You want to create a new sheet, print it and then read it. | The sheet designer opens, where you lay out a printable sheet in millimetres. CRATOR creates the reading template from the design. See [Sheet designer](guide:designer-overview). |

> [!EXAMPLE]
> Your school buys answer sheets from a printer and you want to read them: choose **Draw on a scanned template**. You are planning a new 30-question class test and want to print your own sheets: choose **Design a new template**.

## The template actions menu {#templates-menu}
<!-- keywords: menu, three dots, more actions, ⋯, card menu, options -->

Click **⋯** on a card. The items are:

| Item | What it does | When it is available |
|---|---|---|
| **Use for processing** | Chooses the template and opens the Process screen. | Not for templates with a problem. |
| **Preview larger** | Opens the large preview. | Always. |
| **Test on sample sheets** | Reads a few real sheets with this template. See [Testing a template on sample sheets](guide:templates-test). | Not for templates with a problem. |
| **Edit** (your templates) or **Copy and edit** (built-in) | Opens the template in the drawer or in the designer. | Always. |
| **Print sheets** | Prints blank or personalised sheets. | Only for designed templates (with a printable design). |
| **Duplicate** | Makes a copy in My templates. | Always. |
| **Export file** | Downloads the template as one `.zip` file. | Always. |
| **Delete** | Removes the template from this computer. | Only your templates. |

![The actions menu of one of your templates](shot:templates-card-menu)

### Editing a template {#templates-edit}
<!-- keywords: edit template, change template, open template, modify -->

**Edit** opens a drawn or imported template in the [template drawer](guide:drawer-edit-existing) and a designed template in the [sheet designer](guide:designer-edit-later).

For a built-in template the item is **Copy and edit**. CRATOR asks "Built-in templates are read-only - CRATOR will make an editable copy for you." Click **Make a copy and edit**: the copy (named like a [duplicate](guide:templates-duplicate), for example "Quick test - 50 questions (copy)") is created and opened. The copy stays in My templates even if you close the editor without changes.

> [!NOTE]
> Results you already produced keep the template exactly as it was when the batch ran. Editing a template only affects batches you process afterwards.

### Duplicating {#templates-duplicate}
<!-- keywords: duplicate, copy template, clone, variant -->

**Duplicate** makes a copy in My templates, with all its images, and shows "Copy created" with the copy's name. The first copy of "Class test" is named "Class test (copy)", the next ones "Class test (copy 2)", "Class test (copy 3)" and so on, so no two templates share a name. A copy of a copy continues from the original name (duplicating "Class test (copy)" gives "Class test (copy 2)"). Use it to make a variant, for example the same sheet with 40 instead of 50 questions, without touching the original.

### Deleting {#templates-delete}
<!-- keywords: delete template, remove template, trash -->

**Delete** asks, for example, "Delete “Class test”?" with "The template and its images are removed from this computer. Results already produced with it are not affected." Click **Delete template** to confirm. There is no undo, so use **Export file** first if you might need the template again. Built-in templates cannot be deleted.

### Printing sheets {#templates-print}
<!-- keywords: print sheets, print, blank sheets, personalised sheets -->

**Print sheets** opens the print screen for a designed template, where you print blank sheets or one sheet per student from a list (see [Print sheets](guide:printing-overview)). It is greyed out for drawn and imported templates, because those have no printable design (print them from the original file instead).

## Importing and exporting templates {#templates-import-export}
<!-- keywords: share template, move template, another computer, backup template, transfer -->

Use export and import to move a template to another computer, send it to a colleague or keep a backup.

### Export file {#templates-export}
<!-- keywords: export, download template, save template file, backup, zip -->

**Export file** in the **⋯** menu downloads one file named after the template's id (its name in lower case with hyphens) and ending in `.crator-template.zip`, for example `class-test-50.crator-template.zip`. Your browser saves it like any download (usually in the Downloads folder). Built-in templates can be exported too.

### Import {#templates-import}
<!-- keywords: import, load template, open template file, add template, zip, template.json, omrchecker, replace template, keep both, already exists, update template on another computer, template-backups -->

Click **Import** at the top of the screen and pick a file:

- a CRATOR template `.zip` (made with **Export file**), or
- a single `template.json` file. A `template.json` from an older OMR program without CRATOR settings is converted automatically and gets the **Imported** badge.

A `template.json` alone carries no picture of the sheet, so the drawer says "This template has no reference image". **Export file** makes a `.zip` with the picture; or open the template's **Edit** and add a scan of the sheet with **Add sheet** (see [The sheet under the template](guide:drawer-sheet)).

CRATOR checks the template with the reading engine before adding it. On success you see "Template imported" and the new card in My templates.

If one of your templates already has the same name, CRATOR asks: **A template named “Name” already exists**.

- **Replace (a backup is kept)**: the imported template takes the place of yours. It keeps its place, so the Process screen and the batches made with it keep using it, and "Template replaced" says so. The version that was here is kept in the `template-backups` folder beside your templates folder (named, for example, `final-template before import (14 Nov 2026 10.15.02)`). Use this to bring a template changed on one computer (its boxes, its column order) to the others.
If a file of your template is open in another program at that moment (a picture being shown, an antivirus scan), Replace changes nothing and says so: *“Name” could not be replaced: one of its files is open in another program. Close it and try again; nothing was changed.* If CRATOR is closed in the middle of a Replace, it puts things right the next time it starts: the template is the old one, or the new one, never neither.
- **Keep both**: the imported template is added with " (2)", " (3)" and so on after its name (for example "Class test (2)"), so nothing is overwritten.
- **Cancel**: nothing is imported.

Built-in templates are never replaced: a file with a built-in template's name is added as a new template.

Limits: the file must be under 60 MB. Inside a `.zip`, only `template.json` and image, PDF and JSON files are taken; anything else is skipped.

| Message after **Import failed** | Meaning |
|---|---|
| Import a CRATOR template .zip or a template.json file | The file is neither a `.zip` nor a `.json`. |
| The archive has no template.json | The `.zip` does not contain a template. |
| template.json is not valid JSON (...) | The file is damaged or was edited by hand with a mistake. The message gives the line. |
| template.json must contain a JSON object, not a list or a value. | The file is valid JSON but not a template. |
| This does not look like an OMR template (...) | The JSON file is not a template. |
| Template could not be loaded: ... | The reading engine cannot use the template (for example its marker image is missing). |
| Template file is too large | The file is over 60 MB. |

### The template file format {#templates-file-format}
<!-- keywords: file format, template.json, crator block, omr_marker.jpg, reference.jpg, what is inside the zip -->

An exported `.zip` contains the files of the template folder:

| File | Contents |
|---|---|
| `template.json` | The template itself: the page size, the alignment steps, the bubble blocks in the reading engine's format, and a `crator` section with the name, description, fields, zones and reading settings (and the printable design for designed templates). |
| `omr_marker.jpg` | The picture of the corner marker the engine looks for (templates aligned by markers). |
| `reference.jpg` | The aligned picture of the sheet (the frame between the markers). |
| `reference_full.jpg` | For drawn templates: the scan including the area around the frame, so zones outside the markers can be shown. |
| `thumbnail.jpg` | The small picture shown on the card. |
| Other images | Logos and pictures used by a designed sheet. |

You do not need to edit these files by hand; everything can be changed in the drawer or designer.

## Testing a template on sample sheets {#templates-test}
<!-- keywords: test, test template, try template, sample, check template, before processing, preview results -->

Before you process hundreds or thousands of sheets, read a few of them with the template and look at the result. The test uses exactly the same engine as a full run.

Open it with **⋯** then **Test on sample sheets**. The same test is available on the [Process screen](guide:process-test) and, while editing, with **Test** in the drawer.

![Testing a template on five sample sheets](shot:templates-test)

### Running a test {#templates-test-run}
<!-- keywords: sample folder, sheets count, run test, spread -->

1. **Sample folder**: click **Browse** and choose a folder with filled sheets (subfolders are included). This is remembered as the input folder on the Process screen too.
2. **Sheets**: how many sheets to read, 1 to 12 (default 5).
3. Click **Run test**.

CRATOR picks sheets spread through the folder (start, middle and end of the batch), not just the first few, so a problem with one scanner session shows up.

### Reading the test results {#templates-test-results}
<!-- keywords: test result, ok, needs review, error, values, overlay -->

- At the top: how many sheets are **OK**, **need review** or had an **error**, and "About N ms per sheet on one thread (full runs use every core)".
- On the left: the sample sheets, each with its status.
- In the middle: the sheet with the template drawn over it. Check that the boxes sit on the bubbles and that marked bubbles are highlighted.
- On the right: every column and the value read. Rows with a problem show the reason (for example "Multiple marks" or "Unclear mark"). Click a row to zoom to that field on the sheet.

What a test reads: bubbles, barcodes, QR codes, ICR boxes, image crops, and the handwriting zones as the Process screen's **Handwriting** choice reads them: with **With AI check**, the zones set to AI with AI (with an AI key on this computer; one request per sample sheet) and the others on this computer; with **Without AI**, every zone on this computer (a zone that holds several values stays empty); with **Don’t read**, none. A line under the badges says which (see [Read the test result](guide:process-test-result)).

> [!TIP]
> If one sheet shows "Alignment markers not found", look at the scan: a folded corner or a mark covered by a staple is the usual cause. If every sheet shows it, the template's alignment does not suit these scans; see [Troubleshooting](guide:templates-troubleshooting).

## Calibrating a template {#templates-calibrate}
<!-- keywords: calibrate, calibration, offset, shift, boxes off the bubbles, unclear marks everywhere, different scanner, printer shift -->

Different printers and scanners can shift the printed bubbles by a few pixels relative to the corner markers. The typical sign: the boxes in the test sit slightly off the bubbles on every sheet, and many marks are flagged as unclear although the template is right. Calibration moves every field and zone at once to fix this.

The **Calibrate** bar appears in the test results when you test a saved template (from the Templates screen or the Process screen). It is not shown when you test from inside the drawer; save the template first.

![The Calibrate bar after moving the boxes 2 px to the right](shot:templates-calibrate)

Every change re-tests the same sample sheets after a moment, so you see the effect straight away.

### Auto-calibrate {#templates-auto-calibrate}
<!-- keywords: auto-calibrate, automatic calibration, find offset -->

Click **Auto-calibrate**. CRATOR looks at where the filled marks really are on the sample sheets and finds the shift that centres the boxes on them. Use sheets that have marks filled in; blank sheets give it nothing to measure. It then shows one of:

- "The boxes already sit on the marks. No change needed." (a shift under 2 px or almost no gain is ignored; marks are never perfectly centred), or
- "Moved the boxes 4 px right, 2 px down (marks read 12% more clearly)." When the search reached its limit, it adds that you should check the result and run it again if needed.

### Moving the boxes by hand {#templates-nudge}
<!-- keywords: nudge, move left, move right, move up, move down, arrows, offset by hand -->

The four arrow buttons (**Move left**, **Move up**, **Move down**, **Move right**) move every box by 2 px. The text beside them shows the total, for example "4 px right, 2 px up", or "not moved". The limit is 40 px in each direction. Pixels here are template pixels (a frame is usually 1240 px wide).

### Unclear-mark sensitivity {#templates-flag-sensitivity}
<!-- keywords: unclear-mark sensitivity, unclear mark sensitivity, flag sensitivity, low confidence, too many flags, faint marks -->

**Unclear-mark sensitivity** (0 to 40, default 8): "Asks you to check a mark that is almost on the line between filled and empty. It never changes an answer. Higher means more to check." Higher numbers show more sheets as **Unclear mark**; lower numbers show fewer. It does not change which answers count. It is the same setting as **Unclear-mark sensitivity** in the drawer's template settings.

> [!EXAMPLE]
> Students used light pencils and almost every sheet needs review although the answers look clear: try 6 and run the test again. If wrong answers slip through without a flag, go back to 8 or higher.

The Calibrate bar has **How marks are read**. Click it to open or close **Light marks** and **Second mark**. It starts closed, showing both choices in one line. Process, this test window and the drawer share its remembered open or closed state. A change to either setting tests the same sheets again. **Save calibration** keeps both choices with the template.

### Light marks while testing {#templates-light-marks}
<!-- keywords: light marks, faint marks, thin circle, sensitive, very sensitive, test light marks, marked but blank, re-test -->

Open **How marks are read** in the Calibrate bar to see **Light marks** (**Standard**, **Sensitive**, **Very sensitive**): "How faint a mark can be and still count. It only fills in blank answers." The example pictures say **Counted** or **Left out**, and the line below says, for example, **Counts 7 of these 13 example marks.** Choose a level and the same sample sheets are read again. Extra answers found at a higher level are shown to you to check. **Save calibration** keeps the level with the template. See [Light marks](guide:drawer-light-marks).

**Second mark** is beside it: "When a question has more than one mark, or a mark that is hard to judge." Each pair says **One counts** or **Both count** with **Decide**, and **Counted** or **Shown to you** with the other choices. The line below says, for example, **Shows you 5 of these 8 examples.** See [Second mark](guide:drawer-second-mark).

> [!EXAMPLE]
> A student drew a thin pen circle inside the bubble for the fourth digit of the roll number, and the test shows the roll number as `004?11` (*Incomplete*). Choose **Sensitive**: the roll number is read as `004311` and flagged as a light mark, so a reviewer confirms it.

### Saving or discarding a calibration {#templates-calibrate-save}
<!-- keywords: save calibration, discard, use defaults calibration, calibrated copy -->

As soon as something changed, two buttons appear:

- **Discard** goes back to the calibration saved in the template.
- **Save calibration** writes the shift, the Unclear-mark sensitivity, Light marks and Second mark choices into the template. For your own template you see "Calibration saved". For a built-in template CRATOR saves your own copy instead, with " (calibrated)" added to the name, and says so, for example: Saved as "Quick test - 50 questions (calibrated)". When you calibrate from the Process screen, the copy is chosen for processing; on the Templates screen, click the copy's card to use it.

**Use defaults** in the Calibrate bar sets the shift to zero, Unclear-mark sensitivity to 8, Light marks to **Standard** and Second mark to **Decide** (with an Undo in the message). On the Process screen, **Looks right - process all** is disabled while a calibration is not saved yet ("Save the calibration first").

## Where templates are stored {#templates-storage}
<!-- keywords: folder, location, appdata, where saved, backup, templates folder, user data -->

Your templates are stored on this computer, one folder per template, in your user data folder:

- Windows: `%APPDATA%\CRATOR\templates\`
- macOS: `~/Library/Application Support/CRATOR/UserData/templates/`

The folder button next to the search box (**Open my templates folder**) and **Open folder** in [Settings](guide:settings-templates) open it. Updates of CRATOR never change this folder. Built-in templates live inside the program folder and are replaced by updates.

Each results folder also keeps its own copy of the template that produced it, so deleting or editing a template never changes old results.

> [!WARNING]
> Do not rename, move or edit files in the templates folder while CRATOR is open. To back up or move templates, use **Export file** and **Import**.

## Troubleshooting {#templates-troubleshooting}
<!-- keywords: problem, error, not working, help, fix -->

### A card says the template cannot be used {#templates-trouble-problem}
<!-- keywords: cannot be used, red warning, broken template, problem -->

Clicking it shows a message such as "“Class test” cannot be used" with the reason. Open it with **Edit**: the drawer shows the same problem in red at the top and you can fix it (for example two fields with the same column name). If the file itself is damaged (the editor says "Template could not be opened"), import the last exported copy or delete the template.

### Every sheet in the test shows "Alignment markers not found" {#templates-trouble-markers}
<!-- keywords: alignment markers not found, markers missing, all sheets error -->

- Check that the folder holds the same sheet design as the template.
- Scans must show all four corner markers. A scanner that crops the edges can cut them off.
- For phone photos, the template must be drawn with **Photo with markers** alignment. For scans without markers, use **Page edges** or **Already aligned**. See [Step 2: choose how sheets are aligned](guide:drawer-alignment).

### Many marks are flagged as unclear on every sheet {#templates-trouble-unclear}
<!-- keywords: unclear mark everywhere, too many flags, all sheets need review -->

Run a test and look at the boxes. If they sit a little off the bubbles on every sheet, use [Auto-calibrate](guide:templates-auto-calibrate). If they sit well but marks are light, lower the [Unclear-mark sensitivity](guide:templates-flag-sensitivity) a little.

### Answers marked lightly come out blank {#templates-trouble-light}
<!-- keywords: light marks not read, faint mark blank, thin circle not read, light pen, marked but blank, detection threshold -->

A student marked so lightly (a thin pen circle inside the bubble, a faint tick) that the answer is read as blank. Raise [Light marks](guide:drawer-light-marks) to **Sensitive** and test again: see [Light marks while testing](guide:templates-light-marks). Every answer read that way is flagged *Light mark* for a person to check. **Unclear-mark sensitivity** does not help here: it only decides which marks that are read get flagged.

### I changed the template but old results did not change {#templates-trouble-old-results}
<!-- keywords: old results, re-read, new boxes not read, template changed after run -->

That is by design: results keep the template they were made with. Boxes you add to a template later (for example a new handwriting zone) are not read for an old batch, not even with **Read handwriting** on the Results screen (see [Read handwriting](guide:results-read-handwriting)). Process the batch again with the updated template.

### Import or export does not work {#templates-trouble-import}
<!-- keywords: import failed, export not downloading -->

See the table in [Import](guide:templates-import) for the meaning of each message. If **Export file** seems to do nothing, check your browser's downloads list; the file may have been saved without asking.
