import { test } from "node:test";
import assert from "node:assert/strict";
import { fileColumns } from "../src/lib/fileColumns";
import { withPatch } from "../src/lib/saveQueue";
import type { ResultColumn, SheetRow } from "../src/api/platform";

// The Results screen's "In the result files" (owner, 12 November 2026): CRATOR's own columns Error, Correction,
// Handwriting To Check and Review Notes for the open sheet, as src/generic/export.py writes them, in the files' order
// and under their titles; up to date as soon as a value is typed or the sheet verified.

const run = { columns: ["Name", "Class", "Email", "Mobile", "Q1"], handwritingColumns: ["Email", "Mobile"] };
const layout: ResultColumn[] = [
	{ name: "File", title: "File", fixed: "file" },
	{ name: "Name", title: "Name", fixed: null },
	{ name: "Error", title: "Error", fixed: "error" },
	{ name: "Status", title: "Status", fixed: "status" },
	{ name: "Review Notes", title: "Review Notes", fixed: "notes" },
	{ name: "Handwriting To Check", title: "To check", fixed: "check" },
	{ name: "Correction", title: "Correction", fixed: "correction" },
];
const writtenOn = { col: "", code: "pr_marked", msg: "Printed details written on, check for a correction" };
const unclearMobile = { col: "Mobile", code: "icr_low", msg: "Handwriting unclear" };
const unclearEmail = { col: "Email", code: "hw_crossed", msg: "possibly crossed out or overwritten" };
const sheet = (patch: Partial<SheetRow> = {}): SheetRow => ({
	i: 0, file: "a.jpg", rel: "a.jpg", folder: "x", status: "review", issues: [], edited: [], verified: false,
	values: { Name: "PIHUL MALKANI", Class: "7", Email: "a@b", Mobile: "98", Q1: "A" }, printedUnchecked: false, ...patch,
});
const cells = (row: SheetRow, columns: ResultColumn[] = layout) =>
	Object.fromEntries(fileColumns(run, columns, row).map((cell) => [cell.title, cell.value]));

test("the four columns in the files' order, under their titles, as the files write them", () => {
	const row = sheet({ issues: [unclearMobile, writtenOn, unclearEmail] });
	assert.deepEqual(fileColumns(run, layout, row).map((cell) => cell.key), ["error", "notes", "check", "correction"]);
	assert.deepEqual(cells(row), {
		Error: "0",
		"Review Notes": "Mobile: Handwriting unclear; Email: possibly crossed out or overwritten",
		"To check": "Email, Mobile", // in the template's column order
		Correction: "1",
	});
});

test("an error sheet is 1 in Error; a sheet not written on is 0 in Correction, a sheet not checked blank", () => {
	assert.equal(cells(sheet({ status: "error" })).Error, "1");
	assert.equal(cells(sheet()).Correction, "0");
	assert.equal(cells(sheet({ printedUnchecked: true })).Correction, "");
	assert.equal(cells(sheet({ printedUnchecked: true, issues: [writtenOn] })).Correction, "");
});

test("typing a value and verifying change them at once, as the files will", () => {
	const typed = withPatch(sheet({ issues: [unclearMobile, writtenOn] }), { values: { Mobile: "9876543210" } });
	assert.deepEqual(cells(typed), { Error: "0", "Review Notes": "Edited: Mobile", "To check": "", Correction: "1" });
	const verified = withPatch(sheet({ issues: [unclearMobile, unclearEmail, writtenOn] }), { values: {}, verified: true });
	assert.deepEqual(cells(verified), { Error: "0", "Review Notes": "Verified by reviewer", "To check": "", Correction: "1" });
});

test("a batch without those columns shows none of them; an older agent (no layout) shows nothing", () => {
	const plain = layout.filter((column) => column.fixed !== "check" && column.fixed !== "correction");
	assert.deepEqual(Object.keys(cells(sheet(), plain)), ["Error", "Review Notes"]);
	assert.deepEqual(fileColumns(run, undefined, sheet()), []);
});

test("a column left out of the result files is still shown, marked", () => {
	const hidden = layout.map((column) => (column.fixed === "error" || column.fixed === "correction" ? { ...column, hidden: true } : column));
	const shown = fileColumns(run, hidden, sheet({ issues: [writtenOn] }));
	assert.deepEqual(shown.map((cell) => [cell.key, Boolean(cell.hidden)]), [["error", true], ["notes", false], ["check", false], ["correction", true]]);
	assert.equal(shown.find((cell) => cell.key === "correction")?.value, "1");
});

test("Handwriting To Check names only columns in the files (as export.table_rows, review finding F10)", () => {
	const row = sheet({ issues: [unclearMobile, unclearEmail] });
	assert.equal(cells(row)["To check"], "Email, Mobile");
	const withMobileOut: ResultColumn[] = [...layout, { name: "Mobile", title: "Mobile", fixed: null, hidden: true }];
	assert.equal(cells(row, withMobileOut)["To check"], "Email");
	assert.ok(cells(row, withMobileOut)["Review Notes"].includes("Mobile: Handwriting unclear")); // the notes stay
});
