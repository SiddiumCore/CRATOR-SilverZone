import type { BubbleField, FieldKind, FieldRole, TemplateDocument, Zone, ZoneKind } from "../api/platform";

export type Rect = [number, number, number, number];
export type ToolKind = "select" | "hand" | FieldKind | ZoneKind;

/** A field or zone on the sheet. */
export type ItemRef = { type: "field" | "zone"; id: string };
export const refKey = (ref: ItemRef): string => `${ref.type}:${ref.id}`;
export const sameRef = (a: ItemRef, b: ItemRef): boolean => a.type === b.type && a.id === b.id;

export const DIGITS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"];
export const LETTERS = Array.from({ length: 26 }, (_, index) => String.fromCharCode(65 + index));

export const VALUE_PRESETS: Array<{ label: string; values: string[] }> = [
	{ label: "A B C D", values: ["A", "B", "C", "D"] },
	{ label: "A B C D E", values: ["A", "B", "C", "D", "E"] },
	{ label: "1 2 3 4", values: ["1", "2", "3", "4"] },
	{ label: "0 to 9", values: DIGITS },
	{ label: "A to Z", values: LETTERS },
	{ label: "T F", values: ["T", "F"] },
	{ label: "Y N", values: ["Y", "N"] },
	{ label: "P Q R S T", values: ["P", "Q", "R", "S", "T"] },
	{ label: "1 to 5", values: ["1", "2", "3", "4", "5"] },
];

export const FIELD_TOOLS: Array<{ kind: FieldKind; label: string; hint: string; key: string }> = [
	{ kind: "mcq", label: "Questions", hint: "Multiple-choice block: one row per question, options across (A B C D). Drag a box around the bubbles.", key: "m" },
	{ kind: "id", label: "Roll / ID", hint: "Digit columns 0-9, one digit per column, joined into one number (roll, registration).", key: "r" },
	{ kind: "alpha", label: "Name grid", hint: "Letter columns A-Z, one letter per column, joined into a name.", key: "n" },
	{ kind: "date", label: "Date", hint: "Digit columns for DD MM YYYY, joined into one date.", key: "d" },
	{ kind: "choice", label: "Choice", hint: "One answer from custom options: gender, stream, paper type or set.", key: "c" },
	{ kind: "matrix", label: "Matrix", hint: "Matrix-match rows where several marks per row are allowed.", key: "x" },
	{ kind: "numeric", label: "Numeric", hint: "JEE-style numeric answer: digit columns joined into a number.", key: "u" },
	{ kind: "truefalse", label: "True / False", hint: "Two options (T F) per question.", key: "f" },
];

export const ZONE_TOOLS: Array<{ kind: ZoneKind; label: string; hint: string; key: string }> = [
	{ kind: "barcode", label: "Barcode", hint: "Area holding a barcode (Code 128, Code 39, EAN, ITF, Data Matrix, PDF417). Read on every sheet.", key: "b" },
	{ kind: "qr", label: "QR code", hint: "Area holding a QR code. Read on every sheet.", key: "q" },
	{ kind: "icr", label: "ICR boxes", hint: "Row of boxes with one handwritten character each (mobile number, date). Read offline.", key: "k" },
	{ kind: "handwriting", label: "Handwriting", hint: "Free handwriting (name, e-mail) read offline or with AI.", key: "w" },
	{ kind: "image", label: "Image crop", hint: "Save this area of every sheet as a picture (photo, signature).", key: "g" },
	// SilverZone (ADR-064): the details printed on the sheet, never read; a sheet written on there gets 1 in Correction.
	{ kind: "correction", label: "Correction window", hint: "Where the details are printed on the sheet (names, school, class, codes). Never read: a sheet a student wrote on there gets 1 in the Correction column.", key: "p" },
];

const KIND_DEFAULTS: Record<FieldKind, Partial<BubbleField>> = {
	mcq: { axis: "rows", values: ["A", "B", "C", "D"], role: "question", multi: false },
	truefalse: { axis: "rows", values: ["T", "F"], role: "question", multi: false },
	integer: { axis: "rows", values: DIGITS, role: "question", multi: false },
	matrix: { axis: "rows", values: ["P", "Q", "R", "S", "T"], role: "question", multi: true },
	numeric: { axis: "cols", values: DIGITS, role: "question", join: {} },
	id: { axis: "cols", values: DIGITS, role: "identity", join: {} },
	alpha: { axis: "cols", values: LETTERS, role: "info", join: { blank: " " } },
	date: { axis: "cols", values: DIGITS, role: "info", join: {} },
	choice: { axis: "rows", values: ["A", "B", "C", "D"], role: "info", multi: false },
	grid: { axis: "rows", values: ["A", "B", "C", "D"], role: "info", multi: false },
};

export function kindDefaults(kind: FieldKind): Partial<BubbleField> {
	return JSON.parse(JSON.stringify(KIND_DEFAULTS[kind] ?? KIND_DEFAULTS.grid));
}

export function newId(prefix: string): string {
	return `${prefix}_${Math.random().toString(16).slice(2, 8)}`;
}

export function fieldCount(field: BubbleField): number {
	return field.axis === "rows" ? field.rows : field.cols;
}

export function optionCount(field: BubbleField): number {
	return field.axis === "rows" ? field.cols : field.rows;
}

export function fieldBounds(field: BubbleField): Rect {
	const [x, y] = field.origin;
	const width = field.colGap * (field.cols - 1) + field.bubble[0];
	const height = field.rowGap * (field.rows - 1) + field.bubble[1];
	return [x, y, width, height];
}

export function valuesFor(field: BubbleField): string[][] {
	const count = fieldCount(field);
	const values = field.values;
	if (values.length && Array.isArray(values[0])) return values as string[][];
	return Array.from({ length: count }, () => values as string[]);
}

export function bubbleCentres(field: BubbleField): Array<{ x: number; y: number; r: [number, number] }> {
	const points: Array<{ x: number; y: number; r: [number, number] }> = [];
	const [ox, oy] = field.origin;
	const [bw, bh] = field.bubble;
	valuesFor(field).forEach((column, index) => {
		column.forEach((_value, position) => {
			const x = field.axis === "rows" ? ox + position * field.colGap : ox + index * field.colGap;
			const y = field.axis === "rows" ? oy + index * field.rowGap : oy + position * field.rowGap;
			points.push({ x: x + bw / 2, y: y + bh / 2, r: [bw / 2, bh / 2] });
		});
	});
	return points;
}

export function generateLabels(field: BubbleField): string[] {
	const count = fieldCount(field);
	const labels = field.labels;
	if (Array.isArray(labels)) return labels;
	const spec = labels ?? { prefix: "Q", start: 1 };
	const step = spec.step ?? 1;
	const pad = spec.pad ?? 0;
	return Array.from({ length: count }, (_, index) => {
		const number = String(spec.start + index * step);
		return `${spec.prefix ?? ""}${pad ? number.padStart(pad, "0") : number}${spec.suffix ?? ""}`;
	});
}

/** "1 column", "2 columns". */
export function plural(count: number, word: string): string {
	return `${count} ${word}${count === 1 ? "" : "s"}`;
}

export function fieldSummary(field: BubbleField): string {
	if (field.join) return `${field.join.column || field.name} · ${plural(fieldCount(field), "column")}`;
	const labels = generateLabels(field);
	if (labels.length === 1) return labels[0];
	return `${labels[0]} to ${labels[labels.length - 1]}`;
}

/**
 * Column names of a block whose answers are not joined and not questions
 * (src/drawer/bubbles.py): the field name for one answer, Name_1, Name_2 … for several.
 */
export function answerLabels(name: string, count: number): string[] {
	return count === 1 ? [name] : Array.from({ length: count }, (_, index) => `${name}_${index + 1}`);
}

/** The column names were made from the field name (see answerLabels), not typed by the user. */
function labelsFollowName(field: BubbleField): boolean {
	const labels = field.labels;
	if (!Array.isArray(labels) || !labels.length) return false;
	const made = answerLabels(field.name, labels.length);
	return labels.every((label, index) => label === made[index]);
}

/**
 * One column name per answer for a new answer count: names made from the field
 * name are made again; typed names are kept and new answers get free Name_n names.
 */
export function resizedLabels(field: BubbleField, count: number): string[] {
	const labels = Array.isArray(field.labels) ? field.labels : [];
	if (labels.length === count) return labels;
	if (!labels.length || labelsFollowName(field)) return answerLabels(field.name, count);
	const kept = labels.slice(0, count);
	const used = new Set(kept);
	let next = 1;
	while (kept.length < count) {
		let label = `${field.name}_${next++}`;
		while (used.has(label)) label = `${field.name}_${next++}`;
		used.add(label);
		kept.push(label);
	}
	return kept;
}

/**
 * Per-answer value lists (date formats, a numeric sign column) for a new number of
 * answers and bubbles: lists that still apply are kept, none is longer than the
 * bubbles of its answer, new answers get digits.
 */
function perAnswerValues(lists: string[][], count: number, options: number): string[][] {
	return Array.from({ length: count }, (_, index) => (lists[index] ?? DIGITS).slice(0, options));
}

/**
 * New rows and columns, with one value per bubble and one column name per
 * answer kept in step (the Rows / Columns boxes and Snap to bubbles).
 */
export function gridPatch(field: BubbleField, rows: number, cols: number): Partial<BubbleField> {
	const patch: Partial<BubbleField> = { rows, cols };
	const options = field.axis === "rows" ? cols : rows;
	const count = field.axis === "rows" ? rows : cols;
	if (field.values.length > 0 && Array.isArray(field.values[0])) {
		patch.values = perAnswerValues(field.values as string[][], count, options);
	} else {
		const shared = field.values as string[];
		if (shared.length !== options) {
			const preset = VALUE_PRESETS.find((item) => item.values.length === options && item.values[0] === shared[0]);
			patch.values = preset ? preset.values : Array.from({ length: options }, (_, index) => shared[index] ?? String.fromCharCode(65 + index));
		}
	}
	if (Array.isArray(field.labels)) patch.labels = resizedLabels(field, count);
	return patch;
}

/**
 * "Each answer is a" row or column: the numbers of answers and bubbles swap, so
 * the values and column names follow (as gridPatch does for new rows and columns).
 */
export function axisPatch(field: BubbleField, axis: BubbleField["axis"]): Partial<BubbleField> {
	const patch: Partial<BubbleField> = { axis };
	const options = axis === "rows" ? field.cols : field.rows;
	const count = axis === "rows" ? field.rows : field.cols;
	if (field.values.length > 0 && Array.isArray(field.values[0])) {
		patch.values = perAnswerValues(field.values as string[][], count, options);
	} else {
		const shared = field.values as string[];
		patch.values = shared.slice(0, options).concat(Array.from({ length: Math.max(0, options - shared.length) }, (_, index) => String(index + shared.length + 1)));
	}
	if (Array.isArray(field.labels)) patch.labels = resizedLabels(field, count);
	return patch;
}

/** Output columns a field writes: its column names, or the one joined column. */
export function fieldColumns(field: BubbleField): string[] {
	return field.join ? [field.join.column || field.name] : generateLabels(field);
}

/** Names of the template's fields and zones, lower case (for clash checks). */
export function usedNames(fields: BubbleField[], zones: Zone[]): Set<string> {
	return new Set([...fields.map((field) => field.name.toLowerCase()), ...zones.map((zone) => zone.name.toLowerCase())]);
}

/** Output columns the template's fields and zones write, lower case (src/generic/fields.py output_columns). */
export function usedColumns(fields: BubbleField[], zones: Zone[]): Set<string> {
	const columns = new Set<string>();
	for (const field of fields) for (const column of fieldColumns(field)) columns.add(column.toLowerCase());
	for (const zone of zones) {
		for (const column of itemColumns({ zone })) columns.add(column.toLowerCase());
	}
	return columns;
}

/** A column name made from the field name: the name itself (one answer) or Name_1, Name_2 … */
function madeFromName(label: string, name: string): boolean {
	return label === name || (label.startsWith(`${name}_`) && /^\d+$/.test(label.slice(name.length + 1)));
}

/**
 * What changes when the user types a new field name. A joined column takes the
 * name. Column names made from the old name follow the new one: Gender_1,
 * Gender_2 … (or Gender for one answer) when every column was made from it, else
 * each keeps its number; typed column names are kept. A column name that ``taken``
 * (the other fields' and zones' columns, lower case) or this field already uses
 * gets the next free Name_n instead, so no output column repeats.
 */
export function renamePatch(field: BubbleField, name: string, taken: Set<string>): Partial<BubbleField> {
	if (field.join) return { name, join: { ...field.join, column: name } };
	const labels = field.labels;
	if (!Array.isArray(labels) || !labels.length) return { name };
	const old = field.name;
	const derived = labels.map((label) => madeFromName(label, old));
	const made = answerLabels(name, labels.length);
	const used = new Set(labels.filter((_, index) => !derived[index]).map((label) => label.toLowerCase()));
	const free = (label: string) => !taken.has(label.toLowerCase()) && !used.has(label.toLowerCase());
	const all = derived.every(Boolean);
	const next = labels.map((label, index) => {
		if (!derived[index]) return label;
		let fresh = all ? made[index] : label === old ? name : `${name}${label.slice(old.length)}`;
		for (let counter = 1; !free(fresh); counter += 1) fresh = `${name}_${counter}`;
		used.add(fresh.toLowerCase());
		return fresh;
	});
	return { name, labels: next };
}

/** The field under another name; a joined column or column names made from the old name follow it. */
function renamedField(field: BubbleField, name: string): BubbleField {
	const next: BubbleField = { ...field, name };
	if (field.join?.column && field.join.column === field.name) next.join = { ...field.join, column: name };
	if (labelsFollowName(field)) next.labels = answerLabels(name, (field.labels as string[]).length);
	return next;
}

/**
 * The field with a name no other field or zone uses ("Choice", then "Choice 2",
 * "Choice 3" …). Columns made from the name must be free too, so a new block
 * never repeats an output column.
 */
export function withUniqueName(field: BubbleField, names: Set<string>, columns: Set<string>): BubbleField {
	const fromName = (item: BubbleField) => (item.join ? (!item.join.column || item.join.column === item.name ? [item.name] : []) : labelsFollowName(item) ? (item.labels as string[]) : []);
	const free = (item: BubbleField) => !names.has(item.name.toLowerCase()) && !fromName(item).some((column) => columns.has(column.toLowerCase()));
	if (free(field)) return field;
	// "Choice 2" counts on from "Choice"; a question number is part of the name.
	const base = /^Questions? \d/.test(field.name) ? field.name : field.name.replace(/\s+\d+$/, "") || field.name;
	for (let counter = 2; ; counter += 1) {
		const candidate = renamedField(field, `${base} ${counter}`);
		if (free(candidate)) return candidate;
	}
}

/** Scale a grid so its bounding box matches `rect` (rows/cols/bubble size kept). */
export function fitFieldToRect(field: BubbleField, rect: Rect): BubbleField {
	const [x, y, w, h] = rect;
	const [bw, bh] = field.bubble;
	const colGap = field.cols > 1 ? Math.max(1, (w - bw) / (field.cols - 1)) : field.colGap;
	const rowGap = field.rows > 1 ? Math.max(1, (h - bh) / (field.rows - 1)) : field.rowGap;
	return { ...field, origin: [Math.round(x), Math.round(y)], colGap: round3(colGap), rowGap: round3(rowGap) };
}

/** A linked width and height: side ``index`` set to ``value``, the other scaled by the same factor and kept within
 *  ``min``-``max`` (the link keeps the proportion; owner, 1 November 2026). */
export function linkedSize(size: readonly [number, number], index: 0 | 1, value: number, min = 1, max = Infinity): [number, number] {
	const next: [number, number] = [size[0], size[1]];
	next[index] = value;
	if (size[index] > 0) next[1 - index] = Math.min(max, Math.max(min, Math.round((size[1 - index] * value) / size[index])));
	return next;
}

export function round3(value: number): number {
	return Math.round(value * 1000) / 1000;
}

export function clampRect(rect: Rect, page: [number, number]): Rect {
	let [x, y, w, h] = rect;
	w = Math.max(4, Math.min(w, page[0]));
	h = Math.max(4, Math.min(h, page[1]));
	x = Math.max(0, Math.min(x, page[0] - w - 1));
	y = Math.max(0, Math.min(y, page[1] - h - 1));
	return [Math.round(x), Math.round(y), Math.round(w), Math.round(h)];
}

/** How far zones may extend beyond the marker frame (src/generic/fields.py ZONE_MARGIN). */
export const ZONE_MARGIN = 0.5;

/**
 * Where zones may be placed: the marker frame, extended to the part of the
 * scan shown around it (``imageRect``), never beyond ZONE_MARGIN. Bubble fields
 * always stay inside the frame (the OMR engine reads them in that frame).
 */
export function zoneLimits(page: [number, number], imageRect?: Rect | null): Rect {
	const mx = page[0] * ZONE_MARGIN;
	const my = page[1] * ZONE_MARGIN;
	let x0 = 0;
	let y0 = 0;
	let x1 = page[0];
	let y1 = page[1];
	if (imageRect) {
		x0 = Math.max(-mx, Math.min(0, imageRect[0]));
		y0 = Math.max(-my, Math.min(0, imageRect[1]));
		x1 = Math.min(page[0] + mx, Math.max(page[0], imageRect[0] + imageRect[2]));
		y1 = Math.min(page[1] + my, Math.max(page[1], imageRect[1] + imageRect[3]));
	}
	return [x0, y0, x1 - x0, y1 - y0];
}

/** Keep a rectangle inside ``limits`` (shrinks it only when it is larger). */
export function clampInto(rect: Rect, limits: Rect): Rect {
	let [x, y, w, h] = rect;
	const [lx, ly, lw, lh] = limits;
	w = Math.max(4, Math.min(w, lw));
	h = Math.max(4, Math.min(h, lh));
	x = Math.max(lx, Math.min(x, lx + lw - w - 1));
	y = Math.max(ly, Math.min(y, ly + lh - h - 1));
	return [Math.round(x), Math.round(y), Math.round(w), Math.round(h)];
}

export function normalizeRect(a: [number, number], b: [number, number]): Rect {
	const x = Math.min(a[0], b[0]);
	const y = Math.min(a[1], b[1]);
	return [x, y, Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])];
}

/** Highest question number used by existing MCQ-like fields (for auto numbering). */
export function nextQuestionNumber(fields: BubbleField[]): number {
	let highest = 0;
	for (const field of fields) {
		if (field.role !== "question" || field.join) continue;
		for (const label of generateLabels(field)) {
			const match = label.match(/(\d+)\D*$/);
			if (match) highest = Math.max(highest, Number(match[1]));
		}
	}
	return highest + 1;
}

/** Reading order: top-to-bottom, then left-to-right (rows grouped by 40% height overlap). */
export function readingOrder<T>(items: T[], rectOf: (item: T) => Rect): T[] {
	return [...items].sort((a, b) => {
		const [ax, ay, , ah] = rectOf(a);
		const [bx, by, , bh] = rectOf(b);
		const sameRow = Math.abs(ay - by) < Math.min(ah, bh) * 0.6;
		if (sameRow) return ax - bx;
		return ay - by;
	});
}

/**
 * The drawer's Layers list (owner, 1 November 2026): in the order arranged by dragging (``layerOrder``,
 * item ids) with items not in it after them in page order, or all in page order. The result columns
 * follow it (src/generic/fields.py layer_order, the same rule).
 */
export function layerSequence<T>(items: T[], idOf: (item: T) => string, rectOf: (item: T) => Rect, order?: string[]): T[] {
	if (!order?.length) return readingOrder(items, rectOf);
	const byId = new Map(items.map((item) => [idOf(item), item]));
	const listed = [...new Set(order)].filter((id) => byId.has(id)).map((id) => byId.get(id) as T);
	const seen = new Set(listed);
	return [...listed, ...readingOrder(items.filter((item) => !seen.has(item)), rectOf)];
}

/** ``keys`` (in their list order) moved to ``index`` of the list as it was before the move. */
export function movedKeys(keys: string[], moving: Set<string>, index: number): string[] {
	const kept = keys.filter((key) => !moving.has(key));
	const at = keys.slice(0, index).filter((key) => !moving.has(key)).length;
	return [...kept.slice(0, at), ...keys.filter((key) => moving.has(key)), ...kept.slice(at)];
}

/** A correction window's corrected-value columns (src/generic/fields.py window_value_columns). */
export function windowValueColumns(zone: Zone): string[] {
	const found: string[] = [];
	for (const box of zone.printBoxes ?? []) if (box.column && !found.includes(box.column)) found.push(box.column);
	return found;
}

/** The columns one item writes to the result files (src/generic/fields.py zone_columns, engine labels or the joined column). */
export function itemColumns(item: { field: BubbleField } | { zone: Zone }): string[] {
	if ("zone" in item) {
		// The correction window reads no value (ADR-064); its print boxes may name the columns of AI's corrected values
		// (ADR-068), each once, in the boxes' order.
		if (item.zone.kind === "correction") return windowValueColumns(item.zone);
		return item.zone.kind === "handwriting" && item.zone.outputs?.length ? item.zone.outputs.map((output) => output.name) : [item.zone.name];
	}
	return fieldColumns(item.field);
}

/** A column the template writes and what writes it (``zoneId`` for a zone's). */
export interface ColumnWriter {
	column: string;
	owner: string;
	zoneId?: string;
}

/**
 * Every column the template's fields, groups and zones write, each with what writes it, before the saved order
 * (``columns``) merges a name written twice (src/generic/fields.py _column_writers): a corrected value's column must be
 * none of the others' (WP-REL's review of 2.6.0).
 */
export function columnWriters(meta: Pick<TemplateDocument["crator"], "fields" | "zones" | "groups">): ColumnWriter[] {
	const grouped = new Set((meta.groups ?? []).flatMap((group) => group.labels));
	const writers: ColumnWriter[] = [];
	for (const field of meta.fields ?? []) {
		if (field.join) writers.push({ column: fieldColumns(field)[0], owner: field.name });
		else for (const label of generateLabels(field)) if (!grouped.has(label)) writers.push({ column: label, owner: field.name });
	}
	for (const group of meta.groups ?? []) writers.push({ column: group.column, owner: group.column });
	for (const zone of meta.zones ?? []) for (const column of itemColumns({ zone })) writers.push({ column, owner: zone.name, zoneId: zone.id });
	return writers;
}

/**
 * The columns a change renamed: for each block or zone (by its id) with as many columns before and after, each
 * column whose name changed, old -> new. Owner, 11 November 2026: his columns renamed to "..._Printed" moved after
 * Q50 in the result files, because the column order saved for the template still named them the old way.
 */
export function renamedColumns(before: TemplateDocument["crator"], after: TemplateDocument["crator"]): Map<string, string> {
	const byId = (meta: TemplateDocument["crator"]) => {
		const map = new Map<string, string[]>();
		for (const field of meta.fields ?? []) map.set(`field:${field.id}`, itemColumns({ field }));
		for (const zone of meta.zones ?? []) map.set(`zone:${zone.id}`, itemColumns({ zone }));
		return map;
	};
	const old = byId(before);
	const now = byId(after);
	const renamed = new Map<string, string>();
	for (const [id, names] of old) {
		const next = now.get(id);
		if (!next || next.length !== names.length) continue;
		names.forEach((name, index) => {
			if (name !== next[index]) renamed.set(name, next[index]);
		});
	}
	return renamed;
}

/** ``meta`` with ``renamed`` columns (``renamedColumns``) carried into its saved column order, layout, titles and the
 * columns it leaves out of the result files. */
export function withRenamedColumns(meta: TemplateDocument["crator"], renamed: Map<string, string>): TemplateDocument["crator"] {
	if (!renamed.size) return meta;
	const rename = (name: string) => renamed.get(name) ?? name;
	const next: TemplateDocument["crator"] = { ...meta };
	if (meta.columns?.length) next.columns = meta.columns.map(rename);
	if (meta.resultLayout?.length) next.resultLayout = meta.resultLayout.map((item) => (typeof item === "string" ? rename(item) : item));
	if (meta.resultTitles?.columns) {
		next.resultTitles = { ...meta.resultTitles, columns: Object.fromEntries(Object.entries(meta.resultTitles.columns).map(([name, title]) => [rename(name), title])) };
	}
	// A column left out of the result files stays out under its new name (owner, 14 November 2026).
	if (meta.resultHidden?.columns?.length) next.resultHidden = { ...meta.resultHidden, columns: meta.resultHidden.columns.map(rename) };
	return next;
}

/**
 * The template's columns in the result files, in order (src/generic/fields.py output_columns): each
 * layer's columns in the Layers order, a group's column where its first block is, or the order saved
 * on the Results screen (``columns``) with any column it does not name after it.
 */
export function resultColumns(meta: TemplateDocument["crator"], layers: Array<{ field: BubbleField } | { zone: Zone }>): Array<{ item: number; column: string }> {
	const grouped = new Map<string, string>();
	for (const group of meta.groups ?? []) for (const label of group.labels) grouped.set(label, group.column);
	const placed = new Set<string>();
	const natural: Array<{ item: number; column: string }> = [];
	layers.forEach((layer, item) => {
		if ("zone" in layer || layer.field.join) {
			for (const column of itemColumns(layer)) natural.push({ item, column });
			return;
		}
		for (const label of generateLabels(layer.field)) {
			const column = grouped.get(label);
			if (column === undefined) natural.push({ item, column: label });
			else if (!placed.has(column)) {
				placed.add(column);
				natural.push({ item, column });
			}
		}
	});
	for (const group of meta.groups ?? []) if (!placed.has(group.column)) natural.push({ item: -1, column: group.column });
	if (!meta.columns?.length) return natural;
	const byColumn = new Map(natural.map((entry) => [entry.column, entry]));
	const ordered = meta.columns.filter((column) => byColumn.has(column)).map((column) => byColumn.get(column) as { item: number; column: string });
	const named = new Set(ordered.map((entry) => entry.column));
	return [...ordered, ...natural.filter((entry) => !named.has(entry.column))];
}

/**
 * Items that may overlap anything: an image crop saves a picture of an area, and a handwriting box may cover
 * other print (owner, 1 November 2026). Any other two items must not overlap, or the same bubbles or code
 * would be read twice, or the wrong ink read. Touching edges (as smart guides leave them) do not overlap.
 */
export const OVERLAP_FREE: ReadonlySet<string> = new Set(["image", "handwriting", "correction"]);
const OVERLAP_SLACK = 1;

/** Overlapping pairs of items that must not overlap, keyed "a|b" (item keys, sorted), with their names. */
export function overlaps(meta: TemplateDocument["crator"]): Map<string, [string, string]> {
	const items = [
		...meta.fields.map((field) => ({ key: `field:${field.id}`, name: field.name, rect: fieldBounds(field) })),
		...meta.zones.filter((zone) => !OVERLAP_FREE.has(zone.kind)).map((zone) => ({ key: `zone:${zone.id}`, name: zone.name, rect: zone.rect as Rect })),
	];
	const pairs = new Map<string, [string, string]>();
	for (let i = 0; i < items.length; i += 1) {
		for (let j = i + 1; j < items.length; j += 1) {
			const [a, b] = [items[i], items[j]];
			const across = Math.min(a.rect[0] + a.rect[2], b.rect[0] + b.rect[2]) - Math.max(a.rect[0], b.rect[0]);
			const down = Math.min(a.rect[1] + a.rect[3], b.rect[1] + b.rect[3]) - Math.max(a.rect[1], b.rect[1]);
			if (across > OVERLAP_SLACK && down > OVERLAP_SLACK) pairs.set([a.key, b.key].sort().join("|"), [a.name, b.name]);
		}
	}
	return pairs;
}

/** The first overlap ``after`` has that ``before`` did not (a pasted copy may start on its original), or null. */
export function newOverlap(before: TemplateDocument["crator"], after: TemplateDocument["crator"]): [string, string] | null {
	const old = overlaps(before);
	for (const [key, names] of overlaps(after)) if (!old.has(key)) return names;
	return null;
}

const ZONE_PREFIX: Record<ZoneKind, string> = { barcode: "barcode", qr: "qr", icr: "icr", handwriting: "handwriting", image: "image", correction: "correction" };

/** The boxes inside a zone, drawn on the sheet and kept inside it: a handwriting box's values with their own box, or
 * a correction window's print boxes (ADR-064). */
export function innerBoxes(zone: Zone): Array<{ name: string; rect: [number, number, number, number] }> {
	if (zone.kind === "correction") return zone.printBoxes ?? [];
	if (zone.kind !== "handwriting") return [];
	return (zone.outputs ?? []).filter((output) => output.rect).map((output) => ({ name: output.name, rect: output.rect! }));
}

/** ``zone`` with its inner boxes (``innerBoxes``) moved by (dx, dy); {} when it has none. */
export function movedInnerBoxes(zone: Zone, dx: number, dy: number): Partial<Zone> {
	const move = (rect: [number, number, number, number]): [number, number, number, number] => [rect[0] + dx, rect[1] + dy, rect[2], rect[3]];
	if (zone.kind === "correction") return zone.printBoxes?.length ? { printBoxes: zone.printBoxes.map((box) => ({ ...box, rect: move(box.rect) })) } : {};
	if (!zone.outputs?.some((output) => output.rect)) return {};
	return { outputs: zone.outputs.map((output) => (output.rect ? { ...output, rect: move(output.rect) } : output)) };
}

/** Zones that still carry an automatic name are renamed barcode_1, barcode_2 ... by screen position. */
export function renameAutoZones(zones: Zone[]): Zone[] {
	const result = zones.map((zone) => ({ ...zone }));
	for (const kind of Object.keys(ZONE_PREFIX) as ZoneKind[]) {
		const ofKind = readingOrder(
			result.filter((zone) => zone.kind === kind),
			(zone) => zone.rect,
		);
		const taken = new Set(ofKind.filter((zone) => !(zone as Zone & { autoName?: boolean }).autoName).map((zone) => zone.name));
		let counter = 1;
		for (const zone of ofKind) {
			if (!(zone as Zone & { autoName?: boolean }).autoName) continue;
			let name = `${ZONE_PREFIX[kind]}_${counter}`;
			while (taken.has(name)) {
				counter += 1;
				name = `${ZONE_PREFIX[kind]}_${counter}`;
			}
			zone.name = name;
			if (zone.kind === "handwriting" && (zone.outputs?.length ?? 0) <= 1) zone.outputs = [{ name, hint: zone.outputs?.[0]?.hint ?? "" }];
			taken.add(name);
			counter += 1;
		}
	}
	return result;
}

export function blankDocument(pageDimensions: [number, number], options: { markerRatio?: number | null; processing?: { width: number; height: number }; name?: string } = {}): TemplateDocument {
	return {
		pageDimensions,
		bubbleDimensions: [30, 30],
		fieldBlocks: {},
		preProcessors: options.markerRatio
			? [{ name: "CropOnMarkers", options: { relativePath: "omr_marker.jpg", sheetToMarkerWidthRatio: Math.round(options.markerRatio * 100) / 100 } }]
			: [],
		emptyValue: "",
		crator: {
			schema: 2,
			name: options.name ?? "New template",
			description: "",
			source: "drawer",
			validation: "standard",
			processing: options.processing,
			fields: [],
			zones: [],
			reference: "reference.jpg",
		},
	};
}

export function roleLabel(role: FieldRole | undefined): string {
	return { question: "Question", identity: "Student ID", set: "Answer-key set", info: "Information" }[role ?? "info"];
}
