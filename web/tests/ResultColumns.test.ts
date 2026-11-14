import { test } from "node:test";
import assert from "node:assert/strict";
import {
	anchoredLayout,
	cleanHidden,
	columnsForLayers,
	defaultLayout,
	hasHidden,
	hiddenOf,
	isDefaultLayout,
	layersForColumns,
	layoutRows,
	resolveLayout,
	titleClashes,
	titleOf,
	titleProblem,
	titlesOf,
	toLayout,
	usualPlaces,
} from "../src/lib/resultColumns";

// The result files' columns, CRATOR's own among the template's, each with its title (owner, 10 November 2026:
// "reorder the file path column or the error column"; "all the output columns are reorganisable and also
// renamable ... parity between the results and the layers"). The same cases as tests/test_result_layout.py.

const F = (fixed: string) => ({ fixed });
const COLUMNS = ["Roll", "Q1", "Q2", "Mobile"];
const header = (layout: ReturnType<typeof resolveLayout>) => layout.map((item) => titleOf(item));

test("without a saved order the files keep the order they always had", () => {
	assert.deepEqual(header(resolveLayout(undefined, COLUMNS, false)), ["File", "Roll", "Q1", "Q2", "Mobile", "Error", "Status", "Review Notes", "Folder", "File Path"]);
	assert.equal(header(resolveLayout([], COLUMNS, true)).at(-1), "Handwriting To Check");
});

test("File Path and Error can go anywhere; the template's columns fill their places in their own order", () => {
	const saved = [F("file"), "Roll", F("error"), "Q1", "Q2", "Mobile", F("status"), F("notes"), F("folder"), F("path")];
	assert.deepEqual(header(resolveLayout(saved, COLUMNS, false)).slice(0, 4), ["File", "Roll", "Error", "Q1"]);
	assert.deepEqual(header(resolveLayout(saved, ["Q2", "Q1", "Roll", "Mobile"], false)).slice(0, 5), ["File", "Q2", "Error", "Q1", "Roll"]);
});

test("added and missing columns go where the agent puts them", () => {
	const saved = [F("path"), F("file"), "Roll", "Q1", F("error"), F("status"), F("notes"), F("folder")];
	assert.deepEqual(header(resolveLayout(saved, ["Roll", "Q1", "Q3"], false)), ["File Path", "File", "Roll", "Q1", "Q3", "Error", "Status", "Review Notes", "Folder"]);
	assert.deepEqual(header(resolveLayout([F("path"), F("file"), F("error")], ["Roll"], true)), ["File Path", "File", "Error", "Roll", "Status", "Review Notes", "Folder", "Handwriting To Check"]);
	assert.ok(isDefaultLayout(defaultLayout(COLUMNS, true), COLUMNS, true));
});

test("titles: only the header changes; a title equal to the name is no title", () => {
	const titles = { columns: { Mobile: "Mobile Number" }, fixed: { path: "Image Path" } };
	const rows = layoutRows(undefined, COLUMNS, false, titles);
	assert.equal(rows[4].name, "Mobile");
	assert.equal(rows[4].title, "Mobile Number");
	assert.deepEqual(rows.at(-1), { name: "File Path", title: "Image Path", fixed: "path" });
	assert.deepEqual(titlesOf(rows), titles);
	assert.deepEqual(titlesOf(rows.map((row) => ({ ...row, title: row.name }))), {});
	assert.deepEqual(toLayout(rows), defaultLayout(COLUMNS, false));
});

test("a title Access cannot take, or one another column has, is caught before saving", () => {
	assert.equal(titleProblem("Roll No (2026)"), null);
	for (const bad of ["Roll.No", "A!", "a[b]", 'say "x"', "x".repeat(65)]) assert.ok(titleProblem(bad), bad);
	const rows = layoutRows(undefined, COLUMNS, false);
	assert.deepEqual(titleClashes(rows.map((row) => (row.name === "Mobile" ? { ...row, title: "roll" } : row))), ["roll"]);
	assert.deepEqual(titleClashes(rows), []);
});

test("Usual places puts CRATOR's columns back and keeps the template's order", () => {
	const rows = layoutRows([F("path"), "Q2", F("error"), "Roll", F("file")], ["Q2", "Roll"], false);
	assert.deepEqual(usualPlaces(rows).map((row) => row.title), ["File", "Q2", "Roll", "Error", "Status", "Review Notes", "Folder", "File Path"]);
});

test("a layer dragged moves its columns as a block, and CRATOR's stay after the column they followed", () => {
	// Layers: 0 = Roll, 1 = the questions (Q1, Q2), 2 = Mobile. The questions go first.
	const entries = [
		{ item: 0, column: "Roll" },
		{ item: 1, column: "Q1" },
		{ item: 1, column: "Q2" },
		{ item: 2, column: "Mobile" },
	];
	const after = columnsForLayers(entries, new Map([[1, 0], [0, 1], [2, 2]]));
	assert.deepEqual(after, ["Q1", "Q2", "Roll", "Mobile"]);
	const saved = [F("path"), F("file"), "Roll", F("error"), "Q1", "Q2", "Mobile", F("status"), F("notes"), F("folder")];
	const moved = anchoredLayout(saved, COLUMNS, after, false);
	assert.deepEqual(header(resolveLayout(moved, after, false)), ["File Path", "File", "Q1", "Q2", "Roll", "Error", "Mobile", "Status", "Review Notes", "Folder"]);
});

test("a column order arranges the layers: each layer where its first column is", () => {
	const entries = [
		{ item: 0, column: "Roll" },
		{ item: 1, column: "Q1" },
		{ item: 1, column: "Q2" },
		{ item: 2, column: "Mobile" },
	];
	assert.deepEqual(layersForColumns(entries, ["Mobile", "Q2", "Roll", "Q1"], 3), [2, 1, 0]);
	assert.deepEqual(layersForColumns(entries, ["Roll", "Q1", "Q2", "Mobile"], 4), [0, 1, 2, 3]);
});

// SilverZone (owner, 11 November 2026): Correction, the printed values a student corrected by hand, is one of
// CRATOR's columns for a template with printed details; Handwriting To Check and Correction come and go apart.
test("Correction is one of CRATOR's columns when the template has printed details", () => {
	assert.deepEqual(header(resolveLayout(undefined, COLUMNS, ["check", "correction"])).slice(-2), ["Handwriting To Check", "Correction"]);
	assert.equal(header(resolveLayout(undefined, COLUMNS, true)).includes("Correction"), false);
	const moved = resolveLayout(["Roll", F("correction"), "Q1", F("file")], COLUMNS, ["correction"]);
	assert.deepEqual(header(moved).slice(0, 3), ["Roll", "Correction", "Q1"]);
	assert.equal(header(moved).includes("Handwriting To Check"), false);
	assert.ok(isDefaultLayout(undefined, COLUMNS, ["check", "correction"]));
	assert.equal(header(defaultLayout(COLUMNS, ["correction"])).at(-1), "Correction");
});

// Columns left out of the result files (owner, 14 November 2026): kept by name and key, listed with a mark, stored as
// result_layout.clean_hidden stores them.
test("left-out columns: listed with a mark, stored by name and key, cleaned as the agent cleans them", () => {
	const rows = layoutRows([F("path"), "Q1", F("file")], COLUMNS, false, { fixed: { path: "FILENM" } }, { columns: ["Q2", "Gone"], fixed: ["status", "path"] });
	assert.deepEqual(rows.filter((row) => row.hidden).map((row) => row.title), ["FILENM", "Q2", "Status"]);
	assert.equal(rows.find((row) => row.name === "Q1")?.hidden, undefined);
	assert.deepEqual(hiddenOf(rows), { fixed: ["path", "status"], columns: ["Q2"] });
	assert.deepEqual(hiddenOf(layoutRows(undefined, COLUMNS, false)), {});
	assert.deepEqual(cleanHidden({ columns: ["Q1", "Q1", "", 3], fixed: ["error", "bogus"], other: [1] }), { columns: ["Q1"], fixed: ["error"] });
	assert.deepEqual(cleanHidden(["Q1"]), {});
	assert.equal(hasHidden({ columns: [] }), false);
	assert.equal(hasHidden({ fixed: ["notes"] }), true);
	// A template column called "Error" is not CRATOR's Error.
	const named = layoutRows(undefined, ["Error", "Q1"], false, null, { columns: ["Error"] });
	assert.deepEqual(named.filter((row) => row.hidden).map((row) => [row.name, row.fixed]), [["Error", null]]);
});

test("a handwriting or boxed-character column is marked: listed in Handwriting To Check when unsure", () => {
	const rows = layoutRows(undefined, COLUMNS, true, null, { columns: ["Mobile"] }, ["Mobile"]);
	assert.deepEqual(rows.filter((row) => row.toCheck).map((row) => [row.name, Boolean(row.hidden)]), [["Mobile", true]]);
	assert.equal(rows.some((row) => row.fixed && row.toCheck), false);
});
