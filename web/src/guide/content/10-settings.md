---
id: settings
title: Settings
icon: Gear
summary: Theme, processing defaults (result files, handwriting, the graphics card, processing performance), setting up AI for handwriting (optional) and when AI checks it, the templates folder, updates, and where preferences are kept.
keywords: [settings, preferences, options, configuration, theme, dark mode, defaults, workers, processing performance, balanced, maximum, custom, handwriting, with ai check, without ai, don't read, when ai checks the handwriting, after reading, while reading, templates folder, update]
---

## What Settings are for {#settings-overview}
<!-- keywords: settings screen, preferences, configure -->

**Settings** (under **More** in the sidebar) holds the choices that apply to the whole app: "Preferences are stored on this computer." The small **?** next to the title **Settings** opens this chapter of the guide.

![The whole Settings screen on a computer without an AI key: Licence, Legal information, Updates, Appearance, Processing defaults (Result files; Handwriting with With AI check greyed and Without AI chosen; the graphics card; Processing performance), AI handwriting (optional) and Templates](shot:settings-page)

| Panel | What it sets |
|---|---|
| **Licence**, **Legal information**, **Updates** | The edition's licence, the open-source licences, and whether IT staff manage the updates (see [Updates managed by IT staff](guide:settings-it-updates)). |
| **Appearance** | Light or dark theme. |
| **Processing defaults** | Result files, **Handwriting** (**With AI check**, **Without AI** or **Don’t read**), **Read handwriting on the graphics card** with the card CRATOR found and **Check now**, and **Processing performance** (set only here). |
| **AI handwriting (optional)** | Whether AI is set up for reading handwriting, how to add the key, and (once it is set up) **When AI checks the handwriting** and **AI requests at once**. |
| **Templates** | Where your templates are saved, with **Open folder**. |

Changes apply at once; there is no Save button (only a new key on a Mac needs **Save**).

## Appearance {#settings-appearance}
<!-- keywords: theme, light, dark, dark mode, night mode, colours, system theme -->

Choose **Light** or **Dark**. The whole app switches at once. It is the same setting as the sun/moon button in the sidebar footer.

**Use defaults** ("Puts the appearance settings back to their default values.") switches to the theme your system uses right now (Windows or macOS light/dark setting), with **Undo**. When you have never chosen a theme, CRATOR starts with the system's theme.

## Processing defaults {#settings-processing}
<!-- keywords: processing defaults, default formats, default workers, run settings -->

**Result files** and **Handwriting** are the same settings as the Output panel of the [Process screen](guide:process-output): changing one place changes the other. **Read handwriting on the graphics card** and **Processing performance** are set only here. They are used for every new run. On the Results screen, **Save result files** and **Read handwriting** also write the file types ticked here (plus any result file the batch already has).

### Result files {#settings-formats}
<!-- keywords: result files, CSV, Excel, xlsx, Access, mdb, accdb, default formats -->

| Option | Default | Notes |
|---|---|---|
| **CSV** | Always on | Cannot be turned off; every run writes a CSV. |
| **Excel (.xlsx)** | On | Coloured workbook with a **Run info** sheet. |
| **Access (.mdb)** | Off | An Access 2002-2003 database (`.mdb`). Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

See [Result files](guide:process-formats) for what each file contains.

### Handwriting {#settings-handwriting}
<!-- keywords: handwriting default, with ai check, without ai, don't read, ai, google, read handwriting, recommended -->

How handwriting is read when a template has handwriting boxes: **With AI check** (the default), **Without AI** or **Don’t read**, with the same line under each as on the Process screen (the notes about a template's own boxes are shown only there). The line under the field says "The same choice as on the Process screen."; see [Handwriting: With AI check, Without AI or Don’t read](guide:process-handwriting) for what each one does.

- Without an AI key on this computer, **With AI check** is greyed out here too ("Needs an AI key on this computer." with **Add an AI key**), and **Without AI** is shown chosen; a run then reads that way.
- Your choice is kept when the key is removed or added later: once a key is added again, **With AI check** is chosen again by itself.
- Whether Google checks the handwriting after the reading or AI reads it during the reading is set in the AI handwriting panel below (see [When AI checks the handwriting](guide:settings-ai-when)).

### Read handwriting on the graphics card {#settings-handwriting-card}
<!-- keywords: graphics card, GPU, video card, NVIDIA, AMD, DirectML, faster handwriting, offline reader speed, processor, automatic -->

Where the handwriting read on this computer is read: **Automatic** (the default) or **Off**.

| Option | What it does |
|---|---|
| **Automatic** | Offline handwriting is read on this computer's graphics card when it has one CRATOR can use, and on the processor otherwise. |
| **Off** | Offline handwriting is always read on the processor. |

- The readings are the processor's either way; only the speed differs. While the graphics card reads, CRATOR checks it all the time:
  - every answer from the card must be made of numbers that add up (probabilities summing to 1); one that does not is a wrong answer;
  - each kind of batch the card reads (how many lines, how wide) is read on the processor too before any of its values is used, and so is one batch in 20 after that, chosen at random (the card cannot tell which);
  - every value close to a decision (two letters almost equally likely, or a letter close to the "unclear" limit) is read again on the processor, and the processor's reading is the one kept;
  - a card that gives one wrong answer is not used again in that reading, and every sheet it had read without its batch checked is read again on the processor.
- What these checks cannot rule out: a card that is wrong only now and then, on batches that are not checked, while every checked batch is right. On the graphics card measured (an NVIDIA GeForce RTX 4060, more than 1,000 batches checked over a lakh of sheets) the card's numbers differed from the processor's by at most a quarter of what it takes to change a reading. If you want no graphics card in the reading at all, set **Off**.
- **Automatic** uses the graphics card with the most memory of its own, 2 GB or more (for example an NVIDIA GeForce or AMD Radeon card). If the computer has only graphics built into the processor, or a card with less memory, that is tried too, and kept only while the run is faster with it than without it. Virtual displays (a USB monitor, a headset) are not used. Small readings (fewer than 300 sheets, for example a few sheets read again from Results) are read on the processor: starting the card and checking it would take longer than it saves. The Process screen then says so.
- The Process screen says where the handwriting is being read, on the Handwriting row; see [The Handwriting row and Stop handwriting only](guide:process-progress-handwriting).
- If the graphics card stops working during a run (its driver resets, it runs out of memory, it becomes much slower, or CRATOR measures that the run is slower with it than without it), CRATOR reads the rest on the processor. No sheet is lost: the sheets the card had not finished are read on the processor.
- One reading at a time uses the card: a second reading started at the same time reads on the processor.
- It applies to handwriting read during processing and to **Read handwriting** on the Results screen. Handwriting read with AI does not use it.

### This computer's graphics card, and Check now {#settings-graphics-check}
<!-- keywords: check now, graphics card check, which graphics card, graphics driver, update driver, driver version, GPU, video card, NVIDIA, AMD, Intel, graphics built into the processor, card not used, card not found -->

Under **Read handwriting on the graphics card**, **This computer's graphics card** says which graphics card CRATOR found and whether it can read handwriting on it, for example "NVIDIA GeForce RTX 4060: Automatic reads handwriting on it in runs of 300 sheets or more; not checked yet." When there is something to do, the line under it says what.

- **What CRATOR found** (click to open) lists every display adapter Windows reports, with its own memory, its driver's version and date (for NVIDIA also NVIDIA's own number, the one on NVIDIA's site), and whether Automatic uses it or why not: "Automatic uses this one", "less memory of its own than the ...: not used", "the same card again (a display it draws for): used once", "Windows' own display without a graphics card driver: not used", "a virtual or remote display, not a graphics card: not used". After a check it also says what the check found.
- **Check now** tests the card for real, in about a minute: CRATOR starts the graphics card exactly as a run does, reads generated test sheets on it (invented words drawn by CRATOR, never your scans) and the same sheets on the processor, and compares every value; as in a run, each kind of batch the card reads is checked against the processor before it is used. It also counts the test sheets each reads a second, the processor with as many reader processes as a run uses on this computer. While it runs the button says **Checking…** and the step under it. The result and its time stay until the next check. Press **Check now** again after updating the graphics driver.
- Not while CRATOR reads sheets: during a run, or while **Read handwriting** reads a batch from Results, the button is greyed: "CRATOR is reading sheets on this computer: check the graphics card after that reading ends." A run started during a check stops the check, so the card is the run's: "The check was stopped: a reading started."
- **Off** above keeps the card out of the readings; **Check now** still tests it.

| What it says | Meaning, and what to do |
|---|---|
| "NVIDIA GeForce RTX 4060: CRATOR can read handwriting on it, about 1.9 times as fast as the processor on CRATOR's test sheets." | The card works and is faster here. Nothing to do. |
| "...: CRATOR can read handwriting on it, about as fast as the processor on CRATOR's test sheets." | It works but gains little; a run keeps it only while the run is not slower with it. |
| "...: it works, but it read CRATOR's test sheets more slowly than the processor." | A run tries it and switches it off within about three minutes when the run is slower with it. To keep it out of every reading, set **Off**. |
| "...: CRATOR could not use it (...)" | The words in brackets are the reason CRATOR got, the same as on the Process screen (see [Handwriting is read on the processor although the computer has a graphics card](guide:troubleshooting-handwriting-card)). Update the graphics driver from the maker's site (nvidia.com, amd.com or intel.com), restart the computer if it asks you to, then press **Check now** again. Until then handwriting is read on the processor. |
| "...: Automatic tries it in runs of 300 sheets or more; not checked yet." for graphics built into the processor or a card with less than 2 GB of its own memory | Each run tries it and switches it off when the run is slower with it. **Check now** shows whether it is faster here. |
| "No graphics card CRATOR can use was found: handwriting is read on the processor." | If the computer has a graphics card, install or update its driver from the maker's site, then press **Check now**. Through Remote Desktop Windows shows no graphics card: run CRATOR at the computer itself. |
| "This copy of CRATOR reads handwriting on the processor only: its graphics-card part is not installed." | This installation reads on the processor; only the speed differs. Nothing to do. |
| "...: in use by another reading; check again after it ends." | Another reading had the card at that moment. |

The speed is that of CRATOR's test sheets at that moment: programs running beside CRATOR change it, and a run's own sheets may differ. A run measures its own speed as it goes and switches the card off when the run is slower with it.

### Processing performance {#settings-workers}
<!-- keywords: workers, threads, CPU, logical processors, speed, cores, balanced, maximum, custom, processing performance, how many workers, parallel -->

How many sheets CRATOR reads at the same time (workers). It is set only here: the Process screen does not show it, and every run uses it.

| Option | What it does |
|---|---|
| **Balanced** (default) | The number CRATOR recommends for this computer: fast, and the computer stays responsive. The line under it shows the number, for example "Uses 18 workers for a template without handwriting; fewer while a template's handwriting is read, which needs some processors." |
| **Maximum** | Every worker this computer can run: "Uses 27 workers, the most this computer supports, for a template without handwriting; fewer while a template's handwriting is read, which needs some processors." Fastest on a computer that does nothing else; other programs may feel slow during the run. |
| **Custom** | A number of your own: a box with **−** / **+** appears beside the choice, and the line under it gives the maximum, for example "Up to 27 workers on this computer; fewer while a template's handwriting is read, which needs some processors." It starts from the number that was in use. Type a number and press [[Enter]], or use [[↑]] / [[↓]] (by ten with [[Shift]]). |

Point at an option for a short explanation.

- **The maximum** is the number of logical processors minus one for the system, minus what the run needs beside the bubble reading: the handwriting readers when handwriting is read on this computer, a little room when AI reads during the reading, and the JPG copies' workers when copies are made beside the reading (see [What to do](guide:process-what-to-do)).
- **Balanced** is about two thirds of the maximum, at least 8 and at most 20 (never above the maximum).
- When handwriting is read on this computer, more bubble workers would only slow the handwriting down, so **Maximum** then uses as many workers as **Balanced**.
- CRATOR never uses more than the maximum, even if a higher **Custom** number was saved earlier.
- When the bubbles and the JPG copies are done, the handwriting readers take over: every processor but two, at most 16 readers. On a computer with few processors this is most of the handwriting's speed.

Workers at the start of a run (Balanced / Maximum; with handwriting read on this computer the two are the same, plus the handwriting readers; with JPG copies made beside the reading, plus the copies' workers):

| Computer | No handwriting read here | The same, with JPG copies | Handwriting read on this computer: workers + readers | The same, with JPG copies: workers + readers + copies |
|---|---|---|---|---|
| 8 logical processors | 7 / 7 | 3 / 3 | 4 + 3 | 4 + 3 + 2 (at a lower priority) |
| 16 logical processors | 10 / 15 | 8 / 11 | 8 + 6 | 8 + 6 + 4 (at a lower priority) |
| 28 logical processors | 18 / 27 | 15 / 23 | 13 + 7 | 10 + 7 + 4 |
| 32 logical processors | 20 / 31 | 18 / 27 | 15 + 8 | 12 + 8 + 4 |

When to change it: keep **Balanced** for everyday batches; choose **Maximum** on a computer that does nothing else during the run; use **Custom** with a lower number if the computer becomes slow to use during a run (for example while you work in other programs).

### Use defaults for processing {#settings-processing-defaults}
<!-- keywords: use defaults, reset processing -->

**Use defaults** at the top right of **Processing defaults** ("Puts the result files, handwriting and processing performance back to their default values.") sets CSV and Excel on, Access off, **Handwriting** to **With AI check**, **Read handwriting on the graphics card** to **Automatic** and **Processing performance** to **Balanced**, with **Undo**.

## Set up AI (optional) {#settings-gemini}
<!-- keywords: AI, set up AI, AI key, API key, Google, Gemini, gemini-3.1-flash-lite, handwriting with AI, AI handwriting, optional -->

CRATOR reads handwriting on this computer, with no internet and no cost. Setting up AI is optional: with an AI key, **With AI check** on the Process screen has Google AI check the handwriting, using Google Gemini (model `gemini-3.1-flash-lite`) over the internet with your own Google API key. AI reads every value of the boxes set to **AI** in the template. Of a box set to Offline, AI is sent only the values the reader on this computer flagged as unclear: with **With AI check**, and with the explicit **Read with AI** action on the Results screen for values flagged as unsure or crossed out, including unsure mobile numbers, dates and other boxed fields. Results shows the paid-request confirmation first and replaces only those flagged, uncorrected values. A boxed-field answer is used only when it fits the field's length, allowed characters and date or class rules.

What AI adds:

- It is more accurate on messy or unusual handwriting.
- It reads boxes that hold several values in one box (for example a contact band with a parent's name, a mobile number and an e-mail address). The offline reader reads one value per box, so it leaves such boxes blank, unless each value has its own box inside the zone (see [Several values: a box for each value](guide:drawer-value-boxes)).

Bubbles, barcodes, QR codes, ICR boxes and image crops are always read on this computer, with or without AI.

The **AI handwriting (optional)** panel shows where you are:

- **Not set up**: "Without an AI key, handwriting is read on this computer only; a box that holds several values without a box for each stays empty. With a key, Process offers With AI check: Google AI checks every sheet, more accurate on messy writing." Below it, a box to paste the key (see below), and at the bottom "Only handwriting boxes (and, when a template checks corrections with AI, its printed-details window) are sent, never the whole page. Google may charge the key's account for each request."
- **Set up**: a green **AI is set up** badge with "Google Gemini, model gemini-3.1-flash-lite", **When AI checks the handwriting** (see below), **AI requests at once**, how the key is kept on this computer, and where the key was found and what is sent: "Key from: … . Sent to AI: the handwriting boxes (of a box set to Offline only its unclear values) and, when a template checks corrections with AI, the printed-details window of a sheet with a mark on it; never the whole page. Bubbles, barcodes and ICR boxes are always read on this computer."

![The AI handwriting panel before AI is set up: what AI does, and the box to paste the key into](shot:settings-gemini)

![The AI handwriting panel once AI is set up: the AI is set up badge with the provider and model, When AI checks the handwriting with After the reading chosen, AI requests at once, the box to replace the key, and what is sent](shot:settings-ai-on)

### What happens without a key {#settings-ai-without}
<!-- keywords: no key, without ai, offline only, ai not set up, several values blank -->

Nothing changes for bubbles, codes and ICR boxes. For handwriting:

- On the Process screen **With AI check** is greyed out, and its line says "Needs an AI key on this computer." with **Add an AI key** (the link opens the key pop-up). **Without AI** is shown chosen, and a run reads that way: it never fails for lack of a key.
- Every handwriting box that holds one value, or several each with its own box, is read on this computer, boxes set to AI too.
- A box set to AI that holds several values without a box for each stays empty, and a note on the Process screen names it, for example "“Contact details” stays empty: only AI can read it."

### When AI checks the handwriting {#settings-ai-when}
<!-- keywords: when ai checks the handwriting, after the reading, during the reading, half price, full price, google batch, ai at once, while reading, files later -->

**When AI checks the handwriting** decides how **With AI check** on the Process screen uses AI. It is shown once AI is set up. The line under it says "For With AI check on the Process screen." **Without AI** and **Don’t read** never use it.

| Choice | The line under it | What happens |
|---|---|---|
| **After the reading** (tag **Half price**; the default) | "Files a few minutes after the reading." | The handwriting is read on this computer. When the reading is done, the boxes set to AI of every sheet, and the unclear values of the other boxes, go to Google together, at half price. The correction windows of the sheets where the check found a mark go too (with **Check with AI**), and the corrected values of the windows AI said yes to in a second batch. The result files are written when Google's answers are in, usually a few minutes later. |
| **During the reading** (tag **Full price**) | "Files when the reading ends and AI has checked the corrections." | The boxes set to AI are read with AI while the sheets are read: one request per sheet, at the full price. The boxes set to Offline are read on this computer. With **Check with AI**, the correction windows of the sheets where the check found a mark are read at once right after the reading, at the full price: AI's answer becomes each such sheet's `Correction`, as with **After the reading**. Then the corrected values of the windows AI said yes to are read the same way, also at the full price. The result files are written when that is done, a minute or two after the reading. |

Keep **After the reading** unless you need the files soon after the reading ends: it costs half. See [What is sent, and what it costs](guide:settings-gemini-cost). **Use defaults** at the top right of the panel puts back **After the reading** (see [AI requests at once](guide:settings-gemini-concurrency)).

### Get a key {#settings-ai-key}
<!-- keywords: get key, create key, google ai studio, api key, google account -->

You need a Google Gemini API key from your own Google account. You can create one in Google AI Studio (`aistudio.google.com`, **Get API key**). Keep it private, like a password: anyone with the key can make requests charged to your account.

### Add, replace or remove the key {#settings-gemini-windows}
<!-- keywords: windows, add key, paste key, replace key, remove key, show key, eye, credential manager, rotate key, change key, new key -->

The panel has a key box, on Windows and on a Mac:

1. Paste the key into **Add key** (or **Replace key** once AI is set up). The key is hidden as dots; the eye button (**Show the key**, then **Hide the key**) shows what you pasted so you can check it. Help: "A Google Gemini API key. Stored securely in Windows Credential Manager; CRATOR never shows a stored key." (on a Mac: "in your login Keychain").
2. Click **Save**, or press [[Enter]] (available once at least 16 characters are entered). "AI key saved securely" confirms it and the panel shows **AI is set up**. There is no need to restart CRATOR. A key with spaces, or shorter than 16 or longer than 512 characters, is refused: "Enter a valid Gemini API key."

To change the key later, paste the new one into **Replace key** and save; the next handwriting reading uses it. The same key box opens as a pop-up (**Add an AI key**) wherever AI is chosen without a key: a handwriting box's **AI (most accurate)** in the drawer or the designer, the **Add an AI key** links on the Process screen, and the AI actions on the Results screen. Saving there is the same as saving here, and you stay where you were.

On Windows a key can also be kept in a small file, `gemini_config.json` in the `CRATOR_Files` folder next to `CRATOR.exe`, as one line `{"gemini_api_key": "your-key-here"}` (the panel shows the file's full path under the key box; click **Check again** after changing it). When both the file and a saved key exist, the one saved last is used. In-app updates keep the file.

Instead of either you can set an environment variable `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) to the key and restart CRATOR. When one is set it always comes first, and the help under **Replace key** says so.

### On a Mac {#settings-gemini-mac}
<!-- keywords: mac, macOS, keychain, add key, replace key, remove key, paste key -->

On a Mac the key box works the same way and stores the key in your login Keychain. There is no key file.

**Remove stored key** (shown when the key was saved from this panel or a key pop-up) asks first: "Remove the stored AI key?" "Handwriting is then read on this computer only (With AI check needs a key), until a key is added again." Click **Remove key** to confirm.

### Where the key is stored {#settings-gemini-storage}
<!-- keywords: key storage, where is the key, gemini_config.json, keychain, credential manager, environment variable, GEMINI_API_KEY -->

CRATOR looks for the key in this order and uses the first one it finds:

| Order | Windows | Mac |
|---|---|---|
| 1 | Environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| 2 | The key saved from this panel or a key pop-up (Windows Credential Manager) or the key in `gemini_config.json` next to `CRATOR.exe`, whichever was saved last; **Remove stored key** is offered for the saved one | Your login Keychain (saved from this panel or a key pop-up) |

The key is used only when handwriting is read with AI (the panel only checks whether one exists). It is handed to the handwriting process and is never shown in the CRATOR window.

The Results screen can ask for the same key in a pop-up when you click **Read with AI** on its unsure-handwriting strip. Saving there uses this setting, then continues to the separate paid-request confirmation; cancelling or closing either dialog sends no request. See [Read only unsure handwriting with AI](guide:results-handwriting-unsure-ai).

### AI requests at once {#settings-gemini-concurrency}
<!-- keywords: AI requests at once, concurrency, parallel requests, info threads, AI speed -->

Shown once AI is set up: how many sheets' handwriting is sent to AI at the same time, 1 to 268, default 8. Each sheet is one AI request, however many handwriting boxes it has. An answer takes about 2.3 seconds, so the help under the field says what your number means per minute, for example "8 at once is about 209 requests a minute"; 268 at once is about 7,000 a minute. Each reading (a run, or **Read with AI** on the Results screen) sends at most 7,000 requests a minute, however fast the answers come; two readings at the same time can together send twice that. Set it within your AI key's own limit (requests and tokens per minute): above it, Google refuses some requests and CRATOR retries them after a pause.

- Higher values finish AI reading sooner on a good connection. If many sheets fail to read with AI, or your connection is slow, lower it.
- It slows bubble reading only a little: AI requests mostly wait on the network, and during a run the AI reading reuses how bubble reading straightened each sheet, so it only opens each scan and cuts out the boxes. On a fast computer with 1,200 sheets, bubble reading took about 3% longer with 50 at once and about 9% longer with 268, and the whole run still finished far sooner than with 8.
- It is used whenever AI reads at once: while the sheets are read (**During the reading**), for the sheets Google could not answer after the reading, and when the Results screen reads handwriting with AI.
- **Use defaults** at the top right of the panel ("Puts the AI settings back to their default values.") sets it back to 8, and **When AI checks the handwriting** back to **After the reading**, with **Undo**.

### What is sent, and what it costs {#settings-gemini-cost}
<!-- keywords: cost, price, billing, paid, privacy, what is sent, data sent to Google, how much, one request per sheet -->

- **What is sent**: for each sheet, only the images of its handwriting boxes set to AI, cut from the scan. Never the whole page, the answers or the other fields. With a correction window set to **Check with AI**, a Google batch (or the at-once check after a reading **During the reading**) also sends, in a request of its own, the picture of that window (the printed details on it) for each sheet the check found a mark on; AI answers whether a correction was made. For a sheet it says yes to, when the window's print boxes name corrected values, the same picture goes once more and AI answers how those details read after the correction: the printed details it reads there come back into the result files only as corrected values (see [The correction window](guide:drawer-printed-details)). When a sheet has several such boxes, CRATOR stacks them into one picture, each under a grey "ZONE 1", "ZONE 2" band (very large boxes go in a second picture). Google charges about the same for a picture whatever its size, so this costs about half as much as sending each box on its own, and in CRATOR's tests it was read just as well. They go to Google over the internet, under Google's terms for the Gemini API.
- **When**: only when the handwriting is checked or read with AI: processing with **Handwriting** set to **With AI check** (with an AI key on this computer), **Test on samples** with that choice (one request per sample sheet; testing the same sheets again reuses the answers), a Google batch sent from the Results screen (**Send to AI in a Google batch**), or reading on the Results screen (**Read with AI**, **Read the boxes set to AI with AI…**, and Retry or Continue for a batch read that way). **Without AI** and **Don’t read** never send anything. Of a box set to Offline, only its unclear values are sent, and only with a sheet that goes to AI anyway.
- **Cost**: one request per sheet that has boxes set to AI (all of a sheet's boxes set to AI go in one request). Requests are counted against the Google account that owns the key, at Google's prices (check your Google AI Studio or Google Cloud account for the current prices and any free allowance). CRATOR itself charges nothing.
- **How much, roughly**: measured on 1,000 sheets of a real batch in November 2026, a request with one contact box of four values took about 1,500 input tokens (about 70% of them the picture) and 40-65 output tokens: about $0.0005, or 4.6 paise, a sheet at Google's list price then. The picture costs the same whether AI is asked for one value or for all of them, so the price depends on how many sheets are sent, not on how many values. **With AI check** after the reading (the default) costs half: about 2.3 paise a sheet, so about ₹2,300 for 100,000 sheets (one lakh), every sheet included; the few sheets Google cannot answer are read at the full price. **During the reading** costs the full price: about ₹4,600 for one lakh. A correction window checked with AI adds, for each sheet sent (about 15 in 100), about 1,740 input and 28 output tokens: about 2.2 paise at half price (about ₹340 for one lakh sheets at 15 in 100). Its corrected values add, for each sheet AI says yes to (about 4 in 100 sheets), about 1,810 input and 200 output tokens: about 3.6 paise at half price (about ₹150 more for one lakh sheets).
- **Reading again costs again**: **Read the boxes set to AI with AI…** (in the Results menu) and **Read with AI** read every sheet again, which means a new request for every sheet. **Retry handwriting (n)** reads only the sheets that failed, and **Continue reading handwriting (n left)** only the sheets not read yet.

> [!TIP]
> To spend nothing, process with **Without AI** (or **Don’t read**) and review the batch. Read the boxes set to AI with AI on the Results screen only for batches where the reading on this computer is not good enough.

### When the key does not work {#settings-ai-key-problems}
<!-- keywords: key not working, no key, key not saved, environment variable wins, http 429, quota, ai fails -->

| Problem | What to do |
|---|---|
| The panel still says AI is not set up although `gemini_config.json` has a key (Windows) | Check that the file is in `CRATOR_Files` next to `CRATOR.exe` and that it is valid JSON exactly like the example above, then click **Check again**. |
| "Key from: Environment variable" but you want to use another key | An environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set on this computer and always wins. Remove it from the system's environment variables, then restart CRATOR (a running program keeps the environment it started with). |
| "Key not saved" (Mac) | The message under it says why. "Enter a valid Gemini API key." means the pasted text is not a key (check for spaces). Otherwise the Keychain refused it: check that your login Keychain is unlocked and try again. |
| Handwriting reading with AI fails on many sheets ("AI request timed out or the AI service was unavailable", "AI request failed with HTTP 429") | Check the internet connection and that the key is valid and has quota left in your Google account; lower **AI requests at once**; then use **Retry handwriting (n)** on the Results screen. |

## Templates folder {#settings-templates}
<!-- keywords: templates folder, user templates, open folder, APPDATA, backup templates, copy templates -->

"Your templates are saved in `C:\Users\<you>\AppData\Roaming\CRATOR\templates`, which application updates never change." (the panel shows the real path on this computer). On a Mac the folder is `~/Library/Application Support/CRATOR/UserData/templates`.

**Open folder** opens it in your file manager. Each template is a folder named after its id, holding `template.json` and its images. Use it to back up templates or copy them to another computer (the Templates screen also has import and export). If the folder cannot be opened you see "Could not open folder" with the reason.

Built-in templates are not in this folder; they are part of the application.

## Updates {#settings-updates}
<!-- keywords: update, check for updates, version, upgrade, new version -->

Update checks are in the sidebar footer, under **Version**. **Check for updates** checks the signed
release manifest; **Update to a newer version** (Windows) installs it and restarts CRATOR;
**Download a newer version** (Mac) downloads it for you to install. CRATOR checks once when the window
opens, unless [IT management](guide:settings-it-updates) turns checks off. Settings has that management
switch. Your settings, templates, results and AI key are kept. See [Updates](guide:getting-started-updates).

## Where preferences are kept {#settings-storage}
<!-- keywords: preferences stored, browser storage, lost settings, reset settings, another browser -->

Your choices on Settings and on the Process screen (theme, template, scans and output folders, **Read the sheets** and **Compress scans to JPG**, **Save JPG copies in**, result files, **Handwriting**, **Processing performance**, **When AI checks the handwriting**, **AI requests at once**, collapsed sidebar) are stored by the browser on this computer.

- They survive restarts and updates.
- Another browser, a private window, or clearing the browser's site data starts with the defaults again. Your templates, results and AI key are not affected; they are stored elsewhere (see [Where your files go](guide:getting-started-files)).
- Choices saved by an earlier CRATOR version carry over: a worker number you had set becomes **Custom** with that number (or **Balanced** if it was the recommended one).
- The handwriting choices of CRATOR 2.5.0 and earlier are changed once, the first time this version's screen opens on the computer (the earlier settings are kept in step, so an older version opened afterwards does the same run). A run then reads exactly as before, except after **Unsure sheets now**:

| Saved before | Becomes |
|---|---|
| **As set in the template** or **Offline only**, with **Read offline first, then send to AI** and **Google batch, half price** (the default) | **With AI check** |
| **As set in the template** or **Offline only**, with **Read offline first, then send to AI** and **Later, from Results**; **Offline only** without that switch | **Without AI** |
| **As set in the template** without that switch | **With AI check**, and **During the reading** in Settings |
| **Offline only** with that switch, or **As set in the template** with that switch and **Later, from Results**, on a template whose every box needs AI | Such a template can only be read with AI: the first now reads its boxes with AI during the reading, the second reads nothing (**Without AI** is greyed out there, **Don’t read** is shown chosen) |
| **Off** | **Don’t read** |
| **Unsure sheets now** | **With AI check**: every sheet is now checked by Google at half price, and the files come a few minutes after the reading (before: only the unclear sheets, at once, at the full price). The Process screen says so once: "Your handwriting setting changed", with **Got it**. |

## Troubleshooting {#settings-troubleshooting}
<!-- keywords: problem, key not working, no key, settings lost, ai not offered -->

| Problem | What to do |
|---|---|
| **With AI check** is greyed out on the Process screen | This computer has no AI key: see [Set up AI (optional)](guide:settings-gemini). |
| The AI key is not taken, or reading with AI fails | See [When the key does not work](guide:settings-ai-key-problems). |
| Settings went back to the defaults | You are using another browser, a private window, or the browser's site data was cleared. Set them again. |
| **Custom** cannot go higher | The maximum depends on the number of logical processors of this computer, and on the handwriting read on this computer (see [Processing performance](guide:settings-workers)). |

## Licence {#settings-licence}

The **Licence** section shows activation, dates and PC allowance. This in-house
edition needs no licence key and shows only **In-house edition: no licence needed**. For activation, moving a key, offline
files and read-only mode, see [Activate CRATOR](guide:licence).

## Updates managed by IT staff {#settings-it-updates}
<!-- keywords: updates, lab, IT, registry, DisableUpdates, silent installer -->

In **Settings > Updates**, tick **Let IT staff manage updates (turn off update checks)** for a school
lab where IT installs new versions. CRATOR remembers this choice in this user's CRATOR data folder,
across browsers and restarts. Untick it to allow checks again. When it is on, CRATOR makes no update
checks or downloads, including when the app opens, and says **Updates are managed by your IT team.**

IT staff can enforce the choice on Windows using a **DWORD** registry value:

- `HKEY_LOCAL_MACHINE\Software\CRATOR\DisableUpdates` = `1` for the machine.
- `HKEY_CURRENT_USER\Software\CRATOR\DisableUpdates` = `1` for the current Windows user.

Either value being `1` disables updates, including values in the 32-bit registry view. The checkbox
cannot turn a registry policy off. IT can remove the value or change it to `0`; the user's own
setting still applies. Editing the machine policy requires an administrator.

The **phase 6 installer** will support silent lab installation with `/VERYSILENT /ALLUSERS` and a
per-machine install that enables lab mode. This installer is planned; it is not included in phase 5.
Use complete, signed releases and retain a covered older version for licences without an updates renewal.
