import { getJson, sendJson } from "./http";
import type { BatchPlan, FolderResults } from "./platform";

/**
 * The scans read go to Processed_files, the sheets CRATOR could not read to Error_files, after a run that ended done
 * (SilverZone; owner, 14 November 2026; agents with the "fileMoves" feature). The result files keep showing where each
 * sheet was scanned (File Path, Folder).
 */
export type ScanMoves = {
	state: "waiting" | "moving" | "done" | "stopped" | "failed" | "off";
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
	/** Scans saved under "name (2)": the name was taken in Processed_files or Error_files. */
	renamed?: number | null;
	roots?: { processed: string; errors: string } | null;
	scans?: string | null;
	/** When the move was asked for and when it ended (ISO times). */
	started?: string | null;
	finished?: string | null;
	/** A move job runs now (here or in another CRATOR). */
	running: boolean;
};

export const getScanMoves = (dir: string) => getJson<{ moves: ScanMoves | null; off: string | null; canMove?: boolean }>("/api/runs/moves", { dir });

/** Try again (scans left behind) or Move now (a batch never moved: to these folders, or the default ones). */
export const moveScansAgain = (dir: string, folders: { processedDir?: string | null; errorDir?: string | null } = {}) =>
	sendJson<{ moves: ScanMoves | null }>("/api/runs/moves/retry", { dir, ...folders });

/** Open Processed_files or Error_files of a batch's move in the file browser. */
export const openMovedScans = (dir: string, which: "processed" | "errors") =>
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
};

export const planScans = (input: string, output: string | null | undefined, move: { on: boolean; processed?: string | null; errors?: string | null }) => {
	const query: Record<string, string> = { input };
	if (output) query.output = output;
	if (move.on) query.move = "1";
	if (move.processed) query.processed = move.processed;
	if (move.errors) query.errors = move.errors;
	return getJson<ScanPlan>("/api/batches/plan", query);
};
