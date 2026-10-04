---
id: settings
title: Settings
icon: Gear
summary: Theme, processing defaults (result files, workers, Gemini requests at once), the Gemini API key, the templates folder, updates, and where preferences are kept.
keywords: [settings, preferences, options, configuration, theme, dark mode, defaults, workers, gemini key, api key, templates folder, update]
---

## What Settings are for {#settings-overview}
<!-- keywords: settings screen, preferences, configure -->

**Settings** (under **More** in the sidebar) holds the choices that apply to the whole app: "Preferences are stored on this computer." The small **?** next to the title **Settings** opens this chapter of the guide.

![The Settings screen: Appearance, Processing defaults, Gemini handwriting and Templates](shot:settings-page)

| Panel | What it sets |
|---|---|
| **Appearance** | Light or dark theme. |
| **Processing defaults** | Result files, **Workers**, **Gemini requests at once**. |
| **Gemini handwriting** | Whether a Gemini API key is set, where it comes from, and (on a Mac) adding or removing it. |
| **Templates** | Where your templates are saved, with **Open folder**. |

Changes apply at once; there is no Save button (only a new Gemini key on a Mac needs **Save**).

## Appearance {#settings-appearance}
<!-- keywords: theme, light, dark, dark mode, night mode, colours, system theme -->

Choose **Light** or **Dark**. The whole app switches at once. It is the same setting as the sun/moon button in the sidebar footer.

**Use defaults** ("Puts the appearance settings back to their default values.") switches to the theme your system uses right now (Windows or macOS light/dark setting), with **Undo**. When you have never chosen a theme, CRATOR starts with the system's theme.

## Processing defaults {#settings-processing}
<!-- keywords: processing defaults, default formats, default workers, run settings -->

These are the same settings as the Output panel of the [Process screen](guide:process-output): changing one place changes the other. They are used for every new run. On the Results screen, **Save result files** and **Read handwriting** also write the file types ticked here (plus any result file the batch already has), and **Read handwriting** uses **Gemini requests at once**.

### Result files {#settings-formats}
<!-- keywords: result files, CSV, Excel, xlsx, Access, accdb, default formats -->

| Option | Default | Notes |
|---|---|---|
| **CSV** | Always on | Cannot be turned off; every run writes a CSV. |
| **Excel (.xlsx)** | On | Coloured workbook with a **Run info** sheet. |
| **Access (.accdb)** | Off | Needs Microsoft Access or the Microsoft Access Database Engine on Windows. |

See [Result files](guide:process-formats) for what each file contains.

### Workers {#settings-workers}
<!-- keywords: workers, threads, CPU, logical processors, speed, cores -->

How many sheets are read at the same time. The help line says how many logical processors your computer has and the maximum, for example "16 logical processors; up to 15 workers after headroom for the system."

- Range: 1 to that maximum. Click **−** / **+**, or type a number and press [[Enter]] ([[↑]] / [[↓]] step by one, by ten with [[Shift]]).
- Default: the number CRATOR recommends for this computer (about two thirds of the maximum, at least 8 and at most 20).
- The maximum here is the one without handwriting reading. When a run reads handwriting, the Process screen may lower the number, because handwriting reader processes need part of the computer. See [Workers](guide:process-workers).

### Gemini requests at once {#settings-gemini-concurrency}
<!-- keywords: Gemini requests at once, concurrency, parallel requests, info threads, Gemini speed -->

How many handwriting requests are sent to Gemini at the same time: 1 to 16, default 8. "Network concurrency for handwriting; does not use OMR workers."

- It matters only for templates with handwriting boxes read by Gemini, during a run with **Read handwriting** on, or when reading handwriting from the Results screen.
- Higher values finish Gemini reading sooner on a good connection. If many sheets fail to read with Gemini, or your connection is slow, lower it.
- It does not slow down bubble reading: Gemini requests mostly wait on the network.

### Use defaults for processing {#settings-processing-defaults}
<!-- keywords: use defaults, reset processing -->

**Use defaults** at the top right of **Processing defaults** ("Puts the result files, workers and Gemini requests back to their default values.") sets CSV and Excel on, Access off, **Workers** to the recommended number and **Gemini requests at once** to 8, with **Undo**. (The **Read handwriting** switch lives on the Process screen and has its own **Use defaults** there.)

## Gemini handwriting {#settings-gemini}
<!-- keywords: Gemini, API key, Google, handwriting, key configured, no key, model, gemini-3.1-flash-lite -->

Handwriting boxes can be read offline on this computer, or by Google Gemini. Each handwriting box in a template chooses its engine. Gemini needs an API key. This panel shows:

- the model CRATOR uses (subtitle **Model gemini-3.1-flash-lite**);
- **Key configured** (green) or **No key** (amber);
- **Source**: where the key was found: **Environment variable**, **gemini_config.json**, **macOS Keychain**, **Windows Credential Manager**, or **Not configured**.

At the bottom: "Only the handwriting zones of each sheet are sent to Gemini, never the whole page. Bubble reading, barcodes and boxed-digit ICR always run offline."

![The Gemini handwriting panel: the key status badge, the source, and how the key is set on this computer](shot:settings-gemini)

You need a key only if one of your templates has handwriting boxes set to Gemini and you read handwriting. Offline handwriting boxes, bubbles, barcodes, QR codes and ICR boxes never need it.

### Where the key is stored {#settings-gemini-storage}
<!-- keywords: key storage, where is the key, gemini_config.json, keychain, credential manager, environment variable, GEMINI_API_KEY -->

CRATOR looks for the key in this order and uses the first one it finds:

| Order | Windows | Mac |
|---|---|---|
| 1 | Environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| 2 | `gemini_config.json` in the `CRATOR_Files` folder next to `CRATOR.exe` | Your login Keychain (saved from this panel) |
| 3 | Windows Credential Manager (a key stored by an older CRATOR version) | - |

The key is used only when handwriting is read with Gemini (this panel only checks whether one exists). It is handed to the handwriting process and is never shown in the CRATOR window. CRATOR never displays a stored key.

### Add, replace or remove the key on a Mac {#settings-gemini-mac}
<!-- keywords: mac, macOS, keychain, add key, replace key, remove key, paste key -->

On a Mac the panel has a key box:

1. Paste the key into **Add key** (or **Replace key** when one is already stored). The box hides what you paste. Help: "Stored in your login Keychain. CRATOR never shows a stored key."
2. Click **Save** (available once at least 16 characters are entered). "Gemini key saved securely" confirms it. A key with spaces, or shorter than 16 or longer than 512 characters, is refused: "Enter a valid Gemini API key."

**Remove stored key** (shown when the key comes from the Keychain) asks first: "Remove the stored Gemini key?" "Handwriting reading with Gemini stops working until a key is added again." Click **Remove key** to confirm.

### Set or rotate the key on Windows {#settings-gemini-windows}
<!-- keywords: windows, gemini_config.json, rotate key, change key, new key, config file -->

On Windows the panel has no key box. It says: "On Windows, CRATOR reads the key from this file each time it reads handwriting:", then the full path of the file on this computer (for example `C:\CRATOR\CRATOR_Files\gemini_config.json`), then "To change the key, replace the file; there is no need to restart. (If this computer has a GEMINI_API_KEY setting, that key is used instead.)" The panel never shows the key itself.

The file is `CRATOR_Files\gemini_config.json` next to `CRATOR.exe`. Its content is one line: `{"gemini_api_key": "your-key-here"}` (your key between the second pair of quotes).

To change the key, replace the file (or the key inside it). The next handwriting reading uses the new key; you do not need to restart CRATOR. Open Settings again to see the badge change to **Key configured**. In-app updates keep your existing file.

### What is sent to Gemini, and what it costs {#settings-gemini-cost}
<!-- keywords: cost, price, billing, paid, privacy, what is sent, data sent to Google, how much -->

- **What is sent**: for each sheet, only the image of each handwriting box set to Gemini, cut from the aligned scan. Never the whole page, the answers or the other fields.
- **When**: only when you read handwriting: **Read handwriting** on the Process screen during a run, or **Read handwriting** / **Continue reading handwriting (n left)** / **Retry handwriting (n)** / **Read handwriting again…** on the Results screen. **Test on samples** never sends anything to Gemini.
- **Cost**: Gemini is a paid Google service. Requests are counted against the Google account that owns the API key, at Google's prices (check your Google AI or Google Cloud account for the current prices and any free allowance). CRATOR itself charges nothing.
- **Reading again costs again**: **Read handwriting again…** (in the Results menu) re-reads every sheet, which means new paid requests for every Gemini box. **Retry handwriting (n)** only reads the sheets that failed, and **Continue reading handwriting (n left)** only the sheets not read yet: neither sends a sheet that was already read.

> [!TIP]
> To keep costs down, process with handwriting off, review the batch, and read handwriting only for batches where you need the handwritten values. Or set the boxes to the offline reader when the handwriting is simple (names, digits).

## Templates folder {#settings-templates}
<!-- keywords: templates folder, user templates, open folder, APPDATA, backup templates, copy templates -->

"Your templates are saved in `C:\Users\<you>\AppData\Roaming\CRATOR\templates`, which application updates never change." (the panel shows the real path on this computer). On a Mac the folder is `~/Library/Application Support/CRATOR/UserData/templates`.

**Open folder** opens it in your file manager. Each template is a folder named after its id, holding `template.json` and its images. Use it to back up templates or copy them to another computer (the Templates screen also has import and export). If the folder cannot be opened you see "Could not open folder" with the reason.

Built-in templates are not in this folder; they are part of the application.

## Updates {#settings-updates}
<!-- keywords: update, check for updates, version, upgrade, new version -->

Updates are not on this screen: they are in the sidebar footer, under **Version**. **Check for updates** checks GitHub; **Update to v…** (Windows) installs a newer version and restarts CRATOR; **Download v…** (Mac) downloads it for you to install. CRATOR also checks once when the window opens. Your settings, templates, results and Gemini key file are kept. See [Updates](guide:getting-started-updates).

## Where preferences are kept {#settings-storage}
<!-- keywords: preferences stored, browser storage, lost settings, reset settings, another browser -->

Your choices on Settings and on the Process screen (theme, template, scans and results folders, result files, **Read handwriting**, **Workers**, **Gemini requests at once**, collapsed sidebar) are stored by the browser on this computer.

- They survive restarts and updates.
- Another browser, a private window, or clearing the browser's site data starts with the defaults again. Your templates, results and Gemini key are not affected; they are stored elsewhere (see [Where your files go](guide:getting-started-files)).

## Troubleshooting {#settings-troubleshooting}
<!-- keywords: problem, key not working, no key, settings lost -->

| Problem | What to do |
|---|---|
| **No key** although `gemini_config.json` has a key (Windows) | Check that the file is in `CRATOR_Files` next to `CRATOR.exe` and that it is valid JSON exactly like the example above, then open Settings again. |
| **Source: Environment variable** but you want to use another key | An environment variable `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set on this computer and always wins. Remove it from the system's environment variables, then restart CRATOR (a running program keeps the environment it started with). |
| "Key not saved" (Mac) | The message under it says why. "Enter a valid Gemini API key." means the pasted text is not a key (check for spaces). Otherwise the Keychain refused it: check that your login Keychain is unlocked and try again. |
| Handwriting reading with Gemini fails on many sheets | Check the internet connection and that the key is valid and has quota left in your Google account; lower **Gemini requests at once**; then use **Retry handwriting (n)** on the Results screen. |
| Settings went back to the defaults | You are using another browser, a private window, or the browser's site data was cleared. Set them again. |
| **Workers** cannot go higher | The maximum depends on the number of logical processors of this computer. |
