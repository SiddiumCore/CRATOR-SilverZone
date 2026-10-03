import type { AnswerValue, EvalConfig, GradeBand, Marks, PartialMode, QuestionMeta, Section } from "../api/evaluate";

/** A question needs a typed value (numeric entry) rather than option bubbles. */
export const isNumeric = (question: QuestionMeta) => question.kind === "numeric" || !question.options.length;

/** Short label shown next to a question: "Q12" -> "12", "F001" -> "1". */
export function questionLabel(column: string): string {
	const match = column.match(/^[A-Za-z_ ]*0*(\d+)([A-Za-z]?)$/);
	return match ? `${match[1]}${match[2] ?? ""}` : column;
}

export type OptionAnswer = { mode: "all" | "any"; options: string[] };

/** Read a canonical option answer ("C", "AC", "A|C", ["A","C"]). */
export function readOptionAnswer(value: AnswerValue | undefined, options: string[]): OptionAnswer | "bonus" | null {
	if (value === undefined || value === null || value === "") return null;
	if (value === "*") return "bonus";
	if (Array.isArray(value)) return { mode: "any", options: value.map(String) };
	if (typeof value !== "string") return null;
	if (value.includes("|")) return { mode: "any", options: value.split("|").filter(Boolean) };
	return { mode: "all", options: splitOptions(value, options) };
}

/** Split concatenated options ("PCB" style multi-letter options handled greedily). */
export function splitOptions(text: string, options: string[]): string[] {
	if (!options.length || options.every((option) => option.length === 1)) return text.split("").filter((ch) => ch.trim());
	const sorted = [...options].sort((a, b) => b.length - a.length);
	const out: string[] = [];
	let rest = text;
	while (rest.length) {
		const hit = sorted.find((option) => rest.toUpperCase().startsWith(option.toUpperCase()));
		if (!hit) return text.split("");
		out.push(hit);
		rest = rest.slice(hit.length);
	}
	return out;
}

export function writeOptionAnswer(answer: OptionAnswer | null, options: string[]): AnswerValue | undefined {
	if (!answer || !answer.options.length) return undefined;
	const ordered = options.length ? options.filter((option) => answer.options.includes(option)) : answer.options;
	if (answer.mode === "any" && ordered.length > 1) return ordered.join("|");
	return ordered.join("");
}

export type NumericAnswer = { value: string; tol: string };

export function readNumericAnswer(value: AnswerValue | undefined): NumericAnswer {
	if (value === undefined || value === null || value === "") return { value: "", tol: "" };
	if (typeof value === "number") return { value: String(value), tol: "" };
	if (typeof value === "string") return { value, tol: "" };
	if (!Array.isArray(value) && "value" in value) return { value: String(value.value), tol: value.tol ? String(value.tol) : "" };
	if (!Array.isArray(value) && "range" in value) return { value: `${value.range[0]}..${value.range[1]}`, tol: "" };
	return { value: (value as unknown[]).map((item) => (typeof item === "object" && item && "value" in item ? (item as { value: number }).value : String(item))).join("|"), tol: "" };
}

export function writeNumericAnswer(answer: NumericAnswer): AnswerValue | undefined {
	const value = answer.value.trim();
	if (!value) return undefined;
	const tol = Number(answer.tol);
	const number = Number(value);
	if (Number.isFinite(number) && /^[+-]?(\d+\.?\d*|\.\d+)$/.test(value)) return tol > 0 ? { value: number, tol } : number;
	return value; // ranges "2.4..2.6", alternatives "2|3" are parsed by the server
}

export function answerText(value: AnswerValue | undefined): string {
	if (value === undefined || value === null || value === "") return "";
	if (value === "*") return "Bonus";
	if (typeof value === "string" || typeof value === "number") return String(value);
	if (Array.isArray(value)) return value.map((item) => answerText(item as AnswerValue)).join(" or ");
	if ("range" in value) return `${value.range[0]} to ${value.range[1]}`;
	return value.tol ? `${value.value} ± ${value.tol}` : String(value.value);
}

/**
 * Quick entry: "CABDA…", "C A B D", "1 C, 2 A", "1-C 2-A", or one answer per line.
 * Returns answers in question order starting at ``startIndex``.
 */
export function parseQuickEntry(text: string, questions: QuestionMeta[], startIndex = 0): { answers: Record<string, AnswerValue>; count: number; skipped: string[] } {
	const answers: Record<string, AnswerValue> = {};
	const skipped: string[] = [];
	const trimmed = text.trim();
	if (!trimmed) return { answers, count: 0, skipped };
	const numbered = /(\d+)\s*[).:=\-]?\s*([A-Za-z]+|[+-]?\d*\.?\d+)/g;
	const byNumber = new Map<string, QuestionMeta>();
	for (const question of questions) byNumber.set(questionLabel(question.column), question);
	const tokens = trimmed.split(/[\s,;]+/).filter(Boolean);
	const looksNumbered = tokens.length > 1 && tokens.filter((token) => /^\d+[).:=\-]?$/.test(token) || /^\d+[).:=\-][A-Za-z]+$/.test(token)).length >= tokens.length / 3;
	if (looksNumbered) {
		let match: RegExpExecArray | null;
		while ((match = numbered.exec(trimmed))) {
			const question = byNumber.get(match[1]);
			if (!question) {
				skipped.push(match[1]);
				continue;
			}
			const raw = match[2].toUpperCase();
			const value = isNumeric(question) ? raw : raw === "X" || raw === "-" ? undefined : raw;
			if (value !== undefined) answers[question.column] = value;
		}
		return { answers, count: Object.keys(answers).length, skipped };
	}
	// Sequence: one token per question, or a run of single letters.
	const flat = tokens.length === 1 && questions[startIndex] && !isNumeric(questions[startIndex]) ? tokens[0].split("") : tokens;
	let index = startIndex;
	for (const token of flat) {
		const question = questions[index];
		if (!question) break;
		index += 1;
		const raw = token.toUpperCase();
		if (raw === "-" || raw === "X" || raw === "_" || raw === ".") continue;
		if (!isNumeric(question)) {
			const numeric = /^\d$/.test(raw) && !question.options.includes(raw) ? question.options[Number(raw) - 1] : undefined;
			const value = numeric ?? raw;
			if (question.options.length && !splitOptions(value, question.options).every((option) => question.options.includes(option))) {
				skipped.push(question.column);
				continue;
			}
			answers[question.column] = value;
		} else {
			answers[question.column] = raw;
		}
	}
	return { answers, count: Object.keys(answers).length, skipped };
}

// ------------------------------------------------------------------ presets

export const MARK_PRESETS: Array<{ label: string; hint: string; marks: Marks }> = [
	{ label: "+1 / 0", hint: "One mark per correct answer, no negative marking", marks: { correct: 1, wrong: 0, blank: 0, multi: "wrong" } },
	{ label: "+4 / −1", hint: "JEE Main, NEET style", marks: { correct: 4, wrong: -1, blank: 0, multi: "wrong" } },
	{ label: "+3 / −1", hint: "Common for olympiads and CUET", marks: { correct: 3, wrong: -1, blank: 0, multi: "wrong" } },
	{ label: "+1 / −¼", hint: "Quarter mark deducted per wrong answer", marks: { correct: 1, wrong: -0.25, blank: 0, multi: "wrong" } },
	{ label: "+2 / −½", hint: "Half a mark deducted per wrong answer", marks: { correct: 2, wrong: -0.5, blank: 0, multi: "wrong" } },
];

export const PARTIAL_OPTIONS: Array<{ value: PartialMode; label: string; help: string }> = [
	{ value: "none", label: "Exact match only", help: "Multi-correct questions score only when every correct option, and nothing else, is marked." },
	{ value: "proportional", label: "Proportional", help: "Credit in proportion to correct options chosen; any wrong option gives the wrong-answer marks." },
	{ value: "proportional_penalty", label: "Proportional with penalty", help: "(correct chosen − wrong chosen) ÷ total correct × full marks, never below zero." },
	{ value: "jee_advanced", label: "JEE Advanced", help: "Full marks for all correct options, +3/+2/+1 for 3/2/1 correct with none wrong, otherwise the wrong-answer marks." },
	{ value: "per_option", label: "Per option", help: "Each correct option earns its share; each wrong option chosen adds its share of the wrong-answer marks." },
];

export const GRADE_PRESETS: Array<{ label: string; bands: GradeBand[] }> = [
	{
		label: "CBSE (A1–E)",
		bands: [
			{ min: 91, grade: "A1" },
			{ min: 81, grade: "A2" },
			{ min: 71, grade: "B1" },
			{ min: 61, grade: "B2" },
			{ min: 51, grade: "C1" },
			{ min: 41, grade: "C2" },
			{ min: 33, grade: "D" },
			{ min: 0, grade: "E" },
		],
	},
	{
		label: "A–F",
		bands: [
			{ min: 90, grade: "A" },
			{ min: 80, grade: "B" },
			{ min: 70, grade: "C" },
			{ min: 60, grade: "D" },
			{ min: 0, grade: "F" },
		],
	},
	{
		label: "Division",
		bands: [
			{ min: 75, grade: "Distinction" },
			{ min: 60, grade: "First" },
			{ min: 45, grade: "Second" },
			{ min: 33, grade: "Pass" },
			{ min: 0, grade: "Fail" },
		],
	},
];

export const RANK_METHODS: Array<{ value: EvalConfig["ranking"]["method"]; label: string; example: string }> = [
	{ value: "standard", label: "Standard", example: "1, 2, 2, 4" },
	{ value: "dense", label: "Dense", example: "1, 2, 2, 3" },
	{ value: "ordinal", label: "Ordinal", example: "1, 2, 3, 4" },
	{ value: "modified", label: "Modified", example: "1, 3, 3, 4" },
	{ value: "fractional", label: "Fractional", example: "1, 2.5, 2.5, 4" },
];

export const TIE_BREAKS: Array<{ value: string; label: string }> = [
	{ value: "fewerWrong", label: "Fewer wrong answers" },
	{ value: "moreCorrect", label: "More correct answers" },
	{ value: "lowerWrongToCorrect", label: "Lower wrong-to-correct ratio" },
	{ value: "id", label: "Student ID (stable order)" },
];

export const FLAG_TEXT: Record<string, { label: string; tone: "danger" | "warning" | "info" }> = {
	possible_miskey: { label: "Possible miskey", tone: "danger" },
	negative_discrimination: { label: "Negative discrimination", tone: "danger" },
	low_discrimination: { label: "Low discrimination", tone: "warning" },
	too_hard: { label: "Hard", tone: "warning" },
	too_easy: { label: "Easy", tone: "info" },
	nonfunctional_distractor: { label: "Unused option", tone: "info" },
	dropped: { label: "Dropped", tone: "info" },
	bonus: { label: "Bonus", tone: "info" },
	unkeyed: { label: "No key", tone: "warning" },
};

export const STUDENT_FLAG_TEXT: Record<string, string> = {
	absent: "Absent",
	default_set: "Set not marked (default used)",
	unknown_set: "Unknown set",
	review: "Sheet needs review",
	grace: "Grace marks",
};

// ------------------------------------------------------------------ helpers

export function setNames(config: EvalConfig): string[] {
	const names = Object.keys(config.sets);
	return names.length ? names : ["A"];
}

export function answeredCount(config: EvalConfig, setName: string): number {
	const answers = config.sets[setName]?.answers ?? {};
	return config.questions.filter((column) => answers[column] !== undefined && answers[column] !== "").length;
}

/** "1-25, 31" -> columns, using question labels (numbers) or raw column names. */
export function parseRange(text: string, questions: string[]): string[] {
	const byLabel = new Map(questions.map((column) => [questionLabel(column), column]));
	const order = new Map(questions.map((column, index) => [column, index]));
	const picked = new Set<string>();
	for (const part of text.split(/[,;\s]+/).filter(Boolean)) {
		const range = part.match(/^([A-Za-z]*\d+[A-Za-z]?)\s*[-–]\s*([A-Za-z]*\d+[A-Za-z]?)$/);
		if (range) {
			const from = byLabel.get(questionLabel(range[1])) ?? range[1];
			const to = byLabel.get(questionLabel(range[2])) ?? range[2];
			const a = order.get(from);
			const b = order.get(to);
			if (a === undefined || b === undefined) continue;
			for (let index = Math.min(a, b); index <= Math.max(a, b); index += 1) picked.add(questions[index]);
		} else {
			const column = byLabel.get(questionLabel(part)) ?? (order.has(part) ? part : undefined);
			if (column) picked.add(column);
		}
	}
	return questions.filter((column) => picked.has(column));
}

/** Compact range text for a list of columns: "1–25, 31". */
export function rangeText(columns: string[], questions: string[]): string {
	const order = new Map(questions.map((column, index) => [column, index]));
	const indices = columns.map((column) => order.get(column)).filter((index): index is number => index !== undefined).sort((a, b) => a - b);
	const parts: string[] = [];
	let start = -1;
	let previous = -1;
	const flush = () => {
		if (start < 0) return;
		const a = questionLabel(questions[start]);
		const b = questionLabel(questions[previous]);
		parts.push(start === previous ? a : `${a}–${b}`);
	};
	for (const index of indices) {
		if (start < 0) start = index;
		else if (index !== previous + 1) {
			flush();
			start = index;
		}
		previous = index;
	}
	flush();
	return parts.join(", ");
}

export function newSection(config: EvalConfig, name: string, questions: string[]): Section {
	return { name, questions, marks: null, partial: "none", attemptLimit: null, cap: null, floor: null };
}

export function sectionOf(config: EvalConfig, column: string): Section | undefined {
	return config.sections.find((section) => section.questions.includes(column));
}

export function marksFor(config: EvalConfig, column: string): Marks {
	return config.overrides[column]?.marks ?? sectionOf(config, column)?.marks ?? config.marks;
}

export function maxMarks(config: EvalConfig): number {
	let total = 0;
	for (const column of config.questions) {
		const override = config.overrides[column];
		if (override?.drop) continue;
		total += marksFor(config, column).correct * (override?.weight ?? 1);
	}
	return Math.round(total * 100) / 100;
}

export function formatMarks(value: number): string {
	if (!Number.isFinite(value)) return "-";
	const rounded = Math.round(value * 100) / 100;
	return rounded > 0 ? `+${rounded}` : String(rounded);
}

export function pct(value: number | null | undefined, digits = 0): string {
	if (value === null || value === undefined || !Number.isFinite(value)) return "-";
	return `${value.toFixed(digits)}%`;
}

export function num(value: number | null | undefined, digits = 1): string {
	if (value === null || value === undefined || !Number.isFinite(value)) return "-";
	const rounded = Number(value.toFixed(digits));
	return rounded.toLocaleString(undefined, { maximumFractionDigits: digits });
}
