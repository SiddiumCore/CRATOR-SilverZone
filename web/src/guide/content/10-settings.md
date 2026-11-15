---
id: settings
title: Settings
icon: Gear
summary: Theme, processing defaults (result files, handwriting, processing performance), setting up AI for handwriting (optional), the templates folder, updates, and where preferences are kept.
keywords: [settings, preferences, options, configuration, theme, dark mode, defaults, workers, processing performance, handwriting, as set in the template, offline only, offline, templates folder, update]
---

## What Settings are for {#settings-overview}
<!-- keywords: settings screen, preferences, configure -->

**Settings** (under **More** in the sidebar) holds the choices that apply to the whole app: "Preferences are stored on this computer." The small **?** next to the title **Settings** opens this chapter of the guide.

![The Settings screen: Appearance, Processing defaults, AI handwriting (optional) and Templates](shot:settings-page)

| Panel | What it sets |
|---|---|
| **Appearance** | Light or dark theme. |
| **Processing defaults** | Result files, **Handwriting** (**As set in the template**, **Offline only** or **Off**), **Read handwriting on the graphics card** with the card CRATOR found and **Check now**, and **Processing performance**. |
| **AI handwriting (optional)** | Whether AI is set up for reading handwriting, how to add the key, and (once it is set up) **AI requests at once**. |
| **Templates** | Where your templates are saved, with **Open folder**. |

Changes apply at once; there is no Save button (only a new key on a Mac needs **Save**).

## Appearance {#settings-appearance}
<!-- keywords: theme, light, dark, dark mode, night mode, colours, system theme -->

Choose **Light** or **Dark**. The whole app switches at once. It is the same setting as the sun/moon button in the sidebar footer.

**Use defaults** ("Puts the appearance settings back to their default values.") switches to the theme your system uses right now (Windows or macOS light/dark setting), with **Undo**. When you have never chosen a theme, CRATOR starts with the system's theme.

## Processing defaults {#settings-processing}
<!-- keywords: processing defaults, default formats, default workers, run settings -->

These are the same settings as the Output panel of the [Process screen](guide:process-output): changing one place changes the other. They are used for every new run. On the Results screen, **Save result files** and **Read handwriting** also write the file types ticked here (plus any result file the batch already has).

### Result files {#settings-formats}
<!-- keywords: result files, CSV, Excel, xlsx, Access, accdb, default formats -->

| Option | Default | Notes |
|---|---|---|
| **CSV** | Always on | Cannot be turned off; every run writes a CSV. |
| **Excel (.xlsx)** | On | Coloured workbook with a **Run info** sheet. |
| **Access (.accdb)** | Off | Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

See [Result files](guide:process-formats) for what each file contains.

### Handwriting {#settings-handwriting}
<!-- keywords: handwriting default, as set in the template, offline only, offline, ai, off, read handwriting, per box -->

How handwriting boxes are read when a template has them: **As set in the template** (the default), **Offline only** or **Off**. Each box is read the way it is set in the template; Offline only stops a run from using AI. It is the same choice as **Handwriting** on the Process screen; see [Handwriting: As set in the template, Offline only or Off](guide:process-handwriting) for what each does with the boxes set to Offline and the boxes set to AI.

- The help line says "For templates with handwriting boxes, as on the Process screen. Each box is read the way it is set in the template; Offline only stops a run from using AI." Until AI is set up it adds "Until AI is set up below, the boxes set to AI are read offline, or stay blank when they hold several values."
- All three choices are always listed here, because they apply to every template (the Process screen shows only **As set in the template** and **Off** for a template with no box set to AI, where the first two read the same).
- The choice stays as it is when the AI key is removed or added later: with **As set in the template**, the boxes set to AI are read offline until AI is set up again, and with AI from then on.

### Read handwriting on the graphics card {#settings-handwriting-card}
<!-- keywords: graphics card, GPU, video card, NVIDIA, AMD, DirectML, faster handwriting, offline reader speed, processor, automatic -->

Where handwriting read **offline** is read: **Automatic** (the default) or **Off**.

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
- The Process screen says where the handwriting is being read; see [Handwriting progress and Stop handwriting only](guide:process-progress-handwriting).
- If the graphics card stops working during a run (its driver resets, it runs out of memory, it becomes much slower, or CRATOR measures that the run is slower with it than without it), CRATOR reads the rest on the processor. No sheet is lost: the sheets the card had not finished are read on the processor.
- One reading at a time uses the card: a second reading started at the same time reads on the processor.
- It applies to handwriting read during processing and to **Read handwriting** on the Results screen. Handwriting read with AI does not use it.
- With printed values ticked **read it once**, every value is read on every sheet while the graphics card is in use (that is faster there); they are read once only when the processor reads alone (no card, or after the card is stopped). When CRATOR measures whether the card is faster, it counts the time reading once would save.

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

The speed is that of CRATOR's test sheets at that moment: programs running beside CRATOR change it, and a run's own sheets may differ. A template with printed values read once (below) narrows the gap, because the processor then skips values the card reads (about 13% on the computers measured). A run measures its own speed as it goes and switches the card off when the run is slower with it.

### Printed values read once {#settings-read-once}
<!-- keywords: read once, same print, printed subject, printed class, reuse, faster handwriting, printed details -->

Whether printed details ticked **The same print on many sheets: read it once** in their template are read once per print: **As set in the template** (the default) or **Off**.

| Option | What it does |
|---|---|
| **As set in the template** | A printed value ticked in its template (a subject, a class) is learned from several sheets of each print and its reading given to every other sheet with exactly the same print and nothing written on its printed details. |
| **Off** | Every printed value is read on every sheet, whatever the template says. |

- Reading once is faster where the processor reads the handwriting: about a quarter faster on computers with 4 to 8 processors (9.4 against about 7.6 sheets a second on four, 15.6 against about 12.4 on six) and about 15% on a large computer (28 processors). While a graphics card is in use, CRATOR reads every printed value on every sheet instead, because that is 12 to 24% faster there than reading once. Without a card, or once the card is stopped, printed values are read once. The value given to a sheet is the reading of that print, learned from several sheets, and is used wherever the box shows exactly that print with nothing written on it; so now and then a sheet gets back a space or a letter its own reading would have missed. Anything written on the print is read from that sheet itself. How a print is compared, checked and given is in [A value not read, and printed values read once](guide:drawer-read-once).
- It applies to handwriting read during processing and to **Read handwriting** on the Results screen.

### Processing performance {#settings-workers}
<!-- keywords: workers, threads, CPU, logical processors, speed, cores, balanced, maximum, custom, processing performance -->

How many sheets are read at the same time (workers):

| Option | Workers |
|---|---|
| **Balanced** (default) | The number CRATOR recommends for this computer, shown under it, for example "Uses 18 workers for a template without handwriting; fewer while a template's handwriting is read, which needs some processors." Fast, and the computer stays responsive. |
| **Maximum** | Every worker this computer can run: "Uses 27 workers, the most this computer supports, for a template without handwriting; fewer while a template's handwriting is read, which needs some processors." |
| **Custom** | A number of your own: a box with **−** / **+** appears beside the choice, and the help line gives the maximum, for example "Up to 27 workers on this computer; fewer while a template's handwriting is read, which needs some processors." |

- In the **Custom** box, type a number and press [[Enter]], or use [[↑]] / [[↓]] (by ten with [[Shift]]). It starts from the number that was in use.
- The numbers here are the ones without handwriting reading. When a run reads handwriting offline, the Process screen shows a little less, because the offline reader processes need part of the computer. See [Processing performance](guide:process-workers).

### Use defaults for processing {#settings-processing-defaults}
<!-- keywords: use defaults, reset processing -->

**Use defaults** at the top right of **Processing defaults** ("Puts the result files, handwriting and processing performance back to their default values.") sets CSV and Excel on, Access off, **Handwriting** to **As set in the template**, **Read handwriting on the graphics card** to **Automatic**, **Printed values read once** to **As set in the template** and **Processing performance** to **Balanced**, with **Undo**.

## Set up AI (optional) {#settings-gemini}
<!-- keywords: AI, set up AI, AI key, API key, Google, Gemini, gemini-3.1-flash-lite, handwriting with AI, AI handwriting, optional -->

CRATOR reads handwriting **offline**, on this computer, with no internet and no cost. Setting up AI is optional: it adds a second reader for the handwriting boxes set to **AI** in the template, which uses Google Gemini (model `gemini-3.1-flash-lite`) over the internet with your own Google API key. A box set to Offline is not sent to AI during processing or an ordinary reread. The only exception is the explicit **Read with AI** action for values the offline reader flagged as unsure or crossed out, including unsure mobile numbers, dates and other boxed fields. Results shows the paid-request confirmation first and replaces only those flagged, uncorrected values. A boxed-field answer is used only when it fits the field's length, allowed characters and date or class rules.

What AI adds:

- It is more accurate on messy or unusual handwriting.
- It reads boxes that hold several values in one box (for example a contact band with a parent's name, a mobile number and an e-mail address). The offline reader reads one value per box, so it leaves such boxes blank, unless each value has its own box inside the zone (see [Several values: a box for each value](guide:drawer-value-boxes)).

Bubbles, barcodes, QR codes, ICR boxes and image crops are always read on this computer, with or without AI.

The **AI handwriting (optional)** panel shows where you are:

- **Not set up**: "Without an AI key, handwriting is read offline on this computer: boxes set to AI that hold one value or have a box for each value are read offline, and the other boxes that hold several values stay blank. Add an AI key to read the boxes set to AI with AI: more accurate on messy writing, and it reads boxes that hold several values. Each sheet's boxes set to AI are then sent to Google Gemini." Below it, a box to paste the key (see below).
- **Set up**: a green **AI is set up** badge with "Google Gemini, model gemini-3.1-flash-lite", **AI requests at once**, how the key is kept on this computer, and "Key from: ..." (where the key was found).

![The AI handwriting panel before AI is set up: what AI does, and the box to paste the key into](shot:settings-gemini)

![The AI handwriting panel once AI is set up: the provider and model, AI requests at once, and the box to replace the key](shot:settings-ai-on)

### What happens without a key {#settings-ai-without}
<!-- keywords: no key, without ai, offline only, ai not set up, several values blank -->

Nothing changes for bubbles, codes and ICR boxes. For handwriting:

- The Process screen offers the same choices, and a run never fails for lack of a key: with **As set in the template**, the line under the choice says so, for example "AI is not set up, so the boxes set to AI are read offline. Add an AI key to read them with AI." (the link opens the key pop-up)
- Every handwriting box that holds one value, or several each with its own box, is read offline, boxes set to AI too.
- A box set to AI that holds several values without a box for each is left blank, and the Process screen names it, for example "AI is not set up: the other boxes set to AI are read offline, and “Contact details” (several values, which only AI can read) stays blank." If a template has only such boxes, the Process screen explains that instead of offering a choice, with a link to set up AI.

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

**Remove stored key** (shown when the key was saved from this panel or a key pop-up) asks first: "Remove the stored AI key?" "The boxes set to AI are then read offline on this computer, or left blank when they hold several values without a box for each, until a key is added again." Click **Remove key** to confirm.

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
- It is used while processing reads the boxes set to AI with AI, and when the Results screen reads handwriting with AI.
- **Use defaults** at the top right of the panel ("Puts the AI settings back to their default values.") sets it back to 8, with **Undo**.

### What is sent, and what it costs {#settings-gemini-cost}
<!-- keywords: cost, price, billing, paid, privacy, what is sent, data sent to Google, how much, one request per sheet -->

- **What is sent**: for each sheet, only the images of its handwriting boxes set to AI, cut from the scan. Never the whole page, the answers or the other fields. When a sheet has several such boxes, CRATOR stacks them into one picture, each under a grey "ZONE 1", "ZONE 2" band (very large boxes go in a second picture). Google charges about the same for a picture whatever its size, so this costs about half as much as sending each box on its own, and in CRATOR's tests it was read just as well. They go to Google over the internet, under Google's terms for the Gemini API.
- **When**: only when a box set to AI is read with AI: processing with **Handwriting** set to **As set in the template**, **Test on samples** with that choice (one request per sample sheet; testing the same sheets again reuses the answers), a Google batch (**When the batch is done: Google batch, half price** on the Process screen, or **Send to AI in a Google batch** on the Results screen), or reading on the Results screen (**Read with AI**, **Read the boxes set to AI with AI…**, and Retry or Continue for a batch read that way). Boxes set to Offline, **Offline only** and **Off** never send anything, except the unsure values of a sheet that goes to AI anyway.
- **Cost**: one request per sheet that has boxes set to AI (all of a sheet's boxes set to AI go in one request). Requests are counted against the Google account that owns the key, at Google's prices (check your Google AI Studio or Google Cloud account for the current prices and any free allowance). CRATOR itself charges nothing.
- **How much, roughly**: measured on 1,000 sheets of a real batch in November 2026, a request with one contact box of four values took about 1,500 input tokens (about 70% of them the picture) and 40-65 output tokens: about $0.0005, or 4 to 5 paise, a sheet at Google's list price then. The picture costs the same whether AI is asked for one value or for all of them, so the price depends on how many sheets are sent, not on how many values: a sheet sent with unsure sheets, where AI reads every value of the contact box, came to about 4.6 paise. To estimate a total, multiply the sheets by 4.6 paise, as if every sheet were sent (in those tests 85% to 99% of a batch's sheets had an unsure value): at most about ₹4,600 for 100,000 sheets (one lakh). A Google batch costs half: about 2.3 paise a sheet, so about ₹2,300 for one lakh, every sheet included; the few sheets Google cannot answer are read at the full price.
- **Reading again costs again**: **Read the boxes set to AI with AI…** (in the Results menu) and **Read with AI** read every sheet again, which means a new request for every sheet. **Retry handwriting (n)** reads only the sheets that failed, and **Continue reading handwriting (n left)** only the sheets not read yet.

> [!TIP]
> To keep costs down, process with **Offline only** (or **Off**), review the batch, and read the boxes set to AI with AI only for batches where the offline reading is not good enough.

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

Your choices on Settings and on the Process screen (theme, template, scans and output folders, **Read the sheets** and **Compress scans to JPG**, result files, **Handwriting**, **Processing performance**, **AI requests at once**, collapsed sidebar) are stored by the browser on this computer.

- They survive restarts and updates.
- Another browser, a private window, or clearing the browser's site data starts with the defaults again. Your templates, results and AI key are not affected; they are stored elsewhere (see [Where your files go](guide:getting-started-files)).
- Choices saved by an earlier CRATOR version carry over: a worker number you had set becomes **Custom** with that number (or **Balanced** if it was the recommended one). The old **Read handwriting** switch does not carry over: handwriting starts on **Offline**, the default.

## Troubleshooting {#settings-troubleshooting}
<!-- keywords: problem, key not working, no key, settings lost, ai not offered -->

| Problem | What to do |
|---|---|
| **AI** is not offered on the Process screen | AI is not set up on this computer: see [Set up AI (optional)](guide:settings-gemini). |
| The AI key is not taken, or reading with AI fails | See [When the key does not work](guide:settings-ai-key-problems). |
| Settings went back to the defaults | You are using another browser, a private window, or the browser's site data was cleared. Set them again. |
| **Custom** cannot go higher | The maximum depends on the number of logical processors of this computer. |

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
