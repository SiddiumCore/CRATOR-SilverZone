/**
 * Words for a run's Google batch (AI at half price; owner, 9 November 2026), shared by the Results list
 * and the review screen's strip (components/AiBatch.tsx). Times are seconds since 1970 (the agent's clock,
 * on the same computer).
 */
import type { AiBatch, AiBatchStages } from "../api/platform";
import { formatDate, formatNumber } from "./store";

/** "just now", "2 min ago", "1 h 5 min ago". */
export function ago(seconds: number | null | undefined, now: number): string {
	if (!seconds) return "not yet";
	const gap = Math.max(0, Math.round(now - seconds));
	if (gap < 45) return "just now";
	const minutes = Math.round(gap / 60);
	if (minutes < 60) return `${minutes} min ago`;
	const hours = Math.floor(minutes / 60);
	return `${hours} h${minutes % 60 ? ` ${minutes % 60} min` : ""} ago`;
}

/** "in 1 min", "in a few seconds". */
export function inTime(seconds: number | null | undefined, now: number): string {
	if (!seconds) return "soon";
	const gap = Math.round(seconds - now);
	if (gap <= 20) return "in a few seconds";
	return `in ${Math.max(1, Math.round(gap / 60))} min`;
}

function plural(count: number, word: string): string {
	return `${formatNumber(count)} ${word}${count === 1 ? "" : "s"}`;
}

/** Rupees for a dollar, for the cost shown (the rate of Google's price check, 9 November 2026). */
export const INR_PER_USD = 94;

/** "₹21 ($0.22)", "₹0.45 ($0.0048)": rupees first (the owner's currency), with enough digits for a small batch. */
export function costText(usd: number): string {
	const rupees = usd * INR_PER_USD;
	const inr = rupees >= 100 ? formatNumber(Math.round(rupees)) : rupees.toFixed(2);
	const dollars = usd >= 1 ? usd.toFixed(2) : usd >= 0.1 ? usd.toFixed(3) : usd.toFixed(4);
	return `₹${inr} ($${dollars})`;
}

export type BatchLine = { tone: "ok" | "review" | "error" | "neutral"; text: string; detail: string };

/** A batch's stages (an earlier agent sends none: worked out from what it does send). A batch of correction windows only
 * (ADR-070: a corrections-only template, no sheet of boxes) is counted in its windows' requests, then their corrected
 * values' (the second round, asked of the same pictures): never in its 0 sheets. */
export function stagesOf(batch: AiBatch): AiBatchStages {
	if (batch.stages && batch.windowsOnly) {
		const none = { total: 0, sent: 0, read: 0, in: 0 };
		const checks = batch.stages.checks ?? none;
		const values = batch.stages.values ?? none;
		return { ...batch.stages, total: checks.total + values.total, sent: checks.sent + values.sent, read: checks.read + values.read, in: checks.in + values.in };
	}
	if (batch.stages) return batch.stages;
	const done = batch.state === "done" ? batch.sheets : 0;
	return { total: batch.sheets, sent: done, read: done, in: done, partsSent: 0, partsAtGoogle: 0, partsIn: batch.partsDone, partsToSend: 0 };
}

/** How far the whole batch is, for one bar: sending counts a fifth, Google's reading most, laying the
 * answers over the readings the rest; packing has a bar of its own. */
export function batchProgress(batch: AiBatch): { value: number; max: number; label: string } | null {
	if (batch.state === "packing") return batch.packed?.total ? { value: batch.packed.done, max: batch.packed.total, label: "Packing the sheets" } : null;
	if (batch.state === "nothing" || batch.state === "cancelled") return null;
	const stages = stagesOf(batch);
	if (!stages.total) return null;
	if (batch.state === "done") return { value: 1, max: 1, label: "AI batch done" };
	const value = 0.2 * stages.sent + 0.7 * stages.read + 0.1 * stages.in;
	return { value: Math.min(value, stages.total), max: stages.total, label: "AI batch progress" };
}

/** The batch's steps, in order, with how far each is: "done", "now" or "todo". */
export function batchSteps(batch: AiBatch): Array<{ name: string; count: string; state: "done" | "now" | "todo" }> {
	const stages = stagesOf(batch);
	const total = stages.total;
	const parts = batch.parts;
	const finished = batch.state === "done";
	const packed = batch.state !== "packing";
	const sent = finished || (total > 0 && stages.sent >= total);
	const read = finished || (total > 0 && stages.read >= total);
	const inAll = finished || (total > 0 && stages.in >= total);
	const step = (done: boolean, started: boolean): "done" | "now" | "todo" => (done ? "done" : started ? "now" : "todo");
	return [
		{ name: "Packed", count: packed ? formatNumber(total) : batch.packed?.total ? `${formatNumber(batch.packed.done)}/${formatNumber(batch.packed.total)}` : "", state: step(packed, true) },
		{ name: "Sent", count: parts ? `${formatNumber(stages.partsSent)}/${formatNumber(parts)} part${parts === 1 ? "" : "s"}` : "", state: step(sent, packed) },
		{ name: "Read by Google", count: total ? `${formatNumber(stages.read)}/${formatNumber(total)}` : "", state: step(read, stages.partsSent > 0) },
		{ name: "In", count: total ? `${formatNumber(stages.in)}/${formatNumber(total)}` : "", state: step(inAll, stages.read > 0) },
		{ name: "Result files", count: "", state: step(finished && batch.filesWritten, batch.state === "finishing") },
	];
}

/** One line for a batch, for the Results list ("At Google · checked 2 min ago"), with a longer `detail`. */
export function aiBatchLine(batch: AiBatch, now: number): BatchLine {
	// ADR-070: a batch of correction windows only names its windows, never its 0 sheets.
	const windows = Boolean(batch.windowsOnly);
	const sheets = windows ? plural(batch.checks ?? 0, "correction window") : plural(batch.sheets, "sheet");
	const what = windows ? "correction windows" : "sheets";
	switch (batch.state) {
		case "packing":
			return {
				tone: "neutral",
				text: batch.packed?.total ? `Packing ${formatNumber(batch.packed.done)}/${formatNumber(batch.packed.total)}` : "Packing for Google",
				detail: `The ${what} are being packed for Google's batch.`,
			};
		case "sending": {
			if (batch.full)
				return { tone: "review", text: "Google's queue is full", detail: `Google's queue for this AI key is full: CRATOR sends the ${what} when there is room (it tries every 2 minutes).` };
			const stages = stagesOf(batch);
			return {
				tone: "neutral",
				text: batch.parts > 1 ? `Sending · ${formatNumber(stages.partsSent)}/${formatNumber(batch.parts)} parts at Google` : "Sending to Google",
				detail: `${batch.message || `Sending ${sheets} to Google`}.${stages.read ? ` Google has read ${formatNumber(stages.read)} of ${formatNumber(stages.total)} so far.` : ""}`,
			};
		}
		case "waiting": {
			const stages = stagesOf(batch);
			const sent = batch.sent ? ` (sent ${formatDate(batch.sent)})` : "";
			// ADR-070: the windows of a corrections-only batch, in the run panel's words ("Google is checking the correction windows").
			const lead = windows
				? `Google is checking ${sheets} at half price${sent}; ${formatNumber(stages.checks?.in ?? 0)} are in.`
				: `Google is reading ${sheets} at half price${sent}; ${formatNumber(stages.in)} are in.${
					stages.checks?.total ? ` Correction windows: ${formatNumber(stages.checks.read)}/${formatNumber(stages.checks.total)} read, ${formatNumber(stages.checks.in)} in.` : ""
				}`;
			return {
				tone: "neutral",
				text: `At Google · ${formatNumber(stages.read)}/${formatNumber(stages.total)} read`,
				detail: `${lead}${
					stages.values?.total ? ` Corrected values (a second round for the sheets AI marked): ${formatNumber(stages.values.read)}/${formatNumber(stages.values.total)} read, ${formatNumber(stages.values.in)} in.` : ""
				} Checked ${ago(batch.lastChecked, now)}.`,
			};
		}
		case "error":
			return { tone: "error", text: "AI batch stopped", detail: batch.message };
		case "reading":
		case "finishing": {
			const stages = stagesOf(batch);
			return { tone: "neutral", text: `Laying answers in · ${formatNumber(stages.in)}/${formatNumber(stages.total)}`, detail: batch.message };
		}
		case "done":
			return { tone: "ok", text: "AI's answers in", detail: doneText(batch) };
		case "cancelled":
			return { tone: "neutral", text: "AI batch cancelled", detail: batch.message };
		case "nothing":
			return { tone: "neutral", text: "Nothing sent to AI", detail: batch.message };
	}
}

/** The correction windows of a finished batch (ADR-066), counted apart from the sheets: none when it sent none. */
export function checksText(batch: AiBatch): string[] {
	const result = batch.result;
	if (!result || (result.checks === undefined && !batch.checks)) return [];
	const checked = result.checks ?? 0;
	const lines = [`AI checked the correction window of ${plural(checked, "sheet")} the check found a mark on: ${formatNumber(result.checksMarked ?? 0)} with a correction.`];
	if (result.checksNow && batch.mode !== "now")
		lines.push(`${plural(result.checksNow, "window")} Google did not answer ${result.checksNow === 1 ? "was" : "were"} read at once, at the full price.`);
	const kept = (result.checksFailed ?? 0) + (batch.checksNotSent ?? 0) + (result.checksSkipped ?? 0);
	if (kept) lines.push(`${plural(kept, "sheet")} without AI's answer ${kept === 1 ? "keeps" : "keep"} the check's own Correction.`);
	// The corrected values (ADR-068): asked in a second round for the sheets AI marked.
	if (result.valueSheets !== undefined || result.valuesFailed) {
		const read = result.valueSheets ?? 0;
		lines.push(
			`AI read the corrected values of ${plural(read, "sheet")} it marked${
				result.valuesNone ? `: on ${formatNumber(result.valuesNone)} none of the five details was corrected (the correction is elsewhere)` : ""
			}${result.valuesUnclear ? `${result.valuesNone ? ";" : ":"} ${formatNumber(result.valuesUnclear)} with a value it could not read for sure (listed in Handwriting To Check)` : ""}.`,
		);
		if (result.valuesFailed) lines.push(`${plural(result.valuesFailed, "sheet")} without AI's values ${result.valuesFailed === 1 ? "keeps its" : "keep their"} value columns blank.`);
	}
	return lines;
}

/** What a finished batch did, in a few sentences. */
export function doneText(batch: AiBatch): string {
	const result = batch.result;
	if (!result) return "AI's answers are in.";
	// A run read with AI while reading (ADR-068): only its correction windows were checked, at once. A batch of correction
	// windows only (ADR-070) read no sheet either: its windows, never "AI read 0 sheets".
	if (batch.mode === "now" || batch.windowsOnly) {
		const lines = checksText(batch);
		if (result.costUsd) lines.push(`Cost about ${costText(result.costUsd)}${batch.mode === "now" ? " (read at once, at the full price)" : ""}.`);
		return lines.join(" ") || "No correction window to check with AI.";
	}
	// ADR-071: only the sheets the run's finished batch could not read, read at once.
	if (batch.mode === "failed") {
		const parts = result.sheets ? [`AI read ${plural(result.sheets, "sheet")} it could not read before (${plural(result.values, "value")} from AI), at once.`] : [];
		if (result.failed) parts.push(`${plural(result.failed, "sheet")} still could not be read with AI and ${result.failed === 1 ? "keeps its" : "keep their"} offline readings.`);
		parts.push(...checksText(batch));
		if (result.costUsd) parts.push(`Cost about ${costText(result.costUsd)} (read at once, at the full price).`);
		return parts.join(" ");
	}
	const parts = [`AI read ${plural(result.sheets, "sheet")} (${plural(result.values, "value")} from AI).`];
	if (result.now) parts.push(`${plural(result.now, "sheet")} Google did not answer ${result.now === 1 ? "was" : "were"} read at once, at the full price.`);
	if (result.failed) parts.push(`${plural(result.failed, "sheet")} could not be read with AI and ${result.failed === 1 ? "keeps its" : "keep their"} offline readings.`);
	if (result.skipped) parts.push(`${plural(result.skipped, "sheet")} corrected, verified or rescanned meanwhile ${result.skipped === 1 ? "was" : "were"} left as ${result.skipped === 1 ? "it was" : "they were"}.`);
	if (result.notSent) parts.push(`${plural(result.notSent, "sheet")} could not be packed and ${result.notSent === 1 ? "keeps its" : "keep their"} offline readings.`);
	parts.push(...checksText(batch));
	if (result.costUsd) parts.push(`Cost about ${costText(result.costUsd)}.`);
	return parts.join(" ");
}
