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
	{ kind: "handwriting", label: "Handwriting", hint: "Free handwriting (name, e-mail) read by Gemini or offline.", key: "w" },
	{ kind: "image", label: "Image crop", hint: "Save this area of every sheet as a picture (photo, signature).", key: "g" },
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

export function fieldSummary(field: BubbleField): string {
	if (field.join) return `${field.join.column || field.name} · ${fieldCount(field)} columns`;
	const labels = generateLabels(field);
	if (labels.length === 1) return labels[0];
	return `${labels[0]} to ${labels[labels.length - 1]}`;
}

/** Scale a grid so its bounding box matches `rect` (rows/cols/bubble size kept). */
export function fitFieldToRect(field: BubbleField, rect: Rect): BubbleField {
	const [x, y, w, h] = rect;
	const [bw, bh] = field.bubble;
	const colGap = field.cols > 1 ? Math.max(1, (w - bw) / (field.cols - 1)) : field.colGap;
	const rowGap = field.rows > 1 ? Math.max(1, (h - bh) / (field.rows - 1)) : field.rowGap;
	return { ...field, origin: [Math.round(x), Math.round(y)], colGap: round3(colGap), rowGap: round3(rowGap) };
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

const ZONE_PREFIX: Record<ZoneKind, string> = { barcode: "barcode", qr: "qr", icr: "icr", handwriting: "handwriting", image: "image" };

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
