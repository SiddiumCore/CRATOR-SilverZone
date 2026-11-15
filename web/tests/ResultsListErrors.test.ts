import { test } from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/api/http";
import { ListChanged, listError, ListPreparing, preparingText, ready } from "../src/api/resultsList";
import { sheetCount } from "../src/lib/handwriting";

// Review 4 of ADR-056 stage 2: "the list is being prepared" is never taken for done, and a list that changed is never
// used to resolve a selection by its places.

test("the agent's list-preparing error becomes ListPreparing with its progress and its words", () => {
	const progress = { kind: "handwriting", why: "open", done: 10, total: 40, seconds: 2 };
	const error = listError(new ApiError("The list of this batch is being prepared. Try again in a moment.", 409, "list_preparing", { preparing: progress }));
	assert.ok(error instanceof ListPreparing);
	assert.deepEqual((error as ListPreparing).progress, progress);
	assert.equal((error as ListPreparing).message, "The list of this batch is being prepared. Try again in a moment.");
});

test("the agent's list-changed error becomes ListChanged; any other error stays as it is", () => {
	assert.ok(listError(new ApiError("The list changed while you were selecting: select the sheets again.", 409, "list_changed")) instanceof ListChanged);
	const other = new ApiError("Sheet not found in this run.", 404);
	assert.equal(listError(other), other);
	const busy = new ApiError("The result files are being written.", 409);
	assert.equal(listError(busy), busy);
});

test("an older agent's 202 answer is still ListPreparing, but an answer that says it was done never is", () => {
	const progress = { kind: "build", why: "open", done: 0, total: 0, seconds: 0 };
	assert.throws(() => ready({ preparing: progress }), ListPreparing);
	assert.deepEqual(ready({ ok: true, sheet: null, listChanged: true, preparing: progress }), { ok: true, sheet: null, listChanged: true, preparing: progress });
	assert.deepEqual(ready({ items: [1, 2], version: 3 }), { items: [1, 2], version: 3 });
});

test("the progress says what is being done", () => {
	const plain = (value: number) => String(value);
	assert.equal(preparingText({ kind: "build", why: "open", done: 40, total: 200, seconds: 1 }, plain), "Preparing the list: 20 of 100 sheets");
	assert.equal(preparingText({ kind: "handwriting", why: "open", done: 0, total: 0, seconds: 1 }, plain), "Updating the list with the handwriting read…");
	assert.equal(preparingText({ kind: "edits", why: "bulk", done: 100, total: 200, seconds: 1 }, plain), "Updating the list with the changes: 50 of 100 sheets");
});

test("a batch whose count is not known is shown without a number, never as 0 sheets (Recent results, WP-E point 4)", () => {
	// The agent's placeholder for a batch not shown since it started whose record is held: null counts.
	assert.equal(sheetCount(null), "- sheets");
	assert.equal(sheetCount(undefined), "- sheets");
	assert.equal(sheetCount(Number.NaN), "- sheets");
	assert.equal(sheetCount(0), `${new Intl.NumberFormat().format(0)} sheets`);
	assert.equal(sheetCount(1), "1 sheet");
	assert.equal(sheetCount(109080), `${new Intl.NumberFormat().format(109080)} sheets`);
});
