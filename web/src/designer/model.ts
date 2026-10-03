import type { CodeSource, Design, DesignElement, DesignSchema, ElementType, LayoutElement, LintItem, Rect4, SheetLayout } from "../api/design";

/** Millimetres per typographic point. */
export const PT = 25.4 / 72;
/** Helvetica cap height (em). */
export const CAP = 0.718;
/** Title band height + gap above box-like elements (layout.TITLE_H + 0.6). */
export const TITLE_OFFSET = 5.6;
/** Pixels per millimetre at 100 % (96 dpi). */
export const PX_PER_MM = 96 / 25.4;
export const SNAP = 0.5;

export const MCQ_TYPES: ElementType[] = ["mcq", "truefalse", "integer"];
export const QUESTION_TYPES: ElementType[] = ["mcq", "truefalse", "integer", "matrix", "numeric"];
export const BUBBLE_TYPES: ElementType[] = ["mcq", "truefalse", "integer", "matrix", "numeric", "id", "alpha", "date", "choice"];
/** Types sized by w/h (resize handles on all sides). */
export const SIZED_TYPES: ElementType[] = ["text", "box", "handwriting", "signature", "photo", "image", "instructions", "barcode"];
export const NAMED_TYPES: ElementType[] = ["numeric", "id", "alpha", "date", "choice", "barcode", "qr", "icr", "handwriting", "signature", "photo"];

// ------------------------------------------------------------ value access

export function defaultsOf(schema: DesignSchema | null, type: ElementType): Record<string, unknown> {
	return (schema?.elements?.[type] as Record<string, unknown> | undefined) ?? {};
}

/** Effective property value: the element's own value, else the schema default. */
export function prop(el: DesignElement, schema: DesignSchema | null, key: string): unknown {
	const own = el[key];
	if (own !== undefined) return own;
	return defaultsOf(schema, el.type)[key];
}

export function num(el: DesignElement, schema: DesignSchema | null, key: string, fallback = 0): number {
	const raw = prop(el, schema, key);
	if (raw === null || raw === undefined || raw === "") return fallback;
	const value = Number(raw);
	return Number.isFinite(value) ? value : fallback;
}

export function str(el: DesignElement, schema: DesignSchema | null, key: string, fallback = ""): string {
	const value = prop(el, schema, key);
	return value === undefined || value === null ? fallback : String(value);
}

export function bool(el: DesignElement, schema: DesignSchema | null, key: string): boolean {
	const value = prop(el, schema, key);
	if (typeof value === "string") return ["1", "true", "yes", "on"].includes(value.toLowerCase());
	return Boolean(value);
}

export function list(el: DesignElement, schema: DesignSchema | null, key: string): string[] {
	const value = prop(el, schema, key);
	return Array.isArray(value) ? value.map((item) => String(item)) : [];
}

export function sourceOf(el: DesignElement, schema: DesignSchema | null): CodeSource {
	const raw = prop(el, schema, "source");
	if (raw && typeof raw === "object" && "type" in (raw as Record<string, unknown>)) {
		const source = raw as Record<string, unknown>;
		if (source.type === "serial") {
			return { type: "serial", prefix: String(source.prefix ?? ""), start: Number(source.start ?? 1), digits: Number(source.digits ?? 6), step: Number(source.step ?? 1) };
		}
		if (source.type === "static") return { type: "static", value: String(source.value ?? "") };
		return { type: "column", column: String(source.column ?? "") };
	}
	if (typeof raw === "string") return { type: "column", column: raw };
	return { type: "serial", prefix: "", start: 1, digits: 6, step: 1 };
}

export function serialText(source: { prefix?: string; start?: number; digits?: number; step?: number }, index = 0): string {
	const start = Number(source.start ?? 1);
	const step = Number(source.step ?? 1);
	const digits = Number(source.digits ?? 6);
	return `${source.prefix ?? ""}${String(start + index * step).padStart(digits, "0")}`;
}

/** What a barcode / QR placeholder shows for its data source. */
export function sourceLabel(source: CodeSource): string {
	if (source.type === "column") return source.column ? `{${source.column}}` : "{column?}";
	if (source.type === "serial") return `Serial ${serialText(source)}`;
	return source.value || "(empty)";
}

// ------------------------------------------------------------ page geometry

export function pageSize(design: Design, schema: DesignSchema | null): { width: number; height: number } {
	const page = design.page;
	const sizes = schema?.pageSizes ?? { A4: [210, 297], A5: [148, 210], Letter: [215.9, 279.4], Legal: [215.9, 355.6] };
	let [w, h] = sizes[page.size] ?? [Number(page.width) || 210, Number(page.height) || 297];
	const short = Math.min(w, h);
	const long = Math.max(w, h);
	if (page.orientation === "landscape") [w, h] = [long, short];
	else [w, h] = [short, long];
	return { width: w, height: h };
}

/** Marker keep-out squares (marker + clearance), as x/y/w/h rects. */
export function markerKeepOut(design: Design, size: { width: number; height: number }, clearance = 3): Rect4[] {
	const s = Number(design.markers.size);
	const inset = Number(design.markers.inset);
	const lo = inset - clearance;
	const span = s + 2 * clearance;
	const far = (extent: number) => extent - inset - s - clearance;
	return [
		[lo, lo, span, span],
		[far(size.width), lo, span, span],
		[far(size.width), far(size.height), span, span],
		[lo, far(size.height), span, span],
	];
}

/** Fill page/markers/theme defaults so the editor can rely on them. */
export function completeDesign(design: Design, schema: DesignSchema): Design {
	return {
		...design,
		version: design.version ?? schema.version,
		page: { ...schema.page, ...(design.page ?? {}) },
		markers: { ...schema.markers, ...(design.markers ?? {}) },
		theme: { ...schema.theme, ...(design.theme ?? {}) },
		elements: Array.isArray(design.elements) ? design.elements : [],
	};
}

// ------------------------------------------------------------ rect helpers

export const snapValue = (value: number, step = SNAP) => Number((Math.round(value / step) * step).toFixed(3));
export const fmt = (value: number, digits = 1) => (Number.isFinite(value) ? Number(value.toFixed(digits)).toString() : "-");

export function intersects(a: Rect4, b: Rect4, eps = 0.05): boolean {
	return a[0] + eps < b[0] + b[2] && b[0] + eps < a[0] + a[2] && a[1] + eps < b[1] + b[3] && b[1] + eps < a[1] + a[3];
}

export function contains(rect: Rect4, x: number, y: number, pad = 0): boolean {
	return x >= rect[0] - pad && x <= rect[0] + rect[2] + pad && y >= rect[1] - pad && y <= rect[1] + rect[3] + pad;
}

export function unionRect(rects: Rect4[]): Rect4 | null {
	if (!rects.length) return null;
	let x0 = Infinity;
	let y0 = Infinity;
	let x1 = -Infinity;
	let y1 = -Infinity;
	for (const [x, y, w, h] of rects) {
		x0 = Math.min(x0, x);
		y0 = Math.min(y0, y);
		x1 = Math.max(x1, x + w);
		y1 = Math.max(y1, y + h);
	}
	return [x0, y0, x1 - x0, y1 - y0];
}

export function offsetRect(rect: Rect4, dx: number, dy: number): Rect4 {
	return [rect[0] + dx, rect[1] + dy, rect[2], rect[3]];
}

// ------------------------------------------------------------ naming

export function uniqueId(design: Design, type: ElementType, taken: Set<string> = new Set()): string {
	const ids = new Set(design.elements.map((el) => el.id));
	for (let n = 1; ; n += 1) {
		const candidate = `${type}${n}`;
		if (!ids.has(candidate) && !taken.has(candidate)) return candidate;
	}
}

/** Output names already used by the design (columns from the layout plus element names). */
export function usedNames(design: Design, layout: SheetLayout | null, schema: DesignSchema | null): Set<string> {
	const names = new Set<string>();
	for (const el of layout?.elements ?? []) for (const column of el.columns) names.add(column.toLowerCase());
	for (const el of design.elements) {
		if (NAMED_TYPES.includes(el.type)) names.add(str(el, schema, "name").toLowerCase());
	}
	return names;
}

export function uniqueName(base: string, used: Set<string>): string {
	if (!used.has(base.toLowerCase())) return base;
	for (let n = 2; ; n += 1) {
		const candidate = `${base}_${n}`;
		if (!used.has(candidate.toLowerCase())) return candidate;
	}
}

/** First free question number for a prefix (continues after the highest used one). */
export function nextQuestionNumber(design: Design, schema: DesignSchema | null, prefix = "Q", skipId?: string): number {
	let highest = 0;
	for (const el of design.elements) {
		if (el.id === skipId || !QUESTION_TYPES.includes(el.type)) continue;
		if (str(el, schema, "prefix", "Q") !== prefix) continue;
		const start = num(el, schema, "start", 1);
		const questions = num(el, schema, "questions", 1);
		highest = Math.max(highest, start + questions - 1);
	}
	return highest + 1;
}

const DEFAULT_TITLES: Partial<Record<ElementType, string>> = {
	mcq: "ANSWERS",
	truefalse: "TRUE / FALSE",
	integer: "INTEGER ANSWERS",
	matrix: "MATRIX MATCH",
	numeric: "NUMERICAL ANSWER",
	id: "ROLL NUMBER",
	alpha: "CANDIDATE NAME",
	date: "DATE OF BIRTH",
	choice: "GENDER",
	instructions: "INSTRUCTIONS",
};

const DEFAULT_NAMES: Partial<Record<ElementType, string>> = {
	numeric: "Numeric",
	id: "Roll",
	alpha: "Name",
	date: "DOB",
	choice: "Gender",
	barcode: "Barcode",
	qr: "QR",
	icr: "ICR",
	handwriting: "Handwriting",
	signature: "Signature",
	photo: "Photo",
};

/** A fresh element with sensible names (not yet positioned). */
export function createElement(type: ElementType, design: Design, layout: SheetLayout | null, schema: DesignSchema | null, extra: Set<string> = new Set()): DesignElement {
	const el: DesignElement = { id: uniqueId(design, type, extra), type, x: 0, y: 0 };
	const title = DEFAULT_TITLES[type];
	if (title) el.title = title;
	if (QUESTION_TYPES.includes(type)) {
		const prefix = str(el, schema, "prefix", "Q");
		el.start = nextQuestionNumber(design, schema, prefix);
	}
	const baseName = DEFAULT_NAMES[type];
	if (baseName) el.name = uniqueName(baseName, usedNames(design, layout, schema));
	if (type === "choice") el.options = ["M", "F", "Other"];
	if (type === "barcode") {
		const roll = design.elements.find((item) => item.type === "id");
		el.source = { type: "column", column: roll ? str(roll, schema, "name", "Roll") : "Roll" };
	}
	return el;
}

/** Move an element so its top-left (x/y) lands at a point; lines move both ends. */
export function placeElement(el: DesignElement, x: number, y: number, schema: DesignSchema | null): DesignElement {
	if (el.type === "line") {
		const dx = num(el, schema, "x2", el.x + 60) - el.x;
		const dy = num(el, schema, "y2", el.y) - el.y;
		return { ...el, x, y, x2: Number((x + dx).toFixed(3)), y2: Number((y + dy).toFixed(3)) };
	}
	return { ...el, x, y };
}

export function moveElement(el: DesignElement, dx: number, dy: number, schema: DesignSchema | null): DesignElement {
	const x = Number((el.x + dx).toFixed(3));
	const y = Number((el.y + dy).toFixed(3));
	if (el.type === "line") {
		return { ...el, x, y, x2: Number((num(el, schema, "x2", el.x + 60) + dx).toFixed(3)), y2: Number((num(el, schema, "y2", el.y) + dy).toFixed(3)) };
	}
	return { ...el, x, y };
}

/** Find a free top-left for a box of `size` inside `region`, avoiding `occupied` rects. */
export function findFreeSpot(region: Rect4, size: { w: number; h: number }, occupied: Rect4[], pad = 2): [number, number] | null {
	const [rx, ry, rw, rh] = region;
	const maxX = rx + rw - size.w;
	const maxY = ry + rh - size.h;
	if (maxX < rx || maxY < ry) return null;
	const grown = occupied.map(([x, y, w, h]) => [x - pad, y - pad, w + pad * 2, h + pad * 2] as Rect4);
	for (let y = ry; y <= maxY; y += 1) {
		let x = rx;
		while (x <= maxX) {
			const candidate: Rect4 = [x, y, size.w, size.h];
			const hit = grown.find((rect) => intersects(candidate, rect, 0));
			if (!hit) return [x, y];
			x = Math.max(x + 1, Math.ceil(hit[0] + hit[2]));
		}
	}
	return null;
}

// ------------------------------------------------------------ geometry edits

export type Handle = "nw" | "n" | "ne" | "e" | "se" | "s" | "sw" | "w" | "p1" | "p2";
export const BOX_HANDLES: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
export const CORNER_HANDLES: Handle[] = ["nw", "ne", "se", "sw"];

export function handlesFor(type: ElementType): Handle[] {
	if (type === "line") return ["p1", "p2"];
	if (type === "qr") return CORNER_HANDLES;
	if (SIZED_TYPES.includes(type)) return BOX_HANDLES;
	return [];
}

/** New geometry for a resize drag on a sized element (dx/dy in mm from the drag start). */
export function resizeGeometry(start: { x: number; y: number; w: number; h: number }, handle: Handle, dx: number, dy: number, snap: boolean, min = 2): { x: number; y: number; w: number; h: number } {
	let { x, y, w, h } = start;
	const s = (value: number) => (snap ? snapValue(value) : Number(value.toFixed(2)));
	if (handle.includes("e")) w = s(Math.max(min, start.w + dx));
	if (handle.includes("s")) h = s(Math.max(min, start.h + dy));
	if (handle.includes("w")) {
		const right = start.x + start.w;
		x = s(Math.min(right - min, start.x + dx));
		w = Number((right - x).toFixed(3));
	}
	if (handle === "n" || handle === "nw" || handle === "ne") {
		const bottom = start.y + start.h;
		y = s(Math.min(bottom - min, start.y + dy));
		h = Number((bottom - y).toFixed(3));
	}
	return { x, y, w, h };
}

/** QR resize keeps the code square: corner handles change `size` (and x/y for the far corners). */
export function resizeQr(start: { x: number; y: number; size: number }, handle: Handle, dx: number, dy: number, snap: boolean): { x: number; y: number; size: number } {
	const sx = handle.includes("w") ? -dx : dx;
	const sy = handle.includes("n") ? -dy : dy;
	const delta = Math.abs(sx) > Math.abs(sy) ? sx : sy;
	let size = Math.max(5, Math.min(200, start.size + delta));
	if (snap) size = snapValue(size);
	const grow = size - start.size;
	return {
		size: Number(size.toFixed(2)),
		x: Number((handle.includes("w") ? start.x - grow : start.x).toFixed(3)),
		y: Number((handle.includes("n") ? start.y - grow : start.y).toFixed(3)),
	};
}

// ------------------------------------------------------------ guides

export type GuideLine = { axis: "x" | "y"; at: number; from: number; to: number };

/**
 * Snap a moving box to other boxes' edges/centres and the page centre.
 * Returns the adjusted delta and the guide lines to draw.
 */
export function smartSnap(moving: Rect4, dx: number, dy: number, others: Rect4[], page: { width: number; height: number }, tolerance: number): { dx: number; dy: number; guides: GuideLine[] } {
	const [mx, my, mw, mh] = moving;
	const xs: number[] = [page.width / 2];
	const ys: number[] = [page.height / 2];
	for (const [x, y, w, h] of others) {
		xs.push(x, x + w / 2, x + w);
		ys.push(y, y + h / 2, y + h);
	}
	const best = (edges: number[], targets: number[]) => {
		let found: { shift: number; at: number } | null = null;
		for (const edge of edges) {
			for (const target of targets) {
				const shift = target - edge;
				if (Math.abs(shift) <= tolerance && (!found || Math.abs(shift) < Math.abs(found.shift))) found = { shift, at: target };
			}
		}
		return found;
	};
	const nx = mx + dx;
	const ny = my + dy;
	const snapX = best([nx, nx + mw / 2, nx + mw], xs);
	const snapY = best([ny, ny + mh / 2, ny + mh], ys);
	let outX = dx;
	let outY = dy;
	const guides: GuideLine[] = [];
	if (snapX) outX = dx + snapX.shift;
	else outX = snapValue(mx + dx) - mx;
	if (snapY) outY = dy + snapY.shift;
	else outY = snapValue(my + dy) - my;
	const final: Rect4 = [mx + outX, my + outY, mw, mh];
	if (snapX) {
		const related = others.filter(([x, , w]) => [x, x + w / 2, x + w].some((value) => Math.abs(value - snapX.at) < 0.01));
		const span = unionRect([final, ...related]) ?? final;
		guides.push(related.length ? { axis: "x", at: snapX.at, from: span[1], to: span[1] + span[3] } : { axis: "x", at: snapX.at, from: 0, to: page.height });
	}
	if (snapY) {
		const related = others.filter(([, y, , h]) => [y, y + h / 2, y + h].some((value) => Math.abs(value - snapY.at) < 0.01));
		const span = unionRect([final, ...related]) ?? final;
		guides.push(related.length ? { axis: "y", at: snapY.at, from: span[0], to: span[0] + span[2] } : { axis: "y", at: snapY.at, from: 0, to: page.width });
	}
	return { dx: outX, dy: outY, guides };
}

// ------------------------------------------------------------ lint helpers

export function issuesByElement(lint: LintItem[]): Map<string, { errors: LintItem[]; warnings: LintItem[] }> {
	const map = new Map<string, { errors: LintItem[]; warnings: LintItem[] }>();
	for (const item of lint) {
		if (!item.element) continue;
		const entry = map.get(item.element) ?? { errors: [], warnings: [] };
		(item.level === "error" ? entry.errors : entry.warnings).push(item);
		map.set(item.element, entry);
	}
	return map;
}

/** True when two versions of an element differ only by a pure translation (so a cached layout can be shifted). */
export function translationBetween(current: DesignElement, rendered: DesignElement, schema: DesignSchema | null): [number, number] | null {
	if (current === rendered) return [0, 0];
	const dx = current.x - rendered.x;
	const dy = current.y - rendered.y;
	if (current.type === "line") {
		const cdx = num(current, schema, "x2", current.x + 60) - num(rendered, schema, "x2", rendered.x + 60);
		const cdy = num(current, schema, "y2", current.y) - num(rendered, schema, "y2", rendered.y);
		if (Math.abs(cdx - dx) > 1e-6 || Math.abs(cdy - dy) > 1e-6) return null;
	}
	if (signature(current) !== signature(rendered)) return null;
	return [dx, dy];
}

const signatures = new WeakMap<DesignElement, string>();
function signature(el: DesignElement): string {
	let cached = signatures.get(el);
	if (cached === undefined) {
		const rest: Record<string, unknown> = { ...el };
		delete rest.x;
		delete rest.y;
		delete rest.x2;
		delete rest.y2;
		delete rest.locked; // locking never changes what prints
		cached = JSON.stringify(rest);
		signatures.set(el, cached);
	}
	return cached;
}

/** Bounds of an element from the layout, shifted by an optimistic translation. */
export function shiftedBounds(el: LayoutElement, shift: [number, number] | undefined): Rect4 {
	return shift ? offsetRect(el.bounds, shift[0], shift[1]) : el.bounds;
}

// ------------------------------------------------------------ lock

/** Locked elements stay where they are: clicks on the page pass through them. */
export const isLocked = (el: DesignElement | undefined): boolean => el?.locked === true;

/** The element without the lock (copies, duplicates and pastes start unlocked). */
export function withLock(el: DesignElement, locked: boolean): DesignElement {
	if (isLocked(el) === locked) return el;
	const next = { ...el };
	if (locked) next.locked = true;
	else delete next.locked;
	return next;
}

// ------------------------------------------------------------ defaults

/**
 * What "Use defaults" keeps on every element: identity, position and size,
 * the heading, output names and where the data comes from. Everything else the
 * element type defines (style, bubble geometry, options such as frame, write-in
 * boxes or several marks) goes back to the type's default.
 */
const KEPT_ALWAYS = ["id", "type", "x", "y", "x2", "y2", "w", "h", "size", "title", "name", "prefix", "source", "sample", "prefill", "locked"];

/** Structure and content per type: what the sheet asks or says (questions, options, text). */
const KEPT_BY_TYPE: Partial<Record<ElementType, string[]>> = {
	mcq: ["questions", "start", "options", "columns", "rowsPerBlock", "rowLabels", "optionHeaders", "labelWidth"],
	truefalse: ["questions", "start", "options", "columns", "rowsPerBlock", "rowLabels", "optionHeaders", "labelWidth"],
	integer: ["questions", "start", "options", "columns", "rowsPerBlock", "rowLabels", "optionHeaders", "labelWidth"],
	matrix: ["questions", "start", "rows", "cols", "columns"],
	numeric: ["questions", "start", "before", "after", "sign", "columns"],
	id: ["digits"],
	alpha: ["letters"],
	date: ["format"],
	choice: ["options"],
	icr: ["boxes"],
	handwriting: ["hint"],
	signature: ["caption"],
	photo: ["caption"],
	text: ["text"],
	instructions: ["text"],
	image: ["asset"],
};

/** Properties of this element that "Use defaults" puts back (keys of the type's defaults minus the kept ones). */
export function resettableKeys(el: DesignElement, schema: DesignSchema | null): string[] {
	const kept = new Set([...KEPT_ALWAYS, ...(KEPT_BY_TYPE[el.type] ?? [])]);
	return Object.keys(defaultsOf(schema, el.type)).filter((key) => !kept.has(key));
}

export const sameJson = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/** Page settings that matter for the paper (width/height only count for a custom size). */
export function pageIsDefault(page: Design["page"], schema: DesignSchema): boolean {
	const base = schema.page;
	const same = page.size === base.size && page.orientation === base.orientation && Number(page.margin) === Number(base.margin);
	return same && (page.size !== "custom" || (Number(page.width) === Number(base.width) && Number(page.height) === Number(base.height)));
}

export const markersAreDefault = (markers: Design["markers"], schema: DesignSchema) => Number(markers.size) === Number(schema.markers.size) && Number(markers.inset) === Number(schema.markers.inset);

export const themeIsDefault = (theme: Design["theme"], schema: DesignSchema) => (["ink", "accent", "bubbleLabels", "font"] as const).every((key) => String(theme[key]).toUpperCase() === String(schema.theme[key]).toUpperCase());

/** True when every resettable property already has the type's default value. */
export function elementIsDefault(el: DesignElement, schema: DesignSchema | null): boolean {
	const defaults = defaultsOf(schema, el.type);
	return resettableKeys(el, schema).every((key) => sameJson(prop(el, schema, key), defaults[key]));
}

/** The element with its resettable properties removed, so they follow the type's defaults. */
export function elementWithDefaults(el: DesignElement, schema: DesignSchema | null): DesignElement {
	const keys = resettableKeys(el, schema).filter((key) => key in el);
	if (!keys.length) return el;
	const next = { ...el };
	for (const key of keys) delete next[key];
	return next;
}

/** Put back the resettable properties `before` had (the Undo of "Use defaults"). */
export function restoreResettable(current: DesignElement, before: DesignElement, schema: DesignSchema | null): DesignElement {
	const next = { ...current };
	for (const key of resettableKeys(before, schema)) {
		if (key in before) next[key] = before[key];
		else delete next[key];
	}
	return next;
}

const HEADED_TYPES: ElementType[] = ["mcq", "truefalse", "integer", "matrix", "numeric", "id", "alpha", "date", "choice", "barcode", "qr", "icr", "handwriting", "signature", "photo", "instructions"];

const KEPT_WORDS: Partial<Record<ElementType, string[]>> = {
	mcq: ["questions and numbering", "options", "arrangement", "statements"],
	truefalse: ["questions and numbering", "options", "arrangement", "statements"],
	integer: ["questions and numbering", "options", "arrangement", "statements"],
	matrix: ["questions and numbering", "row and column labels", "arrangement"],
	numeric: ["questions and numbering", "digits and sign", "arrangement"],
	id: ["digits", "pre-printing"],
	alpha: ["letters", "pre-printing"],
	date: ["date format", "pre-printing"],
	choice: ["options", "pre-printing"],
	barcode: ["what it encodes"],
	qr: ["what it encodes"],
	icr: ["number of boxes"],
	handwriting: ["reading hint"],
	signature: ["caption"],
	photo: ["caption"],
	text: ["text"],
	instructions: ["rules"],
	image: ["image"],
};

/** One sentence naming what "Use defaults" keeps for this type (tooltip and toast). */
export function keptOnDefaults(type: ElementType): string {
	const parts = [type === "line" ? "both ends" : "position and size"];
	if (HEADED_TYPES.includes(type)) parts.push("heading");
	if (QUESTION_TYPES.includes(type)) parts.push(type === "numeric" ? "column names" : "column prefix");
	else if (NAMED_TYPES.includes(type)) parts.push("column name");
	parts.push(...(KEPT_WORDS[type] ?? []));
	const list = parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}` : parts[0];
	return `${list.charAt(0).toUpperCase()}${list.slice(1)} stay.`;
}
