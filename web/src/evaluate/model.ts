import type { AnswerValue, EvalConfig, GradeBand, KeySet, Marks, Override, PartialMode, QuestionMeta, Section } from "../api/evaluate";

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

/** Server syntax for one numeric alternative: "2.5", "2.5 +- 0.1", "2.4..2.6". */
function numericText(item: unknown): string {
	if (item === null || item === undefined) return "";
	if (typeof item === "number" || typeof item === "string") return String(item);
	if (typeof item === "object" && "range" in (item as object)) {
		const range = (item as { range: [number, number] }).range;
		return `${range[0]}..${range[1]}`;
	}
	if (typeof item === "object" && "value" in (item as object)) {
		const entry = item as { value: number; tol?: number };
		return entry.tol ? `${entry.value} +- ${entry.tol}` : String(entry.value);
	}
	return String(item);
}

export function readNumericAnswer(value: AnswerValue | undefined): NumericAnswer {
	if (value === undefined || value === null || value === "") return { value: "", tol: "" };
	if (typeof value === "number") return { value: String(value), tol: "" };
	if (typeof value === "string") return { value, tol: "" };
	if (Array.isArray(value)) return { value: value.map(numericText).join(" | "), tol: "" };
	if ("value" in value) return { value: String(value.value), tol: value.tol ? String(value.tol) : "" };
	return { value: numericText(value), tol: "" };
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
	const byNumber = new Map<string, QuestionMeta>();
	for (const question of questions) byNumber.set(questionLabel(question.column), question);

	/** One answer for one question: option letters (or option numbers 1-n), or a numeric value. */
	const accept = (question: QuestionMeta, raw: string): AnswerValue | null | undefined => {
		const upper = raw.toUpperCase();
		if (upper === "-" || upper === "X" || upper === "_" || upper === ".") return undefined; // skip
		if (isNumeric(question)) return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(raw) ? raw : null;
		const options = question.options;
		const byIndex = /^\d$/.test(upper) && !options.includes(upper) ? options[Number(upper) - 1] : undefined;
		const value = (byIndex ?? upper).replace(/[[\]+,]/g, "");
		const parts = splitOptions(value, options);
		if (!value || (options.length && !parts.every((option) => options.includes(option)))) return null;
		return value;
	};
	const record = (question: QuestionMeta, raw: string) => {
		const value = accept(question, raw);
		if (value === null) skipped.push(`${questionLabel(question.column)} (${raw})`);
		else if (value !== undefined) answers[question.column] = value;
	};

	// Numbered entry only when numbers are followed by an answer: "1-C 2-A", "1.C", "1) B", "Q3 D".
	const pairs = [...trimmed.matchAll(/(?:^|[\s,;])Q?(\d+)\s*[).:=\-]?\s*(\[[A-Za-z+]+\]|[A-Za-z]+(?:\+[A-Za-z]+)*|[+-]?\d*\.\d+|[+-]?\d+)(?=$|[\s,;])/gi)];
	const letterPairs = pairs.filter((match) => /[A-Za-z]/.test(match[2]));
	if (letterPairs.length >= 2 || (pairs.length >= 2 && /\d\s*[).:=\-]/.test(trimmed))) {
		for (const match of pairs) {
			const question = byNumber.get(match[1]);
			if (!question) {
				skipped.push(`#${match[1]}`);
				continue;
			}
			record(question, match[2]);
		}
		return { answers, count: Object.keys(answers).length, skipped };
	}

	// Sequence entry. A group of option letters ("CABDA BDCCA") is one letter per
	// question; write multi-correct answers as [AC] or A+C.
	// Digit groups ("1234") are option numbers only when no numeric question follows.
	const optionsOnly = questions.slice(startIndex).every((question) => !isNumeric(question));
	const tokens: string[] = [];
	for (const group of trimmed.split(/[\s,;]+/).filter(Boolean)) {
		if (/^\[[^\]]+\]$/.test(group) || group.includes("+") || /^[+-]?\d*\.\d+$/.test(group) || group.length === 1) tokens.push(group);
		else if (/^[A-Za-z]+$/.test(group) || (optionsOnly && /^\d+$/.test(group))) tokens.push(...group.split(""));
		else tokens.push(group);
	}
	let index = startIndex;
	for (const token of tokens) {
		const question = questions[index];
		if (!question) break;
		index += 1;
		record(question, token);
	}
	return { answers, count: Object.keys(answers).length, skipped };
}

// ----------------------------------------------------------------- scoring

/** A question is scored in exactly one of these ways. */
export type ScoringMode = "key" | "any" | "bonus-all" | "bonus-attempted" | "drop";

export const SCORING_CHOICES: Array<{ mode: ScoringMode; label: string; help: string }> = [
	{ mode: "key", label: "Use the key", help: "Score this question with its answer key." },
	{ mode: "any", label: "Any answer is correct", help: "Every marked answer gets full marks in this set; a blank gets the blank marks." },
	{ mode: "bonus-all", label: "Bonus: full marks for everyone", help: "Everyone gets full marks, even with no answer. Applies to every set." },
	{ mode: "bonus-attempted", label: "Bonus: full marks if attempted", help: "Anyone who marked an answer gets full marks. Applies to every set." },
	{ mode: "drop", label: "Drop question (not scored)", help: "Not scored and left out of the maximum marks. Applies to every set." },
];

/**
 * The scoring that applies to a question in one set. The engine applies drop
 * first, then bonus, then the key ("*" = any answer is correct), so a
 * conflicting older config shows what is actually scored.
 */
export function scoringMode(override: Override | undefined, value: AnswerValue | undefined): ScoringMode {
	if (override?.drop) return "drop";
	if (override?.bonus === "all") return "bonus-all";
	if (override?.bonus === "attempted") return "bonus-attempted";
	return value === "*" ? "any" : "key";
}

/** The column that holds a master question in a set, as the engine maps it. */
function setColumnFor(set: KeySet, master: string): string | null {
	const map = set.map ?? {};
	const mapped = Object.keys(map).find((column) => map[column] === master);
	if (mapped !== undefined) return mapped;
	return master in map ? null : master;
}

/**
 * Make `mode` the only scoring choice of a question. Bonus and drop apply to
 * every set, so they also remove an "any answer is correct" key ("*") from
 * every set (except where it is the set's only answer, see onlyAnswerSets) and
 * clear each other. "Any answer" sets this set's key to "*" and clears bonus
 * and drop. "Use the key" clears bonus and drop and removes this set's "*"
 * (the question stays unkeyed until its option is clicked). Weight and own
 * marks are kept. Without `activeSet`, "any" and "key" leave the keys as they are.
 */
export function applyScoringMode(config: EvalConfig, column: string, mode: ScoringMode, activeSet?: string): EvalConfig {
	const overrides = { ...config.overrides };
	const next: Override = { ...(overrides[column] ?? {}), drop: mode === "drop", bonus: mode === "bonus-all" ? "all" : mode === "bonus-attempted" ? "attempted" : null };
	const ownMarks = Boolean(next.marks && Object.keys(next.marks).length);
	if (!ownMarks && !next.bonus && !next.drop && (next.weight ?? 1) === 1) delete overrides[column];
	else overrides[column] = next;
	const sets = { ...config.sets };
	const withoutAny = (name: string, key: string) => {
		const set = sets[name];
		if (set.answers[key] !== "*") return;
		const answers = { ...set.answers };
		delete answers[key];
		sets[name] = { ...set, answers };
	};
	if (mode === "drop" || mode === "bonus-all" || mode === "bonus-attempted") {
		const keep = new Set(onlyAnswerSets(config, column));
		for (const name of Object.keys(sets)) {
			const key = setColumnFor(sets[name], column);
			if (key !== null && !keep.has(name)) withoutAny(name, key);
		}
	} else if (activeSet !== undefined && mode === "any") {
		const set = sets[activeSet] ?? { answers: {}, map: {} };
		sets[activeSet] = { ...set, answers: { ...set.answers, [column]: "*" } };
	} else if (activeSet !== undefined && sets[activeSet]) {
		withoutAny(activeSet, column);
	}
	return { ...config, overrides, sets };
}

/**
 * Sets whose ONLY answer is this question's "any answer is correct" key ("*").
 * Making the question a bonus or dropping it keeps that key, as the agent
 * does: removing it would leave the set without answers, and its sheets would
 * then be reported as an unknown set and not scored. It has no effect while
 * the question is a bonus or dropped.
 */
export function onlyAnswerSets(config: EvalConfig, column: string): string[] {
	return Object.keys(config.sets).filter((name) => {
		const set = config.sets[name];
		const key = setColumnFor(set, column);
		return key !== null && set.answers[key] === "*" && Object.keys(set.answers).length === 1;
	});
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
	// "id" (kept for saved settings) orders by the scan's file name: always the same order.
	{ value: "id", label: "File name (stable order)" },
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
	default_set: "Set unreadable or not marked (default set used)",
	unknown_set: "Unknown or unkeyed set (not scored)",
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

/** A question needs no key: it is a bonus or dropped (in every set). */
export const needsNoKey = (config: EvalConfig, column: string) => Boolean(config.overrides[column]?.drop || config.overrides[column]?.bonus);

/** Questions that are settled in a set: keyed, bonus or dropped. */
export function settledCount(config: EvalConfig, setName: string): number {
	const answers = config.sets[setName]?.answers ?? {};
	return config.questions.filter((column) => (answers[column] !== undefined && answers[column] !== "") || needsNoKey(config, column)).length;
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
	return { name, questions, marks: null, ownMarks: false, partial: "none", attemptLimit: null, cap: null, floor: null };
}

export function sectionOf(config: EvalConfig, column: string): Section | undefined {
	return config.sections.find((section) => section.questions.includes(column));
}

/** True when a marks object is a real set of marks (not null and not {}). */
export function hasMarks(marks: Partial<Marks> | null | undefined): marks is Marks {
	return Boolean(marks && typeof marks.correct === "number");
}

/** Whether a section uses its own marks (vs the default marks). */
export function sectionOwnMarks(section: Section): boolean {
	return section.ownMarks ?? hasMarks(section.marks);
}

export function marksFor(config: EvalConfig, column: string): Marks {
	const section = sectionOf(config, column);
	const base = section && sectionOwnMarks(section) && hasMarks(section.marks) ? section.marks : config.marks;
	const own = config.overrides[column]?.marks;
	return own && Object.keys(own).length ? { ...base, ...own } : base;
}

function questionMax(config: EvalConfig, column: string): number {
	const override = config.overrides[column];
	if (override?.drop) return 0;
	// Unkeyed in every set (and no bonus) -> not scored, not in the maximum.
	const keyed = override?.bonus || Object.values(config.sets).some((set) => set.answers[column] !== undefined && set.answers[column] !== "");
	if (!keyed) return 0;
	return Math.max(0, marksFor(config, column).correct * (override?.weight ?? 1));
}

/** Highest possible total: attempt limits count only the best questions, caps apply. */
export function maxMarks(config: EvalConfig): number {
	const placed = new Set<string>();
	let total = 0;
	for (const section of config.sections) {
		const values = section.questions.map((column) => (placed.add(column), questionMax(config, column))).sort((a, b) => b - a);
		let subtotal = (section.attemptLimit ? values.slice(0, section.attemptLimit) : values).reduce((sum, value) => sum + value, 0);
		if (section.cap !== null && section.cap !== undefined) subtotal = Math.min(subtotal, section.cap);
		total += subtotal;
	}
	for (const column of config.questions) if (!placed.has(column)) total += questionMax(config, column);
	if (config.totals.cap !== null && config.totals.cap !== undefined) total = Math.min(total, config.totals.cap);
	return Math.round(total * 100) / 100;
}

export function sectionMax(config: EvalConfig, section: Section): number {
	const values = section.questions.map((column) => questionMax(config, column)).sort((a, b) => b - a);
	const subtotal = (section.attemptLimit ? values.slice(0, section.attemptLimit) : values).reduce((sum, value) => sum + value, 0);
	return Math.round((section.cap !== null && section.cap !== undefined ? Math.min(subtotal, section.cap) : subtotal) * 100) / 100;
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

/**
 * A share in percent that is never rounded to 0% or 100% unless it is exactly
 * that: 249 of 250 passed is "99.6%" (digits 1) or ">99%" (digits 0), never "100%".
 */
export function sharePct(value: number | null | undefined, digits = 0): string {
	if (value === null || value === undefined || !Number.isFinite(value)) return "-";
	const step = Math.pow(10, -digits);
	if (value > 0 && value < step) return `<${step.toFixed(digits)}%`;
	if (value < 100 && value > 100 - step) return `>${(100 - step).toFixed(digits)}%`;
	return `${value.toFixed(digits)}%`;
}

export function num(value: number | null | undefined, digits = 1): string {
	if (value === null || value === undefined || !Number.isFinite(value)) return "-";
	const rounded = Number(value.toFixed(digits));
	return rounded.toLocaleString(undefined, { maximumFractionDigits: digits });
}
