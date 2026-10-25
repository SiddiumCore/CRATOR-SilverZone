---
id: printing
title: Print sheets
icon: Printer
summary: Turn a designed template into a print-ready PDF: blank sheets with serial numbers, or one personalised sheet per row of a CSV or Excel list, with checks, page preview and printing tips.
keywords: [print, printing, PDF, print sheets, generate PDF, mail merge, personalised sheets, class list, CSV, Excel, XLSX, serial numbers, copies, printer settings]
---

## What printing does {#printing-overview}
<!-- keywords: print, PDF, print run, blank sheets, from a list -->

The Print screen turns a template made in the [sheet designer](guide:designer-overview) into one PDF file, ready for any printer. Each page of the PDF is one answer sheet. You can print:

- **Blank sheets**: identical sheets, each with its own serial number and page number where the design asks for one;
- **From a list**: one sheet per row of a CSV or Excel file, with barcodes, QR codes, pre-filled roll numbers and text such as the candidate's name taken from the row.

CRATOR checks the whole run before it writes anything (missing columns, values that do not fit a barcode or a grid), shows any page exactly as it will print, and writes the PDF in the background with a progress bar.

> [!NOTE]
> Only templates made in the designer can be printed. A template drawn on a scan has no printable artwork; the Print screen then says **This template has no printable artwork** and offers **Back to templates** and **Design a new template**. Print your original sheet for those.

## Open the print screen {#printing-open}
<!-- keywords: open print, print button, print sheets menu -->

| From | Click |
|---|---|
| The designer | **Print** in the top bar, or **Print sheets** in the green bar after saving. Unsaved changes are saved first (**Save before printing?** > **Save and print**), because printing always uses the saved template. |
| The Templates screen | The card menu (**...**) > **Print sheets**. Greyed out for templates without a design. |

The top bar shows **Print sheets**, the template name, a back arrow (**Back to templates**), a **?** button (**Guide: Printing**) that opens this chapter in a new browser tab, and **Edit design**, which opens the template in the designer. [[F1]] also opens this chapter in a new tab.

## A quick tour {#printing-tour}
<!-- keywords: print screen layout, settings, preview -->

![The Print screen: settings on the left, the page preview with the page navigator on the right](shot:printing-tour)

The left column holds the settings, top to bottom: **What to print**, **Serial numbers** (only when the design has a serial-number barcode or QR code), **Check**, **Save to**, and the **Generate PDF** button. The right side shows the selected page as it will print, with a page navigator under it.

## What to print {#printing-what}
<!-- keywords: what to print, blank sheets, from a list, mode -->

Choose **Blank sheets** or **From a list** at the top. **Use defaults** in this section puts the number of sheets (blank) or the copies of each sheet (list) back to 1; the "Defaults restored" message has **Undo**.

### Blank sheets {#printing-blank}
<!-- keywords: blank sheets, number of sheets, identical sheets, 10 50 100 500 1000 -->

"Identical sheets, each with its own serial number and page number where the design asks for one."

| Control | What it does | Limits |
|---|---|---|
| **Number of sheets** | How many sheets to print. Type a number, use **-** / **+**, or [[↑]] / [[↓]] in the box ([[Shift]] for 10 at a time). | 1 to 100,000 |
| **10**, **50**, **100**, **500**, **1,000** | Quick choices for the number of sheets. | |

In a blank run, a barcode or QR code that reads a data column is left blank, a pre-filled grid stays empty, and a text placeholder such as `{Name}` prints nothing. The **Check** section lists each of them as a warning, and the page preview shows them exactly like that. Serial numbers, `{page}`, `{pages}` and `{serial}` work as usual; `{copy}` counts the sheets like `{page}`.

### One sheet per row of a list {#printing-list}
<!-- keywords: from a list, data list, upload CSV, Excel, class list, candidate list, one per row, personalised -->

"One sheet per row. Barcodes, QR codes, pre-filled grids and text placeholders read the matching columns."

1. Choose **From a list**.
2. Drop a CSV or Excel file on the box (**Drop a CSV or Excel file**, "First row = column names, e.g. Roll, Name"), or click **Choose file**.
3. CRATOR reads the file and shows its name with "N rows · M columns", the first five rows in a small table ("+ N more rows" below it), and which columns the design reads.

![From a list: the uploaded file, the columns the design reads with ticks, and the first rows](shot:printing-list)

| Control | What it does |
|---|---|
| **Replace** | Choose another file. |
| Bin icon (**Remove list**) | Forget the file. |
| **This design reads** | One chip per column the design uses (barcode and QR columns, pre-filled grids, text placeholders). A tick means the column was found in your file, a cross that it is missing. Without a file the chips have no mark. |
| Sample table | The first rows of the file; the columns the design reads are highlighted. |
| **Copies of each sheet** | How many copies of each row's sheet (1 to 100). Copies follow each other: row 1 copy 1, row 1 copy 2, row 2 copy 1 ... |

The **Generate PDF** button stays disabled until a list is uploaded ("Upload a list first, or switch to blank sheets.").

### Prepare the CSV or Excel list {#printing-list-file}
<!-- keywords: CSV format, Excel format, xlsx, header row, column names, leading zeros, delimiter, semicolon -->

- **File types**: `.csv`, `.txt` or `.tsv` (comma, semicolon, tab or `|` separated; detected automatically), and Excel `.xlsx` or `.xlsm` (the first or active sheet). Old `.xls` files are not supported: save them as `.xlsx` or `.csv`.
- **Size**: up to 40 MB and 200,000 rows.
- **First row = column names.** Use the names the design reads, for example `Roll` and `Name`. Upper and lower case do not matter (`roll` matches `Roll`), but spelling and spaces do.
- Empty rows are skipped. A column without a name becomes `Column1`, `Column2` ...; a repeated name gets `_2`.
- **Leading zeros** are kept in CSV files (`004233` stays `004233`). In Excel, a number keeps its leading zeros only when the cell has a format such as `000000`; otherwise format the column as text or save as CSV.
- Excel dates arrive as `2010-08-15`, which a pre-filled date grid understands.
- Text in UTF-8 (with or without BOM) and in Windows encodings is read.

An uploaded list is kept for seven days; after that the screen says "The data list has expired. Upload it again."

Example of a class list (as a spreadsheet; in a CSV file each row is one line with the values separated by commas, starting with the header line `Roll,Name,Paper_Type`):

| Roll | Name | Paper_Type |
|---|---|---|
| 104201 | Asha Rao | AA |
| 104202 | Dev Mehta | BB |

> [!EXAMPLE]
> With the roll number grid pre-filled from `Roll`, a text `{Name}` on the sheet and copies set to 1, this list prints two sheets: the first with `104201` filled in and "Asha Rao" printed, the second with `104202` and "Dev Mehta". The `Paper_Type` column is ignored unless the design reads it.

### How columns reach the sheet {#printing-columns}
<!-- keywords: columns, placeholders, barcode column, prefill column, mapping, match columns -->

Three kinds of design elements read the list. You set them up in the designer:

| In the design | Set up where | What each sheet gets |
|---|---|---|
| Barcode or QR code with **Data column** | Content tab, **What it encodes** ([details](guide:designer-code-source)) | A code with the row's value. An empty value leaves the code blank. |
| Roll number, name grid, date or choice with **Fill the bubbles for each candidate** | Data tab, **Pre-print from the data list** ([details](guide:designer-prefill)) | The bubbles already filled (and the characters written in the boxes). |
| Text with `{Column}` placeholders | Text element ([details](guide:designer-placeholders)) | The row's value in place of the placeholder. |

Columns of the list that the design does not read are simply ignored.

### Copies of each sheet {#printing-copies}
<!-- keywords: copies, duplicate sheets, two copies per student, copy number -->

Use copies when every candidate needs more than one sheet, for example an answer sheet and an office copy. Each copy is a separate page: it gets its own serial number and page number, and `{copy}` prints 1, 2 ... on it. The page count is rows × copies.

## Serial numbers {#printing-serials}
<!-- keywords: serial numbers, sheet number, numbering, prefix, start, digits, step, first last -->

This section appears when the design has a barcode or QR code set to **Serial number**. It names the codes ("Used by barcode “...”, QR “...”. Each page gets the next number.") and lets you change the numbering for this print run without editing the design. The number boxes work like the others: type, **-** / **+**, or [[↑]] / [[↓]] ([[Shift]] for 10 at a time).

When the design has several serial-number codes, the help adds: "The boxes show the settings of “...”; a value you change here applies to all N serial codes." The boxes start with the settings of the first code; a value you type replaces that setting for every serial code, while the settings you leave alone stay as each code has them in the design.

| Field | What it does | Limits |
|---|---|---|
| **Prefix** | Text in front of the number, for example `UT3-`. | up to 24 characters |
| **Start** | The first number. | 0 to 999,999,999 |
| **Digits** | Minimum number of digits; shorter numbers get leading zeros. | 1 to 30 |
| **Step** | How much the number grows per page. | 1 to 1000 |

Below the fields: "First `UT3-0001` · Last `UT3-0300`" (only "First" for a one-page run). **Use defaults** puts back the numbering saved in the design (with **Undo** in the message). The values you change apply to every serial-number code on the sheet and to the `{serial}` placeholder.

> [!TIP]
> Printing a second batch later? Set **Start** to the number after the last sheet of the first batch (the first batch's **Last** value + 1), so no two sheets share a number.

![The Serial numbers section with the first and last numbers of the run](shot:printing-serials)

## Check: page count and problems {#printing-check}
<!-- keywords: check, page count, problems, warnings, errors, no problems found, missing column -->

**Check** shows the number of pages ("N rows × C copies", "N blank sheets", or "Upload a list to count pages") and the result of checking every row against the design. It updates a moment after each change; a small spinner shows while it works.

- **No problems found.**: ready to print.
- **Errors** (red) block printing ("Fix the problems above to print."). The PDF would contain unreadable or wrong sheets.
- **Warnings** (amber) do not block printing; read them to make sure the result is what you want.

When a problem concerns rows, the row numbers are listed (the first eight, then "…"), and the message ends with the number of rows, for example "(12 rows)". Row 1 is the first row under the header, and empty rows are counted, so the numbers match the rows of your file.

| Message (start) | Kind | What to do |
|---|---|---|
| "Barcode '...': column 'X' is not in the data list" (also QR codes) | Error | Rename the column in your file, or change the column in the design. |
| "'...': prefill column 'X' is not in the data list" | Error | Same. |
| "Barcode '...' has no data column selected" | Error | Choose a column in the designer. |
| "'...': '1234567' has 7 characters but the grid has 6" | Error | Shorten the values or add digits/letters to the grid. |
| "'...': 'AB12' contains characters other than digits" | Error | A roll number grid takes digits only. |
| "'...': 'X' is not one of the options" | Error | A pre-filled choice needs one of its options (upper/lower case does not matter). |
| "'...': 'Aug 2010' is not a date in the DDMMYYYY layout" | Error | CRATOR cannot read the value as a date. Use dates such as `15/08/2010`, `2010-08-15` or digits in the grid's order (`15082010`). |
| "'...': '31/02/2010' is not a real date (check the day and month)" | Error | The value looks like a date but that day does not exist (31 February, month 13, 29 February outside a leap year). Correct the date in the list. |
| "'...': '...': '3' cannot be marked in position 5" | Error | The grid has no bubble for that character in that position (for example a year starting with 3 in a date grid). Correct the value. |
| "Barcode '...': ..." (cannot encode, EAN-13 digits) | Error | The value cannot be printed with this barcode type. |
| "Barcode '...': '...' is too long for a N mm wide barcode" | Error | Make the barcode wider in the designer or shorten the values. |
| "QR code '...': value is too long to encode" | Error | Shorten the values. |
| "Design problem: ..." | Error | The saved design has a layout error, which can happen with a template saved before a check became stricter. Click **Edit design**, fix the errors in the Issues list and save. |
| "Corner markers are smaller than 6 mm; they may be hard to find on poor scans" | Warning | The template was designed before the 6 mm minimum. It still prints, so new copies match the sheets already in use. For a new sheet design, raise the marker **Size** in the designer (**Edit design**). |
| "... reads column 'X' but no data list is attached; it will be left blank" | Warning | Expected for blank sheets; upload a list if the code should be filled. |
| "... is prefilled from column 'X' but no data list is attached; it will print empty" | Warning | Same, for pre-filled grids. |
| "Text placeholder {X} needs a data list; it prints empty" | Warning | Same, for text. |
| "Text placeholder {X} is not a column in the data list; it prints empty" | Warning | Check the column name. |
| "... empty 'X' value, the code will be left blank" / "the grid prints unfilled" | Warning | Some rows have no value in that column. |
| "Barcode '...': value 'X' appears more than once" | Warning | Two rows have the same value; usually a mistake in the list. Each repeated value has its own line with all its rows. |
| "Barcode '...': more values appear more than once" | Warning | More than ten values repeat (the rest are listed together); often the wrong column is chosen for the code. |
| "Serial numbers outgrow N digits (last is ...)" | Warning | Raise **Digits** so every number has the same length. |
| "Corner markers reach N mm from the page edge; CRATOR looks for them within M mm of the top and bottom on this paper, so scans may not be read. Lower the marker Inset" | Warning | The template's corner markers sit too far from the corners to be found on scans. Click **Edit design** and lower the marker **Inset**. |
| "Every sheet gets the same serial number ... (the serial step is 0)" | Warning | The serial numbers do not count up, so every sheet prints the same number. Set **Step** to 1 or more. |
| "Serial numbers go below zero (first is ..., last is ...)" | Warning | The serial numbers count down below zero. Raise **Start**, or set **Step** to 1 or more. |
| "QR code '...': '...' makes very small modules; enlarge the code" | Warning | Make the QR code larger in the designer. |
| "N pages is a very large print job; consider splitting it" | Warning | More than 20,000 pages: split the list. |

![The Check section listing a missing column and empty values with their row numbers](shot:printing-check)

## Preview any page {#printing-preview}
<!-- keywords: preview, page preview, page navigator, next page, previous page, go to page -->

The right side shows the selected page rendered by the print engine, with the right roll number, name, codes and serial number for that page.

| Control | Key | What it does |
|---|---|---|
| **First page (Home)** | [[Home]] | Page 1. |
| **Previous page (←)** | [[←]] or [[PageUp]] | One page back. |
| **Page** box | | Type a page number and press [[Enter]]. |
| **Next page (→)** | [[→]] or [[PageDown]] | One page forward. |
| **Last page (End)** | [[End]] | The last page. |

Under the navigator, a list run shows which row the page comes from, for example "Row 37 · copy 2 of 2 · Roll 104237 · Name Riya Sen" (the columns the design reads, or the first two columns). A blank run shows "Exactly as it will print, including serial numbers and page numbers."

What the preview shows in each case:

| Situation | Codes and grids fed from a list, `{Name}`-style text | Caption under the navigator |
|---|---|---|
| **Blank sheets** | Exactly as printed: such codes are blank, pre-filled grids empty, column placeholders print nothing. | "Exactly as it will print, including serial numbers and page numbers." |
| **From a list**, no list uploaded yet | Sample values (a sample code, placeholders shown as written) so you can see where the list's data will go. | "Sample values show where the list's data will print. Upload a list to see each page." |
| **From a list** with a list | The real values of the page's row. | The row, the copy and its values. |

In every case a logo element without a picture stays empty, as on the printed sheet.

## Save to: folder and file name {#printing-save-to}
<!-- keywords: output folder, save location, file name, downloads, CRATOR-Print, change folder -->

| Control | What it does | Default |
|---|---|---|
| Folder | Where the PDF is written. **Change** opens a folder picker ("Choose where to save the PDF"); the x button goes back to the default. | **Downloads › CRATOR-Print** (the `CRATOR-Print` folder in your Downloads folder; created when needed) |
| **File name** | The PDF name, without `.pdf` (up to 100 characters). | the template name with the date and time, for example `Unit test 3 2026-10-04 0930` |

CRATOR never overwrites an earlier PDF: if the name is taken, it writes `name (2).pdf`, `name (3).pdf` ... After each PDF the file name moves on to a fresh date and time, unless you typed your own name.

## Generate the PDF {#printing-generate}
<!-- keywords: generate PDF, progress, cancel, PDF ready, open PDF, open folder, print again -->

Click **Generate PDF · N pages**. The button is disabled while the check runs, when there are errors, or when **From a list** has no list yet.

- **While it works**: "Page X of Y" with a progress bar and **Cancel**. Large runs are fast: thousands of pages take seconds, a little longer when every page has its own QR code. Cancelling writes no file ("Printing was cancelled. No file was written.").
- **When it is done**: a "PDF ready" message, and a panel with **PDF ready**, the number of pages and seconds, the full path, and:
  - **Open PDF**: opens the file in your PDF viewer, to print it;
  - **Open folder**: opens the folder that holds it;
  - **Print again**: writes another PDF with the current settings;
  - the x (**Dismiss**) closes the panel.
- If a pre-filled grid could not be filled on some pages, a warning "N pages printed with a problem" lists the first ones (for example "Page 12: ..."). Those grids were left unfilled on those pages. The check catches such values before printing, so this is rare.
- If the PDF could not be written, "The PDF was not created" explains why (for example a folder you are not allowed to write to). Nothing half-written is left behind: the file only appears when it is complete.

![The finished print run with Open PDF, Open folder and Print again](shot:printing-done)

**Open PDF** and **Open folder** only work for PDFs made in the current CRATOR session; for older files, open the folder yourself.

## Print the PDF on paper {#printing-paper-tips}
<!-- keywords: printer settings, scale 100, actual size, fit to page, shrink, paper size, A4, Letter, margins, print quality, toner saver, duplex, photocopy -->

How the PDF is printed decides how well the sheets are read. In the print dialog of your PDF viewer:

- **Scale: 100 %** ("Actual size"). Do not use **Fit to page**, **Shrink oversized pages** or any custom scale. Scaling moves every bubble, can cut off the corner markers, and makes barcodes and bubbles smaller than the checks assumed.
- **Paper size** in the printer equal to the design's paper (A4, A5, Letter or Legal, portrait or landscape as designed). Printing an A4 PDF on Letter paper cuts off a strip.
- **One page per sheet**: no "multiple pages per sheet", no booklet mode. Single-sided is safest; with duplex, make sure the back side stays empty.
- **Normal or high quality**, not draft or toner saver: markers, bubble outlines and barcodes must be solid black.
- Print **one test sheet** first: check that all four corner markers are complete with white space around them, measure a bubble with a ruler, fill it in, scan it and try it with [Test on sample sheets](guide:templates-test) before printing the batch.
- **Photocopies**: copy at 100 % from a clean original; avoid copies of copies, which blur barcodes and shift sizes.
- **Scanning later**: scan at 200 dpi or more (300 dpi for small barcodes), in colour or greyscale, with the whole sheet including all four markers on the image.

## Examples {#printing-examples}
<!-- keywords: example, how to print, step by step -->

### 300 blank sheets with serial numbers {#printing-example-blank}
<!-- keywords: example blank, 300 sheets, serial numbered sheets -->

The sheet has a QR code set to **Serial number** with prefix `UT3-` and 4 digits.

1. Open the template's Print screen and keep **Blank sheets**.
2. Set **Number of sheets** to `300` (type it, or click **100** and change it).
3. In **Serial numbers** check "First `UT3-0001` · Last `UT3-0300`".
4. **Check** says **No problems found.** (or only warnings you expect).
5. Look at page 1 and the last page ([[End]]) in the preview.
6. Click **Generate PDF · 300 pages**, then **Open PDF** and print at 100 % scale.

### Personalised sheets for a class list {#printing-example-list}
<!-- keywords: example list, personalised, pre-printed roll number, names on sheets -->

The sheet has a roll number grid with **Fill the bubbles for each candidate** from `Roll`, a text `{Name}`, and a barcode reading `Roll`.

1. Export the class list from your school system as CSV or Excel with the columns `Roll` and `Name` (header in the first row).
2. On the Print screen choose **From a list** and drop the file.
3. Check that **This design reads** shows a tick on `Roll` and `Name`.
4. Read the **Check** list: fix rows with roll numbers that are too long or contain letters, and rows with an empty roll number (their grid and barcode would print empty). Rows with an empty name simply print no name.
5. Step through a few pages: the caption under the preview shows the row, roll number and name of each page.
6. Click **Generate PDF**. Each candidate gets a sheet with the roll number already filled, the name printed and a matching barcode.

## Troubleshooting {#printing-troubleshooting}
<!-- keywords: print problem, cannot print, generate disabled, error, missing -->

### Generate PDF is greyed out {#printing-trouble-disabled}
<!-- keywords: generate disabled, button grey, cannot generate -->

One of these applies: **From a list** is chosen but no list is uploaded; **Check** lists errors (red); the check is still running; the check itself failed (a red message under **Check**); or a PDF is being written. Upload a list or switch to **Blank sheets**, and fix the errors shown.

### "Column 'X' is not in the data list" {#printing-trouble-column}
<!-- keywords: column not found, missing column, header name -->

The design reads a column that your file does not have, or has under another name. Compare the chips under **This design reads** with the header row of your file. Either rename the column in the file (spelling and spaces matter, case does not) and upload it again, or change the column in the designer (**Edit design**).

### Roll numbers lost their leading zeros {#printing-trouble-zeros}
<!-- keywords: leading zeros missing, Excel removes zeros, 004233 -->

Excel stores `004233` as the number 4233 unless the column is formatted as text or with a `000000` format. Fix the format in Excel, or save the list as CSV, and upload it again. For a pre-filled roll number grid you can also choose **Pad with zeros** in the designer.

### The barcode or name is empty on the printed sheets {#printing-trouble-empty}
<!-- keywords: barcode blank, name not printed, placeholder empty -->

You printed **Blank sheets** (data columns print empty), the column is missing from the list, or those rows have no value. The **Check** warnings name the cause and the rows.

### "Template could not be opened" or "This template has no printable artwork" {#printing-trouble-template}
<!-- keywords: cannot open template, no printable artwork, drawn template -->

The template was deleted, or it was drawn on a scan and has no design to print. Go back to the Templates screen and pick a template made in the designer.

### The printed sheets are not read well {#printing-trouble-reading}
<!-- keywords: misread printed sheets, scale problem, markers cut -->

Almost always a printing setting: the PDF was scaled ("Fit to page"), printed on other paper, or in draft quality. Reprint one sheet following [Print the PDF on paper](guide:printing-paper-tips) and compare.
