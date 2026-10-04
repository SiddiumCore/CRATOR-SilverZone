---
id: tools
title: Tools
icon: Toolbox
summary: The helpers for preparing scans - JPG compression (shrink TIFF/JPEG scans into small JPG copies) and the file name check for batch folders.
keywords: [tools, compress, compression, jpg, jpeg, tiff, tif, shrink, reduce size, file name check, file match, folder check, prefix]
---

## What Tools are for {#tools-overview}
<!-- keywords: tools screen, helpers, utilities, prepare scans -->

**Tools** (under **More** in the sidebar) holds two helpers for preparing scans: "shrink large TIFF/JPEG scans into compact JPGs, and check that folder and file names line up before processing." The small **?** next to the title **Tools** opens this chapter of the guide.

Neither tool changes your original scans: compression writes copies into another folder, and the file name check only reads.

### Switch between the tools {#tools-switch}
<!-- keywords: switch tool, JPG compression tab, file name check tab -->

The two buttons at the top right choose the tool:

| Button | Tool |
|---|---|
| **JPG compression** | Makes small JPG copies of TIFF and JPEG scans. Selected when you open Tools. |
| **File name check** | Checks that the files in each sub-folder start with the sub-folder's name, and counts JPG and TIF files. |

A compression keeps running when you switch to the other tool or another screen. Come back to **JPG compression** to see its progress again.

## JPG compression {#tools-compress}
<!-- keywords: compress scans, convert TIFF to JPG, smaller files, shrink images, archive, upload size -->

**Compress scans to JPG**: "Keeps the folder structure; output names never collide".

![JPG compression: the Scans folder and Save JPGs to on the left, the Progress panel with Done and Total on the right](shot:tools-compress)

Use it when scans are too large to store, copy or send (for example multi-megabyte TIFF files from a production scanner) and small copies are enough.

### Scans folder {#tools-compress-input}
<!-- keywords: scans folder, input, source folder, TIFF folder -->

**Scans folder**: click **Browse** and choose the folder of TIFF or JPEG scans ("Choose a folder of TIFF/JPEG scans"). Every `.tif`, `.tiff`, `.jpg` and `.jpeg` file in it and in all its sub-folders is compressed. Other files (PNG, PDF, documents) are ignored, and so are files named `omr_marker.jpg`. There is no default: you must choose a folder before **Start compression** becomes available.

### Save JPGs to {#tools-compress-output}
<!-- keywords: output folder, save JPGs to, CRATOR-Compressed-JPG, Downloads, destination -->

**Save JPGs to**: where the copies go. Default: **Downloads > CRATOR-Compressed-JPG** (shown in grey while no folder is chosen). Click **Browse** to choose another folder; the cross (**Clear**) goes back to the default.

- The folder cannot be the scans folder or inside it ("JPG output folder cannot be the input folder or inside the input folder.").
- It is created if it does not exist.
- The sub-folders of the scans folder are recreated inside it, so the copies keep the same structure.

### What compression does to each image {#tools-compress-what}
<!-- keywords: quality, size, resolution, 1440, 810, dpi, what happens, settings -->

There are no settings to choose; every image is treated the same way:

| Step | Detail |
|---|---|
| Size | Shrunk so it fits inside 1440 × 810 pixels, keeping its shape (never enlarged). A portrait A4 scan becomes about 570 × 810 pixels. |
| Colour | Saved as an RGB colour JPG. |
| Quality | JPEG quality 50, with standard colour subsampling and optimisation. |
| Resolution tag | The original dpi value is kept in the file (200 dpi when the original has none). |
| Name | The same name with `.jpg`, in the same sub-folder. When two files would get the same name (for example `S001.tif` and `S001.jpg` in one folder), one of them becomes `S001_2.jpg`. |

Up to four images are compressed at the same time. Each file is written completely or not at all: a stopped or failed image never leaves a half-written JPG. A file with the same name already in the output folder (from an earlier compression) is replaced.

> [!WARNING]
> The copies are much smaller than the scans. Keep the original scans. Barcodes, QR codes, ICR boxes and handwriting need full-size images, so process the originals whenever the template reads any of those. If you want to process compressed copies, test them on a few sheets first ([Test on sample sheets](guide:process-test)).

### Start, stop and progress {#tools-compress-progress}
<!-- keywords: start compression, stop, progress, done, total, open folder, compression finished -->

- **Start compression** begins. While it runs, the folders and **Use defaults** are locked ("Settings are locked while compression runs") and the button becomes **Stop**.
- **Stop** stops the compression. The copies finished so far stay; images that were being compressed at that moment are discarded (never half-written) and are not counted. The panel then says, for example, "Compression stopped. 120 of 400 images were compressed; the originals are untouched."
- The **Progress** panel ("Progress appears here once compression starts.") shows a bar, **Done** (images handled so far, including any that failed) and **Total** (the number of images found).
- When it finishes: "Compression finished." with **Open**, which opens the output folder.
- If the folder had no TIFF or JPEG files: "No TIFF or JPEG images were found in that folder, so nothing was compressed."
- If an image could not be compressed (for example a damaged file), the last error is shown in red and the panel does not say "Compression finished.". The other images are still compressed.

You can leave the screen, or reload the page, while compression runs: when you come back to **JPG compression**, CRATOR shows the running compression with its folders again.

### Use defaults {#tools-compress-defaults}
<!-- keywords: use defaults, reset compression, default output -->

**Use defaults** at the top right of the panel sets **Save JPGs to** back to the default folder (Downloads > CRATOR-Compressed-JPG), with **Undo**. The scans folder has no default and is not changed.

> [!EXAMPLE]
> A district office receives 3,000 TIFF scans of about 5 MB each in `E:\District Scans\2026`, in one sub-folder per school. Choose that folder as **Scans folder**, leave **Save JPGs to** empty and click **Start compression**. The copies appear in `Downloads\CRATOR-Compressed-JPG` with the same school sub-folders, a small fraction of the size, ready to archive or e-mail. The TIFF originals stay where they were for processing.

## File name check {#tools-match}
<!-- keywords: file name check, file match, folder names, prefix, naming, mismatch, nested folders, TIF count, JPG count -->

**File name check**: "Each sub-folder's file names should start with the first 7 characters of the folder name".

![File name check: the folder chosen on the left, the report with Folders, Files, JPG/JPEG and TIF/TIFF counts and the lists of problems on the right](shot:tools-match-report)

Use it before processing a batch that is organised in one sub-folder per school, centre or class, where every scan's file name should begin with that sub-folder's code. It catches scans that were put in the wrong folder, folders inside folders, and TIF files that still need converting.

### How the check works {#tools-match-rules}
<!-- keywords: rules, prefix, first 7 characters, case, how it checks -->

Click **Browse** next to **Folder to check** ("Choose a batch folder"), then **Run check**. CRATOR looks at each sub-folder directly inside the chosen folder:

- The expected start of the file names is the **first 7 characters of the sub-folder's name**. For a sub-folder `SCH0012 Green Valley`, every file in it should start with `SCH0012`.
- The comparison is exact: upper and lower case must match.
- Only files directly inside each sub-folder are checked. Files lying loose in the chosen folder itself are not checked, and files inside deeper folders are not counted.
- Folders inside a sub-folder are reported as nested folders.
- JPG/JPEG and TIF/TIFF files are counted per sub-folder.
- Hidden system files (for example from a Mac) are ignored.

The result is "Everything looks right" when there are sub-folders, no name mismatches, no nested folders and no folders that could not be read. TIF files alone do not make the check fail; they are listed so you know what to convert.

Choosing another folder clears the previous report.

### The report {#tools-match-report}
<!-- keywords: report, needs attention, everything looks right, name mismatches, nested folders, permission, folders with TIF -->

| Part | What it shows |
|---|---|
| Result | **Everything looks right** ("All folder and file names look good.") or **Needs attention** with one line that sums up the problems, for example "2 folders have files whose names do not start with the first 7 characters of the folder name; 1 folder has folders inside it." (and "N folders could not be read" when some could not be opened). With no sub-folders: "No subfolders were found in the selected folder." |
| **Folders** | Number of sub-folders checked. |
| **Files** | Number of files directly inside them. |
| **JPG/JPEG** | Number of JPG and JPEG files. |
| **TIF/TIFF** | Number of TIF and TIFF files. |
| **Name mismatches** | Each sub-folder with files that do not start with its first 7 characters: "3 files do not start with “SCH0012”" ("1 file does not start with …" for one). Or "No file name mismatches." |
| **Nested folders** | Each sub-folder that contains folders, with their names. Or "No unexpected nested folders." |
| **Folders CRATOR could not read** | Only when a sub-folder could not be opened: "Permission needed" and its path. |
| **Folders with TIF files** | Each sub-folder with TIF files: "12 TIF, 40 JPG". At most 30 are listed. Or "No TIF/TIFF files." |

In each list, a row shows the sub-folder's name with the reason on the line under it.

### Example {#tools-match-example}
<!-- keywords: example, school code, batch folder, naming convention -->

> [!EXAMPLE]
> `D:\Scans\Olympiad 2026` holds one sub-folder per school: `SCH0012 Green Valley`, `SCH0013 Hill Top`, ... Each scan is named like `SCH0012_0001.jpg`. **Run check** says **Needs attention**: "1 folder has files whose names do not start with the first 7 characters of the folder name; 1 folder has folders inside it." The lists below it show three things.

- **Name mismatches**: `SCH0013 Hill Top` - "2 files do not start with “SCH0013”". Two Green Valley scans were dropped into the Hill Top folder; move them back.
- **Nested folders**: `SCH0012 Green Valley` - `rescans`. Move the re-scanned sheets up into the school folder (or process them separately).
- **Folders with TIF files**: `SCH0013 Hill Top` - "5 TIF, 118 JPG". Fine for processing (CRATOR reads TIFF), or compress them first if all files must be JPG.

## Troubleshooting {#tools-troubleshooting}
<!-- keywords: problem, error, not working, nothing compressed, permission -->

| Problem | What to do |
|---|---|
| "JPG output folder cannot be the input folder or inside the input folder." | Choose a **Save JPGs to** folder outside the scans folder, or clear it to use the default. |
| "Input folder does not exist: ..." | The scans folder was moved or its drive is not connected. Choose it again. |
| "JPG compression is already running." | Wait for the running compression or click **Stop**. |
| "No TIFF or JPEG images were found in that folder, so nothing was compressed." | The folder holds other file types (PNG, PDF, ...). Only TIFF and JPEG files are compressed. |
| A red error after compression | One image could not be read (often a damaged or unfinished file). Open it in an image viewer; re-scan it if needed. |
| "Folder picker failed" | The system folder window could not open. Try again; restart CRATOR if it keeps failing. |
| The file name check says "No subfolders were found in the selected folder." | You chose a folder that holds the scans directly. Choose its parent folder, the one that holds the sub-folders. |
| Every file is reported as a mismatch | The sub-folder names do not begin with the code used in the file names (only the first 7 characters count), or the case differs (`sch0012` is not `SCH0012`). |
| "Folders CRATOR could not read" | Windows refused access to those folders. Check their permissions or copy them to a local drive. |
