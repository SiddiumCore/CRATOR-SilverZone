/**
 * Words for a run whose sheets already have AI's answers (ADR-071; owner, 9 December 2026, after the office PC paid twice
 * for one bundle: "It still said errors hai read with ai ... better communicate to the user"). Results says what AI already
 * read (when, how many sheets, the cost); a send that would ask AI again opens a question with the count and the cost,
 * Cancel the default; the sheets a finished batch could not read are offered on their own. Error sheets are scan problems:
 * never a reason to read with AI.
 */
import type { AiBatch, AiDone, AiResendPlan, AiResendWhat } from "../api/platform";
import { costText } from "./aiBatch";
import { formatDate, formatNumber } from "./store";

function plural(count: number, word: string): string {
	return `${formatNumber(count)} ${word}${count === 1 ? "" : "s"}`;
}

const rupees = (value: number) => `₹${formatNumber(value)}`;

/** What AI already read, a sentence each: "Google batch of 8 Dec 2026, 14:26: AI read 90,779 sheets, ₹2,662 ($28.32)." */
export function doneLines(done: AiDone): string[] {
	const lines: string[] = [];
	const at = (when: string | null | undefined) => (when ? ` of ${formatDate(when)}` : "");
	const on = (when: string | null | undefined) => (when ? ` on ${formatDate(when)}` : "");
	if (done.batch) {
		const batch = done.batch;
		if (batch.mode === "now") lines.push(`AI checked the correction windows of ${plural(batch.windows, "sheet")}${on(batch.when)}, ${costText(batch.costUsd)}.`);
		else if (!batch.sheets) lines.push(`Google batch${at(batch.when)}: AI checked ${plural(batch.windows, "correction window")}, ${costText(batch.costUsd)}.`);
		else lines.push(`Google batch${at(batch.when)}: AI read ${plural(batch.sheets, "sheet")}, ${costText(batch.costUsd)}.`);
		for (const item of batch.earlier ?? []) {
			if (item.mode === "now") lines.push(`Earlier, AI checked the correction windows of ${plural(item.windows ?? 0, "sheet")}${on(item.when)}, ${costText(item.costUsd)}.`);
			else if (!item.sheets && item.windows) lines.push(`Earlier Google batch${at(item.when)}: AI checked ${plural(item.windows, "correction window")}, ${costText(item.costUsd)}.`);
			else lines.push(`Earlier Google batch${at(item.when)}: AI read ${plural(item.sheets, "sheet")}, ${costText(item.costUsd)}.`);
		}
		if (batch.noAnswer) lines.push(`The Google batch sent again${on(batch.noAnswer.when)} ${batch.noAnswer.cancelled ? "was cancelled before any answer" : "brought no answer"}.`);
	}
	if (done.unsure) lines.push(`Unsure sheets read at once${on(done.unsure.when)}: ${plural(done.unsure.sheets, "sheet")}, about ${rupees(done.unsure.costInr)}.`);
	if (done.reading) lines.push(`Boxes set to AI read with AI${on(done.reading.when)}: ${plural(done.reading.sheets, "sheet")}, about ${rupees(done.reading.costInr)}.`);
	return lines;
}

/** The sheets a finished batch could not read: the line, and its button's words ("Read this sheet with AI (about ₹1)"). */
export function failedWords(failed: NonNullable<AiBatch["failedRead"]>): { line: string; button: string } {
	const one = failed.sheets === 1;
	return {
		line: `${plural(failed.sheets, "sheet")} could not be read with AI and ${one ? "keeps its" : "keep their"} offline ${one ? "reading" : "readings"}.`,
		button: `Read ${one ? "this sheet" : `these ${formatNumber(failed.sheets)} sheets`} with AI (about ${rupees(failed.costInr)})`,
	};
}

/** Error sheets (a scan problem, or another form than the template) are never a reason to read with AI. */
export function errorsLine(errors: number): string {
	if (!errors) return "";
	const it = errors === 1 ? "it" : "them";
	return `The ${errors === 1 ? "error sheet" : `${formatNumber(errors)} error sheets`} could not be read properly (corner markers not found, alignment unsure, another form, image not opened): AI cannot read ${it} either. Correct ${it} here, scan ${it} again, or process ${it} with the right template.`;
}

/** When every batch that read was cancelled part-way (and no reading read every sheet): at least how many sheets have AI's
 * answers (src/generic/ai_resend.py partly_answered). Null: the sheets a send would ask about already have them. */
export function partlyAnswered(done: AiDone): number | null {
	if (!done.batch || done.reading) return null;
	const batches = [done.batch, ...(done.batch.earlier ?? [])];
	if (!batches.every((item) => item.cancelled)) return null;
	return Math.max(...batches.map((item) => item.sheets || item.windows || 0));
}

/** The unsure line once AI has read the run: its own doubts, for a person; no button. After a batch cancelled part-way
 * (`partly`: the sheets AI read), only those sheets' doubts are AI's. */
export function stillUnsureLine(boxes: number, sheets: number, partly: number | null = null): string {
	const these = `${formatNumber(boxes)} handwriting ${boxes === 1 ? "box" : "boxes"} on ${plural(sheets, "sheet")} ${boxes === 1 ? "is" : "are"}`;
	if (partly !== null) return `${these} unsure. The Google batch was cancelled after AI read ${plural(partly, "sheet")}: on those, AI's own doubts; on the others, the offline reading's. Listed in Handwriting To Check.`;
	return `${these} still unsure after AI read ${sheets === 1 ? "it" : "them"}: AI's own doubts, listed in Handwriting To Check for a person.`;
}

/** The question before a send that would ask AI again (Cancel is the default: `danger`). */
export function resendQuestion(plan: AiResendPlan): { title: string; lines: string[]; confirmLabel: string; danger: true } {
	const done = plan.already ? doneLines(plan.already) : [];
	const cost = `about ${rupees(plan.costInr)}`;
	// After a batch cancelled part-way, only some of the sheets have AI's answers: say how many (at least).
	const partly = plan.already ? partlyAnswered(plan.already) : null;
	const asked = plan.sheets || plan.windows;
	// A corrections-only template (ADR-070) sends windows, no sheet of boxes.
	const sheets = plan.sheets || !plan.windows ? plural(plan.sheets, "sheet") : `about ${plural(plan.windows, "correction window")}`;
	const windows = plan.sheets && plan.windows ? ` and about ${plural(plan.windows, "correction window")}` : "";
	const titles: Record<AiResendWhat, string> = {
		batch: "Send this batch to Google again?",
		unsure: "Read the unsure sheets with AI again?",
		template: "Read the boxes set to AI with AI again?",
	};
	const sends: Record<AiResendWhat, string> = {
		batch: `This sends ${sheets}${windows} to Google again, in a new Google batch: ${cost}.`,
		unsure: `This sends ${sheets} to AI again, at once and at the full price: ${cost}.${partly !== null ? "" : " Their values are still unsure after AI read them."}`,
		template: `This sends up to ${sheets} to AI again, at once and at the full price: ${cost}.`,
	};
	const labels: Record<AiResendWhat, string> = {
		batch: `Send ${sheets} again (${cost})`,
		unsure: `Read ${sheets} again (${cost})`,
		template: `Read ${sheets} again (${cost})`,
	};
	return {
		title: titles[plan.what],
		lines: [
			...(done.length ? ["AI has already read this batch:", ...done] : []),
			partly !== null && asked
				? plan.what === "unsure"
					? `The batch was cancelled after AI read ${plural(partly, "sheet")}: those of these sheets it read already have AI's answers, and you would pay again for those.`
					: `${formatNumber(Math.min(partly, asked))} of these sheets already have AI's answers: you would pay again for those.`
				: "These sheets already have AI's answers: you would pay again for answers the batch already has.",
			sends[plan.what],
		],
		confirmLabel: labels[plan.what],
		danger: true,
	};
}
