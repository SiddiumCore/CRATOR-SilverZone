/**
 * The Process screen's run panel (ADR-067, the owner's words of 23 November 2026: "one time elapsed ... the timer
 * should run till all processes are done", "each process ... should have its own speed and time left", "when the
 * processing for one thing is complete ... it feels stuck there"): the parts of a run, each with its state, its count,
 * what it does now or waits for, and when it started and ended; one clock for the whole run; the speed of a part over
 * the last half minute and its time left. Pure functions: the component (components/RunPanel.tsx) only draws them.
 */
import type { CompressStatus, Status } from "../api/agent";
import type { AiBatch } from "../api/platform";
import type { ScanMoves } from "../api/scanMoves";
import { FINISH_STEP_WORDS } from "../components/RunSteps";
import { formatNumber } from "./store";

export type PartKey = "reading" | "handwriting" | "copies" | "ai" | "files" | "moves";
export type PartState = "wait" | "run" | "done" | "stopped" | "error";

export type Part = {
	key: PartKey;
	name: string;
	state: PartState;
	/** The count shown at the right ("1,840 / 2,727"), and the bar's value (null: no bar). */
	done: number | null;
	total: number | null;
	/** "sheets", "images", "scans": the unit of its speed. */
	unit: string;
	/** Seconds since 1970 (the agent's clock, on this computer). */
	started: number | null;
	ended: number | null;
	/** When its own work ended, for its average (the JPG copies: the last copy made, before the wait for the reading). */
	workEnded?: number | null;
	/** The AI check: the Google batch's state (packing, sending, waiting, ...), for the panel's title. */
	stage?: string | null;
	/** What it does now, in words (a running part), or what it waits for (a waiting part). */
	words: string | null;
	/** A short fact for a part that is done ("1 turned upright", "64 corrections found"). */
	note: string | null;
	/** Whether the speed and time left make sense for it now (a count that moves). */
	timed: boolean;
	/** A problem to show under it (the JPG job's last error, why nothing went to Google). */
	problem: string | null;
};

export type RunInputs = {
	status: Status | null;
	compress: CompressStatus | null;
	moves: ScanMoves | null;
	ai: AiBatch | null;
	/** What this run was started with (unknown after a reload: worked out from the status). */
	expect: { copies: boolean; moves: boolean; ai: boolean; reading: boolean };
	/** When Start was pressed (this screen's clock), for an agent that sends no times. */
	clickedAt: number | null;
};

const ACTIVE_RUN = new Set(["running", "queued", "finalizing", "stopping"]);
const ACTIVE_COPIES = new Set(["running", "queued", "stopping"]);
const AI_WAITING = new Set(["packing", "sending", "waiting", "reading", "finishing"]);

/** ADR-070: a corrections-only run none of whose correction windows AI could check (all refused, or none could be packed). */
function windowsNotChecked(ai: AiBatch): string {
	return `AI could not check the correction windows: Correction is this computer's own check${ai.values !== undefined ? ", and the corrected values are blank" : ""}.`;
}

function iso(value: string | null | undefined): number | null {
	if (!value) return null;
	const time = Date.parse(value);
	return Number.isFinite(time) ? time / 1000 : null;
}

function megabytes(bytes: number): string {
	return `${formatNumber(bytes / 1e6, bytes < 1e7 ? 1 : 0)} MB`;
}

/** The parts of the run, in the order they happen; only the parts this run has. */
export function runParts(input: RunInputs): Part[] {
	const { status, compress, moves, ai, expect } = input;
	const times = status?.times ?? {};
	const parts: Part[] = [];
	const runState = status?.state ?? "idle";
	const stopped = runState === "stopped" || runState === "stopping";
	const failed = runState === "error";
	const progress = status?.progress;
	const reading = Boolean(status && runState !== "idle");
	if (reading) {
		const total = progress?.total ?? 0;
		const processed = progress?.processed ?? 0;
		const omr = status?.omrState;
		let state: PartState = "run";
		let words: string | null = null;
		if (omr === "preparing") words = progress?.message || "Finding the sheets";
		else if (omr === "done") state = "done";
		else if (stopped) state = "stopped";
		else if (failed || omr === "error") state = "error";
		else if (total > 0 && processed >= total) words = progress?.stage === "waiting_record" ? progress?.message || "Waiting to put the readings in place" : "Saving the readings";
		parts.push({
			key: "reading", name: "Reading sheets", state, done: omr === "preparing" ? null : processed, total: omr === "preparing" ? null : total,
			unit: "sheets", started: times.reading ?? times.start ?? null, ended: times.readEnd ?? (state === "done" ? times.finishStart ?? null : null),
			words, note: status?.turned ? `${formatNumber(status.turned)} upside down, read upright` : null,
			timed: state === "run" && omr !== "preparing" && processed < total, problem: null,
		});
	}
	if (reading && status?.mode === "combined") {
		const contact = status.contactProgress;
		const total = contact?.total || progress?.total || 0;
		const processed = contact?.processed ?? 0;
		const contactState = status.contactState;
		let state: PartState = "run";
		if (contactState === "done") state = "done";
		else if (contactState === "stopped" || contactState === "stopping") state = "stopped";
		else if (contactState === "error") state = "error";
		else if (status.omrState === "preparing") state = "wait";
		parts.push({
			key: "handwriting", name: "Handwriting", state, done: state === "wait" ? null : processed, total: state === "wait" ? null : total, unit: "sheets",
			started: times.reading ?? null, ended: times.handwritingEnd ?? null,
			words: state === "wait" ? "Starts with the reading" : state === "run" ? contact?.device ?? null : state === "stopped" ? "Stopped: what was read is kept" : null,
			note: contact?.failed ? `${formatNumber(contact.failed)} could not be read` : null,
			timed: state === "run" && total > 0 && processed < total, problem: null,
		});
	}
	if (compress && compress.state !== "idle") {
		const total = compress.progress?.total ?? 0;
		const done = compress.progress?.processed ?? 0;
		let state: PartState = ACTIVE_COPIES.has(compress.state) ? (compress.state === "queued" ? "wait" : "run") : compress.state === "done" ? "done" : compress.state === "stopped" ? "stopped" : "error";
		let words: string | null = null;
		if (state === "wait") words = "Starts when the sheets are found";
		else if (state === "run" && compress.state === "stopping") words = "Stopping";
		else if (state === "run" && compress.stage === "waiting") words = "All made. Waiting for the reading to end, to turn any copy of a sheet scanned upside down";
		else if (state === "run" && compress.stage === "turning") words = `Turning ${compress.turning === 1 ? "1 copy" : `${formatNumber(compress.turning ?? 0)} copies`} upright (scanned upside down)`;
		else if (state === "run" && !total) words = "Finding the TIFF and JPEG scans";
		if (state === "done" && total === 0) {
			state = "done";
			words = "No TIFF or JPEG scans in that folder";
		}
		parts.push({
			key: "copies", name: "JPG copies", state, done: state === "wait" ? null : done, total: state === "wait" ? null : total, unit: "images",
			started: compress.started ?? null, ended: compress.ended ?? null, workEnded: compress.made ?? null, words,
			note: compress.turning ? `${formatNumber(compress.turning)} turned upright` : null,
			timed: state === "run" && total > 0 && done < total && !compress.stage?.startsWith("w"),
			problem: compress.errors?.length ? compress.errors[compress.errors.length - 1] : null,
		});
	}
	const sentToAi = status?.aiBatch;
	// Expected from the choice; once the run is done, only when it says it went to Google (a batch with nothing to read
	// with AI is never started, and says nothing).
	const aiExpected = expect.ai && !(runState === "done" && !sentToAi) && !stopped && !failed;
	if (reading && (aiExpected || sentToAi || ai)) {
		let state: PartState = "wait";
		let words: string | null = "Starts when the reading and handwriting are done";
		let done: number | null = null;
		let total: number | null = null;
		let note: string | null = null;
		let problem: string | null = null;
		let timed = false;
		if (sentToAi && !sentToAi.started) {
			state = "error";
			words = null;
			problem = `Nothing was sent to Google: ${sentToAi.reason ?? "the batch could not start."} The result files were written with this computer's readings.`;
		} else if (ai) {
			const stages = ai.stages;
			// ADR-068: a run read with AI while reading has no sheets at Google: its correction windows (then their values)
			// are read at once; counted as requests.
			const now = ai.mode === "now";
			// ADR-070: a batch of correction windows only (a template with no handwriting box): counted in windows too.
			const windows = now || (!ai.sheets && Boolean(ai.checks ?? stages?.checks?.total));
			const requests = windows ? { in: (stages?.checks?.in ?? 0) + (stages?.values?.in ?? 0), total: (stages?.checks?.total ?? 0) + (stages?.values?.total ?? 0) } : null;
			// The corrected values' round (ADR-068): the windows' verdicts are in and their values are at Google.
			const valuesRound = Boolean(stages?.values?.total && stages.checks && stages.checks.in >= stages.checks.total && stages.values.in < stages.values.total);
			if (ai.state === "packing") {
				state = "run";
				words = now ? "Packing the correction windows for AI" : ai.windowsOnly ? "Packing the correction windows for Google" : "Packing the sheets for Google";
				done = ai.packed?.total ? ai.packed.done : null;
				total = ai.packed?.total || null;
				timed = Boolean(total);
			} else if (ai.state === "sending") {
				state = "run";
				const sending = ai.progress?.what === "send" && ai.progress.total ? ai.progress : null;
				words = ai.full ? "Google's queue is full: sent when there is room" : sending ? `Sending to Google: ${megabytes(sending.done)} of ${megabytes(sending.total)}` : ai.message || "Sending to Google";
				done = valuesRound ? stages?.values?.sent ?? null : windows ? stages?.checks?.sent ?? null : stages?.sent ?? null;
				total = valuesRound ? stages?.values?.total ?? null : windows ? stages?.checks?.total ?? null : stages?.total ?? ai.sheets;
			} else if (ai.state === "waiting") {
				state = "run";
				words = valuesRound ? "Google is reading the corrected values (a second round for the sheets AI marked). Usually a few minutes"
					: windows ? "Google is checking the correction windows. Usually a few minutes" : "Google is reading. Usually a few minutes";
				done = valuesRound ? stages?.values?.read ?? null : windows ? stages?.checks?.read ?? null : stages?.read ?? null;
				total = valuesRound ? stages?.values?.total ?? null : windows ? stages?.checks?.total ?? null : stages?.total ?? ai.sheets;
			} else if (ai.state === "reading" || ai.state === "finishing") {
				state = "run";
				words = now && ai.state === "reading" ? ai.message || "Checking the correction windows with AI now" : "Putting AI's answers in";
				done = requests ? requests.in : stages?.in ?? null;
				total = requests ? requests.total : stages?.total ?? ai.sheets;
				timed = true;
			} else if (ai.state === "done") {
				state = "done";
				words = null;
				done = windows ? ai.result?.checks ?? 0 : ai.result?.sheets ?? ai.sheets;
				total = null;
				const marked = ai.result?.checksMarked;
				note = typeof marked === "number" && (ai.result?.checks ?? 0) > 0 ? `${formatNumber(marked)} ${marked === 1 ? "correction" : "corrections"} found` : null;
				// ADR-070: a corrections-only run whose every window failed (Google refused them all): said, never a quiet "0".
				if (ai.windowsOnly && !(ai.result?.checks ?? 0) && (ai.result?.checksFailed ?? 0) + (ai.checksNotSent ?? 0) > 0) problem = windowsNotChecked(ai);
			} else if (ai.state === "nothing") {
				state = "done";
				words = "Nothing to send";
				if (ai.windowsOnly && (ai.checksNotSent ?? 0) > 0) problem = windowsNotChecked(ai);  // none could be packed
			} else if (ai.state === "cancelled") {
				state = "stopped";
				words = "Cancelled on the Results screen";
			} else if (ai.state === "error") {
				state = "error";
				words = null;
				problem = ai.message || "The AI batch stopped: the Results screen offers Try again.";
			}
		} else if (sentToAi?.started) {
			state = "run";
			words = !sentToAi.batch?.windowsOnly ? "Packing the sheets for Google"
				: sentToAi.batch.mode === "now" ? "Packing the correction windows for AI" : "Packing the correction windows for Google";
		} else if (stopped || failed) {
			state = "stopped";
			words = "Not started";
		}
		parts.push({
			key: "ai", name: ai?.mode === "now" ? "AI check" : "AI check (Google)", state, done, total,
			unit: ai?.mode === "now" || (ai && !ai.sheets && Boolean(ai.checks ?? ai.stages?.checks?.total)) ? "windows" : "sheets",
			started: times.aiStart ?? null, stage: ai?.state ?? (sentToAi?.started ? "packing" : null),
			ended: ai?.state === "done" || ai?.state === "nothing" ? iso(ai.finished) : null, words, note, timed, problem,
		});
	}
	if (reading) {
		const viaAi = parts.some((part) => part.key === "ai" && part.state !== "error");
		const finishing = runState === "finalizing";
		const step = progress?.finish;
		let state: PartState = "wait";
		let words: string | null = viaAi ? "Written when AI's answers are in" : "After the reading and handwriting";
		let done: number | null = null;
		let total: number | null = null;
		let started = times.finishStart ?? null;
		let ended = times.finishEnd ?? null;
		let problem: string | null = null;
		if (status?.finishError) {
			state = "error";
			words = null;
			problem = `The result files were not written: ${status.finishError.error}`;
		} else if (finishing) {
			state = viaAi && !step?.step?.match(/files|access/) ? "wait" : "run";
			words = step ? FINISH_STEP_WORDS[step.step] ?? "Writing the result files" : "Checking the batch";
			if (state === "wait" && viaAi) words = `${words}. Then written when AI's answers are in`;
			done = step?.total ? step.done : null;
			total = step?.total || null;
		} else if (viaAi) {
			started = null;
			ended = null;
			if (ai?.state === "finishing") {
				state = "run";
				words = "Writing the result files";
			} else if (ai?.state === "done" && ai.filesWritten) {
				state = "done";
				words = null;
				ended = iso(ai.finished);
			} else if (stopped || failed) {
				state = "stopped";
				words = "Not written";
			}
		} else if (runState === "done") {
			state = "done";
			words = null;
		} else if (stopped || failed) {
			state = "stopped";
			words = "Not written";
		}
		const named = new Set((status?.outputs ?? []).map((item) => ({ csv: "CSV", xlsx: "Excel", mdb: "Access", accdb: "Access" } as Record<string, string>)[item.type]));
		const kinds = ["CSV", "Excel", "Access"].filter((kind) => named.has(kind));
		parts.push({
			key: "files", name: "Result files", state, done, total, unit: "sheets", started, ended, words,
			note: state === "done" && kinds.length ? kinds.join(", ") : null, timed: state === "run" && Boolean(total), problem,
		});
	}
	if (reading && (expect.moves || moves)) {
		let state: PartState = "wait";
		let words: string | null = "At the end";
		let done: number | null = null;
		let total: number | null = null;
		if (moves && moves.state !== "off") {
			const moved = (moves.moved?.processed ?? 0) + (moves.moved?.errors ?? 0);
			if (moves.state === "waiting") words = "Starts when the JPG copies are done";
			else if (moves.state === "moving" || moves.running) {
				state = "run";
				words = null;
				done = moved;
				total = moves.total ?? null;
			} else if (moves.state === "done") {
				state = "done";
				words = null;
				done = moved;
			} else if (moves.state === "unread") {
				state = "run";
				words = "The record of this move cannot be read just now; looked at again in a moment";
			} else {
				state = "error";
				words = null;
			}
		} else if (stopped || failed) {
			state = "stopped";
			words = "Nothing was moved";
		}
		if (!(moves?.state === "off")) {
			parts.push({
				key: "moves", name: "Moving the scans", state, done, total, unit: "scans", started: iso(moves?.started), ended: iso(moves?.finished), words,
				note: state === "done" ? `${formatNumber(moves?.moved?.processed ?? 0)} to Processed_files${moves?.moved?.errors ? `, ${formatNumber(moves.moved.errors)} to Error_files` : ""}` : null,
				timed: state === "run" && Boolean(total), problem: state === "error" ? moves?.message ?? "Not every scan was moved." : null,
			});
		}
	}
	return parts;
}

/** Whether something of this run still goes on (its clock runs): the reading, or a part running or still to come. */
export function runActive(parts: Part[], status: Status | null): boolean {
	if (status && ACTIVE_RUN.has(status.state)) return true;
	return parts.some((part) => part.state === "run" || part.state === "wait");
}

/** The panel's title: what the run does as a whole. */
export function runTitle(parts: Part[], status: Status | null): string {
	const left = parts.filter((part) => part.state === "run" || part.state === "wait");
	if (!status) return left.length ? "Making JPG copies" : "Done";
	if (status.state === "stopping") return "Stopping";
	if (status.state === "stopped") return "Stopped";
	if (status.state === "error") return "Stopped with an error";
	if (status.omrState === "preparing") return "Preparing";
	if (status.state === "running" || status.state === "queued") return "Processing";
	if (status.state === "finalizing") return "Finishing";
	if (!left.length) return "Done";
	if (left.every((part) => part.key === "ai" || part.key === "files")) {
		const ai = parts.find((part) => part.key === "ai");
		if (ai?.unit === "windows") return "Checking with AI"; // ADR-068: a run read with AI while reading, its windows at once
		return ai?.stage === "packing" || ai?.stage === "sending" ? "Sending to Google" : "Waiting for Google";
	}
	return "Finishing";
}

/** The reading is done and only the AI check (packing, sending, Google's answers) is left: the next batch can be started. */
export function onlyGoogleLeft(parts: Part[], status: Status | null): boolean {
	if (status?.state !== "done") return false;
	const left = parts.filter((part) => part.state === "run" || part.state === "wait");
	return left.length > 0 && left.every((part) => part.key === "ai" || part.key === "files");
}

/** The one clock: from Start to the end of the last part (seconds), and whether it still runs. */
export function runClock(parts: Part[], status: Status | null, clickedAt: number | null, now: number): { seconds: number | null; running: boolean } {
	const start = status?.times?.start ?? (clickedAt !== null ? clickedAt : null) ?? parts.reduce<number | null>((first, part) => (part.started !== null && (first === null || part.started < first) ? part.started : first), null);
	if (start === null) return { seconds: null, running: false };
	const running = runActive(parts, status);
	if (running) return { seconds: Math.max(0, now - start), running };
	const ends = [status?.times?.end ?? null, ...parts.map((part) => part.ended)].filter((value): value is number => typeof value === "number");
	const end = ends.length ? Math.max(...ends) : now;
	return { seconds: Math.max(0, end - start), running };
}

// ------------------------------------------------------------------ speed and time left

export type Sample = { t: number; n: number };

/** Adds a sample (seconds, count) and keeps the last `keep` seconds of them (and one before, as the window's start). */
export function addSample(samples: Sample[], t: number, n: number, keep = 30): Sample[] {
	const last = samples[samples.length - 1];
	const next = last && last.n === n && t - last.t < 2 ? samples : [...samples, { t, n }];
	let first = 0;
	while (first < next.length - 2 && next[first + 1].t <= t - keep) first++;
	return next.slice(first);
}

/**
 * Items a minute over the last half minute (at least 3 s of samples with progress); else the part's own average since
 * it started (a screen opened during a run), when it has run for 5 s or more; else null ("working it out").
 */
export function partRate(samples: Sample[], part: Pick<Part, "done" | "started">, now: number): number | null {
	if (samples.length >= 2) {
		const first = samples[0];
		const last = samples[samples.length - 1];
		const seconds = last.t - first.t;
		if (seconds >= 3 && last.n > first.n) return ((last.n - first.n) / seconds) * 60;
	}
	if (part.started && part.done && now - part.started >= 5) return (part.done / (now - part.started)) * 60;
	return null;
}

/** "about 45 s left", "about 2 min 10 s left", "about 14 min left" (rounded so it does not flicker). */
export function timeLeftWords(seconds: number | null): string | null {
	if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return null;
	if (seconds < 60) return `about ${Math.max(5, Math.round(seconds / 5) * 5)} s left`;
	if (seconds < 600) {
		const rounded = Math.round(seconds / 10) * 10;
		const minutes = Math.floor(rounded / 60);
		const rest = rounded % 60;
		return rest ? `about ${minutes} min ${rest} s left` : `about ${minutes} min left`;
	}
	if (seconds < 3600 * 2) return `about ${Math.round(seconds / 60)} min left`;
	return `about ${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} min left`;
}

/** "2 min 41 s", "12 s", "1 h 4 min": how long a part took. */
export function tookWords(seconds: number | null): string | null {
	if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return null;
	const whole = Math.round(seconds);
	if (whole < 60) return `${Math.max(1, whole)} s`;
	if (whole < 3600) return `${Math.floor(whole / 60)} min ${String(whole % 60).padStart(2, "0")} s`;
	return `${Math.floor(whole / 3600)} h ${Math.round((whole % 3600) / 60)} min`;
}

/** The clock: "1:52", "12:07", "1:04:09". */
export function clockWords(seconds: number | null): string {
	if (seconds === null || !Number.isFinite(seconds)) return "-";
	const whole = Math.max(0, Math.floor(seconds));
	const hours = Math.floor(whole / 3600);
	const minutes = Math.floor((whole % 3600) / 60);
	const rest = whole % 60;
	return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}` : `${minutes}:${String(rest).padStart(2, "0")}`;
}
