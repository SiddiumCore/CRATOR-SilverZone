---
id: drawer
title: Template drawer
icon: PencilRuler
summary: Turn a scan or PDF of an existing answer sheet into a template - upload, alignment, every tool, field and zone option, auto-detect, testing, saving and a full worked example.
keywords: [drawer, draw template, scanned sheet, scan, pdf, upload, alignment, markers, bubble block, field, zone, auto-detect, snap, tool, layers, properties, lock, smart guides, shortcuts, paper type, roll number, handwriting, icr, barcode, qr]
---

The template drawer turns a scan, photo or PDF of an answer sheet you already use into a template. You draw rough boxes over the bubbles and other areas; CRATOR finds the exact printed bubbles inside each box and builds the reading grid for you. No coordinates to type, no measuring.

This chapter follows the order in which you work: upload, alignment, the workspace, drawing bubble blocks and zones, checking every option, testing and saving. A complete worked example is at the end: [Worked example](guide:drawer-example).

## What the drawer is for {#drawer-overview}
<!-- keywords: drawer purpose, when to draw, existing sheet, printed sheets -->

Use the drawer when the answer sheets already exist on paper: sheets from a printer or publisher, an exam board's sheet, or a sheet from an older system. If you want to create and print a new sheet, use **Design a new template** instead (see [Creating a new template](guide:templates-new) and [Sheet designer](guide:designer-overview)).

To start, open **Templates**, click **New template** and choose **Draw on a scanned template**. To change a template you drew earlier, use **Edit** in its **⋯** menu.

The small **?** button beside the page title (on the upload page and in the drawer's top bar) opens the matching part of this guide in a new browser tab, so your drawing stays open. [[F1]] does the same for this chapter.

## Step 1: upload a scan or PDF {#drawer-upload}
<!-- keywords: upload, choose file, drop, scan, photo, pdf, which sheet, blank or filled -->

The first page is titled **Draw on a scanned template**: "Upload a scan or photo of the answer sheet (blank or filled). CRATOR finds its alignment marks, then you draw boxes over the bubbles, barcodes and handwriting areas." The back arrow (**Back to templates**) returns to the Templates screen.

1. Drop the file on the box ("Drop a sheet here") or click **Choose file**.
2. CRATOR opens the file and immediately tries to align it with **Corner markers** (the default).
3. To try another file, click **Choose another file**.

A blank sheet or a filled one both work. A clean, flat, straight scan gives the best template. A filled sheet has one advantage: you can see right away that the grid lands on the marks.

![The upload page after a sheet was uploaded and aligned](shot:drawer-upload)

### Supported files and limits {#drawer-upload-limits}
<!-- keywords: file types, formats, jpg, png, tiff, bmp, webp, pdf, size limit, megapixels, pages, dpi, sideways, rotated -->

| Item | Limit or rule |
|---|---|
| File types | JPG, PNG, TIFF, BMP, WEBP or PDF (multi-page TIFF and PDF too). |
| Best resolution | Scans at 150 to 300 dpi. |
| File size | Up to 80 MB. |
| Page size | Up to 80 megapixels per page. Scan at a lower resolution (200 to 300 dpi) if a page is larger. |
| Pages | Up to 20 pages are loaded. With more you see "This file has N pages; only pages 1-20 were loaded." |
| PDF | Each page is rendered at 200 dpi (very large pages at a lower dpi). Password-protected PDFs cannot be opened. |

When a file has several pages, buttons **Page 1**, **Page 2** ... appear. Click the page that shows the answer sheet; CRATOR aligns that page.

If a sheet was scanned turned on its side, CRATOR warns "The sheet looks turned on its side. Rotate the scan upright and upload it again." Rotate it in any image program first.

## Step 2: choose how sheets are aligned {#drawer-alignment}
<!-- keywords: alignment, align, alignment mode, corner markers, photo with markers, page edges, already aligned, none -->

The **Alignment** panel ("How CRATOR lines up every scan with the template") decides how every future scan is straightened before reading. The choice is saved in the template and used for every sheet you process with it. Clicking another option re-aligns the sheet at once.

| Option | Use it for | How it works |
|---|---|---|
| **Corner markers** | Flat scans of sheets with printed corner marks (squares, circles or targets), straight or rotated by a degree or two. The best choice whenever the sheet has corner marks. | Finds the four corner marks and maps the area between them to a fixed frame. |
| **Photo with markers** | A phone photo of a sheet on a table. | Finds the paper first, then the corner marks inside it. |
| **Page edges** | Photos of sheets without markers, on a darker plain background. | Uses the paper edge on the dark background. |
| **Already aligned** | Scans that the scanner already crops exactly to the page. | No alignment; every scan is read as it is. |

### Corner markers {#drawer-align-markers}
<!-- keywords: corner markers, marks, targets, squares, circles, marker image -->

CRATOR finds the four marks near the corners, then runs the real reading engine to make sure it finds exactly the same four marks. It keeps a clean picture of the marker style it found, so other scans of the same sheet are recognised reliably, not just this one. The aligned frame is 1240 px wide; its height follows the shape of the marker rectangle.

If CRATOR can only use a copy cut from this one scan, it warns that the template may misread other sheets. Then try **Photo with markers** for a photo, or upload a flatter, straighter scan, and always test the template on a few sheets.

### Photo with markers {#drawer-align-photo}
<!-- keywords: phone photo, camera, mobile photo, photo on table -->

For sheets photographed with a phone. Photograph the whole sheet with all four edges visible on a darker surface. At processing time both steps (find the paper, then the marks) run on every photo.

### Page edges {#drawer-align-page}
<!-- keywords: page edges, no markers, paper edge, crop page -->

For sheets without corner marks, photographed or scanned on a dark background with all four edges visible. If the edges are not found you see "The page edges were not found. Photograph the sheet on a darker, plain background with all four edges visible, or use marker / no alignment."

### Already aligned {#drawer-align-none}
<!-- keywords: already aligned, no alignment, cropped scans, none -->

Use only when every scan is cropped to exactly the same page area by the scanner. Nothing corrects a shifted or crooked scan, so a few pixels of shift can move the grid off the bubbles.

### Checking the aligned frame {#drawer-align-check}
<!-- keywords: aligned frame, preview, start drawing, check this before drawing, warning -->

Two pictures appear side by side: **Uploaded** (your file) and **Aligned frame** with its size, for example "Aligned frame · 1240 × 1356 px". Check that the aligned picture is upright, straight and shows the area between the corner marks.

- A yellow notice "Check this before drawing" means alignment worked but something deserves attention; read it.
- If alignment failed, a notice explains why (for example "Could not find four corner markers (...)") and **Start drawing** stays disabled. Try another option or a better scan.

Click **Start drawing** to open the workspace.

## The workspace at a glance {#drawer-workspace}
<!-- keywords: workspace, layout, tour, screen parts, panels, interface -->

The drawer works like a desktop graphics program.

![The drawer workspace: tool rail, options bar, sheet, status bar, properties and layers](shot:drawer-workspace)

| Area | Where | What it holds |
|---|---|---|
| Top bar | Top | Back arrow, template name, Saved / Unsaved badge, problem or counts, guide link (**?**), **Undo**, **Redo**, **Auto-detect**, **Test**, **Save**. |
| Options bar | Under the top bar | Hints and options for the current tool or selection; smart guides and keyboard shortcuts buttons on the right. |
| Tool rail | Left | Every tool, grouped as Tools, Bubbles and Zones. |
| Canvas | Middle | The sheet with your fields and zones drawn on it. |
| Status bar | Under the canvas | Pointer position, counts or selection hints, zoom. |
| Properties | Right, top | Settings of the selected item, or of the whole template when nothing is selected. |
| Layers | Right, bottom | Every field and zone in reading order, with lock and hide toggles. |

### Top bar {#drawer-topbar}
<!-- keywords: top bar, back, saved, unsaved, badge, counts, red message -->

| Element | Meaning |
|---|---|
| Back arrow (**Back to templates**) | Returns to the Templates screen. Asks first if there are unsaved changes. |
| Name | The template name (change it in the template settings, see [Template settings](guide:drawer-template-settings)). |
| **Unsaved** / **Saved** | Whether the template differs from what was last saved. A new drawing stays **Unsaved** until its first save. Built-in templates show **Built-in · read-only**. |
| Red message | The template has a problem that must be fixed before testing or saving. Hover over it for the full text ("Fix this before saving"). See [What makes a template invalid](guide:drawer-validation). |
| "50 questions · 53 columns" | Shown when the template is valid: how many questions it grades and how many columns it produces (for example "1 question · 1 column" for a single one). |
| **?** (**Guide: Template drawer**) | Opens this chapter in a new browser tab ("Opens in a new tab, so your unsaved work here stays open."). |
| **Undo** [[Ctrl+Z]], **Redo** [[Ctrl+Shift+Z]] | See [Undo and redo](guide:drawer-undo). |
| **Auto-detect** | Finds bubble blocks, barcodes, QR codes and box rows and adds the ones not already drawn. See [Auto-detect](guide:drawer-autodetect). |
| **Change sheet** (**Add sheet** when the template has no picture) | Shows another scan of this sheet under the template. Only for a saved template; greyed out for a built-in one. See [The sheet under the template](guide:drawer-sheet). |
| **Test** | Reads a few real sheets with the current drawing. Available when the template is valid. See [Testing the template on sheets](guide:drawer-test). |
| **Save** [[Ctrl+S]] | Saves the template. Available when the template is valid. |

### Saved somewhere else meanwhile {#drawer-saved-elsewhere}
<!-- keywords: saved elsewhere, another tab, two tabs, template changed, reload, conflict, save mine anyway, column order saved on results, stale, overwritten, change sheet, new sheet, page size -->

The same template can be saved somewhere else while it is open here: in another browser tab, or by **Column order** on the Results screen (with its box ticked). CRATOR never writes this tab's older copy over that:

- **No unsaved changes here**: when you come back to this tab, it shows the template as saved ("Template reloaded"). **Save** writes nothing; it shows the saved template ("Template reloaded … nothing was written") or says "Nothing to save".
- **Unsaved changes here that touch other parts** (for example you moved a box, and the Results screen saved a column order): **Save** keeps both and says what was kept, for example "Kept what was changed somewhere else meanwhile: the column order, titles and columns left out."
- **A box renamed here while a column order was saved there** (or the other way round): the new name is carried into that order, its title and its place, as a rename here always is. A box **added or removed** while a column order was saved there counts as changing the same part (below), because the order would not name the new box or would name one that is gone.
- **The sheet changed there and the boxes here** (or the other way round): a new sheet (**Change sheet**), page size or alignment on one side and any box or bubble block moved, added, resized or removed on the other count as changing the same part, because the boxes were placed on the old sheet; look at them on the new one. The same holds for a designed template's design against its boxes or its sheet.
- **Both changed the same part** (for example both changed the column order): nothing is saved, and **This template was changed somewhere else** names it. **Reload** shows the template as saved (your changes here are lost); **Save mine anyway** saves this tab's template (what was changed somewhere else is lost, and the dialog says what); **Cancel** keeps your changes here, unsaved.

### Tool rail {#drawer-tool-rail}
<!-- keywords: tool rail, toolbar, tools panel, show tool names, hide names, collapse, expand, tooltip -->

The rail on the left lists every tool in three groups: **Tools** (Select, Hand), **Bubbles** (eight kinds of bubble blocks) and **Zones** (five kinds of zones).

- **Expanded** (the default): each row shows the icon, the name and the key, for example "Questions M".
- **Collapsed**: icons only. Click the button at the bottom (**Hide names**, tooltip **Hide tool names**; when collapsed **Show tool names**) to switch. CRATOR remembers your choice.
- Hover over a tool for about half a second and a tooltip shows its name, its key and one sentence about what it is for. Once a tooltip is showing, moving to the next tool shows its tooltip almost at once.

The full list is in [Tools and their keys](guide:drawer-tools).

![The collapsed tool rail with the tooltip of the Questions tool](shot:drawer-tool-rail)

### Options bar {#drawer-options-bar}
<!-- keywords: options bar, hints, x y w h, smart guides button, keyboard button -->

The bar under the top bar changes with what you are doing:

- **Nothing selected**: "Select" and a hint ("Click an item to select it · Shift+click to add · drag on empty space to select an area · Space+drag to move around").
- **A drawing tool is active**: the tool name and "Drag a box over the area on the sheet." followed by the tool's description and "Esc to stop."
- **Hand tool**: "Drag to move around the sheet. Ctrl+wheel to zoom. V for Select."
- **One item selected**: its name, the number boxes **X**, **Y**, **W**, **H** with the link between **W** and **H** (see [Exact position with numbers](guide:drawer-exact-position)), then **Lock in place**, **Hide on the page**, **Duplicate** and **Delete**.
- **Several items selected**: "N selected", the six align buttons and two distribute buttons (see [Align, distribute and match size](guide:drawer-arrange)), then lock, hide, duplicate and delete.

On the right, always: the magnet button (**Smart guides on** / **Smart guides off**, see [Smart guides](guide:drawer-smart-guides)) and the keyboard button (**Keyboard shortcuts**, [[?]]).

### Canvas {#drawer-canvas}
<!-- keywords: canvas, sheet, colours, dashed outline, frame, colors -->

The sheet is shown with your items on top:

- Bubble blocks show a dashed outline and a circle for every bubble. Colour shows the role: teal for questions, purple for student ID and answer-key set, blue for information fields.
- Zones are rectangles with their name above them (and the value read on this sheet, for example "barcode_1: 0123456"). Barcode zones are blue, QR zones purple, ICR and handwriting zones green, image crops grey.
- When the scan around the frame is shown, a dashed outline marks the marker frame. See [Zones outside the marker frame](guide:drawer-outside-frame).
- Locked items look faded; hidden items are not drawn.

### Status bar and zoom {#drawer-status-bar}
<!-- keywords: status bar, position, coordinates, zoom percent, fit, 100% -->

- Left: the pointer position in page pixels ("x 412  y 980 px"), or the frame size ("1240 × 1356 px") when the pointer is not over the canvas.
- Middle: with nothing selected, "10 bubble blocks · 5 zones" (and "the dashed outline is the marker frame" when it is shown); with a selection, "2 selected · arrows nudge · Ctrl+D duplicate · Del delete" (plus how many are locked).
- Right: **Zoom out** [[Ctrl+-]], the zoom percentage (click it for 100%, [[Shift+0]]), **Zoom in** [[Ctrl+=]] and **Fit the sheet** [[Ctrl+0]].

### Properties and layers panels {#drawer-panels}
<!-- keywords: properties panel, inspector, layers panel, right panel, resize panels, splitter -->

The right column has **Properties** on top and **Layers** below. Drag the thin handle between them to give one more room (or focus it and use the up and down arrow keys); CRATOR remembers the height.

What Properties shows depends on the selection:

- nothing selected: the template settings, see [Template settings](guide:drawer-template-settings),
- one bubble block: the field panel, see [The field panel](guide:drawer-field-panel),
- one zone: the zone panel, see [Zones](guide:drawer-zones),
- several items: arrange, lock, duplicate and delete them together, see [Align, distribute and match size](guide:drawer-arrange).

## Tools and their keys {#drawer-tools}
<!-- keywords: tools list, keys, shortcuts, V, H, M, R, N, D, C, X, U, F, B, Q, K, W, G -->

Press the key (without [[Ctrl]]) or click the tool. A drawing tool stays active, so you can draw several boxes in a row; press [[Esc]] or [[V]] to go back to Select. While it is active, a drag that starts on an item still moves it and a drag on a handle still resizes it, as items cannot be drawn over (see [Moving and resizing](guide:drawer-move-resize)); hold [[Alt]] as you start the drag to draw a new box over an item instead (it stays only when one of the two is an image crop or a handwriting box).

| Tool | Key | What it is for |
|---|---|---|
| **Select** | [[V]] | Click to select, drag to move. Drag on empty space to select an area; Shift+click adds. |
| **Hand** | [[H]] | Drag to move around the sheet. Hold [[Space]] for the hand while using any tool. |
| **Questions** | [[M]] | Multiple-choice block: one row per question, options across (A B C D). |
| **Roll / ID** | [[R]] | Digit columns 0-9, one digit per column, joined into one number (roll, registration). |
| **Name grid** | [[N]] | Letter columns A-Z, one letter per column, joined into a name. |
| **Date** | [[D]] | Digit columns for DD MM YYYY, joined into one date. |
| **Choice** | [[C]] | One answer from custom options: gender, stream, paper type or set. |
| **Matrix** | [[X]] | Matrix-match rows where several marks per row are allowed. |
| **Numeric** | [[U]] | JEE-style numeric answer: digit columns joined into a number. |
| **True / False** | [[F]] | Two options (T F) per question. |
| **Barcode** | [[B]] | Area holding a barcode (Code 128, Code 39, EAN, ITF, Data Matrix, PDF417). Read on every sheet. |
| **QR code** | [[Q]] | Area holding a QR code. Read on every sheet. |
| **ICR boxes** | [[K]] | Row of boxes with one handwritten character each (mobile number, date). Read offline. |
| **Handwriting** | [[W]] | Free handwriting (name, e-mail) read offline or with AI. |
| **Image crop** | [[G]] | Save this area of every sheet as a picture (photo, signature). |

The bubble and zone tools are disabled for read-only built-in templates.

## Drawing bubble blocks {#drawer-draw-blocks}
<!-- keywords: draw block, draw box, bubble block, drag rectangle, questions block, rough box -->

1. Pick a bubble tool, for example **Questions** ([[M]]).
2. Drag a box around one block of bubbles. Rough is fine: include all the bubbles, a little paper around them is no problem.
3. Let go. The box shows a busy outline for a moment while CRATOR finds the printed bubbles, then the exact grid appears and the new block is selected.

Draw one box per printed block. A sheet with five columns of ten questions needs five boxes, or use [Auto-detect](guide:drawer-autodetect).

> [!NOTE]
> Bubble blocks must lie inside the marker frame (the reading engine reads them there). If most of your box is outside it, CRATOR says "Bubble blocks go inside the marker frame - Draw them within the dashed outline. Barcodes, ICR boxes and handwriting may sit outside it." and nothing is added.

### How snapping to the printed grid works {#drawer-snap-grid}
<!-- keywords: snap, detect bubbles, printed grid, exact, check this block, bubbles not detected, default grid -->

CRATOR looks for the printed bubble outlines inside your box, works out the rows, columns, spacing and bubble size, and fits the block exactly to them. The reading box of each bubble is made slightly larger than the printed circle (it grows into blank paper but never reaches a neighbour or a printed letter); that is intended, so a mark that strays over the outline still counts. When it reads the sheets, CRATOR measures a drawn template's bubbles inside the printed circle (the middle 60% of the box), so the extra paper does not water down a mark: a filled bubble stands out about three times as clearly. Rows and columns that belong to the block but sit outside your box are not added, so include the whole block.

- **"Check this block"**: detection was unsure. Compare the circles with the sheet and fix rows, columns or spacing if they do not line up.
- **"Bubbles not detected"**: nothing bubble-like was found, so a default grid was placed in your box. Set rows, columns and spacing so the circles line up with the sheet, or try **Snap to bubbles** after moving the block over the printed bubbles.

Default grids (rows × columns) when nothing is detected: Questions 10 × 4, True / False 10 × 2, Matrix 4 × 5, Numeric 10 × 5, Roll / ID 10 × 6, Name grid 26 × 15, Date 10 × 8, Choice 1 × 3.

### Question numbering {#drawer-numbering}
<!-- keywords: question numbers, numbering, Q1, start number, continue numbering, order of questions -->

A new question block continues from the highest question number already on the template. The first block gets Q1-Q10, the next Q11-Q20 and so on, and the block is named "Questions 11-20". So draw question blocks in the order the questions are numbered on the paper (usually column by column, top to bottom).

If a block got the wrong numbers, select it and change **Start** in the field panel (see [Output: column names, numbering and combining](guide:drawer-field-output)).

## Field types {#drawer-field-types}
<!-- keywords: field type, kind, questions, true false, integer, matrix, numeric, roll, id, name grid, date, single choice, custom grid -->

Each bubble block has a type. The tool you draw with sets it, and you can change it later in **Type**. Changing the type applies that type's usual settings (role, values, combining) and keeps the position, size and grid.

| Type (in **Type**) | Tool | Example | Each answer | Output |
|---|---|---|---|---|
| **Questions** | Questions [[M]] | 50 questions, options A B C D | a row | one column per question (`Q1` ... `Q50`) |
| **True / False** | True / False [[F]] | 20 statements T F | a row | one column per question |
| **Integer (0-9 per question)** | (Type list, or found by auto-detect) | each question answered with one digit 0-9 across | a row | one column per question |
| **Matrix match** | Matrix [[X]] | 4 rows P Q R S T, several marks per row | a row | one column per row, for example `PR` |
| **Numeric answer** | Numeric [[U]] | JEE numeric answer, 5 digit columns | a column of digits | one combined value, for example `12.75` |
| **Roll / ID number** | Roll / ID [[R]] | 6-digit roll number grid | a column of digits 0-9 | one combined value, for example `204517` |
| **Name grid** | Name grid [[N]] | 20 letter columns A-Z | a column of letters | one combined value, for example `ANITA SHARMA` |
| **Date** | Date [[D]] | DD MM YYYY digit columns | a column of digits | one combined value, for example `12112025` |
| **Single choice** | Choice [[C]] | gender M F, stream, paper type | a row or column | one column per answer, or one combined value |
| **Custom grid** | (Type list, or found by auto-detect) | any other grid | a row or column | one column per answer |

## The field panel {#drawer-field-panel}
<!-- keywords: field panel, field properties, inspector, bubble block settings -->

Select a bubble block to see its panel. The head shows the name, a summary (for example "Q1 to Q10" or "Roll No · 6 columns") and **Use defaults**. Below are these sections.

![The field panel of a question block](shot:drawer-field-panel)

### Name, type and Used as {#drawer-field-basics}
<!-- keywords: field name, type, used as, role, question, student id, answer-key set, information -->

- **Field name**: the block's name in the layers list. For a combined field it is also the column name. Changes apply as you type. For a block that is not combined, the column names are listed under **Output** (see [Output: column names, numbering and combining](guide:drawer-field-output)). Column names made from the field name follow a rename: renaming `Gender` to `Sex` turns `Gender_1`, `Gender_2` into `Sex_1`, `Sex_2`. Column names you typed yourself are kept. Question numbers (`Q1` ...) do not depend on the name.
- **Type**: see [Field types](guide:drawer-field-types).
- **Used as** (the role):

| Used as | What CRATOR does with it | Example |
|---|---|---|
| **Question** | Counted in "N questions" and graded in Evaluate. | Q1-Q50 |
| **Student ID** | Identifies the student in Results and Evaluate; Results search finds it; two sheets with the same ID are flagged for review (Results filter **Duplicate IDs**). | Roll number |
| **Answer-key set** | Evaluate uses its value to pick the answer key (set AA, BB ...). | Paper type, booklet series |
| **Information** | Saved as a column only. | Gender, stream, class |

### Paper type / set quick setup {#drawer-paper-type}
<!-- keywords: paper type, set, booklet, series, AA, BB, CC, DD, answer key set, quick setup, two columns, test paper type -->

Many sheets have a paper type box where the student marks the same letter twice, once in each column: A A, B B, C C or D D. The button **Paper type / set (AA, BB …)** sets such a block up in one click. It appears on blocks with more than one row and column, at most 3 rows or columns on the short side and at most 30 bubbles, for types other than Roll / ID, Name grid, Date and Numeric, unless the block is already a combined answer-key set.

One click sets:

- **Type**: Single choice; **Used as**: Answer-key set,
- each column read top to bottom (**Each answer is a**: Column, options down) with the values A, B, C ... (or across when the block is wider than tall),
- **Combine into one value** on, so the columns are joined: B + B gives `BB`,
- the name `Paper_Type`, unless the name already contains "paper", "set", "booklet" or "type".

> [!EXAMPLE]
> A test paper type box with two columns of A B C D: draw one box around both columns with **Choice** ([[C]]), then click **Paper type / set (AA, BB …)**. A student who marks B in both columns gets `BB` in the `Paper_Type` column, and Evaluate offers the sets AA, BB, CC and DD for the answer keys.

![The Paper type / set (AA, BB …) button on a two-column paper type block](shot:drawer-paper-type)

### Grid: rows, columns and direction {#drawer-field-grid}
<!-- keywords: rows, columns, each answer is a, row options across, column options down, axis, direction -->

- **Rows** (1 to 120) and **Columns** (1 to 60): the size of the grid.
- **Each answer is a**: **Row (options across)** for question blocks where each row is one question with options A B C D side by side; **Column (options down)** for roll numbers, names and dates where each column is one digit or letter with the options below each other.
- The line under it confirms the result, for example "10 rows × 4 bubbles" or "6 columns × 10 bubbles" ("1 row × 3 bubbles" for a single answer).

When you change **Rows**, **Columns** or **Each answer is a** (and when **Snap to bubbles** finds a different grid), CRATOR keeps the values and column names in step: one value per bubble and one column name per answer. Column names made from the field name are made again (`Choice_1`, `Choice_2` ...); names you typed yourself are kept, and extra answers get free names made from the field name.

### Bubble values {#drawer-field-values}
<!-- keywords: values, options, A B C D, 0 to 9, presets, date format, DDMMYYYY -->

The value each bubble stands for, in order:

- Preset buttons for the current number of options, for example **A B C D**, **1 2 3 4** (4 options), **A B C D E**, **P Q R S T**, **1 to 5** (5 options), **T F**, **Y N** (2 options), **0 to 9** (10 options) and **A to Z** (26 options).
- **Values**: type your own, separated with spaces or commas, one per bubble in order. Example for gender: `M F`; for streams: `PCB PCM`.
- For a **Date** field, **Date format** offers **DDMMYYYY**, **DDMMYY**, **MMDDYYYY** and **YYYYMMDD**. Choosing one sets the number of columns and the allowed digits of each column (the first day digit is 0-3, the first month digit 0-1 ...).
- Fields where each column has its own values (set by a date format or a signed numeric answer) say so; change the type to reset them.

### Output: column names, numbering and combining {#drawer-field-output}
<!-- keywords: output, column name, prefix, start, digits, padding, combine into one value, join, expected format, pattern, regex, decimal point -->

What the block writes into the results:

- Question blocks get numbered column names: **Prefix** (default `Q`), **Start** (the first number, 0 to 9999) and **Digits** (zero padding, 0 to 5). A preview shows the names, for example "Q1, Q2 … Q10"; with **Digits** 3 they become `Q001`, `Q002` ...
- Other blocks that are not combined (for example a **Single choice** or **Custom grid** block) have **Column names** ("One per answer, separated by commas."), for example `Stream_IOS, Stream_IIO`. A new block gets one column per answer, named after the block: `Choice` when it has one answer, `Choice_1`, `Choice_2` ... when it has several. Type your own names to replace them.
- **Combine into one value** (shown for blocks that are not questions and have more than one answer, except Roll / ID, Name grid, Date and Numeric, which are always combined): "Joins the columns into one column, e.g. paper type B + B gives BB." ("the rows" when each answer is a row). Turning it off gives one column per answer named like `Choice_1`, `Choice_2`.
- **Column name** (combined blocks): the name of that one column ("All columns are joined into this one value." for Roll / ID, Name grid, Date and Numeric; "The answers are joined into this one value." for the others).
- **Digits before the point** (Numeric answer only): where the printed decimal point is. The help says "3 = the point is printed after the third column. Leave blank for a whole number." Count the columns from the left; a sign column counts too. Example: sign, two digits, point, two digits: type `3` to get values like `+12.75`.
- **Expected format (optional)**: a pattern the combined value must match, written as a regular expression ("A regular expression, e.g. ^\d{8}$ for an 8-digit roll number."). Example: `^\d{6}$` for a 6-digit roll number. Values that do not match are flagged for review (Results filter **Wrong format**).

How combined values are written: an empty column inside the value appears as `?` (a space in a name), two marks in one column appear as `*`, and empty columns at the start or end are dropped. Example: a roll number with the third digit left empty reads `20?517` and is flagged for review (Results filter **Incomplete IDs**).

### Several marks and blank answers {#drawer-field-flags}
<!-- keywords: several marks allowed, multi, multiple marks, flag when left blank, required, blank answer, flag unclear or double marks, flag for review, paper type, ignore double marks -->

- **Several marks allowed** (not shown for combined blocks): "Off: two marks in one answer are flagged for review." (Results filter **Multiple marks**). Turn it on for questions where more than one option may be right (Matrix match has it on by default). The value then holds every marked option, for example `AC`.
- **Flag when left blank** (off by default): on means an unanswered question (or an empty combined value) sends the sheet to review (Results filter **Required blanks**). Use it for the roll number and paper type, not for questions students may skip.
- **Flag unclear or double marks for review** (on by default; **Flag unclear marks for review** when **Several marks allowed** is on): off means the block is still read and written to the result files, but an unclear mark, a light mark or two marks in it never send a sheet to review. **Flag when left blank** and **Expected format** still apply, and so does the check for an empty column inside a number. Turn it off for a block another part of the sheet already gives, such as a paper type the barcode also holds. It applies to batches processed after you save the template.

### Geometry {#drawer-field-geometry}
<!-- keywords: geometry, x, y, bubble width, bubble height, column spacing, row spacing, position, size -->

All in page pixels:

| Setting | Meaning | Range |
|---|---|---|
| **X**, **Y** | Top-left corner of the first bubble's reading box. | 0 to 9999 |
| **Bubble width**, **Bubble height** | Size of each bubble's reading box, about 1.4 times the printed circle (the darkness is read on the circle inside it). Changing it keeps each bubble's centre in place. While the link button between them is on (the default), changing one changes the other in proportion; click it to change them separately. CRATOR remembers the setting. | 3 to 200 |
| **Column spacing**, **Row spacing** | Distance from one bubble's centre to the next, across and down. | 1 to 500, in steps of 0.5 |

"Arrow keys nudge the selection by 1 px (Shift: 10 px)." These boxes are disabled while the block is locked.

### Field buttons {#drawer-field-actions}
<!-- keywords: snap to bubbles, redetect, lock, duplicate, delete field -->

| Button | What it does |
|---|---|
| **Snap to bubbles** | Re-reads the printed bubbles under this block (with a small margin around it) and fits rows, columns and spacing to them. When the grid changes, the values and column names follow it, as with **Rows** and **Columns**. Use it after moving a block roughly into place. |
| **Lock** / **Unlock** ([[Ctrl+/]]) | Keeps the block from moving, resizing or being deleted. See [Lock in place and hide](guide:drawer-lock-hide). |
| **Duplicate** ([[Ctrl+D]]) | Adds a copy beside it. See [Copy, paste and duplicate](guide:drawer-copy-paste). |
| **Delete** ([[Del]]) | Removes the block. Not available while locked. |

## Zones {#drawer-zones}
<!-- keywords: zone, zones, barcode, qr, icr, handwriting, image crop, zone panel -->

Zones are rectangles read by something other than bubble reading. Select a zone to see its panel: the head shows the name, the kind and **Use defaults**.

### Drawing a zone {#drawer-draw-zone}
<!-- keywords: draw zone, zone name, automatic name, barcode_1, rename zone -->

Pick a zone tool and drag a box over the area. New zones are named automatically by position: `barcode_1`, `barcode_2`, `qr_1`, `icr_1`, `handwriting_1`, `image_1`, counted left to right and top to bottom. The help under **Name** says "Named automatically by position (left to right, top to bottom). Type a name to keep it fixed." Type a meaningful name (it becomes the column name), for example `Mobile_No`.

For barcode, QR and ICR zones CRATOR immediately reads the area on this sheet and fits the zone to the code or to the printed boxes. If no code is found you see "No code read here yet - That is fine for blank sheets. On filled sheets the code is read from each scan."

Zone names must be unique, must not contain a dot, and can be up to 64 characters.

### Barcode and QR code zones {#drawer-zone-codes}
<!-- keywords: barcode, qr code, symbology, barcode type, code 128, code 39, read code, code not read -->

- **Read on the reference sheet**: the value found on this scan, if any.
- **Flag sheets where the code cannot be read** (on by default): a sheet whose code cannot be read is flagged for review (Results filter **Codes not read**). Turn it off for an optional code.
- **Barcode type** (barcodes only): **Any common barcode** (default), **Any 1D barcode**, **Code 128**, **Code 39**, **Code 39 Extended**, **Code 93**, **Codabar**, **EAN-13**, **EAN-8**, **UPC-A**, **UPC-E**, **Interleaved 2 of 5**, **Data Matrix**, **PDF417** or **Aztec**. "Choosing the exact type is slightly faster and avoids misreads between similar symbologies."
- **Read code**: reads the code in this zone on the reference sheet and fits the zone to it. Shows "Read: ..." or "Nothing to read here".

### ICR boxes {#drawer-zone-icr}
<!-- keywords: icr, boxes, handwritten digits, mobile number boxes, characters, detect boxes, comb, expected value, date boxes, every box filled, date of birth, invalid date, class, standard, grade, roman numerals, same on every sheet, exam date, centre code -->

For a row of printed boxes with one handwritten character in each (a mobile number, a date, a PIN code), or one box with the student's class.

- **Flag when left blank** (off by default): on means a row of boxes left empty sends the sheet to review (Results filter **Required blanks**). Use it for boxes that must be filled in, such as a mobile number every student has to write.
- **Same on every sheet** (off by default): for a value every student writes the same, such as the exam date or a centre code. See [Same on every sheet](guide:drawer-icr-same).
- **Flag unclear handwriting for review**: see [Flag unclear handwriting for review](guide:drawer-flag-unclear).
- **Boxes** (1 to 60): how many boxes the row has.
- **Characters**: **Digits 0-9** (default), **Capital letters** or **Letters and digits**.
- **Expected value**: what the boxes must hold. CRATOR checks the value after reading it and gives a precise reason when it does not fit. The help under the list describes the option you chose.
- **Detect boxes**: finds the printed boxes in this zone and counts them.

ICR is read offline on this computer, well under a millisecond per character, so it never slows processing. Digits are read by two independently trained readers; a box they read differently is treated as unclear, because two readers rarely make the same mistake.

#### Expected value

| Option | Use it for | What is flagged |
|---|---|---|
| **Any value** (default) | Anything else. | Only characters the reader is unsure of. |
| **Every box filled** | A number that always has as many characters as boxes, such as a 10-digit mobile number in 10 boxes. | Also a value with an empty box, under **Incomplete IDs** with a reason such as *9 of 10 boxes filled*. |
| **Date: day, month, year** | A date written DD MM YYYY, such as a date of birth or of the examination. | Also a date that does not exist (*month 13*, *day 31 in April*, *29 February 2023 is not in a leap year*), a year before 1900 or after next year (*year 2075 is in the future*, typically a 2 misread as a 7), and a date with an empty box (*box 3 empty*). These are listed under **Invalid dates**. |
| **Date: month, day, year** | A date written MM DD YYYY. | As above. |
| **Date: year, month, day** | A date written YYYY MM DD. | As above. |
| **Class (1 to 12)** | One box where students write their class. | Only a class the reader is unsure of, with a reason such as *class 4 or 9*. |

**Every box filled** also lets CRATOR trust a clearly written digit sooner: it knows each box holds exactly one digit, so a mobile number is flagged only when a digit is genuinely in doubt. With **Any value** the reader must be very sure of every character, because the boxes could hold anything.

**Class (1 to 12)** reads the box as a whole instead of as one digit, because students write their class in many ways: `4`, `04`, `4th`, `IV`, `iv`, a Roman numeral with bars above and below, or with the section (`4A`, `4-B`). All of these are read as `4`; the column holds the class number (1 to 12) and the section letter is not kept. A class is written in one box: with more boxes the panel says so in red ("A class is written in one box, not 2. Until then the box is read as any value.").

A date fills 8 boxes, or 6 boxes with a 2-digit year (then the year itself is not checked). With another number of boxes, or with letters, the panel says so in red ("A date needs 8 boxes (DD MM YYYY) or 6 (DD MM YY), not 7. Until then the date is not checked.") and the date options cannot be chosen.

In a date zone CRATOR also accepts a 1 that the reader hesitates over: handwritten 1s vary a lot (a flag, a base, a slant), a read 1 is almost always right, and a misread 1 nearly always makes the date impossible, which is flagged anyway. Other digits are checked as in any zone. The value is still written exactly as read, for example `12112025`. A date zone keeps every box, so a date with an empty box shows `?` in its place (`1?112025`).

The expected value is checked even when **Flag unclear handwriting for review** is off: you asked for it. A row left completely empty is not checked; tick **Flag when left blank** if it must be filled in.

> [!EXAMPLE]
> The EBSR sheet has a 10-box **Mobile No.** row, a one-box **Class** and an 8-box **Date of examination** row. Set Mobile to **Every box filled**, Class to **Class (1 to 12)**, and the date to **Date: day, month, year** with **Same on every sheet** ticked. A class written `IX` is read as `9`, a date read as `12172025` is flagged *Not a valid date (month 17)*, and a correct exam date is no longer flagged just because the reader hesitated over one digit.

### Same on every sheet (ICR) {#drawer-icr-same}
<!-- keywords: same on every sheet, exam date, centre code, school code, differs from other sheets, common value, majority -->

Tick it for a value that every student in a batch writes the same: the date of the examination, a centre or school code. After a batch is read, CRATOR looks at what most sheets read for this zone:

- A sheet that reads that common value is not flagged as unclear, even if the reader hesitated over a digit: it agrees with the other sheets.
- A sheet that reads a different complete value is flagged (Results filter **Differs from other sheets**); the sheet's reasons say, for example, *Differs from what most sheets read (13112023; most sheets have 13112025)*. Either the reader misread it, or the student wrote something else: both are worth a look.
- Nothing changes when there is no clear common value (half of the sheets or fewer agree, for example a batch split evenly between two dates, or fewer than 3 sheets), for sheets that could not be read, and for values a reviewer has corrected or verified.
- The check applies even when **Flag unclear handwriting for review** is off: you asked for it. It is made over the whole batch, so the **Test** window, which reads only a few sample sheets, does not apply it.

Do not tick it for values that differ from student to student, such as a date of birth or a mobile number.

### Handwriting zones {#drawer-zone-handwriting}
<!-- keywords: handwriting, name box, email, ai, offline, on this computer, read with, kind of text, values in this box, hint, several values, per box, with ai check, without ai -->

For free handwriting: a name, an e-mail address, a mobile number written on a line.

**Read with** (point at an option for a short explanation):

- **Offline (on this computer)**: the free reader on this computer, and the default for a new handwriting zone (with **Kind of text** set to **Any text**). A zone set to Offline is sent to AI only for its unclear values, with **With AI check** on the Process screen (pointing at the option says "Free, read on this computer. With AI check on the Process screen, only its unclear values go to AI. One value per box: draw one zone for each value."). It reads about 20 ms per box, in separate processes so bubble reading keeps its speed; nothing leaves the computer and nothing costs. Offline reading gives one value per box, in the column named after the zone, so draw one zone for each value (name, mobile, e-mail ...). While a zone holds several values, **Offline** is greyed out; pointing at it says "This box holds several values: keep it set to AI. With a box drawn for each value, the reader on this computer reads them first." (see [Several values: a box for each value](guide:drawer-value-boxes)).
- **AI (most accurate)**: best on messy writing, and it can read several values from one box. **Values in this box** lists the columns AI fills, one under the other: each value's column name (**Field name**, in grey while empty) and below it its **Custom instructions** (optional), for example `Parent_Name` with "the parent's full name, as written". "AI returns one column per value. Custom instructions tell AI how to read that value (optional)." The instructions box grows with the text, and its corner can be pulled to make it taller (up to 1,000 characters). **Add value** adds another column from the same box; the bin button (**Remove value**) removes one. When a box holds several values, each value also has its own kind of text and check, and can have its own box on the sheet (see below).
- **Instructions for every AI box** (under the values): one text for the whole template, up to 2,000 characters, for example "Names are written in capital letters." It is shown on every handwriting box set to AI and can be edited from any of them: "Saved with the template and shown on each handwriting box set to AI. Sent once in each sheet's request, beside each value's own instructions: no extra request, only a few words of text." All of a sheet's boxes set to AI already go to AI in one request (one picture); the template's instructions are added to it once and each value's instructions sit beside that value, so instructions never add a request. They add a little text: about one unit of AI cost for every four characters, a small fraction of what the picture costs. AI is always told that any box may be left blank on purpose, so an empty box comes back empty instead of being flagged as unclear, and that a box holding only a dash or a line drawn for "none" is answered `-`, not flagged.
- Without an AI key on this computer, **AI (most accurate)** can still be chosen: the box is set to AI (and saved that way with the template) and a pop-up asks for the key, **Add an AI key to read this box with AI**, with the key box (hidden while you type; the eye button shows it). **Save key** stores it as Settings does; **Not now** leaves the box set to AI, read offline (or left blank when it holds several values without a box for each) until a key is added. See [Set up AI (optional)](guide:settings-gemini).

What a run does with the zone depends on **Handwriting** on the Process screen (see [Handwriting: With AI check, Without AI or Don’t read](guide:process-handwriting)). With **With AI check** (the default), every zone is read on this computer first where it can be, then Google checks it: every value of a zone set to AI, and only the unclear values of a zone set to Offline. With **Without AI**, a zone set to AI is read on this computer when it holds one value or has a box for each value, and left empty otherwise. **Don’t read** reads none. The line under **Read with** says what that means for this zone:

| Zone | AI set up | Line under **Read with** |
|---|---|---|
| Set to Offline | Either | "Read on this computer when sheets are processed. With AI check on the Process screen sends only its unclear values to AI." |
| Set to AI, one value | Yes | "Read with AI when sheets are processed. With Without AI on the Process screen, it is read on this computer." |
| Set to AI, one value, or several values each with its own box | No | "Set to AI, but this computer has no AI key yet: until a key is added, processing reads this box offline, on this computer." and **Add AI key**, which opens the key pop-up. |
| Set to AI, several values, each with its own box | Yes | "Read with AI when sheets are processed. Each value is first read on this computer from its own box; with Without AI, only there." |
| Set to AI, several values without a box for each | Yes | "Read with AI when sheets are processed. With Without AI on the Process screen, this box is left empty (it holds several values): draw a box for each value to read it on this computer." |
| Set to AI, several values without a box for each | No | "Set to AI, but this computer has no AI key yet: until a key is added, this box is left blank when sheets are processed (it holds several values: draw a box for each value to read it offline)." and **Add AI key**. |

### Kind of text and the e-mail and mobile check {#drawer-kind-check}
<!-- keywords: kind of text, mobile number, e-mail address, email check, format check, flag a value, not an e-mail address, not a mobile number, 91, +91, digits, wrong email, incomplete email -->

**Kind of text** says what a box holds: **Name (letters)**, **Mobile number**, **Number (digits)**, **E-mail address**, **Letters and digits (username, code)** or **Any text**. It is shown for every handwriting box (for one value, under **Read with**; for several values, under each value):

- On a box set to Offline it "Limits what the reader may return, which removes most misreads (an O in a mobile number is read as 0)." A mobile number and a number are read alike, as digits (a + in front is kept).
- On a box set to AI: "How the reader on this computer reads this box (before AI checks it, or with Without AI), and what the check below expects of every reading, AI's too." AI itself reads what is written, whatever the kind.

Choosing **E-mail address** or **Mobile number** ticks a check under it; untick it to turn it off. Any other kind has no check.

- **Flag a value that is not an e-mail address**: "A reading without a name, @ and a domain such as gmail.com (part of the address written outside the box) is flagged, and checked by AI with With AI check. A blank box, a dash or NA is not flagged." An address is a name (letters, digits and `. _ % + -`), `@`, and a domain with a dot and an ending of two letters or more (`gmail.com`, `yahoo.co.in`). Spaces the reader left between letters do not count.
- **Flag a value that is not a mobile number**: "A mobile number has 10 digits starting 6-9, or 12 with 91 in front (+91 too). Any other reading is flagged, and checked by AI with With AI check. A blank box, a dash or NA is not flagged." Spaces, dashes and brackets between the digits do not count; a `+` written before the ten digits, and a `0` in front (11 digits, as dialled), are accepted too.

A blank box, a dash or a line, and `NA`, `N/A`, `NIL`, `NONE` or `NO` are never flagged. The check reads the value as it stands, whoever read it: the reader on this computer, AI (with **With AI check**, or later from the Results screen), and a test on sample sheets. A flagged value shows as **Not an e-mail address** or **Not a mobile number** on the Results screen (filter **Not an e-mail or mobile**), with the reading in brackets. When the sheet goes to AI, the value goes too, and AI is sent the picture of its whole zone; an answer still not in its form stays flagged, and the result files list it in their last column, **Handwriting To Check** (see [The result files](guide:reference-result-columns)). A value you correct yourself is never flagged again.

An address AI reads for a value of kind **E-mail address** is tidied as AI's answer is laid over (**With AI check**, after the reading or during it, **Read with AI** and a Google batch on the Results screen, and **Test**): spaces are taken out when what remains is one address with one `@` in its form (`velmora quist @ gmail.com` becomes `velmoraquist@gmail.com`; two addresses, an address with a note, or words stay as AI gave them and are flagged as before); dots and dashes are cut from its ends; and a misspelt `gmail.com` (`gamil.com`, `gmial.com`, `g-mail.com`, `g.mail.com` …) is written `gmail.com`. Other domains are never changed: `email.com`, `mail.com`, `ymail.com`, `yahoo.co.uk`, a school's own domain, or digits before `gmail` (`85gmail.com`: the digits belong to the name). AI's own reading is kept beside the tidied one: on the Results screen the value shows *As read by the AI: …*. On the owner's sheets (November 2026, 1,507 AI answers) this changed 164 addresses, each checked against its scan, none for the worse.

When you switch a zone to Offline that has no kind of text yet (for example one that was set to AI from the start), CRATOR picks a kind from the zone's name, with its check: a zone called `Mobile_No` gets a mobile number, `Email` an e-mail address, `Roll_No` a number, `Student_Name` a name. Renaming a zone never changes its kind of text: set it yourself.

### Several values: a box for each value {#drawer-value-boxes}
<!-- keywords: value box, own box, draw its box, redraw box, remove its box, contact details, contact band, several values, offline first, email written outside the box, overflow, spill -->

A box set to AI can hold several values, for example a contact band with the parent's name, mobile number, e-mail address and WhatsApp name. AI reads them all from one picture. To read them on this computer as well (with **Without AI**, and as the first reading of **With AI check**, which Google then checks), give each value its own box inside the zone:

1. Select the zone. Under each value, the line says **No box of its own yet** or **Has its own box**.
2. Click **Draw its box**. The options bar shows **Box of** and the value's name: "Drag over the part of “…” where it is written: the offline reader reads that part, AI the whole box. Esc to stop."
3. Drag over the part of the sheet where that value is written, usually the printed box after its label. While you draw, a press over the zone draws instead of moving it. The box is kept inside the zone: a part drawn outside it is cut off. One box is drawn per click; **Esc** stops without drawing.

Value boxes show on the sheet as dashed boxes inside the zone, with the value's name. **Redraw box** draws one again; the bin button (**Remove its box**) removes it. Moving the zone moves its value boxes with it (also with **X** and **Y** in the panel), and the zone cannot be made smaller than the boxes inside it. Under the values a line says "Boxes drawn: 2 of 4. Draw a box for each value so the reader on this computer can read this box; until then Without AI leaves it empty." or, once every value has one, "Each value has its own box. The reader on this computer reads each box; AI reads the whole box, so it also sees writing that ran past a value's box (an e-mail address that did not fit)."

Draw the zone itself large enough for the writing that does not fit: on many sheets an e-mail address continues on the line below its box, or to the right, and a mobile number runs past the end of its box. The offline reader reads only the value's own box, so such a value reads incomplete, which the e-mail and mobile check flags (see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)); AI then reads it from the whole zone. When a value is removed and one value is left, that value is read from the whole zone again, with its kind of text and check as the zone's.

The offline reader is part of CRATOR. Only on a computer where it is missing (an incomplete installation) and AI is set up does a new handwriting zone start on **AI (most accurate)** instead.

> [!TIP]
> Draw the zone a little taller than the printed box or line when the writing reaches below it (the tails of g, j, p, q and y). A printed box with nothing written in it is still read as blank, not flagged as unclear: the offline reader recognises the box's own sides and border, and only ink inside the box counts as writing (not a faint scanner streak running down the page through it, nor a box's side alone, which is never taken for writing crossed out).

A box holding only a dash, written or printed for "none" (`-`, a long or wavy line), is read as `-` and not flagged, by the offline reader and by AI. The dash must be the only ink in the box, clear of the box's own lines: a dash beside other writing, even faint writing, is read as writing.

### A doubtful letter of the e-mail address from another value {#drawer-hint-from}
<!-- keywords: email from parent name, parent name in email, hint, doubtful letter, look-alike letters, c or s, u or v, settle a letter, letter settled by another value, hintFrom, reference, name in the address -->

An e-mail address is often made from the parent's name written beside it, and a letter of it may be written so that it could be read two ways (c or s, u or v, n or h, a or o, m or n). An e-mail value with its own box, in a box set to AI that holds other values, has a list under its kind of text: **No letter from another value** (the default) or **Settle a doubtful letter from** one of the other values, for example the parent's name.

With a value chosen, after AI has checked the sheet (with **With AI check** after the reading, or from the Results screen), CRATOR takes **one** letter of AI's address from that value only when all of this holds:

- AI was sure of both readings, and the value is one person's name (not two names with `/`, `&`, `and` or a comma);
- a word of the name of five letters or more matches the part of the address before the `@` in one place, with exactly one letter different, and the two letters look alike in handwriting;
- the offline reader read AI's letter there too, but was not sure of it, and also saw the name's letter.

A letter is never added or left out (an address often differs from the name on purpose), digits and everything after the `@` are never changed, and the address is never made to match the name. Each change is written in the result files' *Review Notes*, for example *Letter settled by another value: Email_ID has "s" where AI read "c", as in Parent_Name*; it is a note, not a flag: it does not send the sheet to review and is not listed in `Handwriting To Check`. Nothing changes when AI reads the box during the reading (**During the reading** in Settings: there is no reading on this computer to compare), with **Without AI**, or when **Test** reads the sample sheets.

The owner's sheets measured it (November 2026): on 1,370 sheets where it could act, it changed 7 addresses, all 7 to what was written, and none of 300 sheets checked as a control. Telling AI itself to use the name was tried too and made more addresses worse than better, so it is not done.

### The correction window: printed details written on {#drawer-printed-details}
<!-- keywords: printed details, correction window, printed name, wrong name, name corrected, crossed out name, rewritten name, correction, Correction column, parent name printed, class corrected, section corrected, school name corrected, print box, corrected value, Name_Corrected, Class_Corrected, Section_Corrected, Subject_Corrected, Parent_Name_Corrected -->

Some sheets come with the student's details printed on them: the school, the student's and the parent's name, the class, section and serial number, the subject, the paper type and printed codes. CRATOR does not read them (your own records have them). It looks only for writing on them: students sometimes cross a printed detail out and write the right one beside, above or below it, in pen or pencil, and a few sheets are not printed at all and filled in by hand. A **Correction window** finds these sheets, so your team can check them:

1. Choose **Correction window** in the tools (key `P`; its tip says "Where the details are printed on the sheet (names, school, class, codes). Never read: a sheet a student wrote on there gets 1 in the Correction column.") and draw one box over all the printed details, from above the first one to below the last.
2. In the side panel, under **Print boxes**, click **Add print box** for each printed detail, name it (`Student's name`, `Class`) and drag over the part of the window where it is printed (**Redraw box** draws it again; the trash button removes it). Print inside a print box is that sheet's own; ink that does not look like it is writing. Everywhere else in the window, what the template's own picture shows is print.

3. For a detail whose corrected value your records need, choose it under **Corrected value** in its print box (**Student's name**, **Class**, **Section**, **Subject** or **Parent's name**) and keep or change the column's name (`Name_Corrected`, `Class_Corrected`, `Section_Corrected`, `Subject_Corrected`, `Parent_Name_Corrected`). The column must be a new one: a column another box or block of the template writes (the contact box's `Parent's_Name_Handwritten`, for example) is refused, as AI's value would replace that reading. A detail printed on two lines (a long parent's name) has two print boxes: choose the same detail in both, and they share one column. A new column goes right after `Correction` in the result files.

Nothing printed in the window is read on this computer. The window's only columns are the corrected values named in its print boxes (none: no column of its own). Barcodes and other boxes inside it are left out of the check. Areas inside it that should not be looked at can be set in the template file (`ignore`); the side panel counts them.

How the sheets are checked:

- Every sheet is checked while its bubbles are read, whatever **Handwriting** is set to on the Process screen (also **Don’t read**).
- A sheet with a correction in the window has `1` in the `Correction` column of the result files (orange in Excel; `0` for every other sheet that was checked; see [Result files](guide:process-formats)), and is listed under **Printed details written on** on the Results screen. Your team opens those sheets and corrects their records.
- It is a note, not a problem: it does not make the sheet **Needs review**, it is not listed in `Handwriting To Check`, and verifying the sheet or typing a value on the Results screen keeps the `1`. (A corrected value AI could not read, below, is a problem of its own column.)
- What counts as a correction, in pen, pencil or red ink: handwriting anywhere in the window (a value written beside, above, below or over a printed detail, or a note), a line drawn through printed text along it, an X over a value, letters written over printed ones or a printed letter inked out, and a circle or box round a printed detail.
- What does not count: a tick, an underline alone, a stray line, dot or scratch (also one that touches a letter), a smudge, a fold, ink showing through from the other side, a scanner streak or border, and faint traces that are not letters.
- A note such as "Absent" counts too (it is handwriting): the team sees nothing to correct on that sheet.
- A sheet that could not be checked has `Correction` *blank*, not `0` (which would say nothing was written): a sheet whose corner markers were not found (it has `1` in `Error` and goes to a person anyway), or one the check failed on.
- **Test on sample sheets** makes the same check: a sheet a student wrote on says **Written on** in the list of sample sheets and *Printed details written on, check for a correction* above its values, and the line above the sheets counts them.

**Check with AI** (in the side panel; on for a new window) lets AI decide. The check on this computer finds every mark in the window; AI then says which of those sheets hold a correction:

- A sheet where the check finds a mark of about 1.5 mm or more (on the owner's batches about 15 sheets in 100) is sent to Google with **With AI check**, together with the handwriting: one more request, with the picture of this window (the printed details on it) and always the same question, whether someone marked a correction by hand on the printed details. AI's yes or no is the sheet's `Correction`. The other sheets keep `0`.
- **Corrected values**: for a sheet AI says yes to, and a window whose print boxes name value columns, a second request with the same picture asks AI how each of those details reads after the correction: the whole value, the printed one with the handwritten change (printed `TAVISH MORVETH` with `OLVEN` written over `MORVETH` gives `TAVISH OLVEN`; a class `007` changed to `8` by hand gives `8`; a blank filled in by hand gives what is written), in capital letters. It goes into the detail's column. A detail that was not corrected leaves its column blank. A correction AI cannot read for sure (or that only circles or strikes a detail with nothing written), and a detail AI's yes names that the second request gives no value for, leaves the column blank and names it in `Handwriting To Check`, for your team to read on the scan. When AI gives no answer at all for a sheet's values (Google and the read at once both failed, or the AI batch was cancelled before the values were asked), the columns stay blank and the details AI's yes named are named in `Handwriting To Check` the same way. A correction only of the school, the serial number, the paper type or a printed code has `Correction` `1` and no value. The values never change the `Correction`.
- After the reading (Settings, **After the reading**), the windows go with the Google batch, and the corrected values in a second batch once AI's answers are in; the result files are written after that. During the reading (Settings, **During the reading**), the windows are read at once right after the reading, then their values; the files come a minute or two after the reading ends.
- When no AI is used for the batch (**Without AI**, **Don’t read**, no AI key) or when Google gives no answer for a sheet, the check on this computer decides, as above, and the value columns stay blank.
- Measured on the owner's clean test set (8,734 sheets, November 2026): with AI, 91% of the sheets with a correction got `1` and 97% of the `1`s were real corrections; the check on this computer alone found 88% with 73% real. The corrected values, measured on 97 sheets kept apart for testing that AI said yes to (November 2026; 37 of them sheets an earlier version got wrong): of the corrected details a person read clearly, 78% got their value right in the files, 12% were left blank and named in `Handwriting To Check`, 8% got a wrong value and 1% were missed; 5 values were given for a detail that was not corrected. Every sheet with `Correction` `1` still goes to your team: the values help them, they are not final data.
- It costs about 2 paise for each window sent, and about 3.6 paise more for the values of each sheet AI says yes to, at half price (see [What is sent, and what it costs](guide:settings-gemini-cost)). The contact box's own request is the same as without it.

Draw the window higher than the first printed detail: students often write the right value above it. Give each print box room around its print, about 10 pixels: the print sits a few pixels higher or lower from sheet to sheet. If the Test lists sheets nobody wrote on as **Written on**, a print box that cuts its print, or a mark printed on every sheet that the template's picture lacks, is the usual reason.

A template made before this version had a handwriting zone with **Printed details: check for corrections** ticked, a value for each printed detail. CRATOR now treats such a zone as a correction window: its values' boxes are the print boxes, nothing of it is read and its columns are gone from new batches (a batch processed before keeps its columns and its `Correction`). Saving the template stores it as a correction window. An older CRATOR cannot import a template with a correction window ("Unknown zone kind 'correction'"): update it first. CRATOR 2.5.1 imports a template whose print boxes name value columns, but without them (its files have no value columns), and a template it saved or imported has lost them: update the office computers first, then import the template again.

### A value not read {#drawer-read-once}
<!-- keywords: do not read, not read, skip value, faster handwriting, notRead -->

**Do not read this value**, under each value of a handwriting zone, is for a value you do not need. Its box stays where it is, so every other value is read exactly as before; only this value is never read, on this computer or with AI. Its column is blank on every sheet, never flagged and never in `Handwriting To Check`; the Results screen shows it as *not read*. Leave the column out of the result files with **Column order** (see [Column order](guide:results-column-order)). A batch read again after you tick it has the value blank too.

### Image crop zones {#drawer-zone-image}
<!-- keywords: image crop, photo, signature, save area as picture, crop -->

The area is saved as a JPG picture for every sheet, in the results folder under `zone_images`, in a subfolder named after the zone. The zone's column holds the path of each picture. Use it for a photo box or a signature you want to keep.

### Flag unclear handwriting for review {#drawer-flag-unclear}
<!-- keywords: flag unclear handwriting, handwriting unclear, review, unsure reading -->

ICR and handwriting zones have **Flag unclear handwriting for review** (on by default). On: when the reader is unsure about a value, the sheet is flagged for review (Results filter **Unclear handwriting**) so someone checks it. Off: "the text is still read and saved, but an unsure reading does not send the sheet to review." Turn it off for boxes that do not matter much (for example an optional e-mail) so they do not fill the review list.

For ICR boxes the reason says which box the reader is unsure of and what else it could be, for example *Unclear handwriting (box 7 is 7 or 1)*: look at box 7 on the scan. An empty box between written ones is listed under **Incomplete IDs** (*box 4 empty*) rather than as unclear handwriting. With the option off, neither is flagged, but an **Expected value** is still checked.

The offline reader flags a value only for unsure letters or digits. In a box read as **Name (letters)** or **Any text**, the spaces between words and a dot, apostrophe, comma or hyphen (as in *R. K. D'Souza-Rao*) never flag it on their own.

### Zone position and buttons {#drawer-zone-position}
<!-- keywords: zone position, x, y, width, height, lock zone, delete zone -->

- **Position**: **X**, **Y**, **Width**, **Height** in page pixels (disabled while locked). "Zones are cut from the original scan, so they may also sit outside the marker frame."
- **Read code** / **Detect boxes** (barcode, QR and ICR zones), **Lock** / **Unlock**, **Delete**.

![The panel of a handwriting zone set to Offline (on this computer): Read with and the line under it, Kind of text, the position and size](shot:drawer-zone-panel)

## Zones outside the marker frame {#drawer-outside-frame}
<!-- keywords: outside frame, outside markers, below markers, dashed frame, mobile box below, date boxes below, beyond markers -->

Some sheets print boxes outside the corner markers, for example a mobile number and a date of examination below the bottom markers. When you upload a sheet, CRATOR keeps the scan around the frame too (up to half a page beyond each side), shows it in the drawer, and draws the marker frame as a dashed outline.

- Zones (barcode, QR, ICR, handwriting, image) may be drawn, moved and resized anywhere in the shown scan, inside or outside the dashed outline. They are cut from the original scan of every sheet.
- Bubble blocks must stay inside the dashed outline.
- Auto-detect also finds codes and box rows outside the frame.

Templates drawn before this was available, and templates without a scan around the frame, show only the frame.

![ICR boxes for a mobile number and a date below the bottom markers](shot:drawer-outside-frame)

## Auto-detect {#drawer-autodetect}
<!-- keywords: auto-detect, autodetect, automatic, detect fields, find bubbles, magic wand -->

**Auto-detect** in the top bar looks at the whole sheet and adds what it finds:

- every regular bubble block, with rows, columns and spacing. Question blocks are numbered in reading order (column by column from left to right, top to bottom within each column; blocks that start on the same line read left to right), starting after the highest question number already on the template, so Q1 on an empty template and Q51 when Q1-Q50 are already drawn,
- barcodes and QR codes it can decode,
- rows of printed write-in boxes (as ICR zones), also outside the frame.

It guesses each block's type from its shape and from the printed letters beside the bubbles. For example, 4 or 5 options across become Questions, 10 bubbles down each column become Roll / ID number, 26 down become Name grid, 10 options across become Integer, a single column of a few bubbles becomes Choice, and 2 options across become True / False. Check the type of every block: a roll number grid with 4 or 5 digit columns, or a paper type box with two columns, can look like a question block.

What it skips:

- anything that mostly overlaps a field or zone you already drew (those stay as they are),
- handwriting areas and image areas: draw these yourself with [[W]] and [[G]],
- a lone filled mark without a printed ring around it (for example a filled "Absent" bubble standing alone), and grids of letters in brackets such as "[A]", which it may miss.

If the template already has items, CRATOR first asks "Add detected fields?" - "CRATOR adds every bubble block, barcode and QR code it finds that is not already covered by your fields and zones." Click **Detect and add**. Afterwards a message says, for example, "Found 10 bubble blocks and 5 zones" and how many were already on the sheet ("3 already on the sheet were left as they are."). Blocks that were skipped leave no gap in the numbering, and new blocks get names and columns that no other item uses (a second choice block becomes "Choice 2"). Then check names, types and question numbers in the layers list.

Auto-detect is unavailable for read-only built-in templates and for templates without a reference image.

## Template settings {#drawer-template-settings}
<!-- keywords: template settings, template name, description, reading, light marks, unclear-mark sensitivity, frame size, nothing selected -->

With the Select tool, click empty space on the sheet (or press [[Esc]] until nothing is selected) to see the **Template** panel ("Select an item on the sheet or in the layers to edit it."):

- **Template name**: shown on the card in the Templates screen. A new drawing is named after the uploaded file. When you save a new template whose name another template already uses, CRATOR adds " (2)" (then " (3)" ...).
- **Description**: a note for yourself and for search on the Templates screen.
- **Reading**: the frame size and alignment, for example "Frame 1240 × 1356 px · aligned by corner markers (ratio 21.74)" (the ratio is a technical value used to find the markers).
- **How marks are read**: click to open or close **Light marks** and **Second mark**. It starts closed, with one line showing both choices. It shares its remembered open or closed state with Process and the sample test window.
- **Light marks** (**Standard**, **Sensitive** or **Very sensitive**, default **Standard**): "How faint a mark can be and still count. It only fills in blank answers." See [Light marks](guide:drawer-light-marks).
- **Second mark** (**Decide**, **Ignore it**, **Flag if strong** or **Always flag**, default **Decide**): "When a question has more than one mark, or a mark that is hard to judge." See [Second mark](guide:drawer-second-mark).
- **Unclear-mark sensitivity** (0 to 40, default 8): "Asks you to check a mark that is almost on the line between filled and empty. It never changes an answer. Higher means more to check." With **Decide** it adds "With Decide: used for roll numbers and other codes, and for the standard reading (Intelligence off)." The same setting can be tuned while testing, see [Unclear-mark sensitivity](guide:templates-flag-sensitivity).

For a read-only built-in template the panel starts with the note "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen." **Template name**, **Description**, **Light marks**, **Second mark**, **Unclear-mark sensitivity** and its **Use defaults** are greyed out, so nothing in the panel can be changed.

### Light marks {#drawer-light-marks}
<!-- keywords: light marks, faint marks, thin circle, pen circle, light pen, light pencil, faint tick, detection threshold, darkness threshold, sensitive, very sensitive, marked but blank, not read -->

Some students mark very lightly. With **Standard** such an answer can come out blank. **Light marks** decides how light a mark can be and still count. Open **How marks are read** to choose:

| Level | What it counts | Use it when |
|---|---|---|
| **Standard** (default) | "For most sheets. Counts filled, half-filled, ticked and crossed bubbles." Small dots and light pencil fills can count too. | Most batches. |
| **Sensitive** | "Also counts lighter pencil marks. Shows you these extra answers to check." | Students marked lightly, or answers you can see come out blank. |
| **Very sensitive** | "Counts even very light marks. For students who press lightly. Shows you these extra answers to check." | Marks are very light and Sensitive still misses them. |

The pictures go from dark marks to light marks, ending with an erased mark and an empty bubble. Each picture says **Counted** or **Left out**. Counted marks have a teal border and a tick; the rest are dimmed. Point at a picture to see its name and outcome. The line below says, for example, **Counts 9 of these 13 example marks.** These pictures come from a made-up test sheet that CRATOR has read at each level.

![Light marks set to Sensitive, and Second mark set to Always flag: all eight paired examples are flagged](shot:drawer-light-marks)

What a higher level never does:

- With Second mark set to **Decide** it never changes the marking rules' answers to questions: the rules read faint marks themselves. It still reads roll numbers and other codes (in both readings) and the standard reading (Intelligence off); the line under the levels says so.
- With Second mark set to **Flag if strong**, it never changes an answer that **Standard** reads. It only takes a second look at answers that would otherwise be blank. **Always flag** also uses it to look for a lighter second mark.
- It never reads an answer silently. Every answer it reads that way is flagged for review as *Light mark, read because Light marks is set to Sensitive* (or *Very sensitive*), so it shows up under the Results filter **Light marks**.
- It never reads an empty bubble with only its printed letter or digit. A cleanly erased mark is ignored at every level; a badly erased one can be read at **Very sensitive**.
- It does not look at a question with a single bubble (for example an "Absent" bubble): with no other bubble to compare with, such a bubble is read as with **Standard**.

> [!TIP]
> Try a level on your own scans before you process a batch: open **Test on samples** and change **Light marks** in the Calibrate bar. The same sheets are read again straight away. See [Light marks while testing](guide:templates-light-marks).

**Light marks** and **Unclear-mark sensitivity** are different settings:

| | Light marks | Unclear-mark sensitivity |
|---|---|---|
| Decides | What counts as a mark | Which marks are sent to you for checking |
| Can change the values read | Yes: a faint mark can be read instead of left blank | No: it only adds flags |
| Its flag | *Light mark*: every answer read only because of this setting | *Unclear mark*: marks close to the line between marked and empty |

In short: **Light marks** is how faint a mark CRATOR can still see; **Unclear-mark sensitivity** is how quickly it asks you when it is not sure.

A changed level applies to batches processed after you save the template; results that already exist keep the reading they were made with.

### Second mark {#drawer-second-mark}
<!-- keywords: second mark, decide, marking rules, erased answer, double mark, ignore it, flag if strong, always flag, strict exams -->

**Second mark** decides what happens "When a question has more than one mark, or a mark that is hard to judge." Open **How marks are read** to choose:

| Value | Behaviour |
|---|---|
| **Decide** (default) | Answers every question by the team's marking rules and never stops to ask. Bubbles filled alike all count. A clearly lighter one, a crossed-out one and the tail of a tick do not. The rules are in [Decide: which marks count](guide:drawer-decide-rules). No flags. |
| **Ignore it** | Keeps the darker answer when the other mark is clearly lighter. If the marks look alike, or the darker answer looks crossed out, it still shows you the question. |
| **Flag if strong** | Shows you the question if the second mark is dark enough to be an answer. Small dots and ticks are left out. |
| **Always flag** | Shows you questions with a second mark it can see, even a small dot or tick. More to check, fewer misses. Very small or faint marks can still be missed. |

Each picture shows a question with two marks. **Counted** means the darker answer is kept. **Shown to you** means you check the question. With **Decide**, **One counts** means the answer has one letter, the bubble with the teal circle, and **Both count** means it has both. The teal tick and amber flag also show these outcomes. Point at a pair for its name and outcome; with **Decide** it also says why. The line below says, for example, **Shows you 5 of these 8 examples.**

These eight pairs come from a made-up test sheet that CRATOR has read. Their outcomes are the same at Standard, Sensitive and Very sensitive:

| Example | Decide | Ignore it | Flag if strong | Always flag |
|---|---|---|---|---|
| Two filled bubbles | Both count | Shown to you | Shown to you | Shown to you |
| Filled bubble and one a little lighter | Both count | Shown to you | Shown to you | Shown to you |
| Filled bubble and crossed-out filled bubble | One counts: the one not crossed out | Shown to you | Shown to you | Shown to you |
| Tick with its tail in the next bubble | One counts: the bubble with the corner of the tick | Shown to you | Shown to you | Shown to you |
| Filled bubble and half-filled bubble | One counts: the full one | Counted | Shown to you | Shown to you |
| Filled bubble and one much lighter | One counts: the dark one | Counted | Counted | Shown to you |
| Filled bubble and small, thin tick | One counts: the filled one | Counted | Counted | Shown to you |
| Filled bubble and small dot | One counts: the filled one | Counted | Counted | Shown to you |

**Always flag** looks for extra marks by comparing bubbles with empty ones elsewhere on the sheet. It needs enough empty examples to make that comparison. Very small or faint marks, or marks hidden by the bubble's label, can still be missed. Try it on sample sheets first.

A question with an extra second mark is shown as **Multiple marks**. If the marks are too messy to tell apart, it is shown as **Unclear mark** instead.

**Ignore it** keeps the usual answer when only one mark counts. With two marks, it keeps the darker answer only when the other is clearly lighter. Close marks still need your check, even when Unclear-mark sensitivity is zero.

Before keeping the darker answer, CRATOR looks for signs that it was crossed out. A cross hidden inside a filled bubble can look like a darker answer and be missed. If the sheet does not give a clear enough comparison, the usual answers are kept for you to check. Use **Decide** or **Flag if strong** when students cross out answers instead of erasing them.

This setting applies only to single-answer questions with at least two options; with **Decide**, a question that has too few clean bubbles on the sheet to compare with (for example a single **Absent** bubble) is read the usual way, with its flags in both readings. Fields with **Several marks allowed** and single-option questions keep their usual reading. Changes apply after saving the template; old results keep their saved template.

### Decide: which marks count {#drawer-decide-rules}
<!-- keywords: marking rules, decide, which answer counts, crossed out, crossed answer, cancelled answer, cross, X, line through, scribbled out, two answers, two bubbles filled, three bubbles, lighter, darker, dark answer, faint second mark, tick, tail of a tick, dot, erased answer, AB, ABCD -->

With **Decide**, CRATOR looks at every mark in a question and writes the letters that count. The rules are the same for every class:

| What the student marked | The answer |
|---|---|
| Only one bubble, in any way: filled, half filled, filled lightly, or with a tick, a cross, a dot, a line, a circle or a scribble | That bubble, even when it is crossed out |
| Two or more bubbles filled alike | All of them: *AB*, *ABC*, *ABCD* |
| One dark bubble, and one or more that are clearly lighter | The dark one |
| One filled bubble, and others that are filled and crossed out | The one that is not crossed out |
| A tick with a long tail | The bubble with the corner of the tick |
| A filled bubble, and a dot, a line, a circle or a curve in another one | The filled one |

The details, for a sheet that is hard to judge:

- **Clearly lighter.** A second bubble counts unless it is clearly lighter. The limit is about two thirds as filled as the darkest one: at 70% it still counts, at 65% it does not. It makes no difference how many lighter ones there are. CRATOR measures how dark the whole circle is, so a half-filled bubble beside a full one does not count, and neither does a small black spot beside a full light one. The two thirds are for filled bubbles: a small blob or a thick little ring beside a filled bubble counts only from about three quarters.
- **Every bubble marked.** Nobody presses evenly four times. When every bubble is marked and they look about alike, all of them count: a squiggle in every bubble reads *ABCD*.
- **Crossed out.** An X, a star of lines or a scribble over a filled bubble is a cross. So is one straight line through it. The lines must come out of the bubble on both sides. A line that comes out on one side only is the tail of the pen, not a cross. In pen, a small X right beside or above a filled bubble crosses it out too, when it is clear which bubble it belongs to. A squiggle drawn right beside a filled bubble in pen can also pass for a small X; that bubble then does not count. The new answer counts even when it is lighter than the crossed-out one.
- **Untidy filling is not a cross.** The ends of the strokes a bubble is filled with, or loops that swing out of it, do not cross it out. When a pen X shows only short ends, CRATOR also looks at the student's other answers on the sheet: it is a cross only if those are filled neatly. When CRATOR cannot tell, both bubbles count.
- **When a cross makes no difference.** If the crossed-out bubble is the only one marked, it is the answer. If every marked bubble is crossed out, CRATOR reads them as if nothing were crossed. A speck, the faint trace of an erased answer or a line passing by is no new answer: the crossed-out bubble beside it still counts.
- **A cross in an empty bubble.** A large, clear X counts as the answer when it is the only mark (small children answer with an X). Beside any other mark it does not count.
- **Ticks.** A tick belongs to the bubble that holds its corner, the lowest point. Its tail never counts, not in the next bubble and not in the row above or below. Ticks in two bubbles are two answers. Beside a filled bubble a tick counts only when it is large and about as dark as the fill. A speck, a dot or a small light dash beside a tick or another drawn mark does not count.
- **Erased answers.** What an eraser leaves is lighter, smeared or patchy. It does not count beside a real answer. In pencil, of two marks, one under 60% as dark as the other does not count either.
- **Ink that is no answer.** Ink between bubbles, the tail of a fill in the next bubble, and a long line through a row or through several rows belong to no answer. A shadow or a fold in the paper is not a mark.

> [!NOTE]
> **What CRATOR may still miss.** Some crosses are too small to be sure of:
>
> - a small X in pencil beside or above a bubble, or one in pen that touches the bubble,
> - an X inside a filled bubble, dark or pale, whose ends do not come out,
> - an X or a line with very short ends, above all when the student fills untidily.
>
> The crossed-out bubble then still counts and the answer has two letters, as before. The other way round, a bubble filled with lines far out on both sides can look crossed out beside a neat one. A small x in an empty bubble, or an X with a tick drawn over it, reads as a mark. A stray stroke that ends inside a bubble can be read as a mark there. A second bubble very close to the two-thirds limit can go either way.

Nothing is flagged for these questions: with **Intelligence** on, Results lists no *Multiple marks* or *Unclear marks* for them, and the answer is final. Each sheet is also read the standard way (as **Flag if strong**). To see every question with two marks yourself, turn **Intelligence** off in Results and choose **Multiple marks** (see [Intelligence](guide:results-intelligence)). The result files hold the reading the switch shows.

A code that is combined into one value (a roll number, a name, a date, or a paper type such as *BB*) is not read by these rules, because each position can hold only one character. A position with two marks is still listed. To stop such a code sending sheets to review, untick its **Flag unclear or double marks for review** (see [Several marks and blank answers](guide:drawer-field-flags)). A paper type that is not combined has a column for each answer and is read by the rules like a question: a crossed-out bubble does not count there either.

Batches read with CRATOR 2.6.3 or earlier keep the answers of the earlier rules until their sheets are read again. Then a crossed-out bubble still counted, and so did three or more lighter marks. See [An older batch still has the old answers](guide:troubleshooting-old-answers).

## Use defaults {#drawer-use-defaults}
<!-- keywords: use defaults, reset, restore defaults, default settings -->

Each panel has a **Use defaults** button. It is greyed out ("Already using the defaults") when nothing differs. On a read-only built-in template it is always greyed out, and its tooltip gives the reason: "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen."

| Panel | What it resets | What it keeps |
|---|---|---|
| Field | Used as, Several marks allowed, Flag when left blank (off), Flag unclear or double marks for review (on), Expected format (cleared), combining as the type sets it, and the values (for example A B C D) | Type, position, size, rows, columns and names |
| Zone | Flag sheets where the code cannot be read (on for barcode and QR), Flag when left blank (off, ICR boxes), Barcode type (Any common barcode), Characters (Digits 0-9), Flag unclear handwriting for review (on), Read with (**Offline** with **Kind of text** **Any text**, the same as a new zone) and one value named after the zone | Position, size, name and number of boxes |
| Template, Reading | Light marks back to Standard, Second mark back to Decide, and Unclear-mark sensitivity back to 10 | Everything else |

The reset is one step in the undo history: [[Ctrl+Z]] brings the old settings back.

> [!NOTE]
> On a handwriting zone, **Use defaults** puts back what a new zone gets: **Offline (on this computer)** with **Any text**. So it never switches a zone to AI. Only on a computer without the offline reader that has AI set up is the default (and what **Use defaults** sets) **AI (most accurate)**.

## Selecting items {#drawer-select}
<!-- keywords: select, selection, click, shift click, ctrl click, marquee, drag select, select all, deselect -->

With the **Select** tool ([[V]]):

| Action | Result |
|---|---|
| Click an item | Selects it. |
| [[Shift]]+click or [[Ctrl]]+click an item | Adds it to the selection, or removes it. |
| [[Shift]]+drag or [[Ctrl]]+drag an item | Moves the selection, with the item added to it first: [[Shift]] keeps the move straight across or down, [[Ctrl]] moves without snapping to smart guides. See [Moving and resizing](guide:drawer-move-resize). |
| Drag on empty space | Draws a selection box and selects every item it touches (except locked and hidden items). |
| [[Shift]]+drag or [[Ctrl]]+drag on empty space | Adds the touched items to the selection. |
| Click empty space | Clears the selection. |
| Click one item of a selected group (without dragging) | Selects just that item. |
| [[Ctrl+A]] | Selects all items except locked and hidden ones. |
| [[Esc]] | Back to Select if a drawing tool is active, otherwise clears the selection. |

You can also select in the layers list, see [The layers list](guide:drawer-layers). Locked items cannot be clicked on the sheet; select them in the layers list.

## Moving and resizing {#drawer-move-resize}
<!-- keywords: move, drag, resize, handles, nudge, arrow keys, straight line, shift drag -->

- **Move**: drag a selected item, with any tool. Dragging any item of a selection moves the whole selection; locked items in it stay where they are. Dragging an item that is not selected selects it and moves it alone.
- **Move straight**: hold [[Shift]] to keep the move horizontal or vertical.
- **Move without smart guides**: hold [[Ctrl]] (see [Smart guides](guide:drawer-smart-guides)).
- **Nudge**: arrow keys move the selection 1 px, [[Shift]]+arrow keys 10 px.
- **Resize**: when one unlocked item is selected, eight square handles appear around it. Drag a handle, with any tool (hold [[Alt]] to draw a new box there instead). For a bubble block, resizing changes the spacing between bubbles (rows, columns and bubble size stay the same); for a zone it changes the rectangle.

Bubble blocks cannot be moved or resized beyond the marker frame; zones cannot go beyond the shown scan (half a page around the frame at most).

Items cannot overlap: a move, resize, nudge, typed value or new box that would put two items over each other goes back, and CRATOR says which two ("Items cannot overlap"). Image crops and handwriting boxes are the exception: they may overlap anything, for example a photo crop over the whole header.

> [!TIP]
> [[Shift]] and [[Ctrl]] work whether you press them before or during the drag. On an item, a click with [[Shift]] or [[Ctrl]] held (the pointer moves less than about 3 screen pixels) adds the item to the selection or removes it; a drag with the key held moves the selection, and an item that was not selected joins it first.

### Smart guides {#drawer-smart-guides}
<!-- keywords: smart guides, snapping, magnet, guide lines, align while dragging, move freely, ctrl -->

While you move, resize or draw, edges and centres snap to the edges and centres of other visible items and of the frame, and a guide line shows what they lined up with. To move freely for a moment, hold [[Ctrl]] while dragging. To turn smart guides off, click the magnet button at the right of the options bar (**Smart guides on** / **Smart guides off**); CRATOR remembers the setting.

### Exact position with numbers {#drawer-exact-position}
<!-- keywords: x y w h, exact position, type coordinates, pixel position, options bar numbers -->

With one item selected, the options bar shows **X** (Left edge), **Y** (Top edge), **W** (Width) and **H** (Height) in page pixels. Type a value and press [[Enter]] (or click elsewhere); [[Esc]] puts the old value back; the up and down arrow keys change the value by 1 ([[Shift]]: 10). For a bubble block, **W** and **H** change the spacing between bubbles, like resizing. While the link button between **W** and **H** is on (the default), changing one changes the other in proportion; click it to change them separately. CRATOR remembers the setting.

## Align, distribute and match size {#drawer-arrange}
<!-- keywords: align, align left, align top, distribute, equal spacing, match width, match height, arrange -->

Select two or more items. The options bar and the **N items selected** panel offer:

| Command | Key | What it does |
|---|---|---|
| **Align left edges** | [[Alt+A]] | Moves the items so their left edges line up with the leftmost edge of the selection. |
| **Align horizontal centres** | [[Alt+H]] | Lines up their centres on one vertical line (the centre of the selection). |
| **Align right edges** | [[Alt+D]] | Lines up the right edges with the rightmost edge. |
| **Align top edges** | [[Alt+W]] | Lines up the top edges with the topmost edge. |
| **Align vertical centres** | [[Alt+V]] | Lines up their centres on one horizontal line. |
| **Align bottom edges** | [[Alt+S]] | Lines up the bottom edges with the lowest edge. |
| **Distribute horizontally** | [[Alt+Shift+H]] | Equal gaps between the items, left to right (three or more). |
| **Distribute vertically** | [[Alt+Shift+V]] | Equal gaps between the items, top to bottom (three or more). |
| **Match widths** | (panel only) | Gives every item the width of the first one selected. |
| **Match heights** | (panel only) | Gives every item the height of the first one selected. |

Locked items are not moved ("N locked items stay in place"). Matching the size of bubble blocks changes their spacing, like resizing. The panel also has **Lock all** / **Unlock all**, **Duplicate** and **Delete** (which says how many unlocked items it will delete). The Alt keys work on every keyboard layout.

![Five question blocks selected, with the align commands](shot:drawer-arrange)

## Copy, paste and duplicate {#drawer-copy-paste}
<!-- keywords: copy, paste, duplicate, ctrl+c, ctrl+v, ctrl+d, clone -->

- [[Ctrl+C]] copies the selected items, [[Ctrl+V]] pastes copies, [[Ctrl+D]] (or **Duplicate**) copies and pastes in one step.
- Copies are placed beside the originals: to the right if there is room, otherwise below. Each further paste of the same copy lands one step further along (the second paste twice as far, the third three times as far, or diagonally when there is no room), so repeated pastes never pile up on top of each other. [[Ctrl+D]] copies the current selection, which is the new copy after a duplicate, so pressing it again keeps stepping along too.
- Copied question blocks get the next free question numbers and a matching name, for example a copy of "Questions 41-50" on a 50-question template becomes "Questions 51-60" with Q51-Q60.
- Other copies get " copy" added to the name (zones get "_copy", automatically named zones are simply renumbered). Copies are never locked.
- The copy is kept only inside this drawer while it is open; it cannot be pasted into another template or another program.

## Lock in place and hide {#drawer-lock-hide}
<!-- keywords: lock, unlock, lock in place, ctrl+/, hide, show, eye, show all, click through -->

**Lock in place** ([[Ctrl+/]], the lock button in the options bar, the field or zone panel, or the layers list) keeps an item from being moved, resized or deleted by accident. A locked item:

- looks faded, and clicks on the sheet pass through it to the items beneath, so you can work on a zone that lies over a locked block,
- is skipped by the selection box and by [[Ctrl+A]], and arrow keys do not move it,
- can still be selected in the layers list; its panel says "Locked in place: it cannot be moved, resized or deleted." with an **Unlock** button. Name, type and values can still be changed,
- stays locked after saving and when you open the template again.

Pressing [[Del]] on locked items says "This item is locked - Unlock first to delete (Ctrl+/)." When a selection mixes locked and unlocked items, only the unlocked ones are deleted.

**Hide on the page** (the eye button in the options bar or the layers list) hides an item from the sheet while you edit, for example to see the printed sheet under a block. "Only while editing: hidden items are still read and saved." Hidden items are not snapped to and not selected by the selection box or [[Ctrl+A]]. **Show all** at the top of the layers list shows everything again. Hiding is forgotten when you leave the drawer.

## The layers list {#drawer-layers}
<!-- keywords: layers, layers list, list of fields, reading order, find item, zoom to item, column order, reorder layers, drag layers, result columns order, sort top to bottom, alt up, alt down, columns button, rename column, column title, file path column, error column, leave out column, column left out, tick columns -->

The **Layers** panel lists every field and zone (with the count beside the title). **The result files (CSV, Excel, Access) list the columns in the order of this list**, and the line under the title says so. Each row shows the icon of the kind, the name and a detail (for example "Q11 to Q20", "Roll No · 6 columns" or "ICR boxes"), and two toggles: lock and eye.

**The order of the list, and of the result columns:**

- **Page order** (a new template): top to bottom, then left to right. Move an item on the sheet and its columns move with it. The line says "The result files list the columns in this order. Drag a layer by its handle to move its columns."
- **Your order**: point at a row and drag it by its handle (⠿, at the left of the row) to another place, or select items and press [[Alt+↑]] or [[Alt+↓]] to move them one place up or down. Dragging a row that is part of a selection moves the whole selection. The line then says "The result files list the columns in this order, as you arranged it. New items join the bottom." Items added later (drawn, pasted or found by **Auto-detect**) join the bottom of the list, and **Sort top to bottom** puts the list back in page order. Save the template to keep the order; [[Ctrl+Z]] undoes a move.
- **A column order saved for the template**, with **Columns** here or **Column order** on the Results screen (see [Column order](guide:results-column-order)): the line says "The result files use a column order saved for this template." with **Follow this list**, which goes back to the list's own order. The list is arranged in the same order (each layer where its first column is), and moving a layer moves its columns in that order as a block.

**Columns** (at the top of the panel) opens **Column order** for this template, the same dialog as on the Results screen: every result column in order, CRATOR's own too (`File`, `Error`, `Status`, `Review Notes`, `Folder`, `File Path`, `Handwriting To Check`), to drag, move with the arrows or tick and move together, to give another title in the files, and to leave out of the files (the eye). **Apply** changes the template (the Layers follow) and **Save** keeps it; the next batches come out that way. A new title changes only the header of the result files: inside CRATOR the column keeps its name. Built-in templates are read-only (**Columns** is greyed out).

A layer's columns stay together and in their own order: a block of questions writes Q1, Q2 … in order wherever the block is in the list, and a handwriting box with several values writes them in the order of its values. A combined column (one column made from several blocks) comes where its first block is.

The ⓘ button at the end of the line opens **How the result columns are arranged**: this template's result columns as the files will list them, numbered, under their titles (each layer's columns, for example *10–19 F001 … F010 (10)* for a block of ten questions, and CRATOR's own, **File**, **Error**, **Status**, **Review Notes**, **Folder** and **File Path**, marked *added by CRATOR*, where they stand; a renamed column says what it was, a column left out says *left out of the files*), how to change the order, and **Column order…**.

| Action | Result |
|---|---|
| Click a row | Selects the item. |
| [[Shift]]+click a row | Selects every row between the last clicked row and this one. |
| [[Ctrl]]+click a row | Adds the item to the selection, or removes it. |
| Double-click a row | Zooms the sheet to the item. |
| Hover over a row | Highlights the item on the sheet. |
| Drag a row by its handle (⠿) | Moves it (or the selection it is part of) in the list, and its columns in the result files. |
| [[Alt+↑]] / [[Alt+↓]] | Moves the selected items one place up / down the list. |
| Lock toggle | Locks or unlocks the item. |
| Eye toggle | Hides or shows the item on the page. |

When you select an item on the sheet, the list scrolls to its row. An empty list says "Pick a tool on the left and drag a box over the sheet, or use Auto-detect."

![The layers list with one locked and one hidden item](shot:drawer-layers)

## Undo and redo {#drawer-undo}
<!-- keywords: undo, redo, ctrl+z, ctrl+y, history, mistake -->

- **Undo**: [[Ctrl+Z]] or the curved left arrow in the top bar.
- **Redo**: [[Ctrl+Shift+Z]], [[Ctrl+Y]] or the curved right arrow.

Every change is one step, up to about 100 steps. Typing in one box without long pauses counts as one step, and so do quick arrow-key nudges of the same items. A click that changes nothing is not a step. Undoing back to the last saved state shows **Saved** again. The history is cleared when you leave the drawer, and once more at the first save of a new drawing.

## Zoom and moving around the sheet {#drawer-zoom}
<!-- keywords: zoom, pan, scroll, mouse wheel, ctrl wheel, pinch, zoom steps, zoom levels, smooth zoom, space drag, fit, 100%, actual size, move around -->

| Action | How |
|---|---|
| Scroll up and down | Mouse wheel |
| Scroll sideways | [[Shift]]+mouse wheel |
| Zoom at the pointer | [[Ctrl]]+mouse wheel (each notch about 10 %), or pinch on a trackpad (the sheet follows your fingers) |
| Zoom in / out | [[Ctrl+=]] / [[Ctrl+-]], or the buttons in the status bar: one step through the zoom levels |
| Fit the sheet | [[Ctrl+0]]: the whole frame and the scan around it |
| Actual size (100%) | [[Shift+0]] or [[Ctrl+1]], or click the percentage |
| Drag the sheet | Hold [[Space]] and drag, drag with the middle mouse button, or use the **Hand** tool ([[H]]) |
| Zoom to one item | Double-click its row in the layers list |

Zoom ranges from 5% to 800%. The point under the mouse pointer stays where it is while you zoom with the wheel or a pinch, and the steps of [[Ctrl+=]] / [[Ctrl+-]] and the buttons go through 5, 7, 10, 12, 15, 20, 25, 33, 40, 50, 60, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 350, 400, 500, 600 and 800 % (from a zoom in between, for example after **Fit the sheet**, the first step goes to the next level at least 6 % away). The designer zooms the same way, with its own range (16 % to about 1,060 %).

## Testing the template on sheets {#drawer-test}
<!-- keywords: test, test in drawer, sample sheets, check before saving -->

Click **Test** in the top bar (available when the template is valid). The test dialog reads a few real sheets with your current drawing, saved or not, exactly as a full run would. How to use it is described in [Testing a template on sample sheets](guide:templates-test).

In the drawer the dialog has no **Calibrate** bar. To calibrate, save the template and use **Test on sample sheets** from the Templates screen or the test on the Process screen.

> [!TIP]
> Test with filled sheets from the real batch, not only the sheet you drew on. A template that reads its own scan perfectly can still be off on sheets from another scanner.

## Saving {#drawer-save}
<!-- keywords: save, ctrl+s, save template, template saved, not saved -->

Click **Save** or press [[Ctrl+S]] (it works even while you are typing in a box). Save is available when the template is valid and not read-only.

- The first save of a new drawing creates the template in My templates (badge **Drawn**) and shows "Template saved". From then on you are editing that template; the undo history starts fresh at that point.
- Before saving, CRATOR checks the template with the real reading engine, so a saved template always runs. If the check fails you see "Not saved" with the reason, and nothing is changed.
- Automatically named zones are renumbered by position when you save.
- The output columns follow the order in which the bubble blocks were added, followed by the zones.

Nothing is saved until you click **Save**. The uploaded scan of a new drawing is kept for three days; after that (when CRATOR restarts) saving a drawing that was never saved shows "This draft has expired. Upload the sheet again."

### Unsaved changes and leaving the drawer {#drawer-unsaved}
<!-- keywords: unsaved, leave without saving, lose changes, close, back, stay -->

The badge next to the name shows **Unsaved** while the drawing differs from the last save, and **Saved** otherwise. If you leave with unsaved work, with the back arrow, the sidebar or the browser's back button, CRATOR asks "Leave without saving? - Your changes to this template will be lost." Click **Stay** to go back, or **Leave** to discard the changes. Closing the window also asks first.

### What makes a template invalid {#drawer-validation}
<!-- keywords: invalid, red message, error, fix this before saving, labels used twice, used twice, outside the page -->

CRATOR checks the template while you work. While it has a problem, the red message in the top bar says what is wrong, and **Test** and **Save** are disabled. Common messages:

| Message | Fix |
|---|---|
| Output column '...' is used twice; rename one field or zone | Two fields or zones produce a column with the same name. Rename one. |
| Bubble labels used twice: Q11, Q12 ... | Two question blocks use the same numbers. Change **Start** of one block. |
| Field '...': 3 labels given for 2 fields | You typed a different number of **Column names** than the block has answers. Give exactly one name per answer, separated by commas. (Rows, Columns and Snap to bubbles keep the names in step by themselves.) |
| Field '...' has 5 values but only 4 bubbles per field | More values than bubbles. Fix **Values** or the grid. |
| Field '...' extends outside the page | A bubble block reaches beyond the frame. Move it or make it smaller. |
| Zone '...' extends too far outside the page | A zone reaches more than half a page beyond the frame. |
| ... label '...' must not contain '.' | Remove the dot from the name. |
| '...' validation pattern is invalid | Fix **Expected format**. |
| Zone '...' is read offline, which reads one value per box: draw a box for each value, or read this zone with AI | An offline handwriting zone has several values. Draw one zone per value, or set the zone to **AI (most accurate)**. |
| The box of '...' must lie inside the zone '...' | A value's own box reaches outside its handwriting zone (see [Several values: a box for each value](guide:drawer-value-boxes)). Make the zone larger, or redraw the value's box. |

## Editing an existing template {#drawer-edit-existing}
<!-- keywords: edit template, open template, reference image, no reference image, built-in read-only -->

Open **Templates**, click **⋯** on the card and choose **Edit**. The drawer opens with the template's saved picture of the sheet (and the scan around the frame, when it has one). Everything in this chapter applies; the template keeps its alignment.

- Built-in templates open read-only (**Built-in · read-only**): you can look, select, hide items while you look, and test, but not change anything. Every panel starts with the note "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen." and all its controls are greyed out, including **Use defaults** and the lock toggles in the layers list (their tooltip gives the same reason); the drawing tools, **Auto-detect** and **Save** are greyed out too, and the hint about nudging with the arrow keys is not shown. Use **Copy and edit** on the Templates screen instead: CRATOR asks first ("Built-in templates are read-only" - **Make a copy and edit**), then opens an editable copy named like `Name (copy)` (a second copy is `Name (copy 2)`).
- A template without a reference image (for example one imported as a `template.json` alone, or from an older program) shows "This template has no reference image" with **Add a sheet…**: add a scan of the sheet to see the fields on it (see [The sheet under the template](guide:drawer-sheet)). Until then, select items in the layers list and use the number boxes; Auto-detect is not available.

## The sheet under the template {#drawer-sheet}
<!-- keywords: change sheet, add sheet, reference sheet, reference image, picture of the sheet, another scan, imported template, put back the saved sheet, no reference image -->

A saved template keeps a picture of its sheet: the scan it was drawn on, lined up. The drawer shows it under the fields, **Auto-detect** and snapping look at it, and when CRATOR reads a batch it compares a sheet whose corner marks look unusual with it (to accept, flag or refuse that sheet). **Change sheet** in the top bar (**Add sheet** when the template has none, and **Add a sheet…** in the empty drawer) shows another scan of the sheet instead, for example a cleaner one, or one for a template imported without its picture.

1. Click **Change sheet** and pick a scan of the same sheet design: JPG, PNG, TIFF, BMP, WEBP or PDF (its first page).
2. CRATOR lines it up with the template itself, exactly as it lines up every sheet it reads (the same corner marks or page edges). The fields, the reading settings and the marker image do not change.
3. The new sheet appears under the fields with a note **New sheet, not saved yet**, and the template shows **Unsaved**. Check that the fields sit on the bubbles.
4. **Save** keeps it. **Put back the saved sheet** shows the old one again; leaving without saving also keeps the old one (CRATOR asks first).

The note says how the new sheet lines up with the template's current picture:

| Note | Meaning |
|---|---|
| "It lines up with the template's current picture (88%)." | Another scan of the same sheet (60% or more of the picture's print is found on it). |
| "It lines up with only 45% of the template's current picture: check that the fields sit on the bubbles." | A warning: look closely before saving. |
| "... so it looks like another sheet design" | Below 38%. **Save** asks first: **Save with this sheet?** Save only if the fields sit on the bubbles; otherwise click **Put back the saved sheet**. |
| "The template had no picture to compare it with" | Nothing to compare: check that the fields sit on the bubbles. |

A scan the template cannot line up at all is refused with the reason, for example "This template could not line up the sheet ... Use a scan of the same sheet design, upright, with its corner marks (or its page edges) clearly visible." **Change sheet** is not offered for a designed template (the designer shows its design) and is greyed out for a built-in one.

## Keyboard shortcuts {#drawer-shortcuts}
<!-- keywords: keyboard shortcuts, keys, hotkeys, shortcut list, question mark, ? -->

Press [[?]] or click the keyboard button in the options bar to open the **Keyboard shortcuts** sheet ("Press ? any time to open this list."). Shortcuts do not work while you type in a box (except [[Ctrl+S]]) or while a dialog is open. [[F1]] opens this chapter of the guide in a new browser tab, so your drawing stays open. All of CRATOR's shortcuts are collected in [Keyboard shortcuts](guide:shortcuts-drawer-tools).

![The keyboard shortcuts sheet](shot:drawer-shortcuts)

| Group | Keys |
|---|---|
| Tools | [[V]] Select, [[H]] Hand (or hold [[Space]]), [[M]] Questions, [[R]] Roll / ID, [[N]] Name grid, [[D]] Date, [[C]] Choice, [[X]] Matrix, [[U]] Numeric, [[F]] True / False, [[B]] Barcode, [[Q]] QR code, [[K]] ICR boxes, [[W]] Handwriting, [[G]] Image crop, [[Esc]] back to Select or clear the selection |
| Selection | [[Shift]]+click or [[Ctrl]]+click add or remove, drag on empty space to select an area, [[Ctrl+A]] select all (except locked and hidden), arrow keys nudge 1 px, [[Shift]]+arrow keys nudge 10 px, [[Shift]]+drag moves straight across or down, [[Ctrl]]+drag moves without snapping to guides |
| Edit | [[Ctrl+Z]] undo, [[Ctrl+Shift+Z]] or [[Ctrl+Y]] redo, [[Ctrl+C]] copy, [[Ctrl+V]] paste, [[Ctrl+D]] duplicate, [[Del]] delete, [[Ctrl+/]] lock or unlock, [[Ctrl+S]] save |
| Arrange | [[Alt+A]] [[Alt+H]] [[Alt+D]] align left, centre, right; [[Alt+W]] [[Alt+V]] [[Alt+S]] align top, middle, bottom; [[Alt+Shift+H]] [[Alt+Shift+V]] distribute; [[Alt+↑]] [[Alt+↓]] move up or down the Layers list (and the result columns) |
| View | [[Ctrl+=]] zoom in, [[Ctrl+-]] zoom out, [[Ctrl+0]] fit, [[Shift+0]] or [[Ctrl+1]] 100%, [[Ctrl]]+wheel zoom at the pointer, wheel or [[Space]]+drag move around, [[?]] this list, [[F1]] this guide chapter in a new browser tab |

## Worked example: a 50-question sheet with roll number, paper type and name {#drawer-example}
<!-- keywords: example, tutorial, step by step, walkthrough, how to make a template, first template, 50 questions, roll number, paper type, name box -->

The sheet: four corner markers; 50 questions in five columns of ten, options A B C D; a roll number grid of 6 digit columns (0-9 down each column); a paper type box with two columns of A B C D where the student marks the same letter twice; and a box where the student writes their name. The goal: one row per student with `Q1` to `Q50`, the roll number, the paper type (AA, BB, CC or DD) and the name.

### 1. Scan and upload {#drawer-example-upload}
<!-- keywords: example scan, example upload -->

1. Scan one sheet (blank or filled) at 200 to 300 dpi as JPG or PDF. Make sure all four corner markers are on the scan.
2. Open **Templates** > **New template** > **Draw on a scanned template**, and click **Choose file**.
3. Leave **Alignment** on **Corner markers**. Check that the **Aligned frame** picture shows the sheet straight, from marker to marker.
4. Click **Start drawing**.

### 2. Let auto-detect do the bubble blocks {#drawer-example-autodetect}
<!-- keywords: example auto-detect -->

1. Click **Auto-detect**.
2. Look at the layers list. You should see five blocks "Questions 1-10" to "Questions 41-50", a block called "ID" (the roll number) and one or more blocks for the paper type box.
3. Click each question block and check the summary: Q1 to Q10, Q11 to Q20 and so on. If a block has the wrong numbers, change **Start**.
4. Delete anything you do not need (for example a decorative grid that was picked up): select it and press [[Del]].

> [!TIP]
> No auto-detect? Draw the blocks yourself: press [[M]] and drag a box around each column of ten questions, in question order; numbering continues by itself. Then press [[R]] and drag one box around the whole roll number grid.

### 3. Set up the roll number {#drawer-example-roll}
<!-- keywords: example roll number -->

1. Select the "ID" block (or the "Roll No" block if you drew it with [[R]]). Its type is **Roll / ID number**, **Used as** is **Student ID**, and the summary says "6 columns".
2. Change **Field name** to `Roll No`. For a combined field this is also the column name.
3. Under **Output**, type `^\d{6}$` in **Expected format (optional)**, so a roll number that is not exactly six digits is flagged.
4. Tick **Flag when left blank**, so a sheet without a roll number goes to review.

### 4. Set up the paper type {#drawer-example-paper-type}
<!-- keywords: example paper type -->

1. If auto-detect added the paper type as two separate blocks (one per column, for example "Choice" and "Choice 2"), select both ([[Ctrl]]+click in the layers list) and press [[Del]]. Then press [[C]] and drag one box around both columns. (If it came in as one block of 2 columns × 4 bubbles, just select it.) Until the next step, such a block writes one column per answer (`Choice_1`, `Choice_2`).
2. Click **Paper type / set (AA, BB …)**. The block becomes `Paper_Type`: **Single choice**, **Answer-key set**, each column read down, **Combine into one value** on.
3. Tick **Flag when left blank**.
4. If auto-detect had taken the paper type box for a **True / False** question block, it also gave it question numbers, so the real question blocks may now start at Q5 instead of Q1. Select each question block again and set **Start** to 1, 11, 21, 31 and 41.

### 5. Add the name box {#drawer-example-name}
<!-- keywords: example name, example handwriting -->

1. Press [[W]] (Handwriting) and drag a box over the area where the name is written. It appears as `handwriting_1`, read **Offline** (free, on this computer) with **Kind of text** **Any text**.
2. Change **Name** to `Student_Name`.
3. Set **Kind of text** to **Name (letters)**. (With AI set up, you could choose **AI (most accurate)** under **Read with** instead; it is then read with AI when sheets are processed, one request per sheet, unless **Without AI** is chosen on the Process screen.)
4. Leave **Flag unclear handwriting for review** on.

The top bar now shows "50 questions · 53 columns": 50 questions plus `Roll No`, `Paper_Type` and `Student_Name` (more if you kept barcodes or box rows that auto-detect found).

### 6. Test, name and save {#drawer-example-save}
<!-- keywords: example test, example save -->

1. Click **Test**, click **Browse**, choose a folder with a few filled sheets and click **Run test**. Click through the sheets: the answers, the roll number, `BB`-style paper types and the names should be right. Click a value to zoom to it on the sheet.
2. Click empty space on the sheet and type a clear **Template name**, for example "Class 10 unit test (50 Q)", and a **Description**.
3. Press [[Ctrl+S]]. You see "Template saved".

### 7. Use it {#drawer-example-use}
<!-- keywords: example use template, answer keys per set -->

1. Go back to **Templates** and click the new card: it is marked **In use** and the Process screen opens.
2. Optional: before a big batch, use **⋯** > **Test on sample sheets** on the card to [calibrate](guide:templates-calibrate) with sheets from the real batch.
3. After processing, open [Evaluate](app:evaluate): because `Paper_Type` is an answer-key set, you can enter one answer key per set (AA, BB, CC, DD). See [Sets](guide:evaluate-sets).

## Troubleshooting {#drawer-troubleshooting}
<!-- keywords: drawer problems, help, error, not working -->

### "Could not find four corner markers" {#drawer-trouble-markers}
<!-- keywords: could not find four corner markers, markers not found, alignment failed -->

- Make sure all four marks are on the scan and not cut off, covered or folded.
- For a phone photo choose **Photo with markers**; for a sheet without corner marks choose **Page edges** or **Already aligned**.
- A straighter, flatter scan helps. Messages such as "the OMR engine finds a different mark at corner(s) ..." mean the scan is too rotated or skewed, or another dark mark near a corner looks like a marker.
- If the template works but some scans fail during processing, see [Alignment markers not found](guide:troubleshooting-markers).

### The grid does not sit on the bubbles {#drawer-trouble-grid}
<!-- keywords: circles do not line up, grid off, wrong rows, wrong columns, spacing -->

- Check **Rows** and **Columns** first, then move the block onto the bubbles and click **Snap to bubbles**.
- Fine-tune with **Column spacing** and **Row spacing**, or drag a corner handle (resizing changes the spacing).
- Draw the box around the whole block; rows outside your box are not included.

### "Bubbles not detected" or "Check this block" {#drawer-trouble-detect}
<!-- keywords: bubbles not detected, check this block, detection unsure -->

Faint or unusual bubbles (letters in brackets, very light print) can defeat detection. A default grid is placed; set rows and columns, then adjust spacing until every circle sits on a printed bubble. Test the template on filled sheets afterwards.

### The paper type comes out as two columns {#drawer-trouble-paper-type}
<!-- keywords: paper type two columns, Choice_1 Choice_2, separate values -->

Use the quick setup **Paper type / set (AA, BB …)** on a block that covers both columns, see [Paper type / set quick setup](guide:drawer-paper-type). If the columns were detected as two separate blocks, delete them and draw one box around both with **Choice** ([[C]]).

### A barcode is not read {#drawer-trouble-barcode}
<!-- keywords: barcode not read, no code read here yet, nothing to read here, code not read -->

"No code read here yet" is normal on a blank sheet without a printed code. Otherwise make the zone a little larger than the code, with some white space around it, and click **Read code**. Setting the exact **Barcode type** helps **Read code** and processing alike (both use it), because similar barcode types can no longer be confused; a **Code 39 Extended** value such as `Qa-x` is then shown as such, not as its raw `Q+A-+X` pairs. Very small or blurry codes need a better scan.

### Test or Save is disabled {#drawer-trouble-disabled}
<!-- keywords: save disabled, test disabled, cannot save, greyed out -->

The template has a problem; read the red message in the top bar and see [What makes a template invalid](guide:drawer-validation). Built-in templates are read-only and cannot be saved; use **Copy and edit**.

### Keys do nothing {#drawer-trouble-keys}
<!-- keywords: shortcuts not working, keys not working -->

Click on the sheet first: shortcuts are ignored while the cursor is in a text or number box, and while a dialog is open.
