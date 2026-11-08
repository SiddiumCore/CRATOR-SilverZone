import { test } from "node:test";
import assert from "node:assert/strict";
import { ago, aiBatchLine, costText, doneText, inTime } from "../src/lib/aiBatch";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import type { AiBatch } from "../src/api/platform";

// A run's Google batch (AI at half price; owner, 9 November 2026): the Results list shows one line for it,
// the review screen a strip; both use these words.

const NOW = 1_800_000_000;

function batch(fields: Partial<AiBatch>): AiBatch {
	return {
		id: "b1", state: "waiting", message: "", created: "2026-11-09T10:00:00+00:00", sheets: 1000, notSent: 0, parts: 1, partsDone: 0,
		google: ["RUNNING"], googleCounts: {}, full: false, lastChecked: NOW - 130, nextCheck: NOW + 50, checkEvery: 120, checking: false,
		result: null, filesWritten: false, warnings: [], cancelRequested: false, ...fields,
	};
}

test("times are told the way a person says them", () => {
	assert.equal(ago(NOW - 10, NOW), "just now");
	assert.equal(ago(NOW - 130, NOW), "2 min ago");
	assert.equal(ago(NOW - 3900, NOW), "1 h 5 min ago");
	assert.equal(ago(null, NOW), "not yet");
	assert.equal(inTime(NOW + 10, NOW), "in a few seconds");
	assert.equal(inTime(NOW + 100, NOW), "in 2 min");
});

test("each state of a batch has its own line", () => {
	assert.equal(aiBatchLine(batch({}), NOW).text, "At Google · checked 2 min ago");
	assert.match(aiBatchLine(batch({}), NOW).detail, /Google is reading 1,000 sheets at half price/);
	assert.equal(aiBatchLine(batch({ state: "packing", packed: { done: 340, total: 1000 } }), NOW).text, "Packing 340/1,000");
	const full = aiBatchLine(batch({ state: "sending", full: true }), NOW);
	assert.equal(full.tone, "review");
	assert.match(full.detail, /queue for this AI key is full/);
	assert.equal(aiBatchLine(batch({ state: "error", message: "No AI key is set up" }), NOW).tone, "error");
	assert.equal(aiBatchLine(batch({ state: "done" }), NOW).tone, "ok");
});

test("a finished batch says what AI did and what it cost", () => {
	const finished = batch({
		state: "done",
		result: { sheets: 913, values: 3652, skipped: 2, now: 1, failed: 0, notSent: 0, costUsd: 0.2234, tokens: { batchIn: 1, batchOut: 1, nowIn: 0, nowOut: 0 }, notes: [] },
	});
	const text = doneText(finished);
	assert.match(text, /^AI read 913 sheets \(3,652 values from AI\)\./);
	assert.match(text, /1 sheet Google did not answer was read at once, at the full price\./);
	assert.match(text, /2 sheets corrected, verified or rescanned meanwhile were left as they were\./);
	assert.match(text, /Cost about ₹21\.00 \(\$0\.223\)\./);
	assert.doesNotMatch(text, /could not be read/);
});

test("stored preferences gain the Google batch as the way to send, without losing a choice made", () => {
	assert.equal(DEFAULT_PREFS.aiAfter, "batch");
	assert.equal(DEFAULT_PREFS.aiUnsureOnly, true);
	assert.equal(migratePreferences({ aiUnsureOnly: true, aiUnsureAuto: true }).prefs.aiAfter, "batch");
	assert.equal(migratePreferences({ aiAfter: "now" }).prefs.aiAfter, "now");
	assert.equal(migratePreferences({ aiAfter: "tomorrow" }).prefs.aiAfter, "batch");
	// A choice made before (offline only, nothing sent by itself) is kept.
	const kept = migratePreferences({ aiUnsureOnly: false, aiUnsureAuto: false }).prefs;
	assert.equal(kept.aiUnsureOnly, false);
	assert.equal(kept.aiUnsureAuto, false);
});

test("the cost is told in rupees first, with enough digits for a small batch", () => {
	assert.equal(costText(0.0048), "₹0.45 ($0.0048)");
	assert.equal(costText(0.2234), "₹21.00 ($0.223)");
	assert.equal(costText(365.5), "₹34,357 ($365.50)");
});
