/**
 * The Results list at any size (ADR-056 stage 2): the agent keeps each batch's list in an index on this computer and
 * the screen asks only for the rows in view, the sheet numbers of a selection, and where a sheet is in the list.
 * Every answer that shows sheets carries the counts and the version of the list it came from, so the rows, the counts
 * and "n of m" on screen always come from one version.
 *
 * While the list is prepared the agent answers with an error of its own (409, code "list_preparing", with how far it
 * got): never a success, so nothing can be taken for done (review 4 of ADR-056 stage 2). An agent of 14 November 2026
 * answered 202 with the progress instead: `ready` still turns that into ListPreparing.
 */
import { ApiError, getJson, sendJson } from "./http";
import type { RunCounts, SheetFilter, SheetRow } from "./platform";

/** The list being prepared (first open, the Intelligence switch, a new template, a big handwriting reading). */
export type ListProgress = { kind: string; why: string; done: number; total: number; seconds: number };

export class ListPreparing extends Error {
	progress: ListProgress;
	constructor(progress: ListProgress, message = "The list of this batch is being prepared. Try again in a moment.") {
		super(message);
		this.progress = progress;
	}
}

/** The list changed since the screen read it: what was asked by its places (a Shift-click range, Ctrl+A) is not
 * answered for another list; the screen reads the list again and the user selects again. */
export class ListChanged extends Error {}

type Prepared<T> = T | { preparing: ListProgress };

/** An answer of a list endpoint, or ListPreparing while the batch's list is being prepared (an older agent's 202). */
export function ready<T extends object>(answer: Prepared<T>): T {
	const preparing = (answer as { preparing?: ListProgress | null }).preparing;
	if (preparing && !("sheets" in answer || "items" in answer || "position" in answer || "i" in answer || "ok" in answer)) throw new ListPreparing(preparing);
	return answer as T;
}

/** The agent's "the list is being prepared" and "the list changed" errors as ListPreparing / ListChanged (anything
 * else as it is). */
export function listError(error: unknown): unknown {
	if (error instanceof ApiError && error.code === "list_preparing") {
		const progress = (error.details.preparing as ListProgress | undefined) ?? { kind: "build", why: "", done: 0, total: 0, seconds: 0 };
		return new ListPreparing(progress, error.message);
	}
	if (error instanceof ApiError && error.code === "list_changed") return new ListChanged(error.message);
	return error;
}

/** An answer that may be different a moment later: the list changed or being updated (409: a reading, a finish step
 * or a move ending), the agent busy (5xx), no answer at all. What the user asked is asked again, never dropped. */
export function isMomentary(error: unknown): boolean {
	if (error instanceof ListPreparing || error instanceof ListChanged) return true;
	if (error instanceof ApiError) return error.status === 409 || error.status === 429 || error.status >= 500;
	return error instanceof TypeError; // fetch: no answer (the connection dropped)
}

async function listed<T extends object>(call: Promise<Prepared<T>>): Promise<T> {
	try {
		return ready(await call);
	} catch (error) {
		throw listError(error);
	}
}

export type ListVersion = { version: number };
export type SheetsPage = RunCounts & ListVersion & { total: number; offset: number; columns: string[]; sheets: SheetRow[] };

export const listPage = (dir: string, filter: SheetFilter, offset: number, limit: number) =>
	listed(getJson<Prepared<SheetsPage>>("/api/runs/sheets", { dir, ...filter, offset, limit }));

/** The sheet numbers of the list in its order (all, or `limit` from `offset`). `version`: the list the screen shows;
 * when the agent's list is another one now, ListChanged (nothing is resolved against a list the user did not see). */
export const listIds = (dir: string, filter: SheetFilter, offset = 0, limit = -1, version?: number | null) =>
	listed(getJson<Prepared<ListVersion & { total: number; offset: number; items: number[] }>>("/api/runs/sheets/ids", { dir, ...filter, offset, limit, version }));

/** Which of these sheets are still in the list. */
export const listMatch = (dir: string, items: number[], filter: SheetFilter) =>
	listed(sendJson<Prepared<ListVersion & { items: number[] }>>("/api/runs/sheets/match", { dir, items, ...filter }));

/** Where a sheet is in the list (-1: not in it). */
export const listPosition = (dir: string, i: number, filter: SheetFilter) =>
	listed(getJson<Prepared<ListVersion & { position: number; total: number }>>("/api/runs/sheets/position", { dir, i, ...filter }));

/** File names of chosen sheets. */
export const listNames = (dir: string, items: number[]) => listed(sendJson<{ items: number[]; files: string[] }>("/api/runs/sheets/names", { dir, items }));

/** How far the list got (null: ready). */
export const listProgress = (dir: string) => getJson<{ preparing: ListProgress | null }>("/api/runs/index", { dir });

/** The screen that waited for the list was left. */
export const cancelList = (dir: string) => sendJson<{ ok: boolean }>("/api/runs/index/cancel", { dir });

/** "Preparing the list: 34,000 of 1,09,080 sheets" (each sheet is gone through twice: its own layers, then the checks across sheets). */
export function preparingText(progress: ListProgress, formatNumber: (value: number) => string): string {
	const sheets = Math.round(progress.total / 2);
	const done = Math.min(sheets, Math.round(progress.done / 2));
	const what = progress.kind === "handwriting" ? "Updating the list with the handwriting read" : progress.kind === "edits" ? "Updating the list with the changes" : "Preparing the list";
	if (!progress.total) return `${what}…`;
	return `${what}: ${formatNumber(done)} of ${formatNumber(sheets)} sheets`;
}
