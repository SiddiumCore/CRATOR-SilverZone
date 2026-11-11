import { test } from "node:test";
import assert from "node:assert/strict";
import { withPatch } from "../src/lib/saveQueue";
import type { SheetRow } from "../src/api/platform";

// Printed details (SilverZone, owner 11 November 2026): a printed value the student corrected is a note, not a
// problem. On the Results screen, verifying the sheet or typing another value keeps it, so the Correction column of
// the result files still names it (as the agent records it: runstore.load_run, assemble.INFORMATION).

const row = (issues: SheetRow["issues"], status: SheetRow["status"] = "review"): SheetRow => ({
	i: 0, file: "a.jpg", rel: "a.jpg", folder: "x", status, issues, edited: [], verified: false,
	values: { Name: "Pihuli Malkani", Email: "a@b" },
});
const corrected = { col: "Name", code: "hw_corrected", msg: "Corrected by hand on the sheet" };
const unclear = { col: "Email", code: "icr_low", msg: "Handwriting unclear" };

test("verifying a sheet keeps its correction and makes it OK", () => {
	const next = withPatch(row([corrected, unclear]), { values: {}, verified: true });
	assert.deepEqual(next.issues, [corrected]);
	assert.equal(next.status, "ok");
});

test("a value typed over a corrected one stays a correction; a correction alone needs no review", () => {
	const next = withPatch(row([corrected, unclear]), { values: { Name: "PIHULI MALKANI" } });
	assert.deepEqual(next.issues, [corrected, unclear]);
	assert.equal(next.status, "review");
	const fixed = withPatch(next, { values: { Email: "pihuli@b.in" } });
	assert.deepEqual(fixed.issues, [corrected]);
	assert.equal(fixed.status, "ok");
});
