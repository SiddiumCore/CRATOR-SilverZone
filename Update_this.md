# Update_this.md: changes to port into the main CRATOR (owner's lists of 1 to 10 November 2026)

These changes were built, tested and committed in the in-house SilverZone edition (private repository
`CRATOR-SilverZone`, branch `launch`). This document says, item by item, what to change in the main CRATOR so that it
behaves the same way, why, how it was verified, and what to watch out for. The main CRATOR's code has diverged from the
SilverZone edition in places (licensing, the in-house Error column, the Decide marking policy), so it names the
functions and behaviour to change and gives the code; match it to the main code rather than copying files over.

**Where the main CRATOR stands** (checked on 9 November 2026 against its `launch` at `bce0eaa`, version 2.3.0): items
1-19 are in it since 2.2.0 (2 November 2026, main commits `f761b85` to `2f7b425`), items 20-25 since 2.3.0 (7-8
November, `5e4d6c3`, `d16bb85`). **Port now: items 26 to 30, and of item 31 the name for each batch and the
readers-disagree flag on mobile numbers, then item 32 (every result column in any order and under any title, in
Results and in the drawer, the Layers in step), and items 33-35 (the AI key pasted in Settings is saved; a template's
sheet can be changed; one folder window and no extra browser tabs), and item 36 (a column renamed in the drawer keeps
its place in the result files; after item 32). Not item 31's Google batch** (owner, 9 November
2026: "too much over complicated" for the main CRATOR). **Then items 37-45, from the owner's list of 14 November 2026
(SilverZone 2.4.0, ADR-056 to ADR-062):** large runs that start at once with the result files written by a process of
their own (37), Results at a lakh of sheets (38), the column order kept safely in the template with ticks, columns left
out and Replace on import (39), offline handwriting faster on the processor (40, now) and on the graphics card (40,
after it has run in SilverZone for some weeks), "Do not read this value" (41), AI's e-mail addresses tidied (42, now)
and a doubtful letter settled by another value (42, later), files replaced while they are read on Windows (43, a
generic bug class), the generic bugs found beside the scan moves (44), and Settings' panel **This computer's graphics
card** with Check now (45, with the card). **Not from that list:** bundle naming and
the shared result folders (ADR-054), the printed-details check (ADR-055), printed values read once (ADR-061: it rests
on the printed-details check), moving scans to Processed_files / Error_files and the sheet count in the result file
names (ADR-057), the owner's template and his column order. **Also item 47** (23 November 2026): a generic bug, the Access database garbled every
non-English letter (one line of `access_export.py`). **And item 48** (23 November 2026, for SilverZone 2.5.1): the
offline handwriting reader gets 3/8 of the processors and Maximum is Balanced beside it (`cpu_budget.py`). **And item 50** (1 December
2026, for SilverZone 2.6.1): a cell that names a column (Review Notes) names it by its title in the files, a generic bug (`export.py`). **And item 52** (23 December 2026, for SilverZone
2.8.0): a sheet printed on another form is not read as if it were right, and Process warns before the run. Read [Porting items 26-31 into the main CRATOR](#porting-items-26-31-into-the-main-crator)
first: it lists what the main already has and where it must differ from the SilverZone code.
**Items 53 and 54 are plans** (26 December 2026), not built anywhere yet: nothing to port until they say so.

Items 1-12 are the owner's first list of the day; items 13-18 his second, after he made a template and ran it
(SilverZone commits `cbc9158` and `2e8db9e`); item 19 his third, after running that (commit `c6f80c3`). Item 20 is
not from a list: the pre-signing check of the SilverZone 2.3.0 build found it (2 November 2026); the code it fixes is
the same in the main CRATOR. Items 21-23 are from his list of 4 November 2026, after he tested 2.3.1 on
MBDL001; items 24-25 from his second round the same evening, after testing those. Items 26-28 are from his list of
8 November 2026 (SilverZone ADR-049). Items 29-30 are from his questions of that evening (ADR-050); item 31 from his
message of 9 November 2026 (ADR-051: Google batch, readers disagree, batch names); item 32 from his questions of
10 November 2026 (ADR-052: result columns in any order and under any title); items 33-35 from his list of the same
evening, after using 2.3.2 on the office PC (ADR-053: the AI key, a template's sheet, popups).

**Do not port** the SilverZone-only Decide rule of the same day ("three or more marks at least half as dark as the
darkest all count", `src/engine/decide.py` `MANY_SHARE`). The main CRATOR has no Decide policy.
Nor the SilverZone-only parts of 4 November 2026 (ADR-044 amendment): result files with one reading chosen by the
Intelligence switch, Intelligence on for new batches, **Save readings**, and Light marks no longer greyed out with
Decide. Nor the Decide parts of the evening (SilverZone ADR-046): the faint-mark flag of Decide's standard
reading (`FAINT_BESIDE`), the doubtful-second-mark flag (`decide.DOUBT_SHARE`), and the Decide rows the policy
cannot judge (never settled; read with their flags). Nor the Decide parts of 7 November 2026 (SilverZone ADR-048, which replaced ADR-047 before
it was released): the smear test for doubtful marks (`decide._lighter`, `_smear`, `_sharp`), a lone cross read as the answer, and no flags on
decided answers. Nor, from 8 November 2026 (ADR-049), the in-house result files' last column `Handwriting To Check`
(the zone values still flagged, for the SilverZone team; `src/generic/export.py` `CHECK_COLUMN`, `to_check`, and
`summary["handwritingColumns"]` in `runstore._base_layer`) or the change to the owner's MBDL template. Nor, from 9 November
2026 (item 31, ADR-051 decision 7), the SilverZone defaults of the Process screen (`web/src/lib/store.tsx`
`DEFAULT_PREFS`: `aiUnsureOnly` and `aiUnsureAuto` on, `aiAfter` "batch"): the main CRATOR keeps AI off by default.
Nor item 31's **Google batch** (owner, 9 November 2026, on offering it in the main CRATOR: "i think this will be too
much over complicated"): `src/generic/ai_batch.py`, `src/generic/gemini_batch.py`, `agent/ai_batches.py`, the
`ai-batch` engine, the `/runs/ai-batch` endpoints and `GET /ai-batches`, the form field `aiAfter`, **When the batch
is done**, the switch's SilverZone wording "Read offline first, then send to AI", the Results list's **AI** column and
**Check now**, the review's batch strip, Process "AI 45%". Item 31 says what to port instead: a name for each batch,
and the readers-disagree flag, which works in the main's unsure-AI pass.

## Contents

| # | Owner's item | What it becomes | SilverZone commit |
|---|---|---|---|
| 1 | Drawer: with a drawing tool, press on an item to move or resize it | Items move/resize with any tool; Alt draws; items may not overlap (image crops and handwriting boxes excepted) | `0ca05c0` |
| 2 | Link or lock between paired values | Link button between Bubble width/height and between W/H in the options bar, on by default | `0ca05c0` |
| 3 | Snap to bubbles resets customised geometry | Snap keeps the bubble (reading-box) size | `0ca05c0` |
| 4 | Paste the API key in a field | Masked key box with an eye button (Windows too); newest of stored key and key file wins | `173c519` |
| 5 | AI handwriting: blank fields, instructions layout, one instruction for all | Blank-box rule in the prompt; field name above expandable custom instructions; template-wide instructions | `173c519` |
| 6 | Process: send unsure sheets to AI (cost saving) + automatic option | Switch (offline first) + checkbox (agent starts the unsure AI pass after the batch) | `173c519` |
| 7 | No API key: lead to the key, preferably a pop-up | One "Add an AI key" pop-up from the drawer, designer, Process and Results | `173c519` |
| 8 | Faster offline handwriting | Reader grows into the bubble workers' CPU once they are done (-11% on the test batch) | `2291886` |
| 9 | Output columns follow the Layers; reorder in Results | Default order = Layers (reading) order; Results "Column order" dialog, batch + template | "Output columns follow the Layers list" |
| 10 | Overwrite warning, suggest a new folder | Ask whenever the folder holds results; offer "Name (2)"; Replace; Cancel | "Output columns follow the Layers list" |
| 11 | Markers not detected on the new dataset | Crop check folds line angles; a corner matched on a filled bubble is repaired (print-confirmed) | `c7209bf` |
| 12 | Auto-detect draws circles bigger than print | **No change** (reading box is 1.44x the ring on purpose; tighter read worse) | - |
| 13 | What is "Add value" on a handwriting box, and why not offline? | **Answer only, no change**: one box, several AI columns; the offline reader reads one line per box | - |
| 14 | Drag the Layers into any order, with an explainer | Layers list arranged by dragging a handle or Alt+Up/Down (`layerOrder`); result columns follow it; "How the result columns are arranged" dialog | `2e8db9e` |
| 15 | Results: Enter to the next problem, then the next sheet; an answer's key picks it and moves on | Keyboard review in the order of the sheet's "Needs review because" list; a sheet opens at that list's first entry | `2e8db9e` |
| 16 | The link button is slightly offset; check every design | Inspector link centred between the two boxes; the Settings toggles that showed a plain browser checkbox use the app's Switch | `2e8db9e` |
| 17 | Clicking an OK sheet should show the whole page | An OK sheet opens on the whole page (viewer `fit` focus); a clicked value cell still zooms to its field | `2e8db9e` |
| 18 | A handwriting box drawn lower (for the tails of g, y) comes back "unclear" | Offline reader: an empty printed box inside a taller zone is blank. AI pass: an empty answer AI is sure of clears an offline "ink, no text" flag | `cbc9158` |
| 19 | Section "-" and hand-drawn dashes flagged; tell AI too; an empty box read as "i" still unclear | A lone dash reads as "-" without a flag (offline and AI prompt); AI's sure blank also clears an offline mark of up to 2 characters | `c6f80c3` |
| 20 | (Found by the 2.3.0 pre-signing check) the same batch's "possibly crossed out" flags came out in a different order each time | Crossed-out flags in the reader's order (`runstore.load_run`) | "Crossed-out handwriting flags in the reader's order" |
| 21 | Ignore double marks in the paper type: the barcode also has it | A bubble block's **Flag unclear or double marks for review** (on by default): off, the block is read and written but never sends a sheet to review | `86d32fd` |
| 22 | Make Unclear-mark sensitivity 10 the default | **Withdrawn the same day**: 10 flagged the blank questions of lightly marked sheets; 8 stays | - |
| 23 | Unclear-mark sensitivity is confusing next to Light marks | Both kept; plain help text for each, one shared string | same |
| 24 | "Maybe all this is because our circles in templates are too big?" | Drawer templates read each bubble on the disc inside the printed circle (Flag if strong); distances divided by 2.9; a mark only the box saw is flagged | "Read inside the printed circle" |
| 25 | 15 blank questions of a lightly marked sheet flagged "Unclear mark" | A question read blank whose bubbles are alike (box means within 10) is never unclear | same |
| 26 | "The list shows, showing 400 of the rest. Why? … what if we dynamically load?" | Results lists every sheet: first 400 at once, the rest in blocks behind them; only the rows in view are drawn | "Results lists every sheet" |
| 27 | E-mail written past its box; "the format check comes with" the kind of text; in the main CRATOR "selectable … ask if they wanna flag on this or not" | Kind of text on every handwriting box (new: Mobile number); an e-mail address / mobile number not in its form is flagged (`hw_format`), goes to AI with unsure sheets; the check is offered, unticked, as a question | "E-mail and mobile check" |
| 28 | Read the contact band offline first, AI only where needed | A box set to AI with several values may give each value its own box: read offline value by value, AI reads the whole box | same |
| 29 | Blank boxes "unclear"; the old way cheaper? | Streaks and box sides no longer make a box unclear; a long dash is "none"; AI's cost measured | ADR-050 |
| 30 | "Get all its values from AI" | A sheet sent to AI is asked every value of its boxes set to AI | ADR-050 |
| 31 | Google's batch at half price, checked every 2 minutes; mobile numbers the readers disagree on; a name for each batch | **Port:** a name for each batch (`label`) and `hw_disagree`. **Not** the Google batch (SilverZone only) | "Google batch, readers disagree, batch names" |
| 32 | Move the File Path or Error column, for the next batches too; every column movable and renamable in Results and the drawer, the Layers in step | `resultLayout` and `resultTitles` (batch and template); one Column order dialog in both places; Layers follow | ADR-052 |
| 33 | "objects of type bytes cannot be converted into unicode": the AI key pasted in Settings did not work | The key is saved in Credential Manager as text, read back as UTF-16, checked after saving | ADR-053 |
| 34 | Change the sheet a template shows (an imported template had none) | Drawer **Change sheet** / **Add sheet**: the scan is lined up by the template as a batch lines up a sheet, measured against the current picture, kept with Save | ADR-053 |
| 35 | "No multiple open browser popups, they keep opening after cutting ... in background" | One folder window at a time, off the event loop, in front; a browser tab only for a start by the user, once CRATOR answers; one agent per port; the tab stays closed after Exit | ADR-053 |
| 36 | Columns renamed in the drawer ("..._Printed", "..._Handwritten") moved after Q50 in the result files | A column renamed in the drawer keeps its place and title in the order saved for the template (`columns`, `resultLayout`, `resultTitles`) | (this file) |

General rules that held for all of this work and should hold in the port:

- No test ever calls Gemini. Every AI test builds the request and parses a canned answer, or replaces the AI step with
  a stand-in. Tests never read or write the real key file or CRATOR's entry in Windows Credential Manager (the main
  CRATOR's `tests/conftest.py` already guards `gemini_config.json`; the new tests also replace
  `win32cred.CredRead/CredWrite/CredDelete`). One test of item 33 writes a throwaway entry under its own test name
  (this logon session only) and removes it at once, to hold pywin32 to its real behaviour.
- Real student data never goes into the repository, the docs or the Guide screenshots.
- Text files keep their line endings (the repository uses LF; a Python `write_text` on Windows writes CRLF unless
  bytes are written: check `git diff --stat` for whole-file changes before committing).
- Every user-visible change has its Guide text updated (sections named below) and the Guide check passes
  (`node tools/guide/check_content.mjs`).

---

## Porting items 26-31 into the main CRATOR

Checked on 9 November 2026 against the main CRATOR's code (`launch` at `bce0eaa`, 2.3.0).

**What to port: items 26, 27, 28, 29, 30, then two parts of item 31**: a name for each batch, and mobile numbers the
readers disagree on. **Not item 31's Google batch.** The owner, 9 November 2026: "Do you think we should offer batch
processing in the main crator? i think this will be too much over complicated." Its saving is small at a school's
volume (about 2.3 paise a sheet: about ₹46 on 2,000 sheets), while it writes the result files minutes to hours after
processing, adds states and failures to explain, and runs on the customer's own key.

**Order.** 28 builds on 27's kinds of text and checks; 30 on 28's value boxes. The readers-disagree flag needs 27's
*Mobile number* kind and 30 (only a sheet sent to AI with every value asked, item 30, lets AI read a mobile number the
offline reader was sure of). The name for each batch stands alone. Item 32 last: it changes `ResultsPage.tsx` and the
drawer's Layers after items 26-31. Items 33-35 stand alone and may go first: without 33 no key can be pasted in
Settings on Windows (the key file still works).

**What the main already has.** Every existing function these items change is in the main under the same name:
`fields.normalize_zone`, `fields.local_text_targets`, `handwriting_plan.unsure_columns`, `readable_offline`,
`as_offline_zone`, `zone_engine`, `ai_unsure_zones`, `handwriting_local.empty_box`, `box_interior_ink`, `crossed_out`,
`_box_sides`, `handwriting.GeminiZoneExtractor`, `ai_zone_crops`, `_run_ai_unsure_extraction`, `carried_values`,
`AI_BLANK_OVER`, `runstore._base_layer`, `runstore.load_run`, `review.read_test_handwriting`, `assemble.ISSUE_TEXT`,
the run form in `agent/app.py`, `agent/registry.py`. New: `src/generic/value_checks.py` (27), `web/src/lib/virtualRows.ts`
(26), and a rename dialog of its own for the batch's name (in SilverZone `RenameDialog` sits in
`web/src/components/AiBatch.tsx`, which is not ported: give it a file such as `web/src/components/RenameDialog.tsx`).
The main's `web/src/lib/textKinds.ts` has only `TEXT_KINDS` and `guessTextKind`: add `CHECKED_KINDS`, `hasForm` and
`kindPatch` (27). Its `ResultsPage.tsx` still lists `PAGE_SIZE = 400` rows (26). `src/design/model.py` is CRLF in the
main too: keep its line endings.

**Where the main must differ from the SilverZone code:**

1. **The Process screen's AI options stay as they are in the main:** the switch **Send unsure sheets to AI (cost
   saving)** and its automatic option, both off by default (`DEFAULT_PREFS` `aiUnsureOnly: false`, `aiUnsureAuto:
   false`). Do not port SilverZone's wording "Read offline first, then send to AI", **When the batch is done**, the
   `aiAfter` preference and form field, or the Guide sentences about them. The `runLabel` form field and feature are
   ported (item 31).
2. **No new licence check.** The readers-disagree flag is raised inside the unsure-AI pass, which already checks the
   licence (`POST /runs/handwriting` and `app.py` `start_ai_unsure` call `require_batch`). Naming a batch is neither
   reading nor AI and needs none, like **Remove from list**.
3. **Readers disagree.** `hw_disagree` is raised for every value of kind *Mobile number* that AI reads, whether or not
   its "not a mobile number" check is ticked (item 27 offers that check unticked in the main). It flags only a mobile
   number the offline reader was sure of that AI reads as another number: 14 flags on 1,000 MBDL001 sheets, 8 of them
   AI's mistakes. If the owner wants it to follow the check, make `fields.mobile_columns` return only the mobile values
   whose check is on.
4. **Not in the main.** The SilverZone result files' `Handwriting To Check` column and in-house `Error` column; Decide,
   the Intelligence switch and **Save readings** (`results-save-readings`); the Google batch.
5. **Mac.** None of this is Windows-only code. As the main's Documentation Contract asks (rule 7), list in
   `mac_updates.md` what needs a look on a real Mac: Results' long lists, the drawer's value boxes and kind of text, the
   name of a batch, the **Readers disagree** filter.
6. **Records.** In the main's vault, record items 26-31 as its own ADRs, as the 1 November port was (ADR-041 to
   ADR-043). The SilverZone ADR-049 to ADR-051 hold the owner's words, the measurements and the decisions to cite.
7. **No real data.** Every reading quoted in these items and in their tests is invented. The SilverZone history was
   cleaned of real readings on 9 November 2026. Keep it so in the main.

---

## 1. Drawer: move and resize with any tool; items may not overlap

### What the owner asked

"While I am in any of the functions in template builder, like in barcode, questions, anything, I can draw more of that
but I cannot resize or move it even when I place my mouse on the little square, or on the drawn thing ... if I cannot
overlap elements, I should not be able to redraw on those right? ... Currently when I am making a questions box, I see
the pointer change to a moving pointer but it just redraws."

Asked whether overlapping should be allowed at all, he answered: "Leave it for image crops and handwriting, leave the
other." So: **no two items may overlap, except image crops and handwriting boxes**, which may overlap anything.

### Behaviour

- With any drawing tool active (Questions, Roll/ID, Barcode, Handwriting, Image crop ...):
  - a press on an existing item **moves** it (as with Select), a press on a selected item's handle **resizes** it;
  - a press on empty paper draws a new box, as before;
  - holding **Alt** when the press starts draws a new box even over an item (the canvas shows the crosshair over items
    while Alt is held). This replaces FINDINGS F30's recommendation ("handles should not capture"), now superseded.
- No change may leave two items overlapping unless one of them is an image crop or a handwriting box. Refused changes
  are not applied and a toast says which: **Items cannot overlap** – "“Paper Type” would overlap “Class S No”. Only
  image crops and handwriting boxes may overlap other items." This covers: drag-move, drag-resize (the item goes back
  to where the drag started), arrow nudges, align/distribute/match size, typed X/Y/W/H, inspector geometry fields,
  a newly drawn bubble block or zone, and a zone's "Read code"/"Detect boxes" snap (the snap is kept only if it
  overlaps nothing). Overlaps that already exist in an old template are not reported; only new ones are refused.
- Touching edges (as smart guides leave them) are not overlaps: overlap needs more than 1 px both ways.

### Code (web/src/editor)

`model.ts`:

```ts
/**
 * Items that may overlap anything: an image crop saves a picture of an area, and a handwriting box may cover
 * other print (owner, 1 November 2026). Any other two items must not overlap, or the same bubbles or code
 * would be read twice, or the wrong ink read. Touching edges (as smart guides leave them) do not overlap.
 */
export const OVERLAP_FREE: ReadonlySet<string> = new Set(["image", "handwriting"]);
const OVERLAP_SLACK = 1;

/** Overlapping pairs of items that must not overlap, keyed "a|b" (item keys, sorted), with their names. */
export function overlaps(meta: TemplateDocument["crator"]): Map<string, [string, string]> {
	const items = [
		...meta.fields.map((field) => ({ key: `field:${field.id}`, name: field.name, rect: fieldBounds(field) })),
		...meta.zones.filter((zone) => !OVERLAP_FREE.has(zone.kind)).map((zone) => ({ key: `zone:${zone.id}`, name: zone.name, rect: zone.rect as Rect })),
	];
	const pairs = new Map<string, [string, string]>();
	for (let i = 0; i < items.length; i += 1) {
		for (let j = i + 1; j < items.length; j += 1) {
			const [a, b] = [items[i], items[j]];
			const across = Math.min(a.rect[0] + a.rect[2], b.rect[0] + b.rect[2]) - Math.max(a.rect[0], b.rect[0]);
			const down = Math.min(a.rect[1] + a.rect[3], b.rect[1] + b.rect[3]) - Math.max(a.rect[1], b.rect[1]);
			if (across > OVERLAP_SLACK && down > OVERLAP_SLACK) pairs.set([a.key, b.key].sort().join("|"), [a.name, b.name]);
		}
	}
	return pairs;
}

/** The first pair that overlaps in ``after`` but did not in ``before`` (names from ``after``), or null. */
export function newOverlap(before: TemplateDocument["crator"], after: TemplateDocument["crator"]): [string, string] | null {
	const old = overlaps(before);
	for (const [key, names] of overlaps(after)) if (!old.has(key)) return names;
	return null;
}
```

`DrawerEditor.tsx`:

- `refuseOverlap(names)` shows the toast above.
- `commit(next, { coalesce?, guard? }): boolean` — with `guard: true`, `newOverlap(before.crator, next.crator)`
  refuses the change (returns false, toast). `update(mutator, options)` passes the options on and returns the boolean.
- `finishDrag()` (end of a move or resize): if `newOverlap(dragStart.crator, current.crator)` → `setDocument(before)`
  and the toast; nothing enters the undo history.
- Pass `{ guard: true }` from: arrow-key nudge, arrange (align), distribute, match size, `changeField`,
  `changeZone` (inspector edits), the options bar's X/Y/W/H, `addFieldFromProposal` (now returns a boolean; the
  "Check this block"/"Bubbles not detected" toasts only appear when the block was added), and adding a drawn zone.
- Zone snap after drawing: build the snapped zones first and only `setDocument` them when
  `!newOverlap(current.crator, { ...current.crator, zones: snappedZones })`.

`EditorCanvas.tsx` (pointer down):

```ts
// With a drawing tool, a press on an item moves it and one on its handles resizes it, as with
// Select (owner, 1 November 2026); Alt+drag draws anyway (an image crop around other items, F30).
const forceDraw = tool !== "select" && event.altKey;
if (handle && selection.length === 1 && !readOnly && !forceDraw) { /* resize, as before */ }
const group = target.closest("[data-kind]");
if (tool !== "select" && (forceDraw || !group)) { /* draw, as before */ }
/* otherwise the existing select/move code runs */
```

and track Alt for the cursor: `const [altDown, setAltDown] = useState(false)`; in pointer move
`if (event.altKey !== altDown) setAltDown(event.altKey)`; add `forcing` to the canvas class when `altDown`.

`editor.css`: remove `.ed-canvas.creating .ed-handle { pointer-events: none; }` (handles must receive presses with a
drawing tool) and add:

```css
/* With a drawing tool active, items and handles still move and resize (owner, 1 November 2026);
   Alt held draws over them instead (FINDINGS F30), so they show the drawing cursor then. */
.ed-canvas.creating.forcing .ed-field,
.ed-canvas.creating.forcing .ed-zone,
.ed-canvas.creating.forcing .ed-handle {
	cursor: crosshair;
}
```

Shortcuts sheet (`SHORTCUTS` in DrawerEditor, "Selection"): `{ keys: ["Alt+Drag"], label: "With a drawing tool: draw over an item instead of moving it" }`.

### Guide

- 06-drawer "Tools and their keys": with a drawing tool, a drag that starts on an item moves it and one on a handle
  resizes it, as items cannot be drawn over; Alt held as the drag starts draws a new box there (it stays only when one
  of the two is an image crop or a handwriting box).
- 06-drawer "Moving and resizing": Move/Resize "with any tool"; new paragraph "Items cannot overlap ..." (the toast,
  and the image crop / handwriting exception).
- 11-shortcuts "Template drawer: selecting and editing": row `Alt + drag on an item, with a drawing tool`.
- macOS/FINDINGS F30: add "Superseded (owner, 1 November 2026) ...".

### Verified

Headless browser against an isolated agent (own port, own user-data folder, built UI): with the Questions tool, a
drag on a barcode zone moved it (fields and zones unchanged in number), undo put it back, a drag on its south-east
handle resized it, a drag onto another zone was refused with the toast and the zone went back, Alt+drag with Image crop
over the handwriting box drew a new crop, a plain drag on the handwriting box with Image crop moved it and drew nothing.
No page errors.

---

## 2. Link between width and height

### What the owner asked

"Find and analyse the values where there should be a link or a lock which changes the values together. It's on by
default but can be toggled off, simply by clicking the link icon between those two value boxes." He chose:
**Bubble width + height** (field inspector) and **W + H in the top bar** (drawer options bar). (The sheet designer's
W/H was not part of the request and was left as it is.)

### Behaviour

- A link button between the two boxes; on (pressed, accent colour, `LinkSimple` icon) by default; off shows
  `LinkSimpleBreak`. Tooltip: "Width and height linked" – "Changing one keeps the proportion. Click to change them
  separately." / "Width and height separate" – "Click to keep their proportion."
- While linked, changing one value scales the other by the same factor (rounded; Bubble 3–200 px; W/H at least 4),
  in one undo step. Bubble width/height keep each bubble's centre, as before.
- The setting is remembered on the computer (localStorage keys `crator-drawer-link-bubble`, `crator-drawer-link-size`).

### Code

`model.ts`:

```ts
/** A linked width and height: side ``index`` set to ``value``, the other scaled by the same factor and kept within
 *  ``min``-``max`` (the link keeps the proportion; owner, 1 November 2026). */
export function linkedSize(size: readonly [number, number], index: 0 | 1, value: number, min = 1, max = Infinity): [number, number] {
	const next: [number, number] = [size[0], size[1]];
	next[index] = value;
	if (size[index] > 0) next[1 - index] = Math.min(max, Math.max(min, Math.round((size[1 - index] * value) / size[index])));
	return next;
}
```

`ui/workspace.tsx` (shared by the editors; uses the existing `useStoredState`):

```tsx
/** The link between a width and a height: while on (the default), changing one keeps their proportion. */
export function LinkToggle({ linked, onToggle, disabled, tipSide }: { linked: boolean; onToggle: () => void; disabled?: boolean; tipSide?: "top" | "bottom" }) {
	return (
		<IconButton size="sm" className="link-toggle"
			label={linked ? "Width and height linked" : "Width and height separate"}
			data-tip-desc={linked ? "Changing one keeps the proportion. Click to change them separately." : "Click to keep their proportion."}
			tipSide={tipSide} aria-pressed={linked} active={linked} onClick={onToggle} disabled={disabled}>
			{linked ? <LinkSimple size={14} weight="bold" /> : <LinkSimpleBreak size={14} />}
		</IconButton>
	);
}
```

`Inspector.tsx` (FieldInspector, Geometry):

```tsx
const [bubbleLinked, setBubbleLinked] = useStoredState("crator-drawer-link-bubble", true);
/** A new bubble width or height, the other following it while linked; the bubbles keep their centres. */
const resizeBubble = (index: 0 | 1, value: number) => {
	const bubble: [number, number] = bubbleLinked ? linkedSize(field.bubble, index, value, 3, 200) : index ? [field.bubble[0], value] : [value, field.bubble[1]];
	onChange({ bubble, origin: [keepCentre(field.origin[0], field.bubble[0], bubble[0]), keepCentre(field.origin[1], field.bubble[1], bubble[1])] });
};
...
<Field label="Bubble width">
	<div className="linked-size">
		<NumberStepper value={field.bubble[0]} onChange={(w) => resizeBubble(0, w)} min={3} max={200} ariaLabel="Bubble width" disabled={locked || readOnly} />
		<LinkToggle linked={bubbleLinked} onToggle={() => setBubbleLinked(!bubbleLinked)} disabled={locked || readOnly} />
	</div>
</Field>
<Field label="Bubble height">
	<div className="linked-size">
		<NumberStepper value={field.bubble[1]} onChange={(h) => resizeBubble(1, h)} min={3} max={200} ariaLabel="Bubble height" disabled={locked || readOnly} />
	</div>
</Field>
```

```css
/* Bubble width and height, with the link between them (a narrower box leaves it room in the column). */
.linked-size { display: flex; align-items: center; gap: var(--s-1); }
.inspector .linked-size .number-input input { width: 44px; }
```

`DrawerEditor.tsx` options bar: `const [sizeLinked, setSizeLinked] = useStoredState("crator-drawer-link-size", true);`;
render the X/Y/W/H boxes in a `Fragment`, with `{label === "H" && <LinkToggle ... tipSide="bottom" />}` before H; in
the change handler for W/H: `if (index >= 2 && sizeLinked) [rect[2], rect[3]] = linkedSize([singleRect[2], singleRect[3]], (index - 2) as 0 | 1, value, 4); else rect[index] = value;`.
(For a bubble block W/H change the spacing between bubbles, as before; linked, both spacings scale.)

### Guide

06-drawer: Geometry table (Bubble width/height: the link button, on by default, remembered), "Exact position with
numbers" (the link between W and H), options bar description ("with the link between **W** and **H**").

### Verified

Browser: link shown and on by default; 47x47 → width 43 → height 43; one undo restored both; link off → height
stayed; options bar W 191 → 171 made H 560 → 501; unlinked H stayed.

---

## 3. Snap to bubbles keeps the bubble size

### What the owner asked

"I use snap to bubbles, it resets my customised geometry to default values, which should not be the case."

### Behaviour and code

Snap to bubbles still moves the block onto the printed bubbles (centres, row and column spacing) but keeps the
reading-box size the user set, centred on the detected bubbles. In the drawer's redetect handler:

```ts
// The block moves onto the printed bubbles (their centres and spacing) but keeps the reading-box
// size set for it: Snap used to replace it with the detected size (owner, 1 November 2026).
const [bw, bh] = singleField.bubble;
const origin: [number, number] = [
	Math.round(proposal.origin[0] + (proposal.bubble[0] - bw) / 2),
	Math.round(proposal.origin[1] + (proposal.bubble[1] - bh) / 2),
];
const geometry = { origin, bubble: singleField.bubble, rowGap: proposal.rowGap, colGap: proposal.colGap };
```

### Verified

Browser: bubbles set to 38x38 (detected 47), Snap → 38x38 kept, spacing refitted (48 → 47.43, 57 → 56.388), origin
moved onto the print.

---

## 4. Paste the AI key in Settings (masked, with an eye button)

### What the owner asked

"Instead of telling the user to put the API key in the predetermined file, make an option that user can paste the API
key in a field, the key should be masked by default but with a toggle view."

### Behaviour

- Settings > AI handwriting has a key box on Windows too (before: only the Mac had one; Windows showed the key-file
  instructions). **Add key** (no key) / **Replace key** (a key is set); masked (`type="password"`); the eye button
  (**Show the key** / **Hide the key**, `aria-pressed`) switches it to plain text; **Save** or Enter (at least 16
  characters) stores it through the existing `PUT /gemini/settings` (Windows Credential Manager, Mac Keychain);
  "AI key saved securely". **Remove stored key** when the key came from Credential Manager or the Keychain.
- Windows: the key file is still read; a muted line under the box says "A key can also be kept in <file> as
  {"gemini_api_key": "your-key"}; when both are set, the one saved last is used. Check again".
- **Precedence on Windows: newest wins.** Before, `gemini_config.json` always won over Credential Manager, so a key
  pasted in Settings would have been ignored while the file had a key. Now: environment variable first, then whichever
  of the stored credential (`LastWritten`) and the key file (modification time) was saved last. A stored key whose save
  time cannot be read does not hide the file (a tie keeps the file). Both are now read whenever there is no environment
  variable: the main CRATOR's `tests/test_runtime_paths.py::test_gemini_precedence_and_paths_before_first_load`
  asserted that Credential Manager is not read when the file has a key; its file-and-credential rows now expect the
  credential to be read (and the file still to win, its stand-in credential having no save time).

### Code

`agent/app.py`:

```python
config_value, config_time = "", 0.0
try:
	config_payload = json.loads(gemini_config_path.read_text(encoding="utf-8"))
	config_value = str(config_payload.get("gemini_api_key", "")).strip() if isinstance(config_payload, dict) else ""
	config_time = gemini_config_path.stat().st_mtime if config_value else 0.0
except (OSError, ValueError, TypeError):
	pass
stored, stored_time = windows_gemini_credential()
# A tie (both save times unknown) keeps the file, as before.
if stored and (not config_value or stored_time > config_time):
	return stored, "windows_credential"
if config_value:
	return config_value, "config_file"
return "", "none"

def windows_gemini_credential() -> tuple[str, float]:
	"""The key in Credential Manager and when it was saved (seconds since 1970), or ("", 0)."""
	...
	credential = win32cred.CredRead(gemini_credential_target, win32cred.CRED_TYPE_GENERIC, 0)
	value = decode_credential_blob(credential.get("CredentialBlob"))
	try:
		written = float(credential["LastWritten"].timestamp())   # pywin32 returns a datetime
	except Exception:
		written = 0.0
	return value, written
```

`web/src/components/AiKey.tsx` (new, shared): `AiKeyInput` (the masked box + eye; props value, onChange, onEnter,
id, ariaLabel, placeholder, invalid, autoFocus, disabled), `AiKeyDialog` (see item 7), `keyStore(platform)` ("your
login Keychain" / "Windows Credential Manager"), `MIN_KEY_LENGTH = 16`. CSS `.ai-key-input { display: flex;
align-items: center; gap: var(--s-1); min-width: 0; flex: 1 1 auto; }`.

`SettingsPage.tsx`: one branch for both platforms (no platform split); help text by source:
environment → "CRATOR uses the key in the GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable, which always comes
first ..."; config_file → "CRATOR uses the key in <file>. A key saved here replaces it (when both are set, the one
saved last is used) and is stored securely in <store>."; otherwise "Stored securely in <store>; CRATOR never shows a
stored key. The eye button shows what you pasted."

### Guide

10-settings: "Add, replace or remove the key" (keeps the anchor `settings-gemini-windows`), "On a Mac"
(`settings-gemini-mac`), the storage order table (row 2: saved key or file, whichever was saved last), "Not set up"
line, Results pop-up wording; 01-getting-started "where things are kept" (Credential Manager or the key file). The
two Settings screenshots were retaken with the capture tool (`tools/guide/cap_tools_settings.py`, `AI_ON` now
`source: "windows_credential"`).

### Verified

`tests/test_ai_key_precedence.py` (7 tests, stand-ins only): no key; only file; only stored; stored newer wins; file
newer wins; stored key without save time does not hide the file; environment always first. Browser: key box masked,
eye shows/hides, Save sends `{"apiKey": ...}` (the key endpoint answered by the test), then "AI is set up", Replace key
masked, Remove stored key shown. `LastWritten` checked on a session-only throwaway credential.

---

## 5. AI handwriting: blank boxes, instructions per value and for the whole template

### What the owner asked

"We are seeing errors when the field is empty and when I put, that this field can be empty in the hint then the
errors were gone. So include (better formed) line in general instructions so that AI can know that field can remain
empty also. Instead of two boxes side by side, make it vertical. In the first box write in grey, field name. In the
second Custom instructions, the second box can be expanded if the instructions are long. As we send custom
instructions only once and not separate with each image as we have combined image. If custom instruction is set in
one, then if I choose another handwriting box it should show the previous instructions because all the instructions
go in one. Is there a way I can send custom for each handwriting field without increasing the cost."

### Diagnosis (no request was sent to Gemini)

The prompt said "Return an empty string for a value that is blank or that you cannot read confidently" and "List the
keys whose values were hard to read in uncertain_fields". A blank box can be listed as hard to read; every listed key
becomes an *Unclear handwriting* review flag. A hint "can be empty" stopped that. The rule is now explicit for every
box. A second cause, an answer cut off (`finishReason` `MAX_TOKENS`) or with no text, now names its reason in the
error so it can be told apart next time.

Cost answer for the owner: all of a sheet's boxes set to AI already go in **one request** (one joined picture).
Per-value instructions are a few words beside each key, and the template-wide instructions are added once; neither
adds a request. Text costs about one token per four characters, a small fraction of the picture. So per-field
instructions do not noticeably increase the cost.

### Behaviour

- Prompt rules (`_PROMPT`, and so `_JOINED_PROMPT`):

```
Rules:
- Read only what is written in the zones. Do not invent, infer, autocorrect or complete anything.
- Any zone may be left blank on purpose. A zone with no writing in it (only printed text, lines or
  boxes) is a normal answer, not a problem: return an empty string for its keys and do not list them
  in "uncertain_fields".
- Return an empty string for writing you cannot read confidently, and list its key in "uncertain_fields".
- Preserve digits exactly, including leading zeros and a leading + sign.
- Ignore printed labels, instructions, box borders and guide lines.
- If writing is crossed out or overwritten, ignore the struck-through writing and give only the final replacement.
- List in "uncertain_fields" only the keys whose writing was hard to read.
- Where a key below has instructions in brackets, follow them for that key.
```

- Template-wide instructions: new template key `crator.handwritingInstructions` (string, trimmed, at most 2,000
  characters; removed when empty). Sent once per request, after the rules and before "Zones and keys":
  `"\nInstructions for this form (every zone):\n{text}\n"`. Per-value instructions stay `outputs[].hint` (limit raised
  from 200 to 1,000 characters), shown after the key: `"key" (hint)`.
- Drawer, handwriting zone set to AI: **Values in this box** lists each value as a small card: the **Field name** box
  (placeholder "Field name", grey when empty) above a **Custom instructions** text area (placeholder "Custom
  instructions", grows with the text with `field-sizing: content`, up to about ten lines, and can be pulled taller),
  with the bin button for a second and later value. Help: "AI returns one column per value. Custom instructions tell AI
  how to read that value (optional)." Below: **Instructions for every AI box**, the template's text, shown on every
  handwriting box set to AI and editable from any of them; help: "Saved with the template and shown on each
  handwriting box set to AI. Sent once in each sheet's request, beside each value's own instructions: no extra request,
  only a few words of text."
- The template-wide instructions are passed to the AI reader in all three places it is created: processing
  (`run_handwriting_extraction`), the unsure-boxes AI pass (`_run_ai_unsure_extraction`) and Test on samples
  (`review._read_ai_handwriting`).

### Code

`src/generic/fields.py`: `HINT_LIMIT = 1000`, `INSTRUCTIONS_LIMIT = 2000`; in the output normalisation
`"hint": str(output.get("hint", ""))[:HINT_LIMIT]`; in `normalize_crator` after `validation`:

```python
instructions = str(meta.get("handwritingInstructions") or "").strip()[:INSTRUCTIONS_LIMIT]
if instructions:
    meta["handwritingInstructions"] = instructions
else:
    meta.pop("handwritingInstructions", None)
```

`src/generic/handwriting.py`:

```python
_INSTRUCTIONS = "\nInstructions for this form (every zone):\n{text}\n"

def ai_instructions(meta: Optional[Dict[str, Any]]) -> str:
    """The template's instructions for every box read with AI (``handwritingInstructions``), or ""."""
    return str((meta or {}).get("handwritingInstructions") or "").strip()[:INSTRUCTIONS_LIMIT]

class GeminiZoneExtractor:
    def __init__(self, api_key, zones, model=GEMINI_MODEL, timeout_seconds=45.0, max_retries=2, instructions: str = ""):
        ...
        text = str(instructions or "").strip()[:INSTRUCTIONS_LIMIT]
        self.instructions = _INSTRUCTIONS.format(text=text) if text else ""
    # _payload: _PROMPT + self.instructions + "\nZones and keys:\n" + ...  (both the one-picture and joined branches)

    def parse(self, body):
        reason = ""
        try:
            envelope = json.loads(body.decode("utf-8"))
            candidate = ((envelope.get("candidates") or [None])[0] or {}) if isinstance(envelope, dict) else {}
            reason = _clean(candidate.get("finishReason") or (envelope.get("promptFeedback") or {}).get("blockReason"), 40)
            parts = (candidate.get("content") or {}).get("parts") or []
            text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict)).strip()
            if not text:
                raise HandwritingError(f"The AI reader returned no answer{f' ({reason})' if reason else ''}")
            ...  # strip ``` fences, json.loads as before
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            cut = reason and reason != "STOP"
            raise HandwritingError(f"The AI reader returned an unreadable answer{f' ({reason})' if cut else ''}") from exc
```

Callers: `GeminiZoneExtractor(key, zones, instructions=ai_instructions(document.get("crator")))` in processing and
the unsure pass; `_read_ai_handwriting(..., instructions=ai_instructions(meta))` in `review.py`.

Web: `CratorMeta.handwritingInstructions?: string` (api/platform.ts); `TextArea` in the drawer Inspector gains
`placeholder`, `rows`, `maxLength`, `className`; `ZoneInspector` gains `instructions` and `onInstructions` props, and
DrawerEditor passes `instructions={document?.crator.handwritingInstructions ?? ""}` and
`onInstructions={(text) => update((meta) => ({ ...meta, handwritingInstructions: text.trim() ? text : undefined }), { coalesce: "template:ai-instructions" })}`.
CSS: `.ai-value` (column card), `.textarea.ai-instructions { min-height: 34px; max-height: 240px; field-sizing: content; font-size: var(--text-sm); }`.

### Guide

06-drawer, handwriting zones: the values list (Field name, Custom instructions), **Instructions for every AI box**,
the cost explanation, the blank-box rule.

### Verified

`tests/test_ai_instructions.py` (8 tests: the blank rule in both prompts; template instructions once, after the rules,
for one box and for joined boxes; the cap; blank values come back empty and not unsure; no-text answers name
`MAX_TOKENS`/`SAFETY`/a blocked prompt; cut JSON names `MAX_TOKENS`; template normalisation). Browser: values stacked
with the placeholders; the instructions typed on one box showed on a second handwriting box and were saved in the
template with the value instructions.

---

## 6. Process: "Send unsure sheets to AI (cost saving)", and the automatic option

### What the owner asked

"One more toggle in the main screen, which says, send unsure sheets to AI (cost saving). This will override each
handwriting box to local and then in the results it will show the error sheets and the user can then run it with AI.
Also another check box which is off by default, which does the error sheet send to AI automatically after the batch
is processed."

### Behaviour

- Process screen, Output > Handwriting, under the As set in the template / Offline only / Off choice, shown when a box
  can be read offline and Handwriting is not Off: a switch **Send unsure sheets to AI (cost saving)**, off by default.
  Its description: "Every handwriting box is read offline first, free. Then only the sheets with unsure handwriting go
  to AI, one request per such sheet: Results offers it, and lists those sheets."
- On: the run is sent with `handwritingEngine=local` (every box the offline reader can read is read offline, boxes set
  to AI included; a box that holds several values stays blank, as with Offline only). The line under the choice starts
  "First, no AI: ...", and the note about several-value boxes says "Turn off “Send unsure sheets to AI” to read it with
  AI." Results already lists the unsure sheets and offers **Read with AI** (`POST /api/runs/handwriting`
  `engine: "ai-unsure"`), which replaces only the flagged values.
- Under the switch, when it is on: **Send them to AI automatically when the batch is done** (checkbox, off by default;
  disabled until an AI key is set up and while the agent does not report the feature). Ticked, the run request carries
  `aiUnsureAfter=true`; when the run is done the **agent** starts the same unsure AI pass (so it also happens if the user
  leaves the Process screen), and the run status carries `aiUnsure: {started: true, jobId}` or
  `{started: false, reason}` (for example "This batch has no unsure or crossed-out handwriting boxes to read with AI."
  or the no-key message). The finished panel says "The unsure handwriting is being read with AI now; Results shows its
  progress." or "Nothing was sent to AI: <reason>"; Results attaches to the running job as for any handwriting job.
- Without a key, with the switch on: "This computer has no AI key yet: the batch is read offline, and nothing goes to
  AI until a key is added." + **Add an AI key** (pop-up, item 7).
- Both are preferences (`aiUnsureOnly`, `aiUnsureAuto`, default false, validated in `migratePreferences`) and are reset
  by the Output panel's **Use defaults** (add them to `PROCESSING_DEFAULTS` and to the restore/isDefault code).

### Code

`agent/api.py`: factor the body of `POST /runs/handwriting` (everything after the licence check and `known_run`) into
`start_handwriting(folder: Path, body: dict) -> dict` (returns the job); the endpoint calls it. Expose it on the router:
`router.start_handwriting = start_handwriting`.

`agent/app.py`:

- `start_run(..., aiUnsureAfter: bool = Form(default=False))`; `/system/paths` `features` gains `"aiUnsureAfter"`.
- In the run watcher, after the run is recorded (`run_registry.add`) and only for a combined run that ended `done`:

```python
def start_ai_unsure() -> Dict[str, Any]:
	"""The Process screen's "send the unsure boxes to AI when the batch is done" (owner, 1 November 2026)."""
	try:
		job = api_router.start_handwriting(outputs_dir, {"engine": "ai-unsure", "infoThreads": info_threads, "formats": formats})
		return {"started": True, "jobId": job.get("id")}
	except HTTPException as exc:
		return {"started": False, "reason": str(exc.detail)}
	except Exception as exc:
		logging.getLogger(__name__).exception("Unsure handwriting could not be sent to AI")
		return {"started": False, "reason": f"Unsure handwriting could not be sent to AI: {exc}"}
...
if aiUnsureAfter and combined_mode and state.get("state") == "done":
	state["aiUnsure"] = start_ai_unsure()
```

**Main CRATOR only:** the internal call skips `require_batch(request, folder, handwriting=True)`, the licence check the
HTTP endpoint makes. The SilverZone edition has no licence. In the main CRATOR, make the internal path apply the same
check (the licence manager's batch/handwriting check without a `Request`), or count the reading as the HTTP endpoint
does, before starting the job; a demo licence must not get a free AI pass through this route.

Web: `startRun(..., { aiUnsureAfter })` appends `aiUnsureAfter=true`; `Status.aiUnsure?: { started; jobId?; reason? }`;
ProcessPage: `unsureOnly = hasHandwriting && handwriting !== "off" && offer.offline > 0 && prefs.aiUnsureOnly`,
`shownChoice = unsureOnly ? "local" : handwriting` for the help lines, `handwritingRequest()` returns
`{ handwritingEngine: "local", extractContactInfo: true }` when `unsureOnly`, and
`aiUnsureAfter: unsureOnly && prefs.aiUnsureAuto && ai.configured && agentSendsUnsure`.

### Guide

02-process: a paragraph after the handwriting choice lines (switch, automatic option, finished-panel messages, no-key
note, remembered, Use defaults).

### Verified

`tests/test_handwriting_choice.py` (agent with the real bubble reading, the handwriting worker and the AI pass replaced
by stand-ins): the batch read offline (`--hwEngine local`, no key passed) and the pass started with `engine: ai-unsure`
and the run's formats; without the option nothing started; without a key the batch finished and said why. Browser:
switch off by default; the automatic choice appears, off and disabled without a key; the pop-up saved a key; then the
checkbox could be ticked; both remembered.

---

## 7. No AI key: a pop-up instead of a greyed-out button

### What the owner asked

"When API key is not set, then button in the template handwriting box menu, instead of being greyed out and showing a
cross it should lead the user to the setting the API key can be put. But doing this the template should be saved and
the user should know that he is operating on the local until the API key is set. This option should also be available
in the process tab ... if a pop up comes on screen ... that is also a viable option."

### Behaviour

- `AiKeyDialog` (components/AiKey.tsx): title (by default "Add an AI key"), description, optional body, the masked key
  box with the eye button, **Not now** and **Save key** (16+ characters); saves with `PUT /gemini/settings`, refreshes
  the app's AI state, toast "AI key saved securely", closes, then calls `onSaved` (so the caller continues what was
  asked). "Stored securely in <store>; CRATOR never shows a stored key. Requests are paid by the key's account. Change
  or remove it later in Settings." No navigation: the drawer keeps its unsaved work.
- Drawer (and the sheet designer's Data tab) handwriting box: **AI (most accurate)** is never disabled. Chosen without
  a key, the box is set to AI (it is saved that way with the template when the template is saved) and the pop-up opens
  ("Add an AI key to read this box with AI" – "The box is set to AI in this template (save the template as usual)." –
  "Until a key is added, processing reads this box offline, on this computer. Nothing is lost by adding the key
  later, in Settings or here."). The line under **Read with** says "Set to AI, but this computer has no AI key
  yet: until a key is added, processing reads this box offline, on this computer." (several values: "... this box is
  left blank when sheets are processed (it holds several values, which only AI can read).") followed by **Add AI key**.
  The AI option's tooltip without a key: "... This computer has no AI key yet: choosing AI asks for one."
- Process: the "Set up AI in Settings" links became **Add an AI key** (pop-up), in the no-key line, the
  nothing-to-choose note, and the cost-saving switch note.
- Results: the existing key dialog for unsure boxes is replaced by `AiKeyDialog`; the "holds several values" strip's
  link became **Add an AI key**; after saving, Results continues: the unsure-boxes confirmation, or "Read the boxes set
  to AI with AI?" (a ref `afterAiKey` holds the next step).

### Guide

06-drawer (AI option without a key; the table of lines under Read with), 07-designer, 02-process, 03-results,
10-settings ("the same key box opens as a pop-up ..."), 12-troubleshooting (Read with AI not shown).

### Verified

Browser (key endpoint answered by the test, nothing stored): drawer **Add AI key** opened the pop-up with a masked box;
choosing AI on a new box opened it, Not now kept the box on AI; Process **Add an AI key** opened it and Save key saved.

---

## 8. Offline handwriting: more reader processes once the bubbles are done

### What the owner asked

"Is it possible that handwriting on the local can be scanned a little faster; this can happen after the OMR is
processed. If not, can we make it faster with OMR too because OMR is getting processed very fast and we have to wait
for the writing part to be processed."

### Measured first

EBSR002 (1,289 sheets), template with five offline handwriting boxes, i7-14700K (8 performance + 12 efficiency cores,
28 logical), through the agent: bubbles done at 9.0 s, handwriting at 30.8 s (twice). The offline reader had a quarter
of the machine (7 processes) and kept reading 21.9 s after the bubble workers stopped.

- Per sheet: opening the scan 3.5 ms, cutting the five boxes 0.8 ms, pickling 0.05 ms, the checkpoint (fsync) 2 ms,
  **recognition 113 ms** (PP-OCR recogniser, one thread, about 22 ms a box). Cleaning 6 ms and the crossed-out test 9 ms.
- The reader alone (straightening reused): 26.6 s with 7 processes, 22.1 s with 16, 22.1 s with 24; steady 52 sheets/s
  with 7 and 64 with 16: each process slows from about 135 to 250 ms a sheet once the 8 performance cores are taken.
- Batching lines of several sheets into one model run: 113 ms a sheet against 109 (no gain) and 7% of texts changed
  (padding): rejected.

### Change

- The agent passes `--hwProcessesAfter N` to the handwriting worker of a combined run:
  `max(reserve, min(16, reserve + bubble workers, logical processors - 1))` (the reserve is `--hwProcesses`). It follows
  the user's Processing performance choice through the bubble worker count.
- `main.py`: `--hwProcessesAfter` (int, 0-16) → `run_handwriting_extraction(local_processes_after=...)`.
- `LocalZoneReader` keeps a list of process pools (`_pools`, `_sizes`, `_load`); `grow(total)` adds a second pool of
  `total - processes` (never shrinks; 0 when closed or reading in-process); `submit` sends to the pool with the least
  work per process (a done callback decrements the load); `close` shuts every pool down.
- `StagedMatrices.wait_done()` waits until the watch ends and returns True when the bubble reading's `.done` marker was
  seen.
- `run_handwriting_extraction`: `after = local_processes_after` only with `crops_from` (a combined run) and a reader
  in processes; feeding threads `max(workers, min(24, max(processes, after) + 2))`; a daemon thread waits for
  `staged.wait_done()` and calls `local_reader.grow(after)` when at least `GROW_MIN_SHEETS_PER_PROCESS = 8` sheets per
  added process are left (starting a process costs about a second); it logs
  `CRATOR_STAGE ... Bubbles done: N more offline readers`.

### Result

30.8 s → 27.5 s (twice) on the same batch, every handwriting value identical (1,289 of 1,289). The rest is the
recogniser's compute on the performance cores. A faster offline reader needs a lighter or quantised recognition
model; that would need its own accuracy validation (not done: the owner puts accuracy first).

### Verified

`tests/test_handwriting_grow.py` (second pool, load sharing, never grows twice or after close, in-process reader never
grows, `wait_done` on the marker and when closed); `tests/test_handwriting_choice.py` checks the agent passes
`--hwProcessesAfter` ≥ `--hwProcesses`.

---

## 9. Result columns follow the Layers list; reorder them on the Results screen

### What the owner asked

"Output CSV, Excel or Access columns should follow the Layers – it is important to notify the user (while making
template). The output column can also be modified in the results menu by dragging the orders of the columns and save
the desired outputs." Asked where a saved order applies, he chose: **this batch, with a box (ticked by default) that
also saves it to the template**.

### Behaviour

- Default column order = the drawer's **Layers** order: items sorted top to bottom, and left to right among items whose
  tops are within 60% of the smaller height (the Layers list's `readingOrder`), a bubble block's own columns in their
  order, a group's column where its first block is. Before: creation order (all fields, then groups, then zones).
  An explicit `crator.columns` list still wins (the sheet designer writes one; so does Results, below). This changes the
  column order of existing drawer templates without `columns` on their next run (say so in the release notes).
  A template whose items lack geometry (a bare field/zone list, as some callers and tests build) keeps the creation order
  exactly as before (`_creation_order`): fields, groups, zones.
- Drawer, under the Layers heading: "The result files list the columns in this order, top to bottom." When the
  template has a saved order: "The result files use a column order saved for this template." + **Follow this list**
  (removes `columns`; save the template).
- Results, top bar: a columns button (**Column order**, tooltip "The order of the columns in the result files: drag to
  change it, for this batch and the template.") opens **Column order**: the batch's columns in file order, numbered,
  draggable (HTML5 drag and drop, drop marker line) and with up/down arrow buttons per column (keyboard friendly); a
  box **Also use this order for the template “Name” (the next batches)**, ticked by default; **Save order**.
  Saving writes the batch's run record and rewrites its result files (CSV, and Excel/Access when the batch has them) in
  that order; ticked, the template stores `crator.columns` (its own columns in the new order; columns added to the
  template since keep their place after them). A built-in template is not changed ("Built-in templates are read-only:
  the order was saved for this batch only."); a deleted template likewise. The review grid shows the saved order
  (before: details first, then questions; that stays the default when no order was saved).

### Code

`src/generic/fields.py`:

```python
def _layer_rect(kind, item):
    if kind == "field":
        x0, y0, x1, y1 = field_bounds(item)
        return x0, y0, x1 - x0, y1 - y0
    x, y, w, h = (float(value) for value in item["rect"])
    return x, y, w, h


def layer_order(meta):
    """Fields and zones as the drawer's Layers list shows them (``readingOrder`` in web/src/editor/model.ts, the
    same comparison on the same input order): top to bottom, and left to right among items whose tops are within
    60% of the smaller height."""
    items = [("field", field) for field in meta.get("fields", [])] + [("zone", zone) for zone in meta.get("zones", [])]
    rects = [_layer_rect(kind, item) for kind, item in items]

    def compare(a, b):
        ax, ay, _, ah = rects[a]
        bx, by, _, bh = rects[b]
        if abs(ay - by) < min(ah, bh) * 0.6:
            return ax - bx
        return ay - by

    return [items[index] for index in sorted(range(len(items)), key=cmp_to_key(compare))]


def _natural_order(meta):
    columns = []
    groups = meta.get("groups", [])
    grouped = {label: group["column"] for group in groups for label in group["labels"]}
    placed = set()
    for kind, item in layer_order(meta):
        if kind == "zone":
            columns.extend(zone_columns(item))
        elif item.get("join") is not None:
            columns.append(join_column(item))
        else:
            for label in engine_labels(item):
                column = grouped.get(label)
                if column is None:
                    columns.append(label)
                elif column not in placed:
                    placed.add(column)
                    columns.append(column)
    columns.extend(group["column"] for group in groups if group["column"] not in placed)
    return columns
```

(JavaScript's `Array.prototype.sort` and Python's `sorted` are both stable TimSorts; with the same comparator and the
same input order (fields, then zones) they give the same order.)

`src/generic/runstore.py`: `ColumnOrderError(ValueError)`; `set_column_order(output_dir, columns)` checks the new list
holds each of the batch's `run.json` columns exactly once, writes `columns` and `columnsOrdered: true` atomically, and
returns the list.

`agent/api.py`: `POST /api/runs/columns {dir, columns, template}`: 400 for a bad list; `set_column_order`;
`cache.invalidate`; with `template: true` load the batch's template by `templateId` (refuse built-in / missing with a
reason, never an error), set `crator.columns` and `library.save(document, template_id)`; rebuild every result file the
batch has (`build_outputs(folder, formats=present)`); 409 when a file is open ("The order is saved, but a result file is
open in another program (Excel?). Close it and save the result files again."). Answer:
`{ok, columns, template: {saved, name?, reason?}, files, ...output notes}`.

Web: `orderRunColumns(dir, columns, template)` (api/platform.ts); `RunSummary.summary.columnsOrdered?: boolean`;
`components/ColumnOrder.tsx` (`ColumnOrderDialog`); ResultsPage: the button, `saveColumnOrder` (waits for pending edits,
toasts "Column order saved" – "<files> list the columns in the new order. The template “Name” uses it for the next
batches.", "Template not changed" with the reason, reloads the summary); `pickTableColumns` returns the saved order
as-is when `columnsOrdered`; DrawerEditor Layers note; CSS `.column-order*`, `.layers-columns-note`.

### Guide

03-results "Column order" (new section) and the table's Columns note; 06-drawer "The layers list"; 01-getting-started
and 02-process (the CSV columns' order).

### Verified

`tests/test_column_order.py` (8 tests: top-to-bottom order across fields and zones created in another order; one row
left to right; a saved order wins and new columns follow it; a group column at its first block; the batch order must be
a permutation; the API rewrites the CSV header; the template keeps the order; a built-in template is refused with the
reason). Browser: the dialog listed the file order; arrows and dragging moved columns; the box was ticked; Save rewrote
the CSV header and the template's `columns`; the drawer note then offered **Follow this list**, which removed it.

---

## 10. Warn before replacing results; offer a new folder

### What the owner asked

"Two different bundles in the same folder were scanned by mistake and it renamed the previous files with the new files
and gave them same names so the old files were overwritten with the new files. So create an override warning, also if
possible suggest an automation that can automatically make a different named folder as a suggestion to the user so
that the user knows what the next steps are, or if they want to override that's a possible option too."

### Behaviour

- Before processing into a results folder that already holds a batch (any batch; before, only one with corrections,
  verified sheets or grading settings), the Process screen asks **This folder already has results**: "“Exam” holds the
  results of 1,289 sheets from the scans folder “EBSR002”, processed 1 Nov 2026, 2:30 pm with “Testing it now”. They
  include 12 corrected sheets, 30 verified, grading settings. Processing into it replaces those results and their
  files; they are kept as a backup only until the next run. To keep both, save this batch to a new folder beside it,
  “Exam (2)”." Buttons: **Cancel**, **Replace them** (danger), **Save to “Exam (2)”** (primary, focused).
- **Save to “Exam (2)”** processes this batch into the first free sibling `<folder> (2)`, `(3)` ...; only this run goes
  there (the **Save results to** preference is not changed). **Replace them** processes into the folder as before.
- With **New dated folder for each run** nothing is replaced and nothing is asked.

### Code

`src/generic/run_folders.py`:

```python
def next_free_folder(folder: Path) -> Path:
    """``<folder> (2)``, ``(3)`` ...: the first folder beside ``folder`` that does not exist yet."""
    folder = Path(folder)
    candidates = _candidates(folder.parent, folder.name)
    next(candidates)  # the folder itself
    for candidate in candidates:
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Too many results folders named '{folder.name}' in {folder.parent}")
```

`agent/api.py` `GET /api/runs/peek`: besides `exists, sheets, corrected, verified, graded` it returns `inputDir` (the
scans folder of the batch there), `created`, `templateName` and `suggestion` (`next_free_folder`, or null).

Web: `FolderResults` type and `peekRun`; ProcessPage `start()`: `let target = outputDir;` if not dated and
`existing.exists`, `await askReplace(existing)` → `"new"` (target = suggestion), `"replace"`, or null (stop);
`startRun({ outputDirPath: target, ... })`. `ReplaceResultsDialog` (a three-button dialog; the confirm helper has two).

### Guide

02-process "When the folder already has results" (anchor `process-replace-warning` kept; the old screenshot reference
removed), "Save results to" help, the Replace/dated table; 12-troubleshooting step 3.

### Verified

`tests/test_output_folder_warning.py` (next free folder skips taken names and files; peek tells what the folder holds
and suggests "<name> (2)"; nothing for an empty or relative folder). Browser (the run request intercepted): the dialog
named 1,289 sheets, the scans folder and the template; Cancel started nothing; **Save to “before1 (2)”** sent the run to
`before1 (2)`; **Replace them** to the folder itself.

---

## 11. Corner markers not found on the new dataset

### What the owner asked

"I have a new dataset in the input and sometimes it's not detecting the markers even when there are markers. Fix this.
Also test everything on this new dataset and fix problems. (The fixes should not be made to design to solve a problem in
this dataset only, but it should solve in all.)"

### Causes (MBDL001, 2,727 sheets)

1. **The legacy crop check refused straight sheets** (`src/generic/crop_check.py`, used by templates with
   `"validation": "legacy"`, i.e. olympiad-50): it measured raw line angles (-90..90) and refused when their spread passed
   35 degrees. A straight sheet with many vertical lines (box edges, the marker strip, pen strokes) has angles near 0 and
   90, so 374 sheets were refused although every line turned at most 13.6 degrees from its axis (99%: 1.9).
2. **A corner matched a filled bubble.** The bottom corner regions (bottom 3/10 of the page) include the last answer
   rows; a dark filled bubble there can correlate better than the marker. The frame check refused or flagged the sheet:
   12 sheets with olympiad-50, 62 with a template drawn on one of the sheets.

### Changes

- `crop_check.py`: fold each line to its turn from the nearest axis, `turns = (angles + 45) % 90 - 45`; refuse when the
  median turn passes 15 degrees or the turns' standard deviation passes 20 (evenly spread lines measure about 26).
- `MarkerCrop.repairs(page, found)` (`src/engine/steps.py`): for each corner, the other three predict it as a
  parallelogram's fourth corner (partners `{0: (1, 2, 3), 1: (0, 3, 2), 2: (0, 3, 1), 3: (1, 2, 0)}`: x = a + b - c);
  the best marker match within `reach = max(2 * marker size, 0.05 * larger page side)` of that point, if not the same
  place, replaces the corner when it scores at least `min_score + HINT_MARGIN` and `REPAIR_SHARE (0.6)` x the weakest
  other corner, and the four still pass `_finds_all`; options sorted by total score. `apply(page, source, repair=k)`
  uses the k-th option (None when there are fewer). `SheetTemplate.straighten(image, source, repair=0)` passes `repair`
  only to `MarkerCrop`.
- `frame_check.confirms(sheet, reference)`: the template picture's print support on the straightened page is at least
  `PAGE_FLAG_BELOW` (0.59).
- `runner.straighten_checked(template, image, source, *, uses_markers, legacy, page_dimensions, reference)`, used by the
  bubble reader (`SheetProcessor._process`) and the handwriting reader (`handwriting.align`): straighten; without
  markers return; if the crop check passes and the frame check says ok, return it; otherwise try repairs 1-4 and return
  the first that passes the crop check, the frame check ("ok") **and** `confirms`; else a flagged frame is returned as it
  was (still flagged) and a refused one stays refused. The print test is essential: without it a template that does not
  fit the batch (olympiad-50 on junior sheets) was "repaired" into a square but misaligned frame. No reference picture,
  no repairs.

### Result

MBDL001 with olympiad-50: 386 error sheets → 1 (a back page); with the drawn template: 65 → 3 (a back page, a sheet with
two wrong corners, a real marker scoring 0.39). Real markers found by a repair score 0.44-0.66 and at least 0.71 of the
weakest other corner; the bubbles they replace 0.44-0.68; repaired frames' print support 0.60-0.89 (0.18-0.42 before).
Fifteen other batch/template groups (EBSR002, EBSR125, RBSR018, EBJR002, Mix, inputs, samples): no sheet that read
before reads differently.

### Verified

`tests/test_marker_repair.py` (8 tests: vertical-lines page valid, 25-degree page refused; a decoy marker pasted at a
bottom corner is repaired to the clean frame with the same answers; no repair without a reference picture; ordinary
sheets never repaired; asking a clean frame for repairs gives none). SilverZone ADR-041.

### Speed (2 November 2026): already in the main CRATOR

The main CRATOR's old-against-new check of this item found the repairs slow on sheets a template does not fit. Every
repair attempt straightened the sheet again, including the full marker search, even when there was no repair to try:
EBSR002 read with olympiad-50 (every sheet refused) was 29-32% slower. It was fixed there (CRATOR `eae8f1e`,
`eb6ae00`: one marker search per sheet, `MarkerCrop.apply(memo=)`, `repair_options`, `straighten(memo=)`, two more
tests in `tests/test_marker_repair.py`). The SilverZone edition has the same change since `ac79c86` (SilverZone
ADR-041). Nothing more to port. Verified here the same way: 13,569 sheet records and 5,429 handwriting rows equal
before and after; EBSR002 with olympiad-50 back to its speed before item 11 (within 0.4%).

---

## 12. Auto-detect draws circles larger than the print: no change

The drawer's reading box is deliberately larger than the printed ring (`BOX_MARGIN` 0.22, about 1.44x; the engine's
centre look uses the same 1.44 scale) so a slightly misaligned scan still has the whole mark inside the box. A test with
a tighter box (0.10) read worse on the owner's sheets. The owner: "I cannot afford to lose accuracy, if the circles are
bigger then leave it as is." Nothing to port.

---

## 13. "Add value" on a handwriting box: an answer, no change

The owner asked what **Add value** does and why the offline reader does not have it. **Add value** (drawer, a handwriting
box set to **AI (most accurate)**) adds another output column read from the same box: for example one box printed
"Mother's / Father's name" can give `Mother_Name` and `Father_Name`, each with its own custom instructions. AI reads
the picture and returns one value per key (`outputs[]` in the zone, `build_request_plan` in `src/generic/handwriting.py`).
The offline reader (PP-OCR) recognises one line of text per box and returns it as one string; it cannot know where one
value ends and the next begins, so an offline box has one value (the drawer says "Offline reading gives one value per
box ... draw one zone for each value", and greys out **Offline** while a box holds several values). Nothing to port.

---

## 14. The Layers list in any order (drag), and how the result columns are arranged

### What the owner asked

"The layer order should also be manageable in the template maker, in the layers fields, i can drag and drop the
layers in any order i want. (There should be an explainer for this too, so that user understands how the final
output columns will be arranged)"

### Behaviour

- The drawer's **Layers** list is either in **page order** (as before: top to bottom, then left to right) or in the
  **order you set**. Point at a row: a handle (⠿, `DotsSixVertical`) shows at its left; drag it to another place (a
  2 px accent line shows where it lands, above or below the row under the pointer). Dragging a row that is part of
  the selection moves the whole selection. **Alt+Up / Alt+Down** moves the selected items one place up / down
  (listed in the drawer's shortcut list under Arrange).
- The template saves the order as `crator.layerOrder`: the item ids (fields and zones), top first. Items not in it
  (drawn, pasted or auto-detected later) follow in page order, so they "join the bottom". **Sort top to bottom**
  removes `layerOrder`. Undo/redo cover every move.
- The result columns follow the list (item 9: `output_columns` → `_natural_order` → `layer_order`), so the backend
  applies the same rule. A column order saved on the Results screen (`crator.columns`, item 9) still wins over the
  list; **moving a layer removes it** (the list is what the user is arranging) and a toast says so: "The result columns
  follow the layers list again — The column order saved on the Results screen gave way to this list. Undo brings it back."
- The line under **Layers** has three states: page order ("The result files list the columns in this order. Drag a
  layer by its handle to move its columns."), your order ("The result files list the columns in this order, as you
  arranged it. New items join the bottom." + **Sort top to bottom**), saved Results order (as before, + **Follow this
  list**). Each ends with an ⓘ button, **How the result columns are arranged**: a dialog listing this template's
  result columns as the files will have them, numbered, one row per layer (`10–19 F001 … F010 (10)` with the layer's
  name, which is left out when it is the column's own name), `File` first and `Error, Status, Review Notes, Folder,
  File Path` last (marked "added by CRATOR"; **use the main CRATOR's own lead/trail columns**: the `Error` column is
  SilverZone-only), and three rules on changing the order.
- Only the drawer: the designer's Layers list is a stacking order (later elements draw over earlier ones), not a
  column order.

### Code

`src/generic/fields.py`:

```python
# normalize_crator, after the duplicate-id check:
    if meta.get("layerOrder") is not None:
        if not isinstance(meta["layerOrder"], list):
            raise TemplateModelError("'layerOrder' must be a list of field and zone ids")
        known, kept = set(ids), []
        for value in (str(item) for item in meta["layerOrder"]):
            if value in known and value not in kept:  # a deleted item's id is dropped
                kept.append(value)
        if kept:
            meta["layerOrder"] = kept
        else:
            meta.pop("layerOrder", None)

# layer_order(meta), after `compare` (the page-order comparison, unchanged):
    index_of = {str(item.get("id")): index for index, (_, item) in enumerate(items)}
    listed: List[int] = []
    for item_id in meta.get("layerOrder") or []:
        index = index_of.get(str(item_id))
        if index is not None and index not in listed:
            listed.append(index)
    rest = sorted((index for index in range(len(items)) if index not in listed), key=cmp_to_key(compare))
    return [items[index] for index in listed + rest]
```

The web side applies the identical rule (`web/src/editor/model.ts`):

```ts
export function layerSequence<T>(items: T[], idOf: (item: T) => string, rectOf: (item: T) => Rect, order?: string[]): T[] {
	if (!order?.length) return readingOrder(items, rectOf);
	const byId = new Map(items.map((item) => [idOf(item), item]));
	const listed = [...new Set(order)].filter((id) => byId.has(id)).map((id) => byId.get(id) as T);
	const seen = new Set(listed);
	return [...listed, ...readingOrder(items.filter((item) => !seen.has(item)), rectOf)];
}

/** ``keys`` (in their list order) moved to ``index`` of the list as it was before the move. */
export function movedKeys(keys: string[], moving: Set<string>, index: number): string[] {
	const kept = keys.filter((key) => !moving.has(key));
	const at = keys.slice(0, index).filter((key) => !moving.has(key)).length;
	return [...kept.slice(0, at), ...keys.filter((key) => moving.has(key)), ...kept.slice(at)];
}
```

plus `itemColumns` and `resultColumns(meta, layers)` (the explainer's list; the same rule as `output_columns`: each
layer's columns, a combined column where its first block is, a saved `columns` order first). `platform.ts`:
`CratorMeta.layerOrder?: string[]`.

`web/src/editor/DrawerEditor.tsx`: `layers` = `layerSequence([...], (item) => item.ref.id, (item) => item.rect,
document.crator.layerOrder)` (the items also carry `field` / `zone` for the explainer); `moveLayers(moving, index)`
(`movedKeys` → `update(meta => ({ ...meta without columns, layerOrder: ids }))`, toast when a saved order was
removed); `sortLayersByPage` (removes `layerOrder`); `layerReorder(key, index)` returns the row's drag props
(`onDragStart` picks the selection when the row is in it, `onDragOver` sets above/below from the pointer's half of the
row, `onDrop` → `moveLayers(…, index + (after ? 1 : 0))`); in the keyboard handler's `event.altKey` block, before the
align keys: Alt+ArrowUp → `moveLayers(moving, max(0, first - 1))`, Alt+ArrowDown → `moveLayers(moving, min(n, last + 2))`.
`readingOrder` is no longer imported there.

`web/src/ui/workspace.tsx` `LayerRow`: optional `reorder` prop (`onDragStart`, `onDragOver`, `onDrop`, `onDragEnd`,
`drop: "before" | "after" | null`, `dragging`). Only the handle is `draggable` (a click on the row still selects; a
drag cannot start by accident); it uses the row as the drag image (`setDragImage(row, 10, 17)`). CSS in
`workspace.css` (`.ws-layer-grip` shows on hover, `.ws-layer.drop-before/after` inset accent line, `.dragging` 50%).
New `web/src/editor/LayerColumns.tsx` (`LayerColumnsDialog`) and its CSS in `editor.css` (`.layer-columns…`).

### Guide

06-drawer "The layers list" (rewritten: page order, your order, saved order, the handle, Alt+Up/Down, the explainer,
two table rows) and the drawer shortcut table (Arrange); 11-shortcuts (drawer arrange table); 01 and 02 (the result
file columns: "in the order of the drawer's Layers list: top to bottom, or as arranged there by dragging; or the
order saved on the Results screen"); 03-results "Column order" (moving a layer drops a saved order).

### Verified

- `tests/test_column_order.py`: 4 new tests (arranged order sets the columns; missing items follow in page order and
  unknown/repeated ids are dropped on save; a non-list is refused; a saved Results order still wins). 12 passed.
- `web/tests/LayerOrder.test.ts` (new, run by `npm test` through `tests/run.mjs`): page order, arranged order with
  missing/unknown/repeated ids, `movedKeys` (single, several, Alt+Up/Down cases), `resultColumns` (page order,
  arranged, saved order, a combined column). 16 passed with the existing ones.
- Headless Edge against an isolated agent (a copy of the built-in olympiad template, which has a saved Results
  order): the note states it; the handle shows on hover; dragging the 4th row's handle to the top moves it and the
  toast says the saved order gave way; the note changes to "as you arranged it" with **Sort top to bottom**; the
  explainer lists `File` first, the moved layer's column second and the added columns last; Alt+Down / Alt+Up move
  the selected layer; Ctrl+S saves `layerOrder` in the same order as the list and `output_columns` of the saved file
  starts with the moved layer; **Sort top to bottom** restores page order, Ctrl+Z brings the arrangement back, and
  saving after **Sort top to bottom** removes `layerOrder`.

---

## 15. Results: review with Enter and the answer keys

### What the owner asked

"While on the results page when the first sheet is selected that has a problem Pressing enter on that sheet
automatically sends to the next problem and this happens until all of the problems on the sheet are solved and then
pressing Enter next will go to the next sheet. Also while selecting the right option from ABCD or 1234 pressing the
right letter on the keyboard will automatically send it to the next Problem."

### Behaviour

With a sheet open and the cursor not in a text box (on the page, in the sheet table or the open sheet's pane):

- **Enter**: the sheet's next problem, in the order of its **Needs review because** list (`groupIssues(issues, lead)`:
  the filtered kind first, then the most important kind; left to right, top to bottom). A problem put right drops out
  of the list; from a problem put right, Enter goes to the first problem still left (one that was skipped); with no
  problem left after the current one, Enter opens the next sheet (`go(1)`) and asks for the list again once the saves
  have landed (`queue.idle().then(refreshRows)`), so a sheet with nothing left leaves a filtered list. A sheet with
  no problem: Enter opens the next sheet. **Shift+Enter**: the problem before (never changes sheet).
- **An answer's key** (one character, any case: A-D, 1-4, T/F …; only on a bubble column whose options include it):
  sets that answer on the field shown (`saveSheet`), then shows the next problem in the list; on the last one it
  stays (Enter then moves on). On a question that takes several answers (`options.multi`) the key adds or removes
  that answer and does not move. A key that is not an answer of the field falls through to the existing shortcuts
  (J, K, V, X); when it is one (a class box with answers I, V, X), the answer wins.
- A sheet opens at the **first entry of that same list** (was: the first issue in record order, or the filtered kind
  first). Without this the first Enter could skip problems listed before the one shown (the owner's test sheet listed
  "More than one bubble marked: Q5" before "Unclear mark: Q2, Q9" but opened at Q2).
- Unchanged: in the value box Enter saves and moves to the next field (typing a whole sheet by hand), Esc undoes
  typing; Enter on any other focused button (top bar, a dialog, a menu) presses that button.

### Code (`web/src/pages/ResultsPage.tsx`)

```tsx
const sheetPaneRef = useRef<HTMLElement>(null);   // <section className="review-sheet-pane" ref={sheetPaneRef}>

const problemColumns = (sheet: SheetDetail): string[] =>
	sheet.verified ? [] : [...new Set(groupIssues(sheet.issues.filter((item) => item.col), lead).flatMap((group) => group.items.map((item) => item.col)))];
const currentColumn = (): string | null => {
	const columns = summary?.summary.columns ?? [];
	return selectedColumn && columns.includes(selectedColumn) ? selectedColumn : columns[0] ?? null;
};
const showColumn = (column: string) => {
	setSelectedColumn(column);
	setFocus({ column, nonce: Date.now() });
};
const stepProblem = (back: boolean) => {
	if (!detail) return;
	const problems = problemColumns(detail);
	const at = problems.indexOf(currentColumn() ?? "");
	const next = back ? (at > 0 ? problems[at - 1] : at < 0 ? problems[problems.length - 1] : undefined) : at >= 0 ? problems[at + 1] : problems[0];
	if (next) showColumn(next);
	else if (!back) {
		go(1);
		void queue.idle().then(refreshRows);
	}
};
const answerKey = (key: string): boolean => {
	if (!detail || !summary) return false;
	const column = currentColumn();
	const options = column ? columnOptions(summary.overlay, column) : null;
	const option = options?.values.find((value) => value.length === 1 && value.toUpperCase() === key.toUpperCase());
	if (!column || !options || !option) return false;
	const value = detail.values[column] ?? "";
	const next = options.multi ? toggleOption(option, options, parseMarked(value, options.values)) : option;
	if (next !== value) saveSheet(detail.i, { values: { [column]: next } });
	if (!options.multi) {
		const problems = problemColumns(detail);
		const at = problems.indexOf(column);
		if (at >= 0 && problems[at + 1]) showColumn(problems[at + 1]);
	}
	return true;
};
```

In the window `keydown` handler, after the existing typing / menu / modifier checks and before Escape:

```tsx
const reviewing = !target || target === document.body || inTable || Boolean(sheetPaneRef.current?.contains(target));
if (event.key === "Enter" && detail && reviewing) { event.preventDefault(); stepProblem(event.shiftKey); return; }
if (event.key.length === 1 && reviewing && answerKey(event.key)) { event.preventDefault(); return; }
```

(`preventDefault` also stops a focused reason button inside the pane from being pressed by the same Enter.) The sheet
load effect: `const firstIssue = groupIssues(sheet.issues.filter((item) => item.col), kind)[0]?.items[0];`. The
**Next field** button no longer shows Enter as its key (Enter is the value box's next field). The help line under the
editor names the new keys.

### Guide

03-results: "Opening a sheet from an issue filter" (first entry of the list; OK sheets, item 17), "When the list
changes under you", "Keyboard shortcuts" (three rows, note), new section **Review with the keyboard**
(`#results-keyboard-review`), "Review every flagged sheet" (step 3); 11-shortcuts "Results: reviewing sheets" (three rows).

### Verified

Headless Edge, a copy of a real batch with answer flags added on three sheets (local test data only): the flagged
sheet opens at Q5 (its list: Q5, Q2, Q9); Enter → Q2; "c" sets Q2 = C and shows Q9; Shift+Enter → Q5 (Q2 put right);
Enter → Q9; Enter → the next sheet at its problem Q1; "b" sets Q1 = B and stays; Enter → the next sheet at Q3; Enter
on the focused **Column order** button opens that dialog (not taken over); Enter in the value box moves to the next
field (Q4). No page errors.

---

## 16. The link button, and the other designs

### What the owner asked

"The link button is slightly offset, use vision if you want to, ensure all design are correct."

### Measured (headless Edge, 2x screenshots)

- Top bar (X, Y, W, link, H): 2 px each side, vertical centres equal: right as it was.
- Inspector (**Bubble width**, link, **Bubble height**): the link sat 4 px after the width box and 25.5 px before the
  height box (it was inside the width field's cell, against the box), about 11 px left of centre.

### Change

The width cell's `.linked-size` gets a second class, `with-link` (`Inspector.tsx`), and `editor.css`:

```css
@media (min-width: 901px) {
	.inspector .linked-size.with-link {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr);
		gap: 0;
	}

	.inspector .linked-size.with-link .link-toggle {
		justify-self: center;
		translate: calc(var(--s-4) / 2) 0;
	}
}
```

The link is centred in the rest of its cell and moved across by half the grid gap (`.grid-2` gap is `--s-4`), so it
sits midway between the two boxes whatever the panel's width (14.8 / 14.8 px). Below 901 px `.grid-2` is one column
and the link stays beside the width box.

A visual pass over every screen changed that day (drawer inspector and pop-up, Layers panel and explainer, Process
handwriting section and replace dialog, Results editor and Column order dialog, Settings) found one more: the
**Updates** toggle ("Let IT staff manage updates (turn off update checks)", `Updater.tsx`) and the **Usage statistics**
toggle (`Privacy.tsx`) were raw `<input type="checkbox" role="switch">` elements, shown as a plain browser checkbox.
They now use the app's `Switch` component (same label, state and `role="switch"`). Check whether the main CRATOR
has the same two raw inputs.

### Verified

Measured again after the change (14.8 / 14.8 px, centres equal); screenshots of each screen above looked at.

---

## 17. An OK sheet shows the whole page

### What the owner asked

"If i click on an ok, so it should reset the screen canvas to display the whole page and not the previous zoomed in
part, ONly in the ok sheets."

### Behaviour and code

`web/src/components/SheetViewer.tsx`: `ViewerFocus` gains a second form, `{ fit: true; nonce: number }`; the focus
effect calls `fit(true)` for it (otherwise zooms to the column, as before).
`ResultsPage.tsx`, the sheet load effect: `const ok = sheet.status === "ok";` a requested column (a value cell clicked
in the table) still zooms to it; otherwise a problem sheet zooms to its first problem (`firstIssue && !ok`), and an OK
sheet gets `setFocus({ fit: true, nonce: Date.now() })` (a sheet that is neither keeps the old `null`). The row's
`open` action also sends `{ fit: true }` when the row clicked is the OK sheet already open (so a second click shows
the whole page again). Problem sheets are unchanged.

### Verified

Headless Edge: a problem sheet zoomed to 222%; clicking an OK sheet's row shows 47%, the same as **Fit page**; zooming
in and clicking that row again → 47%; J to the next OK sheet → 47%; clicking a value cell of an OK sheet → zoomed to
that field.

---

## 18. A box drawn below its line is "unclear": blank boxes, offline and after the AI pass

### What the owner asked

"I put the box a little bit down so that i get all the characters like g and all. But ai treat this as unclear which
is not ideal" (the screenshot: the e-mail box of MBDL001, drawn from the printed box's top down past its bottom line).

### Diagnosis (the owner's run, no request sent)

- The run was read **offline** (`run.json` `handwriting.engine = "local"`; the box is set to AI, read offline), then
  the owner ran **Read with AI** on the unsure sheets (`handwriting.ai-unsure.result.json`: 2,683 sheets, 3,851 boxes
  replaced). Afterwards 1,671 of 1,802 blank e-mail boxes and 1,452 of 2,266 blank WhatsApp boxes were still unclear.
- Offline: the box is 481 x 65 page px; the printed box occupies rows 6-41. `_ink_analysis` ignores vertical printed
  lines only when they run 85% of the zone's height (55 px); the printed box's sides (35 px) therefore counted as
  ink. The recogniser read nothing, and `low = inked and not text` flagged the blank box.
- After the AI pass: `_run_ai_unsure_extraction` replaced only boxes AI returned text for ("an empty answer keeps the
  offline reading and its flag"). AI answered blank boxes with an empty string (the blank-box rule of item 5), so their
  offline flag stayed: the owner saw it as "AI treats it as unclear".

### Change 1: the offline reader (`src/generic/handwriting_local.py`)

Only the "ink, no text" case changes, and only when the "ink" is a printed box's own frame. Locating and reading
writing is untouched (a first attempt that also used the box's sides to locate the writing changed 1,131 written
values on MBDL001, some for the worse: rejected).

- `_box_sides(sens, hl)`: the upright sides of a printed box shorter than the zone. A box = two horizontal printed
  lines (`hl`, as in `_ink_analysis`) that each run over 80% of the zone's width and start and end within
  `max(6, 2% of width)` of each other; a side = an upright run over 85% of the way between them
  (`MORPH_OPEN` with `borderType=BORDER_CONSTANT, borderValue=0`, so a stroke standing on the bottom line must itself
  reach up; the default border counts the outside as ink), only within 4 px of the lines' ends. (A first version
  without the 80%/ends conditions took the bars and strokes of a written "III" in a class box for a box: rejected.)
- `box_interior_ink(gray)`: ink inside that box, `{"total", "largest"}` in pixels, at a finer threshold than the
  reader's own (`paper - max(15, 0.15 * contrast)`; the reader's `0.25 * contrast` is pushed down by the dark printed
  lines, and faint pencil fell below it), with the printed lines, sides and full-height scanner streaks (vertical runs
  over 85% of the zone at the fine threshold) and a 5 x 5 halo left out. None when there is no such box.
- `empty_box(gray, scale)`: `total <= EMPTY_BOX_INK * scale²` and `largest <= EMPTY_BOX_SPECK * scale²`
  (`EMPTY_BOX_INK = 20`, `EMPTY_BOX_SPECK = 10` page pixels).
- `LocalTextReader.read(crops, charsets, scales=None)`: after recognition,
  `if inked[i] and not raw and empty_box(crop, scale): inked[i] = crossed[i] = False` (blank, not low, not crossed).
  `raw` is the recogniser's text before post-fixes: anything read keeps the old behaviour.
- `scales[i]` = crop pixels per page pixel (`crop.shape[1] / rect width`): crops are cut at the scan's resolution
  (EBSR125 is scanned at 1648 px wide against 1240-px templates). `src/generic/handwriting.py` `crop_scales(crops,
  rects)`, passed by `LocalZoneReader.submit` → `_local_read(crops, charsets, scales)`; `src/generic/review.py`
  `_read_offline_handwriting` (template test) passes them too.

Thresholds measured on the owner's MBDL001 (9,650 boxes with a printed box; real data, nothing kept): blank boxes
hold a median 7 px inside the box; the least ink in a box with writing or a stray pen mark was a single 17-px stroke
(hence the speck limit as well as the total), faint written words 27 px and more at the reader's threshold (well above
at the finer one). The tail of a letter from the line above that reaches into the box is ink inside the box and keeps
the flag; one that only touches the box's top line does not.

### Change 2: the after-batch AI pass (`src/generic/handwriting.py` `_run_ai_unsure_extraction.work`)

```python
replaced = [column for column in replace if str(values.get(column) or "").strip()]
offline = row.get("values") or {}
emptied = [
    column for column in replace
    if column not in replaced and column not in uncertain and column not in boxed
    and not str(offline.get(column) or "").strip()
]
for column in replaced:
    row.setdefault("values", {})[column] = values[column]
for column in emptied:
    row.setdefault("values", {})[column] = ""
resolved = replaced + emptied
row["aiBoxed"] = sorted(set(row.get("aiBoxed") or []) | (set(replaced) & boxed.keys()))
old_uncertain = [column for column in row.get("uncertain") or [] if column not in resolved]
row["uncertain"] = old_uncertain + [column for column in replaced if column in uncertain]
row["crossed"] = [column for column in row.get("crossed") or [] if column not in resolved]
return row, True, len(resolved), boxes_read
```

An empty answer AI is sure of (not in `uncertain_fields`) clears the flag only where the offline reading is empty too;
a box the offline reader read text in keeps its reading and flag (as before), and so does a boxed (ICR) field, whose
empty normalised answer can mean "did not fit the field". Such boxes count in `boxesReplaced`. The Results
confirmation says it: "…a box AI finds empty, where nothing was read offline either, is left blank and no longer flagged."

### Guide

06-drawer "Handwriting zones" (tip: draw the zone taller for the tails of g and y; an empty printed box is still
blank); 03-results "Read only unsure handwriting with AI" (steps 2 and the last paragraph); 12-troubleshooting
"Many sheets are under Unclear handwriting" (the offline bullet).

### Verified

- `tests/test_handwriting_empty_box.py` (new, 11 tests, synthetic crops): the sides of a shorter box used to read as
  ink; an empty box with dust, a tail above it and a mark below it is blank; faint written text inside keeps the flag
  even when nothing is read; a single short stroke keeps it; anything read keeps the old result; a tail reaching into
  the box keeps it; a written "III" with bars is not a box (and inside a printed box it is not empty); a zone that is
  the box reads as before; the dust allowed follows the scan's resolution.
- `tests/test_ai_unsure.py`: 2 new tests (AI sure the box is empty and nothing read offline → blank, unflagged,
  counted; AI unsure → the flag stays) beside the existing "keeps the offline value when the AI reads nothing".
- The owner's four real batches, every offline box read before and after (local only): MBDL001 (24,534 boxes): 2,146
  blank boxes no longer flagged, no other box changed; EBSR002 with "Testing it now": 42 blank boxes no longer
  flagged; EBSR002 with "EBSR0021278" and the EBSR125/RBSR018 batch: nothing changed. Every box made blank was
  checked by eye in samples (40 spread through, the 20 with the most ink): all empty (marks outside the box, scanner
  streaks, print showing through from the back).
- 158 handwriting tests passed (`test_handwriting_*`, `test_ai_unsure`, `test_icr_*`).

---

## 19. A dash for "none" reads as "-"; AI's sure blank clears a mark read offline

### What the owner asked

After testing items 13-18 on MBDL001 (offline, then **Read with AI** on the unsure sheets): an empty e-mail box
still "unclear" (read as `i`), "section can be -, But is saying unclear", and "Some people put - in the handwriting
and its coming in needs attention, so we can tell the ai that also, no need to flag".

### Diagnosis (his run, read locally)

- Items 13-18 worked: unclear e-mail boxes 2,437 → 102, WhatsApp 1,778 → 75 (after his AI pass).
- **Section**: the sheets are pre-printed (school, name, class, section); a sheet without a section has a printed
  `-` (a solid 12-13 x 7 px bar). The offline reader read it as `I`, `=`, `-`, `1`, `m` or `a`, always with a very low
  confidence (0.0-0.25): 285 boxes flagged.
- **WhatsApp / e-mail**: students drew a dash or a line in an empty box; read `_`, `1`, `-` or nothing, flagged (92).
- **The e-mail box of the screenshot**: empty, but print showing through from the back of the sheet leaves 80 px of
  faint ink inside the box (largest piece 32 px); real faint writing ("A…", MBDL0010751) measures 104 / 26. They
  cannot be told apart offline, so offline it stays flagged. The AI pass kept it too, because its offline reading
  was `i` (not empty) and item 18 cleared only boxes read as empty offline.

### Change 1: a lone dash reads as "-" (`src/generic/handwriting_local.py`)

`lone_dash(gray, scale)`; in `LocalTextReader.read`, for a box with ink: `dashes[i] = lone_dash(crop, scale)`; a
dash box skips recognition and gives `{"text": "-", "conf": 1.0, "low": False, "blank": False, "crossed": False}`.
A dash is:

1. exactly one good ink piece (`_ink_analysis`; a printed box's own sides, `_box_sides`, left out);
2. clear of the zone's edges (more than 2 px), and when the zone shows a printed box, inside it and at least
   `DASH_CLEAR` = 5 page px from its top and bottom lines (the loop of a g from the line above, cut off by the top
   line, is not a dash);
3. lower than `DASH_HEIGHT` = 0.45 of the box, at least `DASH_LENGTH` = 8 page px long (dust is not a dash);
4. one stroke: one run of ink in at least 95% of its columns (o, c, e, a have two), longer than 1.5 x its median
   thickness, and of even thickness away from its tapered ends (the middle 80% of the columns: longest run at most
   2 x the shortest + 2 px; m, n, u, h alternate 3 and 10 px), flat (`DASH_SLOPE` 0.5, its middle within `DASH_RISE`
   0.25 of its length from a straight line);
5. **nothing else** (`_nothing_else`): at the finer threshold of `box_interior_ink`, with printed rules, a 5 x 5 halo,
   the dash itself and scanner streaks left out, the rest of the box holds no more than an empty box may
   (`EMPTY_BOX_INK` / `EMPTY_BOX_SPECK`, scaled). Streaks here are vertical runs over the **whole** zone (`H - 3`): a
   written "1" standing from a small box's top line to its bottom line is writing (a class box "10" whose 1 and the
   sides of its 0 were faint, and whose only dark ink was a fragment of the 0, passed for a dash before this).

Every rule above came from a box on the owner's batches that a looser rule got wrong (the faint mobile number and
faint e-mail beside a stroke; marks at the zone's edge and below the box; loops through the top line; "10"; "m").
The value is `-` for every kind of text (it means "none" whatever the box asks for).

### Change 2: the AI prompt and the AI pass (`src/generic/handwriting.py`)

- A rule after the blank-box rule: "A zone holding only a dash or a line drawn to mean "none" (-, _, a long or wavy
  line) is a normal answer too: return "-" for its keys and do not list them in "uncertain_fields"." (No request was
  sent to test it: the owner's run is the test.)
- `_run_ai_unsure_extraction`: an empty answer AI is sure of now clears the flag when the offline reading is at most
  `AI_BLANK_OVER` = 2 characters (`len(offline value.strip()) <= AI_BLANK_OVER`; was: empty). A longer offline
  reading keeps its value and flag. The Results confirmation and the Guide say "where nothing (or only a mark) was
  read offline".

### Guide

06-drawer "Handwriting zones" (the AI rules sentence; a paragraph on dashes after the tip); 03-results "Read only
unsure handwriting with AI" (step 2, last paragraph); 12-troubleshooting (the offline bullet).

### Verified

- `tests/test_handwriting_dash.py` (new, 7 tests, synthetic crops of each case above: printed and hand-drawn dashes,
  a long slanting and a wavy line read as dashes; I, o, m, n, u, A and a slash, a class "10" with a faint 1, a stroke
  beside faint writing, marks below the box / through its top line / at the zone's edge, dust and two strokes are
  not); `tests/test_ai_instructions.py` (the dash rule in both prompts); `tests/test_ai_unsure.py` (AI's sure blank
  clears an offline "i"; a real reading keeps its flag). 175 handwriting tests passed.
- The owner's batches, the committed reader against the new one, every offline box: MBDL001 376 boxes read as a
  dash, each one flagged before (Section 285, WhatsApp 74, e-mail 17); all 91 WhatsApp/e-mail ones looked at and a
  spread of the Section ones: all dashes or lines for "none". EBSR002 (two templates) and EBSR125/RBSR018: none.

---

## 20. "Possibly crossed out" flags in the same order every time

### Found

The pre-signing check of the SilverZone 2.3.0 build read the owner's MBDL001 (2,727 sheets, handwriting offline)
through the packaged app and through the source, and compared every cell: all equal except 45 `Review Notes` cells,
which held the same notes in a different order, always among the "possibly crossed out or overwritten" ones, e.g.
`Email_ID: possibly crossed out or overwritten; Participant_Name: ...` against `Participant_Name: ...; Email_ID: ...`.

### Cause and change (`src/generic/runstore.py` `load_run`)

The handwriting layer's crossed-out columns were put in a `set` and the `hw_crossed` issues added in the set's order.
Python randomises string hashing per process, so every process that loads the batch (the agent after a restart, the
export, the packaged app) can order those issues differently: the Review Notes, the flags listed on Results and the
order Enter steps through them (item 15) changed from one load to the next. Keep the reader's order:

```python
            # In the reader's order: a set's order changes from one process to the next, and so would the
            # flags and the Review Notes of the same batch.
            crossed = list(dict.fromkeys(written.get("crossed") or []))
```

(`column not in crossed` in the `uncertain` loop just above works the same on the list.) Nothing else in
`src/generic`, `src/scoring` or `agent/api.py` writes output in a set's order (checked with an AST scan for loops
over a name assigned a set).

### Verified

`tests/test_runstore.py::test_crossed_flags_keep_the_readers_order` (six crossed columns, two also uncertain): fails
on the old code under `PYTHONHASHSEED` 1, 2 and 3, passes with the change.

---

## 21. "Flag for review" on a bubble block (a paper type the barcode also gives)

### What the owner asked

4 November 2026, after his MBDL001 run: "Is it possible to ignore some of the multiple marked values, like test paper
types and all because the barcode also has this?" (the TEST PAPER TYPE block: two columns of A/B/C, the left one with
B and C filled). He chose a per-block switch ("Q3 a") over deleting the block.

### Why

On MBDL001 (2,727 sheets) the paper type sent sheets to review that nothing else did: 26 of the 46 left with the
SilverZone Intelligence on (20 unclear marks, 6 double marks), 15 in the standard reading. The barcode holds the same
paper type (`00BB`) and was read on 2,706 sheets. Handwriting boxes already have "Flag unclear handwriting for review";
bubble blocks had no way to be read without being flagged.

### Change

- Template model (`src/generic/fields.py`): a bubble field may hold `"flagUnclear": false`; `normalize_field` stores
  it only when off (after `_normalize_locked(field)`):

  ```python
      # Unclear, light and double marks are flagged for review unless the author turns it off
      # (the bubbles are still read and written; owner, 4 November 2026). Stored only when off.
      if field.get("flagUnclear") is False:
          field["flagUnclear"] = False
      else:
          field.pop("flagUnclear", None)
  ```

  and the module docstring's bubble-field example lists it.
- Review issues (`src/generic/assemble.py`): a helper

  ```python
  def flags_marks(field: Dict[str, Any]) -> bool:
      return field.get("flagUnclear") is not False
  ```

  In `_assemble_joined` the `multi`, `low_conf`, `light_mark` and `centre_mark` issues are added only when
  `flags_marks(field)`; `incomplete` (an empty column inside a number), `invalid` (Expected format) and `blank`
  (Flag when left blank) are unchanged. In `assemble_values`, per label of a non-joined field, with the flag off only
  a required blank is checked:

  ```python
          flagged = flags_marks(field)
          for label in engine_labels(field):
              ...
              if not flagged:  # (SilverZone: "if decided or not flagged:")
                  if marked == 0 and field.get("required"):
                      issues.append(issue(label, "blank"))
                  continue
  ```

  The value is written as before (`AB` for two marks; `*` in a combined code, `*B`). Same rule as ICR boxes with
  "Flag unclear handwriting" off: what the author asked for explicitly (blank, format) is still checked.
- Drawer (`web/src/editor/Inspector.tsx`, the block's options under **Flag when left blank**):

  ```tsx
  <span data-tip="Flag for review" data-tip-desc="Off: this block is still read and written to the result files, but an unclear, light or double mark in it never sends a sheet to review. Flag when left blank and the expected format still apply.">
      <BubbleCheck square checked={field.flagUnclear !== false} onChange={(on) => onChange({ flagUnclear: on ? undefined : false })} label={joined || !field.multi ? "Flag unclear or double marks for review" : "Flag unclear marks for review"} disabled={readOnly} />
  </span>
  ```

  `fieldDefaultsPatch` gets `flagUnclear: undefined, // flagged by default` (so **Use defaults** turns it back on and
  `fieldIsDefault` sees an off box); `BubbleField` in `web/src/api/platform.ts` gets `flagUnclear?: boolean`.
- Designer templates do not have the box (their blocks are compiled from the design; flagged as before).

### Guide

06-drawer "Several marks and blank answers" (a bullet for the box, keywords), the Second mark section's Decide note
(SilverZone only), the Use defaults table (Field row); 12-troubleshooting (a bullet under unclear marks);
13-reference (`multi` and `low_conf` rows: "Not raised in a block whose **Flag unclear or double marks for review**
is off").

### Verified

`tests/test_field_review_flag.py` (new, 5 tests: stored only when off; questions with the box off read `AB` and the
unclear and light marks without a flag, a required blank still flagged; a two-column paper type gives `*B` / `BB`
without `multi` / `low_conf`; a roll number keeps `incomplete` and `invalid`; the default of item 22). MBDL001,
recomputed from the stored reads of the run (no image read; the reconstruction matched the stored issues on 2,726 of
2,727 sheets): with the box off on Paper_Type, sheets to review 579 → 564 in the standard reading (sensitivity 8) and
706 → 684 at sensitivity 10.

---

## 22. (Withdrawn the same day) Unclear-mark sensitivity 10: do not port

The owner asked for 10 in the morning of 4 November 2026 (the light second marks of MBDL0010011 sat 8.0-8.4 from the
line). Tested that evening it flagged blank questions on lightly marked sheets: 318 on MBDL001 (19 at 8), every one
with bubbles at most 8.6 grey levels apart, nothing in them; and 474 more light but clear answers. The default is 8
again (owner: "yes"). What MBDL0010011 needed is items 24 and 25 (and, in the SilverZone edition, the faint-mark flag
of its Decide reading). Keep 8. The one part worth porting: `src/generic/review.py` (the test endpoint's report) uses
`DEFAULT_LOW_CONFIDENCE_MARGIN` instead of a literal `8.0`.

---

## 23. Light marks and Unclear-mark sensitivity: plain words

### What the owner asked

4 November 2026: "Why do we even have the unclear mark sensitivity, its confusing, if we have the light marks control
then why?", then, after the difference was explained, "Keep it with more clear wording, its still confusing." Both stay;
only the words change.

### Change (the same strings everywhere they are shown)

- **Light marks** (`web/src/components/ReadingSettings.tsx`, the help under the label), was "How light a mark can be
  and still count.":

  > How faint a mark can be and still count. It only fills in blank answers.

- **Unclear-mark sensitivity**, was "How often unsure answers are shown to you. Higher means more to check.": one
  constant, `UNCLEAR_MARK_HELP` in `web/src/components/ReadingSettings.tsx`, used by the drawer's field help
  (`Inspector.tsx`, followed by `Default ${TEMPLATE_DEFAULTS.lowConfidenceMargin}.`) and the test window's tooltip
  (`TestDialog.tsx`, followed by `Default ${DEFAULT_UNCLEAR_SENSITIVITY}.`):

  > Asks you to check a mark that is almost on the line between filled and empty. It never changes an answer. Higher
  > means more to check.

- Guide: the same quotes in 02-process, 05-templates and 06-drawer, and after the drawer's table that compares the two
  settings one line: "In short: **Light marks** is how faint a mark CRATOR can still see; **Unclear-mark
  sensitivity** is how quickly it asks you when it is not sure."

### Verified

Guide check clean; `tsc` clean; web tests.

---

## 24. Read inside the printed circle (drawer templates)

### What the owner asked

4 November 2026, after light second marks were missed and blank questions flagged on his pencil batch MBDL001:
"maybe all this is because our circles in templates are too big? this is what causing the software to think that a
student hasn't filled the whole circle", then "I think we need to fix the bubble size no matter the testing required".

### Measured (his four batches, read only)

- The drawer's reading box is 1.38-1.44x the printed circle (auto-detect's `BOX_MARGIN` 0.22 gives 1.44): the circle
  is 41-48% of the box, so a full fill moves the box mean by less than half of its darkness. The printed line sits at
  0.30-0.32 of the box (radial profile of each block's cleaner bubbles, every page), centred within 1.5 px (90%).
- On a disc of 0.29-0.30 of the box the distance from the line is about 2.9x the box's (MBDL 2.89, EBSR002 2.96,
  p25-p75 2.63-3.19): median one-answer question 27 → 77, blank 25 → 70 (MBDL); blank questions within 10 of the
  line 397 → 18 (MBDL), 47 → 0 (EBSR002).
- **Do not shrink the boxes instead**: a 41 px box (same centres) also helped the flags but changed ~100 answers both
  ways, and anything whose geometry is relative to the box (the SilverZone Decide policy) read dozens of answers blank.

### Change

- `src/engine/settings.py`: `DEFAULTS["reading"] = {"DISC": 0.0}`, `LIMITS["reading"] = {"DISC": ("number", 0, 0.5)}`.
- `src/generic/runner.py` `build_tuning_config`: `config.reading = {"DISC": DRAWER_DISC if meta.get("source") == "drawer"
  else 0.0}` with `DRAWER_DISC = 0.30` (designer boxes are the circle itself; legacy templates keep their box).
- `src/engine/marks.py`: the disc's mean, summed from the page's integral image (`totals`, already computed)
  as rectangles of disc rows sharing one span, which is exactly the mean of the disc mask's pixels:

  ```python
  DISC_MARGIN_SCALE = 2.9  # disc distances are this much larger than box ones; margins are reported divided by it

  def _disc_mask(size, share):
      width, height = int(size[0]), int(size[1])
      yy, xx = np.ogrid[:height, :width]
      return ((xx + 0.5 - width / 2) / (share * width)) ** 2 + ((yy + 0.5 - height / 2) / (share * height)) ** 2 <= 1

  @lru_cache(maxsize=64)
  def _disc_spans(width, height, share):  # (first row, last row + 1, first column, last column + 1) per rectangle
      disc = _disc_mask((width, height), share)
      lines = np.flatnonzero(disc.any(axis=1))
      starts = disc[lines].argmax(axis=1)
      ends = width - disc[lines][:, ::-1].argmax(axis=1)
      breaks = np.flatnonzero((np.diff(starts) != 0) | (np.diff(ends) != 0) | (np.diff(lines) != 1)) + 1
      first, last = np.concatenate(([0], breaks)), np.concatenate((breaks, [len(lines)]))
      return lines[first], lines[last - 1] + 1, starts[first], ends[first], int(np.count_nonzero(disc))

  def _disc_means(totals, xs, ys, size, share, box_means):  # a box past the page keeps its box mean
      ...
      sums = (totals[bottom, right] - totals[top, right] - totals[bottom, left] + totals[top, left]).sum(axis=1)
      means[inside] = sums / count
  ```

  In `read_marks`: `disc_share = settings.reading.DISC` only for Second mark `strong` (and the SilverZone's `decide`);
  Ignore it and Always flag keep the box (their rules compare box values). Per block, beside `averages` (box, still
  used by the ring search, the column references and the centre-ink and Light marks looks), keep `read_values` (the
  disc's means). Compute `read_spreads` (per group of equally long rows, one `np.std(axis=1)`), `read_uniform` and
  `read_page` from them as `spreads`, `uniform_below` and `page_value` are from the box, and in the question loop take
  `values`, the threshold, `dark_marks` and the margin from the disc; `margin /= DISC_MARGIN_SCALE`.
- **The guard: nothing the box counted is dropped silently.** Also compute the box's own threshold and marks per
  question (`box_marks`); when the disc finds a mark and the box's darkness finds none, the box's reading is its
  centre-ink look, else its Light marks look. After the final marks:

  ```python
  if disc_share and any(box and not mark for box, mark in zip(box_marks, marks)):
      unsure = True  # a loop or ring on the printed line, ink beside the circle: the question is unclear
  ```

  (the centre-ink look becomes a small function `ink_look()` used by both paths). Without it, a row whose loops sit
  on the printed line (read by the box's centre-ink look) lost them silently.

### Guide

06-drawer: the auto-detect paragraph (the darkness is read on the circle, a fill stands out about three times as
clearly) and the Geometry table's **Bubble width/height** row (the box is about 1.4x the printed circle).

### Verified

`tests/test_circle_reading.py` (the setting per template source; the disc means equal the mask's mean for six box
sizes and four discs; a light-pencil sheet with no unclear blank question). The owner's templates set to **Flag if
strong**, old against new, every changed answer looked at or sampled: MBDL001 642 → 633 sheets to review (Light
mark flags 389 → 102: the disc reads those marks itself), 228 answers changed, all flagged except 4 Paper_Type
columns (the owner turned its flag off) and 1 clearly filled Absent bubble now read (before: blank); EBSR002
276 → 282, 46 changed, all flagged. The disc ignores a smudge or blot beside the circle, a crossed-out circle, a
drawn ring, erasure ghosts and a written word spilling into a box; loops on the printed line are flagged by the
guard. Speed: the same per sheet on one thread (66.5 / 66.6 ms); a 12-process batch +4% (MBDL001 14.14 → 14.74 s).

---

## 25. A blank question whose bubbles are alike is never "unclear"

### Found

MBDL0010013 (light pencil: fills 13-33 grey levels below paper): the page's line sat near the paper, and every
blank question came within the sensitivity. On the owner's four batches every blank question flagged "Unclear mark"
had bubbles at most 8.6 grey levels apart (median 4-5): nothing in them.

### Change

`src/engine/marks.py` `BLANK_ALIKE = 10.0`; at the end of the question loop, for the ordinary reading:

```python
alike = len(row) > 1 and not any(marks) and float(np.ptp(averages)) < BLANK_ALIKE  # box means
...
field_stats[label] = ordinary + ((False, True) if alike else ())  # the 8th value; 7th: "decided"
```

`src/generic/assemble.py` `_stat` returns an 8th value `alike`; `low_conf` (and a joined code's `unclear`) is raised
only when `not alike`.

### Verified

`tests/test_circle_reading.py::test_alike_blank_questions_are_never_unclear` and the light-pencil sheet test; the four
batches: blank questions flagged unclear 19 / 0 / 0 / 0 at sensitivity 8 → 0 everywhere.

---

## 26. Results lists every sheet (no more "Showing the first 400")

### What the owner asked

"The list shows, showing 400 of the rest. Why? We are a program on the computer, will it cause the computer lag to
show the whole? what if we dynamically load? How does windows do it without hanging?" — "Yes build it".

### Behaviour

- The table asks the agent for the first 400 rows, shows them, then fetches the rest in blocks of 2,000 (the agent's
  cap) behind them. A line below the table says *Loading the list: 400 of 2,727 sheets…*; if a block fails, *Showing
  400 of 2,727 sheets: the rest could not be loaded. Change the filter or search to load the list again.*
- The same list read again (after an edit, a bulk action) is fetched whole and swapped in at once, so the table
  never shrinks to 400 and jumps; a new filter or search shows its first rows at once.
- Lists over 300 rows draw only the rows in view plus 15 either side; a spacer row above and one below stand in for
  the others, so the scroll bar is the size of the whole list (as Explorer's details view). Lists up to 300 rows are
  drawn whole, exactly as before.
- J/K reveal the next row by arithmetic (the row may not be drawn yet); select-all, ticks and Shift ranges work on the
  whole list, as `rows` now holds every sheet.

### Code (web)

- New `web/src/lib/virtualRows.ts`: `VIRTUAL_FROM = 300`, `ROW_HEIGHT = 36`, `OVERSCAN = 15`; `rowWindow(count,
  scrollTop, view, height)` → `{first, last, before, after}`; `revealTop(index, scrollTop, view, head, height)`
  (nearest scroll that shows the row below the sticky header, or null); `longestValues(rows, columns)`.
- `ResultsPage.tsx` `loadRows`: `FIRST_ROWS = 400`, `MORE_ROWS = 2000`; `listedKey` (JSON of filter and search) tells a
  new list from the same list read again; rows already listed are skipped when a block overlaps (an edit moved a
  sheet between two requests); `keepOpen` keeps the open sheet, and only moves the selection once the list is complete.
- Rendering: `virtual = rows.length > VIRTUAL_FROM`; `view` (scrollTop, clientHeight) read in a `requestAnimationFrame`
  on scroll and by a `ResizeObserver`; `rowHeight` and `headHeight` measured from the drawn rows after every render,
  every scroll frame and when `document.fonts.ready` resolves (threshold 0.01 px).
- **Rows must have one exact height.** `.grid-table.virtual tbody tr[data-sheet] { height: 36px }`. Without it the first
  measure (34.05 px, before the web font loaded) stayed while rows became 34.34 px: 0.3 px a row put the drawn rows 800
  px away from the view by row 2,700 (the bottom showed a blank spacer).
- **Column widths:** invisible sizer rows (`tr.sizer { visibility: collapse }`, `SheetTableRow` with `sizer`: no
  `data-sheet`, `aria-hidden`) hold each column's longest value (`longestValues`; the cells use a fixed-width font, so the
  longest is the widest) and one row per kind of status (verified, badge, the longest reason per status), so the
  auto table layout gives the widths of the whole list whichever rows are drawn.
- `tbody`: sizer rows, a `tr.spacer` of `before` px, `rows.slice(first, last)`, a `tr.spacer` of `after` px (`.spacer
  td`: no padding, border, background or pointer events). `.review-table` gets `aria-rowcount`.

### Guide

Results: "Long lists" (was "Showing the first 400 sheets", same anchor `results-table-limit`).

### Verified

`web/tests/VirtualRows.test.ts` (window at the top, middle and bottom, spacers add up to the whole list, tiny lists,
reveal above/below/in view, longest values). Headless Edge on a 2,727-sheet batch: first rows 0.3 s, all 0.6 s, 36 rows
drawn, the widths of 69 columns the same at the top, middle and bottom, the last sheet reached and in view, no blank
spacer in view, K 40 up / J 60 down keep the open row in view, select all = "2,727 selected" and rows drawn later
are ticked, 60 scroll steps in about 2 s.

---

## 27. Kind of text and the e-mail / mobile check

### What the owner asked

Students write the e-mail address past its box ("@gmail doesn't come in the box"), so the offline reader reads part of
it, confidently, and it goes out wrong. He chose a format check that "comes with" the kind of text chosen for the box,
a mobile number of 10 digits "can be 12 also, people could write 91", and for the main CRATOR: "put the format check
in that too if the user wants (selectable, i don't want the user getting loads of flags if they don't want it) better
yet, ask if they wanna flag on this or not."

### Behaviour

- **Kind of text** on every handwriting box, for a box set to AI too (it sets how Offline only reads the box, and the
  check): Name (letters), **Mobile number** (new; read as digits), Number (digits), E-mail address, Letters and digits,
  Any text. The drawer shows it under **Read with** for one value, under each value for several; the designer on the
  Data tab for both engines.
- For E-mail address and Mobile number a check box: **Flag a value that is not an e-mail address** / **…not a mobile
  number**. **In the main CRATOR it is offered, not ticked:** choosing the kind shows the check box unticked, worded as
  the question the owner asked for, for example "Flag readings that are not an e-mail address?", with its help line;
  the user ticks it. (SilverZone ticks it with the kind.) Code difference: `kindPatch` returns `check: undefined` for
  every kind, and the label gets the question form.
- Forms (`src/generic/value_checks.py`): an e-mail address is `name@domain.tld` (spaces ignored, no `..`, the name not
  starting or ending with `.`); a mobile number is 10 digits starting 6-9 (a `+` written before them too), 12 with
  `91` in front (`+91` too), or 11 with a `0` in front; spaces, dashes and brackets between digits ignored. A blank,
  a dash and NA / N/A / NIL / NONE / NO / NOT APPLICABLE are never flagged.
- A value not in its form gets the issue `hw_format`, message "Not an e-mail address: <reading>" / "Not a mobile
  number: <reading>". Results: filter **Not an e-mail or mobile**; the reason shows the form and the reading.
- `hw_format` counts as unsure for the paid AI pass (`handwriting_plan.unsure_columns`), manual and after the batch;
  after AI the check runs on AI's answer: still not in its form, still flagged.

### Code

- `src/generic/fields.py`: `LOCAL_TEXT_CHARSETS` gains `"mobile"`; `CHECKED_KINDS = ("email", "mobile")`;
  `normalize_zone`: an offline zone always has `charset`; a zone set to AI keeps a valid `charset` (an unknown one is
  dropped, never refused: AI boxes were not checked before); `check` stored only when true and the kind has a form
  (`_normalize_check`); an output with its own `charset` has its own `check`. New `value_kind`, `value_checked`,
  `checked_columns(meta) -> {column: kind}`; `local_text_targets` uses `value_kind`.
- `src/generic/value_checks.py` (new, standard library): `says_none`, `is_email`, `is_mobile`, `form_problem(kind,
  value)`, `form_issues(values, checks)`.
- `src/generic/runstore.py`: `_Handwriting.checks = checked_columns(meta)` in `_base_layer`; in `load_run`, after the
  handwriting flags and **before** corrections (a corrected column loses its issues there; verified clears all):
  `sheet["issues"].extend(form_issues(sheet["values"], handwriting.checks))`.
- `src/generic/review.py` `read_test_handwriting`: the same for the drawer's test records that were read.
- `src/generic/handwriting_plan.py` `unsure_columns`: handwriting codes `{"icr_low", "hw_crossed", "hw_format"}`.
- `src/generic/handwriting_local.py`: `CHARSETS` gains `"mobile"`; `_charset_table` and `postfix` treat it as digits.
- `src/generic/assemble.py` `ISSUE_TEXT["hw_format"]`.
- Designer: `src/design/model.py` `TEXT_KINDS` gains `"mobile"` (note: this file is CRLF in the SilverZone repo),
  `CHECKED_KINDS`, element `check` stored only when on; `layout.py` passes `check`; `compile.py` writes `charset` for a
  box set to AI when it is not `"text"`, and `check`.
- Web: `web/src/lib/textKinds.ts` (`TEXT_KINDS`, `CHECKED_KINDS` with label and help, `hasForm`, `kindPatch`,
  `guessTextKind`: mobile/phone → mobile); `editor/Inspector.tsx` `TextKindField`; `designer/Inspector.tsx`;
  `ResultsPage.tsx` filter `hw_format`, `ISSUE_KINDS.hw_format`, `issueKind` names the form from the message; the
  Read-with-AI strip and confirmation mention values not in their form.

### Guide

Drawer: "Kind of text and the e-mail and mobile check" (`drawer-kind-check`); Results filters and "Read only unsure
handwriting with AI"; reference issue codes (`hw_format`, and the missing `hw_crossed` row); designer Data tab;
troubleshooting tip.

### Verified

`tests/test_value_checks.py`; on the owner's MBDL001 (2,727 sheets, offline): 242 of 2,418 mobiles and 289 of 1,685
addresses not in their form, 93 and 34 of them confident readings that went out unflagged before; every class of flag
looked at by eye, no false flag found (a wrong letter inside a well-formed address cannot be caught).

---

## 28. Several values in one box: a box for each value

### What the owner asked

Read the contact band (parent's name, mobile, e-mail, WhatsApp name) offline first, "because it saves cost", and send
to AI only what the offline reader cannot read; AI must see the e-mail's continuation below its box.

### Behaviour

- In a box set to AI that holds several values, each value can have its own box (`outputs[].rect`, inside the zone)
  and its own kind of text and check. With a box for every value the zone counts as readable offline: Offline only and
  "Send unsure sheets to AI" read each value's box offline; AI (as set in the template, or for the unsure values) reads
  the whole zone, so it sees writing past a value's box. Without a box for every value nothing changes (only AI).
- Drawer: under each value **No box of its own yet** / **Has its own box**, **Draw its box** / **Redraw box**, bin
  **Remove its box**. Drawing: the options bar shows **Box of <value>**; a press over the zone draws instead of moving it
  (`drawOver` on the canvas, as Alt); the box is clipped to the zone; one box per click; Esc stops. Value boxes are drawn
  dashed with their names; moving the zone (drag, nudge, X/Y in the panel, duplicate) moves them; resizing the zone
  never makes it smaller than them. The note under the values counts the boxes. Removing values down to one moves that
  value's kind and check to the zone.
- The template refuses a value box outside its zone: "The box of '…' must lie inside the zone '…'".

### Code

- `fields.normalize_zone`: output `rect` kept for both engines, `_inside` check; the offline-zone error now says "draw a
  box for each value, or read this zone with AI".
- `handwriting_plan.py`: `value_boxes(zone)`; `readable_offline` true also when every value has a box; `as_offline_zone`
  keeps the value boxes, kinds and checks (and a one-value AI box is read with its own kind, `"text"` when none).
  `readers_summary`, the Process screen and Settings texts follow from it.
- `ai_zone_crops` already crops the zone's own rectangle and the AI pass already asks only for the flagged outputs:
  no change needed there.
- Web: `api/platform.ts` `ZoneOutput`; `editor/Inspector.tsx` `ValueReading`, `addValue`/`removeValue`, `withoutBlanks`;
  `editor/DrawerEditor.tsx` `valueBox` state, `onDraw` (clip with `intersectRect`), `movedValueBoxes` in `translate`
  and duplicate, `aroundValueBoxes` in `reshape`, `withZonePatch` in `changeZone`, options-bar line; `EditorCanvas.tsx`
  `drawOver` prop and value boxes in `ZoneShape`; `styles/editor.css` `.ed-value-box`, `.value-reading`.
- Texts that said "boxes set to AI that hold one value are read offline" now add "or have a box for each value"
  (`lib/handwriting.ts`, `ProcessPage.tsx`, `SettingsPage.tsx`, `TestDialog.tsx`).

### Guide

Drawer: "Several values: a box for each value" (`drawer-value-boxes`) and the handwriting zone section (the line under
Read with for several values with and without boxes); Process, Results, Settings, Templates and Troubleshooting
sentences on boxes that hold several values; the new template error in "What makes a template invalid".

### Verified

`tests/test_value_checks.py` (model, plan, a batch, the AI pass end to end with a stand-in worker: AI is sent the
whole zone with only the flagged values; answers still not in their form stay flagged). Real: 40 MBDL001 sheets read by
Gemini both as four separate boxes and as one box (the whole box read the spills the separate boxes missed; AI once
added "91" to "+9822334455": the owner's template's mobile instruction now says "exactly as written: do not add a
country code"); 60 sheets end to end with the automatic AI pass. Headless Edge, drawer: 23 checks (kinds and checks of
four values, Redraw, Esc, clipping, moving, undo, remove and draw again, save keeps everything).

## 29. Blank boxes "unclear" again: scanner streaks and a box's side; a long dash means "none"

### What the owner asked

8 November 2026, after reading MBDL001 offline with the contact box of item 28: "Some of the fields are empty and
still getting uncertain"; "the AI notes the name and the number correct, and the email is empty, still we get unclear
handwriting on the email".

### Diagnosis (the owner's run, 2,726 sheets)

- 749 blank e-mail and 328 blank WhatsApp boxes were flagged. Item 18's empty-box test (`empty_box`: at most
  `EMPTY_BOX_INK` 20 page px of ink inside the printed box, no speck over `EMPTY_BOX_SPECK` 10, at a finer threshold
  so that faint pencil counts) failed on **faint scanner streaks**: 1-2 px wide, about 13 grey levels darker than the
  paper, broken by the threshold into pieces of 13-25 px inside the box. The full-height streak test (85% of the zone)
  does not catch broken pieces.
- 212 blank WhatsApp boxes were flagged **crossed out**: the zone holds its printed box's right side and nothing else
  (the left side lies outside it); the strike test of `crossed_out` measures the ink's bounding box, here 2 px wide, and
  the side passed as a line across 100% of that width.
- AI answers a line drawn for "none" with a long dash "—" (U+2014), not "-": the e-mail check of item 27 flagged it
  ("Not an e-mail address: —"), and the result files got "—" from AI and "-" from the offline reader.

### Change (`src/generic/handwriting_local.py`, `src/generic/value_checks.py`, `src/generic/handwriting.py`)

- `box_interior_ink(gray, scale)` leaves out a thin upright piece (at most `STREAK_WIDTH` 2 page px wide, at least 3
  times as tall) whose column is also at least `STREAK_DARKER` 4 grey levels darker than the paper beside it **outside**
  the printed box, above and below it (`_streak_piece`): a streak runs down the whole page; a written "1" stands on
  clean paper and still counts (item 18's rule that a single short stroke keeps the flag is unchanged). `empty_box`
  passes its `scale` on.
- `crossed_out` returns False when every piece of ink is a side of a printed box shorter than the zone
  (`_only_box_sides`, using `_box_sides`). With anything written in the box the strike and density tests decide as
  before.
- `value_checks.DASHES` (U+2010-2015, U+2212) count as dashes in `says_none`; `as_dash(value)` writes a value made only
  of dashes or lines as "-"; `GeminiZoneExtractor.parse` applies it to every AI answer.

### Verified

Every box of four batches read with the old and the new code (the old code's readings equal the owner's run on all
24,534 boxes of MBDL001): **no text changed anywhere**. MBDL001: 684 flags cleared (e-mail 441, WhatsApp 230, parent's
name 13), every one looked at by eye with the contrast stretched three times: none holds writing (streaks, dust, writing
showing through from the back, the tail of a letter from the line above); 72 more lose "crossed out" and stay "unclear".
EBSR002 (both of its templates), EBSR125, RBSR018: 10,890 boxes, one change (a blank box "crossed out" now only
"unclear"). On 1,000 MBDL001 sheets with "Send unsure sheets to AI": 63 fewer sheets sent (913 to 850), and AI's answer
for each cleared box was blank too. Tests: `tests/test_handwriting_empty_box.py` (a streak through an empty box; a
stroke beside a streak; a faint stroke only inside the box; a box's side alone; dust beside a side; writing beside a
side), `tests/test_value_checks.py` (dashes, `as_dash`, an AI answer of dashes).

## 30. A sheet sent to AI gets all its values from AI

### What the owner asked

8 November 2026, after the 1,000-sheet comparison of item 29 (ADR-050): of "ask AI every value of a sheet that goes to
AI anyway (the picture is paid for)", "get all its values from AI".

### Why

One request per sheet, and the picture is about 70% of its price. "Unsure only" never asks AI about a value the
offline reader is sure of, and on 1,000 MBDL001 sheets 29 of its 56 wrong values that nothing flagged were such
values (a name's last letter dropped, a digit of a mobile number, a surname cut at the box's edge).

### Change (`src/generic/handwriting_plan.py`, `src/generic/handwriting.py`, `web/src/pages/ResultsPage.tsx`)

- `asked_columns(sheet, zones, flagged=None)`: none when the sheet has no flagged value (`unsure_columns`, as
  before); otherwise the flagged values plus every value of the handwriting zones set to AI (`zone_engine` "gemini"),
  less the values corrected on Results. Zones set to Offline and boxed-character (`icr`) zones send only their
  flagged values, as before.
- `_run_ai_unsure_extraction` asks those values and keeps AI's readings of all of them (its doubt flags `icr_low`; the
  e-mail and mobile check flags what is not in its form, as before). For a value that was **not** flagged and AI
  answers empty: the offline reading stays; it is flagged `icr_low` when AI says it is unsure or the offline reading
  is longer than `AI_BLANK_OVER` (2) characters (the readers disagree); a blank or a mark stays as it was, unflagged
  (an offline "-" is not turned into ""). Flagged values behave exactly as before (including the "AI sure it is
  empty" rule of item 18). `uncertain` is de-duplicated.
- The paid-request confirmation on Results says that AI reads every value of the boxes set to AI on those sheets,
  sure ones too, and that its readings are kept.

### Verified

Real run with the built code on the same 1,000 MBDL001 sheets (913 requests, ₹41.78, 123 s, 0 failed): 3,775 values
right, 41 wrong and not flagged (56 with flagged values only), 103 flagged, 81 not judged; AI changed 43 values the
offline reader was sure of: 23 to the right value, 9 to a wrong one, 4 flagged, 7 undecidable. The five readings not
seen in earlier runs were judged by eye. Tests in `tests/test_value_checks.py`: `asked_columns` (nothing flagged, a
flagged value, a sheet sent for a box set to Offline, a corrected value, a duplicate flag, a verified sheet, a band set
to Offline); every value of the contact box asked and kept, a value not in its form still flagged, a box set to
Offline not asked; no answer: sure values with writing flagged, blank ones not; AI unsure of a sure value flagged; a
dash AI leaves blank stays. The fake AI worker of the test answers per sheet.

## 31. A name for each batch; mobile numbers the readers disagree on (the Google batch stays in SilverZone)

### What the owner asked

9 November 2026, after item 30: "We make that option for mobile numbers [flag a value when the two readers disagree]
and the rest we can handle with AI by default"; "Can I give a name to the output in the results tab so that I can keep
a tab on what's done?"; "I really liked the Google's batch idea, it cuts the cost in half, and with this we can set all
the boxes to AI by default"; "follow how ZODO does it ... with all the challenges it overcame"; "CRATOR pings the
google for batch results every two minutes for each result and someone can manually ping too"; "so that I can just
scan multiple batches and wait in the results page for the AI result to come". His answers to four questions: only the
boxes set to AI on every sheet; AI's number stays in the cell when the readers disagree on a mobile number; result
files written when AI's answers are in; failures and expired batches read at once at the full price.

### What the main CRATOR gets

The owner, the same afternoon, on the Google batch: "Do you think we should offer batch processing in the main crator?
i think this will be too much over complicated." It stays in the SilverZone edition (described below for the record,
and for a later port if a customer with a large volume asks). Port the two parts that work without it.

#### A name for each batch

The owner: "Can I give a name to the output in the results tab so that I can keep a tab on what's done?"

- **Process:** **Name (optional)** under **Scanned sheets folder**: placeholder *For example: Delhi schools, day 2*;
  help "Shown on the Results screen, so you can tell your batches apart. The folder and the result files keep their
  names. You can change it on the Results screen." Sent as the form field `runLabel` when not blank, emptied when a run
  starts; shown only when the agent lists the feature `runLabel`. **Recent results** show the name.
- **Results list:** the **Results** column shows the name in bold with `<folder> · <path>` under it; a batch without a
  name shows its folder as before. The row menu gains **Rename…**: a dialog with the name (empty removes it) and the
  folder named under it.
- **An open batch:** its title is the name (the folder in the tooltip), with a pencil button to rename it.
- **Stored** in the run's `run.json` as `label`: one line (spaces collapsed), at most 120 characters. The folder and
  the result files are never renamed. A name typed on the Process screen is saved when the run finishes (not for a run
  that failed). Processing the folder again writes a new `run.json`: the new run has a name only if one is typed.

Code:

- `src/generic/runstore.py`: `LABEL_LIMIT = 120`; `clean_label(label)` (`" ".join(str(label or "").split())[:120]`);
  `set_label(output_dir, label)`: under a lock, reads `run.json`, sets or removes `label`, writes a temporary file and
  replaces `run.json` with it (tried again briefly when Windows refuses because a reader has it open); returns the name.
- `agent/api.py`: `POST /runs/label` (`{"dir", "label"}` → `{"ok": true, "label"}`; 500 "The name could not be saved:
  …"; invalidates the run's cache). `GET /runs/summary` returns `label` with the rest of `run.json`.
- `agent/registry.py` `list()`: `"label": str(summary.get("label") or "")`.
- `agent/app.py`: form field `runLabel` (cleaned with `clean_label` when the run is accepted), saved with `set_label`
  once the run is done and its records exist; `features` gains `"runLabel"`.
- Web: `api/platform.ts` (`label` on a run entry and on the summary, `setRunLabel(dir, label)`), `api/agent.ts`
  (`runLabel`), `ProcessPage.tsx` (the field, `agentLabels`, Recent results), `ResultsPage.tsx` (the list column,
  **Rename…**, the title and its pencil), the rename dialog.

Tests: `tests/test_ai_batch.py` `test_a_batch_is_named_and_the_list_shows_the_name` (without its `aiBatch`
assertion); a Process run with `runLabel="  Day 2   morning "` stores "Day 2 morning" and a run without one has no
`label` (in SilverZone inside the batch tests of `tests/test_handwriting_choice.py`; in the main a plain run).

Guide: Process (**Name (optional)**), Results (the list's **Results** column, "Name a batch" `results-batch-name`,
"Row menu: Rename, Grade, Open folder, Remove from list" `results-row-menu`). Pictures `results-list` and
`process-tour` with names: `tools/guide/agent_client.py batch-demo` names two demo batches; in the main port only its
naming, not the batch state it also writes.

#### Mobile numbers the readers disagree on

The owner: "We make that option for mobile numbers [flag a value when the two readers disagree]"; what stays in the
cell: "AI's number".

- When AI reads a value of kind *Mobile number* that the offline reader was sure of (not flagged) as another number,
  the cell keeps AI's reading and the value is flagged *AI and the offline reader read different numbers: offline
  read 9876543210* (issue `hw_disagree`). The numbers are compared as numbers: spaces, dashes and brackets, a `+`, `91`
  before twelve digits or `0` before eleven do not count. A value the offline reader was unsure of takes AI's reading
  without this flag, as before. Corrections and verified sheets clear it as any flag.
- Why: on 1,000 MBDL001 sheets AI changed 13 mobile numbers the offline reader was sure of, 7 of them to a wrong number,
  and nothing flagged them; with the flag, 14 flags, 8 of them AI's mistakes.

Code:

- `src/generic/value_checks.py` `mobile_digits(value)` (item 27's file); `src/generic/fields.py` `mobile_columns(meta)`
  (every handwriting value whose kind of text is `mobile`).
- `src/generic/handwriting.py` `merge_ai_answer(row, values, uncertain, replace, flagged, boxed=(), mobile=())`: the
  unsure pass's merge, lifted out of `_run_ai_unsure_extraction`, which calls it with
  `mobile_columns(document.get("crator"))`. For a column in `mobile` and not in `flagged` whose `mobile_digits` differ
  from the offline reading's, AI's value is kept and `row["disagree"][column]` holds the offline reading (an entry
  already there is the offline reading, so laying the same answer over twice gives the same row; an answer that
  agrees removes it). `carried_values` carries `disagree` with its column, so a retried sheet keeps it.
- `src/generic/runstore.py` `load_run`: each `disagree` entry becomes the issue `hw_disagree` with the message
  `offline read <reading>` (or `offline read nothing`), after the handwriting flags, not for a quiet column.
  `src/generic/assemble.py` `ISSUE_TEXT["hw_disagree"] = "AI and the offline reader read different numbers"`, so
  Review Notes reads "Mobile_Number: AI and the offline reader read different numbers: offline read …".
- `hw_disagree` is not sent to AI again (not in `unsure_columns`): the team settles it.
- Web: `ResultsPage.tsx` filter **Readers disagree** (`hw_disagree`) and `ISSUE_KINDS.hw_disagree`.

Tests: in `tests/test_ai_batch.py` `test_a_sure_mobile_number_ai_reads_differently_keeps_ai_reading_flagged`,
`test_an_unsure_mobile_number_takes_ai_reading_without_a_disagreement`,
`test_the_same_answer_laid_over_twice_keeps_the_disagreement` and
`test_the_disagreement_is_a_flag_for_the_team_with_the_offline_reading` (move them to `tests/test_value_checks.py`);
in `tests/test_value_checks.py` the unsure pass's case (a sure mobile number AI reads differently is flagged).

Guide: Results filters (**Readers disagree**), Reference (issue code `hw_disagree`).

### The Google batch (SilverZone only: do not port)

#### Why

Google's Batch API costs half (`gemini-3.1-flash-lite`: $0.125 / $0.75 per million tokens against $0.25 / $1.50) for
answers within a day. A sheet sent costs about 4.6 paise read at once, about 2.3 paise in a batch: every sheet of 15
lakh sent in batches costs about ₹34,000, less than sending only the unsure ones at once (₹58,000-69,000). On 1,000
MBDL001 sheets, AI changed 13 mobile numbers the offline reader was sure of, 7 of them to a wrong number (3 right, 3
undecidable): those are now flagged instead of going out silently.

#### Change

New: `src/generic/ai_batch.py` (packing, Google's answer file, reading failed sheets now, merging),
`src/generic/gemini_batch.py` (Batch and Files API over plain HTTPS), `agent/ai_batches.py` (the agent's batches:
steps, checks every 2 minutes, Check now, Cancel, restart), `web/src/components/AiBatch.tsx`, `web/src/lib/aiBatch.ts`.

- `handwriting.py`: `ZoneRequest` (the request body without key or network; `GeminiZoneExtractor` extends it),
  `post_generate` (the ordinary request, retries as before), `answer_values` and `answer_usage` (an answer as a dict),
  `merge_ai_answer` (the unsure pass's merge, shared with the batch), `asked_zones`, `snapshot_aligner`; engine
  `ai-batch` (`run_handwriting_extraction(..., batch_dir=)`, `main.py --hwEngine ai-batch --aiBatchDir`).
- `merge_ai_answer`: a value of kind *Mobile number* (`fields.mobile_columns`) the offline reader was sure of (not in
  `flagged`) that AI reads as another number (`value_checks.mobile_digits`: digits without 91 or 0 in front) keeps AI's
  reading and is recorded in the row's `disagree` (`{column: offline reading}`); laid over twice it gives the same row.
  `runstore.load_run` turns it into the issue `hw_disagree` ("AI and the offline reader read different numbers: offline
  read 7012345648"); `assemble.ISSUE_TEXT`; `carried_values` carries `disagree` with its column. It is not an AI-eligible
  code (`unsure_columns`): the team settles it.
- `handwriting_plan.batch_columns(sheet, zones)`: every value of the zones set to AI on every sheet, plus `unsure_columns`;
  none for a verified or error sheet; corrected values left out. `WORKER_ENGINES` gains `ai-batch` (refused on
  `POST /runs/handwriting`).
- `ai_batch.prepare_batch`: requests built with `ZoneRequest` from crops cut as the unsure pass cuts them (recorded
  straightening reused), keys `s<i>`, a request over 18 MB not sent; manifest
  last (per key: path, rel, asked, flagged, scan fingerprint, JSON key -> name, boxed; the run's `created`; the mobile
  columns). Parts of at most 250 sheets (`PART_SHEETS`; `CRATOR_AI_BATCH_PART_SHEETS` overrides), uploaded up to 4 at
  once (`agent/ai_batches.py` `UPLOADS_AT_ONCE`, `_send_parts`): during a backup one upload ran at 120 KB/s and four at 400 KB/s; on the free line four reach 1.2 MB/s. `read_answer_file` (by key; `key` or `metadata.key`; `error`/`response`/`status`; a duplicate keeps the
  first good answer), `parse_answers` (no line / error / unreadable -> to read now; tokens counted), `realtime_answers`
  (the same request at full price; each answer appended to `part-NNN.now.jsonl` and skipped when read again),
  `merge_answers` (skips a sheet verified, gone to error or rescanned since packing; leaves corrected values; appends
  the merged rows to the checkpoint when there is one, so Continue/Retry keep AI's answers).
- `gemini_batch`: resumable upload (`x-goog-upload-url`), `models/{model}:batchGenerateContent` with
  `{"batch": {"display_name", "input_config": {"file_name"}}}`, `GET batches/{id}`, `:cancel`, `DELETE files/{id}`,
  `GET batches` (`operations`, `metadata.displayName`) for a job named before a stop, download
  `/download/v1beta/{file}:download?alt=media`. `job_state` reads `metadata.state` or `state` and strips `JOB_STATE_` /
  `BATCH_STATE_`; `answer_file` reads `response.responsesFile` (what Google returned), `metadata.output`, `output`,
  `dest`. `GoogleError.gone`: 404, NOT_FOUND, or 403 "... or it may not exist" (a deleted file; not a refused key);
  `.full`: 429 / RESOURCE_EXHAUSTED.
- `agent/ai_batches.py`: steps ready -> uploaded -> creating (named first) -> submitted -> answered -> fallback ->
  merged, saved after each; each part is uploaded and started at Google by one worker, up to 4 at a time
  (`_send_parts`; port the code as it is now, with the afternoon's changes below, not the first version's
  `_upload_parts` and `_create_parts`), the state changed and saved only by the step's own thread; a creation that got no answer (503, a dropped connection)
  stays `creating` and is looked up by its name at the next check; only the step holding the run's lock (`.crator/ai-batch/lock`) writes `state.json`; Check
  now is an in-memory signal, Cancel a `cancel` mark; 429 waits (`full`); an upload older than 40 hours or gone is sent
  again (twice at most); a job gone or failed or expired is read now; answers Google deleted are read now; the
  waiting runs are listed in `<local data>/ai_batches.json` and checked at every start; processing the folder again,
  or a run whose `created` changed, cancels the batch at Google without writing files. When all parts are merged:
  `run.json` `handwriting.aiBatch`, result files with every format the batch has, the run to the top of the list.
- `agent/api.py`: `POST /runs/ai-batch`, `GET /runs/ai-batch`, `POST /runs/ai-batch/check`, `POST /runs/ai-batch/cancel`,
  `GET /ai-batches`, `POST /runs/label`; `GET /runs/summary` has `aiBatch`; `POST /runs/handwriting` refuses while a batch
  waits (409). `agent/app.py`: form fields `aiAfter` (`now` / `batch` / `off`; `aiUnsureAfter` still means `now`) and
  `runLabel`; with `batch` the result files are not written at processing (the previous run's files are removed) and
  are written at once if the batch cannot start; the checking thread starts and stops with the agent; features
  `aiBatch`, `runLabel`. `agent/registry.py`: `label`, `aiBatch`; 200 results kept, a waiting batch never dropped.
- `runstore.set_label` (run.json `label`, one line, 120 characters).
- Web: Process **Name (optional)**, **Read offline first, then send to AI** with **When the batch is done** (Google
  batch, half price / Unsure sheets now / Later, from Results); Results list name, **AI** column, **Check now**,
  **Rename…**; the review's strip (state, Check now / Try again, Cancel), pencil to rename, **Send to AI in a Google
  batch (half price)…** and the strip's **Google batch** button, filter **Readers disagree**.

#### Then, the same afternoon: faster, and how far each batch is

The owner's batch of 2,726 sheets took 7 minutes; his screen said "Sending" after the sheets were sent, he asked for
it faster and for a status of how much is done and left. Port with the rest of the item:

- `gemini_batch._Reading` sends 1 MB blocks (`UPLOAD_BLOCK`; http.client asks for 8 KB: one upload 444 KB/s against
  1,056 KB/s); `find_batches(api_key, names)` looks up several jobs in one listing.
- `agent/ai_batches.py` works on all the parts at once in three steps: `_send_parts` (each part uploaded and started at
  Google by the same worker, 4 at a time, named and saved as `sending` / `creating` first), `_check_parts` (lookups of
  `sending` / `creating` parts by name, status checks and downloads side by side), `_merge_parts` (the answers of all
  parts that are in laid over the readings with one `merge_answers`; then one `realtime_answers` for every sheet not
  answered, saved to `now.jsonl`). `merge_answers` returns `byKey`; `part_counts` gives a part its share. A new part is
  checked every `CHECK_FAST` (30) seconds for `FAST_FOR` (30 minutes), then every `CHECK_EVERY` (120).
- `brief` gains `stages` (total, sent, read, in, partsSent, partsAtGoogle, partsIn, partsToSend); the web shows it
  (`lib/aiBatch.ts` `stagesOf`, `batchProgress`, `batchSteps`; the list's bar, the strip's steps, Process "AI 45%";
  the review reloads its rows when a part comes in).
- Every file the batch code replaces (`state.json`, `ai_batches.json`, `handwriting.jsonl`, the answer files) goes
  through `ai_batch.replace_file`, which tries again for up to about 5 seconds when Windows refuses because a reader
  has the file open at that instant (a Check now failed once in 40 test runs for it); `registry._save` does the same.
- Guide pictures `results-list`, `process-tour` and `process-output-panel` re-shot on the synthetic demo (names, a
  batch at Google, Read offline first, then send to AI): `tools/guide/agent_client.py batch-demo [remove]` names two
  demo batches and writes a synthetic `state.json` (never checked, nothing goes to Google); `cap_results.py` finds the
  row menu by `Section B`; `cap_process.py` makes both shots taller and shows the output panel with AI set up. When
  porting, re-shoot with the main CRATOR's defaults (AI off): the switch is off there.

#### If it is ever ported

Checked against the main on 9 November 2026: `app.py` `start_ai_batch` needs `start_ai_unsure`'s licence check
(`require_batch` twice, `except LicenceError`); its usage count must use `use.readWithAiBoxes` (the main's recorder
refuses a counter not in `src/licensing/usage.py` `COUNTERS`, and the telemetry schema allows no other); the key comes
through `ctx.gemini_key` (Keychain on a Mac); `aiAfter` should default to `"now"` (also in
`web/src/components/defaults.ts`).

#### Guide

Process: **Name (optional)**, **Read offline first, then send to AI** and **When the batch is done** (the Handwriting
section). Results: the list's name and **AI** columns, **Check now**, "Row menu: Rename, Grade, Open folder, Remove from
list" (`results-row-menu`), "Google batch: AI at half price" (`results-google-batch`, with its table of states and the
line of steps), "Name a batch" (`results-batch-name`), the filter **Readers disagree**. Settings (what AI costs): when a Google batch
sends sheets, and its price, half of reading at once. Reference: the issue code `hw_disagree`. Pictures `results-list`, `process-tour`,
`process-output-panel` (`tools/guide/agent_client.py batch-demo`, then `cap_results.py results-list` and
`cap_process.py process-tour process-output-panel`).

#### Verified

A real Google batch through the agent's code (isolated user data): 20 MBDL001 sheets uploaded, created, PENDING,
RUNNING, answered in 4 min 10 s, every line matched by key, 1,536 tokens in and 65 out a sheet, $0.0048 (half the
ordinary price), 79 of 80 values the same as the ordinary request's (one letter differs), Google's input file deleted,
the job found by its name with `GET batches`. Google's own errors seen and handled: a deleted file 403 PERMISSION_DENIED
"... or it may not exist"; creating from it 404 NOT_FOUND "Requested entity was not found."; an unknown batch name 400
"Could not parse the batch name". The 1,000 MBDL001 sheets of ADR-050 in a real batch: all answered, $0.2427 (₹0.023 a
sheet), Google read them in under 3 minutes (the upload as one 50 MB file took 6.5 minutes, hence the parts); scored:
34 wrong values not flagged (41 before), 113 flagged, 14 readers-disagree flags (8 of them AI wrong). With the
afternoon's changes the same 1,000 sheets took 2 min 52 s (all parts at Google in 41 s). Tests: `tests/test_ai_batch.py` (28),
`tests/test_handwriting_choice.py` (3 new), `tests/test_value_checks.py` (the sure mobile number AI read differently is
flagged), `web/tests/AiBatch.test.ts` (5). Screens checked in headless Edge against a private agent (the list's AI
column, the strip in each state, the Process choice, the rename dialog).

## 32. Every result column in any order and under any title, in Results and in the drawer; the Layers follow

### What the owner asked

10 November 2026: "If i want to reorder the file path column or the error column how can i do that? so that next time
the csv or other files be in that order?" Until then only the template's columns could be ordered (items 9 and 14):
`File` came first and CRATOR's other columns last, fixed in `src/generic/export.py`. Then "Build it and include it in
the Update_this.md", and while it was being built: "all the ouput columns are reorganisable and also renamable in the
template edit and results, and there should be parity between the results and the layers. Also in the edit template,
there should be a pop out layers button for reorganisation exactly like the results tab. (So essentially they will
synchronise)". SilverZone ADR-052.

### Behaviour

- **Results, Column order** lists every column of the batch's result files in order, CRATOR's own too (marked *added by
  CRATOR*, on a quieter row). A row is dragged by its handle (so its title can be selected with the mouse) or moved
  with its arrows. Each row has a box with the column's title: type another and the row says *was <name>*. **Usual
  places** puts CRATOR's columns back (File first, the rest after the template's columns) and keeps the template's
  order; **Original titles** gives every column its name back. **Also use this order and these titles for the
  template “<name>” (the next batches; its Layers follow)** is ticked by default. **Save order** rewrites the batch's
  files.
- **A title** is one line of at most 64 characters without `.` `!` `[` `]` `"`, a backtick or control characters (Access refuses them),
  and no two columns may share one (letter case aside, as Access): the dialog says why under the box and waits; the
  agent refuses the same (400). A blank title gives the name back. **A title changes only the files' header:** inside
  CRATOR (the review, corrections, AI, the template's fields, earlier batches) the column keeps its name.
- **The drawer** gets **Columns** at the top of the Layers panel: the same dialog for the template being edited
  (**Apply**; **Save** keeps it). Greyed out for a built-in template. The ⓘ explainer ("How the result columns are
  arranged") shows the columns where they stand, under their titles (CRATOR's marked, a renamed one says what it was),
  with **Column order…**.
- **The Layers in step with the order.** Saved for the template (from Results or the drawer), the order arranges the
  Layers list the same way: each layer where its first column is. Dragging a layer no longer drops a saved order (and
  the "gave way" message is gone): the layer's columns move as a block within it, and CRATOR's columns stay right after
  the column they followed. **Follow this list** and **Sort top to bottom** keep CRATOR's columns the same way.
- **The files**: CSV, Excel and Access in that order, under those titles. In Excel `Error` stays a number and `Status`
  (and `Handwriting To Check`) keep their colours wherever they stand. With nothing moved or renamed every file is what
  it was.

### Code

- New `src/generic/result_layout.py` (standard library): `FIXED` (key -> usual title: `file`, `error`, `status`,
  `notes`, `folder`, `path`, `check`), `LEAD` (`file`); a layout is a list of template column names and
  `{"fixed": key}` (never CRATOR's by name: a template column may be called "Error"). `fixed_key`, `fixed_keys(check)`,
  `default_layout(columns, check)`, `clean_layout`, `resolve(raw, columns, check)` (CRATOR's columns where the layout
  puts them; the template's columns fill the remaining places in their own order; one it does not name after the last
  one it names, or after everything when it names none; one of CRATOR's it does not name last, `File` first),
  `is_default`, `for_template(raw, columns)` ([] for the usual order). Titles: `TITLE_LIMIT` 64, `TITLE_REFUSED`,
  `title_problem`, `clean_titles` (`{"columns": {name: title}, "fixed": {key: title}}`; blank, own name or refused
  dropped), `title`, `header(layout, titles)`, `title_clashes(layout, titles)` (only clashes a new title makes),
  `titles_for(raw, columns)`.
- `src/generic/export.py`: `file_layout(summary)`; `table_rows` writes each row item by item and the header with
  `clean_titles(summary["resultTitles"])`; `write_xlsx` takes each column's role from the layout (template column:
  edited/flag colours; `error`: a number; `status`, `check`: colours), never from its place.
- `src/generic/runstore.py`: `has_check_column(summary)` (a `load_run` summary: `handwritingColumns` is not in
  `run.json`), `check_titles(raw, columns, keys)`, `set_result_layout(output_dir, layout, titles=None)` (each column
  once, CRATOR's included; under `_SUMMARY_LOCK`; the usual order stored as no `resultLayout`; `titles` None keeps the
  batch's; a clash refused). `set_column_order` stays for a template-columns-only order.
- `src/generic/fields.py`: `normalize_crator` cleans `resultLayout` (`for_template`) and `resultTitles` (`titles_for`);
  `layers_for_columns(meta, columns)` (item ids: each item where its first column is; [] without geometry).
- `src/generic/runner.py`: the final `run.json` copies the template's `resultLayout` and `resultTitles`.
- `agent/api.py`: `POST /runs/columns` takes `layout` (and `titles`), else `columns` as before; saved into the template:
  `columns`, `layerOrder` (`layers_for_columns`), `resultLayout` (`for_template`), `resultTitles` (`titles_for` of the
  batch's). `GET /runs/summary` has `resultColumns` (`[{name, title, fixed}]`, `result_columns(summary)`).
  `agent/api_design.py`: saving a design again keeps `resultLayout` and `resultTitles`, as it keeps `review`.
- Web: new `lib/resultColumns.ts` (the same rules: `resolveLayout`, `defaultLayout`, `layoutRows`, `titleOf`,
  `titleProblem`, `titleClashes`, `titlesOf`, `toLayout`, `usualPlaces`; for the Layers: `columnsForLayers`,
  `layersForColumns`, `anchoredLayout`); `components/ColumnOrder.tsx` rewritten (title boxes, drag by handle, **Usual
  places**, **Original titles**, `place` "batch" / "template"); `api/platform.ts` (`ResultColumn`, `ResultLayoutItem`,
  `RunSummary.resultColumns`, `orderRunColumns(dir, columns, template, layout?, titles?)`, the template's
  `resultLayout`, `resultTitles`); `pages/ResultsPage.tsx` (`saveColumnOrder(rows, template)`, the dialog's columns,
  the button's tooltip); `editor/DrawerEditor.tsx` (**Columns**, `columnEntries`, `hasCheckColumn`, `columnRows`,
  `anchored`, `withLayerOrder` for `moveLayers` and `sortLayersByPage`, `followLayers`, `applyColumnOrder`);
  `editor/LayerColumns.tsx` (`rows`, `onOrder`); `styles/pages.css` (`.column-order-item.own`, `-title`, `-note`, the
  grip).

### In the main CRATOR

- It has no `Error` column and no `Handwriting To Check`: `FIXED` (and the web's `FIXED_TITLES`) are `file`, `status`,
  `notes`, `folder`, `path`; leave out `has_check_column` and every `check` / `error` case in the code and the tests.
- Its `export.write_xlsx` finds `Status` by position (`column_index == len(header) - len(TRAIL_COLUMNS)`): take the
  role from the layout as here. Its `moveLayers` still drops a saved order with the "gave way" toast: replace it as here.
- No licence check (ordering and naming columns reads nothing) and no telemetry change.
- Mac: shared code; add a `mac_updates.md` entry for the dialog (drag by handle, title boxes) and the drawer's
  **Columns** until checked on a Mac.

### Guide

Results "Column order" (rewritten, with a note to tell whoever imports the files, an ERP for example), the toolbar
table's columns icon; Process "Columns" (the result files); drawer "The layers list" (a saved order, **Columns**, the
explainer); Reference "Columns of the result files".

### Verified

`tests/test_result_layout.py` (14), `tests/test_column_order.py` (8 new: the CSV and Excel in the new order with `Error`
a number and `Status` red, the usual order not stored, Handwriting To Check, titles in the files only, refused titles,
the template's order, titles and Layers), `tests/test_handwriting_choice.py` (a template's order gives a real processed
batch that order), `tests/test_eval_design_api.py` (the designer keeps it), `web/tests/ResultColumns.test.ts` (8).
Headless browser on the synthetic Guide demo, 13 checks: Results (CRATOR's columns listed, File Path moved to the top,
a title with a dot refused, the CSV header, the template's order and titles, the dialog reopened), the drawer
(**Columns**, **Apply**, the Layers follow, **Save**, the explainer), no page errors.

## 33. The AI key pasted in Settings is saved (it was refused: "objects of type bytes cannot be converted")

### What the owner asked

10 November 2026, after pasting the key in Settings on the office PC (2.3.2): "i got an error when pasted api key
which was something like of objects of type bytes cannot be converted into unicode or something, therefore it didnt
work (This should be included in the md)". SilverZone ADR-053.

### Cause

`agent/app.py` `save_gemini_api_key` passed the key to `win32cred.CredWrite` as `api_key.encode("utf-8")`. pywin32
(306 to 312, the version in both the source and the build environments) refuses bytes for `CredentialBlob` with
`TypeError: Objects of type 'bytes' can not be converted to Unicode.`; Settings showed "Could not store the Gemini API
key securely: Objects of type 'bytes' ...". So a key pasted in Settings was never saved on Windows; PCs that work use
the key file. pywin32 stores text as UTF-16 (two bytes a letter) and `CredRead` gives those bytes back, which the old
`decode_credential_blob` would have read wrong: it tried UTF-8 first, which accepts them, and kept a NUL after every
letter.

### Behaviour

Pasting a key in Settings saves it; Settings says it is stored in Windows Credential Manager, and AI uses it. If
Windows ever keeps it differently from what was pasted, Settings says "Windows did not keep the key exactly as it was
pasted. Paste it again." instead of reporting it saved. The key file still works; the newer of the two wins, as
before (item 4).

### Code

- `agent/app.py`: `decode_credential_blob` moves to module level (tests import it). Text: NULs removed. Bytes: UTF-16
  first when they hold a NUL and have an even length, else UTF-8 first; trailing NULs dropped; a reading that still
  holds a NUL is not taken.
- `save_gemini_api_key`: `"CredentialBlob": api_key` (text), then `windows_gemini_credential()` must give back the
  same key, else `RuntimeError` (the endpoint's 500 with the message above).

### In the main CRATOR

The same code (`agent/app.py` line 360 `api_key.encode("utf-8")`, and the same `decode_credential_blob`): the same
change. No licence or telemetry change. Mac: none (Keychain).

### Verified

`tests/test_ai_key_store.py`: the reader on UTF-16, UTF-16 with a closing NUL, UTF-8, text and bytearray; empty and
wrong values; a stand-in for pywin32 that refuses bytes with its own message and keeps text as UTF-16 (PUT
`/gemini/settings` saves the text and GET reports `windows_credential`); a key Windows keeps differently is a 500; and
one round trip through the real Credential Manager under a throwaway name, this logon session only, removed at once
(bytes refused, text read back as the key). `tests/test_ai_key_precedence.py` unchanged and passing.

---

## 34. Change the sheet a template shows (Change sheet, Add sheet)

### What the owner asked

10 November 2026: "There should be an option to chnage the reference sheet for a template, like i imported a template
but now i want another sheet that template should display over, so there should be an option to do that. (This should
be included in the md)". The template had come as `template.json` alone, so the drawer said "This template has no
reference image". SilverZone ADR-053.

### What the picture is for

A drawer template keeps `reference.jpg` (the page inside the marker frame) and `reference_full.jpg` with
`crator.referenceFull.rect` (the whole scan around it). The drawer shows them, auto-detect and snapping read them, and
processing compares a sheet with `reference.jpg` when its corner marks are far from square (`frame_check.check_frame`:
accepted, flagged or refused by how well its print lines up with the picture) and before using a repaired marker
frame (`confirms`). A template without a picture flags such sheets ("the template has no picture to compare") and
gets no repairs. So the new picture must be lined up exactly as processing lines up a sheet, and it is compared with
the current one.

### Behaviour

- **The drawer of a saved template** has **Change sheet** in the top bar (**Add sheet** when the template has no
  picture; the empty drawer shows **Add a sheet…** too). Greyed out for a built-in template; not offered for a
  designed template (the designer shows its design) or a locked one. A new drawing has its own upload, unchanged.
- Choose a scan (JPG, PNG, TIFF, BMP, WEBP or PDF: its first page). CRATOR lines it up **with the template itself**,
  as it lines up every sheet of a batch: the template's own alignment (corner marks or page edges), marker image,
  processing size and page size. The fields, the reading settings and the marker image do not change.
- The drawer shows the new sheet under the fields with a note **New sheet, not saved yet**, how it lines up with the
  current picture, and **Put back the saved sheet**. The template shows **Unsaved**. **Save** keeps it; leaving
  without saving asks first and keeps the old one.
- **How it lines up with the current picture** (the frame check's own measure, the share of the picture's print found
  on the new sheet): another scan of the same sheet lines up with 60% or more ("It lines up with the template's
  current picture (88%)"); below that a warning to check that the fields sit on the bubbles; below 38% "it looks like
  another sheet design", and Save asks **Save with this sheet?** first. Without a current picture there is nothing to
  compare ("check that the fields sit on the bubbles").
- A sheet the template cannot line up at all is refused with the reason ("This template could not line up the sheet
  ... Use a scan of the same sheet design, upright, with its corner marks (or its page edges) clearly visible").
  A file of several pages: page 1 is used, and said.
- **Every save** of a template takes the picture's rectangle (`crator.referenceFull`) from the template on disk, or
  from the new sheet: never from the editor's copy (an undo, or a copy loaded before the change, would place the new
  picture by the old rectangle).

### Code

- New `src/drawer/template_sheet.py`: `sheet_in_template(image_bgr, template_dir)` reads the template, builds its
  `SheetTemplate` with `runner.build_tuning_config` (under `align._ENGINE_LOCK`), lines the scan up with
  `runner.straighten_checked` (crop check, frame check against the current picture, marker repairs, as a batch),
  then `geometry.aligned_page_image` (reference) and `geometry.full_page_image(..., ZONE_MARGIN)` (full + rect);
  `match` = `frame_check.print_support_1(straightened.page, current ink)`, `match_level` ("good" from
  `PAGE_FLAG_BELOW`, "low", "poor" below `PAGE_REFUSE_BELOW`, "none").
- `agent/api_drawer.py`: `POST /api/drawer/template-sheet` (form: `templateId`, `file`): refuses built-in, locked and
  designed templates; `load_document(data, name, 1)`; writes `reference.jpg`, `reference_full.jpg` and `sheet.json`
  (template id, rect, match) into `drafts/<sheetId>/` (cleaned after 3 days like drafts), served by the existing
  `/api/drawer/{id}/reference` and `/reference-full`; answers `{sheetId, version, referenceRect, match, warnings}`.
  Module level: `SHEET_INFO`, `staged_sheet(sheet_id, template_id)` (assets + rect; 400 for another template or a bad
  id, 404 when gone) and `forget_sheet`.
- `agent/api.py` `POST /api/templates`: `sheet` (needs `id`); `with_its_picture(document, template_id, sheet)` sets
  `crator.referenceFull` from the sheet (and passes its two files as `library.save` assets) or from the template on
  disk (removed when it has none); the staged folder is removed after the save.
- Web: `api/drawer.ts` `SheetMatch`, `SheetChange`, `changeTemplateSheet`; `api/platform.ts` `saveTemplate(document,
  id, sheet?)`; `editor/DrawerEditor.tsx` (`newSheet`, `savedImage`, `takeSheet`, `putBackSheet`, `sheetMatchText`,
  the top-bar button and its file input, the note above the canvas, **Add a sheet…** in the empty state, `dirty`
  counts a new sheet, `save` sends `sheet` and asks for a poor match); `styles/editor.css` `.editor-sheet-note`.

### In the main CRATOR

The same code in each place (`api_drawer.py`, `library.save(..., assets)`, `api.py` `save_template`,
`frame_check.py` and `runner.straighten_checked`, `DrawerEditor.tsx` with the same empty state). No new licence check:
the new endpoint is a drawer endpoint like the others (the agent's integrity check covers it). No telemetry counter
(a new one would have to be added to the counters list). Mac: shared code; add a `mac_updates.md` entry for **Change
sheet** until checked on a Mac.

### Guide

Drawer: "The sheet under the template" (new: Change sheet, Add sheet, the note, Put back, what the picture is used
for), and the no-picture case; Templates: importing a `template.json` alone (the picture can be added in the drawer).

### Verified

`tests/test_template_sheet.py` (7, EBSR fixtures): the absent student's sheet under a template drawn on the filled
one: "good" (0.88), the waiting picture served, nothing changes before Save; after Save the new picture and rectangle,
the marker image, fields, zones, processing, pre-processors and page unchanged, and auto-detect on the new picture
finds the five answer blocks within 6 px of the fields (measured 2 px; the faint sheet 1 px); a save keeps the
rectangle on disk against a stale or missing one; a template without a picture gets one (match "none"); the olympiad
sheet on the EBSR template is not "good" (measured 0.34 and 0.27, "poor": its blocks would sit 195 px off); a sheet
for another template, a new template, an expired or bad sheet id are refused; built-in templates keep their sheet; an
unreadable file is refused. Headless browser (below, item 35).

---

## 35. One folder window, and browser tabs only when CRATOR is started

### What the owner asked

10 November 2026: "No multiple open browser popus, they keep opening after cutting, why is pop up happening in
background, its confusing. fix this (This should be included in the md)". SilverZone ADR-053.

### What was found

- **The folder window (Browse).** The agent opened it from a background PowerShell (`IFileDialog.Show(IntPtr.Zero)`,
  no owner window), a few seconds after the click, so Windows could put it behind the browser. The endpoints that open
  it (`POST /api/pick/folder`, `POST /api/runs/open` with `pick`) are `async` and called it directly: the agent's
  event loop waited while the window was open, the agent answered nothing (the page could show "reconnecting"), and a
  second Browse click waited too and **opened a second window as soon as the first was closed**: the windows kept
  coming back. Nothing in the page stopped a second click.
- **Browser tabs** (the 2.3.2 package on a private port, the browser replaced by a logger): one tab per start and one
  per start while running; none from grading or the reader's worker processes. But a tab opened by itself after an
  in-app update (the new version, a rollback, the old version restarted after a failed update) beside the tab that
  started the update, which reloads itself; a quick second click built a second complete agent that failed only on
  the taken port, after its start-up work (in SilverZone the Google batch checks) and possibly a tab; the tab opened
  1.5 s after the start, not when the agent answered; and after **Exit CRATOR** the old tab came back to life when
  CRATOR was started again, beside the new tab.

### Behaviour

- **One folder window at a time.** While one is open every Browse button waits (a spinner), and another way to a
  folder window (Results **Open…**, Evaluate, the Process summary's **Choose**) says "The folder window is already
  open. Choose a folder there, or close it first." as a note. The agent refuses a second one too (409, another tab),
  answers everything else while the window is open, and opens it **in front**, about centred over the browser.
- **Browser tabs.** CRATOR opens a tab when it is started, once it answers. A start by an update opens none (the tab
  that started the update reloads itself). A second start while CRATOR starts builds nothing and opens nothing (the
  first opens the tab). A start while CRATOR runs (a click on its icon) shows it in a tab, unless a tab was opened in
  the last 10 seconds (the second click of a double click).
- **After Exit CRATOR** the tab says "CRATOR is closed. You can close this tab. When you start CRATOR again, it opens in
  a new tab.", with **Use this tab again**, and does not reconnect by itself. A connection that drops (CRATOR stopped
  some other way) still reconnects, keeping unsaved work, as before.

### Code

- New `agent/folder_window.py`: `FOLDER_WINDOW_OPEN`, `FolderWindowOpen`, `OneFolderWindow(picker)` (a lock; a second
  call while open raises).
- `agent/app.py`: the PowerShell script moves to module level as `WINDOWS_FOLDER_PICKER`; its C# creates an invisible
  owner (`CreateWindowEx(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, "STATIC", ...)`, 0 x 0) a quarter of the screen up and left
  of the middle of `GetForegroundWindow()` (else of the screen), calls `SetForegroundWindow` on it, shows the dialog
  with `dialog.Show(owner)` and destroys the owner after. The C# holds no `$` or backtick (a PowerShell here-string
  expands them). `pick_folder = OneFolderWindow(pick_folder_with_windows_dialog)` is what `ctx.pick_folder` and the
  session pickers use; `FolderWindowOpen` -> 409.
- `agent/api.py`: `open_run` (pick) and `pick_folder` call `await run_in_threadpool(ctx.pick_folder, ...)`; 409 for
  `FolderWindowOpen`.
- `agent/run_server.py`: `UPDATE_START_ARGUMENTS`, `READY_TIMEOUT_SECONDS`; `running_agent(url)` (the /health answer;
  `existing_agent_is_running` wraps it), `opens_browser(argv)`, `tab_wanted(health, started_at)`, `claim_tab(url,
  health, started_at)` (`POST /browser/claim` with `Origin`, else `tab_wanted`), `claim_agent(port)` (Windows named
  mutex `Local\CRATOR-agent-<port>`, `CreateMutexW` + `WaitForSingleObject(0)`; WAIT_ABANDONED counts as free; None on
  other systems), `wait_for_agent(url, timeout, pid)`, `browser_state(app)`. `main`: a running agent -> `claim_tab`;
  a held mutex -> wait for the agent, then `claim_tab`; else start, and the tab thread waits for `/health` with this
  process's `pid` before `webbrowser.open`, keeping `app.state.browser` (`pending`, `openedAt`) up to date.
- `agent/app.py`: `RECENT_TAB_SECONDS = 10.0`; `app.state.browser`, `browser_lock`; `/health` adds `pid` and `browser`;
  `POST /browser/claim` (yes unless pending or opened in the last 10 s; a yes counts as opened now); `/browser/` is
  housekeeping in the integrity middleware.
- `agent/versioned_update.py` `restart_unchanged`: `start_payload(folder, ["--update-restart"])`.
- Web: new `lib/folderWindow.ts` (`oneFolderWindow`, `useFolderWindowOpen`, `isFolderWindowOpen` (also a 409),
  `sayFolderWindowOpen`); `api/platform.ts` `pickFolder` and `openRun({pick})` through it; `ui/index.tsx` `PathPicker`
  waits while a window is open; `sayFolderWindowOpen` in `ProcessPage`, `ToolsPage` (both pickers), `PrintPage`,
  `evaluate/ResultsTab`, `ResultsPage` and `EvaluatePage`; `App.tsx` `Closed` after Exit (and `Offline` only for a
  first visit without an agent).

### In the main CRATOR

The same code in each place (the picker script with `dialog.Show(IntPtr.Zero)`, the `async` endpoints calling
`ctx.pick_folder`, `run_server.main` with `time.sleep(1.5)`, `versioned_update.restart_unchanged` with `[]`, `/health`,
`App.tsx` with `(!everConnected || exited)`). It has no Google batch thread, but the same quick-second-click agent.
No licence change (`/browser/claim` reads and writes nothing licensed; it is housekeeping like `/updates`); no
telemetry change. **The native launcher (`build/launcher`) does not change**: everything is in the payload. Mac:
the mutex is Windows only (`claim_agent` gives None); the tab rules, the one-window lock and the Exit page are
shared; macOS picks folders with AppleScript (unchanged, now one at a time); add `mac_updates.md` entries.

### Guide

Getting started "Exit CRATOR" and the start page; Process "Browse" (one folder window, in front); Troubleshooting
(the folder window, tabs).

### Verified

- `tests/test_folder_window.py` (5): a second window refused while one is open, free again after; a failing window
  does not block the next; both endpoints answer `/health` while the window is open and refuse a second (409) with one
  PowerShell started (this test hangs and fails with the old blocking call: checked); the script's owner window.
- `tests/test_browser_tabs.py` (19): a tab once this agent answers, none when it never does; none for the three update
  starts; a start while another starts builds nothing; a click shows CRATOR, a double click opens one tab; which
  starts may open one; `/health` `pid` and `browser`; `/browser/claim` (yes once, no for a double click, yes an hour
  later, no while pending, refused for another origin); `claim_tab` asks and falls back; the real mutex held, then
  refused in another process, then free, and free after a holder that ended without letting go.
- `tests/test_run_server.py` and `tests/test_update_hardening.py` (the tests that start `run_server.main` replace
  `running_agent` and `claim_agent`), `tests/test_versioned_updater.py` (`--update-restart`). `tests/conftest.py`
  `no_real_agent_lock` replaces `claim_agent` in every test: a test that took the real lock of port 5757 would make a
  CRATOR started on that computer during the test run wait and give up (it happened in no run; the guard keeps it
  so). The real lock is tested only on a port of its own (`REAL_CLAIM_AGENT` in `test_browser_tabs`).
- The real folder window on a hidden desktop (nothing on screen): 2.3.2's has no owner and is not on top; the new one
  is owned by the invisible window, always on top, centred (960, 540 on 1920 x 1080), and closes cleanly (cancel).
- The source agent with the browser replaced by a logger: three starts 0.4 s apart give one tab and one agent; a start
  with `--updated-from` none; a click 15 s later one; a click right after none.
- Headless browser on a private agent, 22 checks: every Browse waits while a window is open, one window asked for,
  a second click asks for none, the folder taken, free again, a 409 said as a note; item 34's Change sheet (shown,
  "88%", Unsaved, Put back, Save, after a reload, the olympiad sheet warned and Save asking, Cancel, leaving asks, Add a
  sheet on a template without a picture and saved); after Exit "CRATOR is closed"; no page errors.

## 36. A column renamed in the drawer keeps its place in the result files

### What the owner asked

11 November 2026: he renamed the columns of his template in the drawer, `Participant_Name` to
`Participant_Name_Printed`, `Mobile_Number` to `Mobile_Number_Handwritten` and so on ("so that it's easier for us and
the ERP to map"), and the renamed columns moved to the end of the result files, after Q50. Asked whether this goes in
this file: "Yes, add it".

### What was found

Item 32 saves the template's column order by column name (`crator.columns`, `crator.resultLayout`, and the titles in
`crator.resultTitles.columns`). Renaming a block's or zone's column in the drawer's panel changed the name on the
block or zone only: the saved order still named the old column, so the new name was a column the order did not know,
and `result_layout.resolve` put it after the known ones (at the end of the template's columns). Its title, if one was
set, was lost the same way. Nothing in the drawer showed it until the next batch's files.

### Behaviour

A column renamed in the drawer (a zone's name, a value of a box with several values, a bubble block's column names)
keeps its place in the order saved for the template and its title, in the result files, on the Results screen's
Column order and in the drawer's **Columns**. A column added or removed is unchanged (added ones still go after the
known ones; removed ones drop out).

### Code

- `web/src/editor/model.ts` (beside `itemColumns`):
  - `renamedColumns(before, after)`: for each block (`field:<id>`) and zone (`zone:<id>`) present in both, with as
    many columns before and after (`itemColumns`), every column whose name changed, old -> new (a `Map`).
  - `withRenamedColumns(meta, renamed)`: `meta` with each renamed name replaced in `columns`, in the string items of
    `resultLayout` (the `{fixed: ...}` items stay) and in the keys of `resultTitles.columns`; `meta` itself when
    nothing was renamed.

  ```ts
  export function renamedColumns(before: TemplateDocument["crator"], after: TemplateDocument["crator"]): Map<string, string> {
  	const byId = (meta: TemplateDocument["crator"]) => {
  		const map = new Map<string, string[]>();
  		for (const field of meta.fields ?? []) map.set(`field:${field.id}`, itemColumns({ field }));
  		for (const zone of meta.zones ?? []) map.set(`zone:${zone.id}`, itemColumns({ zone }));
  		return map;
  	};
  	const old = byId(before);
  	const now = byId(after);
  	const renamed = new Map<string, string>();
  	for (const [id, names] of old) {
  		const next = now.get(id);
  		if (!next || next.length !== names.length) continue;
  		names.forEach((name, index) => {
  			if (name !== next[index]) renamed.set(name, next[index]);
  		});
  	}
  	return renamed;
  }

  export function withRenamedColumns(meta: TemplateDocument["crator"], renamed: Map<string, string>): TemplateDocument["crator"] {
  	if (!renamed.size) return meta;
  	const rename = (name: string) => renamed.get(name) ?? name;
  	const next: TemplateDocument["crator"] = { ...meta };
  	if (meta.columns?.length) next.columns = meta.columns.map(rename);
  	if (meta.resultLayout?.length) next.resultLayout = meta.resultLayout.map((item) => (typeof item === "string" ? rename(item) : item));
  	if (meta.resultTitles?.columns) {
  		next.resultTitles = { ...meta.resultTitles, columns: Object.fromEntries(Object.entries(meta.resultTitles.columns).map(([name, title]) => [rename(name), title])) };
  	}
  	return next;
  }
  ```

- `web/src/editor/DrawerEditor.tsx` `update()` (the one place every panel change of the template goes through):

  ```ts
  const next = mutator(current.crator);
  return commit({ ...current, crator: withRenamedColumns(next, renamedColumns(current.crator, next)) }, options);
  ```

  (it was `commit({ ...current, crator: mutator(current.crator) }, options)`), with both helpers imported from
  `./model`. Undo and redo restore the whole template, order included, so they need nothing.

### In the main CRATOR

The same `update()` in `DrawerEditor.tsx` and the same `itemColumns` in `model.ts`, once item 32 is in (before it the
drawer saves no column order, and there is nothing to fix). No agent change: the agent reads what the drawer saves. A
template already saved with the old names keeps its wrong order until its columns are put in order again (the
drawer's **Columns** or the Results screen's Column order). No licence, telemetry or Mac difference.

### Guide

Nothing to change: the Guide already says a column keeps its place in the saved order; it is now true for a renamed
one.

### Verified

- New `web/tests/RenamedColumns.test.ts` (2 tests, added to `tests/run.mjs`): a renamed zone and a renamed value of a
  box with several values keep their place in `columns` and `resultLayout`, and their titles; a block or zone whose
  column count changed (a value added) renames nothing.
- Web tests 9 + 44 passed, `tsc` clean.

---

## Items 37-45: the owner's list of 14 November 2026 (SilverZone 2.4.0)

The owner ran 1,07,000 sheets on an office PC with the installed 2.3.3 and wrote a list (SilverZone `Knowledge`
ADR-056 to ADR-062 hold the measurements, the reviews and every decision; the facts below are taken from them). Each
item names what to port and what stays in SilverZone. The ADR named under each item is the canonical description; this
file says how to bring the main CRATOR to it.

## 37. Large runs: Start answers at once, the result files written by a process of their own

### What the owner asked

"When loading like 1 lakhs sheets, and pressing start processing, it takes a lot of time, like a lot. and it gets
confusing regarding the program is working or not." And: "when it was processed, the results tab didn't open ...
neither did the output excel formed. Large data should not do this to CRATOR." (SilverZone ADR-056.)

### Behaviour

- **Start answers at once.** The run exists from the click: the Process screen says *Preparing* with Stop, while the
  scans are listed once (`src/generic/sheet_list.py`: one walk, no `Path.resolve()` per file); the same list is handed
  to the bubble readers and the handwriting reader (no second listing).
- **The record is written as the sheets are read**, and the batch is on the Results list as soon as its record is in
  place, also before its result files exist.
- **The result files are written by a finish process of its own, in steps** (the run's handwriting kept, the check
  across sheets, the files, Access), recorded in the batch's `.crator/finish.json` (state, step, error), under the
  batch's files lock. The Process and Results screens say the step; a failed step says which and keeps what was done;
  **Save result files** is a job with its own progress. A full Excel worksheet (1,048,576 rows) goes on in
  "Results (2)" with the same header; Access limits are said, not raised.
- A quiet log; a growing log is read from where it was left; clean-ups run in the background.
- The locks of a batch, in this order only: the run, then the files, then run.json (a leaf). See ADR-056 item 22.
- **The handwriting reader works out each sheet's key once** (`src/generic/handwriting.py` `SheetKeys`, ADR-056
  addendum of 16 November 2026): none before a new reading's first sheet (before: `path_key` three times a sheet, and
  seven more a sheet later; at 1,09,080 sheets the first handwriting sheet 81.1 s after the click, now 6.8 s); the key
  itself is unchanged. Port it with this item.

### Code to port

`src/generic/sheet_list.py`; `src/generic/finish.py` (the steps, `finish.json`, the files lock, the files-behind note);
`src/generic/batch_lock.py`; `agent/finish_jobs.py`; `main.py --finish`; the run watcher's finish in `agent/app.py`
(`run_finish_process`); `src/generic/overlay.py` (the overlay function split from `load_run`); `agent/log_follow.py`;
the web's `RunSteps.tsx`, `web/src/lib/finishJob.ts` and `web/src/api/largeRuns.ts`.

### In the main CRATOR

Everything except the bundle plan and the after-run seam (SilverZone ADR-056 "For the main CRATOR"). The main CRATOR
has no `bundles.py` and no `result_files.py`: its `start_run` keeps its own refusals (an empty folder, the dated
folder), and `write_result_files` writes beside the record as `build_outputs` does there. `agent/run_end.py` can be
ported empty. No licence or telemetry change. Mac: shared code; a `mac_updates.md` entry for the finish process (a
second Python process at the end of a run) until it has run on a Mac.

### Guide

Process (the Preparing line, Stop, the finish's steps), Results (a batch whose files are being written, Save result
files as a job), Troubleshooting (a failed step).

### Verified

`tests/test_sheet_list.py`, `tests/test_finish.py`, `tests/test_files_behind.py`, `tests/test_run_handwriting_kept.py`,
`tests/test_large_runs_agent.py`, `tests/test_record_sink.py`; web `tests/LargeRuns.test.ts`. The 1-lakh run (15 November
2026, 1,09,080 sheets in 40 bundle folders, a private agent as the owner runs it): the first sheet read 0.1 min after
the click (before: 103-106 s), the bubbles done at 18.6 min, the handwriting at 63.3, the result files written at 65.2
(1.9 min after the handwriting); the agent stayed at 231-374 MB (before: 3.42 GB at the finish).

## 38. Results at a lakh of sheets

### What the owner asked

Item 7 of the same list (item 37): Results must open on a batch of a lakh of sheets, also while its handwriting is
still being read.

### Behaviour

- Each batch's list is an index on this computer (`<local data>/results-index/`, never in the batch folder), built once
  (right after a run, else at the first open, with *Preparing the list: n of m sheets*), updated when the record
  changes (a correction, a reading added, run.json), and dropped when the batch goes.
- The screen fetches only the rows in view; rows, counts and *n of m* always come from one version of the list.
- "Preparing" is never an answer that something was done (409 with the progress); a selection made on a list that has
  changed since is refused, never resolved on other sheets.
- A correction, a bulk action or its Undo made while a reading is being added to the list is written at once, beside
  that work; the list folds it in after.
- A damaged index is built again once; an index that cannot be kept on the disk is kept in memory (bounded, about
  512 MB for all batches), with a note above the list.
- While a reading or corrections are being added to a list already on the screen, its rows stay with one line
  (*Updating the list with the handwriting read: n of m sheets. The rows are shown as they were until it is done.*); a
  sheet's picture is answered at once from the list as last committed; a picture or a sheet refused for a moment is
  asked again by itself (while the list is updated, for as long as that lasts).

### Code to port

`agent/results_indexes.py`, `src/generic/results_index.py`; the `/runs/sheets`, `/runs/sheets/ids`,
`/runs/sheets/match`, `/runs/sheets/position`, `/runs/index` endpoints and the summary's `version` in `agent/api.py`;
the web's `web/src/api/resultsList.ts`, `web/src/lib/virtualRows.ts`, `web/src/lib/pictureRetry.ts`, the list in
`ResultsPage.tsx` and the retry in `SheetViewer.tsx`; the uninstaller's line that removes the indexes
(`build/installer/crator.iss`, `[UninstallDelete]`).

### In the main CRATOR

The same Results screen and the same record: port it with item 37 (SilverZone ADR-056 stage 2 and ADR-060, "For the
main CRATOR": everything). Evaluate's checked-sheet previews read the index (`IndexSheets`). No licence change.

### Verified

`tests/test_results_index.py`, `test_results_indexes.py`, `test_results_index_review.py`, `test_results_index_sessions.py`,
`test_results_index_closing.py`, `test_results_index_eval.py`, `test_results_index_merge.py`,
`test_results_index_readings.py`, `test_results_while_updated.py`, `test_overlay.py`; web `tests/VirtualRows.test.ts`,
`tests/ResultsListErrors.test.ts`, `tests/MomentaryRefusals.test.ts`. Measured on a record of 1,09,080 sheets
(15 November 2026, inside the agent): a list page with a filter 50 ms, a sheet 5 ms, a correction 14 ms, the summary
16 ms; beside 22 busy processes 76 / 8 / 16 / 25 ms. The list built from empty in 25 s (14% more than before the
guarantees of ADR-060: a durable build, content digests); the update after a whole reading 26 s. In the 1-lakh run
(15 November 2026, the owner's way, a Results page worked throughout): the first open 51.4 s while the run read (the
list built), later opens 0.46-0.50 s, a filter 0.07-0.13 s, a search 0.31-0.35 s, a sheet 0.14-0.18 s, a correction
0.36-0.41 s; through the end of the handwriting, the finish and the move 808 actions with no failure, no page error and
no broken picture, all 209 corrections saved; the finished batch's first rows in 0.24 s.

### Known, not fixed

A correction, a bulk action or its Undo that is the first request to look after a reading's `handwriting.jsonl` was
written again waits for the whole fold (`for_change` goes beside a fold only when one is already running; `use()` starts
it and, as an action, waits): in the 1-lakh run one correction at the finish's handover answered after 49.6 s (saved).
Stated as: "A correction made at the moment a reading's handwriting is put into a large batch's record can wait until the
list has taken that reading in: at 1,09,080 sheets about 25 s on a quiet PC and up to about a minute while the result
files are being written. It is saved. Corrections made after that moment are written at once." The fix (SilverZone
ADR-060, Next steps): one non-waiting look in `for_change` that starts the fold itself, then beside it; port the fix with
the index, not the limit.

Next, in this order after that fix (SilverZone ADR-060, Next steps; the owner asked why Results cannot show its first
rows at once when it shows only about 400):

- **Prepare the list before anyone asks.** The build already starts when the bubbles' record is in place (`prebuild`);
  a Results opened at that very moment waits for it (51.4 s at 1,09,080 sheets beside the handwriting; about 25 s on a
  quiet PC; 0.46-0.50 s once built). To add: the fold of the run's handwriting started by the agent when it lands in the
  record, not by the first request that looks; one non-waiting start, never a wait under a lock a screen needs.
- **Show the first rows at once when the list is not ready**: the first page (about 400 rows in the record's order)
  read from the head of the record with its handwriting and corrections; counts, filters, search, other orders and
  "n of m" when the list is ready; until then no filters, search, sorting, Select all, actions over the batch or a
  filtered selection, and no corrections; one line above the rows says so.

## 39. Result columns: the order kept safely in the template, ticks, columns left out, Replace on import

### What the owner asked

"The order and the names set in the results folder should also reflect in the edit templates too ... user can tick
the required columns and batch move it up and down ... columns can be disabled in the column order, by ticking them so
that they don't appear in the excel ... in the template set this order and names." (SilverZone ADR-058.)

### Behaviour and code

Port in this order (SilverZone ADR-058, "For the main CRATOR", has the full list of functions):

1. **The template's revision and the drawer's safe save**: a save names the revision it read; a template saved
   elsewhere since answers *template changed*; the drawer merges what does not conflict and asks for the rest
   (`library.file_revision`, `save(..., base_revision)`, `agent/template_saves.py`, `web/src/lib/templateMerge.ts`,
   `web/src/editor/templateSaves.ts`, `TemplateConflictDialog.tsx`, the `DrawerEditor.tsx` changes). The main CRATOR's
   drawer has the same bug (an older tab's save undid a column order saved from Results).
2. **Ticks and group moves** in Column order (`web/src/lib/columnMoves.ts`, `ColumnOrder.tsx`).
3. **Columns left out of the result files** (`result_layout` `hidden`, `export.visible_layout`, `set_result_layout(...,
   hidden)`, the web's eye and header mark).
4. **Use the template's order** (`src/generic/template_order.py`, `GET /runs/template-columns`).
5. **Replace on import** (a template with the name of one already here: Replace, a backup kept, or Keep both;
   `ImportReplaceDialog.tsx`).

### In the main CRATOR

It has no `Error`, `Handwriting To Check` or `Correction`: leave out `TEAM_COLUMNS`, those warnings and their tests; it
has no `result_files.py`. Not the owner's order in his template. Mac: a `mac_updates.md` entry for the Column order
window and the conflict dialog.

### Verified

`tests/test_template_saves.py`, `tests/test_result_columns_left_out.py`; web `tests/TemplateMerge.test.ts`,
`tests/TemplateSaves.test.ts`, `tests/ColumnMoves.test.ts`.

## 40. Offline handwriting faster on the processor, and on the graphics card

### What the owner asked

"Now that the local handwriting model has lot of work to do, its very slow, we need to make it much much faster ...
One possible solution is we run this on the GPU, if the computer supports it." (SilverZone ADR-059.)

### Behaviour

- **On the processor, every reading unchanged** (port now; ADR-059 step 1 items 1, 4, 5, 6 and 7): one ink analysis per
  box; OpenCV on one thread in the handwriting process; the checkpoint's batched fsync with its guarantee; a bounded
  window of sheets in flight; the reader takes the processors the bubbles and the JPG copies leave (`jpg.done`); and the
  flat memory (`hw_runloop.write_in_order`). Items 2 and 3 are about printed details: SilverZone only.
- **On the graphics card** (port after it has run in SilverZone for some weeks; ADR-059 steps 2 and 3): Settings' *Read
  handwriting on the graphics card* (Automatic / Off) and the Process screen's line saying where; NVIDIA, AMD and Intel
  adapters through DirectML (`onnxruntime-directml` in the package); the card's answers checked against the processor
  (each batch shape and one batch in 20 read on both; a value close to a decision read again on the processor; a card
  that answers wrongly is dropped and what it read unchecked is read again on the processor); the hybrid; a speed probe
  that drops a card slower than the processor would be. A small reading (under 300 sheets) stays on the processor.
  What the package must carry (SilverZone 2.4.0, the first build with it): `onnxruntime-directml` in place of
  `onnxruntime` in the build environment (never both: one `onnxruntime` folder; remove the old one first), and its
  `capi/DirectML.dll` beside onnxruntime's extension module, which loads it from there (Nuitka's own onnxruntime entry
  leaves it out: a package configuration of your own adds it), with DirectML's own licence in the notices.
- Measured in SilverZone (15 November 2026, sheets per second, steady, the owner's template as it ships): this PC
  (28 processors, RTX 4060) 45.3 with the card, 33.9 without, 22.0 with 2.3.3; six processors 26.0 / 15.8 (2.3.3 about
  9.7, 1,000 sheets of one batch); eight 29.0 / 21.5; four 11.7 / 9.6. *Balanced* and *Maximum* give the same on four,
  six and eight processors. A per-box variant was measured slower and is not built.
- **The speed probe in a real run** (found by the 1-lakh run, 15 November 2026; port the card with the fix): fed by the
  bubbles, no handwriting sheet had finished 60 s after the card started, the settle divided by that near-zero rate
  (about 1,200 s), and after it the next "with" window started in the future, so every probe made a long processor
  stretch: 72% of the sheets were read on the processor (about 30 a second; the card about 51). No reading was
  affected. The fix (SilverZone ADR-059, `hw_card.SpeedProbe`): the settle capped at 60 s, the "with" window never in
  the future and without dead time, at least 50 sheets in it before a probe starts, "no verdict" never a failure.
  Proven on 40,905 and 59,994 sheets through the agent: 88.7-89.1% read by the card, 0.6-1.0% in the probes' stretches
  (11-12 s each), every probe "faster with the card"; the handwriting 48-53 sheets a second after the bubbles. MBDL001
  (2,727 sheets): every sheet identical, no probe. Emulated four processors: 217 s with the card against 267 s without;
  the probe "as fast", the card kept.

### Code to port

Now: `src/generic/handwriting_local.py` (`_analyse`), `src/generic/handwriting.py` (the window, the checkpoint), the
reader's growth after the bubbles and the JPG copies (`jpg.done`, `agent/app.py`), `src/generic/hw_runloop.py`. Later: `hw_card.py`,
`hw_columns.py`, `hw_adapters.py`, the `LocalZoneReader` routing and the hybrid, the Settings switch, the Process line,
the packaging change (SilverZone ADR-059 "Packaging"), and Settings' graphics card panel with Check now (item 45).

### Verified

`tests/test_handwriting_speed.py`, `tests/test_hw_reader.py`, `tests/test_hw_agent.py`, `tests/test_hw_card.py` (with
`tests/fake_card.py`); web `tests/HandwritingCard.test.ts`. On the owner's four batches the processor's readings are
byte for byte 2.3.3's.

### Known (the card's speed probe, after the fix)

- The device record does not yet say why a run had no probe: a run always fed more slowly than the card reads keeps the
  card without a verdict (which is right), but the record does not name that reason.
- On a PC with a strong card and a very weak processor, the measure, sized by the card's rate, can leave the processor
  fewer than 50 sheets, so every probe gives no verdict (about 4% of the run's time spent on probes for nothing).
- On four processors, while the bubbles are read, the probe's corrected figure for the processor sits at the card's own
  rate: over a lakh of sheets on such a PC (about twenty probes) there is roughly a quarter's chance that the card is
  dropped, costing the handwriting's tail its 19%. Next step: no "slower" verdict from a window in which the bubbles were
  still being read.
- All three are SilverZone ADR-059's next steps; port the probe with them, or with their fixes when made.

## 41. "Do not read this value"

### Behaviour

A value of a template can be set **Do not read this value** in the drawer (`doNotRead`). Its box stays where it is, so
every other value is read exactly as before, and it is never read, on this computer or with AI: its column is blank on
every sheet, never flagged, and Results shows it as *not read*. The offline reader keeps its lines in the sheet's batch
plan and runs each batch without them (`LocalTextReader.read_groups_skipping`); a batch that lost lines and holds a line
near a decision is read again whole, so every decision is the processor's as before. AI is never asked about it
(`handwriting_plan.without_not_read`).

### In the main CRATOR

Port step 1 of SilverZone ADR-061 with its tests (`tests/test_do_not_read.py`, `tests/test_not_read_and_hints.py`).
Know: a line's reading depends on the other lines of its batch (padding to the batch's width); any change that adds,
removes or resizes a box changes other values, so a change meant to leave readings alone must keep the batch plan. Not
to port: printed values read once (printed details are SilverZone's).

## 42. AI's e-mail addresses tidied; a doubtful letter settled by another value

### What the owner asked

The e-mail address often matches the parent's name; "Ai can take reference from that, a little bit, but not sway by
it ... if this change makes it for the worse then leave it. Perform tests." (SilverZone ADR-062.)

### Behaviour

- **Port now**: an address AI reads for a value of kind E-mail address is tidied as AI's answer is laid over (spaces
  out when one address remains, dots and dashes cut from its ends, a misspelt `gmail.com` written `gmail.com`; other
  domains never changed); AI's own reading is kept beside it (`aiRead`) and Results shows *As read by the AI* (the
  `tidy_email` functions of `src/generic/value_checks.py`, with `tests/test_email_tidy.py`).
- **Port later**, after it has run in SilverZone for some weeks: an e-mail value may name another value of its zone
  (`hintFrom`); one letter the offline reader was not sure of is settled by that value only where the two look alike
  in handwriting; a letter is never added or left out, and the address is never made to match the name
  (`src/generic/name_hint.py`, with `tests/test_name_hint.py`).

## 43. Files replaced while they are read (Windows): never "missing", never failing written work

### What was found

On Windows a file cannot be opened at the instant another part of the program replaces it, and a file held open by a
reader cannot be replaced (Python's own `open` does not share deleting). The old code took a refused read for "no
file" or "empty": a refused read of `edits.json` returned no corrections, and the next correction rewrote the file
from that, dropping every other one; a refused read of a status file showed "Nothing is running". The same pattern was
found in `run.json`, `finish.json`, the files-behind note, the list of batches (`recent_runs.json`), a template's
`template.json`, the grading record and the move's state. It is a generic bug: the main CRATOR has the same readers.

### Behaviour

`src/generic/patient_io.py` (standard library only) and its rules:

- **Unread is never missing.** A refused open is tried again briefly; what still cannot be read raises, and is never
  taken for "missing", "empty" or "no corrections", nor cached or written back.
- **Patience by who waits.** A screen's request gives up after about 0.2 s and answers "try again in a moment" (409 or
  503 with words, never a bare 500); work nobody watches (the finish, the run's watcher, jobs, the list's build, a worker
  process) waits about 10 s rather than fail a step; code holding a lock a screen's request needs waits about 1.4 s at
  most, or lets the lock go between tries.
- **Bookkeeping after written work never fails it.** Once the files or a correction are written, a record that could
  not be written about them is said as a warning, never as a failure (a correction is answered saved; its audit line
  waits in `audit.waiting.jsonl` if `audit.jsonl` is held).
- Files written whole, then renamed (`status.json` too), each writer with a temporary file of its own.
- **AI's answers are never lost or paid for twice.** A Read with AI's merge that cannot put its answers into
  `handwriting.jsonl` (held, or written meanwhile) keeps them whole (`handwriting.ai-answers-<time>-<digest>.jsonl`,
  the digest of the file they were merged into); they are put in before the next reading or Google batch, only over
  that very file, under the batch's files lock; a merge holds a merge lock of its own (before the files lock) so
  that answers left as `.merging` by a merge that ended are adopted, never a live merge's.

Measured on the SilverZone PC (Microsoft Defender as it is): nothing but CRATOR's own readers and writers ever refused
an open or a replace; a reader's longest refused open 94 ms; a small file's writer at worst 1.17 s.

### Code to port

`src/generic/patient_io.py` and its callers in `src/generic/runstore.py`, `finish.py`, `results_index.py`,
`run_folders.py`, `library.py`, `src/engine/template_documents.py`, `agent/registry.py`, `agent/app.py` (the status file
and its lock), `agent/api.py` (the busy words; `put_kept_in`, `keep_merging`, `put_kept_answers_first`), the Read with
AI merge in `src/generic/handwriting.py` (`_run_ai_unsure_extraction`) and `MERGE_AT` in `src/generic/batch_lock.py`,
with `tests/test_shared_files.py`. SilverZone ADR-056 holds the design.

### Known, not fixed

At a lakh of sheets the list's build holds `sheets.jsonl` open for about 12 s and `load_run` about 7 s; a new run of
the same batch whose record swap meets them waits (the swap tries again for up to 3 minutes and the Process screen
says it waits) and, past its wait, says "process it again".
Reading in pieces with the file closed between them is the lasting fix (not built).

## 44. Generic bugs found beside the scan moves

- **Reading handwriting again from Results reads the batch's own sheets** from its record, not the folder as it is now
  (`run_handwriting_extraction`'s sheet list for `record_path`; the main CRATOR without `sheet_files`).
- **One browser window per scans folder**: a second tab processing the same scans folder is refused
  (`scans_in_use` in `start_run` and `compress/start`).
- Only if the main CRATOR takes the Google batch one day: its merge says why answers were left out instead of counting
  them as "skipped".
- **Know**, for any long file job run as a thread of the agent (a move, a copy, a hash of every scan): it shares the
  agent's Python with every request; keep request handlers light, or give it a process of its own as the finish has.

Not to port (SilverZone ADR-057): the moves to Processed_files / Error_files and the sheet count in the result file
names.

## 45. This computer's graphics card, in Settings, and Check now

### What the owner asked

15 November 2026: CRATOR should find any graphics card an office PC has and make it work, and show it (the idea from
another project of his: a staged diagnosis, a short real test, a refresh after a driver update, a fallback). SilverZone
ADR-059 item 36.

### Behaviour

- Under Settings' *Read handwriting on the graphics card*, a panel **This computer's graphics card**: every adapter
  Windows lists (maker, its own memory, its driver's version and date, for NVIDIA also NVIDIA's own number), the one
  Automatic uses and why not each other one, and whether this copy has the graphics-card part (DirectML's library in
  the onnxruntime package; the agent never imports onnxruntime for it). A fraction of a second, no card process.
- **Check now**: a job that runs `main.py --hwCheck` in a worker on the run's own card path (the card process, its
  named lock, every batch shape checked against the processor), reading generated test sheets (invented words, never a
  scan) on the card, on the processor, and on the card again; every value of the card's readings must be the
  processor's; the speed is said as measured on those sheets. The last check is kept (`graphics_card.json` in the
  agent's data folder) and shown while the same card is the one Automatic uses.
- Never beside a reading: refused while a run or a Results handwriting job is going on; a run or a Results reading
  that starts stops a check first (`stop_for_run`, under the check's own lock, at most 20 s for its processes).
- It reports only: what a run does with the card is unchanged.

### Code to port

With the card (item 40, "Port later"), as one piece: `src/generic/hw_check.py`, `agent/graphics_card.py` (its router
and the `GraphicsCheck` built in `create_app`, `stop_for_run` at a run's start and in Results' handwriting job), the
`--hwCheck` dispatch in `main.py` (before the argument parser, like `--self-test`, so a frozen runner reaches it),
`web/src/api/graphicsCard.ts`, `web/src/components/GraphicsCard.tsx` (one line under the switch in
`SettingsPage.tsx`), the Guide section `settings-graphics-check` and its Troubleshooting line. Without the card part
(plain `onnxruntime`) the panel says the graphics-card part is not installed and starts nothing, so it can ship before
the packaging change. Mac: DirectML is Windows' own; on a Mac nothing is listed or offered and the processor reads.

### Verified

`tests/test_hw_check.py`, `tests/test_graphics_card_agent.py`; web `tests/GraphicsCard.test.tsx`. The real check on the
SilverZone PC (RTX 4060, 16 reader processes, 15 November 2026): ready, "about 3 times as fast as the processor on
CRATOR's test sheets"; 128 test sheets read twice on the card and once on the processor, all 1,536 values the same;
10 checks against the processor within the limit; 127.0 test sheets a second on the card, 38.2 on the processor; the
check took 9.5 s (the card's start 0.6 s), the button was busy 15.3 s; with the card's lock held by another process
the answer was "in use" after 0.3 s; nothing left behind.


## 46. Sheets scanned upside down are read, copied and shown upright

### What the owner asked

22 November 2026: "Is it possible to rotate the omr to the correct position, if its rotated 180 degrees. It will not
be rotated 90 degrees ... make it efficient and fast". A sheet scanned upside down must be read exactly as if scanned
upright (bubbles, codes, handwriting, everything), its JPG copy saved upright, Results showing it upright; the scan
never changed; an upright sheet never turned. SilverZone ADR-063.

### Behaviour

- Before: the corner marker is the same in every corner, so a turned scan straightened onto an upside-down page with
  a square frame and was read silently wrong (on 300 of the owner's sheets turned: none refused, every answer and
  every barcode wrong). One real upside-down scan was in his batches.
- After the frame is found, the page is compared with the template's picture (`reference.jpg`) as it is and turned
  180 degrees: the share of the picture's ink within one pixel of the page's ink at 192 x 192 (0.25 ms a sheet).
  Clearly turned (wins by `TURN_MARGIN` 0.15 and reaches `TURN_FLOOR` 0.40): the grey scan is turned (`cv2.rotate`)
  and straightened again, kept only when that page is clearly upright; the turn is folded into the scan -> page
  matrix, so the record's `M` and every later cut from the scan (handwriting, the printed check, Results, AI crops,
  Evaluate's checked sheets) give the upright pixels, identical to an upright scan's. A frame the checks refuse is
  tried turned when its page lines up better turned. Not clear either way: read as scanned, as before, with
  `"orient": [upright, turned]` in the record. A template without a picture: no test.
- Measured (7,138 sheets of three batches, as scanned, turned losslessly and turned as JPEG: 21,349 pages): right way
  >= 0.502, wrong way <= 0.365, gap >= 0.259; no wrong decision with any rule from 0.05/0.30 to 0.20/0.45. The
  constants' comment in `orientation.py` says so; re-measure them on the main CRATOR's own sheet designs before
  trusting them there (a page that looks the same turned gives "not clear", never a wrong turn).
- Record: `"turned": 1` on a turned sheet only (an upright sheet's record byte for byte as before); `run.json`
  `turned` / `orientUnsure` counts when not 0. Process's finished panel: "N sheets scanned upside down: read and shown
  upright."; Results' sheet panel: "Scanned upside down: read and shown upright". No flag, no status change.
- The JPG copies made with a run: after the last copy the job (still running) waits for the bubble reading to end,
  then makes the copy of each sheet the run's record marks turned again, upright, from its scan; every copy is put in
  place in one step (`patient_io.replace_patiently`), never seen half written; the scans move after the run waits for
  it. **JPG copies made without reading (the main CRATOR's Tools compression, SilverZone's compress only) have no
  template and keep the scan's orientation.**
- A record made before this keeps what it holds (Results, Read handwriting again): such batches must be processed
  again. Auto-calibration is not changed (it straightens without the frame check).

### Code to port

`src/generic/orientation.py` (new); `src/generic/runner.py`: `straighten_checked` = `_straighten_frame` (the old body,
with `first=` handing over a refused frame) then `orientation.settle`; `SheetProcessor._process` writes `turned` /
`orient`; `GenericRun._run` the counts from `RecordSink.orientation_counts` (`src/generic/record_sink.py`);
`src/generic/frame_check.py` `LazyReference.orientation`; `src/engine/sheet.py` `Straightened.turned` / `orient`;
`agent/api.py` `run_sheet` `turned`; `agent/app.py` `read_run_counts` `turned`; web `SheetDetail.turned`,
`RunStatus.turned`, one line each in `ResultsPage.tsx` (sheet head) and `ProcessPage.tsx` (finished panel); Guide
sections `process-upside-down`, `results-viewer-upside-down`. `src/tools/jpg_compressor.py`
`compress_image_file(turn=)` and its one-step replace. Only with copies made beside a run (not in the main CRATOR
today): `src/generic/turned_copies.py`, `upright=` through `begin_compression` / `run_compressor_job` /
`turn_copies_upright`, `reading_ended` in `start_run`.

### Verified

`tests/test_upside_down.py` (19; the last one goes through the agent with SilverZone's bundle layout, copies and the
scans move). The owner's three batches old against new: every record byte for byte the same except the one sheet
really scanned upside down. 300 sheets upright against turned (lossless), on a private agent: every cell of the CSV,
Excel and Access files the same but the scan's full path; every Results picture of a turned sheet byte for byte its
upright twin's.

## 47. The Access database garbled every non-English letter (a generic bug)

Not from an owner's list: found on 23 November 2026 while the SilverZone Access file was changed to `.mdb` (that change
is SilverZone-only, not to port). The main CRATOR has the same writer (`src/tools/access_export.py`).

### What was wrong

`src/tools/access_export.py`, the first way (`_create_access_database_with_text_isam`: Access imports a copy of the
CSV through the Text ISAM, `SELECT ... INTO ... FROM [Text;...]`). `_write_text_isam_import_files` writes that copy in
UTF-8 but its `schema.ini` said `CharacterSet=ANSI`, so Access read the UTF-8 bytes as Windows-1252: every letter
outside English came out garbled in the database (an accented Latin letter as two or three other characters, a Devanagari
word as a run of `à¤...`). CSV and Excel were right. The other two ways (Access row inserts, ADOX over ACE) were right,
but they run only when the first fails, so on a PC with Access every database had it. Measured with f893cf7's writer
(SilverZone, the same code as the main): 3 of 3 invented non-English values garbled in the `.accdb`.

### The fix

One line in `_write_text_isam_import_files`: `CharacterSet=65001` (UTF-8, the encoding the file is written in) instead
of `CharacterSet=ANSI`. Nothing else changes: the same table, columns, Long Text fields and values for English text.

### Verified

A test writes invented values with non-English letters (accented Latin, and Devanagari letters with vowel signs) through
each of the three ways and through the whole export, reads the database back through ACE OLEDB read-only and finds every
value equal to the CSV (SilverZone `tests/test_access_mdb.py::test_each_way_writes_a_jet4_mdb_equal_to_the_csv`, in a
process of its own; on a PC without Access it skips). With `CharacterSet=ANSI` put back, the text import and the whole
export fail it and the other two ways pass. In the main CRATOR the database is an `.accdb`: port the test without the
SilverZone `.mdb` checks (the header and engine-type lines) and with the `.accdb` name.

## 48. The offline handwriting reader gets 3/8 of the processors (up to 16); Maximum is Balanced beside it

### What the owner asked

23 November 2026, after 2.5.0 on his office PC (16 logical processors) showed no speed improvement: use the whole PC,
with no change of quality in any way. SilverZone ADR-059's addendum of 23 November 2026 (work package WP-S). The part
to port is the reader's share and Maximum; the JPG copies' part is SilverZone-only (copies on Process, ADR-054).

### Behaviour

- `agent/cpu_budget.py` `calculate_cpu_budget`, offline handwriting on, a computer of at most 16 logical processors
  (`SPLIT_MOST`): reader processes `max(2, round(3n/8))` (`READER_SHARE`; was `max(2, round(n/4))`): 6 processors 2,
  8 3, 12 4, 16 6. Above 16 the old rule stays (on SilverZone's 28-processor PC with efficiency cores 10 readers were
  slower than 7). The bubble workers get the rest as before (minus Windows' one and the AI reserve); Balanced by the
  same 65 % rule. Maximum is Balanced while offline handwriting runs, on every computer (`MAXIMUM_ABOVE_BALANCED = 0`):
  more bubble workers starved the reader on a computer with efficiency cores and gave nothing on 16 processors.
- Why: the reader needs about as much processor time as the bubble workers (on SilverZone's emulated office PC, with
  the card: bubble workers about 170 processor seconds for 2,092 sheets, the reader about 160). With a quarter of the
  machine it fell behind as soon as the bubble reading got faster, and the run ended with it.
- Measured in SilverZone (the reading of the same sheets, emulated computers, two runs each, with its JPG copies
  below normal priority): 6 processors -38 %, 8 -53 %, 12 -16 %, 16 -7 %, 16 with the card off -6 %.
  Most of the gain on 6 and 8 processors came from the copies no longer taking four processors; in the main CRATOR
  (no copies beside a run) re-measure the reader's share on its own templates before trusting the numbers, keeping the
  rule's shape.
- Readings are not touched: every value of every sheet the same with any split (records, CSV, Excel, Access compared).

### Code to port

`agent/cpu_budget.py`: `READER_SHARE`, `SPLIT_MOST`, `MAXIMUM_ABOVE_BALANCED` and the lines that use them (the
offline reserve; Maximum capped at Balanced when `offline_handwriting`). Not to port: `jpg_below_normal`, the JPG
branch of `calculate_cpu_budget`, `src/utils/power.yield_to_reading` / `thread_priority`, `run_compressor_job`'s
`yield_while` and `reading_goes_on` (SilverZone's copies beside a run).

### Verified

`tests/test_cpu_budget.py` (the table for 1, 2, 4, 6, 8, 12, 16, 20, 28, 32 processors; above 16 the old Balanced;
Maximum never above Balanced with offline handwriting; without it nothing changed), `tests/test_handwriting_speed.py`
(the reader's final count:
Maximum taken as Balanced). In the main CRATOR drop the copies' columns from the table test.

---

## 49. The Process screen made plain: one handwriting choice, the run in one panel with one clock

### What the owner asked

23 November 2026 (SilverZone ADR-067, work package WP-U): "after selecting offline only, I can still select Read
offline first, then send to AI too. Then what's the meaning of offline only ... these options are very confusing and
overlapping"; "the explanations ... are too long"; "only one time elapsed ... the timer should run till all processes
are done"; "each process ... should have its own speed and time left"; "when the processing for one thing is complete
... it takes a lot of time to tell its complete, it feels stuck there".

### Behaviour

- **One choice** instead of Handwriting (As set in the template / Offline only / Off) plus the switch and its
  checkbox: **With AI check** (read on this computer, then AI: in the main CRATOR the unsure pass after the reading, or
  AI during the reading), **Without AI**, **Don't read**, one short line under each; the main has the same
  contradiction (Offline only with "Send unsure sheets to AI" on sends sheets to AI). Saved choices become the one
  choice once with the same request (keep the earlier fields in step for an older build).
- **A bug to fix there too**: the screen asks `GET /system/paths` for the worker split of a reading with AI
  (`handwritingOffer(template, "template", ...)`) while the switch makes the request read offline: build the request
  and the budget question from one plan (`runPlan`), so they never disagree. In SilverZone, with JPG copies, 6
  processors got 1 bubble worker instead of 3, 8 got 2 instead of 4, 12 got 5 instead of 7.
- **The run in one panel**: rows Reading sheets, Handwriting, Result files (the main has no JPG copies, Google batch or
  moves rows), each with its count, speed over the last 30 s, rounded time left, what it does or waits for, "Done in
  ..."; one clock from Start to the last part; the agent's status `times`; the reader's "Saving the readings" line
  between its last sheet and its record (the bubble count stood at 100 % with nothing said).
- Shorter words everywhere on the screen; Processing performance only in Settings.

### Code to port

`web/src/lib/handwriting.ts` (`runPlan`, `handwritingRows`; drop the `aiBatch` branch or map it to the unsure pass),
`web/src/lib/handwritingMode.ts` (map the main's switch and checkbox instead of `aiAfter`), `web/src/components/ChoiceList.tsx`,
`web/src/components/RunPanel.tsx` and `web/src/lib/runParts.ts` (without the copies, AI batch and moves rows),
`web/src/pages/ProcessPage.tsx` / `SettingsPage.tsx` hunks, `web/src/styles/pages.css` (the choice list and run panel
section), `agent/app.py` (`run_times` in status.json), `src/generic/runner.py` (the stage line). Not to port: Save JPG
copies in (`copies_folder_problem`, `copiesDir`), the JPG stage, the `--noFiles` words, `correctionAi` (SilverZone only).

### Verified

`web/tests/ProcessPlain.test.ts` (requests old against new for every saved choice; the split; the run panel's parts,
clock and words), `tests/test_process_tab.py` (times, stage line, the offline split from the agent). In the main CRATOR
rebuild the request table from its own earlier screen.

---

## 50. A cell that names a column names it by its title in the files (a generic bug)

### What the owner asked

1 December 2026 (SilverZone 2.6.1, ADR-069, work package WP-W): his ERP reads the result files' columns by the titles he
gave them ("Please change the column name to these, make no mistake."): `Parent_Name_Handwritten`, `OMRStatus`,
`Review_Notes`, `Handwriting_To_Check` and others, set as titles in his template (`resultTitles`, item 32), the columns'
own names unchanged.

### What was wrong

The titles changed the header only. `Handwriting To Check` and `Review Notes` named a column by its own name
(`export.to_check`, `export.notes_for`), so a renamed column was called one thing in the header and another in the
cells: `Parent_Name_Handwritten` over a cell saying `Parent's_Name_Handwritten`, and "Class/Sec/Serial_No_barcode: Code
not read" under a `Class S No` header. The main CRATOR has the same code (item 32's titles, the same two functions).

### The fix

`src/generic/export.py`: `column_titles(summary)` (the template columns' titles as the header cleans them,
`result_layout.clean_titles(...)["columns"]`); `notes_for(sheet, titles)` and `to_check(sheet, zone_columns, titles)`
name a column by `titles.get(column, column)` ("column: note", "Edited: ..."); `table_rows` passes them. Every writer
goes through `table_rows` (CSV, Excel, Access from the CSV, the streaming writer, the export of selected sheets), so one
change covers them. A note that names columns in its words gets them too: SilverZone's settled-letter note
(`name_hint.note_text`, `titled_note`, item 42 later); in the main, look for any other issue message built from a column
name. Results on screen keeps the columns' own names. Without titles nothing changes.

### Verified

SilverZone `tests/test_titled_cells.py` (without titles as before; with titles every writer, every named column a header
column, the record keeping the names). On three real batches, 2.6.0 against 2.6.1: without titles CSV byte for byte,
Excel and Access cell for cell; with titles only the Review Notes cells naming a titled column differ, each by the name
turned into its title. In the main CRATOR there is no Handwriting To Check column (in-house); port `notes_for` and the
test without it.

---

## 51. Once AI has read a run: say so, and never an easy second payment (a generic bug)

### What the owner asked

9 December 2026 (SilverZone 2.6.3, ADR-071, work package WP-G). On 8 December an office PC sent a bundle of 90,846 sheets
to Google in one batch; Results then still showed the batch's unsure values with **Google batch** and **Read with AI**
beside the error count, so the unsure sheets were read at once (6,930 sheets, full price) and the whole run went to Google
a second time ($27.93) until the prepaid credit ran out: about Rs 3,000 for answers the run already had. The owner:
"anyone can make this simple mistake ... It still said errors hai read with ai ... better communicate to the user."
The main CRATOR has the same Results screen and the same Google batch (item 33 and after).

### What was wrong

After a finished batch the review screen offered the same paid buttons as before it (the unsure strip's **Google batch**
and **Read with AI**, the menu's batch and "Read the boxes set to AI with AI"); "unsure" then means AI's own doubts. The
only sentence saying AI had read the run was a strip that could be closed for good; no question said the sheets already
had AI's answers, how many would go, or the cost, and Enter confirmed. The agent sent a second batch of the whole run on
any request, and its record replaced the first's in `run.json`. Error sheets were never sent or counted (`batch_columns`,
`unsure_columns`), but the screen did not say they are scan problems AI cannot read.

### Behaviour

- Once a run has AI's answers (its Google batch, its unsure sheets read at once, or a reading of the boxes set to AI with
  AI: `run.json` only), Results shows a notice **AI's answers are in.** for as long as it has them: when, how many sheets,
  the cost (measured, or *about* where CRATOR recorded none), the sheets AI could not read, and, when there are error
  sheets, that they are scan problems AI cannot read (also the errors count's tooltip).
- The sheets a finished batch could not read are offered on their own (**Read this sheet with AI (about ₹1)**): read at
  once, only those, added to the batch's record; no re-send.
- Nothing that pays again is a plain button: the unsure line says *still unsure after AI read them ... for a person*,
  without buttons; the sends stay in the ⋯ menu marked *(paid)*, each behind a question with what AI already did, that
  the sheets already have answers, how many would go and about what cost, Cancel the default. The agent refuses such a
  send (409, in words with the count and the cost) unless the request says `resend: true`. First sends are as before.
- Estimates: the product's price for 1,600 tokens in and 80 out a request (half in a batch), the screens' rupee rate,
  rounded up and said "about"; the main CRATOR shows dollars or its own currency as it does today.

### Code to port

- `src/generic/ai_resend.py` (new: `answers_in`, `done_words`, `refusal`, `local_time`).
- `src/generic/ai_batch.py`: `INR_PER_USD`, `REQUEST_TOKENS`, `estimate_usd`, `about_rupees`, `spent_rupees`, `ONLY_FILE`,
  `read_only`, and the `only` filter in `prepare_batch`.
- `src/generic/results_index.py`: `Index.count_sheets`.
- `agent/ai_batches.py`: `at_once`, `failed_sheets`, `failed_read`, `added_to_record`; mode "failed" in `start`,
  `_repack`, `_pack`, `_values_round`, `_merge_parts`; `brief()`'s `failedRead` and mode; `_finish` keeps an earlier
  record under `earlier`.
- `agent/api.py`: `ai_done` (the summary's `aiDone`), `resend_plan`, `refuse_resend`, `GET /api/runs/ai-resend`, the guard
  in `POST /api/runs/ai-batch` (with `failed: true`) and in `start_handwriting(..., guard=True)` from
  `POST /api/runs/handwriting`; `begin_ai_batch` mode "failed".
- `web/src/lib/aiResend.ts` (new), `web/src/lib/aiBatch.ts` (`doneText` for mode "failed"), `web/src/api/platform.ts`
  (`AiDone`, `AiResendPlan`, `getAiResend`, `startAiBatch`'s and `startRunHandwriting`'s optional fields: without them
  the requests are byte for byte as before), `web/src/pages/ResultsPage.tsx` (the notice, the menu, the question).
  The main CRATOR has no `Handwriting To Check` column (in-house): word the still-unsure line for its own files.

### Verified

SilverZone `tests/test_ai_resend.py`, `web/tests/AiResend.test.tsx`; a headless check of Results in the 8 December state;
against 2.6.2, the same first sends (the Process screen's and Results', a run with a correction window, corrections only)
give the same requests to Google byte for byte, the same results.csv and handwriting.jsonl, the same record.

---

## 52. A sheet of another form is not read as if it were right, and a warning before the run (a generic gap)

### What the owner asked

22 December 2026 (SilverZone 2.8.0, ADR-073). One sheet of the owner's batches was printed on another
form of the same family and its wrong answers were exported. He agreed that such a sheet becomes an error, and asked for
"a small warning, by comparing the first input file when the user selects the folder with the template".

### What was wrong

Forms of one family have the same corner marks, so a sheet of another form straightens well and its frame is square. The
frame check (ADR-035) compares the print only when the frame is not square, and the upside-down test's answer "not clear"
was acted on by nothing. A wrongly chosen template gave a finished batch of wrong answers without a word.

### Behaviour

- A page that the upside-down test finds "not clear" is compared with the template at its bubbles. When other print stands
  there, the sheet gets the existing "flag" of the frame check, with its own reason. Pale, covered and damaged sheets of the
  right form stay as they are; without corner markers, a usable picture or 20 bubbles nothing is asked.
- On Process, once a template and a folder are chosen, the first sheet is judged in the background exactly as the run will
  judge it, and four more when it does not fit. When nearly none fits, a note under the template says so, with what happens
  and, when it is clear, which template of the list does fit. It never blocks Start and says nothing when it cannot tell.

### Code to port

- `src/generic/form_check.py` (new), the picture's bubbles in `src/generic/frame_check.py` (`LazyReference`), and in
  `src/generic/runner.py` `SheetProcessor.align` and `compares_print` (the run and the look share `align`: keep it so).
- `src/generic/form_look.py` (new), `sheets_in_order` and `folder_entries` in `src/generic/sheet_list.py`,
  `agent/form_looks.py` (new), `GET /api/batches/form` in `agent/api.py`, in `agent/app.py` the feature `formLook` and the
  stops at Start and at exit, and the quiet path in `agent/log_filters.py`.
- `web/src/lib/formLook.ts`, `web/src/components/FormLook.tsx` (new), `web/src/api/platform.ts` (`lookAtForms`),
  `web/src/pages/ProcessPage.tsx` (the note and the Ready list's `caution`), `web/src/styles/pages.css` (`.form-look`,
  `.ready-item.caution`), the four texts of `web/src/pages/ResultsPage.tsx`, and the Guide sections
  `process-template-other-form`, `troubleshooting-other-form` and `troubleshooting-wrong-template`.
- Found by the review and part of the code above: `_around` and `moved_likeness` in `form_check.py` (a calibrated
  template's picture has its bubbles beside the boxes; without this, right sheets become errors), `changed` in
  `sheet_list.py` with the `times` of `form_look.look` and `agent/form_looks.py` (the answer is kept only while what was
  looked at stays the same), `useFormLook`'s `askAgain`, and the error sheets' words in `web/src/lib/aiResend.ts`.
- **Decide first in the main CRATOR**: "flag" there means *needs review* with the answers in the files; the status `error`
  with blank answers is SilverZone's rule. Either make this one case an error, or change the note's words ("nearly all
  sheets become errors, with no answers in the result files") and the Guide to say what the main CRATOR does.
- The main CRATOR has no bundle folders: the look at each folder of the scans folder works for any sub-folders. Where the
  scans are not moved after a run, leave step 1 of `troubleshooting-wrong-template` out.

### Verified

`tests/test_other_form.py`, `tests/test_form_look.py`, `web/tests/FormLook.test.tsx`; the owner's 22 batches (23,651
sheets): one sheet changes, the one of the other form, and no right folder and template warns, whichever sheet comes first;
of 6,451 readings with a wrong template 91 % become errors and 99 % of the folders' possible first sheets warn.

---

## 53. PLANNED, not built: several input folders

### What the owner asked

26 December 2026, for the next update: "Add the option to allow multiple input." Noted only; to be started on the owner's word.

### What matters for the main CRATOR

- A run has one scans folder there too: one `inputDir` in the record, and each sheet's path below it is its key. Two folders that hold
  sheets of the same name must never share a key or a place in the output.
- Open: one batch for all chosen folders, or a batch for each, run one after the other. The SilverZone answer decides what
  is built first; the main CRATOR can offer the same.
- SilverZone only, not to be ported: naming by bundle folders, and Processed_files / Error_files.

---

## 54. PLANNED, not built: an output folder on a network drive that disconnects

### What the owner asked

26 December 2026: "The final destination drive might be in the NAS and it might disconnect due to internet disconnection, So
recognize when this happens and make a backup for it, So it may be able to continue from where it left off." Noted only.

### What matters for the main CRATOR (a generic gap)

- The run's record is written in the output folder while the sheets are read. What happens when that drive goes away in the
  middle has not been tested: test it before anything is built.
- A drive that is out of reach is not a missing file: Windows' error number says which (SilverZone 2.8.1, `OUT_OF_REACH`
  in `src/generic/ai_batch.py`).
- Plan: keep the results and the record on the computer's own disk while the drive is away, go on, then copy and check them when it is
  back; take the batch's lock again first. Never a second copy of the scans.
- The same work would let a reading go on after Stop, a crash or a power cut (inspection item E5, the owner's open decision).

---

## Checklist after porting

In the SilverZone edition after items 1-12: Python suite 11,408 passed (9 skipped, 2 expected failures), web tests
9 + 12 passed, `tsc` clean, Guide check clean (16 chapters, 637 ids, 72 screenshots). After items 13-18: Python suite 11,425 passed (9 skipped, 2 expected failures),
web tests 9 + 16 passed, `tsc` clean, Guide check clean (16 chapters, 638 ids, 72 screenshots). After item 19:
Python suite 11,434 passed (9 skipped, 2 expected failures), Guide check clean. After item 20: Python suite 11,405
passed (9 skipped, 2 expected failures) without the 42 tests that compile the native launcher (Microsoft Defender
blocked it that night, see the SilverZone Open Questions), which then passed on their own (42 passed). After
the speed fix of item 11 (`ac79c86`): Python suite 11,448 passed (9 skipped, 2 expected failures), the native-launcher
tests included. After items 21-23 (with the SilverZone-only changes of the same day): Python suite
11,459 passed (9 skipped, 2 expected failures), web tests 9 + 17 passed, `tsc` clean, Guide check clean (16 chapters,
640 ids, 72 screenshots). After items 26-28 (8 November 2026): Python suite 11,550 passed (9 skipped, 2 expected failures), web tests 9 + 25 passed,
`tsc` clean, Guide check clean (16 chapters, 642 ids, 72 screenshots). After item 29: Python suite 11,570 passed (9 skipped,
2 expected failures), Guide check clean. After item 30: Python suite 11,572 passed (9 skipped, 2 expected failures), web
tests 9 + 25 passed, `tsc` clean, Guide check clean. After item 31: Python suite 11,602 passed (9 skipped, 2 expected failures), web
tests 9 + 30 passed, `tsc` clean, Guide check clean (16 chapters, 644 ids, 72 screenshots). After item 31's afternoon changes:
Python suite 11,607 passed (9 skipped, 2 expected failures), web tests 9 + 31 passed, `tsc` clean, Guide check clean.
After items 37-45 (SilverZone 2.4.0, 15 November 2026, last tip `922d185`): Python suite 12,765 passed (9 skipped, 2
expected failures; 9 of them passed alone: the installer test needs a source folder of ordinary depth, the 8 updater
redirect tests no proxy variables), web tests
9 + 136 passed, `tsc` clean, Guide check clean (16 chapters, 655 ids, 71 screenshots).

1. Python: the new tests (`test_ai_instructions`, `test_ai_key_precedence`, `test_handwriting_grow`, `test_column_order`,
   `test_output_folder_warning`, `test_marker_repair`, `test_handwriting_empty_box`, `test_handwriting_dash`, `test_field_review_flag`, the additions to
   `test_handwriting_choice`, `test_ai_unsure` and `test_runstore`; for items 26-28 `test_value_checks` and the changes
   to `test_handwriting_offline`; for items 29-31 the additions to `test_handwriting_empty_box` and `test_value_checks`,
   and the name and readers-disagree tests listed under item 31; for item 32 `test_result_layout` and the tests listed
   under it; for items 33-35 `test_ai_key_store`, `test_template_sheet`, `test_folder_window`, `test_browser_tabs`,
   the `conftest.py` guard `no_real_agent_lock` and the changes to `test_run_server`, `test_update_hardening` and
   `test_versioned_updater`; for items 37-45 the tests listed under each item) and the full suite.
2. Web: `npx tsc --noEmit -p web`, `npm test` in `web` (note: `tests/ReadingSettings.test.tsx` counts the reading
   settings' buttons; adjust only if the main CRATOR's option count differs; `tests/LayerOrder.test.ts` is new and is
   added to `tests/run.mjs`; so is `tests/VirtualRows.test.ts`, items 26-27, `tests/ResultColumns.test.ts`, item 32,
   `tests/RenamedColumns.test.ts`, item 36, and for items 37-44 `tests/LargeRuns.test.ts`, `tests/ResultsListErrors.test.ts`,
   `tests/MomentaryRefusals.test.ts`, `tests/TemplateMerge.test.ts`, `tests/TemplateSaves.test.ts` and
   `tests/ColumnMoves.test.ts`; `tests/HandwritingCard.test.ts`, `tests/GraphicsCard.test.tsx` and `tests/NameHint.test.ts`
   with the parts ported later).
3. Guide: `node tools/guide/check_content.mjs`; retake the two Settings screenshots (`cap_tools_settings.py
   settings-gemini settings-ai-on`, then `convert.py`). The drawer and Process screenshots that show the changed panels
   (Layers note, link buttons, handwriting values, the cost-saving switch) can be retaken with the full demo
   (`make_guide_demo.py`, `make_copy.py`, `dev_agent.py`, Vite, `cap_drawer.py`, `cap_process.py`).
4. Browser, against an isolated agent (`CRATOR_USER_DATA` and `CRATOR_AGENT_PORT` set, `?agent=<port>` in the page URL,
   `CRATOR_NO_BROWSER=1`): the checks listed under each item. Answer `GET/PUT /gemini/settings` in the browser test
   rather than letting a test save a key, and never start a run that reads AI boxes.
5. Release notes for items 26-31 (the next main release): Results lists every sheet of a batch (no more "Showing the
   first 400"); each handwriting box has a kind of text, with a new **Mobile number**, and can flag a value that is
   not an e-mail address or mobile number (offered, not ticked); a box with several values can have a box for each
   value, read offline value by value; scanner streaks and a printed box's side no longer make a blank box "unclear",
   and AI's long dash for "none" is written "-"; a sheet sent to AI gets every value of its boxes set to AI from AI;
   a mobile number AI reads differently from a sure offline reading is flagged **Readers disagree**; a batch can be
   given a name (Process **Name**, Results **Rename…**), shown on the Results list; every column of the result files,
   CRATOR's own (File, Status, File Path ...) too, can be moved and given another title in the files, on the Results
   screen and with **Columns** in the drawer, and the Layers list follows the order saved for the template; an AI key
   pasted in Settings is saved on Windows (it was refused); a template can show another scan of its sheet (**Change
   sheet**, **Add sheet** for a template without one), lined up as every sheet is; one folder window at a time, opened
   in front, and CRATOR opens a browser tab only when it is started (not after an update or for a quick second click);
   after **Exit CRATOR** the tab stays closed; a column renamed in the drawer keeps its place in the result files (item 36).
   Release notes for items 37-44 (the parts ported now): a large batch starts at once (*Preparing*, with Stop) and its
   result files are written after the reading in steps the Process and Results screens name, a failed step said and
   **Save result files** shown with its progress; a full Excel worksheet goes on in "Results (2)"; Results opens a
   batch of a lakh of sheets and keeps its rows on the screen while a reading or corrections are added; the column
   order saved from Results is kept in the template and never undone by another tab (a drawer that saved meanwhile
   merges or asks), columns can be ticked and moved together, left out of the result files, or put in the template's
   order, and importing a template with the name of one already here offers Replace (a backup kept) or Keep both;
   offline handwriting is faster on the processor, with every reading the same as before; a value can be set **Do not
   read this value**; AI's e-mail addresses are tidied (spaces, dots at the ends, a misspelt gmail.com), AI's own
   reading shown beside; a file being written by one part of CRATOR is never taken by another for missing or empty;
   reading handwriting again from Results reads the batch's own sheets; a second tab processing the same scans folder
   is refused.
   Earlier release notes (items 1-25): result columns now follow the Layers order for drawer templates without a saved order, and the
   Layers can be dragged into any order; the AI key is pasted in Settings (the key file still works; the newer key
   wins); Process asks before replacing any results; Results: Enter steps through a sheet's problems and an answer's
   key picks it; OK sheets open on the whole page; blank handwriting boxes drawn taller than their printed box are no
   longer flagged, and the unsure-AI pass clears blanks AI is sure of; a dash for "none" reads as "-" without a flag;
   a batch's "possibly crossed out" notes keep the same order every time it is opened or saved.
