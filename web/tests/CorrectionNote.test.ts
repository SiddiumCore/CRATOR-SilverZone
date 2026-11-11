import { test } from "node:test";
import assert from "node:assert/strict";
import { withPatch } from "../src/lib/saveQueue";
import type { SheetRow } from "../src/api/platform";

// Printed details (SilverZone, owner 11 November 2026): a sheet a student wrote on in the printed details is a note
// for the sheet, not a problem (1 in the Correction column of the result files; the status is not changed by it). On
// the Results screen, verifying the sheet or typing a value keeps it, as the agent records it (runstore.load_run,
// assemble.INFORMATION).

const row = (issues: SheetRow["issues"], status: SheetRow["status"] = "review"): SheetRow => ({
	i: 0, file: "a.jpg", rel: "a.jpg", folder: "x", status, issues, edited: [], verified: false,
	values: { Name: "PIHUL MALKANI", Email: "a@b" },
});
const writtenOn = { col: "", code: "pr_marked", msg: "Printed details written on, check for a correction" };
const unclear = { col: "Email", code: "icr_low", msg: "Handwriting unclear" };

test("verifying a sheet keeps its note and makes it OK", () => {
	const next = withPatch(row([writtenOn, unclear]), { values: {}, verified: true });
	assert.deepEqual(next.issues, [writtenOn]);
	assert.equal(next.status, "ok");
});

test("typing a value keeps the note; the note alone needs no review", () => {
	const next = withPatch(row([writtenOn, unclear]), { values: { Name: "PIHULI MALKANI" } });
	assert.deepEqual(next.issues, [writtenOn, unclear]);
	assert.equal(next.status, "review");
	const fixed = withPatch(next, { values: { Email: "pihuli@b.in" } });
	assert.deepEqual(fixed.issues, [writtenOn]);
	assert.equal(fixed.status, "ok");
});
