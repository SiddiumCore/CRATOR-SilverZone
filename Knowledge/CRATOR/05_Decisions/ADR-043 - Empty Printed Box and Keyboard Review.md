---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-11-01
tags: [crator, decision/adr, handwriting, offline-reader, ai, results, drawer, ui]
---

# ADR-043: An empty printed box is blank in a taller zone; the Layers can be put in any order; review with Enter

- Status: built and tested in source on 1 November 2026 (owner's second list of that day, items 13-18 of
  `Update_this.md`, to be ported to the main CRATOR).
- Date: 2026-11-01
- Platforms: shared
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-023 - Offline-first Handwriting|ADR-023]],
  [[Knowledge/CRATOR/05_Decisions/ADR-042 - AI Key in Settings and Unsure-only AI|ADR-042]]

## Context

After making a template and running MBDL001 (2,727 sheets) the owner reported that a handwriting box he drew a little
below its printed line, "so that i get all the characters like g", came back unclear; asked for the drawer's Layers to
be put in any order by dragging, with an explainer of the result columns; asked for Enter to step through a sheet's
problems and then to the next sheet, an answer's key to pick it and move on, an OK sheet to open on the whole page, and
a slightly offset link button to be centred.

His run had been read offline and then by **Read with AI** on the unsure sheets. 1,671 of 1,802 blank e-mail boxes were
still unclear afterwards. Two causes:

1. The offline reader takes a vertical printed line for a printed line only when it runs 85% of the zone's height. In
   a 65-px zone over a 35-px printed box the box's sides counted as ink; nothing was read; `inked and not text` flagged
   the blank box.
2. The unsure-AI pass replaced only boxes AI returned text for. AI returns an empty string for a blank box (the
   blank-box rule of ADR-042), so the offline flag stayed.

## Decision

1. **Offline reader** (`src/generic/handwriting_local.py`): when the recogniser read nothing in a box that has ink, and
   the zone shows a printed box shorter than itself (two horizontal printed lines each over 80% of the zone's width,
   starting and ending together, with upright sides at their ends), and the box's inside holds no more than 20 page
   pixels of ink, none in a speck over 10 (measured at a finer threshold than the reader's, scaled to the scan's
   resolution), the box is blank: not unclear, not crossed out. Reading and locating writing are untouched.
2. **Unsure-AI pass** (`_run_ai_unsure_extraction`): an empty answer AI is sure of clears the flag where the offline
   reading is empty too. A box the offline reader read text in, a boxed (ICR) field, or an answer AI is unsure of keeps
   the offline reading and flag, as before.
3. **Layers in any order** (drawer): drag a row's handle or Alt+Up/Down; saved as `crator.layerOrder` (item ids); items
   not in it follow in page order; **Sort top to bottom** removes it; the result columns follow the list
   (`layer_order`). Moving a layer drops a column order saved on the Results screen (the list is what is being
   arranged; Undo brings it back). An ⓘ dialog shows the template's result columns in order. The designer is not
   changed (its list is a stacking order).
4. **Keyboard review** (Results): Enter goes to the next problem in the order of the sheet's **Needs review because**
   list, and after the last to the next sheet; Shift+Enter goes back; an answer's one-character key sets it and moves
   on (several-answer questions: toggles, stays). A sheet opens at the first entry of that list. The value box keeps
   Enter = next field.
5. **OK sheets** open on the whole page; a clicked value cell still zooms to its field.

## Addendum, same day: a dash for "none"; AI's sure blank over a mark

After testing the above on MBDL001 the owner reported a printed section "-" and hand-drawn dashes flagged unclear,
and an empty e-mail box still unclear after the AI pass (read offline as "i").

6. **A lone dash reads as "-"**, not flagged (`lone_dash`): one stroke, flat, of even thickness, at least 8 page px
   long, clear of the zone's edges and of a printed box's lines, and nothing else in the box at the finer threshold.
   The AI prompt says the same ("return "-" … do not list them in uncertain_fields"). MBDL001: 376 boxes (285 printed
   section dashes, 91 hand-drawn), each flagged before; none on EBSR002 or EBSR125/RBSR018.
7. **AI's sure blank clears a mark**: an offline reading of at most 2 characters gives way to it (was: only an empty
   one). Offline, print showing through from the back cannot be told from faint writing (80 px of ink, largest piece
   32, against a real faint "A" at 104 / 26), so such a box stays flagged until AI or a person looks.

Rejected on the way, each from a real box: a dash test on the reader's own ink only (a faint mobile number and a faint
e-mail beside a stroke became "-"); no gap from the box's lines (a g's loop cut by the top line); treating vertical
runs over 85% of a small box as scanner streaks (a class "10" became "-"); evenness against the median run (a small
"m" passed).

## Alternatives rejected

- **Treat the short sides as printed lines everywhere** (in the ink mask that also locates the writing): changed 1,131
  written values on MBDL001, some for the worse, one cut short without a flag ("Rankit Kauvhal" → "Rankit Ka").
- **Blank when only the sides are good ink** (the reader's own analysis): its threshold is set by the dark printed
  lines, so faint pencil was not ink; 26 boxes with real faint writing ("Zain", "9888…") were made blank.
- **Sides anywhere between two horizontal lines**: took the bars and strokes of a written "III" in a class box for a
  printed box and made it blank. Hence the 80%-of-the-width lines and sides only at their ends.
- **Ignore a letter tail from the line above inside the box**: it cannot be told from writing in the box; ink inside
  the box keeps the flag (AI or a person decides).
- **Enter in sheet (column) order**: the opening problem and the reasons list follow the list order; walking another
  order skipped problems listed before the one shown.

## Validation

- MBDL001 (24,534 offline boxes), EBSR002 with two templates and EBSR125/RBSR018, every box before and after: 2,146 and
  42 blank boxes no longer flagged; no other box changed; every box made blank checked by eye in samples (all empty:
  marks outside the box, scanner streaks, print showing through). Real data stayed local.
- `tests/test_handwriting_empty_box.py`, `tests/test_ai_unsure.py` (two new), `tests/test_column_order.py` (four new),
  `web/tests/LayerOrder.test.ts`; headless Edge checks of the drawer, Results and Settings (31 checks) against an
  isolated agent; no request sent to Google.
