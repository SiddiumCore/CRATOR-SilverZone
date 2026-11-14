/**
 * What a run is doing, in words (ADR-056): its preparation (finding the sheets), its finish (the result files written in
 * steps) and the count of the sheets of a scans folder, made while the batch is already named.
 */
import { useEffect, useState } from "react";
import type { Status } from "../api/agent";
import { countBatchSheets, type FinishStep, type SheetCount } from "../api/largeRuns";
import { plural } from "../lib/handwriting";
import { formatNumber } from "../lib/store";
import { ProgressBar } from "../ui";

/** The steps of a run's finish, as src/generic/finish.py names them. */
export const FINISH_STEP_WORDS: Record<string, string> = {
	handwriting: "Keeping the handwriting read",
	check: "Checking the batch",
	files: "Writing the result files",
	access: "Writing the Access database",
};

/** The Process panel's title while a run is going. */
export function runPanelTitle(status: Status, finishing: boolean): string {
	if (status.state === "stopping") return "Stopping";
	if (status.omrState === "preparing") return "Preparing";
	if (status.state === "finalizing") return "Finishing";
	if (status.omrState === "done" && status.contactState === "running") return "Reading handwriting";
	return finishing ? "Writing results" : "Processing";
}

/** Whether Stop would throw away a reading of every sheet: the record waits for another writer of the batch's result
 * files (the reader's stage `waiting_record`). The Process screen asks once before it stops then (review F11). */
export function stopThrowsReadingAway(status: Status | null, running: boolean): boolean {
	return running && status?.state !== "stopping" && status?.progress?.stage === "waiting_record";
}

/** The finish's step: "Step 3 of 4" and how far it got, under the run's message. */
export function FinishSteps({ step }: { step?: FinishStep | null }) {
	if (!step) return null;
	const words = FINISH_STEP_WORDS[step.step] ?? "Writing the result files";
	return (
		<div className="col gap-2">
			<div className="row between">
				<span className="small">{words}</span>
				<span className="small num muted">
					Step {step.index} of {step.steps}
					{step.total ? ` · ${formatNumber(step.done)} / ${formatNumber(step.total)}` : step.done ? ` · ${formatNumber(step.done)}` : ""}
				</span>
			</div>
			<ProgressBar value={step.done} max={Math.max(1, step.total)} indeterminate={!step.total} thin label="Result files progress" />
		</div>
	);
}

/**
 * " · 1,09,080 sheets" for a scans folder, counted by the agent in the background (GET /api/batches/count) while the
 * batch is already named and Start enabled; " · counting sheets: 34,000…" meanwhile. `known`: a count the plan gave.
 */
export function SheetCountText({ input, known, named }: { input: string; known?: number | null; named?: string | null }) {
	// `named`: the batch's name; once counted, the result files' name with its total follows (E2_1928, ADR-057).
	const files = (total: number) => (named ? ` · result files ${named}_${total}` : "");
	const [count, setCount] = useState<SheetCount | null>(null);
	useEffect(() => {
		if (typeof known === "number") return;
		let live = true;
		let timer = 0;
		const ask = () => {
			countBatchSheets(input)
				.then((next) => {
					if (!live) return;
					setCount(next);
					if (next.state === "counting") timer = window.setTimeout(ask, 500);
				})
				.catch(() => live && setCount(null));
		};
		setCount(null);
		ask();
		return () => {
			live = false;
			window.clearTimeout(timer);
		};
	}, [input, known]);
	if (typeof known === "number") return <>{`, ${plural(known, "sheet")}${files(known)}`}</>;
	if (!count) return <>{", counting sheets…"}</>;
	if (count.state === "error") return null;
	if (count.state === "counting") return <>{`, counting sheets: ${formatNumber(count.found)}…`}</>;
	return <>{`, ${plural(count.sheets ?? 0, "sheet")}${files(count.sheets ?? 0)}`}</>;
}
