import { test } from "node:test";
import assert from "node:assert/strict";
import { finishNotice, shortProgress } from "../src/lib/finishJob";
import { runPanelTitle, stopThrowsReadingAway } from "../src/components/RunSteps";

// Large runs (ADR-056): the Process panel says what a run is doing at every moment, and Results says when a batch's
// result files were not written whole.

test("the panel's title says what the run does now", () => {
	assert.equal(runPanelTitle({ state: "running", omrState: "preparing" }, false), "Preparing");
	assert.equal(runPanelTitle({ state: "running", omrState: "running" }, false), "Processing");
	assert.equal(runPanelTitle({ state: "running", omrState: "done", contactState: "running" }, true), "Reading handwriting");
	assert.equal(runPanelTitle({ state: "finalizing", omrState: "done", contactState: "stopped" }, true), "Finishing");
	assert.equal(runPanelTitle({ state: "stopping", omrState: "preparing" }, false), "Stopping");
});

test("the Save result files button shows how far the files got", () => {
	assert.equal(shortProgress("Writing the CSV and Excel files: 54,000 of 1,09,080 sheets (step 3 of 4)"), "Writing 54,000 / 1,09,080");
	assert.equal(shortProgress("Checking the batch: 5,767 sheets (step 2 of 3)"), "Checking 5,767");
	assert.equal(shortProgress("Checking the batch: 3,704 of 10,000 sheets (step 1 of 2)"), "Checking 3,704 / 10,000");
	assert.equal(shortProgress("Writing the Access database (step 4 of 4)"), "Writing…");
});

test("Results says when the result files were not written whole, and nothing when they were", () => {
	assert.equal(finishNotice(null), null);
	assert.equal(finishNotice({ state: "done" }), null);
	const failed = finishNotice({ state: "failed", stepWords: "Writing the result files", error: "The disk is full: free some space, then click Save result files." });
	assert.ok(failed?.startsWith("The result files could not be written (writing the result files): The disk is full"));
	assert.ok(finishNotice({ state: "interrupted", stepWords: "Checking the batch" })?.includes("perhaps because CRATOR was closed"));
	assert.ok(finishNotice({ state: "running" })?.startsWith("The result files are being written"));
});

test("Stop asks before it throws away a reading of every sheet, and only then (review F11)", () => {
	const waiting = { state: "running", omrState: "running", progress: { processed: 9, total: 9, remaining: 0, percent: 100, stage: "waiting_record", message: "Waiting: every sheet is read; ..." } };
	assert.equal(stopThrowsReadingAway(waiting as never, true), true);
	assert.equal(stopThrowsReadingAway({ ...waiting, progress: { ...waiting.progress, stage: "processing" } } as never, true), false);
	assert.equal(stopThrowsReadingAway({ ...waiting, state: "stopping" } as never, true), false);
	assert.equal(stopThrowsReadingAway(waiting as never, false), false);
	assert.equal(stopThrowsReadingAway(null, true), false);
});
