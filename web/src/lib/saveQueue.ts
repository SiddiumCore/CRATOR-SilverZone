import type { SheetRow } from "../api/platform";

/** Changes for one sheet: corrected values and/or the verified flag. */
export type SheetPatch = { values: Record<string, string>; verified?: boolean };

/** Combine two patches for the same sheet; the later one wins per column. */
export function mergePatch(base: SheetPatch | undefined, next: SheetPatch): SheetPatch {
	const verified = next.verified !== undefined ? next.verified : base?.verified;
	return { values: { ...(base?.values ?? {}), ...next.values }, ...(verified !== undefined ? { verified } : {}) };
}

/** Notes that are not problems (the agent's assemble.INFORMATION): printed details a student wrote on, a letter
 * settled by another value (ADR-062). They never make a sheet need review, and a reviewer's value or verifying keeps them. */
export const INFORMATION: ReadonlySet<string> = new Set(["pr_marked", "hw_hint"]);
/** The notes a column of their own says (Correction), left out of Review Notes (the agent's assemble.OWN_COLUMN). */
export const OWN_COLUMN: ReadonlySet<string> = new Set(["pr_marked"]);

/**
 * A row as it will look once the patch is saved (the optimistic view):
 * corrected values are shown and marked edited, their issues are dropped, and
 * a verified sheet has no issues left but its notes, exactly as the agent
 * records them. Status is only recomputed where the agent's rule is certain;
 * its answer replaces this moments later.
 */
export function withPatch<T extends SheetRow>(row: T, patch: SheetPatch): T {
	let next: T = row;
	// Saving the value a sheet already shows changes nothing (the agent ignores it too).
	const columns = Object.keys(patch.values).filter((column) => column in row.values && row.values[column] !== patch.values[column]);
	if (columns.length) {
		const touched = new Set(columns);
		const issues = row.issues.filter((item) => !touched.has(item.col) || INFORMATION.has(item.code));
		next = {
			...next,
			values: { ...row.values, ...Object.fromEntries(columns.map((column) => [column, patch.values[column]])) },
			edited: Array.from(new Set([...row.edited, ...columns])).sort(),
			issues,
			status: row.status === "error" ? row.status : issues.some((item) => !INFORMATION.has(item.code)) ? "review" : "ok",
		};
	}
	if (patch.verified !== undefined && patch.verified !== next.verified) {
		next = patch.verified ? { ...next, verified: true, issues: next.issues.filter((item) => INFORMATION.has(item.code)), status: "ok" } : { ...next, verified: false };
	}
	return next;
}

type Handlers<R> = {
	send: (i: number, patch: SheetPatch) => Promise<R>;
	onSaved: (i: number, result: R) => void;
	onFailed: (i: number, patch: SheetPatch, error: unknown) => void;
	onBusyChange: (busy: boolean) => void;
};

/**
 * Saves sheet edits one request at a time, in the order they were made.
 *
 * Edits made while a request is in flight wait in the queue and are merged per
 * sheet, so a burst of changes becomes one request with the latest values (no
 * duplicate audit lines) and an older save can never land after a newer one.
 * `pending(i)` is what the agent has not confirmed yet; screens lay it over any
 * fresh answer so a reload never shows an older value.
 */
export class SheetSaveQueue<R> {
	private queued = new Map<number, SheetPatch>();
	private inFlight: { i: number; patch: SheetPatch } | null = null;
	private idleWaiters: Array<() => void> = [];

	constructor(private handlers: Handlers<R>) {}

	get busy(): boolean {
		return this.inFlight !== null || this.queued.size > 0;
	}

	enqueue(i: number, patch: SheetPatch): void {
		if (!Object.keys(patch.values).length && patch.verified === undefined) return;
		const wasBusy = this.busy;
		this.queued.set(i, mergePatch(this.queued.get(i), patch));
		if (!wasBusy) this.handlers.onBusyChange(true);
		this.pump();
	}

	/** Everything not yet confirmed for one sheet (in flight, then queued; newer wins). */
	pending(i: number): SheetPatch | undefined {
		let patch: SheetPatch | undefined;
		if (this.inFlight?.i === i) patch = mergePatch(undefined, this.inFlight.patch);
		const queued = this.queued.get(i);
		if (queued) patch = mergePatch(patch, queued);
		return patch;
	}

	/** Resolves once every queued save has been answered. */
	idle(): Promise<void> {
		if (!this.busy) return Promise.resolve();
		return new Promise((resolve) => this.idleWaiters.push(resolve));
	}

	private pump(): void {
		if (this.inFlight || !this.queued.size) return;
		const [i, patch] = this.queued.entries().next().value as [number, SheetPatch];
		this.queued.delete(i);
		this.inFlight = { i, patch };
		this.handlers.send(i, patch).then(
			(result) => {
				this.inFlight = null;
				this.handlers.onSaved(i, result);
				this.next();
			},
			(error) => {
				this.inFlight = null;
				this.handlers.onFailed(i, patch, error);
				this.next();
			},
		);
	}

	private next(): void {
		if (this.queued.size) {
			this.pump();
			return;
		}
		this.handlers.onBusyChange(false);
		const waiters = this.idleWaiters;
		this.idleWaiters = [];
		waiters.forEach((resolve) => resolve());
	}
}
