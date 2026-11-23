---
id: tools
title: Tools
icon: Toolbox
summary: The file name check for batch folders. JPG copies of the scans are made on the Process screen.
keywords: [tools, file name check, file match, folder check, prefix, compress, compression, jpg]
---

## What Tools are for {#tools-overview}
<!-- keywords: tools screen, helpers, utilities, prepare scans -->

**Tools** (under **More** in the sidebar) holds the **File name check**: "Check that folder and file names line up before processing." It only reads: your scans are not changed. The small **?** next to the title **Tools** opens this chapter of the guide.

## JPG compression is on the Process screen {#tools-compress}
<!-- keywords: compress scans, convert TIFF to JPG, smaller files, shrink images, archive, upload size, jpg compression moved, where is compression -->

JPG copies of the scans are made on the **Process** screen: tick **Compress scans to JPG** under the scans folder, with **Read the sheets** to make them while the sheets are read, or alone to make only the copies. They go to the output folder's **Compressed Files** folder, or to the folder chosen in **Save JPG copies in**, one folder per bundle. See [What to do: read the sheets, compress scans to JPG](guide:process-what-to-do) and [JPG copies](guide:process-copies).

(With an older CRATOR agent, Tools still shows **JPG compression** with its own folders.)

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
- **Folders with TIF files**: `SCH0013 Hill Top` - "5 TIF, 118 JPG". Fine for processing (CRATOR reads TIFF); tick **Compress scans to JPG** on Process when JPG copies are needed.

## Troubleshooting {#tools-troubleshooting}
<!-- keywords: problem, error, not working, permission -->

| Problem | What to do |
|---|---|
| "Folder picker failed" | The system folder window could not open. Try again; restart CRATOR if it keeps failing. |
| The file name check says "No subfolders were found in the selected folder." | You chose a folder that holds the scans directly. Choose its parent folder, the one that holds the sub-folders. |
| Every file is reported as a mismatch | The sub-folder names do not begin with the code used in the file names (only the first 7 characters count), or the case differs (`sch0012` is not `SCH0012`). |
| "Folders CRATOR could not read" | Windows refused access to those folders. Check their permissions or copy them to a local drive. |
