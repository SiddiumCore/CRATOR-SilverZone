---
id: evaluate
title: Evaluate and grade
icon: ChartBar
summary: Grade a processed batch with an answer key - sets, marking rules, grades and ranking, the results dashboard and every file grading writes.
keywords: [grade, grading, marks, marking, score, scoring, answer key, key, evaluation, evaluate, negative marking, partial marking, rank, ranking, percentile, report card, analysis, miskey, set, paper type, booklet, result, pass, fail, checked sheet, marked sheet, corrected sheet]
---

## What Evaluate does {#evaluate-overview}
<!-- keywords: grading, scoring, evaluation, marks, answer key, what is evaluate, overview -->

Evaluate turns a processed batch into marks, ranks and reports. You give CRATOR the correct answers (the **answer key**), say how many marks each answer is worth, and CRATOR scores every sheet, ranks the students and writes an Excel results file, an analysis PDF and, if you want, a report card for every student.

Grading is a separate step after processing:

- It never changes what was read from the sheets. You can grade, change the key and grade again as often as you like.
- It always uses the latest state of the batch: corrections you made on the [Results](app:results) screen and handwriting that was read are included.
- It is quick: thousands of sheets are scored in seconds. The PDF files take a little longer.

The Evaluate workspace has four steps, shown as numbered tabs:

1. **Answer key** - the correct answer of every question, for one or more sets (paper versions).
2. **Marking** - marks for correct, wrong and blank answers, negative and partial marking, sections, bonus and dropped questions.
3. **Grades & ranking** - grade bands, pass mark, how ties are ranked, and which student details name each student in the reports and on checked sheets.
4. **Results** - choose the files, grade, and read the dashboard (scores, questions, students).

![The Evaluate workspace: the top bar with Save and Grade, the four numbered tabs, the answer key grid and the Progress and Sets panels on the right](shot:evaluate-workspace)

> [!TIP]
> The quickest path for a simple test: open the batch, type the key on the **Answer key** tab, pick a preset such as **+4 / −1** on the **Marking** tab, then click **Grade** in the top bar.

## Open a batch to grade {#evaluate-open}
<!-- keywords: choose batch, pick run, select batch, which test, start grading -->

Click **Evaluate** in the sidebar. You first see the list of batches; pick one to open its grading workspace.

### The batch list {#evaluate-picker}
<!-- keywords: batch cards, run list, nothing to grade yet -->

Every batch CRATOR knows is shown as a card with the batch (results folder) name, the template it was read with, the number of sheets and the date it was processed. Click a card to open it.

If nothing has been processed yet you see **Nothing to grade yet** with a **Process sheets** button that takes you to the [Process](app:process) screen. Process a folder of answer sheets first; the batch then appears here.

The small **?** next to the **Evaluate** title opens this chapter of the guide. [[F1]] does the same anywhere on Evaluate. On the batch list it opens the guide in the same tab; inside an open batch it opens it in a new browser tab, so your unsaved answer key and settings stay open.

![The Evaluate batch list: one card per processed batch, and the Open results folder button at the top right](shot:evaluate-picker)

### Open results folder {#evaluate-open-folder}
<!-- keywords: open folder, other computer, moved folder, not in list, .crator -->

**Open results folder** (top right of the batch list) lets you pick any folder that holds CRATOR results, for example a batch processed on another computer or copied from a USB drive. The folder must be the output folder of a CRATOR run (it contains the hidden `.crator` record). If it is not, CRATOR says: "That folder has no CRATOR results (.crator record). Choose the output folder of a CRATOR run." Once opened, the batch is added to the list and opens straight away.

### Other ways to start grading {#evaluate-entry-points}
<!-- keywords: grade button, grade with an answer key, from results -->

- On the [Process](app:process) screen, when a run finishes: **Grade with an answer key**.
- On the [Results](app:results) screen, in the batch toolbar: **Grade**.
- In the Results batch list, a batch's ⋯ menu: **Grade**.

### What you see when a batch opens {#evaluate-open-behaviour}
<!-- keywords: first time, defaults, reopen, graded before, still running -->

- **First time**: CRATOR starts with sensible defaults: one answer-key set, +1 for a correct answer and 0 otherwise, no sections, no grades, standard ranking. If the template has a set field (paper type, booklet code), it is already chosen as the set field, and the student details (name, then roll number) are already chosen for the reports and checked sheets.
- **Saved before**: your saved settings are loaded and the workspace opens on **Answer key**.
- **Graded before**: your saved settings and the last dashboard are loaded. The workspace opens on the **Results** tab when the (first) set has answers, otherwise on **Answer key**.
- **Grading still running** (for example you left the screen during a long grading): the workspace opens on **Results** and shows the progress again.
- **The batch cannot be graded** (its record is damaged or missing): you see **These results cannot be graded** with the reason and a **Back** button.

## The workspace {#evaluate-workspace}
<!-- keywords: top bar, header, tabs, layout -->

### Top bar {#evaluate-top-bar}
<!-- keywords: save, grade, grade again, grading, back, all batches -->

| Control | What it does |
|---|---|
| **‹** (All batches) | Goes back to the batch list. If you have unsaved changes CRATOR asks first. |
| Batch name, template · sheets | Which batch you are grading, the template it was read with and how many sheets it has. |
| **?** | Opens the guide section for the tab you are on (for example "Guide: Answer key"). It opens in a new browser tab, so your unsaved changes stay open here. |
| **Normal answers** / **Intelligent answers** | On a batch read with Second mark **Decide**: which answers grading uses, as set by the **Intelligence** switch on the Results screen (see [Intelligence](guide:results-intelligence)). If you change the switch after grading, a note says *These grades use the other answers*: click **Grade again**. |
| Save state | **Not saved yet**, **Unsaved changes** or **Saved** (see below). |
| **Save** | Saves the answer key and all settings of this batch. Greyed out when there is nothing new to save (on a batch that was never saved it stays available, so you can save the default settings). Shows "Evaluation settings saved". |
| **Grade** | Saves the settings, then scores every sheet and writes the files you chose. Reads **Grade again** once the batch has a result, and **Grading…** while it runs. When grading is not possible the button is greyed out; point at it to see why (for example "Enter or import the answer key first."). |

### Saved, Unsaved changes, Not saved yet {#evaluate-save-state}
<!-- keywords: unsaved, not saved, leave without saving, lose changes, autosave -->

- **Not saved yet**: this batch has never been saved; it is using the default settings. Opening a batch does not count as a change.
- **Unsaved changes**: you changed something since the last save.
- **Saved**: everything you see is saved.

Settings are not saved automatically, except that **Grade** always saves first. If you leave the batch with unsaved changes (the **‹** button, the sidebar, the browser's Back), CRATOR asks **Leave without saving?** - "Your answer key and marking changes are not saved yet." Choose **Stay** to keep working or **Leave** to discard the changes. Closing the window with unsaved changes asks too.

### The four tabs {#evaluate-tabs}
<!-- keywords: tabs, steps, answer key tab, marking tab, grades tab, results tab -->

Each tab shows a small note so you can see the state at a glance:

| Tab | Note | Meaning |
|---|---|---|
| **1 Answer key** | `38/50` or `4 sets` | Questions settled in the current set (keyed, bonus or dropped), or the number of sets when there are several. |
| **2 Marking** | `max 200` | The highest possible total with the current marking. |
| **3 Grades & ranking** | `8 grades` (`1 grade`) | The number of grade bands (empty when there are no grades). |
| **4 Results** | `graded` | The batch has a grading result. |

Switching tabs never loses edits; they stay until you save or leave the batch.

### Use defaults and Undo {#evaluate-defaults-undo}
<!-- keywords: use defaults, reset, restore defaults, undo, defaults restored, put back -->

Most panels have a **Use defaults** button that puts just that panel's settings back to their default values (point at it to see which). It is greyed out, with the tip "Already using the defaults", when nothing differs from the defaults. After you click it, the message "Defaults restored" offers **Undo**, which puts back exactly the values it replaced.

Other quick changes also offer **Undo** in their message: deleting an empty set, **Copy answers from set**, **Clear this set** and removing a section. Like every edit, these are not saved until you click **Save** or **Grade**.

### Problems and notes bar {#evaluate-validation}
<!-- keywords: error, warning, cannot be used yet, settings problem, validation -->

CRATOR checks the settings while you edit (about half a second after each change). On the **Answer key**, **Marking** and **Grades & ranking** tabs a bar appears at the top when something needs attention:

- A red notice **These settings cannot be used yet** with the reason. Grading is blocked until you fix it. Examples: "Section name 'Physics' is used twice", "Grade name must not be empty", "Set names 'A' and 'a' differ only by case".
- A blue notice with up to three notes about settings that work but probably not the way you meant. Examples: "Section 'Part B': attempt limit 15 is not below its 15 questions, so it has no effect", "Grace 'to_pass' needs a pass percent; no grace will be given", "Two grade bands have the same minimum percent; the first one listed wins".

### Where the settings are kept {#evaluate-storage}
<!-- keywords: evaluation.json, saved where, copy settings, move folder -->

- The answer key and all marking, grading and ranking settings are saved with the batch, in `<results folder>\.crator\evaluation.json`. If you copy or move the whole results folder, the settings go with it.
- The **Files to write** choices (Excel, CSV, PDFs) are remembered on this computer and apply to every batch.
- The **Save files in** folder is remembered for each batch when you grade: next time, the folder of the last grading is offered again.
- The screen's address remembers the tab you are on and, on the Results tab, the open student and the Students list. Reloading the window, or coming back from the Results screen, returns you to the same view.

## Answer key {#evaluate-key}
<!-- keywords: key, correct answers, enter key, answer key tab -->

The **Answer key** tab holds the correct answer of every scored question. The large panel shows one box per question; the **Progress** and **Sets** panels on the right show how far you are and how sets are chosen.

### Tour of the Answer key tab {#evaluate-key-tour}
<!-- keywords: key grid, question boxes, groups, Type answers, Import -->

- Panel actions: **Type answers** (paste a whole key, see [Type answers](guide:evaluate-quick-entry)) and **Import** (Excel/CSV, a scanned master sheet, or the Excel template, see [Import an answer key](guide:evaluate-import)).
- The set bar: one chip per set (**Key** when there is only one key and no set field, otherwise **Set A**, **Set AA** …) with its count of settled questions, for example `48/50`, and its own **×** to delete it when there are several sets. Then **Add set** and the ⋯ **Set options** menu. See [Sets](guide:evaluate-sets).
- The question grid. Questions are grouped in blocks of up to 50 (for example **Questions 1–50**, **Questions 51–100**; each question field of the template also starts a new block), or by section once you have sections (plus **Not in a section** for the rest). Each group title shows how many of its questions are done (keyed, bonus or dropped).
- Each question box shows the question number, its option bubbles (or a value box for numeric questions), any badges (see [Badges](guide:evaluate-key-badges)) and a ⋯ button that appears when you point at the box.

An unkeyed question shows its number in amber. A dropped question is faded.

### Enter answers by clicking {#evaluate-key-click}
<!-- keywords: click option, select answer, toggle, clear answer -->

- Click an option bubble to make it the correct answer. Clicking another option replaces it.
- Click the selected option again to clear the answer (the question becomes unkeyed).
- [[Shift]]-click (or [[Ctrl]]-click) adds or removes an extra correct option. See [Several correct options](guide:evaluate-key-multi).

Selected options are filled solid. Options of an "accept any one" answer are filled in teal (the accent colour).

### Enter answers with the keyboard {#evaluate-key-keyboard}
<!-- keywords: keyboard, shortcuts, type letters, arrow keys, fast entry, digits -->

Click a question box (or move to it with [[Tab]]) and type. Typing moves to the next question automatically, so you can type a whole key without the mouse.

| Key | What it does |
|---|---|
| [[A]], [[B]], [[C]] … | Makes that option the answer and moves to the next question. |
| [[1]] … [[9]] | Option by position (1 = first option, 2 = second …), when no option is itself a digit. Moves to the next question. |
| [[Shift+A]], [[Shift+1]] … | Adds or removes that option as an extra correct option (multi-correct). Stays on the question. |
| [[*]] | **Any answer is correct** for this question, then moves on. |
| [[→]] [[↓]] [[Enter]] | Next question. |
| [[←]] [[↑]] | Previous question. |
| [[Backspace]] | Clears the answer and moves back one question. |
| [[Delete]] | Clears the answer and stays. |
| [[Tab]] / [[Shift+Tab]] | Moves to the next / previous question box (and into the value boxes of numeric questions). |

Typing the same letter again keeps the answer, so you can re-check a key by retyping it. Letters and digits typed with [[Ctrl]] or [[Alt]] held down are ignored by the grid. On a numeric question, letters and digits do nothing in the question box itself: type the value in its value box.

> [!EXAMPLE]
> A 50-question test with options A to D: click question 1 and type `CABDABDCCA…`. After each letter the next question is selected. Made a mistake on question 7? Press [[←]] until question 7 is selected and type the right letter.

### Several correct options (multi-correct) {#evaluate-key-multi}
<!-- keywords: multi-correct, multiple correct, more than one answer, shift click, require all, accept any, either answer, both answers -->

A question can have more than one correct option. Mark them with [[Shift]]-click or [[Shift]] + letter. Then decide what a student must mark, from the question's ⋯ menu:

- **Require all marked options** (the default for several options, bubbles filled solid): the student must mark exactly those options, for example A **and** C. Marking only some of them counts as wrong unless the question's section uses partial marking (see [Partial marking](guide:evaluate-marking-partial)).
- **Accept any one of the marked options** (bubbles filled in teal): marking any **one** of them earns full marks, for example A **or** C. Marking two or more bubbles is treated as "several options marked" (wrong by default, see [Several options marked](guide:evaluate-marking-multi)).

The menu shows the one you are not using, so you can switch back and forth.

> [!EXAMPLE]
> Question 14 had two defensible answers, B and D. Shift-click B and D, then choose ⋯ > **Accept any one of the marked options**. Students who marked B get full marks, students who marked D get full marks, a student who marked both gets the "several options marked" marks.

### Numeric answers and tolerance {#evaluate-key-numeric}
<!-- keywords: numeric, integer type, decimal, tolerance, range, plus minus, value -->

Questions where students fill digits (numeric or integer-type answers) show two boxes instead of bubbles: the correct **value** and a tolerance after **±**. The answer is saved when you leave the box or press [[Enter]].

- `12.5` with tolerance empty or `0`: only 12.5 is correct (`012.5` and `+12.5` count as the same number).
- `2.5` ± `0.01`: anything from 2.49 to 2.51 is correct.
- You can also type a range or alternatives in the value box: `2.45..2.55` (a range), `2|3` (2 or 3).

A student whose digits are only partly filled, or who marked two bubbles in one digit column, gets the wrong-answer marks (the response is invalid). A completely empty number counts as blank.

### The question menu: how a question is scored {#evaluate-key-question-menu}
<!-- keywords: question menu, three dots, any answer is correct, bonus, drop, dropped question, cancel question, grace question, wrong question, misprint -->

Each question has a ⋯ menu (point at the question box to see the button). Its **SCORING** group lists the five ways a question can be scored. A question is scored in exactly **one** way: the current choice has a check mark, and choosing another replaces it (you can never have, say, "any answer is correct" and "dropped" at the same time). Point at a choice for a short explanation.

| Choice | Student marked the key | Marked another option | Marked several bubbles | Left it blank | Counts in the maximum |
|---|---|---|---|---|---|
| **Use the key** (normal) | Full marks | Wrong-answer marks | "Several options marked" rule | Blank marks | Yes |
| **Any answer is correct** | Full marks | Full marks | Full marks | Blank marks | Yes |
| **Bonus: full marks for everyone** | Full marks | Full marks | Full marks | Full marks | Yes |
| **Bonus: full marks if attempted** | Full marks | Full marks | Full marks | Blank marks | Yes |
| **Drop question (not scored)** | 0 | 0 | 0 | 0 | No |

When to use which:

- **Use the key**: the normal case. Choosing it after **Any answer is correct** leaves the question unkeyed in this set until you click its correct option.
- **Any answer is correct**: "Every marked answer gets full marks in this set; a blank gets the blank marks." It belongs to the answer key of the set you are viewing (the menu shows "set …" next to it when there are sets); with several sets, choose it in each set where it applies. The question box then shows **Any answer is correct** instead of its bubbles. [[*]] in the grid does the same.
- **Bonus: full marks for everyone**: "Everyone gets full marks, even with no answer. Applies to every set." Use it when your exam rules award a faulty question to all candidates, attempted or not.
- **Bonus: full marks if attempted**: "Anyone who marked an answer gets full marks. Applies to every set."
- **Drop question (not scored)**: "Not scored and left out of the maximum marks. Applies to every set." Nobody gets marks for it, so percentages are calculated as if the question never existed. The Questions panel of the dashboard still shows its statistics (marked **Dropped**), so you can see what students answered.

Bonus and dropped questions need no key: they count as done in the Progress panel and the set counts. Choosing a bonus or drop removes an "any answer is correct" key from every set, except a set where it is the only answer: without it that set would have no key at all, and its sheets would not be scored. The message then explains it, for example "Set B keeps "Any answer is correct" for question 7" - "It is the only answer in that set; without any answer, its sheets would not be scored. It has no effect while question 7 is dropped."

![A question's menu: the SCORING choices with a check mark on the current one, then Count double and Clear adjustments](shot:evaluate-question-menu)

> [!EXAMPLE]
> A 50-question test, +4 / −1, maximum 200. Question 17 had a printing error. **Drop** it: the maximum becomes 196, and a student with 39 right and 10 wrong among the other 49 scores 146, which is 74.5%. **Bonus: full marks for everyone**: the maximum stays 200 and every student gets +4 for question 17, even students who left it blank. **Bonus: full marks if attempted**: students who marked anything in question 17 get +4; students who left it blank get 0.

The same choices (and more) are available in a list on the **Marking** tab: see [Question adjustments](guide:evaluate-marking-adjustments).

### Count double and custom marks {#evaluate-key-weight}
<!-- keywords: count double, weight, double marks, weighted question, custom marks, own marks for one question -->

Below the scoring choices, the question's ⋯ menu has items that change how much a question is worth. They work together with the scoring choice (except for a dropped question, which is worth nothing anyway):

- **Count double** multiplies every mark of the question by 2: the correct marks, the wrong-answer marks (a −1 becomes −2), blank marks and partial credit, and its maximum. **Count once** undoes it. Not shown while the question is dropped. For other weights (1.5, 3 …) use **Weight** in [Question adjustments](guide:evaluate-marking-adjustments).
- **Custom marks** (own marks for this one question, for example +2 / 0 in a +4 / −1 test) are set in [Question adjustments](guide:evaluate-marking-adjustments) with **Own marks**.
- **Clear adjustments** (shown when the question has any) removes its bonus or drop, its weight and its own marks, so it is scored with its key and the section's or default marks again. (An "any answer is correct" key is part of the key and stays.)

### Badges on a question {#evaluate-key-badges}
<!-- keywords: badge, dropped, bonus, bonus if tried, x2, custom marks label -->

Small labels at the right of a question box show what is special about it, separated by dots (for example `Bonus · ×2`): **Dropped**, **Bonus** (full marks for everyone), **Bonus if tried**, **×2** (or another weight), **Custom marks**. When they do not fit beside the options, they move to a line of their own in the box. Weight and custom marks are not shown while a question is dropped. A question whose key is "any answer is correct" shows **Any answer is correct** in place of its bubbles.

### Progress panel {#evaluate-key-progress}
<!-- keywords: progress, missing questions, unkeyed, how many keyed -->

The **Progress** panel shows how many questions of the current set are settled, for example **38 / 50**, with a bar that turns green when every question is done. A question is settled when it has an answer, or when it is a bonus or dropped question (those need no key).

Below it, **Missing:** lists the first eight questions that still need an answer (and "and N more"). Click a number to jump to that question. "Unkeyed questions are not scored": they earn nobody marks and are left out of the maximum for that set.

### Answer spread warning {#evaluate-key-spread}
<!-- keywords: answer spread, distribution of key, too many C, double-check the key -->

Once at least eight questions have a single-option answer, **ANSWER SPREAD** shows a small bar per option: how many answers in the key are A, B, C, D. If one option is used for more than 45% of the answers you see "One option is used for most answers. Double-check the key." That often means a key was typed one row off, or entered for the wrong set. Point at a bar to see the exact count.

## Sets (several paper versions) {#evaluate-sets}
<!-- keywords: set, sets, paper type, booklet, version, series, question paper code, AA, BB, CC, DD, multiple keys -->

### What a set is {#evaluate-sets-what}
<!-- keywords: what is a set, paper version, booklet code, series, shuffled paper -->

When a test is printed in several versions (paper type, booklet series, question paper set) the correct answers differ between versions. Each version gets its own answer key, called a **set**. Students mark their version on the sheet, and CRATOR scores each sheet with the key of the version marked on it.

A single-version test needs no sets: the key chip simply reads **Key**.

### Which field tells the set? {#evaluate-sets-field}
<!-- keywords: set field, set column, choose set field, everyone uses the same key -->

In the **Sets** panel (right side of the Answer key tab; its **?** opens this part of the guide in a new tab):

- **Which field tells the set?** chooses the column that holds each student's version. The list offers the template's set fields first (a field with the role **Answer-key set** in the drawer, or **Set / booklet code** in the designer), then every other non-question column, for example a booklet code read from a barcode.
- **Everyone uses the same key**: no set field; every sheet is scored with one key.

The help line under the box says which applies: "Each sheet is scored with the key of the set marked on it." or "Everyone is scored with one key." When the template has a set field, it is chosen automatically the first time you open the batch.

### If the set is blank or unreadable {#evaluate-sets-default}
<!-- keywords: default set, blank set, unreadable set, forgot paper type, unknown set, score 0 -->

Shown when a set field is chosen. It decides what happens to a sheet whose set is blank, unreadable, or a value that has no key (for example a student who marked A in one column and B in the other):

- **Report it (score 0)** (default): the sheet is scored 0, flagged "Unknown or unkeyed set (not scored)", gets no rank and is left out of all statistics. Use this to catch mistakes: fix the set value on the Results screen, then grade again.
- **Use set …**: score the sheet with that set's key and flag it "Set unreadable or not marked (default set used)". Use this when nearly everybody wrote the same version.

> [!NOTE]
> A default set does not rescue sheets whose set exists but has no answers yet. Those are always reported as an unknown set (see [Sets without a key](guide:evaluate-sets-warning)).

**Use defaults** in the Sets panel puts the set field and this choice back to their defaults (the template's set field, report blank sets).

### Add a set {#evaluate-sets-add}
<!-- keywords: add set, new set, second key, next set -->

Click **Add set** next to the set chips. CRATOR names the new set after the next value the sheet can produce that has no key yet, for example **BB** after **AA**, then **CC**, **DD**. When there is no set field, or every value already has a key, it uses the next free letter (A, B, C …). The new set opens straight away, empty.

### Rename a set {#evaluate-sets-rename}
<!-- keywords: rename set, change set name, set name must match -->

⋯ **Set options** > **Rename set A…** (the menu names the set you are viewing) opens the dialog **Rename set A**: "Use exactly what students mark on the sheet for this set (for example A, 2 or P)." Type the new **Set name** (up to 40 characters) and click **Rename** or press [[Enter]]. Two sets cannot have the same name (capitals do not count: `a` and `A` are the same); CRATOR then says "There is already a set called …". If the renamed set was the default set, the default follows it.

The set name must match the sheet's value: a set named `2` is used for sheets where the set field reads `2`. Capitals and spaces around the value do not matter.

### Copy answers from another set {#evaluate-sets-copy}
<!-- keywords: copy set, duplicate key, same answers, copy answers from set -->

⋯ **Set options** > **Copy answers from set AA** (one item per other set) replaces the answers of the current set with that set's answers. Useful when two versions differ only in a few questions: copy, then change the questions that differ. CRATOR confirms with "Copied set AA into set BB" and offers **Undo**, which puts back the answers the set had before.

> [!WARNING]
> Copying replaces every answer of the current set, including answers you had already entered. Use **Undo** in the message if that was not what you wanted.

### Clear a set {#evaluate-sets-clear}
<!-- keywords: clear key, remove all answers, empty set -->

⋯ **Set options** > **Clear this set** removes every answer of the current set after asking **Clear the key for set A?** - "All answers in this set are removed." Click **Clear answers** to confirm. The set itself stays. The message "Cleared set A" offers **Undo**, which brings the answers back.

### Delete a set {#evaluate-sets-delete}
<!-- keywords: delete set, remove set, x on chip -->

Each set chip has its own **×** to delete that set (shown when there is more than one set; the same command is in ⋯ **Set options** > **Delete set A**, for the set you are viewing). Point at the **×** to see what will happen: "Delete set A", with "Removes this set and its answer key. Asks first." or "This set has no answers yet. You can undo it."

- A set with answers: CRATOR asks first, **Delete set A?** - "Its answer key is removed. Sheets marked with this set will be reported as an unknown set." Click **Delete set** to confirm.
- A set without answers is deleted at once, and the message "Set A deleted" offers **Undo**, which puts it back in the same place. (Once you have added another set with the same name, Undo says "Set A could not be restored" - "A set with that name was added since.")

If you were viewing the deleted set, the set next to it opens. If the deleted set was the default set, the default goes back to **Report it (score 0)**.

### Sets the sheet offers without a key {#evaluate-sets-warning}
<!-- keywords: sheet offers sets, add a key for each one, missing set, unkeyed set -->

When the set field can produce values that have no key yet, the Sets panel shows a warning such as "The sheet offers sets AA, BB, CC, DD; add a key for each one you use." Add a set for every version that was actually used.

Sheets marked with a set that has no answers are scored 0, flagged as an unknown set and left out of the ranking; grading adds the note "N sheets use set …, which has no answer key yet; they are scored 0 and flagged". If a version was printed but nobody used it, you can ignore the warning.

### Worked example: paper type AA, BB, CC, DD {#evaluate-sets-example}
<!-- keywords: paper type example, AA BB CC DD, four versions, joined paper type, booklet AA -->

> [!EXAMPLE]
> A 50-question test is printed in four versions. The sheet has a **Paper type** box with two columns of bubbles; students fill the same letter in both columns, so the sheet reads `AA`, `BB`, `CC` or `DD`. (How to set this up in the template: [Paper type in the template](guide:troubleshooting-paper-type).)

1. Open the batch in Evaluate. In the **Sets** panel, **Which field tells the set?** already shows the paper type column, and the first chip reads **Set AA**.
2. Enter the key of version AA (click, type, or import).
3. Click **Add set**. CRATOR offers **BB**, because that is the next value the sheet can produce. Enter version BB's key. If BB has the same questions in a different order, type it fresh; if only a few answers differ, use ⋯ **Set options** > **Copy answers from set AA** and change those few.
4. Click **Add set** twice more for **CC** and **DD** and enter their keys. The warning "The sheet offers sets AA, BB, CC, DD; add a key for each one you use." disappears once all four have a key.
5. Choose **If the set is blank or unreadable**: keep **Report it (score 0)** to catch students who forgot to fill the paper type (or filled `AB`), or choose **Use set AA** if you know they all wrote AA.
6. Click **Grade**. In the Students table the **Set** column shows each student's version; students without a usable version show `? · unknown` (or the value they marked). In the Questions table the **Key** column reads **by set** wherever the versions have different answers.

Instead of steps 2 to 4 you can fill one Excel file: add the four sets first, then **Import** > **Download Excel template**. The template has the columns **Answer AA**, **Answer BB**, **Answer CC**, **Answer DD**; fill them and import the file back. All four keys are filled in one go.

### How sheets are matched to sets {#evaluate-sets-matching}
<!-- keywords: set matching, case, AB, unknown set value, set value -->

- The value read in the set field is compared with the set names, ignoring capitals and spaces around it: `aa`, `AA` and ` AA ` all match set **AA**.
- A value that matches no set (blank, `AB`, a smudge) uses **If the set is blank or unreadable**.
- A set without any answers cannot score anyone: its sheets are reported as an unknown set.
- If one set has fewer keyed questions than another, its students have a lower maximum. Percentages always use each student's own maximum.
- With several sets but **Everyone uses the same key**, the default set (or the first set) is used for every sheet, and grading notes "There are N answer-key sets but no set column; set … is used for every sheet".

![The set chips Set AA to Set DD with their counts, the Add set button, and the Sets panel with the paper type field chosen](shot:evaluate-sets)

## Import an answer key {#evaluate-import}
<!-- keywords: import, excel, csv, upload key, load key from file, spreadsheet -->

### The Import menu {#evaluate-import-menu}
<!-- keywords: import menu, from excel, master sheet, download template -->

**Import** (top right of the Answer key panel) has three items:

| Item | What it does |
|---|---|
| **From Excel or CSV…** | Reads a key from a spreadsheet or text file. |
| **From a scanned master sheet…** | Uses one scanned sheet, filled with the correct answers, as the key. |
| **Download Excel template** | Downloads an Excel file laid out for this template, ready to fill and import. |

Next to it, **Type answers** lets you paste a key as text: see [Type answers](guide:evaluate-quick-entry).

### From Excel or CSV {#evaluate-import-file}
<!-- keywords: import excel, import csv, xlsx, xls, tsv, txt, file types, imported answers -->

Choose **Import** > **From Excel or CSV…** and pick the file. Accepted: `.xlsx`, `.xlsm`, `.csv`, `.tsv`, `.txt` (up to 20 MB). Old Excel 97-2003 `.xls` files are not offered: open them in Excel and save them as `.xlsx` or CSV first. (If you pick one anyway, CRATOR says "Old Excel 97-2003 (.xls) files cannot be read on this computer. Open the file in Excel and use Save As > Excel Workbook (.xlsx) or CSV, then import that.")

- In an Excel file CRATOR reads the sheet named **Answer Key** if there is one, otherwise the first sheet with data (a **How to fill** sheet is skipped).
- In a CSV/text file the separator (comma, semicolon, tab or `|`) is detected automatically.
- The header row may be anywhere in the first 15 rows.

What happens to the answers:

- A file with **one** key goes into the **set you are viewing**, replacing its answers.
- A file with **several** keys (one per set) fills each set by name, creating sets that do not exist yet. Other sets are left alone.
- Marks, sections, bonus and drop columns, if the file has them, are applied too (see [Marks, sections, bonus and drop columns](guide:evaluate-import-extra-columns)).

CRATOR reports "Imported N answers" with the first notes about rows it could not use, for example "Row 7 (Q12): 'E' is not a valid answer (options: A, B, C, D)". If the file cannot be read at all you see **The answer key could not be imported** with the reason (for example "The uploaded file is empty." or "The answer key file is too large."). Imported answers are not saved until you click **Save** or **Grade**.

### File layouts CRATOR understands {#evaluate-import-layouts}
<!-- keywords: layout, format, columns, rows, wide, long, two column, header, template format -->

You do not need to follow one exact format. Any of these works:

**Two columns** - question and answer, with or without a header row:

| Question | Answer |
|---|---|
| 1 | C |
| 2 | A |
| 3 | B |

**Long** - one row per set and question:

| Set | Question | Answer |
|---|---|---|
| AA | 1 | C |
| AA | 2 | A |
| BB | 1 | D |

**Wide** - one row per set, one column per question:

| Set | Q1 | Q2 | Q3 |
|---|---|---|---|
| AA | C | A | B |
| BB | D | C | A |

Without a **Set** column the rows are named A, B, C … (CRATOR notes this).

**The CRATOR template** - one row per question, with the columns **Question**, **Options**, **Answer** (or **Answer AA**, **Answer BB** … for several sets), **Marks Correct**, **Marks Wrong**, **Marks Blank**, **Section**, **Bonus**, **Drop**. See [Download Excel template](guide:evaluate-import-template).

**Answers only** - a row of answers without question labels, read in question order. Several such rows (up to 26) are read as sets A, B, C … when the longest row has answers for at least half of the template's questions (a short table of letters is otherwise not taken for a key: "The answer key layout was not recognised")..

Column names are recognised with common variations: for the question **Question**, **Q**, **Q No**, **Item**, **No**, **Sr No**; for the answer **Answer**, **Ans**, **Key**, **Correct**, **Correct answer**, **Correct option**, **Solution**; for the set **Set**, **Series**, **Version**, **Booklet**, **Booklet code**, **Paper set**, **Paper code**, **Test code**. A header like **Answer AA**, **Set B** or **Key (C)** is read as the answer column of that set.

### How questions are matched {#evaluate-import-matching}
<!-- keywords: question numbers, Q1, F001, question names, does not match any question -->

Questions in the file can be written as `Q1`, `1`, `Question 1` or the template's own column names (for example `F001`). CRATOR matches the exact name first, then ignoring capitals and punctuation, then by number: by the number in the template's question names when every number in the file exists there, otherwise by position (5 = the fifth question of the template).

Rows whose question matches nothing are skipped with a note such as "Row 53: 'Q51' does not match any question in this template". If a question appears twice for the same set, the first answer is kept.

### Answer syntax in files {#evaluate-import-syntax}
<!-- keywords: answer syntax, A|C, A+C, AC, bonus star, numeric tolerance syntax, option number -->

| You want | Write | Also accepted |
|---|---|---|
| One correct option | `C` | `3` (option number) when the options are letters |
| Any one of several options | `A/C` | `A or C`, or A and C separated by a vertical bar |
| Several options, all required | `AC` | `A+C`, `A,C`, `A C`, `1+3` |
| Any answer is correct | `*` | `BONUS`, `ANY` |
| Numeric, exact | `12.5` | `012.5`, `+12.5` |
| Numeric with tolerance | `2.5 +- 0.01` | `2.5 ± 0.01`, `2.5 +/- 0.01` |
| Numeric range | `2.45..2.55` | `2.45 to 2.55`, `2.45~2.55` |
| Several numeric answers | `2 or 3` | 2 and 3 separated by a vertical bar; each may be a tolerance or a range |
| Question not scored | leave the cell empty | |

The vertical bar form is the one CRATOR itself writes in the Excel template: `A|C` (A or C) and `2 | 3` (2 or 3). Capitals do not matter. Option numbers (1 = first option) are understood only when no option of the question is itself a digit.

### Marks, sections, bonus and drop columns {#evaluate-import-extra-columns}
<!-- keywords: marks column, negative column, section column, subject column, bonus column, drop column -->

These columns are optional:

| Column (and other names) | Example | Effect |
|---|---|---|
| **Marks Correct** (Marks, Positive, Plus, Max marks, Score, Points) | `4` | Marks for a correct answer. |
| **Marks Wrong** (Negative, Minus, Penalty, Deduction) | `-1` | Marks for a wrong answer. |
| **Marks Blank** (Unattempted, Skipped) | `0` | Marks for a blank answer. |
| **Section** (Subject, Part) | `Physics` | Puts the question in that section. |
| **Bonus** | `all` or `attempted` | `all` (also yes, y, true, 1, x, everyone): full marks for everyone. `attempted` (also attempt, any): full marks for any response. |
| **Drop** (Dropped, Delete, Exclude, Cancel) | `yes` | Drops the question (yes, y, true, 1, x, drop, dropped). |

How CRATOR turns marks columns into settings: for each section in the file, the marks most of its questions share become the section's own marks; for questions without a section, the most common marks become the default marks. Questions with different marks get their own marks (shown in [Question adjustments](guide:evaluate-marking-adjustments)). Sections in the file replace the sections you had. Adjustments are merged question by question: only what the file's row says for a question replaces your setting, and everything it does not mention is kept. For example, a `yes` in **Bonus** keeps a question's **Count double** weight, and a row without marks keeps that question's own marks. A `no` in **Bonus** or **Drop** counts too: it removes the bonus or drop. Bonus and drop are one scoring choice, so a bonus from the file replaces a drop you had set, and the other way round. A row whose marks are the same as its section's marks (or the default marks) removes that question's own marks.

> [!NOTE]
> **Count double** (weight) is not part of the file format. Set it in CRATOR after importing.

### Files with several sets {#evaluate-import-multi-set}
<!-- keywords: several sets in one file, multi set import, Answer A Answer B columns -->

Any layout with a set per row (**Long**, **Wide**) or one answer column per set (**Answer AA**, **Answer BB** …) fills several sets at once. Each set is matched by name: a column **Answer BB** fills set **BB**, creating it if needed. Name the sets in the file exactly as the sheet reads them (single letters are read in capitals: `a` becomes `A`).

### Download Excel template {#evaluate-import-template}
<!-- keywords: excel template, download template, answer key template, how to fill -->

**Import** > **Download Excel template** downloads `<batch name> - answer key.xlsx` with two sheets:

- **Answer Key**: one row per question with its **Question** name and **Options** (or `number` for numeric questions), one answer column per set you have (**Answer** with one set; **Answer AA**, **Answer BB** … with several), and the **Marks Correct**, **Marks Wrong**, **Marks Blank**, **Section**, **Bonus** and **Drop** columns. Selecting an answer cell in Excel shows a short reminder of the syntax; the **Bonus** and **Drop** cells offer a drop-down list (`all` / `attempted`, `yes`).
- **How to fill**: every answer syntax with examples, the meaning of the other columns, and the other layouts CRATOR can import.

The template is filled with the answer key, marks, sections, bonus and drop settings **as they are on screen**, saved or not, so it also works as a backup or a way to edit the key in Excel and import it back. Add all sets before downloading so each gets its own column. If the file cannot be made you see **The template could not be made** with the reason.

### Type answers (quick entry) {#evaluate-quick-entry}
<!-- keywords: type answers, paste key, quick entry, text key, CABDA, numbered answers, skip question -->

**Type answers** opens **Type or paste answers**: "Paste a run of letters (CABDA…), space-separated answers, or numbered answers like 1-C, 2-A. Use - or X to skip a question."

- Type or paste the key in the box. Below it, **Start at question** chooses where the first answer goes (for example start at 26 to paste the second half). Numbered answers (`1-C`) go to their own questions and ignore it.
- A preview shows the first 14 answers it understood ("+N more" for the rest). Entries it cannot understand are listed under "Not understood for: …".
- Click **Fill N answers**. The answers are added to the set you are viewing; questions you did not type keep their answers. CRATOR confirms with "Filled N answers in set A" ("in the key" when there is only one set). **Cancel** closes without changes.

What you can type:

| Text | Result |
|---|---|
| `CABDA BDCCA` | One letter per question: 1 C, 2 A, 3 B … 10 A. Spaces, commas and line breaks are ignored. |
| `C A - D` or `CAXD` | Question 3 is skipped (keeps its current answer). `-`, `_` and `.` skip when written as their own entry; `X` also works inside a run of letters. |
| `1-C 2-A 5-D` | Numbered: fills questions 1, 2 and 5 only. Also `1.C`, `1) C`, `1: C`, `1=C`, `Q3 D`, or one per line. |
| `[AC] B D` or `A+C B D` | Question 1 needs A and C (multi-correct), 2 is B, 3 is D. Without brackets or `+`, `AC` would mean two questions. |
| `3 1 4 2` | Option numbers: C A D B for options A to D. |
| `12.5` | A numeric question's value (plain numbers only; add a tolerance in the question box afterwards). |

Lower case works too.

![The Type or paste answers dialog with a pasted key, the Start at question box and the preview of the answers understood](shot:evaluate-quick-entry)

### From a scanned master sheet {#evaluate-master-sheet}
<!-- keywords: master sheet, scan the key, teacher sheet, answer sheet as key, key from scan -->

Fill one answer sheet yourself with the correct answers, scan it together with the students' sheets, then choose **Import** > **From a scanned master sheet…**. The dialog **Use a scanned master sheet** lists up to 40 sheets of this batch; type in **Search file name or ID** to find yours, then click **Use as key** on its row (it shows **Reading…** for a moment).

- The marks on that sheet replace the key of the set you are viewing.
- Questions with several bubbles filled become multi-correct answers (all required).
- Numeric questions take the exact value (tolerance 0).
- CRATOR reports what it found, for example "Key taken from master.jpg · 2 blank, 1 with several marks (kept as multi-correct), 1 unreadable". Blank and unreadable questions are left unkeyed: check them in the grid.
- If the sheet cannot be used you see **That sheet could not be used** with the reason. "No sheets match." means the search found nothing.

> [!NOTE]
> The master sheet is part of the batch, so it is graded like a student (usually with full marks) and appears in the results and the ranking. Ignore that row, or leave it out of the batch and use another method for the key.

## Marking {#evaluate-marking}
<!-- keywords: marking scheme, marks, negative marking, partial marking, sections, marking tab -->

The **Marking** tab decides how many marks each answer earns. The right side shows the **Maximum score** and the **Totals** options.

![The Marking tab: marks per question with presets, two sections with their own settings, the question adjustments list and the Maximum score panel](shot:evaluate-marking)

### Marks per question and presets {#evaluate-marking-marks}
<!-- keywords: marks per question, preset, +4 -1, +1 0, correct marks, wrong marks, blank marks, JEE Main, NEET, CUET -->

**Marks per question** "Applies to every question unless a section or question sets its own."

Presets (point at one to see what it is for):

| Preset | Correct | Wrong | Typical use |
|---|---|---|---|
| **+1 / 0** | +1 | 0 | One mark per correct answer, no negative marking |
| **+4 / −1** | +4 | −1 | JEE Main, NEET style |
| **+3 / −1** | +3 | −1 | Common for olympiads and CUET |
| **+1 / −¼** | +1 | −0.25 | Quarter mark deducted per wrong answer |
| **+2 / −½** | +2 | −0.5 | Half a mark deducted per wrong answer |

A preset sets blank to 0 and keeps your **Several options marked** choice. The active preset is highlighted. Or type your own values:

| Box | Meaning |
|---|---|
| **Correct** | Marks for a correct answer (0 or more). |
| **Wrong** | Marks for a wrong answer. Always stored as a deduction: typing `1` or `-1` both give −1. `0` = no negative marking. |
| **Left blank** | Marks for a question left blank (usually 0). |
| **Several options marked** | **Wrong** or **Blank**: how to treat a student who filled two or more bubbles where one answer was expected. |

Decimals are allowed (`0.25`, `1.5`). A value is applied when you leave the box or press [[Enter]]; emptying a box puts its old value back.

**Use defaults** puts the marks back to +1 / 0 / 0, several options = Wrong.

### Negative marking {#evaluate-marking-negative}
<!-- keywords: negative marking, minus marks, deduction, penalty, below zero -->

Negative marking means a wrong answer loses marks. Set **Wrong** to the deduction (for example `1` for −1). Blank answers lose nothing unless you set **Left blank**.

> [!EXAMPLE]
> NEET style, 180 questions at **+4 / −1**: a student with 120 right, 40 wrong and 20 blank scores 120 × 4 − 40 × 1 = 440 out of 720.

A student with many wrong answers can end up with a negative total. Turn on **Never below zero** in [Totals](guide:evaluate-marking-totals) if your rules do not allow that.

### Several options marked {#evaluate-marking-multi}
<!-- keywords: several options marked, double bubble, two bubbles, multiple marks, multi marked -->

When a question has one correct answer and a student filled two or more bubbles:

- **Wrong** (default): the student gets the wrong-answer marks (with negative marking, the deduction).
- **Blank**: treated like a blank question (no deduction).

This rule applies to every question whose key accepts a single option, including "accept any one of" answers. Questions with several required options (multi-correct) follow their section's partial-marking rule instead. The dashboard and reports show these answers as "multiple".

### Sections {#evaluate-marking-sections}
<!-- keywords: sections, subjects, parts, physics chemistry maths, section scores -->

Sections group questions, for example Physics 1–25, Chemistry 26–50, Mathematics 51–75. Use them to:

- report a score per section (Excel, PDF, dashboard, report cards),
- give a section its own marks,
- use partial marking for multi-correct questions,
- limit how many questions of a section count (attempt limit),
- require a minimum in each section to pass, or break ties by a section.

Questions not in any section are scored with the default marks and reported as a section called **General**. With no sections at all you see "No sections: all N questions are reported together."

### Create sections {#evaluate-marking-sections-create}
<!-- keywords: add section, split in 2, split sections, remove section -->

In the **Sections** panel:

- **Split in 2**, **3**, **4** (shown while there are no sections): divides the questions into equal parts named **Section A**, **Section B** ….
- **Add section**: a new section named **Section N** that takes every question not yet in a section.
- The trash button on a section (**Remove section**) removes it; its questions go back to **General**. The message "Section A removed" offers **Undo**, which puts the section back in its place with its questions and settings.
- **Use defaults** removes all sections, and with them any section pass minimums and section tie-breaks.

### Section name and questions {#evaluate-marking-section-questions}
<!-- keywords: section name, rename section, question range, 1-25, assign questions -->

Each section card has:

- The section name (click to edit). Names must be different from each other (capitals do not count); longer names are cut to 60 characters when saved. Renaming keeps the section's pass minimum and tie-break linked to it.
- **N questions**: how many questions it has.
- **Questions**: type the question numbers, for example `1-25, 31`, then press [[Enter]] or leave the box. The help line shows what the section has now. A question belongs to one section only: taking it here removes it from any other section.

When some questions are in no section you see "Questions 76–80 are not in a section; they are scored with the default marks and reported as "General"."

### Section own marks {#evaluate-marking-section-marks}
<!-- keywords: section marks, own marks, different marks per section -->

**Own marks** off: the section uses the default marks ("Uses the default +4 / −1"), and follows them if you change the default later. Turn it on to give the section its own **Correct**, **Wrong**, **Left blank** and **Several options marked** values.

> [!EXAMPLE]
> Section A (1–20) at +4 / −1 and Section B (21–30, numeric answers) at +4 / 0: set the default to **+4 / −1**, then turn on **Own marks** in Section B and set **Wrong** to 0.

### Partial marking for multi-correct questions {#evaluate-marking-partial}
<!-- keywords: partial marking, partial credit, multi-correct marking, JEE Advanced, proportional, per option, exact match -->

**Multi-correct questions** in a section card decides how questions with several required correct options are scored. It is shown when the template has questions that allow several answers. Questions that are not in a section always use **Exact match only**, so create a section for multi-correct questions.

| Rule | How it scores |
|---|---|
| **Exact match only** (default) | Full marks only when every correct option, and nothing else, is marked. Anything else gets the wrong-answer marks. |
| **Proportional** | Credit in proportion to the correct options chosen; any wrong option gives the wrong-answer marks. |
| **Proportional with penalty** | (correct chosen − wrong chosen) ÷ total correct × full marks, never below zero. |
| **JEE Advanced** | Full marks for all correct options; +3 / +2 / +1 (of +4) for 3 / 2 / 1 correct options with none wrong; otherwise the wrong-answer marks. |
| **Per option** | Each correct option earns its share of full marks; each wrong option chosen adds its share of the wrong-answer marks (can go negative). |

> [!EXAMPLE]
> Key **A** and **C** (two correct out of four options), marks **+4 / −2**. The table below shows what each rule gives. For **Per option** each correct option is worth 4 ÷ 2 = 2 and each wrong option costs 2 ÷ 2 = 1 (there are two wrong options).

| Student marked | Exact match only | Proportional | Proportional with penalty | JEE Advanced | Per option |
|---|---|---|---|---|---|
| A, C | +4 | +4 | +4 | +4 | +4 |
| A | −2 | +2 | +2 | +1 | +2 |
| A, B | −2 | −2 | 0 | −2 | +1 |
| A, B, C | −2 | −2 | +2 | −2 | +3 |
| A, B, C, D | −2 | −2 | 0 | −2 | +2 |
| B | −2 | −2 | 0 | −2 | −1 |
| nothing | 0 | 0 | 0 | 0 | 0 |

Notes:

- These rules are for questions whose key requires several options. A single-answer question in the same section keeps normal right / wrong marks and the **Several options marked** rule.
- **Proportional with penalty** never gives negative marks: a net-negative response scores 0 (counted as wrong).
- **JEE Advanced** gives full marks × (correct options chosen) ÷ 4 when the key has four or fewer correct options, which is exactly +3 / +2 / +1 of +4 for the official cases.
- A partial answer counts as "partial" in the counts and as a fraction in the question's difficulty.

### Attempt limit {#evaluate-marking-attempt-limit}
<!-- keywords: attempt limit, attempt any, optional questions, answer any 10 of 15, NEET section B -->

**Attempt limit** in a section card: only the first N attempted questions of the section count. Leave it empty (**No limit**) to count every question. The help line says "Only the first N attempted questions count." or "Students may attempt every question."

- "First" means in the order of the sheet. Answers beyond the limit get 0 marks (no reward, no deduction) and are shown as "ignored".
- A bonus-for-everyone question counts as attempted and uses one of the places.
- The section's maximum counts only the N most valuable questions.
- A limit equal to or larger than the number of questions has no effect (CRATOR notes this).

> [!EXAMPLE]
> NEET-style Section B: 15 questions, students may answer any 10. Put questions 36–50 in a section and set **Attempt limit** to 10. A student who answered 12 gets marks for the first 10 they answered; the last 2 score 0.

### Question adjustments {#evaluate-marking-adjustments}
<!-- keywords: question adjustments, bonus list, dropped list, weight, own marks per question, override -->

**Question adjustments**: "Bonus, dropped, weighted or custom-marked questions. You can also set these from a question's menu in the answer key." Each adjusted question has one row:

| Control | What it does |
|---|---|
| **Q12** | The question. |
| Treatment | **Scored normally**, **Bonus for everyone**, **Bonus if attempted** or **Dropped** (the same choices as the question menu, see [Question menu](guide:evaluate-key-question-menu)). Choosing a bonus or **Dropped** also removes an "any answer is correct" key from every set (except a set where it is the only answer). |
| **Weight** | Multiplies all of the question's marks and its maximum (2 = count double, 1.5, 3 …). 0 or less goes back to 1. Greyed out for a dropped question. |
| **Own marks** | Gives this one question its own **Correct**, **Wrong**, **Left blank** and **Several options marked** values. Turning it on starts from the marks the question has now. Greyed out for a dropped question. |
| Trash (**Remove adjustment**) | Puts the question back to normal. |

To add a question: pick it in **Choose a question…** (questions that already have a row are not listed) and click **Add**. The new row starts neutral: **Scored normally**, weight 1, no own marks. Then choose what you want to change. A row you leave unchanged has no effect and is removed when the settings are saved. With no adjustments the panel says "No adjustments." **Use defaults** removes every adjustment.

"Any answer is correct" is part of the answer key (it is set per set from the question menu), so it is not listed here.

### Maximum score {#evaluate-marking-max}
<!-- keywords: maximum score, max marks, total marks, out of -->

The **Maximum score** panel shows the highest possible total with the current settings, the number of questions and sections, and the maximum of each section. It counts questions keyed in at least one set and bonus questions (correct marks × weight), leaves out dropped and unkeyed questions, and counts only the most valuable questions of a section with an attempt limit. The same number appears on the Marking tab as `max …`.

### Totals: never below zero and grace marks {#evaluate-marking-totals}
<!-- keywords: never below zero, floor, negative total, grace marks, moderation, to pass, add marks to everyone -->

| Option | What it does |
|---|---|
| **Never below zero** | "Negative marking cannot take a student's total under 0." A total of −6 becomes 0. Section scores can still be negative. |
| **Grace marks: None** | No grace marks. |
| **Grace marks: Everyone** | "Added to every student's total." Type how many. |
| **Grace marks: To pass** | "Added only when they lift a student to the pass mark." A student who is short of the pass mark by no more than the grace marks is lifted exactly to the pass mark (only if any section minimums are already met). Needs **Report pass / fail** on the Grades & ranking tab. |

Students who received grace marks are flagged "Grace marks" in the Excel file and the dashboard. **Use defaults** turns both options off.

> [!EXAMPLE]
> Pass mark 33% of 200 = 66 marks, grace **To pass** with 5 marks. A student with 62 is lifted to 66 and passes. A student with 60 (6 short) stays at 60.

### How a score is calculated {#evaluate-marking-order}
<!-- keywords: calculation order, how marks are added, formula, score calculation -->

For each student, in this order:

1. Each question gets its marks from the student's set key, the question's scoring choice, the section's (or the question's own) marks and partial rule, times its weight.
2. Answers beyond a section's attempt limit are set to 0.
3. Section scores are added up; the total is their sum.
4. Grace marks for **Everyone** are added; **Never below zero** is applied.
5. Pass / fail is decided; grace marks **To pass** lift students who are just short.
6. Percent = total ÷ the maximum of the student's set × 100. The grade comes from the percent.
7. Students are ranked by total, then by your tie-breaks; percentiles are worked out.

## Grades and ranking {#evaluate-grading}
<!-- keywords: grades, grading bands, ranking, rank, pass mark, percentile, grades tab -->

![The Grades & ranking tab: CBSE grade bands, the ranking method with tie-breaks, the Pass mark and Unreadable sheets panels, and at the bottom the Student details panel with the preview of a checked sheet's top](shot:evaluate-grading)

### Grades {#evaluate-grading-bands}
<!-- keywords: grade bands, grade table, A1 A2, minimum percentage, add grade, remove grade -->

**Grades**: "A student gets the first grade whose minimum percentage they reach." Each row has:

- **Grade**: the label. It cannot be empty ("Grade name must not be empty"); longer labels are cut to 20 characters when saved.
- **From**: the minimum percentage (0 to 100).
- **To**: shown for reading: **100%** for the top grade, otherwise "below" the next grade's minimum.
- Trash (**Remove grade**).

**Add grade** (below the rows) adds a band called **New** 10 percentage points below the lowest one, or halfway between the two lowest when the lowest already starts at 0% (nothing is added if a band already starts there). Rows are always shown from the highest minimum down. With no grades you see "No grades. Pick a preset above or add your own." with **Add grade** below it: the first band starts at 50%, and you rename it and set its minimum. The presets stay available above. **Use defaults** removes all grades (the default is no grades).

Percent is of each student's maximum, after grace marks. When the lowest grade starts at 0%, it also catches negative percentages; when it starts higher, students below it get no grade (shown as **No grade** on the dashboard).

### Grade presets {#evaluate-grading-presets}
<!-- keywords: CBSE grades, A-F, division, distinction, first division, preset grades -->

| Preset | Bands |
|---|---|
| **CBSE (A1–E)** | A1 91%, A2 81%, B1 71%, B2 61%, C1 51%, C2 41%, D 33%, E 0% |
| **A–F** | A 90%, B 80%, C 70%, D 60%, F 0% |
| **Division** | Distinction 75%, First 60%, Second 45%, Pass 33%, Fail 0% |

A preset replaces the current bands; you can then edit them.

### Ranking method {#evaluate-grading-rank-method}
<!-- keywords: rank method, ties, standard rank, dense rank, ordinal, modified, fractional, competition ranking -->

The **Ranking** subtitle reminds you what the current method does with ties. Example totals: 90, 80, 80, 70.

| Method | Ranks | Meaning |
|---|---|---|
| **Standard** (default) | 1, 2, 2, 4 | Tied students share a rank; the next rank is skipped. |
| **Dense** | 1, 2, 2, 3 | Tied students share a rank; no rank is skipped. |
| **Ordinal** | 1, 2, 3, 4 | Everyone gets a different rank; tied students are ordered as their sheets appear in the batch. |
| **Modified** | 1, 3, 3, 4 | Tied students share the lowest rank of their group. |
| **Fractional** | 1, 2.5, 2.5, 4 | Tied students share the average of their places. |

Only students graded with a known set are ranked; absent sheets and sheets with an unknown set have no rank.

### Break ties by {#evaluate-grading-tie-breaks}
<!-- keywords: tie break, tie-break, equal marks, same total, fewer wrong, more correct -->

**Break ties by**: "Applied in order. Students still tied after these share a rank." Pick from **Add a tie-break…** (each one can be added once); the rows are numbered in the order they apply. Reorder with **Move up** / **Move down**; remove with **×** (**Remove**).

| Tie-break | Who ranks higher |
|---|---|
| **Higher … marks** (one per section you created) | The student with more marks in that section. |
| **Fewer wrong answers** | Fewer wrong answers (wrong, several options marked and unreadable all count). |
| **More correct answers** | More correct answers. |
| **Lower wrong-to-correct ratio** | Fewer wrong answers per correct answer. |
| **File name (stable order)** | Orders the remaining ties by the scan's file name, so every student gets a different rank that stays the same when you grade again. |

> [!EXAMPLE]
> JEE-style tie-breaking: **Higher Mathematics marks**, then **Higher Physics marks**, then **Fewer wrong answers**.

### Rank within groups {#evaluate-grading-groups}
<!-- keywords: group rank, class rank, section rank, school rank, centre rank, rank within class -->

**Rank within groups** gives every student a second rank inside a group, using any non-question column, for example `Class`, `Section` or `Centre`. "Students also get a rank inside each Class." The overall rank stays. Group ranks use the same method and tie-breaks. **No groups** (default): "One overall rank list." The group and its **Group Rank** are added to the Excel and CSV files, and the Students table gets a **Group rank** column.

### Percentile {#evaluate-grading-percentile}
<!-- keywords: percentile, NTA percentile, mid-rank, percentile score -->

| Option | Meaning | 90, 80, 80, 70 give |
|---|---|---|
| **NTA** (default) | "NTA: share of students scoring the same or lower." The top scorer gets 100. | 100, 75, 75, 25 |
| **Mid-rank** | "Mid-rank: ties count half." Share scoring lower, plus half of those with the same total. | 87.5, 50, 50, 12.5 |

**Use defaults** in the Ranking panel resets the method, tie-breaks, groups and percentile.

### Pass mark {#evaluate-grading-pass}
<!-- keywords: pass mark, pass percentage, pass fail, section minimum, minimum marks to pass, 33 percent -->

| Control | What it does |
|---|---|
| **Report pass / fail** | Turns the pass / fail result on (starts at 33%). Off: no Result column, no pass rate. |
| **Pass at … % of the maximum** | The pass percentage of each student's maximum. |
| **Also needed in each section** | Shown when you have sections. A minimum percentage per section; leave a section empty for no minimum. A student must reach the overall pass mark **and** every section minimum. |

Turning **Report pass / fail** off also clears the section minimums. **Use defaults** turns pass / fail off.

> [!EXAMPLE]
> Pass at 33%, Physics at least 25%, Chemistry at least 25%. A student with 40% overall but 20% in Physics fails.

### Student details {#evaluate-grading-student-columns}
<!-- keywords: student details, student columns, roll number, name column, which columns in excel, title of the checked sheet, top of checked sheet, name or roll number on the sheet, barcode on the sheet, report card name, order of student details -->

The **Student details** panel is at the bottom of the Grades & ranking tab, across its whole width: "Shown at the top of checked sheets and in the reports (the first one in large type)." This one setting decides how each student is named everywhere: at the top of their [checked sheet](guide:evaluate-files-checked-sheets) and report card, in the analysis PDF, in the Excel and CSV files and in the Students table of the dashboard.

![The Student details panel: Name (Title) and Roll in order with their grips and arrows, chips to add Set or Roll_Barcode, and below them the preview of the top of a checked sheet with the student's name in large type](shot:evaluate-student-details)

- The chosen details are listed in order. The first one, marked **Title**, is shown in large type at the top of the student's checked sheet and report card (and is the title of the student dialog); the next two are shown under it in small type, for example "Roll No 1001 · Class 10 B". "Checked sheets and report cards show the first three; the Excel file and the results table show them all." The analysis PDF shows the first two or three.
- **Change the order** by dragging a row by its grip (the dots at its left) up or down; [[Esc]] while dragging puts it back. With the keyboard, focus the grip and press [[↑]] / [[↓]], or press [[Alt+↑]] / [[Alt+↓]] anywhere on the row. The arrow buttons (for example **Move Roll up**) do the same. **×** (for example **Remove Roll**) takes a detail out.
- The template's other columns are shown beside the list under **Add a detail**: click one to add it at the end. Any column can be chosen: roll number, name, class, a barcode or QR value, a handwriting box …
- With none chosen you see "None chosen: the reports show only the scan's file name. Add the roll number or the name." Checked sheets then show the template's name and roll number fields (a barcode, QR or ICR value only for a sheet that has neither).

**Preview: the top of a checked sheet.** Under the list is the header strip exactly as it will be printed at the top of the checked sheets: CRATOR draws it with the same drawing code as the sheets, for the first sheet of the batch (the first graded one after a grading). It follows the order a moment after you change it (also while you drag and pause over a place); the previous picture stays until the new one is ready. Under it: "Drawn for the first graded sheet (EXAM_001.jpg) with the last grading's marks. A new order applies to the files and checked sheets the next time you grade." Before the first grading the details are real but the marks are an example, marked as such in the strip and in bold under it: "Example score: grade once to see real totals." When the first detail is empty on that sheet, the note says so, for example "Name is empty on this sheet, so Roll is in large type."

> [!EXAMPLE]
> The name is printed below a barcode on your sheet and you want the name in large type, then the roll number: drag **Name** above the other rows (or click **Move Name up** until it is first) and check the preview. To show a barcode value instead of the roll number, remove **Roll** and click the barcode's chip.

On the Results tab, when **Checked sheets (images)** is ticked, a line under the file choices shows what will be printed: "Top of each sheet: **Name** · Roll · Class" with **Change**, which opens Grades & ranking at this panel.

The default is the template's name fields, then its student ID fields (and barcode, QR or ICR box values when the sheet has no ID field). The set field is never a default column; the **Set** column is shown anyway. **Use defaults** restores that choice. The search box of the Students panel searches these columns and the file name. A change takes effect when you grade again: in the files, on the checked sheets and in the Students table.

### Unreadable sheets {#evaluate-grading-unreadable}
<!-- keywords: unreadable, error sheets, markers not found, absent, leave out, count as absent -->

Sheets whose corner markers could not be found have no answers to grade:

- **Leave out** (default): they are not in the results at all. The Excel **Summary** sheet lists them under **Notes** as excluded.
- **Count as absent**: they are listed with total 0, flagged as absent, with no rank, and left out of the statistics.

"Fix them in Results first for a complete list": on the [Results](app:results) screen you can correct them, then grade again.

## Results: grade and read the dashboard {#evaluate-results}
<!-- keywords: results tab, dashboard, grade, report, statistics -->

The **Results** tab is where you grade and where the outcome appears.

### Before the first grading {#evaluate-results-not-graded}
<!-- keywords: not graded yet, grade N sheets -->

You see **Not graded yet** with a **Grade N sheets** button and "Set up the answer key and marking, then grade. You get an Excel results file with ranks, an analysis PDF with charts, and this dashboard." If grading is not possible yet, the reason is shown instead (for example "Enter or import the answer key first."). Below are the **Files to write** and **Save files in** choices.

![The Results tab before grading: Not graded yet, the Files to write choices and the Save files in folder](shot:evaluate-results-files)

### Files to write {#evaluate-results-files}
<!-- keywords: files to write, excel, csv, analysis pdf, report cards, checked sheets, output choice -->

**FILES TO WRITE** chooses which files grading creates:

| Choice | File | Default |
|---|---|---|
| **Excel results** | `<batch>_Results.xlsx` | On |
| **CSV** | `<batch>_Results.csv` | Off |
| **Analysis PDF** | `<batch>_Analysis.pdf` | On |
| **Student report cards (PDF)** | `<batch>_Student_Reports.pdf` | Off |
| **Checked sheets (images)** | a folder `<batch> Checked sheets` with one JPG per student | Off |

The line under the choices explains the last one: "Checked sheets: one JPG per student, the scan with right and wrong answers, the correct answers and the marks drawn on it. Off by default: it writes an image for every sheet." See [Checked sheets](guide:evaluate-files-checked-sheets). With it ticked, one more line shows the student details printed at the top of each sheet, for example "Top of each sheet: **Name** · Roll", and **Change** opens [Student details](guide:evaluate-grading-student-columns) on the Grades & ranking tab.

`<batch>` is the name of the results folder. The choices are remembered on this computer for every batch. **Use defaults** goes back to Excel and Analysis PDF, saved in the results folder (it also resets **Save files in**). The dashboard always appears, even with no file chosen. What is in each file: [Output files](guide:evaluate-files).

### Save files in {#evaluate-results-folder}
<!-- keywords: save files in, output folder, where are the files saved, choose folder, results folder -->

**Save files in** (below the file choices) chooses the folder for the Excel, CSV and PDF files. It shows **This results folder (default)**: the files go into the batch's results folder, next to the normal results. To keep graded files somewhere else, for example a shared folder for the exam office:

1. Click **Change** and pick a folder in **Choose where to save the grading files**. The box now shows the folder's path.
2. Grade. The files are written in that folder.

- The **×** (**Clear**) next to the path goes back to the results folder. Picking the results folder itself does the same.
- A folder inside a `.crator` folder (CRATOR's own records) is refused: "Choose another folder" - "Files cannot be saved inside a .crator folder (CRATOR's own records)."
- If CRATOR cannot use the folder when you grade, grading does not start and **Grading could not start** says why, for example "CRATOR cannot write to … Choose another folder." If the folder was deleted in the meantime, CRATOR creates it again (as long as the folder above it still exists).
- The folder is remembered for this batch when you grade: next time the same folder is offered.
- The dashboard's file buttons and folder button open the files where they were written ("Saved in" shows the folder).
- CRATOR's own grading record always stays in the results folder.

### Grade and follow progress {#evaluate-results-grading}
<!-- keywords: grading progress, how long, progress bar, grading finished -->

Click **Grade** (top bar), **Grade N sheets** or **Grade again**. CRATOR saves the settings, switches to the Results tab and shows **Grading** with a progress bar and the current step: "Loading results", "Scoring answer sheets", "Writing Excel results", "Writing analysis report", "Writing student report cards", "Drawing checked sheets" (with a count, for example "Drawing checked sheets: 120 of 400"), "Saving evaluation record".

"Large batches with report cards or checked sheets take a few minutes; you can keep working elsewhere." Grading runs in the background: you can switch tabs or screens, and when you come back to the batch the progress is shown again.

When it ends you see **Grading finished** - "Results, ranks and the report are ready." (or "N note(s) to read on the dashboard"), **Grading failed** with the reason, or **Grading cancelled**.

### Cancel grading {#evaluate-results-cancel}
<!-- keywords: cancel grading, stop grading -->

**Cancel** (top right of the **Grading** panel) stops grading at once and shows **Grading cancelled**. The dashboard keeps the last finished grading. An existing result file is never left half written: each file is written under a temporary name and only replaces the old one when it is complete. A file that was already finished before you cancelled (for example the Excel file, when you cancel during the PDF) has already been replaced. A file that was still being written when you cancelled is removed, so no temporary file is left in the folder. Checked sheets work the same way: the images are drawn into a temporary folder that replaces the `<batch> Checked sheets` folder only when every image is ready, so a cancelled grading never leaves a half-filled folder and the previous images stay as they were. Grade again to bring everything up to date.

### Files bar {#evaluate-results-files-bar}
<!-- keywords: open excel, open pdf, open report cards, open folder, graded date -->

At the top of the dashboard: **Graded** with the date and time, "N of M sheets scored · max X marks", and **Saved in** with the folder the files were written to (point at it to see the whole path). Buttons open the files the last grading wrote, in their usual program: **Excel**, **CSV**, **Analysis PDF**, **Report cards** (only the ones that were written). **Checked sheets** ("Open the folder with one checked image per student") opens the folder of checked sheets in File Explorer. The folder button (**Open the folder with these files**) opens the folder the files were saved in.

If a file was moved or deleted after grading you see **Could not open the file** - "That file is no longer there. Grade again to write it." For a missing checked-sheets folder it is **Could not open the folder** - "That folder is no longer there. Grade again to write it."; for the folder button, **Could not open the folder** - "The folder with the result files no longer exists."

### Notes from grading {#evaluate-results-notes}
<!-- keywords: notes from grading, warnings, unknown set warning, no answer key warning -->

A yellow box **N notes from grading** (**1 note from grading**) lists up to six things worth knowing. It shows every note of the last grading: the notes from scoring the sheets and the notes from writing the files (the same notes the "Grading finished" message counted). For example:

- "Set BB: 3 question(s) have no answer (Q12, Q31, Q40) and are not scored"
- "12 sheets have a blank or unknown set in 'Paper type'; they are scored 0 and flagged. Correct the set value or choose a default set."
- "4 sheets use set DD, which has no answer key yet; they are scored 0 and flagged"
- "Set column 'Paper type' was not found on any sheet"
- "Group-by column 'Class' was not found on any sheet"
- "There are 4 answer-key sets but no set column; set AA is used for every sheet"
- "The analysis PDF could not be written: …" (or "The student report cards could not be written: …", "The checked sheets could not be written: …")
- "2 sheets have no checked image: EXAM_058.jpg (left out of grading, unreadable), …"

The scoring notes are also written in the Excel **Summary** sheet (under **Notes**) and at the end of the analysis PDF (**Notes from the evaluation**).

### Summary tiles {#evaluate-results-kpis}
<!-- keywords: KPI, average, median, highest, lowest, passed, pass rate, standard deviation, spread -->

| Tile | Shows |
|---|---|
| **Students graded** | Students scored with a known set. Below: how many had an unknown set, or how many were absent, or "of N sheets". |
| **Average** | The mean total, and its percentage of the maximum. |
| **Median** | The middle total (half the students scored this or more), and its percentage. |
| **Highest** | The top total, and the lowest total below it. |
| **Passed** | With a pass mark: the pass rate to one decimal (never rounded up to 100% while someone failed: 249 of 250 is 99.6%), and "N passed · M failed". |
| **Spread (SD)** | Without a pass mark: the standard deviation (how far totals typically are from the average) and the "middle half" range (the middle 50% of students scored between these totals). |
| **Reliability** | How consistent the test is (see below). The note ends in "(KR-20)" when KR-20 is shown instead of Cronbach's alpha. |

Statistics include only students graded with a known set; absent and unknown-set sheets are left out.

![The top of the dashboard: the files bar with Excel and Analysis PDF buttons, the summary tiles, the score distribution and the grade distribution](shot:evaluate-results-dashboard)

### Reliability explained {#evaluate-results-reliability}
<!-- keywords: reliability, cronbach alpha, KR-20, SEM, consistent test, low consistency, standard error -->

**Reliability** is a number, normally from 0 to 1, that says how consistently the questions measure the same ability. If students who do well on some questions also tend to do well on the others, reliability is high and the totals can be trusted to rank students. If results on different questions seem unrelated, reliability is low: a student's total depends a lot on luck or on a few odd questions.

| Value | Tile says | What it means |
|---|---|---|
| 0.8 or more | consistent test | Good for ranking and decisions. |
| 0.6 to 0.8 | acceptable | Fine for a class test. |
| below 0.6 | low consistency | Look at the questions flagged in the Questions panel; short tests (10 to 15 questions) are often low. |
| `-` | needs more students | It cannot be calculated: see below. |

The tile shows Cronbach's alpha, calculated on the marks, so negative and partial marks count. When alpha cannot be calculated (every student has the same total) but students differ in how many questions they got right, the tile shows KR-20 instead (the same idea on right / wrong only) and its note ends in "(KR-20)", for example "acceptable (KR-20)".

The tile shows `-` when neither can be calculated: fewer than two graded students, fewer than two scored questions, or every student has the same total and the same number of right answers.

The Excel **Summary** sheet and the analysis PDF give both KR-20 and Cronbach's alpha, plus the standard error of measurement (the PDF explains it as "A student's true score is likely within about ±N marks of the reported total").

### Score distribution {#evaluate-results-distribution}
<!-- keywords: histogram, score distribution, mean line, median line, bell curve -->

**Score distribution** shows how many students got each total (or range of totals), with a line for the mean and, when it differs noticeably, the median. Their labels (for example "mean 52.4" and "median 55") sit above the bars, so they never cover one. Point at a bar and the line under the chart reads "N students scored X to Y marks", or "N students scored X marks" when every total is a whole number and each bar is one mark (the marks are then written under the bars).

### Grades or score bands {#evaluate-results-grades}
<!-- keywords: grade distribution, score bands, percentage bands, 10 percent bands -->

Next to it: with grades, **Grades** shows how many students got each grade and their share (plus **No grade** when some students are below the lowest band). Without grades, **Score bands** shows the "Share of students per 10% band" (90-100% down to 0-10%).

### Sections chart {#evaluate-results-sections}
<!-- keywords: section performance, section average, middle half, median section -->

With two or more sections (counting **General**), **Sections** shows "Average score per section, with the middle half of students shaded." Each row reads like "avg 52.4 / 100 · 52%". The legend explains the marks: **Average** (bar), **Middle half of students** (shaded band) and **Median** (tick). Point at a bar to see the middle-half range.

### Questions panel {#evaluate-results-questions}
<!-- keywords: questions panel, item analysis, question statistics, needs a look, hardest first -->

**Questions** shows how every question behaved. The subtitle says "N questions worth a second look" or "Every question behaved well".

| Control | What it does |
|---|---|
| **Needs a look N** | Shows only questions flagged Possible miskey, Negative discrimination, Low discrimination or Hard. |
| Sort | **Question order**, **Hardest first** (fewest correct first), **Least discriminating first**. |
| Map | Each dot is a question: across = share of students who got it right, up = discrimination. The shaded area marks healthy questions (30–90% correct, discrimination above 0.2). Red dots: possible miskey or negative discrimination; amber: low discrimination or hard; teal: fine. The selected question's dot is larger and outlined. Point at a dot for its numbers; click it to select it. |
| Table | **Q**, **Key** (**by set** when the sets' keys differ; point at it to see each set's key), **Correct** (share right, with a bar), **D** (discrimination; red below 0, amber below 0.2), **Answers** (the answer strip), **Notes** (flags). Click a row to select the question. |

Selecting a question (dot or row; click again or **Close** to deselect) shows its details: section, key, share correct and discrimination, a bar per option with the key highlighted, plus **Blank** and **Multiple** (several options marked).

![The Questions panel with one question selected: the difficulty and discrimination map, the option shares with the key highlighted, a possible miskey note, and the question table](shot:evaluate-results-questions)

### Difficulty and discrimination explained {#evaluate-results-difficulty}
<!-- keywords: difficulty, p value, discrimination, D index, upper 27, lower 27, point biserial, good question -->

**Difficulty** (the **Correct** column, called p in the files) is simply the share of students who got the question right. 85% means an easy question, 20% a hard one. Partial credit counts as a fraction (half the marks = half a correct answer).

**Discrimination** (**D**) tells whether a question separates stronger from weaker students. CRATOR sorts the students by total, takes the top 27% and the bottom 27%, and subtracts: D = (share of the top group who got it right) − (share of the bottom group who got it right).

> [!EXAMPLE]
> 100 students. In the top 27, 24 got question 9 right (89%); in the bottom 27, 9 got it right (33%). D = 0.89 − 0.33 = 0.56: a good question.

| D | Reading |
|---|---|
| 0.4 or more | Very good: strong students get it right much more often. |
| 0.2 to 0.4 | Fine. |
| 0 to 0.2 | Weak: it hardly separates strong from weak students (often too easy, too hard or confusing). |
| below 0 | Weaker students did better than stronger ones: usually a wrong key or an ambiguous question. |

The Excel and PDF files also give the point-biserial, another way of measuring the same thing: the correlation between the question's score and each student's marks on the rest of the test (the question itself is left out, so it is not compared with itself).

### Question flags {#evaluate-results-flags}
<!-- keywords: flags, possible miskey, negative discrimination, low discrimination, hard, easy, unused option, no key, dropped, bonus -->

| Flag | Meaning |
|---|---|
| **Possible miskey** | A wrong option was chosen by more students than the key, or the students who chose a wrong option did better on the rest of the test than those who chose the key. The key may be wrong. |
| **Negative discrimination** | D below 0: weaker students did better than stronger ones. |
| **Low discrimination** | D below 0.2. |
| **Hard** | Fewer than 30% got it right. |
| **Easy** | More than 90% got it right. |
| **Unused option** | A wrong option chosen by fewer than 5% of students (it does not distract anyone). |
| **Dropped** | The question is dropped. |
| **Bonus** | The question is a bonus question. |
| **No key** | No set has an answer for it (and it is not a bonus question). |

The statistical flags (miskey, discrimination, hard, easy, unused option) appear only when at least 10 students were graded; with fewer students the numbers are shown without flags. Possible miskey and Unused option are checked only for single-answer questions whose key is the same in every set.

### Possible miskey: what to do {#evaluate-results-miskey}
<!-- keywords: miskey, wrong key, fix key, key mistake, students chose another answer -->

The selected question shows: "More strong students chose B than the key. Check the key; drop or bonus the question from its menu in the answer key if needed."

1. Look at the option bars of the question: which option did most students, especially the strong ones, choose?
2. Check the question paper:
   - The key was wrong: go to **Answer key**, click the right option, and **Grade again**.
   - Two answers are defensible: select both and choose **Accept any one of the marked options**, then **Grade again**.
   - The question itself was faulty: choose **Drop question (not scored)** or a bonus from its ⋯ menu, then **Grade again**.
3. The key was right and the question is just tricky: leave it.

### Answer strips {#evaluate-results-option-strips}
<!-- keywords: answer strip, option strip, answers column, option shares -->

The **Answers** column shows each question as one strip split by how many students chose each option. Options chosen by at least 12% carry their letter; the key's part is green; an empty part at the end is blank answers. Point at a strip for every option's share. Numeric questions show their two most common values with their shares instead. With several sets whose keys differ, the strip mixes all sets and the highlighted key is that of the default set (or the first set that has answers). An unused set without answers never sets the questions' maximum.

### Students panel {#evaluate-results-students}
<!-- keywords: students, student list, ranks, search student, passed, failed, flagged, percentile column -->

**Students** lists every graded student in rank order ("N shown · ranked by total"); unranked students (absent, unknown set) come last.

| Control | What it does |
|---|---|
| **Search name, roll or file** | Finds students by the student details columns or the scan file name. |
| **All** | Every student. |
| **Passed** / **Failed** | Only students who passed / failed. Greyed out without a pass mark. |
| **Flagged** | Students with any flag: absent, unknown set, default set used, sheet needs review, grace marks. |

Columns: **Rank**, the student details you chose, **Group rank** (with groups), **Set** (an unknown set shows the value read and "unknown" in amber), one column per section (with two or more sections), **Total** (with "/ max"), **%**, **Percentile**, **Grade**, **Result** (**Pass** / **Fail**, with a pass mark). 100 students are shown per page; use the arrows (**Previous page**, **Next page**) to move. Click a row to open the student.

### Student dialog {#evaluate-results-student-dialog}
<!-- keywords: student details, student answers, verdict grid, answers grid, per question result -->

The dialog's title is the student's first [student detail](guide:evaluate-grading-student-columns) (for example the name; the file name when the student has none), with the next two details, the file, set and rank (or "unranked") below. Under it, **Answers** and **Checked sheet** switch between the two views of the student; the dialog opens in the view you used last. Flags, if any (for example "Set unreadable or not marked (default set used)"), show in both.

**Answers** shows:

- Tiles: **Total** (of the maximum and the percentage), **Grade** (with Passed / Failed), **Percentile** (with the z-score: how many standard deviations above or below the average), **Answers** (the number correct, marked with a tick, with the wrong and blank counts below, and the multiple and invalid counts when there are any).
- With two or more sections: a small card per section with its marks and its correct, wrong and blank counts (shown with a tick, a cross and a circle), and its multiple and invalid counts when there are any.
- The answer grid: one cell per question with the question number and what the student marked. Green: correct or bonus. Red: wrong, several options marked or unreadable. Amber: partial credit. Grey: blank, dropped or ignored. Point at a cell: "Q12: marked B, key C, wrong (-1)".

**Done** closes the dialog.

![A student's dialog in the Answers view: Total, Grade, Percentile and Answers tiles, section cards and the coloured answer grid](shot:evaluate-student-dialog)

### Checked sheet view {#evaluate-results-checked-sheet}
<!-- keywords: checked sheet, marked sheet, see the sheet with marks, zoom, full screen, save image, corrected answer sheet -->

**Checked sheet** shows the student's scan with the marking drawn on it: the same image as in the [checked sheets folder](guide:evaluate-files-checked-sheets). CRATOR draws it from the last grading when you open it ("Drawing the checked sheet"), so it works even when **Checked sheets (images)** was off when you graded.

| Control | What it does |
|---|---|
| Legend | **Correct answer** (green box), **Wrong mark** (red box), and **Not scored** (grey box) when the student has a mark on a bonus, dropped or ignored question. A student who is not scored (blank or unknown set) sees only **Not scored**. |
| **Full screen** | Opens the image in a large viewer. [[←]] and [[→]] go to the previous and next student of the current page of the Students list, [[Ctrl+=]] / [[Ctrl+-]] zoom, [[Ctrl+0]] fits the image, [[Esc]] closes the viewer (the dialog stays open). The viewer's **Save image** saves the student shown. |
| **Save image** | Saves this student's checked sheet as a JPG, named like the files in the folder ("1001 - Riya Das.jpg"). |
| Zoom | Scroll to zoom, drag to move, double-click to switch between the whole sheet and 100%. The buttons under the image zoom out, show 100% (the percentage), zoom in and fit the image. |

A sheet whose corner markers were not found shows **No checked sheet** - "This sheet could not be read (its corner markers were not found), so there is nothing to mark on it." Any other problem shows **The checked sheet could not be drawn** with the reason, for example "This sheet is no longer in these results. Grade again to check it."

![The Checked sheet view of a student: the legend, Full screen and Save image, and the scan with the narrow score strip above it, green and red boxes and a tick or cross with the marks beside every question](shot:evaluate-checked-sheet)

### Open the scan and come back {#evaluate-results-scan-round-trip}
<!-- keywords: open scan, view sheet, check bubble, back to evaluate, return to student -->

To check what a student really marked:

- Click a question cell in the answer grid: the [Results](app:results) screen opens on that student's sheet, zoomed to that question's bubbles ("Click a question to open the scan zoomed to that bubble.").
- Or click **Open the scan in Results** to open the sheet.

If you have unsaved changes, CRATOR first asks **Leave without saving?**; click **Stay** and save them before you open the scan.

On the Results screen, the top-left button now reads **Back to …** followed by the student's name (or roll number, or file name), with the tip "Returns to the student in Evaluate." Click it, or use the browser's Back: you return to the Results tab of Evaluate with the same student's dialog open and the Students list as you left it (search, filter and page).

If the reading was wrong, correct it on the Results screen first, come back, and click **Grade again** to include the correction.

### Grade again {#evaluate-results-grade-again}
<!-- keywords: grade again, regrade, re-grade, update results, files overwritten -->

The **Grade again** panel at the bottom of the dashboard: "Change the key or marking in the other tabs, then grade again. Files are overwritten." It also holds **Files to write** and **Save files in**, so you can add report cards or checked sheets later without leaving the tab.

Grading again writes the files with the same names, replacing the old ones. A file you did not choose this time is not deleted: an older copy may stay in the folder, but the dashboard only offers the files written by the last grading.

## Output files {#evaluate-files}
<!-- keywords: output files, excel results, analysis pdf, report cards, csv, file names -->

Files are named after the results folder. For a results folder called `Class10_UT3`:

| File | When |
|---|---|
| `Class10_UT3_Results.xlsx` | **Excel results** chosen |
| `Class10_UT3_Results.csv` | **CSV** chosen |
| `Class10_UT3_Analysis.pdf` | **Analysis PDF** chosen |
| `Class10_UT3_Student_Reports.pdf` | **Student report cards (PDF)** chosen |
| `Class10_UT3 Checked sheets\` (a folder of JPG images) | **Checked sheets (images)** chosen |

They are written in the results folder, or in the folder chosen in **Save files in**. They are separate from the files the Results screen saves (`Class10_UT3.csv`, `Class10_UT3.xlsx` and so on), which grading does not touch.

### Excel results workbook {#evaluate-files-excel}
<!-- keywords: excel sheets, results sheet, responses sheet, question analysis sheet, summary sheet, answer key sheet, settings sheet -->

`<batch>_Results.xlsx` has six sheets:

| Sheet | Contents |
|---|---|
| **Results** | One row per student in rank order: **Rank**, group and **Group Rank** (with groups), the student details, **File**, **Set**, **Correct** / **Wrong** / **Blank**, then **Multiple marks** and **Invalid** when any student has one (with several sections: these counts and **Marks** for each section, under the section's name), **Total**, **Max**, **Percent**, **Percentile**, **Grade** (with grades), **Result** (with a pass mark; Pass green, Fail red), **Flags**. Header and names stay in view while scrolling; filters are on. |
| **Responses** | What each student marked in each question, coloured by result, with a legend: Correct, Wrong, Blank, Multiple marks, Partial / bonus, Not scored. Starts with Rank, up to three student details, File, Set and Total. |
| **Question Analysis** | Per question: **Question**, **Section**, **Key**, **Max**, **Difficulty (p)**, **Discrimination (D)**, **Point-biserial**, **Upper 27% p**, **Lower 27% p**, the share choosing each option (the key in green), **Blank %**, **Multi %**, **Flags**. Colour bars and scales make weak questions stand out. |
| **Summary** | Sheet counts (in run, evaluated, absent, unknown set, excluded, still needing review), score statistics (mean, median, mode, standard deviation, quartiles, skewness, 95% confidence interval and more), pass / fail, reliability (KR-20, Cronbach's alpha, standard error of measurement), grade distribution, sections, percentage bands, and **Notes** (scoring notes and excluded sheets). |
| **Answer Key** | Per question: section, the answer of each set, **Correct**, **Wrong**, **Blank**, **Multiple marks**, **Bonus**, **Drop**, **Weight**. |
| **Settings** | The whole marking scheme in words (marks, sets, sections, adjustments, grace, grades, pass mark, ranking, percentile, unreadable sheets). |

How the **Summary** statistics are calculated: the standard deviation and variance are given for the whole group (÷ N; also used for z-scores, reliability and the standard error of measurement) and as a sample estimate (÷ N − 1; used for the 95% confidence interval of the mean). Quartiles interpolate between scores, like Excel's QUARTILE.INC. Skewness and excess kurtosis use the population formulas, so Excel's SKEW and KURT, which correct for small groups, give slightly different values.

### CSV {#evaluate-files-csv}
<!-- keywords: csv results, flat file, import to other system -->

`<batch>_Results.csv` is one flat table in rank order for other programs: **Rank**, (**Group**, **Group Rank**), the student details, **File**, **Set**, **… Marks** per section, **Correct**, **Wrong**, **Blank**, **Total**, **Max**, **Percent**, **Percentile**, **Grade**, **Result**, **Flags**, then **Multiple marks** and **Invalid** (the answers with several options marked, and the invalid answers). These two are always the last columns, so a program that reads the earlier columns by position is not affected. It is saved as UTF-8 so Excel shows names in any language correctly.

### Analysis PDF {#evaluate-files-analysis-pdf}
<!-- keywords: analysis report, pdf report, merit list, questions to review, item analysis pdf -->

`<batch>_Analysis.pdf` (A4) is a report for teachers and the exam office:

1. **Cover**: the test name, template, date, number of questions and maximum; tiles for Students, Mean, Median, Std. deviation, Highest, Lowest, Pass rate and Reliability (Cronbach's alpha, or KR-20 when alpha cannot be calculated, rated Excellent, Good, Acceptable, Questionable or Low); the score distribution chart; **At a glance** sentences (average, range, pass rate, strongest and weakest section, questions that may have a wrong key, the hardest questions, sheets left out).
2. **Results overview**: students per percentage band (with the pass mark), the grade distribution, a table of test statistics, and **Reliability** with plain explanations.
3. **Section performance** (with two or more sections): averages and spread per section, with a table.
4. **Merit list**: the top 25 students.
5. **Questions to review**: possible miskeys (with the reason), negative discrimination, too hard, too easy, low discrimination.
6. **Item analysis**: the difficulty-discrimination chart and a table of every question.
7. **Answer choices by question**: a small chart per question showing the share choosing each option.
8. **Marking scheme**, with **Notes from the evaluation**.
9. **Appendix: all results**: every student in rank order.

If nobody could be graded, the PDF has only a cover that explains why (for example sheets with an unknown set).

### Student report cards {#evaluate-files-report-cards}
<!-- keywords: report card, student report, individual report, one page per student -->

`<batch>_Student_Reports.pdf` has a report card for each ranked student, in rank order: the student's name and details, the set (when there are several sets) and the file; tiles for **Score** (with the class average), **Percent**, **Rank** ("of N students"), **Percentile** and **Grade** or **Result**; with sections, a bar chart of the student against the class average and a section table (correct, wrong and blank counts, multiple and invalid counts when any student has one, marks, maximum and percent); and an **Answers** grid with each question's answer, key and marks, coloured by result. Long papers continue on a second page. Absent students and students with an unknown set get no report card.

### Checked sheets {#evaluate-files-checked-sheets}
<!-- keywords: checked sheets, checked sheet folder, marked answer sheet, image per student, jpg, ticks and crosses, show students their sheet -->

The folder `<batch> Checked sheets` holds one JPG per graded student: their scan, straightened, with the marking drawn on it, ready to print, share or show to a student. Nothing on the scan is covered: a narrow header strip is added above it, and on the scan itself only the boxes, badges and marks described below are drawn.

**The header** is a strip about 130 pixels high on a 1,600-pixel-wide image (under 2 cm when printed on A4), in three short lines:

- **Top line**: the test name (with the set when there are several, for example "FINAL EXAM 2026 · SET B"); on the right, what the boxes mean: **Correct answer** (green), **Wrong mark** (red) and, only when the sheet has grey boxes, **Not scored** (grey). A sheet that is not scored (blank or unknown set) has only grey boxes, so it shows only **Not scored**.
- **Middle line**: the student in large type: the first of the [Student details](guide:evaluate-grading-student-columns) you chose (for example the name), with the next two in small type (for example "Roll No 1001 · Class 10 B"). Grades & ranking shows this strip as a live preview while you change the order. On the right, the total out of the maximum with the percentage, and **Grade** and **Passed** / **Failed** when you set grades or a pass mark.
- **Bottom line**: with two or more sections, the marks of each section ("Physics 34/76 · Chemistry 43/80"); on the right, the counts with the badges used on the sheet: ticks (correct), crosses (wrong, several marks or unreadable), dashes (not attempted), and amber ticks (partly right) or stars (bonus) when there are any.

There is no rank and no file name in the header; the file name is shown only for a student with no details at all. Long names are shortened with "…", and sections that do not fit continue on a second line, then "+3 more", so nothing overlaps. A sheet with a blank or unknown set says **Not scored** and why; one scored with the default set says so.

**On the sheet**, the boxes show each option, whatever the result of the question:

| Drawn | Means |
|---|---|
| Green box around a filled bubble | The student marked this option, and it is part of the correct answer. |
| Green box around an empty bubble | Part of the correct answer that the student did not mark: the answer they missed (on a question answered wrong, partly right or not attempted). |
| Red box | The student marked this option, and it is not part of the correct answer. When several options are marked, each one is green or red on its own; the badge gives the result of the question. |
| Grey box | A mark on a question that is not scored: a bonus question, a dropped question, or one beyond an attempt limit. These questions show no correct answer. |
| Badge beside the question | Green tick: right. Red cross: wrong, several marks or unreadable. Amber tick: partly right. Grey dash in a ring: not attempted. Grey star: bonus. Grey slash: dropped or ignored. |
| Number next to the badge | The marks the question earned: `+4`, `−1`, `0`, `+2.5`. |

A question answered right shows only the student's own marks: when the key accepts alternatives ("A or C"), the other alternative is not boxed. Numeric answers marked digit by digit get boxes around the digits that were read (green when the answer is right, red when it is wrong, grey when the question is not scored) and, when the answer is wrong or blank, the key as green text, for example "key 12.5". Badges are placed where the sheet has empty paper (CRATOR looks at the print of the scans), so they never cover a bubble, a question number or printed text. A badge is also never placed closer to the next question's number than to its own bubbles, where it could be read as belonging to the next question. On tightly packed sheets badges are smaller and the marks number is left out. When the columns of questions are packed so closely that there is no such place, those columns show no badges at all; the box colours still show every result.

What is drawn is what was scored: the answers as read, with the corrections made on the Results screen. If a correction changed an answer, the box is around the corrected option even if the ink is elsewhere.

![Part of a checked sheet at full size: green boxes on the correct answers (around the student's mark, or around an empty bubble where they missed it), red boxes on wrong marks, and a tick, cross or dash with the marks beside every question](shot:evaluate-checked-sheet-detail)

- **File names**: "Roll - Name.jpg" from the student details (the first column with "name" in its name, and a roll or ID column; with no student details chosen, the template's name and roll number fields), for example `1001 - Riya Das.jpg`; with only one of them, that one; with neither, the scan's file name. Repeated names are numbered: `1001 - Riya Das (2).jpg`.
- **Which students**: every graded student whose sheet was aligned. Sheets left out of grading (unreadable) and sheets whose corner markers were not found get no image; a note from grading lists them.
- **Size**: each image is 1600 to 1800 pixels wide, sharp enough to print on A4, and usually 0.4 to 1 MB. For 1,000 students allow up to 1 GB of disk space.
- **Speed**: the images are drawn on all processor cores while you wait, at thousands of sheets per minute on a modern computer.
- **Grading again** replaces the folder as a whole, only once every new image is ready. Close any image you have open from the folder first: if Windows keeps a file in use, the old folder stays and a note says the checked sheets could not be written.

### Files CRATOR keeps for itself {#evaluate-files-internal}
<!-- keywords: evaluation_result.json, evaluation_summary.json, .crator files -->

In `<results folder>\.crator\` grading keeps `evaluation.json` (your settings), `evaluation_result.json` (the full result behind the dashboard) and `evaluation_summary.json` (the last grading: date, files written, the folder they went to, notes). Do not edit or delete them; they always stay in the results folder, whatever you choose in **Save files in**.

## Common tasks {#evaluate-tasks}
<!-- keywords: how to, step by step, tasks -->

### Grade a simple test {#evaluate-task-simple}
<!-- keywords: simple test, first grading, step by step grading -->

1. Click **Evaluate** in the sidebar and click the batch.
2. On **Answer key**, click question 1 and type the key (for example `CABDA…`), or use **Type answers** and paste it.
3. Check the **Progress** panel: no **Missing** questions.
4. On **Marking**, pick a preset (for example **+1 / 0**).
5. Optional: on **Grades & ranking**, pick a grade preset and turn on **Report pass / fail**.
6. Click **Grade**. When **Grading finished** appears, click **Excel** or **Analysis PDF** in the files bar.

### JEE Main or NEET style negative marking {#evaluate-task-negative}
<!-- keywords: JEE Main marking, NEET marking, +4 -1 setup -->

1. Enter the key.
2. On **Marking**, click **+4 / −1**. Keep **Several options marked** on **Wrong**.
3. For subject-wise scores, add sections (for example **Split in 3**, then rename them Physics, Chemistry, Mathematics).
4. NEET Section B (answer any 10 of 15): put those questions in their own section with **Attempt limit** 10.
5. On **Grades & ranking**, add tie-breaks by section if your rules use them. Click **Grade**.

### JEE Advanced style multi-correct section {#evaluate-task-jee-advanced}
<!-- keywords: JEE Advanced setup, multi-correct section, partial marks setup -->

1. In the key, mark the correct options of each multi-correct question with [[Shift]]-click (they stay **Require all marked options**).
2. On **Marking**, add a section for those questions (**Questions** `1-6`, for example).
3. Turn on **Own marks** with **Correct** 4 and **Wrong** 2 (stored as −2).
4. Set **Multi-correct questions** to **JEE Advanced**.
5. Grade. A student who marks two of three correct options and nothing wrong gets +2.

### Fix a wrong key after grading {#evaluate-task-fix-key}
<!-- keywords: wrong key, change key after grading, correct the key, regrade after key change -->

1. On **Results**, open the **Questions** panel and click **Needs a look** to see suspicious questions.
2. Select the question and check the option bars and the miskey note.
3. On **Answer key**, correct the answer (or drop / bonus the question from its ⋯ menu).
4. Click **Grade again**. All files and the dashboard are updated.

### Re-grade after correcting sheets {#evaluate-task-regrade}
<!-- keywords: regrade after review, correct sheet then grade, edits included -->

Corrections made on the [Results](app:results) screen (bubbles, roll numbers, set values, handwriting) are included the next time you grade. Correct the sheets, return to Evaluate and click **Grade again**. You do not need to process the batch again.

### Give each student their checked sheet {#evaluate-task-checked-sheets}
<!-- keywords: share checked sheets, send marked sheet, print checked sheets, parent teacher meeting -->

1. On the Results tab, tick **Checked sheets (images)** in **Files to write** (in **Grade again** after the first grading).
2. Click **Grade again** and wait for "Drawing checked sheets" to finish.
3. Click **Checked sheets** in the files bar: File Explorer opens the folder, one image per student named "Roll - Name.jpg".
4. Print them, or send each student their own file. For a single student you can also open them in the Students list, choose **Checked sheet** and click **Save image**.

## Troubleshooting {#evaluate-troubleshooting}
<!-- keywords: problem, not working, help, troubleshooting, error -->

### The Grade button is greyed out {#evaluate-trouble-grade-disabled}
<!-- keywords: cannot grade, grade disabled, grade button grey -->

Point at the button to see why:

- "Enter or import the answer key first.": no set has any answer yet.
- A settings problem: the red **These settings cannot be used yet** notice at the top of the Answer key, Marking or Grades & ranking tab says what to fix.
- **Grading…**: a grading of this batch is already running.

### Many students score 0 or show an unknown set {#evaluate-trouble-unknown-set}
<!-- keywords: score zero, all zero, unknown set, not ranked, unkeyed set -->

Students with an unknown set are scored 0, not ranked and left out of the statistics. Check the notes from grading and:

- **Which field tells the set?** points at the right column.
- Every set used on the sheets has a key, named exactly as the sheet reads it (`AA`, not `A`, for a paper type filled in two columns). See [Paper type in the template](guide:troubleshooting-paper-type).
- For sheets with a blank or odd set value: correct the value on the Results screen, or choose a set in **If the set is blank or unreadable**.

### A question is not scored {#evaluate-trouble-unscored}
<!-- keywords: question not scored, zero for everyone, missing key, not counted -->

A question earns nobody marks and is left out of the maximum when it has no answer in the student's set (see **Missing** in the Progress panel, per set) or when it is dropped. In the Questions table such questions show **No key** or **Dropped**.

### Imported answers went into the wrong set {#evaluate-trouble-import-set}
<!-- keywords: import wrong set, imported into set A, single key import -->

A file with one key always fills the set you are viewing. Select the right set chip before importing. A file with several keys fills sets by name: if your sets are `AA`, `BB` …, the file must use the same names (for example columns **Answer AA**, **Answer BB**); otherwise new sets `A`, `B` … are created next to them. Delete the extra sets with their **×**.

### Import notes and "Not understood" {#evaluate-trouble-import-warnings}
<!-- keywords: not understood, is not a valid answer, does not match any question, import warning -->

- "'E' is not a valid answer (options: A, B, C, D)": the cell has an option the question does not have, or a typo.
- "'Q51' does not match any question in this template": the file has more questions than the template, or uses names CRATOR cannot match. Use `Q1`, `1` or the template's own names.
- "No answer column was found (expected a column named Answer).": name the column **Answer** (or **Key**, **Correct**).
- "The answer key layout was not recognised. Use the CRATOR template, or columns Question and Answer.": use **Download Excel template**.
- In **Type answers**, "Not understood for: …" lists entries that do not fit the question (for example a letter for a numeric question).

### The partial marking choice is missing {#evaluate-trouble-partial-missing}
<!-- keywords: multi-correct questions option missing, no partial marking option -->

**Multi-correct questions** appears in a section card only when the template has questions that allow several answers. Questions outside sections always use exact match. Without that option, a multi-correct key (several options with **Require all marked options**) is scored by exact match.

### Passed and Failed are greyed out {#evaluate-trouble-pass-filters}
<!-- keywords: passed filter disabled, failed filter disabled, no pass column -->

Turn on **Report pass / fail** on the Grades & ranking tab and grade again.

### No flags in the Questions panel {#evaluate-trouble-no-flags}
<!-- keywords: no flags, item flags missing, too few students -->

The statistical flags need at least 10 graded students. With several sets whose keys differ for a question, Possible miskey and Unused option are not checked for that question.

### Reliability shows "-" {#evaluate-trouble-reliability}
<!-- keywords: reliability dash, needs more students -->

It needs at least two graded students, at least two scored questions, and some difference between the students: different totals (for Cronbach's alpha) or different numbers of right answers (for KR-20, shown with "(KR-20)"). With very small groups the number is not meaningful anyway.

### A student has no checked sheet {#evaluate-trouble-checked-missing}
<!-- keywords: checked sheet missing, no checked image, could not be drawn, checked sheets not written -->

- The sheet's corner markers were not found (the sheet is absent or left out): there is no straightened scan to mark. Fix the sheet on the [Results](app:results) screen if you can, then grade again.
- The scan was moved, renamed or replaced after processing: "The scan is missing or cannot be read" or "The scan has changed since it was processed". Put it back, or process the batch again.
- "The checked sheets could not be written: the folder path is too long for Windows": choose a shorter folder in **Save files in**.
- "The checked sheets could not be written: …" after grading again: an image from the folder may be open in another program. Close it and grade again.

### Files could not be written or an old file opens {#evaluate-trouble-files}
<!-- keywords: file open in excel, permission denied, cannot overwrite, old results, file missing -->

- If the Excel or CSV results file is open in another program (Excel), Windows does not let CRATOR replace it: **Grading failed**, with a reason that mentions the file and *Access is denied* or *Permission denied*. Close the file and click **Grade again**.
- "That file is no longer there. Grade again to write it.": the file was moved or deleted after grading. "The folder with the result files no longer exists.": the **Save files in** folder was moved or deleted.
- **Grading could not start** with a folder message: the **Save files in** folder cannot be used (see [Save files in](guide:evaluate-results-folder)). Click **Change** to pick another folder, or **×** to use the results folder.
- A problem with a PDF (for example the PDF is open in a viewer) does not stop grading: the Excel file is still written, the **Analysis PDF** (or **Report cards**) button is missing from the files bar, and the notes from grading say "The analysis PDF could not be written: …" (or "The student report cards could not be written: …"). Close any open copy of the PDF and grade again.

### Names show as boxes in the PDF {#evaluate-trouble-pdf-fonts}
<!-- keywords: boxes in pdf, hindi names pdf, non-latin, unicode, squares instead of letters -->

The PDFs use a standard Latin font, so names in other scripts (for example Devanagari) can appear as empty boxes. The Excel and CSV files show them correctly.

### The master sheet appears in the ranking {#evaluate-trouble-master-sheet}
<!-- keywords: master sheet ranked, teacher sheet in results, full marks sheet -->

A master sheet scanned with the batch is graded like any other sheet, usually with full marks at rank 1. Ignore that row, or leave the master sheet out of the batch and enter the key another way.
