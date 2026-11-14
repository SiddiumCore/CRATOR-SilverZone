import type { TemplateDocument } from "../api/platform";
import { renamedColumns, resultColumns, withRenamedColumns } from "../editor/model";

/**
 * Combining an Edit template tab's changes with a save made elsewhere meanwhile (owner, 14 November 2026: a tab opened
 * before the Results screen saved a column order wrote its old copy over it). Three-way, against the document the tab
 * read (``base``): ``mine`` is the tab's document now, ``theirs`` the template as saved since.
 *
 * The template's keys are taken in groups that change together. A group only one side changed is taken from that side;
 * a group both changed the same way is kept; a group both changed differently is a conflict, and so is ANY change, on
 * either side, to a key that is in no group: what cannot be classified is never merged, the person decides. Keys the
 * agent writes on every save (its id, the time) and the engine blocks it makes from the rest are taken from ``theirs``.
 *
 * The two groups are not independent in one way: the column order, titles and left-out columns name columns, and the
 * boxes and bubble blocks make them (review finding F4: a rename in one tab merged with an order saved on the Results
 * screen that named the old column, so the renamed column was written, untitled, at the end). When one side changed
 * the column names (its boxes) and the other the column order, an unambiguous rename is carried into that order, as
 * the drawer carries its own (``withRenamedColumns``); a column added or removed, or a rename that cannot be told
 * apart, is a conflict.
 */

export type MergeGroup = { id: string; label: string; crator?: readonly string[]; top?: readonly string[] };

export const MERGE_GROUPS: readonly MergeGroup[] = [
	// The Results screen's Column order saves all of these together (agent/api.py order_run_columns), and a layer
	// dragged in the drawer changes them together: never split.
	{ id: "columns", label: "the column order, titles and columns left out", crator: ["columns", "layerOrder", "resultLayout", "resultTitles", "resultHidden"] },
	{ id: "content", label: "the bubble blocks and boxes", crator: ["fields", "zones", "groups"] },
	{ id: "reading", label: "the reading settings", crator: ["review", "handwritingInstructions", "validation"] },
	{ id: "details", label: "the name and description", crator: ["name", "description"] },
	{ id: "sheet", label: "the sheet and its picture", crator: ["processing", "reference", "referenceFull"], top: ["pageDimensions", "preProcessors"] },
	{ id: "design", label: "the design", crator: ["design", "source"] },
];

/** Written by the agent on every save (src/generic/library.py save): not a change a person made. */
const AGENT_KEYS: ReadonlySet<string> = new Set(["id", "builtin", "schema", "updated", "created"]);
/** Made by the agent from ``crator`` on every save (compile_template); a legacy template keeps its own, so for it they
 * are in no group (any change is a conflict). */
const DERIVED_TOP: ReadonlySet<string> = new Set(["fieldBlocks", "bubbleDimensions", "outputColumns", "customLabels"]);

export type MergeOutcome =
	| { ok: true; document: TemplateDocument; mine: string[]; theirs: string[] }
	| { ok: false; conflicts: string[]; mine: string[]; theirs: string[] };

type Doc = Record<string, unknown> & { crator?: Record<string, unknown> };
type Slot = { place: "top" | "crator"; key: string };

function sorted(value: unknown): unknown {
	if (Array.isArray(value)) return value.map(sorted);
	if (value && typeof value === "object") {
		const out: Record<string, unknown> = {};
		for (const key of Object.keys(value as Record<string, unknown>).sort()) {
			const item = (value as Record<string, unknown>)[key];
			if (item !== undefined) out[key] = sorted(item);
		}
		return out;
	}
	return value;
}

/** The same JSON whatever the order of an object's keys (the agent may write them in another order). */
export function canonical(value: unknown): string {
	return value === undefined ? "\u0000absent" : JSON.stringify(sorted(value));
}

function read(doc: Doc, slot: Slot): unknown {
	return slot.place === "top" ? doc[slot.key] : doc.crator?.[slot.key];
}

function write(doc: Doc, slot: Slot, value: unknown): void {
	const target = slot.place === "top" ? doc : (doc.crator ??= {});
	if (value === undefined) delete target[slot.key];
	else target[slot.key] = JSON.parse(JSON.stringify(value));
}

/** The groups of these documents: the known ones, then one of its own for every other key (never merged). */
function groupsOf(documents: Doc[]): Array<{ label: string; slots: Slot[]; known: boolean }> {
	const legacy = documents.some((doc) => doc.crator?.source === "legacy");
	const placed = new Set<string>();
	const groups = MERGE_GROUPS.map((group) => {
		const slots: Slot[] = [...(group.top ?? []).map((key) => ({ place: "top" as const, key })), ...(group.crator ?? []).map((key) => ({ place: "crator" as const, key }))];
		for (const slot of slots) placed.add(`${slot.place}:${slot.key}`);
		return { label: group.label, slots, known: true };
	});
	const others: Array<{ label: string; slots: Slot[]; known: boolean }> = [];
	for (const doc of documents) {
		for (const key of Object.keys(doc)) {
			if (key === "crator" || placed.has(`top:${key}`) || (DERIVED_TOP.has(key) && !legacy)) continue;
			placed.add(`top:${key}`);
			others.push({ label: `the setting “${key}”`, slots: [{ place: "top", key }], known: false });
		}
		for (const key of Object.keys(doc.crator ?? {})) {
			if (placed.has(`crator:${key}`) || AGENT_KEYS.has(key)) continue;
			placed.add(`crator:${key}`);
			others.push({ label: `the setting “${key}”`, slots: [{ place: "crator", key }], known: false });
		}
	}
	return [...groups, ...others];
}

/** What changed from ``base`` to ``doc``, by group label (for messages: "changed elsewhere meanwhile: ..."). */
export function changedGroups(base: TemplateDocument, doc: TemplateDocument): string[] {
	const a = base as unknown as Doc;
	const b = doc as unknown as Doc;
	return groupsOf([a, b])
		.filter((group) => group.slots.some((slot) => canonical(read(a, slot)) !== canonical(read(b, slot))))
		.map((group) => group.label);
}

/** The names of the columns a document's boxes and bubble blocks make; null when they cannot be worked out. */
export function columnNames(doc: TemplateDocument): Set<string> | null {
	try {
		const meta = doc.crator;
		if (!meta || !Array.isArray(meta.fields ?? []) || !Array.isArray(meta.zones ?? [])) return null;
		const items = [...(meta.fields ?? []).map((field) => ({ field })), ...(meta.zones ?? []).map((zone) => ({ zone }))];
		return new Set(resultColumns(meta, items).map((entry) => entry.column));
	} catch {
		return null;
	}
}

/** Whether ``renamed`` (old -> new) turns exactly ``before`` into ``after``, each name to one name. */
function isRename(before: Set<string>, after: Set<string>, renamed: Map<string, string>): boolean {
	if (![...renamed.keys()].every((name) => before.has(name))) return false;
	const moved = new Set([...before].map((name) => renamed.get(name) ?? name));
	return moved.size === before.size && moved.size === after.size && [...moved].every((name) => after.has(name));
}

export function mergeTemplates(base: TemplateDocument, mine: TemplateDocument, theirs: TemplateDocument): MergeOutcome {
	const b = base as unknown as Doc;
	const m = mine as unknown as Doc;
	const t = theirs as unknown as Doc;
	const groups = groupsOf([b, m, t]);
	const changed = (doc: Doc, group: { slots: Slot[] }) => group.slots.some((slot) => canonical(read(doc, slot)) !== canonical(read(b, slot)));
	const conflicts: string[] = [];
	const mineChanged: string[] = [];
	const theirsChanged: string[] = [];
	const take: Array<{ slots: Slot[] }> = [];
	for (const group of groups) {
		const here = changed(m, group);
		const there = changed(t, group);
		if (here) mineChanged.push(group.label);
		if (there) theirsChanged.push(group.label);
		if (!group.known && (here || there)) {
			conflicts.push(group.label); // cannot be classified: never merged
			continue;
		}
		if (here && there) {
			const same = group.slots.every((slot) => canonical(read(m, slot)) === canonical(read(t, slot)));
			if (!same) conflicts.push(group.label);
			continue;
		}
		if (here) take.push(group);
	}
	// The boxes on one side, the column order on the other: the column names must agree (F4).
	const [content, columns] = ["content", "columns"].map((id) => groups[MERGE_GROUPS.findIndex((group) => group.id === id)]);
	const renames: Array<Map<string, string>> = [];
	for (const [side, other] of [[m, t], [t, m]]) {
		if (!changed(side, content) || changed(side, columns) || !changed(other, columns) || changed(other, content)) continue;
		const before = columnNames(base);
		const after = columnNames(side as unknown as TemplateDocument);
		if (before && after) {
			// A rename (two names swapped too) is carried; the same names with none renamed is a box moved or reshaped.
			const renamed = renamedColumns(b.crator as TemplateDocument["crator"], side.crator as TemplateDocument["crator"]);
			if (renamed.size && isRename(before, after, renamed)) {
				renames.push(renamed);
				continue;
			}
			if (!renamed.size && before.size === after.size && [...before].every((name) => after.has(name))) continue;
		}
		for (const label of [content.label, columns.label]) if (!conflicts.includes(label)) conflicts.push(label);
	}
	if (conflicts.length) return { ok: false, conflicts, mine: mineChanged, theirs: theirsChanged };
	const merged = JSON.parse(JSON.stringify(t)) as Doc;
	for (const group of take) for (const slot of group.slots) write(merged, slot, read(m, slot));
	// A rename on one side carried into the column order the other side saved, as the drawer carries its own.
	for (const renamed of renames) merged.crator = withRenamedColumns(merged.crator as TemplateDocument["crator"], renamed) as Doc["crator"];
	return { ok: true, document: merged as unknown as TemplateDocument, mine: mineChanged, theirs: theirsChanged };
}
