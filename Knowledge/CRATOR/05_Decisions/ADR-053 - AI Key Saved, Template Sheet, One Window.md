---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-10
tags: [crator, decision/adr, settings, drawer, templates, launcher, folder-picker]
---

# ADR-053: The AI key pasted in Settings is saved; a template's sheet can be changed; one folder window and no extra tabs

- Status: built and tested in source on 10 November 2026. To be ported to the main CRATOR (`Update_this.md` items
  33-35); its code is the same in each place.
- Builds on ADR-026 (the release build: launcher, updater), item 4 of 1 November 2026 (the key pasted in Settings,
  `Update_this.md`) and the drawer of ADR-016.

## Context

The owner, 10 November 2026, after using 2.3.2 on the office PC:

1. "i got an error when pasted api key which was something like of objects of type bytes cannot be converted into
   unicode or something, therefore it didnt work".
2. "There should be an option to chnage the reference sheet for a template, like i imported a template but now i
   want another sheet that template should display over".
3. "No multiple open browser popus, they keep opening after cutting, why is pop up happening in background, its
   confusing. fix this".

Each "should be included in the md" (`Update_this.md`).

**Findings.**

1. Saving the key passed it to pywin32's `CredWrite` as bytes; pywin32 (306-312) refuses bytes with exactly that
   message and stores text as UTF-16. So a key pasted in Settings was never saved on Windows (the owner's own PC
   uses the key file). Once saved as text it would also have been read wrong: the reader tried UTF-8 first, which
   accepts UTF-16 bytes, giving a key with a NUL after every letter.
2. A template's picture (`reference.jpg`, and `reference_full.jpg` with `crator.referenceFull.rect`) is not only
   shown: processing compares a sheet whose corner marks are far from square with it (`frame_check`: accept, flag
   or refuse), and a repaired marker frame must line up with it. A template without a picture flags such sheets and
   gets no repairs.
3. The 2.3.2 package was started on a private port with the browser replaced by a logger: one tab per start and one
   per start while running; none from grading or the reader's worker processes. The folder window (Browse) was the
   popup that kept coming back: the agent showed it from a background PowerShell with no owner window, so Windows
   could put it behind the browser; the endpoints called it on the event loop, so the agent answered nothing while
   it was open (the page could show "reconnecting"), and a second Browse click waited and opened a second window as
   soon as the first was closed. Tabs: the new version after an update, a rollback and a restart after a failed
   update each opened a tab beside the one that started the update (which reloads itself); a quick second click
   built a second complete agent that only failed on the taken port, after starting its background work (the Google
   batch checks); after **Exit CRATOR** the old tab came back to life when CRATOR was started again, beside the new
   tab.

## Decisions

1. **The key is saved as text and read back.** `CredWrite` gets the text; the reader (`decode_credential_blob`,
   module level) reads UTF-16 first when the bytes hold NULs, and never returns a key with a NUL; after saving, the
   key is read back and a different one is an error ("Windows did not keep the key exactly as it was pasted").
2. **Change sheet in the drawer.** A saved template (not built-in, locked or designed) gets **Change sheet** (**Add
   sheet** when it has no picture, and **Add a sheet…** in the empty drawer). The scan is lined up by the template
   itself, exactly as a batch lines up every sheet (`runner.straighten_checked` with its pre-processors, marker
   image, processing size and page size, `src/drawer/template_sheet.py`), and shown under the fields with **New
   sheet, not saved yet** and **Put back the saved sheet**. **Save** keeps it (`reference.jpg`,
   `reference_full.jpg`, `crator.referenceFull`); leaving without saving keeps the old one. The fields, settings and
   marker image never change.
3. **The new sheet is measured against the current picture** with the frame check's own measure (`print_support_1`):
   "good" from 0.59 (the EBSR fixtures: 0.84 and 0.88, fields within 1-2 px), "low", "poor" below 0.38 (the olympiad
   sheet on the EBSR template: 0.27 and 0.34, blocks 195 px off), "none" without a picture. Low and poor are a
   warning; Save asks first for a poor one. A sheet the template cannot line up at all is refused.
4. **The picture's rectangle comes from the agent.** On every save of a template the agent takes
   `crator.referenceFull` from the template on disk, or from the new sheet, never from the editor (an undo or an
   older copy could pair the old rectangle with the new picture).
5. **One folder window, in front.** The agent opens one folder window at a time (`agent/folder_window.py`; a second
   request is answered 409 at once) and off the event loop. The window is owned by an invisible always-on-top window
   placed so that it opens about centred over the window the user clicked in. In the page every Browse button waits
   while one is open; another way to a folder window says "The folder window is already open" as a note.
6. **A tab only for a start by the user.** The tab opens once this agent answers (`/health` `pid`), not 1.5 s after
   the start; never for `--updated-from`, `--update-rollback`, `--update-restart` (a restart after a failed update now
   passes it); one agent per port and Windows session (a named mutex), so a start while CRATOR starts builds nothing
   and opens no tab; a start while CRATOR runs asks it (`POST /browser/claim`) and opens a tab unless one was opened
   in the last 10 seconds (a double click). A click on CRATOR's icon while it runs still shows it.
7. **After Exit the tab stays closed** ("CRATOR is closed", **Use this tab again**); a dropped connection still
   reconnects as before, keeping unsaved work.

## Consequences

- A key pasted in Settings works on Windows; the key file still works (the newer wins, as before).
- A template imported as `template.json` alone can get its picture back without re-exporting it, and with it the
  frame check and marker repairs of sheets whose corner marks look unusual (said in the Guide).
- No more queued folder windows; the agent keeps answering while one is open.
- Fewer tabs: none from updates, failed starts or quick double clicks; the old tab after Exit no longer revives.

## Validation

`tests/test_ai_key_store.py` (13: the reader, a stand-in with pywin32's behaviour, a key Windows keeps differently,
and one round trip through the real Credential Manager under a throwaway name, removed at once),
`tests/test_template_sheet.py` (7), `tests/test_folder_window.py` (5; the endpoint test fails with the old blocking
call), `tests/test_browser_tabs.py` (19, including the real mutex in another process on a test port),
`tests/test_run_server.py` and `tests/test_versioned_updater.py` (updated). The real folder window on a hidden desktop
(nothing on screen): owned by the invisible window, always on top, centred (2.3.2's: no owner, not on top). The source
agent with the browser replaced by a logger: three quick starts, one tab and one agent; a start by an update, no tab;
a click later, one tab; a click right after, none. Headless browser on a private agent, 22 checks (Browse waits,
one window, a 409 said as a note, Change sheet, Put back, Save, reload, a poor match warned and asked, leaving asks,
Add a sheet on a template without a picture, the page after Exit).
