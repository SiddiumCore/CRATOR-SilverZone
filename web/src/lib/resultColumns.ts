import type { ResultColumn, ResultHidden, ResultLayoutItem } from "../api/platform";

/**
 * The result files' columns: their order and titles (owner, 10 November 2026: "reorder the file path column or the
 * error column ... so that next time the csv or other files be in that order"; "all the output columns are
 * reorganisable and also renamable in the template edit and results, and there should be parity between the
 * results and the layers"). The same rules as src/generic/result_layout.py, for the drawer, which works on a
 * template not saved yet. CRATOR's own columns are kept by key, never by name: a template column may itself be
 * called "Error" or "Status".
 */

/** CRATOR's own columns and their usual titles, in their usual order: File first, the rest after the template's. */
export const FIXED_TITLES: Record<string, string> = {
	file: "File",
	error: "Error",
	status: "Status",
	notes: "Review Notes",
	folder: "Folder",
	path: "File Path",
	check: "Handwriting To Check",
	// SilverZone (owner, 11 November 2026): the printed values a student corrected by hand (src/generic/printed_check.py).
	correction: "Correction",
};
export const FIXED_ORDER = Object.keys(FIXED_TITLES);
/** CRATOR's columns a template has only sometimes: Handwriting To Check (handwriting or boxed characters) and
 * Correction (printed details). ``check`` below is true / false for Handwriting To Check alone, or the list of these. */
const OPTIONAL = new Set(["check", "correction"]);
export type OptionalColumns = boolean | readonly string[];
const present = (check: OptionalColumns): Set<string> => new Set(typeof check === "boolean" ? (check ? ["check"] : []) : check);
const LEAD = new Set(["file"]);
export const TITLE_LIMIT = 64;
const TITLE_REFUSED = '.!`[]"';

export type ResultTitles = { columns?: Record<string, string>; fixed?: Record<string, string> };

export function fixedOf(item: unknown): string | null {
	const key = item && typeof item === "object" ? (item as { fixed?: unknown }).fixed : undefined;
	return typeof key === "string" && key in FIXED_TITLES ? key : null;
}

export function fixedKeys(check: OptionalColumns): string[] {
	const has = present(check);
	return FIXED_ORDER.filter((key) => !OPTIONAL.has(key) || has.has(key));
}

export function defaultLayout(columns: string[], check: OptionalColumns): ResultLayoutItem[] {
	const keys = fixedKeys(check);
	return [...keys.filter((key) => LEAD.has(key)).map((key) => ({ fixed: key })), ...columns, ...keys.filter((key) => !LEAD.has(key)).map((key) => ({ fixed: key }))];
}

/** A stored layout as names and {fixed}, each once; anything else dropped. */
export function cleanLayout(raw: unknown): ResultLayoutItem[] {
	if (!Array.isArray(raw)) return [];
	const names = new Set<string>();
	const keys = new Set<string>();
	const kept: ResultLayoutItem[] = [];
	for (const item of raw) {
		if (typeof item === "string") {
			if (item && !names.has(item)) {
				names.add(item);
				kept.push(item);
			}
		} else {
			const key = fixedOf(item);
			if (key && !keys.has(key)) {
				keys.add(key);
				kept.push({ fixed: key });
			}
		}
	}
	return kept;
}

/** The result files' columns in order (result_layout.resolve): the saved layout over today's template columns. */
export function resolveLayout(raw: unknown, columns: string[], check: OptionalColumns): ResultLayoutItem[] {
	const layout = cleanLayout(raw);
	if (!layout.length) return defaultLayout(columns, check);
	const present = new Set(columns);
	const wanted = new Set(fixedKeys(check));
	const entries: ResultLayoutItem[] = layout.filter((item) => (typeof item === "string" ? present.has(item) : wanted.has(fixedOf(item) as string)));
	const slots = entries.flatMap((item, index) => (typeof item === "string" ? [index] : []));
	const extra = columns.length - slots.length;
	if (extra > 0) entries.splice(slots.length ? slots[slots.length - 1] + 1 : entries.length, 0, ...Array<string>(extra).fill(""));
	let next = 0;
	const filled = entries.map((item) => (typeof item === "string" ? columns[next++] : item));
	const named = new Set(filled.map(fixedOf));
	const missing = fixedKeys(check).filter((key) => !named.has(key));
	return [...missing.filter((key) => LEAD.has(key)).map((key) => ({ fixed: key })), ...filled, ...missing.filter((key) => !LEAD.has(key)).map((key) => ({ fixed: key }))];
}

export function sameLayout(a: ResultLayoutItem[], b: ResultLayoutItem[]): boolean {
	const key = (item: ResultLayoutItem) => (typeof item === "string" ? `column:${item}` : `fixed:${fixedOf(item)}`);
	return a.length === b.length && a.every((item, index) => key(item) === key(b[index]));
}

export function isDefaultLayout(raw: unknown, columns: string[], check: OptionalColumns): boolean {
	return sameLayout(resolveLayout(raw, columns, check), defaultLayout(columns, check));
}

/** A column's title in the files: the title it was given, else its own name (CRATOR's: the usual title). */
export function titleOf(item: ResultLayoutItem, titles?: ResultTitles | null): string {
	const key = fixedOf(item);
	if (key) return titles?.fixed?.[key] || FIXED_TITLES[key];
	return titles?.columns?.[item as string] || (item as string);
}

/** The dialog's rows for a template not saved yet (the drawer); ``hidden``: the columns it leaves out of the files;
 * ``checked``: its handwriting and boxed-character columns (listed in Handwriting To Check when unsure). */
export function layoutRows(raw: unknown, columns: string[], check: OptionalColumns, titles?: ResultTitles | null, hidden?: ResultHidden | null, checked?: Iterable<string>): ResultColumn[] {
	const left = cleanHidden(hidden);
	const listed = new Set(checked ?? []);
	return resolveLayout(raw, columns, check).map((item) => {
		const fixed = fixedOf(item);
		const out = fixed ? Boolean(left.fixed?.includes(fixed)) : Boolean(left.columns?.includes(item as string));
		const toCheck = !fixed && listed.has(item as string);
		return { name: fixed ? FIXED_TITLES[fixed] : (item as string), title: titleOf(item, titles), fixed, ...(out ? { hidden: true } : {}), ...(toCheck ? { toCheck: true } : {}) };
	});
}

/** ``resultHidden`` as the agent keeps it (result_layout.clean_hidden): names and CRATOR's keys, each once; {} for none. */
export function cleanHidden(raw: unknown): ResultHidden {
	const kept: ResultHidden = {};
	if (!raw || typeof raw !== "object" || Array.isArray(raw)) return kept;
	for (const part of ["columns", "fixed"] as const) {
		const values = (raw as Record<string, unknown>)[part];
		if (!Array.isArray(values)) continue;
		const seen: string[] = [];
		for (const value of values) {
			if (typeof value !== "string" || !value || seen.includes(value)) continue;
			if (part === "fixed" && !(value in FIXED_TITLES)) continue;
			seen.push(value);
		}
		if (seen.length) kept[part] = seen;
	}
	return kept;
}

/** The columns the rows leave out of the result files, as stored ({} when none). */
export function hiddenOf(rows: ResultColumn[]): ResultHidden {
	const hidden: ResultHidden = {};
	for (const row of rows) {
		if (!row.hidden) continue;
		if (row.fixed) hidden.fixed = [...(hidden.fixed ?? []), row.fixed];
		else hidden.columns = [...(hidden.columns ?? []), row.name];
	}
	return hidden;
}

export function hasHidden(hidden: ResultHidden | null | undefined): boolean {
	return Boolean(hidden?.columns?.length || hidden?.fixed?.length);
}

/** One line, spaces collapsed (as the agent stores a title). */
export function cleanTitle(text: string): string {
	return text.split(/\s+/).filter(Boolean).join(" ");
}

/** Why a title cannot be used, or null (result_layout.title_problem). */
export function titleProblem(text: string): string | null {
	const title = cleanTitle(text);
	if (title.length > TITLE_LIMIT) return `At most ${TITLE_LIMIT} characters.`;
	if ([...title].some((char) => TITLE_REFUSED.includes(char) || char.charCodeAt(0) < 32)) return 'Cannot contain . ! ` [ ] or " (Access does not accept them).';
	return null;
}

/** The titles the rows give, as stored: only the ones that differ from the column's own name. */
export function titlesOf(rows: ResultColumn[]): ResultTitles {
	const titles: ResultTitles = {};
	for (const row of rows) {
		const title = cleanTitle(row.title ?? "");
		if (!title || title === row.name) continue;
		if (row.fixed) titles.fixed = { ...titles.fixed, [row.fixed]: title };
		else titles.columns = { ...titles.columns, [row.name]: title };
	}
	return titles;
}

/** Titles a renamed column would share with another column (letter case aside), as the agent refuses them. */
export function titleClashes(rows: ResultColumn[]): string[] {
	const seen = new Map<string, boolean[]>();
	for (const row of rows) {
		const title = cleanTitle(row.title ?? "") || row.name;
		const key = title.toLocaleLowerCase();
		seen.set(key, [...(seen.get(key) ?? []), title !== row.name]);
	}
	return [...seen.entries()].filter(([, flags]) => flags.length > 1 && flags.some(Boolean)).map(([title]) => title);
}

export function columnKey(column: ResultColumn): string {
	return column.fixed ? `fixed:${column.fixed}` : `column:${column.name}`;
}

/** CRATOR's columns back in their usual places; the template's columns keep the order they have. */
export function usualPlaces(columns: ResultColumn[]): ResultColumn[] {
	const rank = (column: ResultColumn) => FIXED_ORDER.indexOf(column.fixed ?? "");
	const own = columns.filter((column) => column.fixed).sort((a, b) => rank(a) - rank(b));
	return [...own.filter((column) => LEAD.has(column.fixed as string)), ...columns.filter((column) => !column.fixed), ...own.filter((column) => !LEAD.has(column.fixed as string))];
}

/** What the agent stores: template columns by name, CRATOR's as {fixed: key}. */
export function toLayout(columns: ResultColumn[]): ResultLayoutItem[] {
	return columns.map((column) => (column.fixed ? { fixed: column.fixed } : column.name));
}

export function sameOrder(a: ResultColumn[], b: ResultColumn[]): boolean {
	return a.length === b.length && a.every((column, index) => columnKey(column) === columnKey(b[index]));
}

/**
 * The template columns in a new Layers order (a layer dragged in the drawer): each layer's columns move together,
 * in the order they had ("parity between the results and the layers"). ``entries``: the columns in their order now,
 * each with its layer (``item``, -1 for a combined column no layer places); ``rank``: each layer's new place.
 */
export function columnsForLayers(entries: Array<{ item: number; column: string }>, rank: Map<number, number>): string[] {
	const place = (item: number) => (rank.has(item) ? (rank.get(item) as number) : Number.MAX_SAFE_INTEGER);
	return entries
		.map((entry, index) => ({ ...entry, index }))
		.sort((a, b) => place(a.item) - place(b.item) || a.index - b.index)
		.map((entry) => entry.column);
}

/** The Layers order (layer indexes) that matches a column order: each layer where its first column is. */
export function layersForColumns(entries: Array<{ item: number; column: string }>, order: string[], layerCount: number): number[] {
	const at = new Map(order.map((column, index) => [column, index]));
	const first = new Map<number, number>();
	for (const entry of entries) {
		const index = at.get(entry.column);
		if (entry.item >= 0 && index !== undefined) first.set(entry.item, Math.min(first.get(entry.item) ?? Infinity, index));
	}
	return Array.from({ length: layerCount }, (_, item) => item).sort((a, b) => (first.get(a) ?? Infinity) - (first.get(b) ?? Infinity) || a - b);
}

/**
 * The layout with ``added`` (a correction window's corrected-value columns, ADR-068) right after Correction, the other
 * columns where they were (``columns``: the template's columns before they were added). Without a Correction column,
 * the layout as it is (they go where a new column goes).
 */
export function withColumnsAfterCorrection(raw: unknown, columns: string[], added: string[], check: OptionalColumns): ResultLayoutItem[] {
	const resolved = resolveLayout(raw, columns.filter((column) => !added.includes(column)), check);
	const at = resolved.findIndex((item) => fixedOf(item) === "correction");
	if (at < 0) return resolved;
	return [...resolved.slice(0, at + 1), ...added, ...resolved.slice(at + 1)];
}

/**
 * The layout once the template's columns are in a new order (``after``; they were in ``before``): each of CRATOR's
 * columns stays right after the template column it followed, or at the front when it followed none.
 */
export function anchoredLayout(raw: unknown, before: string[], after: string[], check: OptionalColumns): ResultLayoutItem[] {
	const resolved = resolveLayout(raw, before, check);
	const front: ResultLayoutItem[] = [];
	const following = new Map<string, ResultLayoutItem[]>();
	let last: string | null = null;
	for (const item of resolved) {
		if (typeof item === "string") last = item;
		else if (last === null) front.push(item);
		else following.set(last, [...(following.get(last) ?? []), item]);
	}
	const kept = new Set(after);
	const orphans = [...following.entries()].filter(([column]) => !kept.has(column)).flatMap(([, items]) => items);
	return [...front, ...after.flatMap((column) => [column, ...(following.get(column) ?? [])]), ...orphans];
}
