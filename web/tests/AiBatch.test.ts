import { test } from "node:test";
import assert from "node:assert/strict";
import { ago, aiBatchLine, batchProgress, batchSteps, checksText, costText, doneText, inTime } from "../src/lib/aiBatch";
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
	const stages = { total: 1000, sent: 1000, read: 340, in: 250, partsSent: 4, partsAtGoogle: 3, partsIn: 1, partsToSend: 0 };
	assert.equal(aiBatchLine(batch({ stages }), NOW).text, "At Google · 340/1,000 read");
	assert.match(aiBatchLine(batch({ stages }), NOW).detail, /Google is reading 1,000 sheets at half price; 250 are in\. Checked 2 min ago\./);
	assert.equal(aiBatchLine(batch({ state: "sending", parts: 11, stages: { ...stages, partsSent: 7, read: 0 } }), NOW).text, "Sending · 7/11 parts at Google");
	assert.equal(aiBatchLine(batch({ state: "reading", stages }), NOW).text, "Laying answers in · 250/1,000");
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
	// ADR-067: "Unsure sheets now" is no longer offered; it became the batch, said once on the Process screen.
	const unsure = migratePreferences({ aiAfter: "now" }).prefs;
	assert.equal(unsure.aiAfter, "batch");
	assert.equal(unsure.handwritingNotice, true);
	assert.equal(migratePreferences({ aiAfter: "tomorrow" }).prefs.aiAfter, "batch");
	// A choice made before (no reading first, nothing sent after the batch) is kept: AI during the reading.
	const kept = migratePreferences({ aiUnsureOnly: false, aiUnsureAuto: false }).prefs;
	assert.equal(kept.handwritingMode, "ai");
	assert.equal(kept.aiWhen, "now");
	assert.equal(kept.aiUnsureOnly, false);
});

test("the cost is told in rupees first, with enough digits for a small batch", () => {
	assert.equal(costText(0.0048), "₹0.45 ($0.0048)");
	assert.equal(costText(0.2234), "₹21.00 ($0.223)");
	assert.equal(costText(365.5), "₹34,357 ($365.50)");
});

test("how far a batch is: its steps and one bar for the whole of it", () => {
	const stages = { total: 1000, sent: 750, read: 600, in: 250, partsSent: 3, partsAtGoogle: 2, partsIn: 1, partsToSend: 1 };
	const steps = batchSteps(batch({ state: "sending", parts: 4, stages }));
	assert.deepEqual(steps.map((step) => [step.name, step.count, step.state]), [
		["Packed", "1,000", "done"],
		["Sent", "3/4 parts", "now"],
		["Read by Google", "600/1,000", "now"],
		["In", "250/1,000", "now"],
		["Result files", "", "todo"],
	]);
	const bar = batchProgress(batch({ state: "sending", parts: 4, stages }))!;
	assert.equal(bar.max, 1000);
	assert.equal(Math.round(bar.value), Math.round(0.2 * 750 + 0.7 * 600 + 0.1 * 250));
	assert.deepEqual(batchProgress(batch({ state: "packing", packed: { done: 340, total: 1000 } })), { value: 340, max: 1000, label: "Packing the sheets" });
	const done = batchSteps(batch({ state: "done", filesWritten: true, stages: { ...stages, sent: 1000, read: 1000, in: 1000 } }));
	assert.ok(done.every((step) => step.state === "done"));
});

test("the corrected values' second round is said while it runs and counted when done (ADR-068)", () => {
	const stages = { total: 1000, sent: 1000, read: 1000, in: 1000, partsSent: 6, partsAtGoogle: 1, partsIn: 5, partsToSend: 0,
		checks: { total: 150, sent: 150, read: 150, in: 150 }, values: { total: 40, sent: 40, read: 12, in: 0, waiting: false } };
	assert.match(aiBatchLine(batch({ stages, values: 40 }), NOW).detail,
		/Corrected values \(a second round for the sheets AI marked\): 12\/40 read, 0 in\./);
	const result = { sheets: 1000, values: 3000, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0, tokens: { batchIn: 0, batchOut: 0, nowIn: 0, nowOut: 0 }, notes: [],
		checks: 150, checksMarked: 40, valueSheets: 39, valuesNone: 6, valuesUnclear: 4, valuesFailed: 1 };
	const lines = checksText(batch({ state: "done", values: 40, result }));
	assert.ok(lines.includes("AI read the corrected values of 39 sheets it marked: on 6 none of the five details was corrected (the correction is elsewhere); 4 with a value it could not read for sure (listed in Handwriting To Check)."), lines.join(" | "));
	assert.ok(lines.includes("1 sheet without AI's values keeps its value columns blank."));
	// A template without value columns: nothing said about values (as before ADR-068).
	assert.equal(checksText(batch({ state: "done", result: { ...result, valueSheets: undefined, valuesNone: undefined, valuesUnclear: undefined, valuesFailed: undefined } })).length, 1);
});

test("a run read with AI while reading checks its windows at once: no Google batch said (ADR-068)", () => {
	const result = { sheets: 0, values: 0, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0.01, tokens: { batchIn: 0, batchOut: 0, nowIn: 1, nowOut: 1 }, notes: [],
		checks: 300, checksMarked: 70, checksNow: 300, valueSheets: 70, valuesNow: 70 };
	const text = doneText(batch({ state: "done", mode: "now", sheets: 0, result }));
	assert.match(text, /^AI checked the correction window of 300 sheets the check found a mark on: 70 with a correction\. AI read the corrected values of 70 sheets it marked\./);
	assert.match(text, /\(read at once, at the full price\)\.$/);
	assert.doesNotMatch(text, /Google did not answer|AI read 0 sheets/);
});

test("the correction windows sent to AI are counted apart from the sheets (ADR-066)", () => {
	const result = { sheets: 913, values: 3652, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0.2234, tokens: { batchIn: 1, batchOut: 1, nowIn: 0, nowOut: 0 }, notes: [] };
	const finished = batch({ state: "done", checks: 140, checksNotSent: 1, result: { ...result, checks: 138, checksMarked: 41, checksNow: 2, checksFailed: 1 } });
	const text = doneText(finished);
	assert.match(text, /^AI read 913 sheets \(3,652 values from AI\)\. AI checked the correction window of 138 sheets the check found a mark on: 41 with a correction\./);
	assert.match(text, /2 windows Google did not answer were read at once, at the full price\./);
	assert.match(text, /2 sheets without AI's answer keep the check's own Correction\./);
	assert.match(text, /Cost about ₹21\.00/);
	// a batch without windows says nothing of them
	assert.deepEqual(checksText(batch({ state: "done", result })), []);
	assert.doesNotMatch(doneText(batch({ state: "done", result })), /correction window/);
	const stages = { total: 1000, sent: 1000, read: 340, in: 250, partsSent: 5, partsAtGoogle: 4, partsIn: 1, partsToSend: 0, checks: { total: 140, sent: 140, read: 70, in: 0 } };
	const line = aiBatchLine(batch({ stages, checks: 140 }), NOW);
	assert.equal(line.text, "At Google · 340/1,000 read");
	assert.match(line.detail, /Correction windows: 70\/140 read, 0 in\./);
});

test("a batch of correction windows only counts and names its windows, never its 0 sheets (ADR-070, review F1)", () => {
	const stages = { total: 0, sent: 0, read: 0, in: 0, partsSent: 1, partsAtGoogle: 1, partsIn: 0, partsToSend: 0,
		checks: { total: 353, sent: 353, read: 120, in: 0 }, values: { total: 0, sent: 0, read: 0, in: 0, waiting: true } };
	const windows = (fields: Partial<AiBatch>) => batch({ sheets: 0, checks: 353, checksNotSent: 0, values: 0, windowsOnly: true, stages, ...fields });
	const waiting = aiBatchLine(windows({}), NOW);
	assert.equal(waiting.text, "At Google · 120/353 read");
	assert.equal(waiting.detail, "Google is checking 353 correction windows at half price; 0 are in. Checked 2 min ago.");
	assert.equal(aiBatchLine(windows({ state: "sending", message: "Sending 353 correction windows to Google" }), NOW).detail, "Sending 353 correction windows to Google. Google has read 120 of 353 so far.");
	assert.equal(aiBatchLine(windows({ state: "sending", stages: { ...stages, checks: { total: 353, sent: 0, read: 0, in: 0 } } }), NOW).detail, "Sending 353 correction windows to Google.");
	assert.equal(aiBatchLine(windows({ state: "reading", stages: { ...stages, checks: { total: 353, sent: 353, read: 353, in: 200 } } }), NOW).text, "Laying answers in · 200/353");
	assert.equal(aiBatchLine(windows({ state: "packing", checks: undefined, packed: { done: 0, total: 0 } }), NOW).detail, "The correction windows are being packed for Google's batch.");
	assert.match(aiBatchLine(windows({ state: "sending", full: true }), NOW).detail, /CRATOR sends the correction windows when there is room/);
	// One bar (the Results list; the Process screen's recent list says it as "AI 44%") and the steps.
	const bar = batchProgress(windows({}))!;
	assert.deepEqual([bar.max, Math.round(bar.value), Math.round((100 * bar.value) / bar.max)], [353, Math.round(0.2 * 353 + 0.7 * 120), 44]);
	assert.deepEqual(batchSteps(windows({})).map((step) => [step.name, step.count, step.state]), [
		["Packed", "353", "done"],
		["Sent", "1/1 part", "done"],
		["Read by Google", "120/353", "now"],
		["In", "0/353", "now"],
		["Result files", "", "todo"],
	]);
	// The corrected values' second round (the same pictures asked again): counted with the windows.
	const second = windows({ values: 41, stages: { ...stages, checks: { total: 353, sent: 353, read: 353, in: 353 }, values: { total: 41, sent: 41, read: 12, in: 0, waiting: false } } });
	assert.equal(aiBatchLine(second, NOW).text, "At Google · 365/394 read");
	assert.equal(aiBatchLine(second, NOW).detail,
		"Google is checking 353 correction windows at half price; 353 are in. Corrected values (a second round for the sheets AI marked): 12/41 read, 0 in. Checked 2 min ago.");
	assert.equal(batchProgress(second)!.max, 394);
	// Done: what AI found in the windows, never "AI read 0 sheets (0 values from AI)".
	const result = { sheets: 0, values: 0, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0.05, tokens: { batchIn: 1, batchOut: 1, nowIn: 0, nowOut: 0 }, notes: [],
		checks: 353, checksMarked: 41, valueSheets: 41, valuesUnclear: 2 };
	const text = doneText(windows({ state: "done", result }));
	assert.equal(text, "AI checked the correction window of 353 sheets the check found a mark on: 41 with a correction. AI read the corrected values of 41 sheets it marked: "
		+ "2 with a value it could not read for sure (listed in Handwriting To Check). Cost about ₹4.70 ($0.0500).");
	assert.equal(aiBatchLine(windows({ state: "done", result }), NOW).detail, text);
	assert.equal(doneText(windows({ state: "done", mode: "now", result })), text.replace("($0.0500).", "($0.0500) (read at once, at the full price)."));
});

test("a batch of boxes keeps 2.6.1's words and counts, its windows beside it (review F1)", () => {
	const stages = { total: 1000, sent: 1000, read: 340, in: 250, partsSent: 5, partsAtGoogle: 4, partsIn: 1, partsToSend: 0, checks: { total: 140, sent: 140, read: 70, in: 0 } };
	const boxes = batch({ checks: 140, stages });
	assert.equal(aiBatchLine(boxes, NOW).detail, "Google is reading 1,000 sheets at half price; 250 are in. Correction windows: 70/140 read, 0 in. Checked 2 min ago.");
	assert.equal(aiBatchLine(batch({ state: "sending", checks: 140, stages }), NOW).detail, "Sending 1,000 sheets to Google. Google has read 340 of 1,000 so far.");
	assert.equal(aiBatchLine(batch({ state: "packing" }), NOW).detail, "The sheets are being packed for Google's batch.");
	assert.equal(aiBatchLine(batch({ state: "sending", full: true }), NOW).detail,
		"Google's queue for this AI key is full: CRATOR sends the sheets when there is room (it tries every 2 minutes).");
	assert.equal(aiBatchLine(batch({ state: "reading", checks: 140, stages }), NOW).text, "Laying answers in · 250/1,000");
	assert.deepEqual(batchProgress(boxes), { value: 0.2 * 1000 + 0.7 * 340 + 0.1 * 250, max: 1000, label: "AI batch progress" });
	assert.equal(batchSteps(boxes)[2].count, "340/1,000");
	// A box batch that sent windows only because no sheet had a box value (sheets 0): 2.6.1's counts, unchanged.
	const noSheets = batch({ sheets: 0, checks: 3, stages: { ...stages, total: 0, sent: 0, read: 0, in: 0, checks: { total: 3, sent: 3, read: 1, in: 0 } } });
	assert.equal(aiBatchLine(noSheets, NOW).text, "At Google · 0/0 read");
	assert.equal(batchProgress(noSheets), null);
});
