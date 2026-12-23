---
id: results
title: Review results
icon: ListChecks
summary: Find flagged sheets, check them against the scan, correct values, verify, act on many sheets at once and save clean result files.
keywords: [results, review, flagged, needs review, correct, edit, verify, export, csv, excel, filter, handwriting, bulk, sheet viewer]
---

## What the Results screen is for {#results-overview}
<!-- keywords: review screen, check sheets, correct answers, flagged sheets, purpose -->

After a batch is processed, every sheet is either **OK**, **Needs review** or **Error**. The Results screen is where you:

- see every batch you have processed (the results list),
- open a batch and find the sheets that need a look, with filters such as **Multiple marks** or **Unclear handwriting**,
- compare each value with the scan side by side and correct it,
- mark sheets as checked (**verified**),
- correct or verify many sheets in one go,
- write the corrections into the CSV, Excel and Access files.

CRATOR never re-reads bubbles on this screen. It shows what was read during processing, laid over the scan, and keeps your corrections in a separate layer, so you can always see what was read and what a reviewer changed.

> [!TIP]
> Open it from the sidebar ([Results](app:results)), or click **Review N flagged sheets** when a run finishes on the Process screen. That button opens the batch with the **Needs attention** filter already on. A batch under **Recent results** on the Process screen opens here too.

## The results list {#results-list}
<!-- keywords: run list, recent runs, batches, results folders, history, list of results -->

Open **Results** in the sidebar without choosing a batch and you see the list of results CRATOR knows about. A batch is added to the top of the list when it finishes processing, or when you open its folder with **Open results folder**, so the batch processed or opened most recently comes first.

![The results list: two named batches, one of them at Google with its AI progress bar, Check now and Open results folder, and the row menu with Rename](shot:results-list)

| Column | What it shows |
|---|---|
| **Results** | The batch's name, if it has one (see [Name a batch](guide:results-batch-name)), else the results folder name; below it the folder name (for a named batch) and the full path (long paths are shortened in the middle; hover to see all of it). |
| **Template** | The template the batch was processed with. |
| **Sheets** | How many sheets the batch has. |
| **Flagged** | Sheets that need review plus sheets with an error, as they are now. A green `0` means nothing is left to check. Corrections and verified sheets lower this number; handwriting read later can raise it. |
| **AI** | The batch's Google batch, if it has one: *Packing for Google*, *At Google · checked 2 min ago*, *Google's queue is full*, *AI's answers in* and so on (hover for more; see [Google batch: AI at half price](guide:results-google-batch)). A dash: none. |
| **Processed** | When the run started. |
| **⋯** | The row menu (see below). |

Click a row (or move to it with [[Tab]] and press [[Enter]] or [[Space]]) to open that batch in the review screen.

While a batch waits for Google, the list follows it by itself, and **Check now** at the top asks Google about every waiting batch at once; when a batch's AI answers arrive, a message says so. The list keeps up to 200 results, and never drops a batch that is still waiting for AI. Folders that were deleted or moved, or that no longer contain CRATOR results, are left out of the list automatically. If you have not processed anything yet, the list says **No results yet** and offers a **Process sheets** button.

The small **?** next to the **Results** title (tooltip *Guide: Review results*) opens this chapter. [[F1]] does the same anywhere on the Results screen.

### Open a results folder {#results-open-folder}
<!-- keywords: open results folder, earlier run, old results, another computer, browse, picker -->

**Open results folder** (top right) opens a folder picker titled *Open a CRATOR results folder*. Choose the folder of an earlier CRATOR batch, the one that contains its `.crator` folder: for a batch named after its bundles, its folder in the output folder's **Batches** folder (for example `2. Output\Batches\E2_E4_M3_M5`); for a batch processed before 11 November 2026, its results folder (with the CSV file). The batch is added to the top of the list and opens at once.

Use it when:

- the results were made on another computer and copied to yours (copy the whole folder, including `.crator`),
- you removed a batch from the list and want it back,
- a link from somewhere else says the folder "is not known to CRATOR".

If the folder has no run record, CRATOR says *That folder has no CRATOR results (.crator record). Choose the output folder of a CRATOR run.*

### Row menu: Rename, Grade, Open folder, Remove from list {#results-row-menu}
<!-- keywords: remove from list, forget, delete result, open folder, grade, more actions, rename, name -->

The **⋯** button at the end of each row has four commands:

| Command | What it does |
|---|---|
| **Rename…** | Gives the batch a name, shown in the list instead of the folder's (see [Name a batch](guide:results-batch-name)). |
| **Grade** | Opens the batch on the [Evaluate](app:evaluate) screen to set an answer key and grade it. |
| **Open folder** | Opens the batch's folder in File Explorer (Finder on a Mac): for a batch named after its bundles, the output folder with its CSV, Excel and Access folders. |
| **Remove from list** | Takes the batch off the list after you confirm *Remove from the list?* with **Remove**. The message says it plainly: *Files on disk are kept. You can open the folder again later.* Nothing is deleted. |

> [!NOTE]
> To delete results for good, delete the batch's folder in File Explorer (for a batch named after its bundles, its folder in **Batches**, and its files in **CSV**, **Excel** and **Access**). CRATOR then drops it from the list by itself.

## The review screen at a glance {#results-review-tour}
<!-- keywords: review screen layout, tour, table, scan, editor, panels -->

Open a batch and the review screen fills the window:

![The review screen: top bar, filters and table on the left, the scan and the field editor on the right](shot:results-review)

1. **Top bar**: the batch name, a **?** guide link, the counts, the handwriting button (when it can help), **Grade**, **Save result files**, the folder menu and, once handwriting has been read, the **⋯** menu.
2. **Search and filters**: narrow the table to the sheets you want to look at.
3. **Sheet table**: one row per sheet, one column per value, with problem cells coloured.
4. **Sheet viewer**: the scan of the open sheet with every mark, field and zone drawn over it.
5. **Field editor**: to the right of the scan. The value of the selected field, with bubbles to click or a box to type in, and chips for every field of the sheet.

In a narrow window the table moves above the scan instead of beside it.

The first sheet in the list opens by itself. Click any row to open another sheet, or click a cell to open that sheet and zoom straight to that field.

## Top bar {#results-top-bar}
<!-- keywords: top bar, header, back, batch name, template name -->

From left to right:

| Control | What it does |
|---|---|
| **<** (*All results*) | Back to the results list. When you came from a student on the Evaluate screen, a **Back to …** button takes its place (see [Back to Evaluate](guide:results-back-to-evaluate)). |
| Batch name | The results folder name. The template name is shown next to it in grey. |
| **?** (*Guide: The review screen*) | Opens this guide at [The review screen at a glance](guide:results-review-tour). |
| **Intelligence** | A switch, on batches read with Second mark **Decide**: on (the answers by the team's marking rules; how a new batch opens) or off (the standard reading). The result files follow it. See [Intelligence](guide:results-intelligence). |
| Counts | **N OK**, **N to review** and, when there are any, **N errors** (see below). |
| **Read handwriting**, **Continue reading handwriting (n left)** or **Retry handwriting (n)** | Reads the handwriting boxes of this batch now. Shown only when it is useful; see [Which button you see](guide:results-handwriting-buttons). While a reading runs, the button shows its progress (*Reading 120/1,289*) and **Stop reading** appears beside it. |
| **Grade** | Opens this batch on the Evaluate screen. |
| **Save result files** | Rewrites the result files (CSV, Excel, Access) with every correction. |
| Columns icon (*Column order*) | The order and titles of the columns in the result files, CRATOR's own too. See [Column order](guide:results-column-order). |
| Two-pages icon (*Save readings*) | On batches read with Second mark **Decide**: saves the batch with the intelligent answers, the standard reading or both, as Excel or CSV files of their own. See [Save readings](guide:results-save-readings). |
| Folder icon (*Open files*) | Opens the results folder or one of its files. |
| **⋯** (*More actions*) | **Read handwriting again offline…** and **Read the boxes set to AI with AI…** (when a box is set to AI and AI is set up). Shown once a handwriting reading of the batch has finished; see [Read all handwriting again](guide:results-handwriting-again). Once AI has read the batch, the paid sends are only here, marked *(paid)*, and each asks first with what it would cost; see [When AI has already read the batch](guide:results-ai-answers-in). |

Under the top bar a line may say that a handwriting box holds several values, which only AI can read, with **Read with AI** (or **Add an AI key**); see [Boxes only AI can read](guide:results-handwriting-ai). Once AI has read the batch, a green notice says so instead: when, for how many sheets, and what it cost; see [When AI has already read the batch](guide:results-ai-answers-in).

While you have sheets ticked, the top bar turns into the bulk-action bar (same height, so nothing jumps). See [Act on several sheets at once](guide:results-bulk).

### Sheet counts {#results-counts}
<!-- keywords: ok count, to review count, errors count, badges, how many -->

- **N OK**: sheets with no problem left, including verified sheets.
- **N to review**: sheets with at least one flag (status *Needs review*).
- **N errors**: sheets CRATOR could not read properly (corner markers not found, alignment unsure, printed on another form, or the image could not be opened). Hidden when there are none. AI cannot read them either and they are never sent to AI, so they are never a reason to read with AI. Correct them on this screen, scan them again, or process them with the right template (pointing at the count says so).

The counts change as you work: correct the last flagged field of a sheet, or verify it, and it moves from *to review* to *OK*. They also follow the **Intelligence** switch.

### Intelligence: the standard reading and the marking rules {#results-intelligence}
<!-- keywords: intelligence, intelligent answers, normal answers, decide, marking rules, two readings, AB|B, pipe, switch, toggle, standard reading, flag if strong, pre-intelligence, result files, excel answers -->

A batch processed with Second mark **Decide** (the default) is read twice, at the same time: the standard way (as **Flag if strong**: every mark dark enough to be an answer counts, and two answers to a question are flagged *Multiple marks*) and by the team's marking rules (**Decide**: every question answered; see [Decide: which marks count](guide:drawer-decide-rules)). The **Intelligence** switch in the top bar chooses which one the screen shows:

- **On** (how a new batch opens): the marking rules' answers, final and not flagged. A and B filled alike read *AB*. A dark B beside a clearly lighter A, or beside the trace of an erased A, reads *B*. When A is filled and crossed out and B is filled, the answer is *B*. The tail of a tick in the next bubble does not count. A bubble that is the only one marked is the answer, even when it is crossed out. Click a bubble to correct an answer. A one- or two-bubble field the rules cannot compare (such as **Absent**) keeps the standard reading's flags.
- **Off**: the standard reading, which shows every problem. Two dark marks read *AB* and are listed under **Multiple marks**, also when one of them is crossed out; an answer with a faint mark beside it (an erased answer, a smudge, a dot), or a faint mark in a question left blank, is listed under **Unclear marks**.

The answers in the table and the editor, the marks on the scan, the flags, the filters, the counts and the result files all follow the switch, and so does grading on the Evaluate screen. The switch is kept with the batch: it is the same when you open the batch again, and the Evaluate screen says which answers it grades (**Normal answers** or **Intelligent answers**). A correction you make stands in both readings.

The result files (CSV, Excel and Access) hold the reading the switch shows: one answer per question, with the `Status`, `Review Notes` and Excel colours of that reading, and the Excel **Run info** sheet says which (*Answers*). Turning the switch writes the batch's result files again, and a message says so, for example *CSV and Excel now hold the intelligent answers.* A file open in Excel keeps its previous answers and the message names it: close it, then click **Save result files**. A roll number, name, date or paper type that is combined into one value is read the usual way in both readings. To keep both readings side by side, use [Save readings](guide:results-save-readings).

A batch processed with another Second mark (**Ignore it**, **Flag if strong**, **Always flag**), or before both readings existed, has one reading and no switch: process it again with **Decide** to get both. A batch keeps the answers it was read with: one read with CRATOR 2.6.3 or earlier has the answers of the earlier rules, where a crossed-out bubble still counted, until its sheets are read again (see [An older batch still has the old answers](guide:troubleshooting-old-answers)). A batch read with both readings by an earlier version keeps its switch as it was saved (off at first), and its result files keep the older `AB|B` form until they are written again (**Save result files**, or turning the switch).

### Save readings {#results-save-readings}
<!-- keywords: save readings, both readings, intelligent answers file, standard reading file, export both, pre-intelligence, compare readings -->

On a batch read with Second mark **Decide**, the two-pages icon (*Save readings*) in the top bar saves the whole batch with the answers you tick, each as a file of its own:

1. Click the icon. The **Save readings** window opens.
2. Under **Answers**, tick **Intelligent: by the marking rules (Intelligence on)**, **Standard reading (Intelligence off)** or both.
3. Under **Files**, tick **Excel**, **CSV** or both.
4. Click **Save**.

Each file holds one answer per question, with that reading's `Status` and `Review Notes`, and every correction. The files go beside the batch's result files (for a batch named after its bundles, in the output folder's **Excel** and **CSV** folders) under new names, for example `E2_E4 - Intelligent - 2026-11-04 15.30.12.xlsx` and `E2_E4 - Standard - 2026-11-04 15.30.12.xlsx`; an existing file is never overwritten. The message (*Saved 4 files*) names them and has an **Open folder** button. The batch's result files (the ones the **Intelligence** switch chooses) are not changed. **Save** is greyed out until one kind of answers and one kind of file are ticked.

### Save result files {#results-save-files}
<!-- keywords: save result files, export, update csv, update excel, write corrections, re-export, refresh files -->

Your corrections are saved the moment you make them, but **the CSV, Excel and Access files are not rewritten on every change**. Click **Save result files** when you have finished reviewing (or whenever you want up-to-date files).

It rewrites:

- the CSV file (always),
- the formats ticked under **Result files** (the same boxes in the Process screen's **Output** panel and in **Settings > Processing defaults**; see [Result files](guide:settings-formats)),
- and every format the batch already has (an existing Excel or Access file is always refreshed, so no old file is left behind).

While the files are written the button shows how far it got: **Checking 54,000 / 1,09,080** while the sheets are checked, then **Writing 54,000 / 1,09,080** (the files of a big batch take a minute or more; the files are written one sheet at a time, so the computer's memory is not filled). When it is done a message says, for example, *Result files updated. CSV and Excel now include every correction.*

If a file is open in Excel, Windows does not allow it to be replaced: that file keeps its previous contents, the others are written, and a red message *A result file is open in another program* names it, for example *Final Exam.xlsx is open in another program (Excel?), so it still has the previous results. Close it, then click Save result files on the Results screen.* Close the file in Excel and click the button again.

When the result files of a batch were not written whole (the computer was switched off or CRATOR was closed while they were written, or a step failed, for example a full disk), Results says so above the list, with the step, for example *The result files could not be written (writing the result files): The disk is full: free some space, then click Save result files. The sheets are all here. Click Save result files to write them again.* Every sheet is in the list: click **Save result files**. When the handwriting read during the run was not yet in the batch, **Save result files** puts it in first.

A batch can be opened in Results while its run is still finishing. While the run still reads the handwriting, Results says *The run is still reading this batch's handwriting; the result files are written when it ends.*; while the files are written, it names the step. Your corrections are kept; a correction made while the files are being written may not be in them, and Results then says so.

When a change you made is kept but the result files do not show it yet (the **Intelligence** switch, a column order, a handwriting reading, AI's answers of a Google batch, or corrections made while the files were being written), Results says so above the list, for example *The result files do not yet show the Intelligence switch (now off). Click Save result files to write them.* The change itself is never lost: if the files are being written elsewhere (the run's finish, another CRATOR window), CRATOR waits for that and writes them after it. Click **Save result files** when the message asks for it.

If the handwriting read during the run could not be kept (its working folder is gone, for example after the batch was opened on another computer), Results says *The handwriting read during the run of N sheets was not kept ... Read it again with Read handwriting*; until then those boxes are blank in the result files.

An Access file is only written when Microsoft Access or its database engine is installed (see [Access database was not created](guide:troubleshooting-access)). When the Access file cannot be written, the other files are still updated and a red message *Access database was not created* gives the reason and the files that were written, for example *The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again. CSV and Excel now include every correction; the Access database in the folder is the older one.* Close the database in Access and click **Save result files** again.

> [!NOTE]
> Grading on the Evaluate screen always uses the latest values, corrections included, even if you have not clicked **Save result files**, in the reading the **Intelligence** switch shows.

### Column order {#results-column-order}
<!-- keywords: column order, reorder columns, drag columns, output columns, csv column order, excel column order, layers order, rename column, column title, column name, header, file path column, error column, move file path, move error, tick columns, move several columns, move together, to top, to bottom, leave out column, hide column, disable column, remove column from excel, column left out, eye, use the template's order -->

The result files list the template's columns in the order of the drawer's **Layers** list (top to bottom, then left to right, or as arranged there by dragging), with `File` first and `Error`, `Status`, `Review Notes`, `Folder`, `File Path` (and `Handwriting To Check`, and `Correction` when the template has a correction window) after them, unless another order was saved. Corrected-value columns of a correction window (`Name_Corrected` and the like) are template columns placed right after `Correction` when their print box is set. Every column can be moved and given another title. Click the columns button (**Column order**) beside **Save result files**:

1. The dialog lists every column of this batch's result files in order, numbered, CRATOR's own too (marked *added by CRATOR*). Drag a column by its handle to its place, or use its up and down arrows (the keyboard stays on the column you move). **Usual places** puts CRATOR's columns back where they normally are and leaves the template's columns as they are.
2. **To move several columns together**, tick them (the box at the left of each row). [[Shift]]+click a second box to tick every row between the two, for example `F001` then `F050` ticks all fifty; **Tick all** at the top ticks every row. Then use the buttons above the list (the line under the list says where the columns went, for example "3 columns moved to rows 12–14."):
   - **Up** and **Down** move every ticked column one place ([[Alt+↑]] and [[Alt+↓]] on a row do the same; with nothing ticked, they move that row). The ticked columns keep their order among themselves; pressed again and again, they gather at the top or the bottom.
   - **To top** and **To bottom** put the ticked columns together at the top or the bottom, in their order.
   - **To row** with a number and **Move** puts them together at that row.
   - Dragging a ticked column by its handle drags all the ticked ones.
3. **To leave a column out of the result files**, click its eye button (it is struck through and says *left out of the result files*), or tick columns and click **Leave out**. **Put back** (or the eye again) brings them back; **Put all back** brings every one back. A column left out keeps its place in the order, so it comes back where it was. It is left out of all three files, CSV, Excel and Access alike; inside CRATOR it stays: the sheet table still shows it (its heading struck through), and so does **In the result files** for CRATOR's own columns. The line under the list counts them ("77 of 80 columns in the result files; 3 left out."). At least one column must stay in the files: with every column left out, **Save order** waits and says "Keep at least one column in the result files."
4. To rename a column in the files, type its new title in its box, for example `Image Path` for `File Path`. The row then says *was File Path*; **Original titles** gives every column its own name back. A title can have up to 64 characters and cannot contain `.` `!` `` ` `` `[` `]` or `"` (Access does not accept them), and no two columns may have the same title, even a column left out: the box says why and **Save order** waits until it is fixed.
5. **Also save this order, these titles and the columns left out in the template “Name” (Edit template, its exported file and the next batches; its Layers follow)** is ticked: the template keeps them, so the next batches come out the same way, the drawer's **Columns** shows the same, and **Export file** carries them to another computer. Untick it to change only this batch's files.
6. Click **Save order**. The order is saved at once and the dialog closes; the batch's result files (CSV, and Excel and Access when the batch has them) are then written again in that order, with their progress on **Save result files** (for example **Writing 54,000 / 1,09,080**), and *Column order saved* says which files and which columns are left out. The sheet table shows the template's columns in that order too. If the files cannot be written, *Column order saved; the result files were not written* says why: the new order is kept, and **Save result files** writes the files in it. While the files are being written, **Column order** waits; if they are being written from another window, the order is saved and the message says to click **Save result files** when that ends.

**A batch made before its template's order changed** keeps its own order. When the two differ, the dialog says "The template “Name” has another column order now (or other titles, or other columns left out). This batch keeps its own until you save." with **Use the template's order**: it puts the template's order, titles and left-out columns in the dialog, and **Save order** writes them into this batch's files. CRATOR never rewrites a batch's files by itself.

**Error, Handwriting To Check and Correction** can be left out like any column, but the team uses them to find the sheets to fix; the row then says so (for example "The team finds the sheets to fix by this column (Error 1). The result files will not have it."). **Handwriting To Check** names only columns the files have: when a handwriting or boxed-character column is left out, its unsure values are no longer listed there (the row says so: "Its unsure values will then not be listed in Handwriting To Check, which names only columns the files have."); Status and Review Notes stay as they are. If `File`, `File Path` and `Folder` are all left out, the dialog warns that no column in the files says which scan a row comes from.

A new title changes the result files only: their header, and every cell that names the column (`Review Notes` and `Handwriting To Check` name it by its new title, as the header does). A column left out is left out of the files only. Inside CRATOR (the sheet table, corrections, Read with AI, grading, the template's fields) the column keeps its own name and its values. In Excel, `Error` stays a number and `Status` keeps its colour wherever they stand. A built-in template is not changed (*Built-in templates are read-only: the order was saved for this batch only.*). In the drawer, **Columns** at the top of the **Layers** panel opens the same dialog for the template (see [The layers list](guide:drawer-layers)). If a result file is open in Excel, the order is saved and CRATOR asks you to close the file and save the result files again.

> [!NOTE]
> Tell whoever imports the files (an ERP, for example) before you move, rename or leave out columns: a program that reads columns by their place or by their title must be changed to match.

### Open files menu {#results-open-files}
<!-- keywords: open folder, open excel, open csv, open access, open file -->

The folder icon at the right of the top bar opens a menu:

| Command | Shown when |
|---|---|
| **Open results folder** | Always. Opens the folder in File Explorer or Finder. |
| **Open Excel** | The batch has an Excel file. |
| **Open CSV** | The batch has a CSV file. |
| **Open Access database** | The batch has an Access file. |

The files open in the program your computer uses for them (Excel, for example).

### Back to Evaluate {#results-back-to-evaluate}
<!-- keywords: back to evaluate, return to student, came from evaluate, student answers -->

On the Evaluate screen you can open a student and click one of their answers to jump to that sheet in Results, zoomed to that question. **Open the scan in Results**, at the bottom of the student's details, opens the sheet without choosing a question (it zooms to the sheet's first problem, if it has one). In both cases the top bar shows a back button in place of the **<** button, named after the student: **Back to** followed by the student's name, roll number or file name (for example **Back to Asha Rao**; **Back to Evaluate** when no name is passed). Its tooltip says *Returns to the student in Evaluate.* It takes you back to the same student, with the student's details open and the student list as you left it.

Use it to check a surprising answer on the scan, correct it if it was misread, and go straight back to grading. Grade again afterwards so the scores include the correction (see [Open the scan and come back](guide:evaluate-results-scan-round-trip)).

## Read handwriting after processing {#results-read-handwriting}
<!-- keywords: read handwriting, retry handwriting, read handwriting again, handwriting blank, ai, offline, on this computer, read with ai, boxes set to ai, with ai check, without ai, don't read, contact details, names, later -->

Templates can have handwriting boxes (a name, a mobile number, an e-mail address), each set to **Offline** or **AI** in the template. On the Process screen you choose for each run: **With AI check** (the default), **Without AI** or **Don’t read** (see [Handwriting: With AI check, Without AI or Don’t read](guide:process-handwriting)). If a batch was processed with **Don’t read**, the handwriting columns are blank. If the handwriting was stopped during processing (**Stop handwriting only**), the sheets read before the stop keep their values and the others are blank. A box that holds several values (for example a contact band with a parent's name, a mobile number and an e-mail address in one box) is read only with AI; read on this computer only, its columns stay blank. ICR boxes (one character per printed box) are always read during processing and are not part of this.

The handwriting button in the Results top bar reads those boxes **afterwards, for the whole batch, without reading the bubbles again**:

- your corrections and verified marks are kept (a value you typed by hand always wins over what the reader returns),
- the handwriting columns are filled in, and unclear readings are flagged under **Unclear handwriting** (except boxes whose **Flag unclear handwriting for review** is off in the template),
- at the end the result files are rewritten: the CSV, every other result file the batch already has (Excel, Access), and the formats ticked under **Result files**.

It reads with **the batch's reader**: the boxes set to AI with AI for a batch processed with **With AI check** and **During the reading** (in Settings) while AI was set up; the reader on this computer for every other batch: **With AI check** after the reading (Google checked it after a reading on this computer), **Without AI**, **Don’t read**, or no AI key. So these readings send nothing to AI unless you chose it, and never a box set to Offline. (A batch processed with an earlier CRATOR version is read as its template says, box by box.) To change the reader, use **Read with AI** (below) or the **⋯** menu; the reader you choose there becomes the batch's reader.

While it runs, the button shows the progress (*Reading 120/1,289*), a thin progress bar appears under the top bar, and **Stop reading** appears beside the button (see [Stop a reading](guide:results-handwriting-stop)). When it finishes you see *Handwriting read* with *The handwriting columns and result files were updated.* If some sheets could not be read, the message says so instead (*It could not be read on 3 sheets. Retry handwriting tries them again.*).

The reading keeps going if you open another screen or close the window. When you open the batch again while it is still running, the Results screen picks it up: the button shows the progress again (for example *Reading 640/1,289*), with the bar and **Stop reading**, and the message appears when it ends.

If the Access file cannot be written (for example because it is open in Access), the first message lists the files that were updated (*The handwriting columns, CSV and Excel were updated.*) and a second, red message *Access database was not created* gives the reason. When the folder already had an Access file, it adds *The Access database in the folder is the older one, without the handwriting.* Close the database and click **Save result files**.

> [!EXAMPLE]
> You processed 1,289 sheets quickly with **Handwriting** set to **Don’t read** to get the answers out. The next day, open the batch in Results and click **Read handwriting**: the names and phone numbers are read on this computer and added to the same results, and the corrections you already made stay as they are.

### Read only unsure handwriting with AI {#results-handwriting-unsure-ai}
<!-- keywords: unsure handwriting, crossed out, overwritten, read with ai, gemini key dialog, paid confirmation, one request per sheet -->

The offline reader flags handwriting it is unsure of, including writing that may be crossed out or overwritten (a hint: check the image) and ink it found but could not read. This includes mobile numbers, dates, roll numbers, class boxes and other boxed-character fields flagged **Unclear handwriting**, even in a template with no other handwriting boxes. So are an e-mail address and a mobile number that are not in their form, when the template checks them (**Not an e-mail address**, **Not a mobile number**; see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)). When any such values still need review and no handwriting reading is running, a strip under the top bar says, for example, **12 handwriting boxes on 9 sheets are unsure, crossed out or not in their form.** Click **Read with AI** to send only those sheets to AI. Once AI has read the batch (a Google batch, this action, or a reading with AI), the values still flagged are AI's own doubts: the strip then says *4 handwriting boxes on 4 sheets are still unsure after AI read them: AI's own doubts, listed in Handwriting To Check for a person.*, without buttons (see [When AI has already read the batch](guide:results-ai-answers-in)).

Nothing is sent when the strip appears. CRATOR sends the images only after you click the button and complete the paid-request confirmation:

1. If AI is not set up, a **Set up AI handwriting** dialog asks for the Gemini API key. The field hides the key and says, *Requests are paid by this key's account. The key is stored securely on this computer.* **Save** stores it using the same secure setting as [Settings > AI handwriting](guide:settings-gemini); an invalid key or storage error stays in the dialog. **Cancel** sends nothing.
2. CRATOR then asks **Read N unsure handwriting boxes with AI?** The message gives the exact request count: one paid AI request for each sheet that has an unsure box. It also says that on those sheets AI reads every value of the boxes set to AI, the sure ones too (the request is paid for anyway), and its readings are kept, while boxes set to Offline and boxed fields send only their unsure values; that AI sees the whole handwriting box, so writing that ran past a value's own box is read too; that what AI is unsure of, or reads not in its form, stays flagged, and where AI reads nothing in a box with writing the offline reading stays, flagged; that a box AI finds empty, where nothing (or only a mark) was read offline, is left blank and no longer flagged, and that values you corrected are kept.
3. Click **Read with AI** in that confirmation to start. The normal handwriting progress button, progress bar and **Stop reading** controls show while it runs.

Each request asks for every value of that sheet's handwriting boxes set to AI, and for the flagged values of its boxes set to Offline and its boxed-character fields; each handwriting value goes with the picture of its whole box (a contact band with a box for each value is sent whole, so AI sees an e-mail address that continued below its box); values you corrected are left out. The picture is most of a request's price, so asking every value of a box set to AI costs little more than asking one (about 4.6 paise a sheet against 4.0, measured on 913 sheets in November 2026), and AI then also corrects the values the offline reader was sure of but had wrong: on 1,000 sheets of a real batch, wrong values that nothing flagged fell from 56 to about 40. A crossed-out value is prompted to ignore the struck-through writing and return only the final replacement. For boxed fields, CRATOR removes spaces and separators from the answer and uses it only when its length and letters or digits fit the field. A date must also be a real calendar date in the field's order; a class must be from 1 to 12. When the pass finishes, the strip and review flags update, and the existing result files are rewritten. If AI is still unsure of a replacement, that value remains under **Unclear handwriting** for you to check; an e-mail address or mobile number AI read that is still not in its form stays under **Not an e-mail or mobile**. Those values are listed in the result files' last column, `Handwriting To Check`. If AI is sure a box is empty and the offline reader read nothing in it, or only a mark of one or two characters (an empty box whose print showing through from the back was read as *i*), the box is left blank and its flag is cleared. If AI returns nothing for a box the offline reader read more in, is unsure the box is empty, or gives an answer that does not fit a boxed field, the offline reading and its flag stay as they were; a value the offline reader was sure of keeps its reading too, and is flagged (the two readers disagree). AI's reading of a sure value that AI is unsure of is flagged as well. A dash drawn for "none" comes back as `-`.

This action is separate from the template's Offline/AI setting. It starts only when you click it; it never runs as a fallback or retry, and never changes the batch's normal handwriting reader. Next to it, **Google batch** sends the batch to AI at half the price instead, with every value of the boxes set to AI (see below).

### Google batch: AI at half price {#results-google-batch}
<!-- keywords: google batch, batch api, half price, cheaper, waiting for ai, check now, every 30 seconds, every 2 minutes, at google, queue full, expired, cancel batch, ai answers in, progress, how far, parts -->

Google reads a batch of requests at half its usual price when you can wait for the answers: within hours, at most a day. CRATOR sends a batch this way after the reading when **Handwriting** is **With AI check** on the Process screen (the default, with **When AI checks the handwriting** on **After the reading** in Settings), or when you choose **Send to AI in a Google batch (half price)…** in the **⋯** menu of the Results screen, or **Google batch** in the unsure-handwriting strip; you confirm first. Those two are for a batch AI has not read yet; once it has, see [When AI has already read the batch](guide:results-ai-answers-in).

What is sent: every sheet's handwriting boxes set to AI, every value of them, the sure ones too; boxes set to Offline and boxed-character fields send only their unsure values. Values you corrected and verified sheets are not sent. With a correction window set to **Check with AI**, the window of each sheet the check found a mark on goes too, in a request of its own, and AI's answer becomes the sheet's `Correction` (see [The correction window](guide:drawer-printed-details)); the strip counts these *correction windows* apart from the sheets. When the window's print boxes name corrected values, the windows AI said yes to go once more, in a second round, for how each detail reads after the correction; the strip says so (*Corrected values (a second round for the sheets AI marked): 12/40 read*) and the files are written when those are in too. It is one request per sheet, the same request **Read with AI** sends, so AI reads it the same way.

While Google reads, a strip under the top bar of the batch says what is happening, and the Results list shows it in its **AI** column:

| The strip / the AI column says | What it means |
|---|---|
| **Packing for Google** | CRATOR cuts each sheet's boxes from the scans and packs them into one file (seconds for a thousand sheets). |
| **Sending · 7/11 parts at Google** | The sheets go up in parts of up to 250 sheets, four at a time, and each part starts at Google as soon as it is up (a thousand sheets take under a minute on a free line). |
| **Google's queue is full** | Google takes only so much waiting work for one AI key at a time (about 6,500 sheets on the lowest paid tier). CRATOR sends the sheets when there is room, trying every 2 minutes; nothing is lost and nothing is paid twice. |
| **At Google · 1,800/2,726 read** | Google is reading: the numbers are its own count of the sheets it has read. CRATOR asks every 30 seconds while a part is new (every 2 minutes after half an hour); **Check now** asks at once. The strip says when it was last checked and when it checks next. |
| **Laying answers in · 1,250/2,726** | The answers of the parts that are in are laid over the offline readings (and what Google did not answer is read at once, see below); the review shows them at once. The result files are written when all are in. |
| **AI's answers in** | Done. On the review screen the strip gives way to the green notice **AI's answers are in.**: when the batch was read, how many sheets AI read and what it cost, how many sheets it could not read, how many correction windows it checked and how many of them hold a correction, of how many sheets it read the corrected values (and how many have a value it could not read for sure, listed in `Handwriting To Check`). It stays as long as the batch has AI's answers. See [When AI has already read the batch](guide:results-ai-answers-in). |
| **AI batch stopped** | Something needs you, for example no AI key: the strip says what. Fix it and click **Try again**: the batch goes on from where it stopped. |

Under the strip's sentence, a line of steps says how far the batch is, with a bar for the whole of it: **Packed** (the sheets), **Sent** (parts at Google, of all the parts), **Read by Google** (sheets, Google's own count), **In** (sheets whose answers are laid over the readings) and **Result files**. A step that is done is ticked, the step going on is in bold. The Results list shows the same in its **AI** column, with a thin bar under it, and the Process screen's recent results say how far each batch is (*AI 45%*).

How the answers are used is the same as for **Read with AI** (see [Read only unsure handwriting with AI](guide:results-handwriting-unsure-ai)), with what happened while the batch waited: a value you corrected meanwhile keeps your correction, and a sheet you verified, or whose scan was replaced, keeps what it had. One more check applies to mobile numbers: where the offline reader was sure of a mobile number and AI reads another number, AI's number goes in the cell and the value is flagged **AI and the offline reader read different numbers**, with the offline reading in the note (*offline read 9876543210*), so the team can look at the scan. The same number written another way (*98765 43210*, *+91 98765 43210*) is not a disagreement.

Sheets Google could not answer, and every sheet of a batch Google did not finish (it gives up after 48 hours), are read at once with ordinary requests, at the full price, so a batch always ends with AI's readings. A sheet that cannot be read even then keeps its offline reading and flags.

The result files are written when the answers are in, with every format the batch had. A batch sent from the Process screen has no result files until then (the run panel's **AI check (Google)** row shows how far it is while the screen shows that run; see [AI check (Google)](guide:process-progress-ai)); **Save result files** gives you the offline version early if you need it (it is written again when the answers are in). If a result file is open in Excel at that moment, the strip says so: close it and click **Save result files**.

While a batch waits, its handwriting cannot be read again (both would change the same values), but you can review and correct sheets. **Cancel** stops the batch: Google stops reading, answers already received are still used, nothing is read at the full price, and the result files are written with what there is. Processing the same folder again cancels its waiting batch. Closing CRATOR does not cancel anything: Google goes on reading, and CRATOR checks again when it is opened. Google keeps the answers for 2 days; if CRATOR is closed longer than that, the sheets are read again when it is opened, at the full price.

### When AI has already read the batch {#results-ai-answers-in}
<!-- keywords: ai answers are in, already read, paid twice, send again, resend, cost, rupees, sheets ai could not read, failed sheets, read this sheet with ai, error sheets, scan problems -->

Once AI has read a batch, the review screen says so in a green notice under the top bar, for as long as the batch has AI's answers, for example:

> **AI's answers are in.** Google batch of 8 Dec 2026, 2:26 pm: AI read 90,779 sheets, ₹2,662 ($28.32). 1 sheet could not be read with AI and keeps its offline reading. The 66 error sheets could not be read properly (corner markers not found, alignment unsure, another form, image not opened): AI cannot read them either. Correct them here, scan them again, or process them with the right template.

It names each time AI read the batch: the Google batch (or a batch's correction windows read at once), the unsure sheets read at once (*Unsure sheets read at once on …: 6,930 sheets, about ₹330.*) and the boxes set to AI read with AI by a reading. A cost CRATOR measured is shown as it was; one it did not measure (the unsure sheets, a reading) is *about*, one request a sheet at the full price.

**The sheets AI could not read.** When a finished Google batch left sheets without AI's answer (Google did not answer them and reading them at once failed too), the notice has a button for those sheets only: **Read this sheet with AI (about ₹1)**, or **Read these 12 sheets with AI (about ₹…)**. They have no AI answer yet, so this pays for nothing twice: after a confirmation they are read at once, at the full price, and no other sheet is sent. The notice then counts them in.

**Nothing else that pays again is a plain button.** The strip of unsure values no longer offers **Google batch** or **Read with AI** (what is still unsure are AI's own doubts, listed in `Handwriting To Check` for a person), and the line about boxes only AI can read is not shown. Sending again is still possible, from the **⋯** menu only, each item marked *(paid)*:

- **Send the whole batch to Google again (paid)…**
- **Read the unsure sheets with AI again (paid)…**
- **Read the boxes set to AI with AI again (paid)…**

Each opens a question before anything is sent, with **Cancel** as the default (Enter cancels): what AI already did (when, how many sheets, the cost), that these sheets already have AI's answers, exactly how many sheets would go now and about what that costs, for example *This sends 90,780 sheets and about 17,532 correction windows to Google again, in a new Google batch: about ₹2,800.* The red button names the count and the cost (*Send 90,780 sheets again (about ₹2,800)*). Costs before a send are worked out from Google's list price at CRATOR's rate of ₹94 a dollar and rounded up, because Google's bill in rupees runs a little higher (about ₹99 a dollar in December 2026).

CRATOR itself also refuses such a send unless the question was answered: a screen left open from before, or a script, is told *Not sent. AI has already read this batch: …*, with how many sheets and about what cost, and nothing is sent. A batch AI has not read yet is sent exactly as before, with the usual confirmation.

> On 8 December 2026 a batch of 90,846 sheets was read by Google in one batch. Results still showed **Google batch** and **Read with AI** under the error count, so the unsure sheets were read at once and then the whole batch went to Google a second time: about ₹3,000 for answers it already had. Now that screen says *AI's answers are in*, with the date, the sheets and the cost, and offers only the one sheet AI could not read.

### Name a batch {#results-batch-name}
<!-- keywords: name, rename, label, batch name, keep track -->

Give a batch a name on the Process screen (**Name (optional)**) or later here: **Rename…** in the **⋯** menu of the Results list, or the pencil next to the batch's name at the top of its review. The list shows the name, with the folder under it; leave the name empty to show the folder's name again. The folder and the result files keep their names.

### Which button you see {#results-handwriting-buttons}
<!-- keywords: read handwriting button, retry handwriting, failed sheets, read again, results menu, paid requests -->

The button only appears when it can do something useful:

| Situation | What you see | What it does |
|---|---|---|
| The handwriting has not been read yet (processed with **Don’t read**, or stopped during processing before any sheet was read) | **Read handwriting** | Reads the handwriting boxes of this batch's template on every sheet with the batch's reader (on this computer after **Don’t read**). |
| A reading stopped part-way (**Stop handwriting only** during processing, **Stop reading** here, an error, or CRATOR was closed), or a finished reading left some sheets out | **Continue reading handwriting (n left)** | Reads only the n sheets not read yet (including any that failed). Sheets already read are kept and not read again. With AI: one request per sheet read. |
| Every sheet was read by a reading that stopped just before its values were added to the results | **Continue reading handwriting** (no number) | Adds the values already read to the results. Nothing is read again. |
| Some sheets failed (for example the network dropped while AI was reading) | **Retry handwriting (n)** | Reads the handwriting again only on the n sheets where it failed. Sheets already read are kept. With AI: one request per sheet. |
| Every sheet has been read | No button | Nothing is left to read. |

Hover over the button for a reminder of what it will read and with which reader; for **Continue reading handwriting** the tooltip says how many sheets are left and how many of them failed before. Sheets whose corner markers were not found are not counted in *n*: reading them again cannot help (type their values by hand instead).

### Boxes only AI can read {#results-handwriting-ai}
<!-- keywords: read with ai, several values, contact details blank, only ai can read, set up ai, ai line -->

When the batch is read on this computer only (processed with **Without AI**, **Don’t read**, or without an AI key) and its template has a box set to AI that holds several values without a box for each, a line under the top bar says so, for example *“Contact details” holds several values, which only AI can read.*

![The line under the top bar for a box only AI can read, with Read with AI](shot:results-hw-ai)

- **When AI is set up**, the line has **Read with AI** (pointing at it says *Read the boxes set to AI with AI*). It asks first, with the same confirmation as **Read the boxes set to AI with AI…** in the **⋯** menu (see below): *Read the boxes set to AI with AI?*, or *Read the boxes set to AI with AI again?* when the batch already has handwriting values. It reads the boxes set to AI with AI on every sheet, naming them, and the boxes set to Offline offline again, on this computer (free; this keeps one simple reading of every box, as set in the template). It says that values read before are replaced (a sheet whose new reading fails keeps them) and that values you corrected are kept, and gives the number of requests (*This sends up to 1,288 AI requests (one per sheet), paid by the AI key's account. Later retries of this batch also read the boxes set to AI with AI.*). Click **Read with AI** (or **Read again with AI**) to go ahead. From then on the batch's reader reads each box as set in the template.
- **When AI is not set up**, the line ends with **Add an AI key** *to read it*; the link opens the key pop-up (see [Set up AI (optional)](guide:settings-gemini)), and once the key is saved CRATOR asks whether to read the boxes set to AI with AI. Until then the box's columns stay blank: type the values while reviewing if you need them.

### Read all handwriting again {#results-handwriting-again}
<!-- keywords: read handwriting again, read again offline, read again with ai, more actions, switch reader -->

Once a reading has finished, the **⋯** (*More actions*) menu in the top bar reads every sheet again from the start and replaces the values read before (also while a **Retry** or **Continue** button is shown; greyed out while a reading runs):

| Menu item | Shown when | Reads |
|---|---|---|
| **Read handwriting again offline…** | The template has boxes the offline reader can read. | Everything offline, on this computer: the boxes set to Offline and the boxes set to AI that hold one value or have a box for each value. Free. A box only AI can read keeps the values it has. |
| **Read the boxes set to AI with AI…** | A box is set to AI and AI is set up. | The boxes set to AI with AI (one request per sheet), and the boxes set to Offline offline, as set in the template. |

A confirmation (*Read all handwriting again offline?* or *Read the boxes set to AI with AI again?*) says which boxes and how many sheets will be read (for example *Reads both handwriting boxes on all 1,289 sheets again offline, on this computer*, or *Reads the box set to AI (“Contact details”) with AI on all 1,289 sheets again, and the box set to Offline offline, on this computer, as set in the template*) and reminds you that:

- a sheet whose new reading fails keeps its earlier values,
- bubbles are not read again, and values you corrected are kept,
- offline: it is useful after an update of the offline reader, free, and nothing leaves this computer; with AI: the number of requests it sends (for example *This sends up to 1,288 AI requests (one per sheet), paid by the AI key's account.*),
- boxes added to the template after processing are not read: process the batch again for those.

Click **Read again offline** (or **Read again with AI**) to go ahead. The reader you choose becomes the batch's reader. When it finishes, the message also says how many sheets kept their earlier values, for example *3 sheets kept their earlier values because reading them again failed.* If you stop it, everything stays as it was before the reading started (the message says *The results were not changed.*); if it fails part way, the values read before are kept as well.

The button, the line and the menu are not shown at all when the batch's template has no handwriting boxes.

### Stop a reading {#results-handwriting-stop}
<!-- keywords: stop reading, stop handwriting, cancel handwriting, stopping, continue later -->

**Stop reading** sits beside the progress button while a reading runs. Its tooltip says *Stops the handwriting reading now. Values already in the results stay as they are, and sheets read so far are not read again when you continue.* It becomes available a moment after the reading starts (so the second click of a double click on **Read handwriting** cannot stop it), and shows **Stopping…** while the reader processes close; every reader process is stopped.

Afterwards a message *Handwriting reading stopped* says what is left, for example *Sheets read so far are kept. Continue reading handwriting reads the 900 sheets left.*, and the button becomes **Continue reading handwriting (n left)**. Click it when you are ready: it reads only the remaining sheets, with the same reader, and then adds everything to the results. Stopping a **Read handwriting again offline…**, **Read the boxes set to AI with AI…** or **Read with AI** that reads every sheet again puts everything back as it was before that reading (*The results were not changed.*).

### Which boxes are read {#results-handwriting-template}
<!-- keywords: new handwriting box, added box not read, template changed, template saved with the run, snapshot -->

Handwriting is always read with **the template saved with the run**, exactly as it was when the batch was processed. Boxes you add to the template later are **not** read for this batch, and moving or renaming a box in the template does not change it. The **Read handwriting** tooltip says so too: *Boxes added to the template after processing are not read: process the batch again for those.*

To read a box that was added later, process the batch again with the updated template (see [Results don't show my new template change](guide:troubleshooting-template-change)).

### What reading handwriting needs {#results-handwriting-needs}
<!-- keywords: handwriting error, ai key, input folder no longer available, offline reader not installed -->

If the reading cannot start, a message *Could not start handwriting reading* says why:

- **The batch's scans**, where they were read or where CRATOR moved them (**Processed_files**, **Error_files**). Only the batch's own sheets are read, never other scans added to the folder since. If the scans are nowhere to be found (the folder was deleted, the scans moved by hand) you see *The scans of this batch are no longer where they were read or moved to: ...*
- **For reading the boxes set to AI with AI, AI set up on this computer** (see [Set up AI (optional)](guide:settings-gemini)). Without it: *No AI key is set up on this computer. Set up AI in Settings, or read the handwriting offline.* A reading started here never falls back to AI, and never silently reads offline what you asked AI to read.
- **For reading offline, a box the offline reader can read.** When every box holds several values: *No handwriting box of this run can be read offline: each holds several values, which only AI can read.*
- **For reading offline, the offline reader**, which is part of CRATOR. If it is missing: *The offline handwriting reader is not installed (onnxruntime).*
- **The template saved with the run** (in `.crator`). If it is damaged: *The template saved with this run could not be read.*

With AI, the number of requests sent at once follows **AI requests at once** in Settings (default 8; see [AI requests at once](guide:settings-gemini-concurrency)). Reading again does not straighten the sheets again: it uses how each sheet was straightened when the batch was processed, which is kept with the results, for every scan that has not changed since. A scan replaced or edited after processing (and every sheet of a batch processed before CRATOR saved this) is straightened again. If the reading stops with an error, you see *Handwriting reading failed* with *Handwriting extraction stopped with an error. See .crator/handwriting.log in the results folder.* That log file records what happened. The sheets read before the error are kept: **Continue reading handwriting (n left)** reads the rest once the cause is fixed. (After a failed reading from the **⋯** menu or **Read with AI**, the values from before that reading stay in place.) When AI cannot answer for some sheets (no internet, *AI request failed with HTTP 429* when the key's quota is used up), they are counted as failed: check the connection and the key, then use **Retry handwriting (n)**.

## Where the scans are: Processed_files and Error_files {#results-scans-moved}
<!-- keywords: processed_files, error_files, scans moved, try again, move now, scans after reading, file path, where is the scan -->

Under the top bar, a batch whose scans were moved after processing (see [Scans after reading](guide:process-scans-after)) shows where they went: "1,928 scans moved: 1,915 to Processed_files, 13 to Error_files.", with buttons that open each folder, or "Moving the scans: 40,312 of 100,000" while it goes on. If another program (a backup or a virus scanner) holds the record of the move open for a moment, the line says "The record of this move cannot be read just now (another program has it open); it is read again in a moment." and looks again; **Move now** then answers "The record of the moves of these scans cannot be read just now (another program has it open). Try again in a moment." Scans that stayed in the scanned sheets folder are listed with their reasons and **Try again** moves them. A batch processed with the switch off says "The scans of this batch are still in the scanned sheets folder." with **Move now** (to the folders chosen on the Process screen, or those inside the scans folder). **Move now** and **Try again** wait while a run or JPG copies use that scans folder, or while the batch is processed again. When another batch that read the same scans (**Keep both**) took them with its move, the line says "The scans of this batch were moved with batch E2 (2) ..." instead, and its pictures are found where that move put them.

Batches processed with earlier versions (2.2.0 to 2.3.3) are offered **Move now** too: their records say what each scan was when it was read, so they move exactly as new batches do. A batch whose record does not say it (made by a CRATOR from before October 2026) is not offered **Move now**; its line says "The scans of this batch stay where they are: the CRATOR that read it kept no record of what each scan was (its size, time or contents), so nothing would prove that a file there is the scan that was read. To move them, process the batch again with this version." Its pictures are still shown where the sheets were read.

The sheet viewer, handwriting, AI and grading find each picture where it is now, and only the sheet's own scan: where a move put it, a file is taken for it only when it has the size and time the run recorded for it (or its very bytes), and a scan scanned later under the same name into the folder a move emptied is never taken for it. When its scan is nowhere (removed or renamed), the sheet says "The scan of this sheet is not available ...". The result files, the **File Path** and **Folder** columns and the sheet's file name above the viewer keep showing where the sheet was scanned. An error sheet you correct here stays in **Error_files**.

## Search {#results-search}
<!-- keywords: search, find sheet, roll number, file name, find student, search box -->

The search box (*Search file or ID*) narrows the table as you type. It finds sheets whose:

- file name contains the text, or
- ID fields (fields used as **Student ID**, such as a roll number grid) contain it, or
- barcode, QR code or ICR boxes contain it (many sheets carry the roll number there).

Searching ignores upper and lower case and finds the text anywhere in the value: `0457` finds roll number `21045789`. Handwriting boxes (names, e-mail) are not searched.

The search works together with the filter: with **Errors** on and `room-3` typed, you see only the sheets with errors whose file name contains `room-3`. Click the **x** in the box to clear the search.

## Filters {#results-filters}
<!-- keywords: filter, chips, needs attention, errors, multiple marks, unclear marks, light marks, read from centre, alignment unsure, absent, unclear handwriting, invalid dates, incomplete ids, wrong format, invalid value, codes not read, duplicate ids, required blanks, edited, chip count -->

The chips next to the search box show only the sheets with a certain kind of problem. Each chip counts sheets, not problems: a sheet with three double-marked questions counts once under **Multiple marks**. A sheet with several kinds of problem counts under each of their chips, so the issue chips can add up to more than **Needs attention**. Hover over a chip to see what it means: for example **Multiple marks** says *Sheets with more than one bubble marked in a question* and **Errors** says *Sheets that could not be read*.

![The filter chips above the sheet table, with the tooltip of one chip](shot:results-filters)

**All**, **Needs attention**, **Errors** and **Edited** are always shown. The other chips appear only while there is something to show (and the chip you have selected stays visible even when its count drops to zero).

### What puts a sheet under each filter {#results-filter-list}
<!-- keywords: filter meaning, why flagged, what does needs attention mean, chip meaning -->

| Chip | Tooltip | A sheet is listed when |
|---|---|---|
| **All** | *Every sheet in this batch* | Always. |
| **Needs attention** | *Sheets to check* | Its status is *Needs review* or *Error*. This is the list to work through. |
| **Errors** | *Sheets that go to a person (Error = 1 in the result files)* | The corner markers were not found (or the marks found clearly do not line up the sheet with its template), the alignment is unsure, the sheet is printed on another form than the template, or the image could not be opened. Their bubble answers are blank in the result files (`Error` 1) until you correct or verify the sheet. |
| **Alignment unsure** | *Sheets whose alignment is unsure, or that are printed on another form: check that the answers line up* | The corner marks are far from square and the page only partly matches the template, or there is no template picture to compare. Or the sheet is printed on another form than the template (see [A sheet printed on another form](guide:troubleshooting-other-form)). The sheet is an **Error**: its answers are shown for you to check, but the result files leave them blank until you verify or correct the sheet. See [Alignment unsure](guide:troubleshooting-alignment-unsure). |
| **Multiple marks** | *Sheets with more than one bubble marked in a question* | Two or more bubbles are marked in an answer that allows only one (the field's **Several marks allowed** is off). **Always flag** also looks for lighter second marks. **Ignore it** keeps the darker answer only when the other is clearly lighter and it finds no sign that the darker answer was crossed out. With **Decide** (the default) the standard reading lists it here while **Intelligence** is off; with **Intelligence** on only a roll number, name or date position with two marks is listed. |
| **Unclear marks** | *Sheets with a bubble marked lightly or only partly filled* | A mark is close to the line between marked and not marked. **Ignore it** also flags marks at 62% to below 67% of the strongest mark's darkness, and visible outside-ring cancellation when only one option was read. Without enough clean references or a reliable ring, it keeps the usual marked options. **Always flag** flags a remaining row too messy to separate. The Second mark pictures show either Multiple marks or Unclear mark with the same amber flag. With **Decide** and **Intelligence** on nothing is listed here. |
| **Light marks** | *Sheets with a faint mark that is read only because the template's Light marks setting is above Standard* | The template's [Light marks](guide:drawer-light-marks) is **Sensitive** or **Very sensitive**, and an answer was read only because of it (**Standard** would have left it blank). The reason says the level, for example *Light mark, read because Light marks is set to Sensitive*. Check the scan: confirm a real answer, or clear a smudge. |
| **Read from centre** | *Sheets with a one- or two-bubble question (such as Absent) read only because its bubble's centre is filled: check it* | A question with only one or two bubbles was blank to every other look, but its bubble's centre is almost completely filled. Such a question has no unmarked neighbour to compare with, so a fill in a reading box larger than the printed bubble could read blank before. Check the scan and verify the sheet. |
| **Unclear handwriting** | *Sheets with handwriting the reader was unsure of* | The handwriting or ICR reader was not sure of some letters or digits in a box. For ICR boxes the reason names the box and what else it could be, for example *box 7 is 7 or 1*. |
| **Not an e-mail or mobile** | *Sheets with an e-mail address or mobile number that is not in its form (part of it written outside its box, a digit missing): checked by AI with With AI check* | A handwriting value whose template checks its form reads as something that is not an e-mail address (no @, no domain such as gmail.com) or not a mobile number (not 10 digits starting 6-9, or 12 with 91 in front). The reason names the form and the reading, for example *Not a mobile number (961234567)*. See [Kind of text and the e-mail and mobile check](guide:drawer-kind-check). |
| **Printed details written on** | *Sheets a student wrote on in the printed details (a name, a class): 1 in the Correction column of the result files, for the team to check* | The template's correction window holds a correction: handwriting beside, above, below or over a printed detail, a line through printed text or a circle round a detail, in pen, pencil or red ink. The sheet has `1` in the `Correction` column (orange in Excel). A note, not a problem: the sheet does not need review for it, and verifying the sheet or typing a value keeps it. See [The correction window](guide:drawer-printed-details). |
| **Invalid dates** | *Sheets with a handwritten date that does not exist or has an empty box* | An ICR zone whose **Expected value** is a date holds a date that does not exist (*month 17*, *day 31 in April*), a year before 1900 or after next year, or has an empty box (see [Expected value](guide:drawer-zone-icr)). |
| **Differs from other sheets** | *Sheets whose value differs from the one most sheets have, in a box set to Same on every sheet (misread, or the student wrote something else)* | An ICR zone with **Same on every sheet** (an exam date, a centre code) reads a value that most other sheets do not, for example *13112023; most sheets have 13112025*. Either the reader misread it or the student wrote something else (see [Same on every sheet](guide:drawer-icr-same)). |
| **Incomplete IDs** | *Sheets with a blank position in an ID or number* | A roll number, date or numeric answer grid has a blank position inside the value (shown as `?`, for example `12?45`); or an ICR row has an empty box between written ones (*box 4 empty*), or fewer filled boxes than boxes when its **Expected value** is **Every box filled** (*9 of 10 boxes filled*). |
| **Wrong format** | *Sheets with a value that doesn't match its expected format* | A combined value (a roll number, for example) does not match the **Expected format (optional)** set for that field in the template, such as `^\d{8}$` for 8 digits. |
| **Codes not read** | *Sheets with a barcode or QR code that was not read* | A barcode or QR code could not be read and its zone is set to **Flag sheets where the code cannot be read**. |
| **Duplicate IDs** | *Sheets whose ID is also on another sheet* | The same ID value is on another sheet of the batch. |
| **Required blanks** | *Sheets with a required answer left blank* | A field, or an ICR box, set to **Flag when left blank** is empty. |
| **Edited** | *Sheets a reviewer changed* | A reviewer corrected at least one value or verified the sheet. |

The issue chips (from **Multiple marks** to **Required blanks**) add a second line to their tooltip: *A sheet can have several issues, so it can be listed under more than one filter. Open a sheet to see all of its issues.* **Needs attention**, **Errors** and **Edited** add a short explanation instead, for example *Sheets with a corrected value, or marked verified.* for **Edited**.

The exact rule behind each flag, and how to fix it, is in [Review issue codes](guide:reference-issue-codes).

### A sheet can be under several filters {#results-filter-multi}
<!-- keywords: several filters, more than one problem, appears twice, overlap -->

A sheet can have more than one problem, and then it is listed under every matching chip (the issue chips' tooltips say so). For example, a sheet with a double-marked question 12 and a duplicate roll number is under **Needs attention**, **Multiple marks** and **Duplicate IDs**. Correcting question 12 takes it off **Multiple marks**; it stays under **Duplicate IDs** until that is solved too.

### Opening a sheet from an issue filter {#results-filter-zoom}
<!-- keywords: zoom to issue, first issue, open sheet, filter zoom -->

When you open a sheet, the viewer zooms to its first problem: the first one in its **Needs review because** list, which names the most important kind first (for example **More than one bubble marked** before **Unclear mark**). With an issue filter selected (for example **Unclear handwriting**), it zooms to that kind of problem first, so you see the handwriting box straight away instead of an unread barcode elsewhere on the sheet. That kind of problem is also named first in the Status column and in the reasons list. Switching to an issue filter while a sheet is open zooms to that sheet's problem of the new kind, if it has one. [[Enter]] then steps through the rest (see [Review with the keyboard](guide:results-keyboard-review)).

An **OK** sheet opens showing the whole page, not the part the last sheet was zoomed to: when you click its row, move to it with [[J]] or [[K]], or reach it with [[Enter]]. Clicking the row of the OK sheet that is already open shows the whole page again. Clicking one value in the table still zooms to that field.

### When the list changes under you {#results-filter-refresh}
<!-- keywords: sheet disappeared, sheet left the list, next sheet, list refreshed -->

When you fix a sheet (press [[Enter]] in the value box after a correction, or verify it), the list is asked for again, and also when [[Enter]] (outside the value box) moves on to the next sheet. If the sheet no longer matches the filter, it leaves the list and the sheet that now sits in its place opens. Working through **Needs attention** therefore moves you on to the next problem by itself. A bubble click or a value saved by itself does not refresh the list: the sheet stays where it is until the next [[Enter]] in the value box, verify, bulk action or change of filter or search.

## The sheet table {#results-table}
<!-- keywords: table, grid, rows, columns, spreadsheet view -->

One row per sheet, in the order the scans were read (folder by folder, file names sorted).

![The sheet table with status reasons, an amber problem cell and a blue corrected cell](shot:results-table)

### Columns {#results-table-columns}
<!-- keywords: columns, sheet column, status column, question columns, order -->

| Column | What it shows |
|---|---|
| Checkbox | Ticks the sheet for a bulk action. The header box ticks or clears every sheet in the list; its tooltip (*Select every sheet in the list*) also lists the selection keys. |
| **Sheet** | The file name. Hover to see its path inside the scans folder. |
| **Status** | *OK*, *Verified*, or why the sheet needs review or could not be read (see below). |
| Detail columns | ID, name, paper type or set, barcodes, handwriting and other non-question columns, in template order. |
| Question columns | The answers, in template order. |

After a **Column order** was saved for the batch (see [Column order](guide:results-column-order)) the table shows every column in that order instead.

A blank value shows as a small dot `·`. A value set **Do not read this value** in the template shows *not read* instead, and its heading says so when you hover over it (see [A value not read](guide:drawer-read-once)). Hover over a column heading to read a long name. The first three columns stay in place while you scroll sideways.

### Status and reasons {#results-status}
<!-- keywords: status, why needs review, reasons, verified badge, error badge, tooltip -->

| Status | Meaning |
|---|---|
| **OK** (green) | Nothing to check. |
| Amber icon with reasons | The sheet needs review. |
| Red icon with a reason | The sheet could not be read (an error). |
| **Verified** (blue) | A reviewer marked the sheet as checked; its remaining flags are cleared. |

For a sheet that needs review, the Status column says **why** in a few words, most important first, for example *Duplicate ID · 2 multiple marks* or *3 codes not read · Unclear handwriting*. With an issue filter selected, that kind of problem is named first (under **Unclear handwriting** the second example reads *Unclear handwriting · 3 codes not read*). A sheet with an error says *Markers not found*, *Alignment unsure* or *Image not opened*. Long reasons are cut short in the column; the tooltip has them all.

Hover over the reasons for the full list: a title such as *Needs review: 4 issues* (or *Error: the sheet was not read*), then one line per field, such as *Q12 — More than one bubble marked (AB)* or *Roll_No — Same ID as another sheet (21045789 also on scan_0412.jpg)*. After 12 lines, the list ends with *…and 6 more*. For a sheet with an error the tooltip adds *Type its values by hand and mark it verified, or scan it again.* For an alignment-unsure sheet the title is *Error: the alignment is unsure* and it adds *Its answers are shown here but left blank in the result files. If they match the scan, mark the sheet verified. If not, scan it again, or process it with its own form's template.*

### Cell colours {#results-cell-colours}
<!-- keywords: colours, amber cell, orange cell, blue cell, yellow cell, highlighted, edited cell -->

- **Amber cell**: this value has a problem (double mark, unclear mark, duplicate and so on).
- **Blue cell**: a reviewer corrected this value.
- **Shaded row**: the sheet that is open in the viewer. Ticked rows are shaded too (more lightly).

The Excel file uses matching colours: light yellow for problems (light red on sheets with an error) and light blue for corrected values.

### Long lists {#results-table-limit}
<!-- keywords: 400, more sheets, not all sheets shown, showing the first, large batch, long list, thousands of sheets, scrolling -->

The table lists every sheet of the list, however many. The first 400 show at once and the rest load behind them in a moment; meanwhile a line below the table says, for example, *Loading the list: 400 of 2,727 sheets…* As in Windows Explorer, only the rows on screen are drawn (the scroll bar is the size of the whole list), so a batch of thousands scrolls like a short one, and [[J]] and [[K]], ticking and **Select every sheet in the list** work across all of it. If the rest could not be loaded, the line says *Showing 400 of 2,727 sheets: the rest could not be loaded. Change the filter or search to load the list again.*

## Selecting sheets {#results-selection}
<!-- keywords: select, tick, checkbox, multiple selection, select rows -->

Ticking sheets lets you act on all of them at once. Opening a sheet (clicking a row) and ticking it are different: you can tick ten sheets while another one is open.

### Tick with the mouse and keyboard {#results-selection-keys}
<!-- keywords: shift click, ctrl click, range select, select all, ctrl a, x key, escape -->

| Action | Result |
|---|---|
| Click a row's checkbox | Ticks or unticks that sheet. |
| [[Ctrl]]+click a row ([[Cmd]] on a Mac) | Ticks or unticks it without opening it. |
| [[Shift]]+click a checkbox or row | Ticks (or unticks) every sheet between the last one you clicked and this one. |
| Header checkbox | Ticks every sheet in the list (also those further down, not drawn yet), or clears the ticks. |
| [[Ctrl+A]] in the table | Ticks every sheet in the list. |
| [[X]] | Ticks or unticks the sheet that is open. |
| [[Esc]] | Clears the ticks. |

### Select every sheet of the list {#results-select-all-matching}
<!-- keywords: select all matching, all sheets, whole filter, every sheet, ctrl+a -->

The header checkbox and [[Ctrl+A]] tick **every sheet of the list as it is at that moment**, also the ones further down that are not drawn yet: the bar says how many, for example *1,289 selected*. A sheet that leaves the list afterwards (you verified it, or its problem was put right) leaves the selection too.

A [[Shift]]+click range, the header checkbox and [[Ctrl+A]] always tick the sheets of the list **you see**. If the list changed in the meantime (another window or computer corrected a sheet of this batch, or a handwriting reading was added to it), nothing is ticked, the list is read again and a line under it says *The list changed while you were selecting. Select the sheets again.*

### When the ticks are cleared {#results-selection-cleared}
<!-- keywords: selection cleared, unselected, list changed -->

Changing the filter or the search shows other sheets, so CRATOR clears the ticks rather than act on sheets you can no longer see. A short note says, for example, *12 sheets were unselected because the list changed.*

Ticked sheets that leave the list after a correction or a bulk action (for example verified sheets under **Needs attention**) are unticked too, without a note.

## The sheet viewer {#results-viewer}
<!-- keywords: viewer, scan, image, sheet image, overlay -->

The viewer shows the scan of the open sheet, straightened to the template, with what was read drawn on top. The picture is made from your original scan each time you open a sheet, so the scans must stay where they were processed from.

![The sheet viewer zoomed to a flagged question, with the zoom controls at the bottom](shot:results-viewer)

### Zoom and move around {#results-viewer-zoom}
<!-- keywords: zoom, zoom in, zoom out, fit page, pan, drag, mouse wheel, zoom to field -->

| Control | What it does |
|---|---|
| Mouse wheel | Zooms in or out around the pointer. |
| Drag | Moves the scan. |
| **Zoom out** / **Zoom in** | Zoom by one step. The percentage between them is the current zoom (8% to 600%). |
| **Fit page** | Shows the whole sheet. |
| **Zoom to selected field** | Zooms to the field selected in the editor. Shown when a field is selected. |
| Click a field or zone | Selects it in the field editor. |

Selecting a field (in the table, the editor or the scan) zooms to it automatically.

### What the colours mean {#results-viewer-colours}
<!-- keywords: overlay colours, teal, amber, dashed, blue, green box, purple box, marked bubble -->

| On the scan | Meaning |
|---|---|
| Filled teal circle | A bubble that was read as marked. |
| Faint teal circle | A bubble that was read as empty. |
| Amber box | A field or zone with a problem. |
| Dashed amber box | A field with an unclear mark, a light mark read because of the template's Light marks setting, or a one- or two-bubble question read from its bubble's centre. |
| Blue box | A field or zone a reviewer corrected. |
| Thick teal box | The selected field or zone. |
| Blue outline | A barcode zone. |
| Purple outline | A QR code zone. |
| Green outline | An ICR or handwriting zone. |
| Grey outline | An image crop zone. |

Each zone is labelled with its name and, once read, its value (for example *Mobile_No: 9876543210*).

### Aligned and unaligned sheets {#results-viewer-aligned}
<!-- keywords: aligned, unaligned, original scan, markers not found banner, no overlay -->

Normally the scan is shown aligned: cut to the frame between the corner markers and straightened, so the boxes sit exactly on the bubbles. When the corner markers were not found, there is nothing to align to. The viewer then shows the original scan without boxes, with the note *Alignment markers were not found on this sheet, so it is shown unaligned. You can still check and type its values.*

### Sheets scanned upside down {#results-viewer-upside-down}
<!-- keywords: upside down, turned, rotated, 180 degrees, scanned the wrong way up, read upright -->

A sheet that went through the scanner upside down is read as if it had been scanned upright, and the viewer shows it upright with its boxes on the bubbles. Under the file name the sheet says *Scanned upside down: read and shown upright*. Nothing else marks it: its status, answers, codes and handwriting are those of the sheet scanned upright, and the scan file itself is not changed (**File** and **File Path** name it as it is). See [Sheets scanned upside down](guide:process-upside-down).

A batch processed before CRATOR could do this keeps what it read: a sheet read upside down then stays so in Results and in **Read all handwriting again**. Process that batch again to read it upright.

### Zones outside the frame {#results-viewer-outside}
<!-- keywords: outside markers, below markers, contact boxes, extra area, view extent -->

Barcode, ICR, handwriting and image zones are cut from the original scan, so a template can place them outside the corner markers (for example contact boxes printed below the bottom markers). The viewer then shows that extra area as well, so those zones can be checked too.

### The scan could not be shown {#results-viewer-missing}
<!-- keywords: scan could not be shown, image missing, moved, renamed, deleted scans -->

If the scan file was moved, renamed or deleted after processing, the viewer says *The scan could not be shown. The image file may have been moved, renamed or deleted since processing. The values read from it are still listed on the right.* You can still correct and verify values. Put the scans back in their original folder to see them again.

## The sheet header {#results-sheet-header}
<!-- keywords: previous sheet, next sheet, file name, mark verified button -->

Above the viewer:

| Control | What it does |
|---|---|
| **Previous sheet** (up arrow) | Opens the sheet above in the list. Key [[K]]. |
| **Next sheet** (down arrow) | Opens the sheet below. Key [[J]]. |
| File name | Hover to see the full path of the scan. Below it: *12 of 340* (position in the current list) and the sub-folder. |
| **Mark verified (V)** / **Verified** | Marks the sheet as checked, or removes the mark. Key [[V]]. |

## Why this sheet needs review {#results-why-list}
<!-- keywords: why this sheet needs review, needs review because, reasons list, jump to field, issues list -->

At the top of the field editor, **Needs review because** lists every reason the open sheet is flagged, grouped by kind, most important first (with an issue filter selected, that kind comes first). Each reason is followed by the fields it concerns, as small buttons:

- *More than one bubble marked*: **Q12** **Q31**
- *Same ID as another sheet*: **Roll_No**

Click a field button to jump to it: it is selected in the editor and the viewer zooms to it on the scan. The selected field's button is highlighted. Hover over a button for its tooltip, *Show Q12*, with the detail when there is one (for example *More than one bubble marked: AB.*), otherwise *Zooms to it on the scan and opens it here to check or correct.*

When nothing is left to check, the panel says so instead: *Read cleanly: nothing to check.*, *Corrected: nothing left to check.*, or for a verified sheet *Verified. A reviewer checked this sheet, so its flags are cleared.*

Problems that concern the whole sheet rather than one field appear as a notice above the list, for example *Corner markers not found (sheet not read). You can still type the values by hand and mark the sheet verified.*

## The field editor {#results-field-editor}
<!-- keywords: field editor, correct value, change answer, edit, fix value -->

The field editor, to the right of the viewer, shows one field of the open sheet at a time.

![The field editor with answer bubbles, the value box and the field chips](shot:results-field-editor)

From top to bottom:

- A notice for a problem with the whole sheet, if any, and the **Needs review because** list (see [Why this sheet needs review](guide:results-why-list)).
- **< field name >**: the selected field. **Previous field** and **Next field** step through the fields in order ([[Enter]] in the value box also moves on).
- A save note (*Saving…*, *Saved* or *Not saved*) and an **Edited** badge when a reviewer changed this field.
- The problem with this field, if any (for example *More than one bubble marked (AB)*).
- *As read by the AI: …*, for a value AI read that CRATOR laid over tidied (an e-mail address: spaces, dots or dashes at its ends, a misspelt `gmail.com`; see [Kind of text and the e-mail and mobile check](guide:drawer-kind-check)) or with a doubtful letter taken from another value (see [A doubtful letter of the e-mail address from another value](guide:drawer-hint-from)): what AI gave, beside the value in the box.
- Answer bubbles (for bubble answers) and a **Clear** button.
- The value box.
- A one-line reminder of the keys.
- **In the result files**: CRATOR's own columns as the result files write them for this sheet, under their titles: `Error`, `Review Notes`, and with handwriting `Handwriting To Check`, with a correction window `Correction` (a `1` is shown in orange). A column left out of the result files (see [Column order](guide:results-column-order)) is still shown, its title struck through. They change as soon as you type a value or mark the sheet verified, and **Save result files** writes exactly that. `Correction` is *blank* on a sheet that could not be checked (see [The correction window](guide:drawer-printed-details)).
- Chips for every field of the sheet.

### Correct an answer with the bubbles {#results-editor-bubbles}
<!-- keywords: click bubble, change answer, double mark fix, clear answer, bubbles -->

For a bubble answer (a question, a single choice such as gender), the editor shows its options as bubbles, with the current answer filled in. **Clicking a bubble saves at once.**

- **One answer allowed**: click an option to make it the answer. On a double-marked question (say A and C were read), click **C** to keep only C. Click the only marked option to clear it.
- **Several marks allowed** (matrix match, for example): each click adds or removes that option.
- **Clear** makes the answer blank.

> [!EXAMPLE]
> Q12 shows *More than one bubble marked (AB)*. The zoomed scan shows that A was erased and B is the real answer. Click **B**: the value becomes `B`, the flag on Q12 disappears and its cell turns blue.

### Type a value {#results-editor-typing}
<!-- keywords: type value, roll number correction, name correction, typing, value box, invalid answer -->

Fields made of several columns (roll number, name, date, a joined paper type such as `BB`) and text zones (barcode, ICR, handwriting) have no bubbles: type the value in the box. You can also type bubble answers.

- **Bubble answers**: type the option letters (`b` becomes `B`). Spaces, commas and plus signs are ignored, so `a, c` is saved as `AC` on a question that allows several marks. Only the field's options are accepted. Anything else shows a red hint such as *Use A, B, C, D, or leave it blank.* (*Use A, B, C, D (one or more), or leave it blank.* where several marks are allowed) and is not saved.
- **Text values**: saved as typed, without spaces at the start or end. Fields whose bubbles are all capital letters (a name grid, a paper type) are saved in capitals.
- Leave the box empty to make the value blank (the box shows *blank*).

A typed value saves by itself half a second after you stop typing, and also when you press [[Enter]], click elsewhere, or move to another field or sheet. [[Esc]] puts back the saved value while you are still typing.

If you typed an invalid value and then moved to another field or sheet, a message names the field that was not saved, for example *Q7 was not saved* with *“E” is not a valid answer.* and what the field accepts.

### Saving {#results-editor-saving}
<!-- keywords: saving, saved, not saved, change not saved, autosave, instant save, close window -->

Every change is saved straight away, one after another in the order you made them. The note beside the field name shows:

| Note | Meaning |
|---|---|
| *Saving…* | A save is taking a moment (it only appears if the save takes longer than a blink). |
| *Saved* | Your change is stored. The note disappears after a couple of seconds. |
| *Not saved* | The change could not be stored. A message *Change not saved* explains why, and the field shows the stored value again. |

If you try to close the window while a change is still on its way, your browser asks you to confirm first.

Corrections are stored in the results folder (in `.crator/edits.json`), with every change logged in `.crator/audit.jsonl`. They never alter what was read: the original reading stays in the record, so a correction can always be reverted.

> [!TIP]
> Saving the value a sheet already has changes nothing, so it does not clear a flag. If a flagged value is actually right, mark the sheet verified instead of retyping it.

### Field chips {#results-editor-chips}
<!-- keywords: field chips, all fields, overview, amber chip, blue chip -->

At the bottom of the editor, every field of the sheet is shown as a small chip with its name and value (`·` for blank). Amber chips have a problem, blue chips were corrected, and the selected one is highlighted. Click a chip to select that field. Hover to see the field name and value.

### Sheets with an error {#results-editor-error-sheets}
<!-- keywords: error sheet, could not be read, type values by hand, markers not found sheet -->

A sheet with an error has no values read from it. The editor shows the reason at the top (for example *Corner markers not found (sheet not read).*) and adds *You can still type the values by hand and mark the sheet verified.*

Once you type a value into an error sheet, it moves from *Error* to *Needs review* (the sheet-level problem is still listed). Verify it to make it OK. On the Evaluate screen, sheets still in error are left out of grading or counted as absent, depending on the **Unreadable sheets** setting.

## Verify a sheet {#results-verify}
<!-- keywords: verify, verified, mark verified, checked, approve, accept, clear flags -->

**Verifying** says "a person checked this sheet and its values are right". Click **Mark verified (V)** or press [[V]]:

- every remaining flag of the sheet is cleared and it counts as OK,
- its Status shows the blue **Verified** badge,
- the sheet is listed under **Edited**,
- the result files say *Verified by reviewer* in the *Review Notes* column (after **Save result files**).

Click **Verified** (or press [[V]] again) to remove the mark. The flags come back, except on fields you corrected.

Use it when the values read are right even though something was flagged (a light but clear mark), and after correcting a sheet when you want to record that it was checked.

## Keyboard shortcuts {#results-shortcuts}
<!-- keywords: keyboard, shortcuts, j k, v, x, enter, esc, hotkeys -->

| Key | What it does |
|---|---|
| [[J]], [[↓]] or [[Page Down]] | Next sheet. |
| [[K]], [[↑]] or [[Page Up]] | Previous sheet. |
| [[V]] | Mark the open sheet verified, or remove the mark. |
| [[X]] | Tick or untick the open sheet. |
| [[Ctrl+A]] (in the table) | Tick every sheet in the list. |
| [[Esc]] | Clear the ticks (in the value box: undo typing). |
| [[Enter]] | The sheet's next problem; after its last one, the next sheet. |
| [[Shift+Enter]] | The sheet's problem before. |
| An answer's key ([[A]], [[B]], [[1]], [[2]] …) | Sets that answer on the field shown and moves to the next problem. |
| [[Enter]] (in the value box) | Save and move to the next field. |

While the cursor is in the value box, letters are typed into it. Click the scan or the table first to use [[J]], [[K]], [[V]], [[X]], [[Enter]] and the answer keys. Key combinations with [[Ctrl]] or [[Alt]] (such as [[Ctrl+V]] to paste) are never taken as review shortcuts. [[Enter]] on another button (the top bar, a dialog) presses that button as usual.

### Review with the keyboard {#results-keyboard-review}
<!-- keywords: keyboard review, enter next problem, next problem, answer keys, press letter, a b c d keys, 1 2 3 4 keys, fast review, shift enter -->

With a sheet open and the cursor not in a box (click the scan or the table first):

1. The sheet opens at the first problem of its **Needs review because** list.
2. Press the right answer's key ([[A]], [[B]], [[C]], [[D]], or [[1]], [[2]] … when the answers are digits): it is set, saved, and the next problem in the list is shown. On a question that takes several answers, the key adds or removes that answer instead and stays.
3. If the reading is right, press [[Enter]]: the next problem, without changing anything. [[Shift+Enter]] goes back one.
4. After the last problem, the answer key sets it and stays there; [[Enter]] then opens the next sheet in the list (the list is asked for again, so a sheet with nothing left leaves a filtered list). On a sheet with nothing to check, [[Enter]] opens the next sheet at once.

[[Enter]] follows the order of the **Needs review because** list, left to right and top to bottom. A problem you put right drops out of the list; from a problem you put right, [[Enter]] goes to the first problem still left (one you skipped), and from the last problem left to the next sheet. An answer's key acts on bubble answers with one-character options (A to D, 1 to 4, T/F …); on a field that has an answer with the same letter as a shortcut (a class written **V** or **X**), the answer wins. For free text (a name, a barcode) click the value box and type.

## A list of any size {#results-large-lists}
<!-- keywords: preparing the list, large batch, lakh, slow, placeholder, try again, fetched -->

CRATOR keeps each batch's list on this computer, so a batch of a lakh of sheets opens, filters and searches in about a second.

- **The first time a batch is opened on this computer** (also a batch from an older CRATOR, or a batch processed again), the list is prepared once: *Preparing the list: 34,000 of 1,09,080 sheets*. The buttons above it work meanwhile. Leaving the screen stops it; it starts again the next time the batch is opened. A batch processed on this computer is prepared right after its sheets are read, so it opens at once.
- **After the Intelligence switch** the list is prepared again in the other reading, and **after a handwriting reading** (or a Google batch's answers) the sheets whose handwriting changed are updated: *Updating the list with the handwriting read: n of m sheets. The rows are shown as they were until it is done.* The rows stay on the screen meanwhile (about half a minute at 1,09,080 sheets after a whole reading): a sheet you open shows its scan at once and its values when the update is done.
- **Only the rows on the screen are fetched**, a few hundred at a time, as you scroll. A row not fetched yet shows a faint line for a moment; it cannot be opened or ticked. [[J]] and [[K]] wait for the next row rather than skip it. If a part of the list cannot be fetched, its place says *These sheets could not be loaded* with **Try again**.
- The counts on the filters, the list and *n of m* above the open sheet always come from the same moment: after every save, verify or bulk action the list and its counts are read again together.
- **A correction, a bulk action or its Undo made while a handwriting reading or a bulk action is being added to the list is saved at once**; the list then shows it a moment later. While the list is being prepared (the first time, after the Intelligence switch) they wait for it and are then done, and so does Export selected: the bar shows that it is busy meanwhile. If the list is still not ready after a long time, nothing is changed and CRATOR says *The list of this batch is being prepared. Try again in a moment.* **Copy file names** does not wait: it says the same words, and you can copy them a moment later.
- A bulk action on many thousands of sheets is saved at once; the list then shows *Updating the list with the changes: n of m sheets* above the rows while it follows. The counts and the rows are updated together when it is done.
- When this computer's disk is full or the folder that keeps the lists cannot be written, the list is kept in memory while CRATOR runs (about 400 MB for a lakh of sheets), and a note above it says so. A batch too big to keep in memory is not shown until there is room on the disk: Results says so. A correction is never lost to it: what you typed is saved in the batch's record first.
- If the list kept on this computer is found damaged (after a power cut, for example), it is prepared again by itself, with the same progress line.
- If the batch's folder cannot be read (a network folder or USB drive that is not connected), Results says so; it tries again when the folder is back.

## Act on several sheets at once {#results-bulk}
<!-- keywords: bulk, bulk actions, many sheets, batch edit, select several, mass verify -->

Tick one or more sheets and the top bar becomes the bulk-action bar. The filters and search stay usable.

![The bulk-action bar with 25 sheets selected](shot:results-bulk-bar)

| Control | What it does |
|---|---|
| **x** (*Clear selection*) | Clears the ticks. Key [[Esc]]. |
| *25 selected* | How many sheets the action will cover, and the filter and search they come from (*in Multiple marks, “room-3”*). |
| **Mark verified** | Verifies every selected sheet. |
| **Mark not verified** | Removes the verified mark. |
| **Set value…** | Writes one value into one column on every selected sheet. |
| **Export selected** | Saves a CSV and an Excel file with only these sheets. |
| **⋯** (*More actions*) | **Copy file names**, **Revert corrections…**, **Clear selection**. |

Each action is saved in one step, after any single correction still being saved. When it is done, a message says what changed, with an **Undo** button.

### Mark verified and Mark not verified {#results-bulk-verify}
<!-- keywords: bulk verify, verify many, unverify, mark not verified -->

**Mark verified** marks the selected sheets as checked by a reviewer; their remaining flags are cleared. **Mark not verified** removes the mark; any flags the sheets had come back.

The message says how many sheets changed, for example *25 sheets marked verified. 3 other sheets already were verified.* If nothing needed changing it says *Nothing to change*.

### Set value {#results-bulk-set-value}
<!-- keywords: set value, same value on many sheets, paper type for all, fill column, bulk edit value -->

**Set value…** opens the *Set a value* dialog: *Writes the same value on N selected sheets. Sheets that already have it are left as they are.*

![The Set a value dialog](shot:results-set-value)

1. **Column**: choose the column, grouped under *Sheet details* and *Questions*. It starts on the field selected in the editor.
2. **Value**: click the bubbles (for a bubble answer) or type the value. It is checked exactly like typing in the field editor. Leave it blank to clear the value.
3. Read the line below, for example *Paper_Type becomes “BB” on 40 selected sheets. You can undo this right after.*
4. Click **Set on 40 sheets** (or **Cancel**).

> [!EXAMPLE]
> One exam room forgot to mark the paper type. Their file names all start with `room-7`. Search `room-7`, tick the header checkbox, click **Set value…**, choose `Paper_Type`, type `CC` and click **Set on 38 sheets**.

### Revert corrections {#results-bulk-revert}
<!-- keywords: revert, undo corrections, go back to what was read, reset sheet, remove edits -->

**⋯ > Revert corrections…** asks *Revert corrections on N sheets?* — *Values typed by a reviewer go back to what was read from the scan, and verified marks are removed. You can undo this right after.* Click **Revert corrections** to go ahead.

Use it to start a sheet's review again, or to undo a mistaken **Set value** after the Undo button has gone.

### Export selected {#results-bulk-export}
<!-- keywords: export selected, export some sheets, partial export, subset, send flagged sheets -->

**Export selected** saves a CSV and an Excel file with only the selected sheets, beside the batch's result files (for a batch named after its bundles, in the output folder's **CSV** and **Excel** folders), under a new name such as:

`Exam-Oct - 25 selected - 2026-10-04 14.05.31.csv` (and `.xlsx`)

The full result files are not changed, and an existing file is never overwritten. The columns are the same as in the full files; the Excel *Run info* sheet adds *Selection* (*25 of 1,289 sheets*) and *Exported* (date and time). The message (*Exported 25 sheets*) gives the new name and has an **Open** button that opens the new Excel file. If the folder cannot be written to, you see *Export failed* with *The results folder cannot be written to (is a file open in Excel?). Close it and try again.*

### Copy file names {#results-bulk-copy}
<!-- keywords: copy file names, list of files, clipboard, paste file names -->

**⋯ > Copy file names** copies the file names of the selected sheets to the clipboard, one per line, ready to paste into an e-mail or a spreadsheet. It copies the names of every ticked sheet, also those not drawn yet.

### Undo {#results-bulk-undo}
<!-- keywords: undo, undo bulk, mistake, revert bulk action -->

The message after a bulk action has an **Undo** button for about 7 seconds. Undo puts back only what that action changed: corrections you made on the same sheets afterwards are kept. The message *Undone. 25 sheets are back as before.* confirms it.

CRATOR remembers the last 20 bulk actions until it is closed. After the message has gone, use **Revert corrections…** or correct the sheets again. If an action can no longer be undone you see *This change can no longer be undone.*

## Common tasks {#results-tasks}
<!-- keywords: how to, workflow, step by step, review workflow -->

### Review every flagged sheet {#results-task-review}
<!-- keywords: review workflow, go through flagged, check all flagged sheets -->

1. Open the batch and click **Needs attention**.
2. The first sheet opens, zoomed to its first problem. Read the reason in the Status column or the reasons list.
3. If the value is wrong, correct it (click the right bubble or type the right value) and press [[Enter]] in the value box. If it is right, press [[V]]. The cursor stays in the value box after [[Enter]], where [[V]] would type a letter: click the scan or the table first. For bubble answers the keyboard is quicker: press the right answer's key, or [[Enter]] to keep it, problem after problem (see [Review with the keyboard](guide:results-keyboard-review)).
4. As soon as the change is saved, a sheet with nothing left leaves the list, and the counts on the filters change with it. The sheet stays open (its header says *Not in this list*); [[Enter]], [[J]] or [[V]] opens the next one. Repeat until the list says *Nothing needs attention*.
5. Click **Save result files**.

> [!TIP]
> Work one filter at a time (for example all **Duplicate IDs**, then all **Unclear handwriting**): the viewer zooms to the same kind of problem on every sheet, which is quicker.

### Correct a misread roll number {#results-task-roll-number}
<!-- keywords: wrong roll number, fix id, change roll number -->

1. Click the roll number cell of the sheet: the viewer zooms to the roll number grid.
2. Type the correct number in the value box and press [[Enter]].
3. If it was a duplicate, the **Duplicate IDs** flag disappears from both sheets once the numbers differ.

### Hand a list of problem sheets to someone {#results-task-list}
<!-- keywords: share list, send to colleague, rescan list, problem sheets list -->

1. Click **Errors** (or another filter).
2. Tick the header checkbox: every sheet of the list is ticked.
3. Choose **⋯ > Copy file names** for a plain list, or **Export selected** for CSV and Excel files with the values and review notes.

## Links into Results {#results-deep-links}
<!-- keywords: deep link, link, url, open sheet directly, filter link -->

Other screens open Results at exactly the right place:

- **Review N flagged sheets** on the Process screen opens the batch with **Needs attention** selected (**Browse results** when nothing was flagged).
- Clicking a student's answer on the Evaluate screen opens the batch searched to that student's file, zoomed to that question, with a button back to the student. **Open the scan in Results** does the same without choosing a question.

These links name the results folder, and optionally the filter, search text and column. They only work for folders in the results list: a link to an unknown folder shows *These results could not be opened* with the reason *This results folder is not known to CRATOR. Open it from the Results screen first.* Use [Open results folder](guide:results-open-folder) once, then the link works.

## The Results badge in the sidebar {#results-sidebar-badge}
<!-- keywords: sidebar badge, number on results, red number, count in sidebar, notification -->

The number next to **Results** in the sidebar is how many sheets still need review (including errors) in the **most recent results** in the list. Hover over it to read, for example, *11 sheets need review. In the most recent results.*

It goes down as you correct and verify sheets, and up if handwriting read later flags more sheets. It is hidden when nothing needs review. If you delete that results folder or remove it from the list, the badge follows the next batch in the list. It is checked again after your changes on this screen and whenever you come back to the CRATOR window.

## How corrections are kept {#results-how-stored}
<!-- keywords: where are corrections saved, edits file, audit, history of changes, original values -->

- What was read during processing is never changed. Corrections and verified marks are kept in a separate file (`.crator/edits.json`) in the results folder, and every change (when, which sheet and column, from what, to what) is added to `.crator/audit.jsonl`.
- Values read later by **Read handwriting** go into their own file too; a value a reviewer typed always wins over them.
- The CSV, Excel and Access files are built from all of this whenever they are written (**Save result files**, after reading handwriting, or at the end of a run). Both **Save result files** and reading handwriting rewrite every result file the batch already has, plus the formats ticked under **Result files**.
- Processing the same bundles again and choosing **Replace it** **replaces** the results, corrections included. CRATOR asks first (**Keep both** saves the new reading as a copy, `E2_E4 (2)`) and keeps the previous results as a backup. See [How do I start over?](guide:troubleshooting-start-over)

## Troubleshooting {#results-troubleshooting}
<!-- keywords: problem, not working, help, results issues -->

### My corrections are not in the Excel file {#results-trouble-not-in-excel}
<!-- keywords: excel old values, csv not updated, corrections missing in file -->

Corrections are saved at once, but the files are only rewritten when you click **Save result files**. Click it, then open the file again. If Excel had the file open, close it first.

### "These results could not be opened" {#results-trouble-cannot-open}
<!-- keywords: could not be opened, not known to crator, no crator results found -->

The message under it says why:

- *This results folder is not known to CRATOR. Open it from the Results screen first.*: use **Open results folder** and choose the folder.
- *No CRATOR results were found in this folder.*: the `.crator` folder is missing or incomplete. It must stay next to the result files; copy it back if it was moved.

Click **Back to results** to return to the list.

### "Change not saved" {#results-trouble-not-saved}
<!-- keywords: change not saved, save failed, error saving -->

The correction could not be stored, usually because the CRATOR agent stopped answering or the results folder cannot be written to (a read-only or disconnected drive). The field shows the stored value again. Check that the folder is still available, then make the change again.

### A sheet vanished from the list after I fixed it {#results-trouble-vanished}
<!-- keywords: sheet disappeared, where did my sheet go, list changed -->

That is expected: the sheet no longer has the problem the filter shows. Click **All** or **Edited** to find it again.

### J and K type letters instead of moving {#results-trouble-keys}
<!-- keywords: shortcuts not working, j k not working, keys typing -->

The cursor is in the value box. Click the scan or a row in the table, then press [[J]] or [[K]].
