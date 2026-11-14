/**
 * The Results list at any size (ADR-056 stage 2): the agent keeps each batch's list in an index on this computer and
 * the screen asks only for the rows in view, the sheet numbers of a selection, and where a sheet is in the list.
 * Every answer that shows sheets carries the counts and the version of the list it came from, so the rows, the counts
 * and "n of m" on screen always come from one version.
 */
import { getJson, sendJson } from "./http";
import type { RunCounts, SheetFilter, SheetRow } from "./platform";

/** The list being prepared (first open, the Intelligence switch, a new template, a big handwriting reading). */
export type ListProgress = { kind: string; why: string; done: number; total: number; seconds: number };

export class ListPreparing extends Error {
	progress: ListProgress;
	constructor(progress: ListProgress) {
		super("The list is being prepared.");
		this.progress = progress;
	}
}

type Prepared<T> = T | { preparing: ListProgress };

/** An answer of a list endpoint, or ListPreparing while the batch's list is being prepared (HTTP 202). */
export function ready<T extends object>(answer: Prepared<T>): T {
	const preparing = (answer as { preparing?: ListProgress | null }).preparing;
	if (preparing && !("sheets" in answer || "items" in answer || "position" in answer || "i" in answer)) throw new ListPreparing(preparing);
	return answer as T;
}

export type ListVersion = { version: number };
export type SheetsPage = RunCounts & ListVersion & { total: number; offset: number; columns: string[]; sheets: SheetRow[] };

export const listPage = async (dir: string, filter: SheetFilter, offset: number, limit: number) =>
	ready(await getJson<Prepared<SheetsPage>>("/api/runs/sheets", { dir, ...filter, offset, limit }));

/** The sheet numbers of the list in its order (all, or `limit` from `offset`). */
export const listIds = async (dir: string, filter: SheetFilter, offset = 0, limit = -1) =>
	ready(await getJson<Prepared<ListVersion & { total: number; offset: number; items: number[] }>>("/api/runs/sheets/ids", { dir, ...filter, offset, limit }));

/** Which of these sheets are still in the list. */
export const listMatch = async (dir: string, items: number[], filter: SheetFilter) =>
	ready(await sendJson<Prepared<ListVersion & { items: number[] }>>("/api/runs/sheets/match", { dir, items, ...filter }));

/** Where a sheet is in the list (-1: not in it). */
export const listPosition = async (dir: string, i: number, filter: SheetFilter) =>
	ready(await getJson<Prepared<ListVersion & { position: number; total: number }>>("/api/runs/sheets/position", { dir, i, ...filter }));

/** File names of chosen sheets. */
export const listNames = (dir: string, items: number[]) => sendJson<{ items: number[]; files: string[] }>("/api/runs/sheets/names", { dir, items });

/** How far the list got (null: ready). */
export const listProgress = (dir: string) => getJson<{ preparing: ListProgress | null }>("/api/runs/index", { dir });

/** The screen that waited for the list was left. */
export const cancelList = (dir: string) => sendJson<{ ok: boolean }>("/api/runs/index/cancel", { dir });

/** "Preparing the list: 34,000 of 1,09,080 sheets" (each sheet is gone through twice: its own layers, then the checks across sheets). */
export function preparingText(progress: ListProgress, formatNumber: (value: number) => string): string {
	const sheets = Math.round(progress.total / 2);
	const done = Math.min(sheets, Math.round(progress.done / 2));
	if (!progress.total) return "Preparing the list…";
	const what = progress.kind === "handwriting" ? "Updating the list with the handwriting read" : "Preparing the list";
	return `${what}: ${formatNumber(done)} of ${formatNumber(sheets)} sheets`;
}
