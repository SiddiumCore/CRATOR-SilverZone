import { test } from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/api/http";
import { isMomentary, ListChanged, listError, ListPreparing } from "../src/api/resultsList";
import { PICTURE_TRIES, PICTURE_TRIES_WHILE_UPDATING, pictureDelay, transientPicture } from "../src/lib/pictureRetry";

// WINDOW2 item 3: a picture or a sheet refused for a moment (the list being updated as a reading, a finish step or a
// move ends) is asked again by itself; only a definite answer is said as an error.

test("a picture refused for a moment is asked again; a scan that is not there is said at once", () => {
	assert.equal(transientPicture(409), true); // the list being updated
	assert.equal(transientPicture(500), true);
	assert.equal(transientPicture(503), true);
	assert.equal(transientPicture(0), true); // no answer
	assert.equal(transientPicture(404), false); // the scan is not available / the sheet is not in the run
	assert.equal(transientPicture(400), false);
});

test("the picture's tries last about twenty seconds, never a tight loop", () => {
	let total = 0;
	for (let n = 0; n < PICTURE_TRIES; n++) {
		const wait = pictureDelay(n);
		assert.ok(wait >= 400 && wait <= 4000, String(wait));
		total += wait;
	}
	assert.ok(total >= 15000 && total <= 40000, String(total));
	// While the list is being updated (26 s measured at 1,09,080 sheets) the tries follow it, a second apart.
	assert.ok(PICTURE_TRIES_WHILE_UPDATING * 1000 >= 5 * 60 * 1000);
});

test("an open sheet refused for a moment is asked again; other errors are said", () => {
	const preparing = listError(new ApiError("The list is being prepared", 409, "list_preparing", { preparing: { kind: "handwriting", why: "", done: 10, total: 100, seconds: 1 } }));
	assert.ok(preparing instanceof ListPreparing);
	assert.equal(isMomentary(preparing), true);
	assert.equal(isMomentary(listError(new ApiError("changed", 409, "list_changed"))), true);
	assert.ok(listError(new ApiError("changed", 409, "list_changed")) instanceof ListChanged);
	assert.equal(isMomentary(new ApiError("The batch changed while it was read. Try again.", 409)), true);
	assert.equal(isMomentary(new ApiError("busy", 503)), true);
	assert.equal(isMomentary(new TypeError("Failed to fetch")), true);
	assert.equal(isMomentary(new ApiError("Sheet not found in this run.", 404)), false);
	assert.equal(isMomentary(new ApiError("bad", 400)), false);
	assert.equal(isMomentary(new Error("anything else")), false);
});
