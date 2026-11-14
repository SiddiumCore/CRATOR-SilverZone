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
 * Some groups refer to each other, so one changed on one side and the other on the other side is not simply combined:
 *
 * - the column order, titles and left-out columns name columns, and the boxes and bubble blocks make them (review
 *   finding F4: a rename in one tab merged with an order saved on the Results screen that named the old column, so the
 *   renamed column was written, untitled, at the end). When one side changed the column names (its boxes) and the other
 *   the column order, an unambiguous rename is carried into that order, as the drawer carries its own
 *   (``withRenamedColumns``); a column added or removed, a rename that cannot be told apart, or boxes replaced under a
 *   Layers order the other side arranged (``layerOrder`` names boxes by id) is a conflict;
 * - ``LINKED_GROUPS``: the boxes sit on the sheet (its page size, alignment and picture), and a designed template's
 *   boxes and sheet are made from its design. What the two sides make of such a pair together must be what one of the
 *   two people saved, else it is a conflict: boxes moved in one tab are never combined with a sheet changed in another,
 *   a person looks at the boxes on the new sheet. A new picture may leave the document as it was (the same page and
 *   rectangle), so the pictures' revisions (``Pictures``) count as part of the sheet.
 *
 * Every other pair is independent: the reading settings are the template's own (unclear-mark margin, light marks,
 * second mark, the standard or legacy checks, free-text handwriting instructions), naming no box or column; the name
 * and description name nothing; the column order does not depend on the sheet, the reading settings or the design
 * (a design that makes other columns changes the boxes too, and the first rule applies).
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

/** Groups that refer to each other (ids of ``MERGE_GROUPS``): combined only as one of the two sides saved them. */
export const LINKED_GROUPS: ReadonlyArray<readonly [string, string]> = [
	// The boxes were placed on the sheet as it was: on another page size, alignment or picture they are looked at again.
	["sheet", "content"],
	// A designed template's boxes and sheet are made from its design (src/design/compile.py).
	["design", "content"],
	["design", "sheet"],
];

/** The revision of the sheet's pictures (``pictureRevision`` of a template summary, src/generic/library.py) as the tab
 * read them (``base``), as they are now (``theirs``) and as this tab saves them (``mine``: a new sheet's id, else
 * left out). ``base`` left out: not known, the pictures are not compared. */
export type Pictures = { base?: string | null; mine?: string | null; theirs?: string | null };

export type MergeOutcome =
	| { ok: true; document: TemplateDocument; mine: string[]; theirs: string[] }
	| { ok: false; conflicts: string[]; mine: string[]; theirs: string[] };

type Doc = Record<string, unknown> & { crator?: Record<string, unknown> };
type Slot = { place: "top" | "crator" | "picture"; key: string };
/** A document and the revision of its sheet's pictures (undefined: not compared). */
type Side = { doc: Doc; picture?: string | null };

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

function read(side: Side, slot: Slot): unknown {
	if (slot.place === "picture") return side.picture;
	return slot.place === "top" ? side.doc[slot.key] : side.doc.crator?.[slot.key];
}

function write(doc: Doc, slot: Slot, value: unknown): void {
	if (slot.place === "picture") return; // the agent keeps the pictures on disk, or takes this tab's new sheet
	const target = slot.place === "top" ? doc : (doc.crator ??= {});
	if (value === undefined) delete target[slot.key];
	else target[slot.key] = JSON.parse(JSON.stringify(value));
}

/** The groups of these documents: the known ones (in ``MERGE_GROUPS`` order), then one of its own for every other key
 * (never merged). ``pictures``: the sheet's pictures are part of the sheet group. */
function groupsOf(documents: Doc[], pictures = false): Array<{ label: string; slots: Slot[]; known: boolean }> {
	const legacy = documents.some((doc) => doc.crator?.source === "legacy");
	const placed = new Set<string>();
	const groups = MERGE_GROUPS.map((group) => {
		const slots: Slot[] = [...(group.top ?? []).map((key) => ({ place: "top" as const, key })), ...(group.crator ?? []).map((key) => ({ place: "crator" as const, key }))];
		if (pictures && group.id === "sheet") slots.push({ place: "picture", key: "pictures" });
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
	const a: Side = { doc: base as unknown as Doc };
	const b: Side = { doc: doc as unknown as Doc };
	return groupsOf([a.doc, b.doc])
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

/** The ids of a document's boxes and bubble blocks (``layerOrder``, the drawer's Layers order, names them by id). */
function itemIds(doc: Doc): string {
	const items = [doc.crator?.fields, doc.crator?.zones].flatMap((list) => (Array.isArray(list) ? list : []));
	return canonical(items.map((item) => String((item as { id?: unknown } | null)?.id ?? "")).sort());
}

/** Whether ``renamed`` (old -> new) turns exactly ``before`` into ``after``, each name to one name. */
function isRename(before: Set<string>, after: Set<string>, renamed: Map<string, string>): boolean {
	if (![...renamed.keys()].every((name) => before.has(name))) return false;
	const moved = new Set([...before].map((name) => renamed.get(name) ?? name));
	return moved.size === before.size && moved.size === after.size && [...moved].every((name) => after.has(name));
}

export function mergeTemplates(base: TemplateDocument, mine: TemplateDocument, theirs: TemplateDocument, pictures: Pictures = {}): MergeOutcome {
	const known = pictures.base !== undefined;
	const picture = (value: string | null | undefined) => (!known ? undefined : value === undefined ? pictures.base : value);
	const b: Side = { doc: base as unknown as Doc, picture: picture(pictures.base) };
	const m: Side = { doc: mine as unknown as Doc, picture: picture(pictures.mine) };
	const t: Side = { doc: theirs as unknown as Doc, picture: picture(pictures.theirs) };
	const groups = groupsOf([b.doc, m.doc, t.doc], known);
	const changed = (side: Side, group: { slots: Slot[] }) => group.slots.some((slot) => canonical(read(side, slot)) !== canonical(read(b, slot)));
	const same = (group: { slots: Slot[] }) => group.slots.every((slot) => canonical(read(m, slot)) === canonical(read(t, slot)));
	const byId = (id: string) => groups[MERGE_GROUPS.findIndex((group) => group.id === id)];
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
			if (!same(group)) conflicts.push(group.label);
			continue;
		}
		if (here) take.push(group);
	}
	const conflict = (...labels: string[]) => {
		for (const label of labels) if (!conflicts.includes(label)) conflicts.push(label);
	};
	// Linked groups: the pair as combined must be as one of the two sides saved it (what it changed of the two, the
	// other side left as it was or changed the same way); else neither person saw the combination.
	for (const [x, y] of LINKED_GROUPS.map(([one, two]) => [byId(one), byId(two)])) {
		if (conflicts.includes(x.label) || conflicts.includes(y.label)) continue; // asked about already
		const saw = (other: Side) => [x, y].every((group) => !changed(other, group) || same(group));
		if (!saw(t) && !saw(m)) conflict(x.label, y.label);
	}
	// The boxes on one side, the column order on the other: the column names must agree (F4).
	const [content, columns] = [byId("content"), byId("columns")];
	const renames: Array<Map<string, string>> = [];
	for (const [side, other] of [[m, t], [t, m]]) {
		if (!changed(side, content) || changed(side, columns) || !changed(other, columns) || changed(other, content)) continue;
		const before = columnNames(base);
		const after = columnNames(side.doc as unknown as TemplateDocument);
		// Boxes deleted and drawn again keep their names but not their ids, which a Layers order arranged there names.
		const layers = itemIds(side.doc) === itemIds(b.doc) || canonical(other.doc.crator?.layerOrder) === canonical(b.doc.crator?.layerOrder);
		if (before && after && layers) {
			// A rename (two names swapped too) is carried; the same names with none renamed is a box moved or reshaped.
			const renamed = renamedColumns(b.doc.crator as TemplateDocument["crator"], side.doc.crator as TemplateDocument["crator"]);
			if (renamed.size && isRename(before, after, renamed)) {
				renames.push(renamed);
				continue;
			}
			if (!renamed.size && before.size === after.size && [...before].every((name) => after.has(name))) continue;
		}
		conflict(content.label, columns.label);
	}
	if (conflicts.length) return { ok: false, conflicts, mine: mineChanged, theirs: theirsChanged };
	const merged = JSON.parse(JSON.stringify(t.doc)) as Doc;
	for (const group of take) for (const slot of group.slots) write(merged, slot, read(m, slot));
	// A rename on one side carried into the column order the other side saved, as the drawer carries its own.
	for (const renamed of renames) merged.crator = withRenamedColumns(merged.crator as TemplateDocument["crator"], renamed) as Doc["crator"];
	return { ok: true, document: merged as unknown as TemplateDocument, mine: mineChanged, theirs: theirsChanged };
}
