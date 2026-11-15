/**
 * Save result files as a job with progress (ADR-056): the agent writes the files one sheet at a time in its own process;
 * the screen follows the job and shows how far it got ("Writing the CSV and Excel files: 54,000 of 1,09,080 sheets").
 */
import { exportRunInBackground } from "../api/largeRuns";
import { getJobPatiently, type OutputNotes } from "../api/platform";

/** `files`: what was written; null with `filesNotWritten` (why) when a change was kept but its files could not be written (review F1). */
export type FilesResult = { files: Record<string, unknown> | null; fileWarnings?: string[]; filesNotWritten?: string } & OutputNotes;

/** "Writing 54,000 / 1,09,080" (or "Checking …" during the check step) from the job's message, for a button. */
export function shortProgress(text: string): string {
	const verb = text.startsWith("Checking") ? "Checking" : "Writing";
	const found = text.match(/: ([\d,.\s]+?)(?: of ([\d,.\s]+?))? sheets/);
	return found ? `${verb} ${found[1]}${found[2] ? ` / ${found[2]}` : ""}` : `${verb}…`;
}

/** What Results says about a batch whose result files were not written whole (null: nothing to say). */
export function finishNotice(finish: { state: string; stepWords?: string; error?: string | null } | null | undefined): string | null {
	// "unknown": its record could not be read on a first look; nothing is said until it is (the screen asks again).
	if (!finish || finish.state === "done" || finish.state === "unknown") return null;
	const step = finish.stepWords ? ` (${finish.stepWords.toLowerCase()})` : "";
	if (finish.state === "running") return `The result files are being written${step}. Corrections made now are kept; the files show them once you click Save result files after this.`;
	if (finish.state === "reading") return "The run is still reading this batch's handwriting; the result files are written when it ends. Corrections made now are kept.";
	if (finish.state === "interrupted") return `The result files were not written whole: writing them stopped${step}, perhaps because CRATOR was closed. The sheets are all here. Click Save result files to write them.`;
	return `The result files could not be written${step}: ${finish.error || "the reason was not recorded."} The sheets are all here. Click Save result files to write them again.`;
}

/** Write the batch's result files again; `progress(text)` is told each step. Rejects with the reason when it failed. */
export async function writeResultFiles(dir: string, formats: string[], progress: (text: string) => void): Promise<FilesResult> {
	const { job } = await exportRunInBackground(dir, formats);
	return followFilesJob(job.id, progress);
}

/** Follow a job that writes a batch's result files (Save result files, a Column order saved: ADR-058) to its end. */
export async function followFilesJob(jobId: string, progress: (text: string) => void): Promise<FilesResult> {
	for (;;) {
		const now = await getJobPatiently(jobId);
		if (now.state === "done") return now.result as FilesResult;
		if (now.state === "error") throw new Error(now.error || "The result files could not be written.");
		if (now.state === "cancelled") throw new Error("Writing the result files was stopped.");
		if (now.message) progress(now.message);
		await new Promise((resolve) => window.setTimeout(resolve, 500));
	}
}

/** What Results says when the batch's result files do not show a change its record holds (review F1); null: they do. */
export function filesBehindNotice(behind: { what: string[] } | null | undefined): string | null {
	if (!behind || !behind.what.length) return null;
	const what = behind.what.length > 1 ? `${behind.what.slice(0, -1).join(", ")} and ${behind.what[behind.what.length - 1]}` : behind.what[0];
	return `The result files do not yet show ${what}. Click Save result files to write them.`;
}

/** What Results says when the handwriting read during the run is not in the batch and cannot be kept any more (its
 * working folder is gone; review F2): read it again. Null when there is nothing to say. */
export function handwritingLostNotice(finish: { handwritingLost?: { rows?: number | null } | null } | null | undefined): string | null {
	const lost = finish?.handwritingLost;
	if (!lost) return null;
	const rows = typeof lost.rows === "number" && lost.rows > 0 ? ` of ${lost.rows.toLocaleString("en-IN")} ${lost.rows === 1 ? "sheet" : "sheets"}` : "";
	return `The handwriting read during the run${rows} was not kept: its working folder is gone. Read it again with Read handwriting; until then the result files show those boxes blank.`;
}
