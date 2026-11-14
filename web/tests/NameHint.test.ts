import { test } from "node:test";
import assert from "node:assert/strict";
import { canTakeHint, renameHint, type HintedOutput } from "../src/editor/HintFromField";
import { fileColumns } from "../src/lib/fileColumns";
import { withPatch } from "../src/lib/saveQueue";
import type { ResultColumn, SheetRow, Zone } from "../src/api/platform";

// A doubtful letter of an e-mail address settled by another value of its box (ADR-062, src/generic/name_hint.py). The
// drawer offers it where the agent keeps it (fields.normalize_zone); on Results the note is a note, not a problem, and
// it is written in Review Notes, never in Handwriting To Check. Invented names only.

const zone = (patch: Partial<Zone> = {}): Zone => ({
	id: "z_contact",
	kind: "handwriting",
	name: "Contact details",
	engine: "gemini",
	rect: [20, 1484, 1225, 136],
	outputs: [
		{ name: "Parent_Name", hint: "", rect: [306, 1490, 488, 54] },
		{ name: "Email_ID", hint: "", rect: [121, 1546, 481, 65], charset: "email", check: true },
	],
	...patch,
});

test("an e-mail value with its own box in a box set to AI can take a hint from another value", () => {
	const z = zone();
	assert.equal(canTakeHint(z, z.outputs![1]), true);
	assert.equal(canTakeHint(z, z.outputs![0]), false); // not an e-mail address
	assert.equal(canTakeHint(zone({ engine: "local" }), z.outputs![1]), false);
	assert.equal(canTakeHint(zone({ printed: true }), z.outputs![1]), false);
	assert.equal(canTakeHint(z, { ...z.outputs![1], rect: undefined }), false); // no box of its own
	assert.equal(canTakeHint(zone({ outputs: [z.outputs![1]] }), z.outputs![1]), false); // no other value
	assert.equal(canTakeHint(zone({ charset: "email" }), { name: "Email_ID", rect: [121, 1546, 481, 65] }), true); // the box's kind
});

test("renaming the lending value keeps the link", () => {
	const outputs = [{ name: "Guardian_Name" }, { name: "Email_ID", hintFrom: "Parent_Name" } as HintedOutput];
	const renamed = renameHint(outputs, "Parent_Name", "Guardian_Name") as HintedOutput[];
	assert.equal(renamed[1].hintFrom, "Guardian_Name");
	assert.deepEqual(renameHint(outputs, "Other", "Another"), outputs);
});

const note = { col: "", code: "hw_hint", msg: 'Letter settled by another value: Email_ID has "m" where AI read "n", as in Parent_Name' };
const unclear = { col: "Mobile_Number", code: "icr_low", msg: "Handwriting unclear" };
const row = (issues: SheetRow["issues"], status: SheetRow["status"]): SheetRow => ({
	i: 0, file: "a.jpg", rel: "a.jpg", folder: "x", status, issues, edited: [], verified: false,
	values: { Parent_Name: "Velmora Quist", Email_ID: "velmora.quist88@gmail.com", Mobile_Number: "91234" },
});
const run = { columns: ["Parent_Name", "Email_ID", "Mobile_Number"], handwritingColumns: ["Parent_Name", "Email_ID", "Mobile_Number"] };
const columns: ResultColumn[] = [
	{ name: "Review Notes", title: "Review Notes", fixed: "notes" } as ResultColumn,
	{ name: "Handwriting To Check", title: "Handwriting To Check", fixed: "check" } as ResultColumn,
];
const cells = (sheet: SheetRow) => Object.fromEntries(fileColumns(run, columns, sheet).map((cell) => [cell.title, cell.value]));

test("the note is in Review Notes, not in Handwriting To Check, and needs no review", () => {
	assert.deepEqual(cells(row([note], "ok")), { "Review Notes": note.msg, "Handwriting To Check": "" });
	const fixed = withPatch(row([note, unclear], "review"), { values: { Mobile_Number: "9123450987" } });
	assert.deepEqual(fixed.issues, [note]);
	assert.equal(fixed.status, "ok");
	const verified = withPatch(row([note, unclear], "review"), { values: {}, verified: true });
	assert.deepEqual(verified.issues, [note]);
});
