---
id: getting-started
title: Getting started
icon: Rocket
summary: What CRATOR does, the four-step workflow with a complete first run, the app window, where your files go and how to scan well.
keywords: [start, introduction, overview, first run, tutorial, workflow, layout, sidebar, files, folders, scanning, OMR, bubble sheet]
---

## What CRATOR does {#getting-started-what}
<!-- keywords: about, introduction, OMR, optical mark recognition, bubble sheet, answer sheet, what is crator -->

CRATOR reads scanned answer sheets (OMR or bubble sheets) on your own computer. You give it a folder of scans and a template that says where everything sits on the sheet. CRATOR then reads, for every sheet:

- the filled bubbles: answers, roll numbers, names written in bubble grids, dates, paper type or set, and any other choice;
- barcodes and QR codes printed on the sheet;
- ICR boxes (one handwritten digit or letter per box, such as a mobile number), read on this computer;
- free handwriting (a name, a class, an e-mail address), read on this computer, or with AI if you set it up (optional).

It writes the results as a CSV file and an Excel workbook (and an Access database if you want one), flags every sheet that needs a human look, lets you correct those sheets next to the scan, and grades the batch against an answer key with marks, grades, ranks and a PDF analysis.

CRATOR also lets you make your own sheets: draw a template on a scan of an existing sheet, or design and print a brand-new sheet.

> [!NOTE]
> Everything runs on your computer. Scans and results never leave it. The only exceptions are handwriting boxes you choose to read with AI (only those small box images are sent to the AI service; see [Set up AI (optional)](guide:settings-gemini)) and the update check, which asks GitHub whether a newer version exists.

## How CRATOR runs on your computer {#getting-started-how-it-runs}
<!-- keywords: agent, local agent, browser, CRATOR.exe, OMR CRATOR, CRATOR.app, start, launch, 127.0.0.1, 5757, offline -->

CRATOR has two parts:

- **The local agent.** `CRATOR.exe` on Windows (keep its `CRATOR_Files` folder next to it) or **OMR CRATOR** on a Mac (in Applications). It does the reading, grading and file work.
- **The CRATOR window.** A page in your web browser that the agent opens for you. This is where you work.

The agent only listens to your own computer (address `127.0.0.1`, port `5757`), so nobody else on the network can use it. You can close and reopen the browser tab at any time; the agent keeps running until you click **Exit CRATOR** in the sidebar.

Starting CRATOR opens one browser tab, as soon as CRATOR is ready. Starting it again while it runs (to get its tab back after closing it) opens a tab again; the second click of a double click does not, and clicking again while CRATOR is still starting adds nothing. After an update CRATOR opens no extra tab: the tab you started the update in reloads by itself.

## The four-step workflow {#getting-started-workflow}
<!-- keywords: steps, process, how to use, order, template, review, grade, evaluate -->

Every batch goes through the same four steps. Each step has its own screen in the sidebar.

| Step | Screen | What you do | Result |
|---|---|---|---|
| 1. Template | **Templates** (choose it on **Process**) | Pick a built-in template, or make one for your sheet. | CRATOR knows where every bubble, code and box is. |
| 2. Process scans | **Process** | Choose the template and the folder of scans, test on a few sheets, start. | CSV and Excel results, with each sheet marked OK, Needs review or Error. |
| 3. Review results | **Results** | Look at the flagged sheets next to their scans and correct them. | Clean results; the files are updated with your corrections. |
| 4. Evaluate / grade | **Evaluate** | Enter the answer key and the marking, then grade. | An Excel results file with marks, grades and ranks, plus an analysis PDF. |

### Step 1: Template {#getting-started-step-template}
<!-- keywords: template, built-in, Olympiad, quick test, standard exam, JEE, survey, draw, design -->

A template describes one kind of sheet: the corner markers, the bubble blocks (questions, roll number, name, date, choices) and any zones (barcode, QR code, ICR boxes, handwriting, image crops). CRATOR comes with built-in templates:

- **Olympiad, 50 questions** (the default on the Process screen),
- **Quick test - 50 questions**,
- **Standard exam - 100 questions**,
- **JEE pattern**,
- **Survey - 20 statements**.

The last four are starter sheets made with the designer; you can print them and use them as they are. For your own sheet, open [Templates](app:templates) and either draw a template on a scan of the sheet, or design a new printable sheet. See the [Templates](guide:templates), [Template drawer](guide:drawer), [Sheet designer](guide:designer) and [Printing](guide:printing) chapters.

### Step 2: Process scans {#getting-started-step-process}
<!-- keywords: process, run, scan folder, start processing -->

On [Process](app:process) you choose the template and the folder of scans, test the template on a few real sheets (and calibrate it if the boxes sit slightly off), then click **Start processing**. CRATOR shows one clock for the whole run and each part's speed and time left, and when it is done it tells you how many sheets are OK, need review, or have errors. See [Process sheets](guide:process-overview).

### Step 3: Review results {#getting-started-step-review}
<!-- keywords: review, flagged, needs review, correct, verify -->

On [Results](app:results) you open the batch, filter to the sheets that need attention (multiple marks, unclear marks, unread codes, duplicate roll numbers and so on), and correct each one next to its scan. Corrections save by themselves; click **Save result files** to write them into the CSV and Excel files. See the [Results chapter](guide:results-overview).

### Step 4: Evaluate and grade {#getting-started-step-grade}
<!-- keywords: grade, evaluate, answer key, marking, ranks, Excel, PDF, report -->

On [Evaluate](app:evaluate) you enter the answer key (typed, pasted, imported from Excel, or read from a master sheet), set the marking (for example +4 for a correct answer and -1 for a wrong one), optionally grades and sections, and click **Grade**. CRATOR writes an Excel results file with ranks and an analysis PDF, and shows a dashboard. See the [Evaluate chapter](guide:evaluate).

## Your first run, from scans to a graded Excel file {#getting-started-first-run}
<!-- keywords: tutorial, example, walkthrough, first time, step by step, quick start, how do I start -->

> [!EXAMPLE]
> A class test: 120 students filled the built-in **Quick test - 50 questions** sheet (a 6-digit roll number grid and 50 questions with options A to D). The filled sheets form Mathematics bundle 12 and were scanned into its bundle folder, `D:\OMR_Crator_Process\1. Input\MBDL012`. You want an Excel file with every student's marks and rank, using +4 for a correct answer and -1 for a wrong one.

1. **Scan the sheets.** Put all 120 scans in the bundle folder `D:\OMR_Crator_Process\1. Input\MBDL012` (JPG, PNG, TIFF, BMP or WEBP; sub-folders are fine). Other bundles scanned at the same time go into folders of their own beside it. See [Tips for good scans](guide:getting-started-scan-tips).
2. **Open Process.** Click **Process** in the sidebar.
3. **Choose the template.** In the **Template** panel click **Change**. In **Choose a template**, type `quick` in the search box and click the **Quick test - 50 questions** card. The panel now shows that template.
4. **Choose the scans.** In the **Sheets** panel, click **Browse** next to **Scanned sheets folder** and pick `D:\OMR_Crator_Process\1. Input`. Under it CRATOR names the batch after its bundles: "Batch name **M12** · 1 bundle, 120 sheets" (see [Batch names](guide:process-batch-name)). **Output folder** shows the default, `Downloads\CRATOR Results`. Leave it, or click **Browse** to pick another place, for example `D:\OMR_Crator_Process\2. Output`. To also make small JPG copies of the scans, tick **Compress scans to JPG**.
5. **Test on a few sheets.** Click **Test on samples**, keep **Sheets** at 5 and click **Run test**. CRATOR reads 5 sheets spread through the folder. Click each sheet in the list and check that the marked bubbles (filled in teal) match what the student marked. If the boxes sit off the bubbles on every sheet, click **Auto-calibrate**, then **Save calibration** (see [Calibration](guide:process-calibrate)).
6. **Process the whole folder.** Click **Looks right - process all** in the test window (or close it and click **Start processing**). The **Processing** panel shows one clock for the whole run, and a row for each part with the sheets done, the speed and the time left. The sheet's name, class and date boxes are read at the same time, on this computer (they are set to Offline in the template). With an AI key on this computer, **Handwriting** **With AI check** (the default) then has Google check the unclear ones; choose **Without AI** to keep everything on this computer.
7. **Read the finished panel.** For example: **OK** 112, **Need review** 7, **Errors** 1. The CSV and Excel files are already in the output folder: `CSV\M12.csv` and `Excel\M12.xlsx`.
8. **Review the flagged sheets.** Click **Review 8 flagged sheets**. Results opens with only those sheets. For each one, look at the highlighted field on the scan and click the right bubble or type the value (correcting a field clears its flag). If what was read is right, press [[V]] to mark the sheet verified. [[J]] and [[K]] move to the next and previous sheet. These letter keys work when the cursor is not in the value box (click the scan or the table first).
9. **Open Evaluate.** Click **Grade** in the top bar of the Results screen (or open **Evaluate** in the sidebar and click the batch). Right after a run, **Grade with an answer key** in the finished panel on Process does the same.
10. **Enter the answer key.** On **Answer key**, click question 1 and type the letters of the correct answers one after another (for example `C`, `A`, `D` ...). Each letter fills the question and moves to the next.
11. **Set the marking.** On **Marking**, click the **+4 / −1** preset (4 marks for a correct answer, minus 1 for a wrong one, 0 for a blank).
12. **Grade.** Click **Grade**. When it finishes, the **Results** tab shows the dashboard. Click **Excel** to open the graded workbook with every student's marks and rank.

That is the whole cycle. Next time you use the same template, steps 3 and 5 are already done: CRATOR remembers your template and folders.

> [!TIP]
> Test on samples every time you start a new batch from a different scanner or print run. It takes a few seconds and shows exactly what the full run will read.

## The app window {#getting-started-layout}
<!-- keywords: layout, window, screen, interface, tour, navigation, main window -->

![The CRATOR window: the sidebar on the left with the screens, the Results badge and the footer controls; the selected screen on the right](shot:getting-started-window)

The window has two parts: the **sidebar** on the left and the selected **screen** on the right.

### Sidebar {#getting-started-sidebar}
<!-- keywords: sidebar, navigation, menu, screens, tabs, Process, Results, Evaluate, Templates, Tools, Settings, Guide -->

At the top is the CRATOR name ("OMR studio"). Below it are the screens:

| Item | What it is for |
|---|---|
| **Process** | Choose a template and a scans folder, test, and process the batch. The screen CRATOR opens on. |
| **Results** | Open a batch, review flagged sheets, correct values, save result files. |
| **Evaluate** | Answer keys, marking, grades, ranks, dashboard and reports. |
| **Templates** | The template library; draw or design templates; print sheets. |
| **Guide** (under **More**) | This guide. [[F1]] opens it at the chapter for the screen you are on; the sidebar shows the key next to the name. |
| **Tools** (under **More**) | The file name check. (JPG copies of the scans are made on Process.) See [Tools](guide:tools-overview). |
| **Settings** (under **More**) | Theme, processing defaults, AI for handwriting (optional), templates folder. See [Settings](guide:settings-overview). |

The selected screen is highlighted.

![The sidebar footer: version and update button, connection status, theme toggle, Exit CRATOR and collapse](shot:getting-started-sidebar-footer)

The bottom of the sidebar (the footer) holds, from top to bottom:

- **Version** (for example `Version 2.0.0`) and the update button (see [Updates](guide:getting-started-updates));
- the connection status: a dot with **Agent connected**, or **Connecting** while the agent is not answering;
- three small buttons: the theme toggle, **Exit CRATOR** (the power icon) and **Collapse sidebar**.

### Results badge {#getting-started-badge}
<!-- keywords: badge, count, number, red number, sheets need review, sidebar number -->

When the most recent batch in your results list has sheets that need review or have errors, a number appears next to **Results**. Point at it to see, for example, "7 sheets need review" and "In the most recent results."

- It counts the sheets with the status Needs review or Error in the newest batch of the results list. Sheets you verify, or whose flagged fields you correct, stop counting.
- It updates when a run finishes, after each correction on the Results screen, when CRATOR reconnects, and when you come back to the CRATOR window from another program.
- If you remove that batch from the results list, or its folder is deleted, the badge follows the next newest batch. It is hidden when the count is 0 or the list is empty.

### Theme toggle {#getting-started-theme}
<!-- keywords: dark mode, light mode, theme, night, colours, appearance -->

The sun or moon button in the sidebar footer switches between the light and dark theme (its tooltip says **Light theme** or **Dark theme**). The choice is remembered on this computer. The same choice is in [Settings > Appearance](guide:settings-appearance), which also has **Use defaults** to switch back to the theme your system uses. When you never chose a theme, CRATOR starts in the theme your system uses.

### Collapse the sidebar {#getting-started-collapse}
<!-- keywords: collapse, expand, narrow sidebar, hide sidebar, more space -->

**Collapse sidebar** (the double arrow at the bottom right of the sidebar) shrinks the sidebar to icons, which gives the screen more room (useful in the review and editor screens). Point at an icon to see its name. **Expand sidebar** brings the names back. In the collapsed sidebar the version, the update button and **Exit CRATOR** are hidden; expand it to use them. CRATOR remembers the choice.

### Connection status and the reconnecting overlay {#getting-started-connection}
<!-- keywords: reconnecting, connection lost, agent stopped, not responding, overlay, Connecting, spinner -->

The CRATOR window checks the local agent every 3 seconds. If the agent stops answering twice in a row (for example while it restarts after an update, or if it was closed), the window shows **Reconnecting to CRATOR…** with the text *"The local agent stopped answering. Your unsaved work on this page is kept; it continues as soon as CRATOR is back."*

While this message is shown, the page behind it does not react to clicks or keys, so nothing half-saved can happen. Nothing is lost: the drawer, the designer and the Evaluate screens keep their unsaved work. As soon as the agent answers again, the message disappears and you continue where you were.

![The reconnecting message over the screen while the agent is not answering](shot:getting-started-reconnect)

If it does not come back, start CRATOR again (`CRATOR.exe`, or **OMR CRATOR** on a Mac); the page reconnects by itself.

### Start CRATOR page {#getting-started-offline-page}
<!-- keywords: start CRATOR on this computer, download, offline, agent not running, install, Windows download, macOS download -->

If you open the CRATOR page while the agent is not running at all, you see **Start CRATOR on this computer** instead: "The local CRATOR agent is not running. Download it, run it, and keep this page open. It reconnects automatically."

| Card | Text | Button |
|---|---|---|
| **Windows** | Extract the ZIP, then run CRATOR.exe. | **Download for Windows** |
| **macOS** | Apple silicon (M1 or newer), macOS 14 or later. Open the ZIP, move OMR CRATOR to Applications and open it. The first time, allow it in System Settings → Privacy & Security → Open Anyway. | **Download for macOS** |

The card for your system is highlighted. If CRATOR is already installed, you do not need to download it again: just start it and keep the page open.

### Updates {#getting-started-updates}
<!-- keywords: update, upgrade, new version, check for updates, version number, install update, rollback, download latest -->

Under **Version** in the sidebar footer is the update button:

- **Check for updates**: asks GitHub whether a newer release exists. If there is none you see "CRATOR is up to date".
- **Update to v1.2.3** (Windows, highlighted): a newer version is available. Click it to install.
- **Download v1.2.3** (Mac): downloads the newer version.

CRATOR also checks once by itself when the window opens.

**On Windows**, after you confirm ("Install CRATOR 1.2.3? CRATOR will verify the release, restart, and roll back automatically if its health check fails.") a window shows each stage: **Downloading update** with the percentage and size, **Verifying the downloaded update**, **Download verified. Preparing installation**, then **Installing update and restarting CRATOR**. Keep the window open. CRATOR closes, installs, restarts and the page reloads by itself (**Update complete**). If the new version does not start correctly, CRATOR puts the previous version back (**Update rolled back safely**). If the update cannot be installed you see **Update could not be installed** and CRATOR is not changed. If you start CRATOR while an update is still installing, it waits and opens when the update is finished; after a minute it says "CRATOR is installing an update. This can take a few minutes, and CRATOR opens when it is finished." Click **OK** to keep waiting or **Cancel** to stop waiting.

**On a Mac**, CRATOR downloads and checks the new ZIP, saves it in your Downloads folder and opens it. Quit CRATOR, open the ZIP, and replace OMR CRATOR in Applications.

Your templates, settings, scans, results and AI key are kept by every update.

> [!NOTE]
> Updates cannot start while sheets are being processed, handwriting is being read, JPGs are being compressed, a batch is being graded or sheets are being prepared for printing. Wait for the work to finish, then click the button again. When CRATOR runs from source code (developers) you see "Updates install from the packaged app".

### Exit CRATOR {#getting-started-exit}
<!-- keywords: exit, quit, close, shut down, stop agent, power button, CRATOR is closed, use this tab again -->

**Exit CRATOR** (the power icon in the sidebar footer) stops the local agent. CRATOR asks first: "This stops the local CRATOR agent and any processing that is running." Click **Exit CRATOR** to confirm or **Cancel**. Any run, compression or grading that is still going stops. The tab then says **CRATOR is closed**: "You can close this tab. When you start CRATOR again, it opens in a new tab." This tab does not come back by itself, so you do not end up with two CRATOR tabs. To keep working in it after starting CRATOR again, click **Use this tab again**.

Closing only the browser tab does not stop the agent; a run keeps going and you can reopen the page.

### Tooltips, messages and Undo {#getting-started-feedback}
<!-- keywords: tooltip, hint, toast, message, notification, undo, popup -->

- **Tooltips.** Rest the pointer on a button for a moment to see what it does, its keyboard shortcut (shown as a key) and when to use it. Moving to a control with [[Tab]] shows its tooltip too.
- **Messages.** Short messages appear in a corner of the window: green for done, red for problems, blue for information. They close by themselves (error messages stay a little longer); the **Dismiss** cross closes one at once.
- **Undo.** Some messages have an **Undo** button (for example after **Use defaults**). It stays for about 7 seconds.

### Use defaults {#getting-started-use-defaults}
<!-- keywords: use defaults, reset, restore defaults, factory settings -->

Most panels and forms have a **Use defaults** link at the top right. It puts the values of that panel back to their defaults and shows "Defaults restored" with **Undo**. When the panel already uses the defaults, the link is greyed out and its tooltip says "Already using the defaults". It never touches other panels.

### When a screen runs into a problem {#getting-started-screen-error}
<!-- keywords: crash, error, screen ran into a problem, blank screen, reload -->

If one screen fails, CRATOR shows **This screen ran into a problem** with the error text: "Your files and saved work are safe. Reload to continue, or pick another screen in the sidebar." Click **Reload**, or choose another screen. The sidebar keeps working.

### The guide {#getting-started-guide}
<!-- keywords: help, guide, manual, documentation, F1, question mark, search -->

Open **Guide** in the sidebar, or press [[F1]]: on any screen it opens the guide at the chapter for that screen. Type in the search box (or press [[/]] or [[Ctrl+K]] to jump to it) to find a section by any word. Small **?** buttons next to the screen titles (and some panels) open the matching section directly. In the template drawer, the designer, the print screen and a batch open on Evaluate, [[F1]] (and the **?** buttons on those screens) open the guide in a new browser tab, so your unsaved work stays open. **Print** in the guide makes a paper or PDF copy. See [Using the guide](guide:using-the-guide).

## Where your files go {#getting-started-files}
<!-- keywords: files, folders, location, saved where, output, results folder, where are my results -->

CRATOR never changes your scans folder. Everything it writes goes to the places below.

### The output folder {#getting-started-results-folder}
<!-- keywords: results folder, output folder, CRATOR Results, Downloads, CSV, Excel, xlsx, mdb, accdb, Access, file names, zone_images, Batches, Compressed Files, bundle -->

Every batch goes to one output folder: by default **Downloads > CRATOR Results**; you can choose any other folder in **Output folder** on the Process screen, as long as it is not the scans folder or inside it. A batch is named after its bundles (`M12`, `E2-E4_M3`: see [Batch names](guide:process-batch-name)), and its files go to folders of the output folder, one per file type, so the **CSV** folder lists every batch done:

| File | What it holds |
|---|---|
| `CSV\M12.csv` | Always written. One row per sheet: `File`, then the template's columns (in the order of the drawer's **Layers** list: top to bottom, or as arranged there by dragging; or the order saved on the Results screen), then `Error`, `Status`, `Review Notes`, `Folder`, `File Path`. With Second mark **Decide**, each question holds one answer, from the reading the Results screen's **Intelligence** switch shows (on for a new batch: the marking rules' answers), and `Status` and `Review Notes` are of that reading too (see [Intelligence](guide:results-intelligence)). Every value is text, so leading zeros in roll numbers are kept. `Error` is 1 for a sheet that goes to a person (the image could not be opened, the corner markers were not found, or the alignment is unsure) and 0 for every other sheet; an Error row leaves its bubble answers blank, while codes and handwriting stay so you can find the sheet. For a template with handwriting or ICR boxes, the last column is `Handwriting To Check`: the box values of the sheet that are still flagged after reading (and after AI, when it was used), for example `Email_ID, Mobile_Number`, blank when there are none; no other column moves. With printed details checked for corrections, `Correction` follows it: `1` for a sheet a student wrote on in the printed details, `0` for one checked and not written on, blank for one not checked (see [Printed details](guide:drawer-printed-details)). |
| `Excel\M12.xlsx` | Written when **Excel (.xlsx)** is ticked (the default). The **Results** sheet has the same columns (`Error` as the number 1 or 0), with cells coloured yellow (needs review), red (error) or blue (edited by a reviewer), and filters on the header row. The **Run info** sheet lists the template, folders, start time, counts and speed. |
| `Access\M12.mdb` | Only when **Access (.mdb)** is ticked: an Access 2002-2003 database. If Access cannot be created, a text file ending in `_ACCESS_EXPORT_WARNING.txt` in the **Access** folder says why; CSV and Excel are still written. |
| `Compressed Files\MBDL012\` | JPG copies of the scans, one folder per bundle, when **Compress scans to JPG** is ticked (or in the folder chosen in **Save JPG copies in**). |
| `Batches\M12\` | The batch's own folder (its *results folder*): its record, `.crator` (see below), and the pictures cut by image crop zones (`zone_images\<zone name>\`, for example a photo or signature), when the template has them. |
| `CSV\M12 - 12 selected - 2026-10-04 10.15.30.csv` (and in `Excel`) | Exports of selected sheets made on the Results screen. |
| `Excel\M12 - Intelligent - 2026-11-04 15.30.12.xlsx` (and in `CSV`) | Made by **Save readings** on the Results screen (batches read with **Decide**): the whole batch with the intelligent answers or the standard reading, in a file of its own. |

Grading writes its Excel, CSV and PDF files to the batch's own folder in **Batches**, unless you choose another folder on Evaluate.

Batches processed before 11 November 2026 (CRATOR 2.3.2 and earlier) have a results folder of their own with every file in it, named after the folder (`Class 10 Maths\Class 10 Maths.csv`); CRATOR keeps reading and writing them there.

### The .crator folder {#getting-started-crator-folder}
<!-- keywords: .crator, hidden folder, run record, backup, .crator.prev, corrections, audit, delete -->

Inside each batch's own folder (`Batches\<batch>`) CRATOR keeps a folder named `.crator`. It holds everything needed to review and grade the batch later: what was read on every sheet, a copy of the template used, the handwriting values, your corrections and verified marks (with a log of every change), and the grading settings and results.

- Keep the **Batches** folder in the output folder, beside **CSV**, **Excel** and **Access**: the Results screen writes the batch's files there again from it. Without it the batch can no longer be opened on Results or graded on Evaluate; only the plain files remain.
- When you process the same bundles again and choose **Replace it**, the new results replace the old ones only when the new run finishes. The previous record is kept once as `.crator.prev` (until the next run). A stopped or failed run leaves the old results untouched.
- While a run is going you may see a temporary `.crator.new` folder; it disappears when the run ends.

Do not edit the files inside `.crator` by hand.

### Your templates folder {#getting-started-templates-folder}
<!-- keywords: templates folder, user templates, APPDATA, Application Support, backup templates, where are my templates -->

Templates you create, import, duplicate or calibrate are saved in your user data folder, which updates never change:

- Windows: `%APPDATA%\CRATOR\templates` (for example `C:\Users\<you>\AppData\Roaming\CRATOR\templates`)
- Mac: `~/Library/Application Support/CRATOR/UserData/templates`

[Settings > Templates](guide:settings-templates) shows the exact path and has **Open folder**. Built-in templates live inside the application and cannot be changed (saving a change to a built-in creates your own copy).

### Other places {#getting-started-other-files}
<!-- keywords: recent runs, results list, preferences, compressed JPG folder, ai key file, user data -->

| What | Where |
|---|---|
| The results list (the batches shown on Results) | `recent_runs.json` in the same user data folder as your templates. Removing a batch from the list never deletes its folder. |
| Template drafts, designer images, print data lists | Sub-folders of the user data folder (old drafts are cleaned up). |
| Your choices on Process and Settings (template, folders, file types, handwriting, processing performance, theme) | Stored by the browser on this computer. Another browser starts with the defaults. |
| JPG copies of the scans (Process, **Compress scans to JPG**) | The output folder's **Compressed Files** folder, or the folder chosen in **Save JPG copies in**, one folder per bundle. |
| The AI key (only if you set up AI) | Windows: Windows Credential Manager when pasted in Settings (or a key file, `gemini_config.json` in the `CRATOR_Files` folder next to `CRATOR.exe`). Mac: your login Keychain. See [Set up AI (optional)](guide:settings-gemini). |

## Tips for good scans {#getting-started-scan-tips}
<!-- keywords: scanning, scanner settings, dpi, resolution, image quality, mobile photo, crooked, skewed, markers, best practice -->

Good scans give clean results and few flagged sheets.

- **Resolution.** 150 to 300 dpi works best; 200 dpi is a good default. Much higher resolutions mostly make the files larger and processing slower.
- **Colour.** Greyscale or colour both work. Black-and-white (1-bit) scans can lose light pencil marks.
- **All four corner markers.** Every sheet must show its four corner markers completely: not cut off, folded, stapled, stamped or written over. CRATOR aligns each sheet on them. A sheet whose markers are not found is still shown, unaligned, and flagged.
- **Straight and flat.** Feed sheets straight; small tilts are corrected, but folded or curled sheets can shift bubbles.
- **Same settings for the whole batch.** Use one scanner and one setting per batch. A different scanner or printer can shift the sheet by a few pixels; that is what [calibration](guide:process-calibrate) fixes.
- **Barcodes, QR codes and handwriting** need sharp scans; avoid strong JPEG compression for them. Keep the original scans even if you make JPG copies (see [What to do](guide:process-what-to-do)).
- **File types.** JPG, PNG, TIFF, BMP and WEBP. Files named `omr_marker.jpg` are skipped.
- **Folders.** One folder per bundle, named after it (`MBDL001`), all in one scans folder for the batch; the batch is named after them (see [Batch names](guide:process-batch-name)). A bundle folder may have sub-folders of its own. The [file name check](guide:tools-match) helps when sub-folder and file names must match.
- **Pens and pencils.** Ask students to fill bubbles fully and dark, and to erase changes completely. Half-erased marks are the most common reason for "unclear mark" and "multiple marks" flags.
- **Printing your own sheets.** Print at 100 % scale (no "fit to page"), so the markers and bubbles keep their size.

## Questions {#getting-started-faq}
<!-- keywords: FAQ, questions, internet, offline, privacy, cost, Mac, Windows, how many sheets -->

**Does CRATOR need the internet?**
No, except for reading handwriting with AI (optional) and checking for updates. Bubbles, barcodes, QR codes, ICR boxes and handwriting read offline (the default) are all read on your computer.

**How fast is it?**
It depends on the computer and the template. As an example, on a 20-core desktop processor CRATOR read a 50-question sheet at about 3,600 sheets per minute with 8 workers and about 4,700 with 20. Reading handwriting at the same time is slower. The Process screen shows the real speed live.

**Does it cost anything?**
CRATOR itself does not, and handwriting read offline (the default) is free. Reading handwriting with AI uses your own API key, and the key's account may be charged for the requests (one per sheet). See [What is sent, and what it costs](guide:settings-gemini-cost).

**Can several people use it?**
CRATOR runs on one computer at a time. A results folder can be copied to another computer with CRATOR and opened there from the Results screen; keep the `.crator` folder with it. The scan images are shown only if they can still be found at their original location.

**I closed the browser by mistake. Is my run lost?**
No. The run keeps going in the agent. Open the CRATOR page again: the Process screen picks up the run while it is still going, and a run that finished meanwhile is listed under **Recent results**.
