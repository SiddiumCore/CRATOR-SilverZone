import { ApiError, BASE, getJson, sendForm, sendJson, url } from "./http";
import type { Job } from "./platform";

export type Marks = { correct: number; wrong: number; blank: number; multi: "wrong" | "blank" };
export type PartialMode = "none" | "proportional" | "proportional_penalty" | "jee_advanced" | "per_option";
export type AnswerValue = string | number | { value: number; tol?: number } | { range: [number, number] } | Array<string | number | { value: number; tol?: number } | { range: [number, number] }>;

export type KeySet = { answers: Record<string, AnswerValue>; map: Record<string, string> };
export type Section = {
	name: string;
	questions: string[];
	marks: Marks | null;
	/** false = the section follows the default marks (the server re-resolves them on save). */
	ownMarks?: boolean;
	partial: PartialMode;
	attemptLimit: number | null;
	cap: number | null;
	floor: number | null;
};
export type Override = { marks?: Marks | null; bonus?: "all" | "attempted" | null; drop?: boolean; weight?: number };
export type GradeBand = { min: number; grade: string };
export type EvalConfig = {
	version: number;
	name: string;
	questions: string[];
	setColumn: string | null;
	defaultSet: string | null;
	sets: Record<string, KeySet>;
	sections: Section[];
	marks: Marks;
	overrides: Record<string, Override>;
	totals: { floor: number | null; cap: number | null; grace: { mode: "none" | "uniform" | "to_pass"; marks: number } };
	grading: { bands: GradeBand[] };
	pass: { percent: number | null; sectionMin: Record<string, number> };
	ranking: { method: "standard" | "dense" | "ordinal" | "modified" | "fractional"; tieBreak: string[]; groupBy: string | null };
	percentile: "nta" | "midrank";
	studentColumns: string[];
	errorSheets: "exclude" | "absent";
};

export type QuestionMeta = { column: string; field: string; kind: string; options: string[]; multi: boolean };
export type EvalLast = {
	summary: EvalSummary;
	paths: Record<string, string | null>;
	warnings: string[];
	evaluatedAt: string;
	/** The folder chosen for the files; null or missing = the results folder. */
	outputDir?: string | null;
};
export type EvalContext = {
	dir: string;
	name: string;
	templateName?: string;
	sheets?: number;
	questions: QuestionMeta[];
	columns: string[];
	setFields: Array<{ column: string; values: string[] }>;
	config: EvalConfig;
	saved: boolean;
	warnings: string[];
	last: EvalLast | null;
	/** In-house: the batch's Intelligence switch, which grading follows; null when the batch has one reading only. */
	intelligence?: boolean | null;
};

export type EvalStats = {
	n: number;
	mean: number;
	median: number;
	sd: number;
	min: number;
	max: number;
	q1: number;
	q3: number;
	meanPercent: number;
	medianPercent: number;
	ci95?: [number, number];
	skewness?: number;
};
export type EvalSummary = {
	name: string;
	counts: { sheets: number; students: number; evaluated: number; absent: number; unknownSet: number; review: number; excluded: number };
	maxMarks: number;
	maxBySet: Record<string, number>;
	questions: number;
	scoredQuestions: number;
	stats: EvalStats | null;
	reliability: { kr20: number | null; alpha: number | null; sem: number | null; items: number; method: string } | null;
	histogram: { edges: number[]; counts: number[] } | null;
	percentBands: Array<{ label: string; min: number; max: number; count: number }>;
	pass: { enabled: boolean; percent: number | null; count: number; failCount: number; rate: number | null };
	sets: Record<string, number>;
	verdicts: Record<string, number>;
	rankMethod: string;
	percentileMethod: string;
	groupBy: string | null;
};
export type EvalSection = {
	name: string;
	questions: string[];
	count: number;
	maxMarks: number;
	mean: number | null;
	median: number | null;
	sd: number | null;
	min: number | null;
	max: number | null;
	meanPercent: number | null;
	percents?: { min: number; q1: number; median: number; q3: number; max: number } | null;
};
export type EvalItem = {
	question: string;
	section: string;
	kind: string;
	key: string | null;
	keyOptions: string[] | null;
	/** Per-set keys, only when the sets' keys differ for this question. */
	keys: Record<string, string> | null;
	max: number;
	n: number;
	p: number | null;
	D: number | null;
	pbis: number | null;
	meanMarks: number | null;
	options: Record<string, number> | null;
	blank: number;
	multi: number;
	invalid: number;
	values: Array<[string, number]> | null;
	nonfunctional: string[];
	miskeyOptions: string[];
	flags: string[];
	dropped: boolean;
	bonus: string | null;
};
export type EvalResult = {
	summary: EvalSummary;
	sections: EvalSection[];
	items: EvalItem[];
	grades: { bands: GradeBand[]; counts: Record<string, number>; shares: Record<string, number>; ungraded: number };
	warnings: string[];
	studentColumns: string[];
	groupBy: string | null;
	last: EvalLast | null;
	/** In-house: the reading these grades used (true: the marking rules' answers); absent: one reading only. */
	meta?: { intelligence?: boolean } | null;
};
export type StudentRow = {
	index: number;
	file: string;
	id: string;
	status: string;
	rank: number | null;
	groupRank: number | null;
	group: string | null;
	set: string | null;
	values: Record<string, string>;
	total: number;
	max: number;
	percent: number;
	percentile: number | null;
	grade: string | null;
	pass: boolean | null;
	flags: string[];
	sections: Record<string, { marks: number; max: number; correct: number; wrong: number; blank: number; partial: number; percent: number; multi?: number; invalid?: number }>;
};
export type StudentDetail = StudentRow & { questions: Record<string, { r: string; k: string | null; v: string; m: number }>; z: number | null };

export const evalContext = (dir: string) => getJson<EvalContext>("/api/eval/context", { dir });
export const validateEval = (dir: string, config: EvalConfig) =>
	sendJson<{ ok: boolean; config?: EvalConfig; error?: string; warnings: string[] }>("/api/eval/validate", { dir, config });
export const saveEvalConfig = (dir: string, config: EvalConfig) => sendJson<{ ok: boolean; config: EvalConfig; warnings: string[] }>("/api/eval/config", { dir, config });
/** The answer-key template workbook, filled from `config` as it is on screen (saved or not). */
export async function keyTemplateFile(dir: string, sets: string[], config: EvalConfig): Promise<Blob> {
	const response = await fetch(`${BASE}/api/eval/key-template`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dir, sets, config }) });
	if (!response.ok) {
		let detail = `Request failed (${response.status})`;
		try {
			const body = await response.json();
			if (body && typeof body.detail === "string") detail = body.detail;
		} catch {
			/* non-JSON error body */
		}
		throw new ApiError(detail, response.status);
	}
	return response.blob();
}
export function importKey(dir: string, file: File) {
	const form = new FormData();
	form.append("dir", dir);
	form.append("file", file);
	return sendForm<{
		sets: Record<string, { answers: Record<string, AnswerValue> }>;
		sections: Section[];
		overrides: Record<string, Override>;
		marks: Marks | null;
		warnings: string[];
		layout: string;
		count: number;
	}>("/api/eval/key-import", form);
}
export const keyFromSheet = (dir: string, file: string) =>
	sendJson<{ answers: Record<string, AnswerValue>; warnings: string[]; blank: string[]; multi: string[]; invalid: string[]; file: string }>("/api/eval/key-from-sheet", { dir, file });

const enc = encodeURIComponent;
/**
 * A sheet in Results (zoomed to `column`). `back` is the Evaluate URL to return
 * to (it starts with "#/evaluate") and its label; Results shows a Back button.
 */
export const studentReviewHref = (dir: string, file: string, column?: string, back?: { href: string; label: string }) =>
	`#/results?dir=${enc(dir)}&q=${enc(file)}${column ? `&col=${enc(column)}` : ""}${back ? `&back=${enc(back.href)}&backLabel=${enc(back.label)}` : ""}`;
/**
 * `outputDir`: the folder for the Excel/CSV/PDF files (null = the results folder).
 * `checkedSheets`: also write one checked image per student (`<folder> Checked sheets`).
 */
export const runEvaluation = (dir: string, config: EvalConfig, opts: { formats: string[]; report: boolean; studentReports: boolean; checkedSheets: boolean; outputDir: string | null }) =>
	sendJson<Job>("/api/eval/run", { dir, config, ...opts });
/** Open a file written by the last grading, the checked-sheets folder, or the folder the files are in (only recorded paths). */
export const openEvalOutput = (dir: string, which: "xlsx" | "csv" | "pdf" | "studentPdf" | "checked" | "folder") => sendJson<{ ok: boolean; path: string }>("/api/eval/open", { dir, which });
/**
 * One student's checked sheet, drawn by the agent from the last grading (works
 * whether or not grading wrote the folder). `version` changes when the student
 * is graded again; `download` asks for a file to save.
 */
export const checkedSheetUrl = (dir: string, index: number, version: string, download = false) =>
	url("/api/eval/checked-sheet", { dir, index, v: version || undefined, download: download ? 1 : undefined });
/** The checked sheet as an image file, with the agent's reason when it cannot be drawn. */
export async function fetchCheckedSheet(dir: string, index: number, version: string, signal?: AbortSignal): Promise<Blob> {
	const response = await fetch(checkedSheetUrl(dir, index, version), { signal });
	if (!response.ok) {
		let detail = `The checked sheet could not be drawn (${response.status})`;
		try {
			const body = await response.json();
			if (body && typeof body.detail === "string") detail = body.detail;
		} catch {
			/* non-JSON error body */
		}
		throw new ApiError(detail, response.status);
	}
	return response.blob();
}

/**
 * The header strip a checked sheet gets with these student details, in this order:
 * a PNG drawn by the agent with the checked-sheet painter itself, for the run's first
 * student (`file`), with the last grading's scores or, before a grading, example
 * scores (`example`, also written in the strip). `titleColumn`: the detail the title
 * comes from (a later one when the first is empty on that sheet; "" for the file name).
 */
export async function fetchCheckedHeaderPreview(dir: string, columns: string[], signal?: AbortSignal): Promise<{ blob: Blob; file: string; example: boolean; titleColumn: string }> {
	const response = await fetch(url("/api/eval/checked-header-preview", { dir, columns: JSON.stringify(columns) }), { signal });
	if (!response.ok) {
		let detail = `The preview could not be drawn (${response.status})`;
		try {
			const body = await response.json();
			if (body && typeof body.detail === "string") detail = body.detail;
		} catch {
			/* non-JSON error body */
		}
		throw new ApiError(detail, response.status);
	}
	const header = (name: string) => {
		try {
			return decodeURIComponent(response.headers.get(name) ?? "");
		} catch {
			return ""; // a malformed header: not shown
		}
	};
	return { blob: await response.blob(), file: header("X-Preview-File"), example: response.headers.get("X-Preview-Example") === "1", titleColumn: header("X-Preview-Title") };
}
export const evalResult = (dir: string) => getJson<EvalResult>("/api/eval/result", { dir });
export const evalRunningJob = (dir: string) => getJson<{ job: Job | null }>("/api/eval/job", { dir });
export const evalStudents = (dir: string, params: { offset?: number; limit?: number; q?: string; filter?: string; sort?: string } = {}) =>
	getJson<{ total: number; offset: number; columns: string[]; sections: string[]; students: StudentRow[] }>("/api/eval/students", { dir, ...params });
export const evalStudent = (dir: string, index: number) => getJson<StudentDetail>("/api/eval/student", { dir, index });
