import { test } from "node:test";
import assert from "node:assert/strict";
import { act, create, type ReactTestInstance, type ReactTestRenderer } from "react-test-renderer";
import type { AiBatch, AiDone, AiResendPlan } from "../src/api/platform";
import { doneText } from "../src/lib/aiBatch";
import { doneLines, errorsLine, failedWords, partlyAnswered, resendQuestion, stillUnsureLine } from "../src/lib/aiResend";
import { ConfirmProvider, useConfirm } from "../src/ui";

// ADR-071 (owner, 9 December 2026, after one bundle was paid for twice: "It still said errors hai read with ai ... better
// communicate to the user"): once AI has read a run, Results says when, how many sheets and the cost; a send that would ask
// AI again asks first, with the count and the cost, Cancel the default; error sheets are never a reason to read with AI.

// The dialog's focus handling needs a document; the test renderer has none.
Object.assign(globalThis, { document: { addEventListener() {}, removeEventListener() {}, activeElement: null } });

const DONE: AiDone = {
	batch: { when: "2026-12-08T08:56:22+00:00", sheets: 90779, windows: 17532, values: 2983, failed: 1, readNow: 1, costUsd: 28.3163, costInr: 2662, mode: "batch", cancelled: false },
	words: "a Google batch on 8 Dec 2026, 14:26 read 90,779 sheets (₹2,662)",
};

test("what AI already read: when, how many sheets and the cost", () => {
	const lines = doneLines(DONE);
	assert.equal(lines.length, 1);
	assert.match(lines[0], /^Google batch of .+: AI read 90,779 sheets, ₹2,662 \(\$28\.32\)\.$/);
	const more = doneLines({
		...DONE,
		unsure: { when: "2026-12-08T09:36:34+00:00", sheets: 6930, costUsd: 3.375, costInr: 320, estimated: true },
		reading: { when: null, sheets: 96, boxes: ["Contact details"], costUsd: 0.05, costInr: 5, estimated: true },
	});
	assert.match(more[1], /^Unsure sheets read at once on .+: 6,930 sheets, about ₹320\.$/);
	assert.equal(more[2], "Boxes set to AI read with AI: 96 sheets, about ₹5.");
	// A batch sent again: the earlier one is named too (its money was spent).
	const twice = doneLines({ ...DONE, batch: { ...DONE.batch!, earlier: [{ when: null, sheets: 90779, costUsd: 28.3163, costInr: 2662 }] } });
	assert.equal(twice[1], "Earlier Google batch: AI read 90,779 sheets, ₹2,662 ($28.32).");
	// A corrections-only batch (ADR-070) names its windows, never "0 sheets".
	const windows = doneLines({ batch: { ...DONE.batch!, sheets: 0, windows: 1200, costUsd: 0.2, costInr: 19 }, words: "" });
	assert.match(windows[0], /AI checked 1,200 correction windows/);
});

test("the sheets a finished batch could not read are offered on their own, with the cost", () => {
	assert.deepEqual(failedWords({ sheets: 1, costUsd: 0.0005, costInr: 1 }), {
		line: "1 sheet could not be read with AI and keeps its offline reading.",
		button: "Read this sheet with AI (about ₹1)",
	});
	assert.equal(failedWords({ sheets: 12, costUsd: 0.006, costInr: 1 }).button, "Read these 12 sheets with AI (about ₹1)");
});

test("error sheets (also a sheet of another form) are never a reason to read with AI", () => {
	const line = errorsLine(66);
	assert.match(line, /^The 66 error sheets could not be read properly \(corner markers not found, alignment unsure, another form, image not opened\): AI cannot read them either\./);
	assert.doesNotMatch(line, /read (them )?with AI|Google batch/);
	assert.equal(errorsLine(0), "");
	assert.match(errorsLine(1), /^The error sheet could not be read properly .+AI cannot read it either\. Correct it here, scan it again, or process it with the right template\.$/);
});

test("what is still unsure after AI read the run is AI's own doubt, for a person, with no button", () => {
	assert.equal(stillUnsureLine(4, 4), "4 handwriting boxes on 4 sheets are still unsure after AI read them: AI's own doubts, listed in Handwriting To Check for a person.");
});

const PLAN: AiResendPlan = { what: "batch", already: DONE, sheets: 90780, windows: 17532, costUsd: 28.94, costInr: 2800 };

test("the question before a re-send says what AI did, that the sheets have answers, the count and the cost", () => {
	const question = resendQuestion(PLAN);
	assert.equal(question.title, "Send this batch to Google again?");
	assert.equal(question.lines[0], "AI has already read this batch:");
	assert.match(question.lines[1], /AI read 90,779 sheets, ₹2,662/);
	assert.equal(question.lines[2], "These sheets already have AI's answers: you would pay again for answers the batch already has.");
	assert.equal(question.lines[3], "This sends 90,780 sheets and about 17,532 correction windows to Google again, in a new Google batch: about ₹2,800.");
	assert.equal(question.confirmLabel, "Send 90,780 sheets again (about ₹2,800)");
	assert.equal(question.danger, true); // Cancel is the default (the shared dialog focuses it for a danger question)
	const unsure = resendQuestion({ ...PLAN, what: "unsure", sheets: 6930, windows: 0, costInr: 330 });
	assert.equal(unsure.title, "Read the unsure sheets with AI again?");
	assert.match(unsure.lines[3], /^This sends 6,930 sheets to AI again, at once and at the full price: about ₹330\./);
	assert.equal(unsure.confirmLabel, "Read 6,930 sheets again (about ₹330)");
	const template = resendQuestion({ ...PLAN, what: "template", sheets: 90780, windows: 0, costInr: 4500 });
	assert.equal(template.title, "Read the boxes set to AI with AI again?");
	assert.match(template.lines[3], /^This sends up to 90,780 sheets to AI again, at once and at the full price: about ₹4,500\.$/);
	const windows = resendQuestion({ ...PLAN, sheets: 0, windows: 1200, costInr: 22 });
	assert.match(windows.lines[3], /^This sends about 1,200 correction windows to Google again/);
});

test("a re-send question opens with Cancel focused and the send in red; Cancel sends nothing", async () => {
	let ask: ReturnType<typeof useConfirm> | null = null;
	function Asker() {
		ask = useConfirm();
		return null;
	}
	let renderer: ReactTestRenderer;
	act(() => {
		renderer = create(
			<ConfirmProvider>
				<Asker />
			</ConfirmProvider>,
		);
	});
	const question = resendQuestion(PLAN);
	let answer: Promise<boolean> | null = null;
	act(() => {
		answer = ask!({ title: question.title, body: question.lines.join(" "), confirmLabel: question.confirmLabel, danger: question.danger });
	});
	const buttons = renderer!.root.findAll((node: ReactTestInstance) => node.type === "button" && node.props.className?.includes("btn"));
	const footer = buttons.filter((node) => !node.props["data-close"]);
	assert.deepEqual(footer.map((node) => textOf(node)), ["Cancel", "Send 90,780 sheets again (about ₹2,800)"]);
	assert.equal(footer[0].props["data-autofocus"], ""); // Cancel: the default
	assert.equal(footer[1].props["data-autofocus"], undefined);
	assert.match(footer[1].props.className, /danger/);
	act(() => footer[0].props.onClick());
	assert.equal(await answer!, false);
	act(() => renderer!.unmount());
});

function textOf(node: ReactTestInstance): string {
	return node.children.map((child) => (typeof child === "string" ? child : textOf(child))).join("").trim();
}

test("a batch that read only the sheets AI could not read says so", () => {
	const batch = {
		id: "b2", state: "done", message: "", created: "", sheets: 1, notSent: 0, parts: 1, partsDone: 1, mode: "failed", google: [], googleCounts: {},
		full: false, lastChecked: null, nextCheck: null, checkEvery: 120, checking: false, filesWritten: true, warnings: [], cancelRequested: false,
		result: { sheets: 1, values: 3, skipped: 0, now: 1, failed: 0, notSent: 0, costUsd: 0.0005, tokens: { batchIn: 0, batchOut: 0, nowIn: 1, nowOut: 1 }, notes: [] },
	} as unknown as AiBatch;
	assert.equal(doneText(batch), "AI read 1 sheet it could not read before (3 values from AI), at once. Cost about ₹0.05 ($0.0005) (read at once, at the full price).");
});

// Review of 9 December 2026: a confirmed re-send cancelled before any answer read nothing; the agent then names the earlier
// batch (its answers are still in) and says the batch sent again was cancelled. Results keys its notice, its strips and its
// questions on aiDone, so the answers stay "in" and nothing is a plain button that pays again.
test("a batch sent again and cancelled before any answer: the earlier answers are still in", () => {
	const done: AiDone = { ...DONE, batch: { ...DONE.batch!, noAnswer: { when: "2026-12-09T05:30:00+00:00", cancelled: true } } };
	const lines = doneLines(done);
	assert.match(lines[0], /^Google batch of .+: AI read 90,779 sheets, ₹2,662 \(\$28\.32\)\.$/);
	assert.match(lines[1], /^The Google batch sent again on .+ was cancelled before any answer\.$/);
	assert.equal(partlyAnswered(done), null); // the earlier batch finished: its sheets have their answers
	const question = resendQuestion({ ...PLAN, already: done });
	assert.equal(question.lines[2], "The Google batch sent again on " + lines[1].slice("The Google batch sent again on ".length));
	assert.equal(question.lines[3], "These sheets already have AI's answers: you would pay again for answers the batch already has.");
	assert.equal(stillUnsureLine(4, 4, partlyAnswered(done)), stillUnsureLine(4, 4));
});

test("after a batch cancelled part-way the words say how many sheets have AI's answers", () => {
	const partly: AiDone = { ...DONE, batch: { ...DONE.batch!, cancelled: true } };
	assert.equal(partlyAnswered(partly), 90779);
	const question = resendQuestion({ ...PLAN, already: partly });
	assert.equal(question.lines[2], "90,779 of these sheets already have AI's answers: you would pay again for those.");
	assert.equal(question.lines[3], "This sends 90,780 sheets and about 17,532 correction windows to Google again, in a new Google batch: about ₹2,800.");
	const unsure = resendQuestion({ ...PLAN, already: partly, what: "unsure", sheets: 6930, windows: 0, costInr: 330 });
	assert.equal(unsure.lines[2], "The batch was cancelled after AI read 90,779 sheets: those of these sheets it read already have AI's answers, and you would pay again for those.");
	assert.equal(unsure.lines[3], "This sends 6,930 sheets to AI again, at once and at the full price: about ₹330.");
	assert.equal(
		stillUnsureLine(4, 4, partlyAnswered(partly)),
		"4 handwriting boxes on 4 sheets are unsure. The Google batch was cancelled after AI read 90,779 sheets: on those, AI's own doubts; on the others, the offline reading's. Listed in Handwriting To Check.",
	);
	// A reading of every sheet with AI, or an earlier batch that finished: every sheet has its answers.
	assert.equal(partlyAnswered({ ...partly, reading: { when: null, sheets: 96, boxes: [], costUsd: 0.05, costInr: 5, estimated: true } }), null);
	assert.equal(partlyAnswered({ ...partly, batch: { ...partly.batch!, earlier: [{ when: null, sheets: 26, costUsd: 0.01, costInr: 1 }] } }), null);
	// A tiny cost reads in paise on the screen, never "₹0".
	assert.match(doneLines({ batch: { ...DONE.batch!, sheets: 26, costUsd: 0.0005, costInr: 0 }, words: "" })[0], /AI read 26 sheets, ₹0\.05 \(\$0\.0005\)\.$/);
});
