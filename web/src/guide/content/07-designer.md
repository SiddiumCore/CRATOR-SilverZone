---
id: designer
title: Sheet designer
icon: Palette
summary: Design a printable answer sheet from a blank page or a starter, with every element, option, check and shortcut explained, then save it as a template that is ready to process.
keywords: [designer, sheet designer, design a sheet, new sheet, create answer sheet, bubble sheet, OMR sheet, layout, canvas, editor, starter, preset, printable template]
---

## What the sheet designer is for {#designer-overview}
<!-- keywords: design, create, new answer sheet, from scratch, printable -->

The sheet designer builds a new answer sheet on screen: corner markers, a roll number grid, question blocks, barcodes, write-in boxes, a logo and any text you need. When you save, CRATOR turns the design into a normal template, so the sheets you print can be scanned, processed, reviewed and graded like any other template, with no drawing step.

Use the designer when:

- you do not have a sheet yet, or you want a cleaner one than the sheet you use today;
- you want sheets that carry a barcode, a QR code or a serial number;
- you want sheets printed for each candidate, with the roll number already filled in (see [Print sheets](guide:printing-overview)).

If you already have printed sheets from somewhere else, draw a template on a scan of that sheet instead (**New template** > **Draw on a scanned template** on the Templates screen). The designer is only for sheets that CRATOR prints itself.

> [!NOTE]
> Everything in the designer is measured in millimetres from the top-left corner of the paper. What you see on the canvas is drawn from the same geometry that the print engine and the scanner use, so a bubble prints exactly where the template expects it.

## Open the designer {#designer-open}
<!-- keywords: new template, design a new template, open designer, start, edit design -->

There are several ways in:

| From | What to do | What opens |
|---|---|---|
| Templates screen | Click **New template** > **Design a new template**. | The start screen (blank page or a starter). |
| Templates screen, a designed template | Open the card menu (**...**) and click **Edit**. | The designer with that template. |
| Templates screen, a built-in starter | Card menu > **Copy and edit**. CRATOR asks first ("Built-in templates are read-only" - **Make a copy and edit**), then makes an editable copy named like `Quick test - 50 questions (copy)` (a second copy gets `(copy 2)`). | The designer with the copy. |
| Print screen | Click **Edit design** at the top right. | The designer with the template being printed. |

Templates that were drawn on a scan open in the template drawer instead, because they have no printable artwork.

### Start screen: blank page or starter {#designer-start}
<!-- keywords: starter, preset, blank A4, quick test, standard exam, JEE, survey -->

The start screen, **Design a new template**, offers a blank page and four polished starters. Everything in a starter stays editable. Saving always makes it one of your own templates.

![The start screen with the blank sheet card and the four starter cards](shot:designer-start)

| Card | What you get |
|---|---|
| **Blank A4 sheet** (button **Start blank**) | Corner markers only. Add exactly the blocks you need. The empty page shows a card ("An empty page") with **Add roll number** and **Add questions** to get going. |
| **Quick test · 50 questions** | 6-digit roll number grid, 50 questions (A-D) in 3 blocks, name / class / date write-in lines, instructions with a marking guide and a signature box. |
| **Standard exam · 100 questions** | Logo area, 8-digit roll number with write-in boxes, 20-letter name grid, set code A-D, 100 questions in 4 blocks, a Code 128 barcode fed from the `Roll` column and a signature box. |
| **JEE pattern** | Pre-printed roll number (filled from a list when printing), set code, 60 multiple-choice questions, 10 signed numerical answers with a decimal point, 2 matrix-match questions and a serial-number QR code. |
| **Survey · 20 statements** | A4 landscape survey: 20 statements rated 1-5, gender, age group, visit date, a serial Code 39 form number and a comments box. |

Click **Use this starter** (anywhere on the card) to open it. The arrow button at the top left (**Back to templates**) returns to the Templates screen.

The handwriting boxes of the starters (the name, class and date lines of **Quick test** and the comments box of **Survey**) are set to **AI (most accurate)**. Each holds one value: they are read with AI once AI is set up, and until then (or with **Without AI** on the Process screen) on this computer, as any text. To give a box a **Kind of text** for offline reading (for example digits for a date), select it and switch **Read with** to **Offline (on this computer)** on its Data tab before you save.

> [!TIP]
> Starting from the starter closest to your paper is usually faster than starting blank: the spacing and sizes are already tuned for reliable reading.

## A quick tour of the editor {#designer-tour}
<!-- keywords: editor layout, screen parts, top bar, rail, canvas, inspector, properties panel -->

![The designer with a starter open: element rail on the left, the page in the middle, properties and layers on the right](shot:designer-editor)

| Area | Where | What it holds |
|---|---|---|
| Top bar | Top | Back arrow, sheet name, save state, guide link (**?**), the issues button, **Undo** / **Redo**, **Exact preview**, **Preview PDF**, **Print**, **Save**. |
| Options bar | Under the top bar | Position and size of the selection, arrange buttons, lock / hide / order / duplicate / delete, and the view switches (smart guides, margin and marker guides, keyboard shortcuts). |
| Element rail | Left | Every element you can add, in five groups. |
| Canvas | Middle | The page, its corner markers and your elements. |
| Status bar | Under the canvas | Pointer position in mm, a hint for what you can do next, and the zoom controls. |
| Properties | Right, top | Settings of the selected element, or of the page when nothing is selected. |
| Layers / Issues | Right, bottom | The list of elements, and the list of problems found on the sheet. Drag the divider between properties and layers to change their heights; CRATOR remembers it. |

### Top bar {#designer-topbar}
<!-- keywords: sheet name, rename, unsaved, saved, new badge, starter badge, status pill -->

| Control | What it does |
|---|---|
| Back arrow (**Back to templates**) | Returns to the Templates screen. If you have unsaved changes, CRATOR asks **Leave without saving?** with **Leave** and **Keep editing**. |
| Sheet name | Click to rename (up to 120 characters). The name is shown in the template library. If you empty it, the previous name comes back. |
| **Unsaved** / **Saved** / **New** badge | **Unsaved**: there are changes since the last save. **Saved**: everything is saved. **New**: never saved yet. |
| **Starter · saving makes your own copy** | Shown when you opened a starter or a built-in template. Saving creates a new template; the original stays unchanged. |
| **?** (**Guide: Sheet designer**) | Opens this chapter in a new browser tab, so your unsaved sheet stays open. [[F1]] does the same. |
| Issues button | Shows **No issues**, **N warnings**, **N errors** or **Needs a fix**. Click it to open the Issues list. See [Issues](guide:designer-issues). |
| **Undo** / **Redo** | Step back or forward through your edits ([[Ctrl+Z]], [[Ctrl+Shift+Z]] or [[Ctrl+Y]]). |
| **Exact preview** (scan icon) | Shows the page drawn by the print engine, exactly as it prints. Press [[Esc]] or click **Back to editing** to return. |
| **Preview PDF** | Opens the print PDF of this sheet in a new browser tab. |
| **Print** | Shown once the sheet has been saved. Opens the Print screen. If there are unsaved changes, CRATOR asks **Save before printing?** and saves first (**Save and print**). |
| **Save** | Saves the sheet as a template ([[Ctrl+S]]). See [Save the sheet](guide:designer-save). |

### Options bar {#designer-options-bar}
<!-- keywords: options bar, position fields, X Y W H, smart guides button, ruler, guides, keyboard button -->

The options bar changes with the selection:

- **Nothing selected**: shows **Select** and the hint "Click an element to select it · Shift or Ctrl+click to add · drag on empty paper to select an area · Space+drag to move around".
- **One element**: its icon and name, then its position and size in millimetres: **X** (left edge) and **Y** (top edge), plus **W** and **H** for elements you size yourself, **Size** for a QR code, or **X1**, **Y1**, **X2**, **Y2** for a line. Bubble blocks and ICR boxes show **W** and **H** greyed out ("set by the content"), because their size comes from the questions, options, boxes and spacing. **H** is measured without the heading band. Each field has small up and down arrows, like every number field (see [Number and text boxes](guide:designer-fields)). When a typed value would take the element outside the corner markers, the nearest allowed value is used and "Kept inside the corner markers" appears beside the fields. A locked element shows "Locked in place · unlock to move or resize" instead of the fields.
- **Several elements**: "N selected" (and how many are locked), the six align buttons, **Distribute horizontally**, **Distribute vertically**, **Match widths** and **Match heights**. See [Align, distribute and match size](guide:designer-align).

For any selection the bar also has **Lock in place** / **Unlock**, **Hide on the page** / **Show on the page**, **Bring to front**, **Send to back**, **Duplicate** and **Delete** (**Unlock to delete** when everything selected is locked).

At the right end, always:

| Button | What it does |
|---|---|
| Magnet (**Smart guides on** / **Smart guides off**) | Snaps edges and centres to other elements, the margin and the marker frame while you move and resize. Hold [[Ctrl]] or [[Alt]] to move freely. Elements always stay inside the corner markers. See [Smart guides](guide:designer-guides). |
| Ruler (**Margin and marker guides shown** / **hidden**) | Shows or hides the printable margin, the frame between the corner markers (bubbles and codes stay inside it), the clear squares around the markers, and a light shade over the paper outside the markers' outer edges. |
| Keyboard (**Keyboard shortcuts**) | Opens the list of shortcuts (also [[?]]). |

### Status bar and zoom {#designer-status-bar}
<!-- keywords: zoom percentage, 100%, fit page, pointer position, mm readout -->

- Left: the pointer position on the paper (for example `X 42.5  Y 118.0 mm`). When the pointer is off the page it shows the paper, for example `A4 · 210 × 297 mm`.
- Middle: a hint. With nothing selected it counts the elements (and hidden ones) and reminds you that [[?]] lists the shortcuts; with a selection it shows "N selected · arrows nudge 0.5 mm (Shift 5 mm)"; in the exact preview "Exact print preview · Esc to edit".
- Right: **Zoom out**, the zoom percentage box, **Zoom in**, **Fit the page** and **100%** (**Actual size (100%)**: one millimetre on paper is one millimetre on a 96 dpi screen). Type a percentage in the box and press [[Enter]]; [[↑]] and [[↓]] in the box zoom in and out one level. Zoom goes from 16 % to about 1,060 %.

## Page settings {#designer-page}
<!-- keywords: page, paper, page settings, nothing selected -->

Click empty canvas (or press [[Esc]]) so that nothing is selected. The properties panel then shows **Page**, with four sections. Each of the first three has its own **Use defaults** button.

![Page settings in the properties panel: Paper, Corner markers, Look and Description](shot:designer-page-settings)

### Paper size, orientation and margin {#designer-paper}
<!-- keywords: A4, A5, Letter, Legal, custom size, landscape, portrait, margin, printable margin -->

| Setting | Choices and limits | Default |
|---|---|---|
| **Size** | **A4 · 210 × 297**, **A5 · 148 × 210**, **Letter · 215.9 × 279.4**, **Legal · 215.9 × 355.6**, or **Custom size**. | A4 |
| **W** / **H** (custom size only) | 50 to 1200 mm each. | the current size |
| **Orientation** | **Portrait** or **Landscape**. | Portrait |
| **Margin** | 0 to 50 mm. The printable margin, drawn as a thin dashed rectangle. | 6 mm |

Most printers cannot print the outer 4-6 mm of the paper. An element that crosses the margin gets a warning; an element that crosses the paper edge gets an error. **Use defaults** in this section puts back A4, portrait and a 6 mm margin.

> [!WARNING]
> Changing the paper size or orientation moves the corner markers with the page edges. Changes to the page or the markers never move an element by itself: elements keep their positions, so some may end up outside the marker area. Check the Issues list after such a change and use **Move inside the markers** (or **Move all inside**) where it is offered.

### Corner markers {#designer-markers}
<!-- keywords: markers, corner markers, targets, alignment, marker size, inset, clear space, 3 mm, 6 mm -->

The four round targets in the corners are the corner markers. When a sheet is scanned, CRATOR finds the four markers and straightens the scan with them, so a sheet that went through the scanner slightly rotated, shifted or stretched is still read exactly. Without four clean markers a sheet cannot be read.

| Setting | Limits | Default |
|---|---|---|
| **Size** | 6 to 30 mm (the diameter of the target). | 9 mm |
| **Inset** | 0 to 60 mm from the paper edge to the outer edge of the marker. | 6 mm |

Rules that keep markers readable:

- Markers cannot be smaller than 6 mm (the tooltip of **Size**: "6 mm or more: smaller markers are hard to find on scans."). Larger markers are found more reliably on poor scans.
- Typing a size below 6 mm (for example `5`) puts back 6 mm, with the note "At least 6 mm: smaller markers are hard to find on scans". The down arrow stops at 6 mm.
- An older design with smaller markers still opens. The Issues list shows the error "Corner markers must be at least 6 mm (now N mm); smaller ones are hard to find on scans", so the design cannot be saved until you raise **Size** to 6 mm or more. The template saved earlier still prints, so new copies keep matching the sheets already in use; the print check only warns "Corner markers are smaller than 6 mm; they may be hard to find on poor scans" (see [Check](guide:printing-check)).
- An inset below 4 mm gets a warning: printers may cut the marker off.
- Markers must stay near the corners: CRATOR looks for each one within a fifth of the page height from the top or bottom edge. A larger inset (for example 34 mm on A5) gets the warning "Corner markers reach N mm from the page edge ..."; the design still saves.
- Every marker needs 3 mm of white space around it. Nothing may touch this clear space; with the margin and marker guides shown, it is drawn as a rounded square around each marker.
- Markers that are too large for the paper are refused with "Markers are too large for this page".
- Changing **Size** or **Inset** never moves your elements; check the Issues list afterwards (see [The marker frame](guide:designer-frame)).

The note under the fields says: "The four targets let CRATOR straighten every scan. Elements stay inside them; bubbles, codes and read boxes stay inside the dashed frame between them." **Use defaults** puts back 9 mm markers, 6 mm from the edge.

### The marker frame and where elements may go {#designer-frame}
<!-- keywords: frame, marker frame, dashed frame, inside the markers, outside, move inside the markers, boundary, keep inside -->

The dashed rectangle that joins the centres of the four markers is the **frame**. The scanner measures every bubble and every code from this frame, so it decides where things may go:

- **Elements the scanner reads** (answer blocks, roll number, name and date grids, choices, barcodes, QR codes, ICR boxes, handwriting boxes, and signature or photo boxes that save a cut-out image) must keep their whole outline, heading included, inside the frame between the marker centres, at least 0.5 mm in from its edge.
- **Other elements** (text, instructions, lines, boxes, logos and images, and signature and photo boxes that are only printed) must stay inside the outer edges of the markers. The band between the two top markers is a good place for a title or a logo.
- **Nothing** may touch the 3 mm clear space around a marker.

The designer keeps to these rules for you: you cannot move, resize, add or paste an element outside the area the markers enclose.

- **Dragging**: while you move or resize, the paper outside the allowed area is shaded grey (the frame for reading elements, the markers' outer edges for the rest). An element pushed against an edge stops there and slides along it, and along the clear squares around the markers; the edge or marker square it is pressed against is highlighted in red. This also applies when you hold [[Ctrl]] or [[Alt]] to move freely.
- **Arrow keys, typed values, align, distribute and match size** stop at the edge too. A step of the arrow keys that would cross it stops at the edge, and the edge flashes briefly. A typed **X**, **Y**, **W**, **H** or **Size** that would cross it is replaced by the nearest allowed value, the edge flashes, and a note appears beside the fields: "Kept inside the corner markers" in the options bar, and on the Layout tab "Kept inside the corner markers: what the scanner reads stays inside the dashed frame." (for a reading element) or "Kept inside the corner markers." (for the others).
- **Adding and pasting**: new elements, copies and pasted elements are placed inside the area. A box-like element or a QR code that is larger than the whole area is shrunk to fit; any other element that does not fit is not added ("Not enough room inside the corner markers", for example "Roll number needs 52 × 78 mm. Use a larger page or smaller markers.").
- With the margin and marker guides shown (ruler button), the paper outside the markers' outer edges is shaded all the time.

An element can still end up outside, for example after you made the markers larger, changed the paper size, or opened an older design (changes to the page and the markers never move anything). It is then reported in its properties and in the Issues list, with a **Move inside the markers** button that "Moves it the shortest way back in: bubbles, codes and read boxes inside the dashed frame, anything else inside the markers' outer edges, clear of the marker squares." When two or more unlocked elements are outside, the top of the Issues list says "N elements are outside the corner markers" and offers **Move all inside** (a message confirms "Moved N elements inside the markers"). Locked elements are not moved (the button says **Unlock to move**; "A locked element was not moved - Unlock to move inside the markers (Ctrl+/)."), and an element too big for the area stays where it is ("One element does not fit inside the markers - Make it smaller, or use a larger page or smaller markers.").

How the checks rate it:

- bubbles, codes or boxes that the scanner reads lying outside the frame are an **error** ("Bubbles and code/zone areas must lie inside the rectangle between the four markers"): the sheet cannot be saved or printed until you fix it;
- any element touching a marker's clear space is an **error** too ("Element is too close to a corner marker (keep 3 mm clear)");
- anything else outside the area (a heading above the frame, a text beyond the markers' outer edges) is a **warning** ("Element is outside the area enclosed by the corner markers"): saving still works, but fix it so the sheet prints as designed.

> [!TIP]
> Turn on the ruler button (**Margin and marker guides shown**) while you lay out a sheet. You then see the margin, the frame and the clear squares at all times.

### Look (theme) {#designer-theme}
<!-- keywords: theme, colours, ink, accent, font, Helvetica, Times, Courier, letters inside bubbles -->

| Setting | What it changes | Default |
|---|---|---|
| **Ink** | The main colour: bubble outlines, text, frames. | `#1F2937` (dark grey) |
| **Accent** | Headings, question numbers, bullets, heading bands and the letters inside bubbles. | `#D7263D` (red) |
| **Font** | **Helvetica (sans serif)**, **Times (serif)** or **Courier (monospace)**, for the whole sheet. | Helvetica |
| **Letters inside bubbles** | **Show** prints the option letter (A, B, C...) inside each bubble; **Hide** prints empty circles. | Show |

Bubble letters print in a light accent tint so the scanner ignores them; only a student's mark counts. The switch applies to answer blocks, matrix grids and choices, and letters only go inside their bubbles when every option is at most 2 characters long. Roll number, name, date and numeric grids always show their digits or letters inside the bubbles. Click a colour swatch to pick a colour, or type a hex value such as `#1F2937`. **Use defaults** puts back the ink, accent, font and bubble letters.

### Description {#designer-description}
<!-- keywords: description, template library text -->

A free text box: what this sheet is for. It is shown in the template library.

## Add elements {#designer-add}
<!-- keywords: add element, palette, rail, drag onto page, click to add, insert block -->

The rail on the left lists every element in five groups: **Answers**, **Candidate**, **Codes**, **Write-in** and **Content**. To add an element:

- **Click it**: CRATOR places it in the first free space inside the marker frame, preferring the part of the page you are looking at, and keeps a small gap to other elements and the marker clear space.
- **Drag it onto the page**: it lands where you drop it (kept inside the marker area).
- **Press its letter key** while the canvas has the focus (see the table below).

The new element is selected at once, with its **Content** tab open.

The rail has two widths. Expanded, it lists every element with its name and shortcut. Collapsed, it shows one icon per group; click a group icon to open its list (a flyout), then click or drag an element from it. The toggle at the bottom of the rail (**Hide element names** / **Show element names**) switches between the two, and CRATOR remembers your choice.

![The collapsed rail with the Answers flyout open](shot:designer-palette-flyout)

New elements get sensible starting values: a heading (for example `ANSWERS` or `ROLL NUMBER`), a unique output name (a second roll number grid becomes `Roll_2`), and question numbers that continue after the highest number already on the sheet. A new barcode reads the column of the roll number grid if the sheet has one, otherwise `Roll`.

### Element list and shortcuts {#designer-element-list}
<!-- keywords: element types, shortcut keys, letters, M F X U R N D C B Q K W S P T I G L O -->

| Group | Element | Key | What it is |
|---|---|---|---|
| Answers | [Multiple choice](guide:designer-mcq) | [[M]] | Numbered questions with A-D bubbles. |
| Answers | [True / False](guide:designer-truefalse) | [[F]] | Two options per question. |
| Answers | [Integer](guide:designer-integer) | none | One digit 0-9 per question. |
| Answers | [Matrix match](guide:designer-matrix) | [[X]] | Rows matched to columns. |
| Answers | [Numeric answer](guide:designer-numeric) | [[U]] | Signed decimals, digit by digit. |
| Candidate | [Roll number](guide:designer-roll) | [[R]] | Digit grid with write-in boxes. |
| Candidate | [Name grid](guide:designer-name-grid) | [[N]] | One letter per column. |
| Candidate | [Date](guide:designer-date) | [[D]] | Day, month and year grid. |
| Candidate | [Choice](guide:designer-choice) | [[C]] | Pick one, e.g. gender or set. |
| Codes | [Barcode](guide:designer-barcode) | [[B]] | Code 128, Code 39 or EAN-13. |
| Codes | [QR code](guide:designer-qr) | [[Q]] | From a column, serial or fixed text. |
| Codes | [ICR boxes](guide:designer-icr) | [[K]] | Handwritten characters, read offline. |
| Write-in | [Handwriting](guide:designer-handwriting) | [[W]] | Free text, read offline or with AI. |
| Write-in | [Signature](guide:designer-signature) | [[S]] | Signature box with caption. |
| Write-in | [Photo](guide:designer-photo) | [[P]] | Passport-size photo box. |
| Content | [Text](guide:designer-text) | [[T]] | Headings and labels, with {placeholders}. |
| Content | [Instructions](guide:designer-instructions) | [[I]] | Bulleted rules and a marking guide. |
| Content | [Logo / image](guide:designer-image) | [[G]] | PNG, JPG or WEBP artwork. |
| Content | [Line](guide:designer-line) | [[L]] | Rule or divider. |
| Content | [Box](guide:designer-box) | [[O]] | Panel behind other elements. |

Letter keys do nothing while you are typing in a box, or while a tab strip, menu or the rail flyout has the focus. Click empty canvas first if a letter key types into a field instead.

## The properties panel {#designer-inspector}
<!-- keywords: inspector, properties, content tab, layout tab, data tab, element settings -->

Select one element to see its properties on the right:

- **Header**: the element's icon, its name, its type and its id (for example `Multiple choice · mcq1`), and **Use defaults**.
- **Locked note**: for a locked element, "Locked in place: it cannot be moved, resized or deleted." with an **Unlock** button. You can still change its other settings.
- **Problems**: up to four errors and warnings for this element; "+N more in Issues" when there are more. When the element lies outside the area the corner markers enclose, a **Move inside the markers** button is added here (see [The marker frame](guide:designer-frame)).
- **Tabs**: **Content** (what it says and asks), **Layout** (position, size, bubble size and spacing) and **Data** (output names and how scanning treats it). Text, instructions, logo, line and box have no **Data** tab.
- **Actions** at the bottom: **Lock** / **Unlock**, **Duplicate**, **Bring to front**, **Send to back** and **Delete**.

![The properties of a multiple-choice block on the Content tab](shot:designer-inspector-mcq)

Double-clicking an element on the page selects it and jumps to the most useful field: the text of a text, instructions, signature or photo element, or the output name (column name or prefix) on the **Data** tab of every other reading element.

### Number and text boxes {#designer-fields}
<!-- keywords: number field, stepper, arrows, up down, scrub, type value, escape revert, live edit, font size arrows -->

Every box applies while you type, after a short pause, so the page updates as you go. You do not need to press a button.

- **Number fields** (positions and sizes in mm, font sizes in pt): type a value, click the small up and down arrows at the right end of the field (press and hold to keep stepping, [[Shift]]+click for 10 steps), or press [[↑]] / [[↓]] in the field ([[Shift]] for 10 steps). You can also drag the label in front of the field (**X**, **W**, **⌀**, **Size** ...) left or right. A typed value beyond the allowed range snaps to the limit, and a short note says why, for example "At least 6 mm: smaller markers are hard to find on scans".
- **Counts** (questions, digits, boxes) have **-** and **+** buttons; [[↑]] / [[↓]] work there too ([[Shift]] for 10).
- **Text boxes** apply after a pause, on [[Enter]] (single-line boxes) or [[Ctrl+Enter]] (multi-line boxes), and when you click elsewhere.
- [[Esc]] in a box puts back what it held when you clicked into it.
- Everything you change in one visit to a box is one undo step.

### Use defaults on an element {#designer-element-defaults}
<!-- keywords: use defaults, reset element, restore defaults, default style -->

**Use defaults** in the element header puts the element's style and options back to the type's defaults: bubble size and spacing, frame, shading, question numbers, option letters, several marks, flag blank, role and similar settings. It keeps what the sheet asks and where it is: position and size, the heading, output names, where codes get their data, pre-printing, and the content (questions and numbering, options, arrangement, statements, text, rules, captions). The tooltip lists exactly what stays for that element, and the toast that follows ("Defaults restored") has **Undo**. The button is greyed out (**Already using the defaults**) when there is nothing to reset.

> [!NOTE]
> On a handwriting box, **Use defaults** keeps the hint, puts **Guide lines** back to 1 and sets **Read with** to what a new box gets: **Offline (on this computer)** with **Kind of text** **Any text**. So it never switches a box to AI. Only on a computer where the offline reader is missing (an incomplete installation) and AI is set up is the default (and what **Use defaults** sets) **AI (most accurate)**.

## Answer blocks {#designer-answers}
<!-- keywords: questions, answer block, bubble block -->

Answer blocks hold the questions. All of them share the **Bubbles** settings on the Layout tab ([Bubble size and spacing](guide:designer-bubbles)) and the output settings on the Data tab ([Output names](guide:designer-output-names), [Used as](guide:designer-role)).

### Multiple choice {#designer-mcq}
<!-- keywords: MCQ, multiple choice, questions, options, A B C D, blocks across, rows per block, statements, survey, Likert, column headings, zebra -->

Numbered questions with one bubble per option. Default heading `ANSWERS`, 20 questions, options A B C D.

**Content tab**

| Setting | What it does | Limits / default |
|---|---|---|
| **Heading** | Printed above the block. Leave empty for none. | up to 120 characters |
| **Questions** | How many questions. | 1-2000, default 20 |
| **First number** | Number of the first question. New blocks continue after the highest number used. | 0-100000 |
| **Options** | The options as chips. Type in **Add** and press [[Enter]], a comma or a space. Click the x on a chip to remove it ([[Backspace]] in the empty box removes the last). Presets: **A–D**, **A–E**, **1–4**, **1–5**, **T F**, **Y N**. | at least 1, no duplicates, 12 characters each |
| **Blocks across** | How many columns of questions side by side. | 1-40, default 1 |
| **Rows per block** | Questions per column. **Auto** splits the questions evenly over the blocks; type a number to fix it (0 = Auto). | Auto |
| **Frame and heading band** | A rounded frame with a tinted band behind the heading. | on |
| **Question numbers** | Prints the number left of each row. | on |
| **Option letters above columns** | Prints the option letters (or column headings) above the bubbles. | on |
| **Shade every other group of 5** | Light stripes behind every second group of five rows; makes long blocks easier to follow. | on |
| **Text beside each question** (Statements) | One line per question, printed between the number and the bubbles. For surveys. Leave empty for plain numbered rows. | |
| **Text width** | Width of the statement column (only when statements are filled in). | default 70 mm, up to 400 |
| **Column headings** | Optional words above each option, comma separated, for example `Agree, Neutral, Disagree`. Needs exactly one heading per option. Changing the options clears them. | |

> [!EXAMPLE]
> 60 questions in 3 blocks of 20: set **Questions** to `60` and **Blocks across** to `3`, leave **Rows per block** on **Auto**.
>
> A 1-5 survey: options preset **1–5**, statements in **Text beside each question**, and **Column headings** `Strongly disagree, Disagree, Neutral, Agree, Strongly agree`.

**Layout tab**: **X**, **Y** and the [bubble settings](guide:designer-bubbles) (diameter, spacing across, spacing down, gap between blocks). The size of the block is shown at the top right of the **Position** section; it follows from the content.

**Data tab**

| Setting | What it does | Default |
|---|---|---|
| **Column prefix** | Questions are saved as prefix + number, for example `Q1`, `Q2`. Up to 20 characters. | `Q` |
| Output columns | Read-only preview of the column names, for example `Q1, Q2 … Q60`. | |
| **Used as** | See [Used as](guide:designer-role). | **Question (scored)** |
| **Several marks allowed** | Off: two marks on one question are flagged for review. On: every marked option is recorded. | off |
| **Flag questions left blank** | A blank question marks the sheet for review. | off |

### True / False {#designer-truefalse}
<!-- keywords: true false, T F, yes no -->

The same element as [Multiple choice](guide:designer-mcq), with the options T and F and the heading `TRUE / FALSE`. Every setting is the same. Use the option presets to switch to **Y N** or anything else.

### Integer {#designer-integer}
<!-- keywords: integer, digit answer, 0-9 -->

One answer digit 0-9 per question: a multiple-choice block whose options are the ten digits, with smaller bubbles (4.5 mm, spacing 6 mm across and 6.5 mm down). Heading `INTEGER ANSWERS`. The only option preset is **0–9**. Integer has no shortcut letter; add it from the rail.

### Matrix match {#designer-matrix}
<!-- keywords: matrix, matrix match, match the following, rows columns, P Q R S T -->

Each question is a small grid: row labels (A B C D) to be matched with column labels (P Q R S T). A row may match several columns, so several marks per row are always allowed. Heading `MATRIX MATCH`.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading**, **Questions**, **First number** | Content | As for multiple choice. | 2 questions (up to 200) |
| **Row labels** | Content | The rows of each grid, as chips. | A B C D |
| **Column labels** | Content | The columns of each grid, as chips. | P Q R S T |
| **Questions across** | Content | Grids side by side. | 2 |
| **Frame and heading band** | Content | | on |
| Bubbles | Layout | Diameter, spacings, gap between grids. | 5 / 7 / 7 / 6 mm |
| **Column prefix**, **Used as**, **Flag questions left blank** | Data | One output column per row: prefix + question number + row label, for example `Q71A`, `Q71B`. | `Q` |

### Numeric answer {#designer-numeric}
<!-- keywords: numeric, numerical answer, decimal, sign, plus minus, digits before point, digits after point, JEE numerical -->

A numerical answer filled digit by digit: an optional plus/minus column, then one column of 0-9 bubbles per digit, with a decimal point between the whole and decimal parts. The value is saved as one text such as `+12.50`. Heading `NUMERICAL ANSWER`.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading**, **Questions**, **First number** | Content | As for multiple choice. | 1 question (up to 200) |
| **Digits before point** | Content (Answer format) | Whole-number digits. | 2 (0-12) |
| **Digits after point** | Content (Answer format) | Decimal digits. There must be at least one digit in total. | 2 (0-12) |
| **Plus / minus column** | Content | Adds a + / - column in front. | on |
| **Write-in boxes** | Content | Boxes above the columns for the student to write the number. | on |
| **Frame and heading band** | Content | | on |
| **Answers per row** | Content (Arrangement) | How many answers side by side. | all in one row |
| Bubbles | Layout | Diameter, spacings, gap between answers. | 4.5 / 6 / 5.5 / 4 mm |
| **Column name** (one question) or **Column prefix** (several) | Data | One question is saved under its column name (default `Numeric`); several are saved as prefix + number (`Q61`, `Q62` ...). | |
| **Used as**, **Flag answers left blank** | Data | | |

The **Answer format** heading shows the pattern, for example `±99.99`.

### Bubble size and spacing {#designer-bubbles}
<!-- keywords: bubble size, diameter, pitch, spacing, row spacing, gap, too small, touching, tight -->

Every bubble element has a **Bubbles** section on its Layout tab:

| Field | Meaning | Limits |
|---|---|---|
| **⌀** | Bubble diameter in mm. | 1-40, steps of 0.1 |
| **↔** | Spacing across: centre to centre of neighbouring bubbles in a row. | 1-40 |
| **↕** | Spacing down: centre to centre of neighbouring rows. | 1-40 |
| **Gap** | Space between blocks (answer blocks, matrix grids and numeric answers only). | 0-200 |

The hint above the fields says "spacing ≥ bubble + 1 mm", and the note under them: "Keep spacing at least bubble + 1 mm; bubble + 1.5 mm is easier to fill." Example: 5 mm bubbles need at least 6 mm spacing, and 6.5 mm is more comfortable. The checks behind it:

- Bubbles under 2.5 mm are an error (too small to read); under 3.5 mm a warning (4-5 mm is easier to fill).
- Bubbles closer than 0.6 mm edge to edge are an error ("leaves bubbles touching"); closer than about 0.9 mm a warning ("is tight").

> [!TIP]
> For pen-filled sheets, a 4.5-5 mm bubble with 6.5-7 mm spacing reads very reliably. Shrink to 3.5 mm only when you need many questions on one page.

### Output names: column prefix and column name {#designer-output-names}
<!-- keywords: output name, column name, column prefix, Q1, results column, CSV column -->

Every value the scanner reads is saved in a column of the results file. Question blocks use a **Column prefix** (`Q` gives `Q1`, `Q2` ...); single values (roll number, name, date, choice, codes, boxes) use a **Column name** (`Roll`, `Name` ...). The Data tab shows the resulting columns under **Output column** or **Output columns (N)**.

Rules, checked as you type:

- every output name must be unique on the sheet ("Output column 'Q5' is also used by ...");
- no dot (`.`) in a name, not empty, at most 64 characters;
- plain Latin letters, digits and `_` are safest: other characters get a warning because the scanner on Windows cannot read them back reliably yet.

> [!WARNING]
> Two question blocks with the same prefix and overlapping numbers produce duplicate columns, which is an error. Use different numbers (new blocks continue numbering automatically) or a different prefix such as `S` for a survey section.

### Used as (role) {#designer-role}
<!-- keywords: used as, role, question scored, candidate identity, set booklet code, other information, paper type -->

The **Used as** box on the Data tab tells CRATOR what a bubble element means:

| Choice | Meaning | Default for |
|---|---|---|
| **Question (scored)** | A question that answer keys grade. | answer blocks |
| **Candidate identity** | Who filled the sheet; shown as the student in reports. | roll number grid |
| **Set / booklet code** | The paper type or booklet set. Grading picks the answer key set named after the value read here (for example `AA`). | none: choose it yourself |
| **Other information** | Read and saved, but not graded. | name grid, date, choice |

## Candidate blocks {#designer-candidate}
<!-- keywords: candidate, roll number, name, date of birth, gender, set code -->

Candidate blocks read who filled the sheet. Each one produces one value (for example `Roll` = `104233`) and can be [pre-printed from a list](guide:designer-prefill).

### Roll number {#designer-roll}
<!-- keywords: roll number, ID grid, registration number, digits, write-in boxes, admit card number -->

A grid with one column of 0-9 bubbles per digit, optionally with a write-in box above each column. Heading `ROLL NUMBER`, output name `Roll`, used as **Candidate identity**.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | | `ROLL NUMBER` |
| **Digits** | Content | Number of digit columns. | 6 (1-40) |
| **Write-in boxes above the bubbles** | Content | The student writes the digit, then fills the bubble below it. | on |
| **Frame and heading band** | Content | | on |
| Bubbles | Layout | | 4.5 / 6 / 5.5 mm |
| **Column name** | Data | "The value read from this grid is saved under this name." | `Roll` |
| **Used as** | Data | | **Candidate identity** |
| **Flag sheets where it is left blank** | Data | A blank grid marks the sheet for review. | off |
| **Pre-print from the data list** | Data | See [Pre-print from the data list](guide:designer-prefill). | off |

### Name grid {#designer-name-grid}
<!-- keywords: name grid, alpha, letters, candidate name bubbles, A-Z -->

One column of A-Z bubbles per letter, with optional write-in boxes. Columns left blank are read as spaces, so `RIYA SHARMA` can be filled with a gap between the words. Heading `CANDIDATE NAME`, output name `Name`.

| Setting | What it does | Default |
|---|---|---|
| **Letters** (Content) | Number of letter columns. | 20 (1-60) |
| **Write-in boxes above the bubbles**, **Frame and heading band** (Content) | As for the roll number. | on |
| Bubbles (Layout) | | 4 / 5 / 5 mm |
| **Column name**, **Used as**, **Flag sheets where it is left blank**, **Pre-print from the data list** (Data) | As for the roll number. | `Name`, **Other information** |

A name grid takes a lot of room (26 rows). For names, a [Handwriting](guide:designer-handwriting) box is often the better choice.

### Date {#designer-date}
<!-- keywords: date, date of birth, DOB, DDMMYYYY, format, separator -->

A grid for a date, with a small label (DD, MM, YYYY) above each part. Heading `DATE OF BIRTH`, output name `DOB`.

| Setting | What it does | Default |
|---|---|---|
| **Format** (Content) | `DDMMYYYY`, `DDMMYY`, `MMDDYYYY`, `MMDDYY`, `YYYYMMDD` or `YYMMDD`. | `DDMMYYYY` |
| **Separator** (Content) | **/  slash**, **-  dash** or **None**: put between the parts of the saved value, for example `15/08/2010`. | slash |
| **Write-in boxes above the bubbles**, **Frame and heading band** (Content) | | on |
| Bubbles (Layout) | | 4.5 / 6 / 5.5 mm |
| Data tab | As for the roll number. | `DOB`, **Other information** |

Only digits that can occur are printed: the first day column has 0-3, the first month column 0-1, and a four-digit year starts with 1 or 2.

### Choice (gender, paper type, set code) {#designer-choice}
<!-- keywords: choice, gender, paper type, set code, booklet code, AA BB CC DD, one of, radio -->

A single row (or column) of options of which the candidate fills one. Heading `GENDER`, output name `Gender`, options M F Other.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | | `GENDER` |
| **Options** | Content | Chips, up to 24 characters each. Presets **M F Other**, **A–D**, **Yes No**. | M, F, Other |
| **Direction** | Content | **Across** (one row) or **Down** (one column). | Across |
| **Option text** | Content | **Automatic**, **Inside the bubble**, **Beside the bubble** or **None**. Automatic puts the text inside when every option has at most 2 characters (and bubble letters are shown), otherwise beside. | Automatic |
| **Frame and heading band** | Content | | on |
| Bubbles | Layout | | 4.5 / 7 / 6.5 mm |
| **Column name**, **Used as**, **Flag sheets where it is left blank** | Data | | |
| **Pre-print from the data list** | Data | Fills the option that matches the column value. | off |

> [!EXAMPLE]
> Paper type with four sets: add a **Choice**, set the heading to `PAPER TYPE`, the options to `AA`, `BB`, `CC`, `DD`, the **Column name** to `Paper_Type`, and **Used as** to **Set / booklet code**. When you grade, CRATOR uses the answer key set `AA`, `BB`, `CC` or `DD` that matches each sheet.

### Pre-print from the data list {#designer-prefill}
<!-- keywords: prefill, pre-print, pre-filled, mail merge, personalised, filled bubbles, roll number pre-printed -->

Roll number, name grid, date and choice elements can come out of the printer already filled in for each candidate. On the Data tab, turn on **Fill the bubbles for each candidate** ("Each printed sheet comes with this grid already marked from a CSV/XLSX column."). Then:

| Setting | What it does |
|---|---|
| **Column** | The column of the print list to read (suggestions show the names used on this sheet). Starts with the element's own column name. |
| **Short values** (not for choices) | When the value is shorter than the grid: **Align left**, **Align right**, or **Pad with zeros** (roll number only: `4233` in a 6-digit grid prints `004233`). |

When you print [from a list](guide:printing-list), each sheet gets the bubbles of its row filled (and the characters written in the write-in boxes). Values that do not fit (too long, letters in a roll number, a date in a layout CRATOR cannot read, a date that does not exist such as `31/02/2010`, a value that is not one of the choices) are listed in the print check as errors before anything is printed (see [Check](guide:printing-check)). When you print blank sheets, these grids stay empty.

## Codes {#designer-codes}
<!-- keywords: barcode, QR, codes, machine readable -->

Barcodes and QR codes carry a value that the scanner reads back exactly, for example the roll number or a sheet serial number.

### Barcode {#designer-barcode}
<!-- keywords: barcode, Code 128, Code 39, EAN-13, bars, human readable, quiet zone -->

Default size 60 × 15 mm, output name `Barcode`, type Code 128, reading the roll number column.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | Printed above the bars. | none |
| What it encodes | Content | **Data column**, **Serial number** or **Fixed text**. See [What a code encodes](guide:designer-code-source). | Data column `Roll` |
| **Type** | Content | **Code 128 (letters and digits)**, **Code 39 (capitals and digits)** or **EAN-13 (12 or 13 digits)**. | Code 128 |
| **Print the value under the bars** | Content | Human-readable text under the code. | on |
| **X**, **Y**, **W**, **H** | Layout | Drag the handles or type the size. **H** includes the printed value. | 60 × 15 mm |
| **Margin** (Quiet zone) | Layout | White space left and right that scanners need. | 3 mm |
| **Column name** | Data | "The decoded value is saved under this name when sheets are scanned." | `Barcode` |
| **Flag sheets where the code cannot be read** | Data | | on |

Which type to choose:

- **Code 128**: any plain letters, digits and symbols. The best default.
- **Code 39**: capitals, digits and `- . $ / + %` and space only; wider for the same data. Lower-case letters are read back as capitals.
- **EAN-13**: exactly 12 digits (CRATOR adds the check digit) or 13 digits with a correct check digit.

Checks: bars under 4 mm tall are an error (7 mm or more is recommended); a quiet zone under 3 mm, or thin bars, get warnings. Bars thinner than 0.19 mm are an error: make the barcode wider or shorten the data. On the canvas the code shows a placeholder pattern with its source, for example `{Roll}`; the real bars appear in the PDF.

### QR code {#designer-qr}
<!-- keywords: QR code, error correction, L M Q H, size, square -->

A square code. Default 20 mm, output name `QR`, with a serial number starting at `000001`.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | | none |
| What it encodes | Content | **Data column**, **Serial number** or **Fixed text**. | Serial number |
| **Error correction** | Content | **L**, **M**, **Q** or **H**. Higher levels survive damage but need a larger code. | M |
| **Size** | Layout | Width and height of the code, without the quiet zone. Corner handles keep it square. | 20 mm (5-200) |
| **Margin** (Quiet zone) | Layout | White border all round. | 4 mm |
| **Column name**, **Flag sheets where the code cannot be read** | Data | | `QR`, on |

Checks: QR data that is too long is an error; modules smaller than 0.35 mm, or a quiet zone thinner than 4 modules, get warnings.

### What a code encodes: data column, serial number, fixed text {#designer-code-source}
<!-- keywords: data source, data column, serial number, fixed text, static, prefix, start, digits, step, column in the print list -->

The **What it encodes** section of a barcode or QR code has three choices:

| Choice | Settings | What each printed sheet gets |
|---|---|---|
| **Data column** | **Column in the print list** (suggestions from this sheet's grids, plus `Roll` and `Name`). | The value of that column in the sheet's row of the CSV/XLSX list. Without a list the code is left blank. |
| **Serial number** | **Prefix** (up to 24 characters), **Start** (0-999999999), **Digits** (1-30), **Step** (1-1000). The line below shows "Sheets print 000001, 000002, 000003 …". | The next number on every page. The print screen can change the start and the other settings for one print run. |
| **Fixed text** | **Text** (for example `EXAM-2026`). | The same value on every sheet. |

![A barcode's Content tab with the data source switch and the serial number settings](shot:designer-code-source)

> [!EXAMPLE]
> Sheet numbers `UT3-0001`, `UT3-0002` ...: **Serial number** with **Prefix** `UT3-`, **Start** `1`, **Digits** `4`, **Step** `1`.

### ICR boxes {#designer-icr}
<!-- keywords: ICR, character boxes, handwritten digits, phone number boxes, offline -->

A row of boxes, one handwritten character per box, read offline on this computer. Output name `ICR`.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | | none |
| **Boxes** | Content | Number of boxes. | 10 (1-80) |
| **Characters** | Content | **Digits 0–9**, **Capital letters** or **Letters and digits**. | Digits |
| **Box**, **Gap** | Layout | Box size and the gap between boxes. | 6 mm, 1 mm |
| **Column name**, **Flag sheets where the boxes are empty** | Data | | `ICR`, off |

The size of an ICR row follows from the number of boxes, the box size and the gap; it has no resize handles.

## Write-in boxes {#designer-writein}
<!-- keywords: write-in, handwriting, signature, photo -->

### Handwriting {#designer-handwriting}
<!-- keywords: handwriting box, free text, name box, ai, offline, read with, kind of text, hint, guide lines -->

A box for free handwriting, such as a name, a class or comments. Default 90 × 12 mm, output name `Handwriting`.

| Setting | Tab | What it does | Default |
|---|---|---|---|
| **Heading** | Content | | none |
| **Guide lines** | Content | Dotted writing lines inside the box. | 1 (0-40) |
| **W**, **H** | Layout | | 90 × 12 mm |
| **Column name** | Data | | `Handwriting` |
| **Read with** | Data | **Offline (on this computer)** or **AI (most accurate)**. | **Offline (on this computer)** |
| **Kind of text** | Data | **Name (letters)**, **Mobile number**, **Number (digits)**, **E-mail address**, **Letters and digits (username, code)** or **Any text**. Offline: "Limits what the offline reader may return, which removes most misreads. Read on this computer, alongside bubble reading." AI: "How the reader on this computer reads this box (before AI checks it, or with Without AI), and what the check below expects of every reading, AI's too." | **Any text**, or a guess from the column name when you switch to Offline |
| **Flag a value that is not an e-mail address** / **…not a mobile number** | Data | Shown for **E-mail address** and **Mobile number**, ticked when you choose one: a reading not in that form is flagged (see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)). | ticked with the kind |
| **Hint** (AI) | Data | "Tells the reader what to expect, e.g. “the candidate's full name”." Up to 200 characters. | none |

**Handwriting** on the Process screen decides whether AI is used in a run (see [Handwriting: With AI check, Without AI or Don't read](guide:process-handwriting)):

- **Offline (on this computer)** (the default for a new box): the box is read with its **Kind of text** on this computer, with no internet and no cost; with **With AI check**, only its unclear values go to AI. Under the choice: "Read on this computer when sheets are processed. With AI check on the Process screen sends only its unclear values to AI."
- **AI (most accurate)**: the box carries a **Hint** for the AI reader and is read with AI. With **Without AI** on the Process screen, it is read on this computer (with its **Kind of text**), because it holds one value. Under the choice: "Read with AI when sheets are processed. With Without AI on the Process screen, it is read on this computer."
- Without an AI key on this computer, **AI (most accurate)** can still be chosen: the box is set to AI and a pop-up asks for the key (**Add an AI key to read this box with AI**; **Not now** keeps the box set to AI). A box set to AI says "Set to AI, but this computer has no AI key yet: until one is added, processing reads this box offline." with **Add AI key**, which opens the same pop-up.

Point at an option for a short explanation. When you switch a box from AI to **Offline** and its **Kind of text** is still **Any text**, CRATOR picks a kind of text from the column name (`Mobile_No` becomes digits, `Email` an e-mail address, `Name` a name).

### Signature {#designer-signature}
<!-- keywords: signature box, invigilator signature, caption, cut-out image -->

A box with a dotted line and a caption under it. Default 60 × 18 mm, caption `Signature`.

| Setting | Tab | What it does |
|---|---|---|
| **Heading** | Content | Printed above the box. |
| **Caption** | Content | Text under the line, for example `Invigilator's signature`. |
| **W**, **H** | Layout | Size of the box. |
| **Save a cut-out image of this box** | Data | "Each processed sheet keeps a picture of the box, linked from the results." When on, a **Column name** appears (default `Signature`). |

Without the cut-out option a signature box is only printed; nothing is read from it.

### Photo {#designer-photo}
<!-- keywords: photo box, passport photo, affix photograph -->

A dashed box with a caption in the middle. Default 30 × 38 mm, caption `Affix recent passport-size photograph`. Same settings as the signature: **Heading**, **Caption**, size, and **Save a cut-out image of this box** with its **Column name** (default `Photo`).

## Content elements {#designer-content}
<!-- keywords: text, instructions, logo, line, box, decoration -->

Content elements are printed but never read.

### Text {#designer-text}
<!-- keywords: text, heading, title, label, font size, bold, italic, alignment, colour -->

A text box for titles, labels and notes. Default 80 × 8 mm, `Text`, 10 pt. The text wraps inside the box; press [[Enter]] in the box for a new line.

| Setting | What it does | Limits / default |
|---|---|---|
| **Text** | The words. May contain [placeholders](guide:designer-placeholders). | |
| **Insert** buttons | Insert `{page}`, `{pages}`, `{copy}`, `{serial}` or a column of this sheet (for example `{Roll}`, `{Name}`) at the cursor. | |
| **Size** | Font size in points, with up and down arrows. Below 6 pt you get a warning. | 2-120 pt, default 10 |
| **Bold**, **Italic** | Style buttons. | off |
| Horizontal alignment | Left, centre or right. | left |
| Vertical alignment | **Top**, **Middle** or **Bottom** inside the box. | Middle |
| **Colour** | Text colour; empty (the x button) uses the theme ink (**Ink**). | Ink |
| **X**, **Y**, **W**, **H** (Layout) | Box position and size. | |

### Placeholders such as {Roll} and {page} {#designer-placeholders}
<!-- keywords: placeholder, curly braces, {Name}, {Roll}, {page}, {pages}, {copy}, {serial}, mail merge text, personalised text -->

A word in curly braces in a **Text** element is replaced on every printed page:

| Placeholder | Printed as |
|---|---|
| `{page}` | The page number in the print run (1, 2, 3 ...). |
| `{pages}` | The number of pages in the print run. |
| `{copy}` | The copy number when you print several copies of each row (1, 2 ...). In a blank run it counts the sheets, like `{page}`. |
| `{serial}` | The serial number of the first serial-number barcode or QR code on the sheet (`000001`, `000002` ... when the sheet has none). |
| `{Column}`, for example `{Name}` | The value of that column in the sheet's row of the print list. Upper and lower case do not matter. |

On the canvas, in the **Exact preview** and in **Preview PDF** placeholders are shown as written. When you print blank sheets, column placeholders print empty (the print check warns about it, and the page preview on the Print screen shows them empty too).

> [!EXAMPLE]
> A footer text `Candidate: {Name}  ·  Roll {Roll}  ·  Page {page} of {pages}` prints `Candidate: Asha Rao  ·  Roll 104233  ·  Page 7 of 120` on the seventh sheet of a list.

### Instructions {#designer-instructions}
<!-- keywords: instructions, rules, bullets, marking guide, correct wrong, how to fill -->

A box of bulleted rules with an optional marking guide. Default 90 × 30 mm, heading `INSTRUCTIONS`, four standard rules (black or blue ball-point pen, darken the circle completely, do not fold, no stray marks).

| Setting | What it does | Default |
|---|---|---|
| **Heading** | | `INSTRUCTIONS` |
| **Rules** | One rule per line. Start a line with `- ` to force a bullet, also when **Bullets** is off. | four rules |
| **Size** | Font size, with up and down arrows. | 7.5 pt (2-60) |
| **Bullets** | A bullet in front of every rule. | on |
| **Correct / wrong marking guide** | A line at the bottom showing a correctly filled circle and wrong marks (tick, cross, dot, half-filled). | off |
| **Text colour** | Empty = theme ink (**Ink**). | Ink |
| **Background** | Empty = **None**; a colour gives a tinted panel. | None |

Rules that do not fit the box height are cut off: make the box taller (Layout tab or the handles) until every line shows.

### Logo / image {#designer-image}
<!-- keywords: logo, image, picture, upload, PNG, JPG, WEBP, match proportions -->

A picture such as the school logo. Default 30 × 15 mm.

- **Upload image** (or **Replace image**), or drop a file on the picture area ("No image yet" while it is empty): PNG, JPG or WEBP up to 12 MB. A transparent PNG prints best. After an upload the height is set from the width so the picture is not stretched (a locked image keeps its size). A message confirms "Image added".
- **Match proportions** ("Sets the height from the width so the picture is not stretched.") sets the height from the width again after you resized the box.
- The picture is fitted inside the box without distortion.

Without a picture, a dashed **LOGO** box marks the place on the canvas while you edit. Nothing prints there: the exact preview, **Preview PDF** and the printed sheets leave the area empty ("Without an image, a dashed “LOGO” box marks the place while editing; nothing prints there (the exact preview and PDFs leave it empty)."). The starters that have a logo area start like this: upload your logo, or delete the element if you do not want one.

### Line {#designer-line}
<!-- keywords: line, rule, divider, dashed line, weight -->

A straight line. Default 60 mm long, 0.3 mm thick.

| Setting | What it does | Default |
|---|---|---|
| **Weight** | Thickness. | 0.3 mm (0.05-10) |
| **Colour** | Empty = **Light ink**. | Light ink |
| **Dashed** | Dashed instead of solid. | off |
| **X1**, **Y1**, **X2**, **Y2** (Layout, Ends) | Start and end points. The note shows the length. | |

Drag either end on the page to move it; hold [[Shift]] to keep the line straight across or down.

### Box {#designer-box}
<!-- keywords: box, panel, rectangle, background, border, radius, fill -->

A decorative rectangle, for example a panel behind a group of elements. Default 60 × 30 mm.

| Setting | What it does | Default |
|---|---|---|
| **Radius** | Corner rounding. | 2 mm (0-100) |
| **Border** | Border thickness; 0 for none. | 0.3 mm (0-10) |
| **Fill** | Empty = **None**. | None |
| **Border colour** | Empty = **Light ink**. | Light ink |
| **Dashed border** | | off |

Boxes and lines may overlap other elements without any warning. Put a box behind the elements it frames with **Send to back** (`Ctrl+[`).

## Working on the page {#designer-canvas}
<!-- keywords: canvas, page, editing, mouse -->

### Select elements {#designer-select}
<!-- keywords: select, selection, click, shift click, ctrl click, marquee, drag box, select all, escape -->

- Click an element to select it. When elements are stacked, the smallest one under the pointer is picked.
- [[Shift]]+click or [[Ctrl]]+click adds or removes an element. When it adds one, you can keep the button down and drag at once: the whole selection moves ([[Shift]] keeps it straight, [[Ctrl]] moves it freely).
- Drag on empty paper to draw a selection box: everything the box touches is selected. Hold [[Shift]] or [[Ctrl]] to add to the current selection.
- [[Ctrl+A]] selects everything except locked and hidden elements.
- [[Esc]] clears the selection (and shows the page settings).
- In the Layers list: click, [[Shift]]+click for a range, [[Ctrl]]+click to add or remove.

### Move, nudge and resize {#designer-move}
<!-- keywords: move, drag, nudge, arrow keys, resize, handles, shift drag, ctrl drag -->

- **Drag** a selected element (or group) to move it. A label shows the new position (for example `X 42.5  Y 118 mm`). [[Shift]] while dragging keeps the move straight across or down; [[Ctrl]] or [[Alt]] moves freely, off the grid and without smart guides.
- **Arrow keys** nudge the selection 0.5 mm; [[Shift]] + arrow nudges 5 mm.
- **Resize** with the square handles: eight handles on elements you size yourself (text, instructions, box, logo, barcode, handwriting, signature, photo), four corner handles on a QR code (it stays square), and a round handle at each end of a line. A label shows the new size. Bubble blocks, grids and ICR boxes have no handles: change their questions, digits or bubble settings instead.
- **Type exact values** in the **X**, **Y**, **W**, **H** fields of the options bar or the Layout tab.
- Elements cannot leave the marker area: see [The marker frame](guide:designer-frame).

### Smart guides and the 0.5 mm grid {#designer-guides}
<!-- keywords: smart guides, snap, snapping, grid, 0.5 mm, alignment lines, free move, ctrl -->

With **Smart guides on** (magnet button), a moving or resizing element snaps its edges and centre to the edges and centres of other elements, the printable margin, the edges of the area it may use (the marker frame, or the markers' outer edges), and the page centre, and a thin line shows what it lines up with. Where nothing is close, positions snap to a 0.5 mm grid (also with smart guides off). Hold [[Ctrl]] (or [[Alt]]) while dragging to move or resize freely, with no guides and no grid; the element still stays inside the marker area.

### Align, distribute and match size {#designer-align}
<!-- keywords: align, align left, centre, distribute, equal spacing, match width, match height, arrange -->

Select two or more elements. The options bar and the properties panel (**Align** and **Spacing and size**) then offer:

| Command | Key | What it does |
|---|---|---|
| **Align left edges** | [[Alt+A]] | Lines up the left edges with the leftmost one. |
| **Align horizontal centres** | [[Alt+H]] | Centres them on one vertical line. |
| **Align right edges** | [[Alt+D]] | Lines up the right edges. |
| **Align top edges** | [[Alt+W]] | Lines up the top edges. |
| **Align vertical centres** | [[Alt+V]] | Centres them on one horizontal line. |
| **Align bottom edges** | [[Alt+S]] | Lines up the bottom edges. |
| **Distribute horizontally** | [[Alt+Shift+H]] | Equal gaps between the elements, left to right (three or more). |
| **Distribute vertically** | [[Alt+Shift+V]] | Equal gaps between the elements, top to bottom (three or more). |
| **Match widths** | | Gives every resizable element the width of the first one selected. |
| **Match heights** | | Gives every resizable element the height of the first one selected. |

Locked elements stay where they are ("N locked elements stay in place."). Bubble blocks can be the reference for **Match widths** / **Match heights** but are not resized, because their size comes from their rows and spacing.

### Lock and hide {#designer-lock}
<!-- keywords: lock, unlock, lock in place, padlock, hide, show, hidden while editing, click through -->

**Lock in place** ([[Ctrl+/]], the padlock in the options bar, the **Lock** button in the properties, or the padlock in a Layers row) keeps an element from moving, resizing or being deleted. Clicks on the page pass through a locked element to the elements beneath, which makes it easy to work on top of a large background box. A small padlock appears on a locked element when it is selected, hovered in Layers or under the pointer. Unlock from Layers or with [[Ctrl+/]]. The lock is saved with the sheet. Copies always start unlocked.

**Hide on the page** (the eye in the options bar or in a Layers row) hides an element only while you edit, to reach what is underneath. Hidden elements are still saved and printed. **Show all** at the top of the Layers list brings every hidden element back. Hiding is not saved.

### Copy, paste, duplicate and delete {#designer-copy}
<!-- keywords: copy, paste, duplicate, delete, remove, clipboard -->

- [[Ctrl+C]] copies the selection, [[Ctrl+V]] pastes it, [[Ctrl+D]] (or **Duplicate**) copies and pastes in one step.
- Copies are placed beside the originals (right, below, left or above, wherever there is room inside the marker area), otherwise in the first free space. They get new ids, unique output names (`Roll_2`) and question numbers that continue after the highest one used, so a duplicated 20-question block becomes questions 21-40.
- [[Delete]] or [[Backspace]] (or **Delete**) removes the selection. Locked elements are kept ("Unlock first to delete").
- Copy and paste work inside the designer only.

### Stacking order {#designer-order}
<!-- keywords: bring to front, send to back, order, layer order, z-order, behind -->

Elements later in the list are drawn over earlier ones. **Bring to front** (`Ctrl+]`) and **Send to back** (`Ctrl+[`) change the order. The Layers list shows the front-most element at the top.

### Undo and redo {#designer-undo}
<!-- keywords: undo, redo, history, ctrl z -->

[[Ctrl+Z]] undoes, [[Ctrl+Shift+Z]] or [[Ctrl+Y]] redoes (also the arrow buttons in the top bar). The designer keeps the last 120 steps. A run of quick nudges or stepper clicks, or everything typed in one visit to a box, counts as one step. **Use defaults** and page **Use defaults** have their own **Undo** in the toast as well.

### Zoom and move around {#designer-zoom}
<!-- keywords: zoom, pan, scroll, fit, 100 percent, space drag, wheel, ctrl wheel, pinch, zoom steps, zoom levels, smooth zoom, middle mouse -->

| To | Do |
|---|---|
| Zoom in / out | [[Ctrl+=]] / [[Ctrl+-]] or the magnifier buttons (one step through the zoom levels), or [[Ctrl]] + mouse wheel (zooms at the pointer, each notch about 10 %), or pinch on a trackpad (the page follows your fingers). |
| Fit the whole page | [[Ctrl+0]] or **Fit the page**. |
| Actual size (100 %) | [[Shift+0]] or [[Ctrl+1]], or **100%**. |
| Move around the page | Mouse wheel (with [[Shift]] to scroll sideways), hold [[Space]] and drag, or drag with the middle mouse button. |
| Zoom to one element | Double-click its row in Layers. |

The zoom levels are 20, 25, 33, 40, 50, 60, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 350, 400, 500, 600, 800 and 1000 % (from a zoom in between, for example after **Fit the page**, the first step goes to the next level at least 6 % away); below 20 % and above 1000 % one more step goes to the limits, 16 % and about 1,060 %, where **Zoom out** or **Zoom in** is greyed out. The template drawer zooms the same way (from 5 % to 800 %).

## Layers {#designer-layers}
<!-- keywords: layers, layers list, element list, order, select from list, warning dot -->

The **Layers** tab (bottom right, with the number of elements) lists every element, front-most first, with its icon, name and type.

- Click a row to select the element and scroll the page to it; [[Shift]]+click selects a range, [[Ctrl]]+click adds or removes.
- Hover a row to highlight the element on the page.
- Double-click a row to zoom to the element.
- The padlock locks or unlocks the element; the eye hides or shows it while editing.
- A red or amber dot means the element has an error or a warning.
- **Show all** appears when elements are hidden.

The list follows a selection made on the page. With an empty sheet it says "Nothing on the sheet yet. Add elements from the rail on the left, or drag them onto the page."

## Issues: errors and warnings {#designer-issues}
<!-- keywords: issues, problems, errors, warnings, lint, checks, fix before saving, needs a fix -->

CRATOR checks the sheet after every change. The **Issues** tab (its count is red for errors, amber for warnings) lists the problems, errors first. Click a problem to select the element and scroll to it. Problems about where an element sits (off the page, on a marker's clear space, outside the marker area) have a **Move inside the markers** button; with several such elements, **Move all inside** at the top fixes them in one go. Elements with errors also get a red dashed outline and a red badge with the number of errors on the page; elements with warnings a small amber dot.

![The Issues tab: errors and warnings with the element named under each message, Move inside the markers buttons and Move all inside at the top](shot:designer-issues)

- **Errors** ("N errors to fix before saving") block saving. The sheet would print but could not be read reliably.
- **Warnings** do not stop saving; check them before printing.
- **Needs a fix** (top bar) means the design itself could not be laid out, for example **Column headings** that do not have one heading per option, or markers too large for the paper. The message says what to change; the page keeps showing the last good layout until you fix it.
- With no problems the tab says **No issues**: "The layout is clear of problems. Save it, then print or scan."

### Errors (block saving) {#designer-errors}
<!-- keywords: error list, extends beyond the page edge, too close to a corner marker, inside the rectangle, overlaps, too small to read, touching, output column also used -->

| Message (start) | What it means | Fix |
|---|---|---|
| "Element extends beyond the page edge" | Part of the element is off the paper. | Use **Move inside the markers**, or shrink it. |
| "Element is too close to a corner marker (keep 3 mm clear)" | It touches the clear space around a marker. | Move it away from the corner, or use **Move inside the markers**. |
| "Bubbles and code/zone areas must lie inside the rectangle between the four markers" | Bubbles, a code or a read box cross the frame. | Use **Move inside the markers**, move it, or reduce its size. |
| "Corner markers must be at least 6 mm (now N mm); smaller ones are hard to find on scans" | The markers are too small (older designs). The saved template still prints. | Raise the marker **Size** in the page settings to save the design. |
| "Overlaps ... (this would disturb reading)" | Two elements overlap and at least one is read. | Move one of them. Boxes and lines never count. |
| "Bubbles of N mm are too small to read (minimum 2.5 mm)" | Bubble diameter below 2.5 mm. | Raise **⌀**. |
| "... pitch of N mm leaves bubbles touching" | Spacing too small for the bubble size. | Raise **↔** / **↕**, or lower **⌀**. |
| "Output column 'X' is also used by ..." / "is used twice" | Two outputs share a name. | Rename one (Data tab). |
| "Output name 'X' must not contain '.'", "Output name is empty", "... is too long" | Invalid output name. | Rename it. |
| "Bars are only N mm tall; make the barcode taller" | Barcode bars under 4 mm. | Raise **H**. |
| "Barcode is too narrow for ..." | Bars would be thinner than 0.19 mm. | Make it wider or shorten the data. |
| Code 39 / EAN-13 value messages, "Barcode value is empty" | The fixed text or serial cannot be encoded. | Change the value or the type. |
| "QR data is too long" | The value does not fit any QR size. | Shorten it. |
| "Element has no size" | Width or height is 0. | Give it a size. |

### Warnings {#designer-warnings}
<!-- keywords: warning list, printable margin, small bubbles, tight, font size below 6, quiet zone, thin bars, overlaps, nothing to read, crowded -->

| Message (start) | What it means |
|---|---|
| "Element is outside the area enclosed by the corner markers" | A heading above the frame, or a printed-only element beyond the markers' outer edges. Use **Move inside the markers**. |
| "Element is outside the N mm printable margin" | Printers may not print that strip. |
| "Bubbles of N mm are small; 4-5 mm is easier to fill" | Bubbles between 2.5 and 3.5 mm. |
| "... of N mm is tight; use at least bubble + 1 mm" | Bubbles almost touch. |
| "Font size N pt is below 6 pt and may not print legibly" | Text or instructions in tiny print. |
| "Overlaps ..." | Two printed-only elements overlap. |
| "Quiet zone of N mm is below the 3 mm minimum on each side" | Barcode margin too small. |
| "Bars are N mm tall; 7 mm or more scans more reliably" | Barcode a little short. |
| "Thin bars (N mm) ..." | Barcode works but is narrow for 200 dpi scans: make it wider. |
| "QR modules are N mm; make the code larger" / "QR quiet zone should be at least 4 modules" | QR code small or margin thin. |
| "Contains characters the OMR engine cannot load on Windows yet ..." | Some non-Latin characters in the element. Printing works; reading may fail. |
| "Use plain Latin letters/digits in bubble output names ..." | Non-ASCII output names are read back garbled. |
| "N questions on one page; more than ~250 gets crowded and error-prone" | Consider two sheets. |
| "The sheet has nothing to read yet (add bubbles, a barcode or a zone)" | No reading element yet. |
| "Markers closer than 4 mm to the edge may be cut off by printers" | Raise the marker **Inset**. |
| "Corner markers reach N mm from the page edge; CRATOR looks for them within M mm of the top and bottom on this paper, so scans may not be read. Lower the marker Inset" | Lower the marker **Inset** (or the **Size**) so the markers sit nearer the corners. The design still saves. |

## Preview before printing {#designer-preview}
<!-- keywords: preview, exact preview, preview PDF, print preview, check before printing -->

- **Exact preview** (scan icon, top bar) replaces the editable canvas with the page drawn by the print engine, exactly as it prints. A banner reads "Exact print preview" ("· rendering" while it updates) with **Back to editing**. You can zoom and drag the page around, but not edit; [[Esc]] returns to editing.
- **Preview PDF** opens the print PDF of the sheet as it is now (saved or not) in a new browser tab ("Preparing the PDF preview…" shows while it is made). Codes that read a data column show a sample value, serial numbers show the first number, placeholders such as `{Name}` are shown as written, and a logo element without a picture stays empty, as on the printed sheet. The exact preview shows the same.

Use **Preview PDF** to check fonts, the logo and the overall look on a real page; print one copy at 100 % to check sizes with a ruler.

## Save the sheet {#designer-save}
<!-- keywords: save, ctrl s, saved to your templates, template created, ready to process, use for processing -->

Click **Save** or press [[Ctrl+S]]. If the sheet has errors, CRATOR does not save: a message "Fix N problem(s) before saving" names the first problems and the Issues list opens.

Saving creates (or updates) a template in **My templates**:

- the template that reads the sheet: every bubble block, grid, code and box becomes a field or zone with its output names, at exactly the printed positions;
- the corner marker picture the scanner looks for, and a picture of the straightened sheet that the review screens show under results;
- your uploaded logos and images;
- the design itself, so you can open and change it later.

A green bar confirms "Saved to your templates as **name**" with **Print sheets** and **Use for processing** (selects the template on the Process screen and opens it). The badge switches to **Saved**. The template is ready to process at once: no drawing, no calibration.

Good to know:

- If another template already has the same name, the new one is called `name (2)`, `name (3)` ... Built-in starters keep their names, so a saved starter is usually `Quick test - 50 questions (2)` until you rename it.
- A starter or a built-in template is never overwritten: the first save makes your own copy (the "Starter · saving makes your own copy" note). Later saves update that copy.
- Leaving with unsaved changes asks **Leave without saving?**; closing the browser tab shows the browser's own warning.

### Edit a saved sheet later {#designer-edit-later}
<!-- keywords: edit later, change template, reopen design, update template -->

Open the template's card menu on the Templates screen and click **Edit** (or **Edit design** on the Print screen). Change what you need and save: the same template is updated. Batches processed earlier keep the template they were processed with; process them again if they should use the new version.

> [!WARNING]
> Moving or resizing reading elements, or changing bubble settings, after sheets have been printed makes the template stop matching those printed sheets. When old sheets are still in use, duplicate the template first (card menu > **Duplicate**, which makes `Name (copy)`, then `Name (copy 2)` ...) and edit the copy; renaming and saving an existing template updates it, it does not make a new one.

## Keyboard shortcuts {#designer-shortcuts}
<!-- keywords: shortcuts, keyboard, hotkeys, keys list -->

Press [[?]] (or the keyboard button) to see this list in the designer. [[F1]] opens this chapter of the guide in a new browser tab, so your unsaved sheet stays open.

| Keys | Action |
|---|---|
| [[M]] [[F]] [[X]] [[U]] | Add multiple choice, true / false, matrix match, numeric answer |
| [[R]] [[N]] [[D]] [[C]] | Add roll number, name grid, date, choice |
| [[B]] [[Q]] [[K]] | Add barcode, QR code, ICR boxes |
| [[W]] [[S]] [[P]] | Add handwriting, signature, photo |
| [[T]] [[I]] [[G]] [[L]] [[O]] | Add text, instructions, logo / image, line, box |
| [[Shift]]+click, [[Ctrl]]+click | Add or remove an element from the selection |
| Drag on empty paper | Select everything the box touches |
| [[Ctrl+A]] | Select all (except locked and hidden) |
| [[Esc]] | Clear the selection; leave the exact preview |
| Arrow keys / [[Shift]] + arrow keys | Nudge 0.5 mm / 5 mm |
| [[Shift]] + drag | Move straight across or down |
| [[Ctrl]] + drag or [[Alt]] + drag | Move or resize freely (no guides, no grid; still inside the markers) |
| [[Ctrl+Z]] | Undo |
| [[Ctrl+Shift+Z]] or [[Ctrl+Y]] | Redo |
| [[Ctrl+C]] / [[Ctrl+V]] | Copy / paste |
| [[Ctrl+D]] | Duplicate |
| [[Delete]] | Delete |
| [[Ctrl+/]] | Lock or unlock in place |
| [[Ctrl+S]] | Save |
| [[Alt+A]] [[Alt+H]] [[Alt+D]] | Align left edges, horizontal centres, right edges |
| [[Alt+W]] [[Alt+V]] [[Alt+S]] | Align top edges, vertical centres, bottom edges |
| [[Alt+Shift+H]] / [[Alt+Shift+V]] | Distribute horizontally / vertically |
| `Ctrl+]` / `Ctrl+[` | Bring to front / send to back |
| [[Ctrl+=]] / [[Ctrl+-]] | Zoom in / out |
| [[Ctrl+0]] | Fit the page |
| [[Shift+0]] or [[Ctrl+1]] | Actual size (100%) |
| [[Ctrl]] + wheel | Zoom at the pointer |
| [[Space]] + drag, wheel | Move around the page |
| [[?]] | Shortcut list |
| [[F1]] | This guide chapter, in a new browser tab |

The align keys work by key position, so they work with every keyboard layout.

## Worked example: a 60-question sheet {#designer-example}
<!-- keywords: example, tutorial, step by step, 60 questions, roll number, paper type, set code, name box, how to design -->

Goal: an A4 sheet for a 60-question test with four options, a 6-digit roll number, a paper type (`AA`, `BB`, `CC`, `DD`) and a box for the candidate's name, then 300 blank copies.

1. On the Templates screen click **New template** > **Design a new template**, then **Blank A4 sheet**.
2. Click the sheet name (`Untitled sheet`) and type `Unit test 3`.
3. Turn on the ruler button so you see the margin, the frame and the marker clear space.
4. **Title.** Press [[T]]. In **Text** type `UNIT TEST 3 · MATHEMATICS`, set **Size** to `15` and click **Bold**. Drag it to the top, between the two upper markers.
5. **Roll number.** Press [[R]]. Keep **Digits** at `6` and the write-in boxes on. Drag it to the left under the title. On the Data tab the **Column name** is `Roll` and **Used as** is **Candidate identity**.
6. **Paper type.** Press [[C]]. Set **Heading** to `PAPER TYPE`. In the **Add** box of **Options** type `AA`, `BB`, `CC` and `DD` (each followed by [[Enter]] or a space), then remove the M, F and Other chips (the last chip of a list cannot be removed, so add the new options first). On the Data tab set **Column name** to `Paper_Type` and **Used as** to **Set / booklet code**. Drag it to the right of the roll number.
7. **Name box.** Press [[W]]. Set **Heading** to `CANDIDATE NAME`. On the Layout tab set **W** to about `110`. On the Data tab set **Column name** to `Name`, check that **Read with** is **Offline** (the default) and set **Kind of text** to **Name (letters)**. Place it under the paper type.
8. **Questions.** Press [[M]]. Set **Questions** to `60` and **Blocks across** to `3` (three columns of 20). Leave the options on **A–D**. Drag the block under the roll number; it is about 120 mm wide and 165 mm tall with the default bubbles.
9. **Instructions (optional).** Press [[I]], turn on **Correct / wrong marking guide**, set **W** to about `55` on the Layout tab, and put it in the free space to the right of the questions.
10. Select the title, the roll number and the questions, and press [[Alt+A]] to line up their left edges.
11. Check the Issues button. It should say **No issues**. Fix any errors it lists.
12. Click **Preview PDF** to check the page, then **Save**. The bar "Saved to your templates as Unit test 3" appears.
13. Click **Print sheets** in that bar. Keep **Blank sheets**, set **Number of sheets** to `300`, check the preview and click **Generate PDF · 300 pages**. See [Print sheets](guide:printing-example-blank).

![The finished example sheet: title, roll number, paper type, name box and 60 questions in three blocks](shot:designer-example)

After the test, scan the filled sheets and process them with the `Unit test 3` template. The results have the columns `Roll`, `Paper_Type`, `Name` and `Q1` to `Q60`; in Evaluate, add answer key sets `AA`, `BB`, `CC` and `DD`, and each sheet is graded with the set of its paper type.

> [!TIP]
> Want each sheet printed with the candidate's roll number? On the roll number's Data tab turn on **Fill the bubbles for each candidate**, add a text `{Name}` under the title, then print **From a list** with a class list that has `Roll` and `Name` columns.

## Troubleshooting {#designer-troubleshooting}
<!-- keywords: problem, not working, help, cannot, why -->

### An element stops before where I drag it {#designer-trouble-boundary}
<!-- keywords: cannot drag, stuck, will not move, edge, boundary, outside markers -->

Elements cannot leave the area the corner markers enclose, and reading elements cannot leave the frame between the marker centres. Make room inside the frame (smaller bubbles, fewer columns, a smaller element), or make the markers smaller or closer to the edge (**Inset**) to enlarge the frame. See [The marker frame](guide:designer-frame).

### Save does nothing, or says "Fix N problems before saving" {#designer-trouble-save}
<!-- keywords: cannot save, save blocked, not saved, fix problems -->

The sheet has errors. Open the **Issues** tab (or click the red errors button in the top bar), click each error to jump to its element and fix it. Warnings never block saving. If the message is "Not saved" with another reason, the text says what went wrong; your design stays open, so nothing is lost.

### The top bar says "Needs a fix" {#designer-trouble-needs-fix}
<!-- keywords: needs a fix, could not be laid out, red banner -->

A setting is invalid and the page cannot be drawn (the red banner on the canvas repeats the message). Typical causes: **Column headings** that do not have one heading per option, or markers too large for the paper. Undo the last change ([[Ctrl+Z]]) or correct the setting named in the message.

### An element does not move or cannot be deleted {#designer-trouble-locked}
<!-- keywords: locked, cannot move, cannot delete, clicks pass through -->

It is locked: clicks pass through it, and the options bar says "Locked in place". Select it in the **Layers** list and press [[Ctrl+/]], or click its padlock.

### An element has disappeared from the page {#designer-trouble-hidden}
<!-- keywords: element missing, hidden, invisible, gone -->

It may be hidden while editing (crossed-out eye in Layers), behind a larger element with a fill, or deleted. Click **Show all** in Layers, check the stacking order (**Bring to front**), or undo.

### A letter key types into a box instead of adding an element {#designer-trouble-keys}
<!-- keywords: shortcut not working, letter keys, keyboard shortcut does nothing -->

Shortcuts are off while a text or number box has the focus. Press [[Esc]] or click empty canvas, then press the key.

### The letters inside the bubbles are missing {#designer-trouble-letters}
<!-- keywords: bubble letters missing, empty circles, option letters not shown -->

Letters go inside bubbles only when **Letters inside bubbles** is **Show** (page settings, Look) and every option has at most 2 characters. For longer options use **Option letters above columns**, or **Option text** **Beside the bubble** for a choice.

### The logo is missing from the PDF {#designer-trouble-logo}
<!-- keywords: LOGO placeholder, dashed LOGO box, logo box prints, missing logo, empty logo area -->

The logo element has no picture yet. On the canvas it shows as a dashed **LOGO** box, but nothing prints there, so the PDF has an empty space. Select it and click **Upload image**, or delete the element.

### My saved template has "(2)" in its name {#designer-trouble-name}
<!-- keywords: name (2), duplicate name, renamed -->

Another template already had that name. Rename the sheet in the top bar and save again; the template is updated, not duplicated.

### The scans of the printed sheets are not read correctly {#designer-trouble-reading}
<!-- keywords: reading errors, wrong answers, misread, alignment -->

Check how the sheets were printed first: they must be printed at 100 % scale with all four markers fully on the paper (see [Print the PDF on paper](guide:printing-paper-tips)). Also check that the scans are 200 dpi or more and that the right template was chosen on the Process screen.
