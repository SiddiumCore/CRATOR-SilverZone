import { getJson, sendJson } from "./http";
import type { BatchPlan, FolderResults } from "./platform";

/**
 * The scans read go to Processed_files, the sheets CRATOR could not read to Error_files, after a run that ended done
 * (SilverZone; owner, 14 November 2026; agents with the "fileMoves" feature). The result files keep showing where each
 * sheet was scanned (File Path, Folder).
 */
export type ScanMoves = {
	/** "unread": the move's record could not be read just now (another program has it open) and nobody is moving;
	 * the screen says so and looks again (never "stopped" on it). */
	state: "waiting" | "moving" | "done" | "stopped" | "failed" | "off" | "unread";
	message?: string | null;
	/** Sheets of the batch (those that stay where they are included). */
	total?: number | null;
	moved?: { processed: number; errors: number } | null;
	/** Sheets still in the scanned sheets folder, with why (keptReasons: reason -> count; keptSamples: a few). */
	left?: number | null;
	keptReasons?: Record<string, number> | null;
	keptSamples?: Array<{ file: string; why: string }> | null;
	/** The other files of the folders cut whole (moved with them to Processed_files). */
	otherFiles?: { moved: number; kept: number } | null;
	/** Scans and other files saved under "name (2)": the name was taken in Processed_files or Error_files. */
	renamed?: number | null;
	/** Of the scans left: those Try again may still move (open in another program, no permission ...). */
	retryable?: number | null;
	/** A list of the other files moved and the scans renamed can be opened (openMovedScans "list"). */
	listFile?: boolean;
	roots?: { processed: string; errors: string } | null;
	scans?: string | null;
	/** When the move was asked for and when it ended (ISO times). */
	started?: string | null;
	finished?: string | null;
	/** A move job runs now (here or in another CRATOR). */
	running: boolean;
};

/** ``movedWith``: the scans of this batch were moved with another batch that read the same scans (no Move now).
 * ``noMove``: why Move now is not offered for this batch (its record, made by an older CRATOR, cannot prove which file
 * is each sheet's scan). */
export const getScanMoves = (dir: string) =>
	getJson<{ moves: ScanMoves | null; off: string | null; canMove?: boolean; movedWith?: string | null; noMove?: string | null }>("/api/runs/moves", { dir });

/** Try again (scans left behind) or Move now (a batch never moved: to these folders, or the default ones). */
export const moveScansAgain = (dir: string, folders: { processedDir?: string | null; errorDir?: string | null } = {}) =>
	sendJson<{ moves: ScanMoves | null }>("/api/runs/moves/retry", { dir, ...folders });

/** Open Processed_files or Error_files of a batch's move, or the list of the files moved besides the scans. */
export const openMovedScans = (dir: string, which: "processed" | "errors" | "list") =>
	sendJson<{ ok: boolean; path: string }>("/api/runs/moves/open", { dir, which });

/**
 * /api/batches/plan with what the moves add: where the scans go, and why not. The result files' name (E2_1928) is the
 * batch's name and the count of /api/batches/count (SheetCountText `named`).
 */
export type ScanPlan = BatchPlan & {
	existing?: FolderResults;
	/** An earlier batch's scans are still being moved out of this folder: Start waits. */
	scansBusy?: string | null;
	/** Scans of an earlier batch could not be moved and are still here (a run now reads them again). */
	scansLeft?: string | null;
	/** The folder is inside Processed_files or Error_files: its scans are read and stay. */
	movesOff?: string | null;
	/** Why the chosen folders cannot hold the moved scans (asked with move=1). */
	moveProblem?: string | null;
	processedDir?: string;
	errorDir?: string;
	/** With a folder chosen in Save JPG copies in (ADR-067): why it cannot hold the copies (Start waits), or null. */
	copiesProblem?: string | null;
};

/** ``copies``: the folder chosen in Save JPG copies in (ADR-067), checked by the agent's one rule. */
export const planScans = (input: string, output: string | null | undefined, move: { on: boolean; processed?: string | null; errors?: string | null }, copies?: string | null) => {
	const query: Record<string, string> = { input };
	if (output) query.output = output;
	if (move.on) query.move = "1";
	if (move.processed) query.processed = move.processed;
	if (move.errors) query.errors = move.errors;
	if (copies) query.copies = copies;
	return getJson<ScanPlan>("/api/batches/plan", query);
};
