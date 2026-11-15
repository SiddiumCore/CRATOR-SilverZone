/**
 * Large runs (ADR-056): the sheets of a scans folder counted apart from its name, the steps of a run's finish, and the
 * result files written again as a job with progress.
 */
import { getJson, sendJson } from "./http";
import type { Job } from "./platform";

/** GET /api/batches/count: how far the count of a scans folder's sheets got (ask again while "counting"). */
export type SheetCount = { state: "counting" | "done" | "error"; found: number; sheets: number | null; error?: string };
export const countBatchSheets = (input: string) => getJson<SheetCount>("/api/batches/count", { input });

/** The step of a run's finish the agent is at (CRATOR_FINISH): "check", "files", "access", "handwriting". */
export type FinishStep = { step: string; index: number; steps: number; done: number; total: number };

/** How a batch's result files were last written (GET /api/runs/summary "finish"); null for a batch from before. */
export type FinishState = {
	/** "unknown": the record of the last finish could not be read on a first look (asked again). */
	state: "running" | "reading" | "done" | "failed" | "interrupted" | "unknown";
	step: string | null;
	stepWords?: string;
	steps?: string[];
	error?: string | null;
	/** The run's handwriting is not in the record and its stage is gone (review F2): read it again. */
	handwritingLost?: { rows?: number | null } | null;
	ended?: string | null;
} | null;

/** Write a batch's result files again as a job (POST /api/runs/export with background): follow it with getJob. */
export const exportRunInBackground = (dir: string, formats: string[]) =>
	sendJson<{ ok: boolean; job: Job }>("/api/runs/export", { dir, formats, background: true });
