/**
 * Words for a run's Google batch (AI at half price; owner, 9 November 2026), shared by the Results list
 * and the review screen's strip (components/AiBatch.tsx). Times are seconds since 1970 (the agent's clock,
 * on the same computer).
 */
import type { AiBatch } from "../api/platform";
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

/** One line for a batch, for the Results list ("At Google · checked 2 min ago"), with a longer `detail`. */
export function aiBatchLine(batch: AiBatch, now: number): BatchLine {
	const sheets = plural(batch.sheets, "sheet");
	switch (batch.state) {
		case "packing":
			return {
				tone: "neutral",
				text: batch.packed?.total ? `Packing ${formatNumber(batch.packed.done)}/${formatNumber(batch.packed.total)}` : "Packing for Google",
				detail: "The sheets are being packed for Google's batch.",
			};
		case "sending":
			return batch.full
				? { tone: "review", text: "Google's queue is full", detail: "Google's queue for this AI key is full: CRATOR sends the sheets when there is room (it tries every 2 minutes)." }
				: { tone: "neutral", text: "Sending to Google", detail: `Sending ${sheets} to Google.` };
		case "waiting":
			return {
				tone: "neutral",
				text: `At Google · checked ${ago(batch.lastChecked, now)}`,
				detail: `Google is reading ${sheets} at half price${batch.sent ? ` (sent ${formatDate(batch.sent)})` : ""}. CRATOR asks every 2 minutes.`,
			};
		case "error":
			return { tone: "error", text: "AI batch stopped", detail: batch.message };
		case "reading":
		case "finishing":
			return { tone: "neutral", text: "Reading AI's answers", detail: batch.message };
		case "done":
			return { tone: "ok", text: "AI's answers in", detail: doneText(batch) };
		case "cancelled":
			return { tone: "neutral", text: "AI batch cancelled", detail: batch.message };
		case "nothing":
			return { tone: "neutral", text: "Nothing sent to AI", detail: batch.message };
	}
}

/** What a finished batch did, in a few sentences. */
export function doneText(batch: AiBatch): string {
	const result = batch.result;
	if (!result) return "AI's answers are in.";
	const parts = [`AI read ${plural(result.sheets, "sheet")} (${plural(result.values, "value")} from AI).`];
	if (result.now) parts.push(`${plural(result.now, "sheet")} Google did not answer ${result.now === 1 ? "was" : "were"} read at once, at the full price.`);
	if (result.failed) parts.push(`${plural(result.failed, "sheet")} could not be read with AI and ${result.failed === 1 ? "keeps its" : "keep their"} offline readings.`);
	if (result.skipped) parts.push(`${plural(result.skipped, "sheet")} corrected, verified or rescanned meanwhile ${result.skipped === 1 ? "was" : "were"} left as ${result.skipped === 1 ? "it was" : "they were"}.`);
	if (result.notSent) parts.push(`${plural(result.notSent, "sheet")} could not be packed and ${result.notSent === 1 ? "keeps its" : "keep their"} offline readings.`);
	if (result.costUsd) parts.push(`Cost about ${costText(result.costUsd)}.`);
	return parts.join(" ");
}
