import { test } from "node:test";
import assert from "node:assert/strict";
import type { TemplateDocument } from "../src/api/platform";
import { renamedColumns, withRenamedColumns } from "../src/editor/model";
import { canonical, changedGroups, columnNames, LINKED_GROUPS, MERGE_GROUPS, mergeTemplates, type Pictures } from "../src/lib/templateMerge";

// An Edit template tab's changes and a save made elsewhere meanwhile (owner, 14 November 2026): merged only when they
// touch different groups; anything else, and anything that cannot be classified, goes to the person.

type Doc = Record<string, unknown> & { crator: Record<string, unknown> };
const doc = (value: unknown) => value as TemplateDocument;
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

const BASE: Doc = {
	pageDimensions: [1240, 1754],
	preProcessors: [{ name: "CropOnMarkers", options: {} }],
	fieldBlocks: { Q: { origin: [1, 2] } },
	outputColumns: ["Q1"],
	emptyValue: "",
	crator: {
		id: "final",
		name: "Final",
		description: "",
		updated: "2026-11-12T10:49:34+00:00",
		fields: [{ id: "f1", name: "Q", origin: [10, 10] }],
		zones: [{ id: "z1", name: "Code", rect: [1, 2, 3, 4] }],
		groups: [],
		columns: ["Q1", "Code"],
		layerOrder: ["f1", "z1"],
		review: { lowConfidenceMargin: 8 },
		processing: { width: 1240, height: 1754 },
		referenceFull: { file: "reference_full.jpg", rect: [0, 0, 10, 10] },
	},
};

test("the owner's case: an order saved on Results while a box was moved in the tab; both are kept", () => {
	const theirs = clone(BASE);
	theirs.crator.resultLayout = [{ fixed: "path" }, "Q1", "Code"];
	theirs.crator.resultTitles = { fixed: { path: "FILENM" } };
	theirs.crator.columns = ["Code", "Q1"];
	theirs.crator.updated = "2026-11-14T01:00:00+00:00";
	const mine = clone(BASE);
	(mine.crator.zones as Array<{ rect: number[] }>)[0].rect = [5, 6, 7, 8];
	const outcome = mergeTemplates(doc(BASE), doc(mine), doc(theirs));
	assert.equal(outcome.ok, true);
	if (!outcome.ok) return;
	const merged = outcome.document as unknown as Doc;
	assert.deepEqual(merged.crator.resultLayout, theirs.crator.resultLayout);
	assert.deepEqual(merged.crator.resultTitles, theirs.crator.resultTitles);
	assert.deepEqual(merged.crator.columns, ["Code", "Q1"]);
	assert.deepEqual((merged.crator.zones as Array<{ rect: number[] }>)[0].rect, [5, 6, 7, 8]);
	assert.equal(merged.crator.updated, theirs.crator.updated);
	assert.deepEqual(outcome.theirs, ["the column order, titles and columns left out"]);
	assert.deepEqual(outcome.mine, ["the bubble blocks and boxes"]);
});

test("both changed the column order differently: a conflict, nothing merged", () => {
	const theirs = clone(BASE);
	theirs.crator.resultLayout = [{ fixed: "path" }];
	const mine = clone(BASE);
	mine.crator.layerOrder = ["z1", "f1"]; // a layer dragged in the tab
	const outcome = mergeTemplates(doc(BASE), doc(mine), doc(theirs));
	assert.equal(outcome.ok, false);
	if (!outcome.ok) assert.deepEqual(outcome.conflicts, ["the column order, titles and columns left out"]);
});

test("the same change on both sides is no conflict", () => {
	const mine = clone(BASE);
	const theirs = clone(BASE);
	mine.crator.description = "Maths";
	theirs.crator.description = "Maths";
	const outcome = mergeTemplates(doc(BASE), doc(mine), doc(theirs));
	assert.equal(outcome.ok, true);
});

test("a key that is in no group is never merged, whichever side changed it", () => {
	for (const side of ["mine", "theirs"] as const) {
		const mine = clone(BASE);
		const theirs = clone(BASE);
		(side === "mine" ? mine : theirs).crator.somethingNew = { x: 1 };
		mine.crator.description = "Mine";
		const outcome = mergeTemplates(doc(BASE), doc(mine), doc(theirs));
		assert.equal(outcome.ok, false, side);
		if (!outcome.ok) assert.deepEqual(outcome.conflicts, ["the setting “somethingNew”"]);
	}
	const theirs = clone(BASE);
	theirs.emptyValue = "-";
	const mine = clone(BASE);
	mine.crator.description = "Mine";
	assert.equal(mergeTemplates(doc(BASE), doc(mine), doc(theirs)).ok, false);
});

test("the agent's own keys and the engine blocks it makes are taken from the saved template, not compared", () => {
	const theirs = clone(BASE);
	theirs.crator.updated = "later";
	theirs.fieldBlocks = { Q: { origin: [9, 9] } };
	theirs.outputColumns = ["Q1", "Q2"];
	const mine = clone(BASE);
	mine.crator.updated = "stale";
	mine.fieldBlocks = { stale: true };
	mine.crator.name = "Renamed";
	const outcome = mergeTemplates(doc(BASE), doc(mine), doc(theirs));
	assert.equal(outcome.ok, true);
	if (!outcome.ok) return;
	const merged = outcome.document as unknown as Doc;
	assert.equal(merged.crator.updated, "later");
	assert.deepEqual(merged.fieldBlocks, theirs.fieldBlocks);
	assert.equal(merged.crator.name, "Renamed");
});

test("a legacy template's engine blocks are its own: a change to them is never merged", () => {
	const base = clone(BASE);
	base.crator.source = "legacy";
	const theirs = clone(base);
	theirs.fieldBlocks = { Q: { origin: [9, 9] } };
	const mine = clone(base);
	mine.crator.description = "Mine";
	assert.equal(mergeTemplates(doc(base), doc(mine), doc(theirs)).ok, false);
});

test("the order of an object's keys is not a change", () => {
	const theirs = clone(BASE);
	theirs.crator.review = { lowConfidenceMargin: 8 };
	theirs.crator = Object.fromEntries(Object.entries(theirs.crator).reverse());
	assert.equal(canonical({ a: 1, b: [{ c: 2, d: 3 }] }), canonical({ b: [{ d: 3, c: 2 }], a: 1 }));
	assert.deepEqual(changedGroups(doc(BASE), doc(theirs)), []);
});

// --------------------------------------------------------------------------------- generated cases
// Many random edits on both sides. The invariant: when the merge goes ahead, every key either side changed has that
// side's value in the result (nothing anyone changed is lost without the dialog), and a key neither changed is as it
// was; when it does not, there really was an overlap or an unclassified change. Also: it never refuses two changes
// that touch different known groups.

const KNOWN_CRATOR = MERGE_GROUPS.flatMap((group) => group.crator ?? []);
const KNOWN_TOP = MERGE_GROUPS.flatMap((group) => group.top ?? []);
const UNKNOWN_CRATOR = ["somethingNew", "infoMode"];
const UNKNOWN_TOP = ["emptyValue", "infoExtraction"];
const AGENT = ["updated", "created", "schema", "id"];
const DERIVED = ["fieldBlocks", "outputColumns", "bubbleDimensions", "customLabels"];

function seeded(seed: number) {
	let state = seed >>> 0;
	return () => {
		state = (state + 0x6d2b79f5) >>> 0;
		let value = state;
		value = Math.imul(value ^ (value >>> 15), value | 1);
		value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
		return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
	};
}

function pick<T>(random: () => number, items: readonly T[]): T {
	return items[Math.floor(random() * items.length)];
}

const VALUES = [undefined, 1, 2, "x", "y", [1, 2], [2, 1], { a: 1 }, { a: 2 }, { b: [1] }];

function randomDoc(random: () => number, legacy: boolean): Doc {
	const crator: Record<string, unknown> = {};
	for (const key of [...KNOWN_CRATOR, ...AGENT]) if (random() < 0.7) crator[key] = clone(pick(random, VALUES.slice(1)));
	if (legacy) crator.source = "legacy";
	const top: Record<string, unknown> = {};
	for (const key of [...KNOWN_TOP, ...DERIVED]) if (random() < 0.7) top[key] = clone(pick(random, VALUES.slice(1)));
	return { ...top, crator } as Doc;
}

function edit(random: () => number, base: Doc, edits: number): Doc {
	const next = clone(base);
	for (let count = 0; count < edits; count++) {
		const where = random();
		const chosen = pick(random, VALUES);
		const value = chosen === undefined ? undefined : clone(chosen);
		const set = (target: Record<string, unknown>, key: string) => {
			if (value === undefined) delete target[key];
			else target[key] = value;
		};
		if (where < 0.55) set(next.crator, pick(random, KNOWN_CRATOR));
		else if (where < 0.65) set(next, pick(random, KNOWN_TOP));
		else if (where < 0.75) set(next.crator, pick(random, AGENT));
		else if (where < 0.85) set(next, pick(random, DERIVED));
		else if (where < 0.93) set(next.crator, pick(random, UNKNOWN_CRATOR));
		else set(next, pick(random, UNKNOWN_TOP));
	}
	return next;
}

type Slot = { place: "top" | "crator"; key: string };
const read = (value: Doc, slot: Slot) => (slot.place === "top" ? value[slot.key] : value.crator?.[slot.key]);
// The sheet's pictures, for the checks only: a key of its own in the sheet group (never in a merged document).
const PICTURES = "\u0000pictures";
const withPictures = (value: Doc, picture: string | null | undefined): Doc => (picture === undefined ? value : { ...value, [PICTURES]: picture });

test("generated: nothing either side changed is lost without the dialog (20,000 cases)", () => {
	const random = seeded(14112026);
	let merged = 0;
	let refused = 0;
	for (let round = 0; round < 20000; round++) {
		const legacy = random() < 0.1;
		const base = randomDoc(random, legacy);
		const mine = edit(random, base, Math.floor(random() * 4));
		const theirs = edit(random, base, Math.floor(random() * 4));
		if (legacy) {
			mine.crator.source = "legacy";
			theirs.crator.source = "legacy";
		}
		// Half the rounds know the sheet's pictures: a new sheet in this tab, a new picture saved elsewhere, or neither.
		const pictures: Pictures = random() < 0.5 ? {} : { base: pick(random, ["p1", "p2", null]) };
		if (pictures.base !== undefined && random() < 0.2) pictures.mine = "new sheet";
		if (pictures.base !== undefined) pictures.theirs = random() < 0.2 ? "p3" : pictures.base;
		const outcome = mergeTemplates(doc(base), doc(mine), doc(theirs), pictures);
		const keys: Slot[] = [];
		for (const value of [base, mine, theirs]) {
			for (const key of Object.keys(value)) if (key !== "crator") keys.push({ place: "top", key });
			for (const key of Object.keys(value.crator ?? {})) keys.push({ place: "crator", key });
		}
		const known = pictures.base !== undefined;
		if (known) keys.push({ place: "top", key: PICTURES });
		const [b, m, t] = known ? [withPictures(base, pictures.base), withPictures(mine, pictures.mine ?? pictures.base), withPictures(theirs, pictures.theirs)] : [base, mine, theirs];
		const changed = (side: Doc, slot: Slot) => canonical(read(side, slot)) !== canonical(read(b, slot));
		const agentOwned = (slot: Slot) => (slot.place === "crator" && AGENT.includes(slot.key)) || (slot.place === "top" && DERIVED.includes(slot.key) && !legacy);
		const groupOf = (slot: Slot) =>
			slot.place === "top" && slot.key === PICTURES
				? "sheet"
				: (MERGE_GROUPS.find((group) => (slot.place === "top" ? group.top ?? [] : group.crator ?? []).includes(slot.key))?.id ?? `other:${slot.place}:${slot.key}`);
		const groups = new Map<string, Slot[]>();
		for (const slot of keys) if (!agentOwned(slot)) groups.set(groupOf(slot), [...(groups.get(groupOf(slot)) ?? []), slot]);
		const touched = (side: Doc, id: string) => (groups.get(id) ?? []).some((slot) => changed(side, slot));
		const agree = (id: string) => (groups.get(id) ?? []).every((slot) => canonical(read(m, slot)) === canonical(read(t, slot)));
		// A linked pair as one side saved it: what the other side changed of the two, this side has the same.
		const saw = (other: Doc, ids: readonly string[]) => ids.every((id) => !touched(other, id) || agree(id));
		if (outcome.ok) {
			merged++;
			const result = outcome.document as unknown as Doc;
			// The pictures written: this tab's new sheet, else the ones on disk (saved elsewhere or as read).
			const written = known ? withPictures(result, touched(m, "sheet") && canonical(read(m, { place: "top", key: PICTURES })) !== canonical(read(b, { place: "top", key: PICTURES })) ? (pictures.mine ?? pictures.base) : pictures.theirs) : result;
			for (const pair of LINKED_GROUPS) {
				const slots = pair.flatMap((id) => groups.get(id) ?? []);
				const as = (side: Doc) => slots.every((slot) => canonical(read(written, slot)) === canonical(read(side, slot)));
				assert.ok(as(m) || as(t), `${pair.join(" and ")} merged as neither side saved them`);
			}
			for (const slot of keys) {
				if (slot.key === PICTURES) continue; // checked above: the pictures are not in the document
				if (agentOwned(slot)) {
					assert.equal(canonical(read(result, slot)), canonical(read(theirs, slot)), `agent key ${slot.key}`);
					continue;
				}
				assert.ok(!groupOf(slot).startsWith("other:") || (!changed(mine, slot) && !changed(theirs, slot)), `unclassified ${slot.key} merged`);
				if (changed(mine, slot)) assert.equal(canonical(read(result, slot)), canonical(read(mine, slot)), `mine lost: ${slot.key}`);
				else if (changed(theirs, slot)) assert.equal(canonical(read(result, slot)), canonical(read(theirs, slot)), `theirs lost: ${slot.key}`);
				else assert.equal(canonical(read(result, slot)), canonical(read(base, slot)), `untouched changed: ${slot.key}`);
			}
		} else {
			refused++;
			// A real reason: an unclassified change, or a group both changed with different results.
			const reason = [...groups.entries()].some(([id, slots]) => {
				const here = slots.some((slot) => changed(m, slot));
				const there = slots.some((slot) => changed(t, slot));
				if (id.startsWith("other:")) return here || there;
				return here && there && slots.some((slot) => canonical(read(m, slot)) !== canonical(read(t, slot)));
			});
			// Or (F4): one side's boxes against the other side's column order, the column names not shown to agree.
			const crossed = [[m, t], [t, m]].some(([a, o]) => touched(a, "content") && !touched(a, "columns") && touched(o, "columns") && !touched(o, "content"));
			// Or a linked pair (the sheet, the boxes, the design) that neither side saved as it would be combined.
			const linked = LINKED_GROUPS.some((pair) => !saw(t, pair) && !saw(m, pair));
			assert.ok(reason || crossed || linked, "refused without an overlap, an unclassified change, boxes against a column order or a linked pair");
			assert.ok(outcome.conflicts.length > 0);
		}
	}
	// Both outcomes were exercised in quantity.
	assert.ok(merged > 3000 && refused > 3000, `merged ${merged}, refused ${refused}`);
});

// ------------------------------------------------------------------------------------------- review finding F4
// Column names tie the boxes (content) to the column order (columns): a rename, an added or a removed box on one side
// against a column order saved on the other must never give a template whose order, titles or left-out columns name a
// column the boxes no longer make, or that lacks one they now make, without the person being asked.

type Meta = TemplateDocument["crator"];
const barcode = (id: string, name: string) => ({ id, kind: "barcode", name, rect: [10, 10, 100, 40] });
const BOXES: Doc = { pageDimensions: [1240, 1620], crator: { schema: 3, name: "T", id: "t1", fields: [], zones: [barcode("z1", "Roll"), barcode("z2", "Whatsapp")], layerOrder: ["z1", "z2"] } };
const ORDER_SAVED_ON_RESULTS = (doc: Doc): Doc => {
	const next = clone(doc);
	next.crator.columns = ["Whatsapp", "Roll"];
	next.crator.resultHidden = { columns: ["Whatsapp"] };
	next.crator.resultTitles = { columns: { Whatsapp: "WA" } };
	next.crator.resultLayout = [{ fixed: "file" }, "Whatsapp", "Roll", { fixed: "error" }, { fixed: "status" }, { fixed: "notes" }, { fixed: "folder" }, { fixed: "path" }];
	next.crator.layerOrder = ["z2", "z1"];
	return next;
};
const renamedInTheDrawer = (doc: Doc, id: string, name: string): Doc => {
	const next = clone(doc);
	(next.crator.zones as Array<{ id: string; name: string }>).find((zone) => zone.id === id)!.name = name;
	next.crator = withRenamedColumns(next.crator as Meta, renamedColumns(doc.crator as Meta, next.crator as Meta)) as Doc["crator"];
	return next;
};

test("F4: a rename in this tab and an order saved on Results that names the old column: the rename is carried into it", () => {
	const outcome = mergeTemplates(doc(BOXES), doc(renamedInTheDrawer(BOXES, "z2", "WhatsApp_No")), doc(ORDER_SAVED_ON_RESULTS(BOXES)));
	assert.equal(outcome.ok, true);
	if (!outcome.ok) return;
	const merged = outcome.document.crator;
	assert.deepEqual(merged.zones.map((zone) => zone.name), ["Roll", "WhatsApp_No"]);
	assert.deepEqual(merged.columns, ["WhatsApp_No", "Roll"]);
	assert.deepEqual(merged.resultHidden, { columns: ["WhatsApp_No"] });
	assert.deepEqual(merged.resultTitles, { columns: { WhatsApp_No: "WA" } });
	assert.ok(merged.resultLayout?.includes("WhatsApp_No") && !merged.resultLayout?.includes("Whatsapp"));
});

test("F4: the mirror (renamed in the other tab, the order saved in this one): carried the same way", () => {
	const outcome = mergeTemplates(doc(BOXES), doc(ORDER_SAVED_ON_RESULTS(BOXES)), doc(renamedInTheDrawer(BOXES, "z2", "WhatsApp_No")));
	assert.equal(outcome.ok, true);
	if (!outcome.ok) return;
	assert.deepEqual(outcome.document.crator.resultHidden, { columns: ["WhatsApp_No"] });
	assert.deepEqual(outcome.document.crator.columns, ["WhatsApp_No", "Roll"]);
});

test("F4: a box removed, or a box added, against an order saved on the other side: the person is asked", () => {
	const removed = clone(BOXES);
	removed.crator.zones = [barcode("z1", "Roll")];
	removed.crator.layerOrder = ["z1"];
	const added = clone(BOXES);
	added.crator.zones = [...(BOXES.crator.zones as object[]), barcode("z3", "Email")];
	for (const [mine, theirs] of [
		[removed, ORDER_SAVED_ON_RESULTS(BOXES)],
		[ORDER_SAVED_ON_RESULTS(BOXES), removed],
		[added, ORDER_SAVED_ON_RESULTS(BOXES)],
		[ORDER_SAVED_ON_RESULTS(BOXES), added],
	]) {
		const outcome = mergeTemplates(doc(BOXES), doc(mine), doc(theirs));
		assert.equal(outcome.ok, false);
		if (!outcome.ok) assert.ok(outcome.conflicts.includes("the column order, titles and columns left out"));
	}
});

test("F4: a box moved (no name changed) against an order saved on the other side still merges", () => {
	const moved = clone(BOXES);
	(moved.crator.zones as Array<{ rect: number[] }>)[0].rect = [20, 20, 100, 40];
	const outcome = mergeTemplates(doc(BOXES), doc(moved), doc(ORDER_SAVED_ON_RESULTS(BOXES)));
	assert.equal(outcome.ok, true);
});

test("F4: two names swapped is a rename too, carried exactly", () => {
	const swapped = clone(BOXES);
	(swapped.crator.zones as Array<{ name: string }>)[0].name = "Whatsapp";
	(swapped.crator.zones as Array<{ name: string }>)[1].name = "Roll";
	const outcome = mergeTemplates(doc(BOXES), doc(swapped), doc(ORDER_SAVED_ON_RESULTS(BOXES)));
	assert.equal(outcome.ok, true);
	if (outcome.ok) assert.deepEqual(outcome.document.crator.resultHidden, { columns: ["Roll"] });
});

function isPureRename(before: Set<string>, after: Set<string>, renamed: Map<string, string>): boolean {
	if (![...renamed.keys()].every((name) => before.has(name))) return false;
	const moved = new Set([...before].map((name) => renamed.get(name) ?? name));
	return moved.size === before.size && moved.size === after.size && [...moved].every((name) => after.has(name));
}

// Generated: renames, added and removed boxes on one side against column-order changes on the other (and the reverse),
// with other edits mixed in. The invariant: when the merge goes ahead, the column order, titles and left-out columns name
// only columns the merged boxes make, and when one side's boxes changed the column names while the other side saved a
// column order, the change was a rename and the merged order is the other side's with that rename applied.
test("F4 generated: renames, added and removed boxes against column-order changes (6,000 cases)", () => {
	const random = seeded(4112026);
	const POOL = ["Roll", "Name", "Email", "Mobile", "Class", "Section", "Paper", "Code", "School", "Parent"];
	const namesIn = (meta: Doc["crator"]) => {
		const out: string[] = [...((meta.columns as string[] | undefined) ?? [])];
		for (const item of (meta.resultLayout as unknown[] | undefined) ?? []) if (typeof item === "string") out.push(item);
		out.push(...Object.keys(((meta.resultTitles as { columns?: Record<string, string> } | undefined)?.columns) ?? {}));
		out.push(...(((meta.resultHidden as { columns?: string[] } | undefined)?.columns) ?? []));
		return out;
	};
	const columnsGroup = (meta: Doc["crator"]) => canonical(["columns", "layerOrder", "resultLayout", "resultTitles", "resultHidden"].map((key) => meta[key]));
	const order = (names: string[], meta: Doc["crator"], zoneIds: string[]) => {
		const shuffled = [...names].sort(() => random() - 0.5);
		meta.columns = shuffled;
		if (random() < 0.6) meta.resultHidden = { columns: shuffled.filter(() => random() < 0.4) };
		if (random() < 0.6) meta.resultTitles = { columns: Object.fromEntries(shuffled.filter(() => random() < 0.4).map((name) => [name, `${name} title`])) };
		if (random() < 0.5) meta.resultLayout = [{ fixed: "path" }, ...shuffled, { fixed: "file" }];
		meta.layerOrder = [...zoneIds].sort(() => random() - 0.5);
	};
	let merged = 0;
	let asked = 0;
	for (let round = 0; round < 6000; round++) {
		const count = 2 + Math.floor(random() * 4);
		const names = [...POOL].sort(() => random() - 0.5).slice(0, count);
		const base: Doc = { pageDimensions: [1240, 1620], crator: { schema: 3, name: "T", fields: [], zones: names.map((name, index) => barcode(`z${index}`, name)) } };
		if (random() < 0.5) order(names, base.crator, names.map((_, index) => `z${index}`));
		// The boxes side: a rename (as the drawer does it), a box added, a box removed, or a box moved.
		let boxes = clone(base);
		const kind = Math.floor(random() * 4);
		const zones = boxes.crator.zones as Array<{ id: string; name: string; rect: number[] }>;
		if (kind === 0) {
			const target = zones[Math.floor(random() * zones.length)];
			const fresh = POOL.find((name) => !zones.some((zone) => zone.name === name)) ?? "Renamed";
			boxes = renamedInTheDrawer(base, target.id, random() < 0.2 ? zones[(zones.indexOf(target) + 1) % zones.length].name : fresh);
		} else if (kind === 1) {
			zones.push(barcode(`z${zones.length + 7}`, POOL.find((name) => !zones.some((zone) => zone.name === name)) ?? "Added") as never);
		} else if (kind === 2) {
			zones.splice(Math.floor(random() * zones.length), 1);
		} else {
			zones[0].rect = [30, 30, 100, 40];
		}
		// The order side: a column order saved (on Results, or in another tab's Columns).
		const ordered = clone(base);
		order(names, ordered.crator, names.map((_, index) => `z${index}`));
		const [mine, theirs] = random() < 0.5 ? [boxes, ordered] : [ordered, boxes];
		const outcome = mergeTemplates(doc(base), doc(mine), doc(theirs));
		const boxesNames = columnNames(doc(boxes)) as Set<string>;
		const baseNames = columnNames(doc(base)) as Set<string>;
		const renamed = renamedColumns(base.crator as Meta, boxes.crator as Meta);
		const namesChanged = renamed.size > 0 || boxesNames.size !== baseNames.size || [...boxesNames].some((name) => !baseNames.has(name));
		const boxesChangedOrder = columnsGroup(boxes.crator) !== columnsGroup(base.crator);
		const orderChanged = columnsGroup(ordered.crator) !== columnsGroup(base.crator);
		if (outcome.ok) {
			merged++;
			const result = outcome.document as unknown as Doc;
			assert.ok(!(boxesChangedOrder && orderChanged), `both changed the column order and it merged (round ${round})`);
			if (orderChanged && !boxesChangedOrder) {
				// The other side's order is in the result: it may only name columns the merged boxes make, and when the
				// boxes changed the names, that change was a rename carried into it (never a box added or removed).
				const made = columnNames(outcome.document) as Set<string>;
				for (const name of namesIn(result.crator)) assert.ok(made.has(name), `the order names ${name}, which no box makes (round ${round})`);
				if (namesChanged) {
					assert.ok(renamed.size > 0 && isPureRename(baseNames, boxesNames, renamed), `names added or removed merged without asking (round ${round})`);
					assert.equal(columnsGroup(result.crator), columnsGroup(withRenamedColumns(ordered.crator as Meta, renamed) as Doc["crator"]), `the rename was not carried (round ${round})`);
				} else {
					assert.equal(columnsGroup(result.crator), columnsGroup(ordered.crator), `the order changed in the merge (round ${round})`);
				}
			}
		} else {
			asked++;
			assert.ok((boxesChangedOrder && orderChanged) || (namesChanged && orderChanged && !boxesChangedOrder),
				`asked although nothing ties the two changes (round ${round})`);
		}
	}
	assert.ok(merged > 1000 && asked > 1000, `merged ${merged}, asked ${asked}`);
});

// ------------------------------------------------------------------------------------------ the pairs of groups
// Which groups refer to each other (14 November 2026). The boxes sit on the sheet and a designed template's boxes and
// sheet are made from its design: one changed on one side and the other on the other side is a conflict, a person looks
// at the boxes on the new sheet. The column order names the boxes' columns (F4 above). Every other pair is independent.

const FULL: Doc = {
	pageDimensions: [1240, 1620],
	preProcessors: [{ name: "CropOnMarkers", options: { relativePath: "omr_marker.jpg" } }],
	crator: {
		schema: 3,
		id: "t1",
		name: "T",
		description: "",
		source: "designer",
		fields: [],
		zones: [barcode("z1", "Roll"), barcode("z2", "Whatsapp")],
		groups: [],
		columns: ["Roll", "Whatsapp"],
		layerOrder: ["z1", "z2"],
		review: { lowConfidenceMargin: 8 },
		validation: "standard",
		processing: { width: 1240, height: 1620 },
		reference: "reference.jpg",
		referenceFull: { file: "reference_full.jpg", rect: [-62, -81, 1364, 1782] },
		design: { name: "T", elements: [] },
	},
};

/** One change a person makes to each group. */
const CHANGE: Record<string, (value: Doc) => void> = {
	columns: (value) => (value.crator.resultTitles = { columns: { Roll: "ROLL NO" } }),
	content: (value) => ((value.crator.zones as Array<{ rect: number[] }>)[0].rect = [20, 20, 100, 40]),
	reading: (value) => {
		value.crator.review = { lowConfidenceMargin: 12 };
		value.crator.handwritingInstructions = "Capital letters only";
	},
	details: (value) => (value.crator.description = "Term 2"),
	sheet: (value) => {
		value.pageDimensions = [1654, 2160];
		value.crator.processing = { width: 1654, height: 2160 };
	},
	design: (value) => (value.crator.design = { name: "T", elements: [{ id: "e1", type: "text", text: "Term 2" }] }),
};
const changedBy = (id: string): Doc => {
	const next = clone(FULL);
	CHANGE[id](next);
	return next;
};
const labelOf = (id: string) => MERGE_GROUPS.find((group) => group.id === id)!.label;
const keysOf = (id: string): Slot[] => {
	const group = MERGE_GROUPS.find((item) => item.id === id)!;
	return [...(group.top ?? []).map((key) => ({ place: "top" as const, key })), ...(group.crator ?? []).map((key) => ({ place: "crator" as const, key }))];
};

test("the linked pairs are the sheet and the boxes, the design and the boxes, the design and the sheet", () => {
	assert.deepEqual(LINKED_GROUPS, [["sheet", "content"], ["design", "content"], ["design", "sheet"]]);
	assert.deepEqual(Object.keys(CHANGE).sort(), MERGE_GROUPS.map((group) => group.id).sort());
});

const ids = MERGE_GROUPS.map((group) => group.id);
for (const [index, one] of ids.entries()) {
	for (const two of ids.slice(index + 1)) {
		const linked = LINKED_GROUPS.some(([x, y]) => (x === one && y === two) || (x === two && y === one));
		test(`pair ${one} and ${two}: ${linked ? "a conflict, whichever side changed which" : "independent, both changes kept"}`, () => {
			for (const [mine, theirs] of [[changedBy(one), changedBy(two)], [changedBy(two), changedBy(one)]]) {
				const outcome = mergeTemplates(doc(FULL), doc(mine), doc(theirs));
				if (linked) {
					assert.equal(outcome.ok, false);
					if (!outcome.ok) assert.deepEqual([...outcome.conflicts].sort(), [labelOf(one), labelOf(two)].sort());
					continue;
				}
				assert.equal(outcome.ok, true, outcome.ok ? "" : outcome.conflicts.join("; "));
				if (!outcome.ok) continue;
				const result = outcome.document as unknown as Doc;
				for (const [id, side] of [[one, changedBy(one)], [two, changedBy(two)]] as const) {
					for (const slot of keysOf(id)) assert.equal(canonical(read(result, slot)), canonical(read(side, slot)), `${id}: ${slot.key}`);
				}
			}
		});
	}
}

test("sheet and boxes: the same box change on both sides, a new sheet on one, merges (that side saw it all)", () => {
	const mine = changedBy("sheet");
	CHANGE.content(mine);
	const outcome = mergeTemplates(doc(FULL), doc(mine), doc(changedBy("content")));
	assert.equal(outcome.ok, true);
	if (outcome.ok) assert.equal(canonical(outcome.document), canonical(mine));
});

test("sheet and boxes: every part of the sheet counts (page, alignment steps, processing size, pictures' rectangle)", () => {
	const parts: Array<(value: Doc) => void> = [
		(value) => (value.pageDimensions = [1240, 1754]),
		(value) => (value.preProcessors = [{ name: "CropOnMarkers", options: { relativePath: "omr_marker.jpg", min_matching_threshold: 0.2 } }]),
		(value) => (value.crator.processing = { width: 620, height: 810 }),
		(value) => (value.crator.referenceFull = { file: "reference_full.jpg", rect: [-40, -81, 1320, 1782] }),
		(value) => delete value.crator.reference,
	];
	for (const part of parts) {
		const sheet = clone(FULL);
		part(sheet);
		for (const [mine, theirs] of [[sheet, changedBy("content")], [changedBy("content"), sheet]]) {
			const outcome = mergeTemplates(doc(FULL), doc(mine), doc(theirs));
			assert.equal(outcome.ok, false);
			if (!outcome.ok) assert.deepEqual([...outcome.conflicts].sort(), [labelOf("content"), labelOf("sheet")].sort());
		}
	}
});

test("a new picture with the document as it was: a sheet change, against boxes moved on the other side", () => {
	// Saved elsewhere: only the pictures changed (the same page and rectangle). This tab moved a box.
	let outcome = mergeTemplates(doc(FULL), doc(changedBy("content")), doc(FULL), { base: "p1", theirs: "p2" });
	assert.equal(outcome.ok, false);
	if (!outcome.ok) assert.deepEqual([...outcome.conflicts].sort(), [labelOf("content"), labelOf("sheet")].sort());
	// This tab has a new sheet (nothing else); elsewhere a box was moved.
	outcome = mergeTemplates(doc(FULL), doc(FULL), doc(changedBy("content")), { base: "p1", mine: "new sheet s1", theirs: "p1" });
	assert.equal(outcome.ok, false);
	// Both sides a new picture: never the same picture.
	outcome = mergeTemplates(doc(FULL), doc(FULL), doc(FULL), { base: "p1", mine: "new sheet s1", theirs: "p2" });
	assert.equal(outcome.ok, false);
	if (!outcome.ok) assert.deepEqual(outcome.conflicts, [labelOf("sheet")]);
	// A new picture against independent changes merges; the document is the other side's with this side's.
	for (const id of ["columns", "reading", "details"]) {
		outcome = mergeTemplates(doc(FULL), doc(changedBy(id)), doc(FULL), { base: "p1", theirs: "p2" });
		assert.equal(outcome.ok, true, id);
		outcome = mergeTemplates(doc(FULL), doc(FULL), doc(changedBy(id)), { base: "p1", mine: "new sheet s1", theirs: "p1" });
		assert.equal(outcome.ok, true, id);
		if (outcome.ok) assert.equal(canonical(outcome.document), canonical(changedBy(id)));
	}
	// Pictures not known (an agent that does not say them): compared as before, by the document only.
	assert.equal(mergeTemplates(doc(FULL), doc(changedBy("content")), doc(FULL), {}).ok, true);
});

test("F4: boxes deleted and drawn again (same names, new ids) against a Layers order arranged elsewhere: asked", () => {
	const redrawn = clone(BOXES);
	redrawn.crator.zones = [barcode("z1", "Roll"), barcode("z9", "Whatsapp")]; // the Layers order left as it was
	for (const [mine, theirs] of [[redrawn, ORDER_SAVED_ON_RESULTS(BOXES)], [ORDER_SAVED_ON_RESULTS(BOXES), redrawn]]) {
		const outcome = mergeTemplates(doc(BOXES), doc(mine), doc(theirs));
		assert.equal(outcome.ok, false);
		if (!outcome.ok) assert.deepEqual([...outcome.conflicts].sort(), [labelOf("columns"), labelOf("content")].sort());
	}
	// Against titles only (the Layers order as it was): merged, the order names no box that is gone.
	const titled = clone(BOXES);
	titled.crator.resultTitles = { columns: { Roll: "ROLL NO" } };
	const outcome = mergeTemplates(doc(BOXES), doc(redrawn), doc(titled));
	assert.equal(outcome.ok, true);
});

// Generated: a sheet change (page, alignment, processing size, pictures' rectangle, or only the pictures) on one side
// against a change to the boxes (moved, resized, added, removed, renamed, a group) on the other, each with independent
// changes mixed in. Always asked, naming both. And the controls: the same sheet change against independent changes
// only merges with both kept; with the other side's box change made on this side too, it merges as this side saved it.
test("generated: a sheet changed on one side, the boxes on the other, is always asked (8,000 cases)", () => {
	const random = seeded(15112026);
	const SHEET: Array<(value: Doc, pictures: Pictures, side: "mine" | "theirs") => void> = [
		(value) => (value.pageDimensions = [pick(random, [1240, 1654, 2480]), pick(random, [1754, 2160, 3508])]),
		(value) => (value.preProcessors = [{ name: "CropOnMarkers", options: { relativePath: "omr_marker.jpg", sheetToMarkerWidthRatio: pick(random, [15, 17, 20]) } }]),
		(value) => (value.crator.processing = { width: pick(random, [620, 900]), height: pick(random, [810, 1200]) }),
		(value) => (value.crator.referenceFull = { file: "reference_full.jpg", rect: [pick(random, [-10, -40]), -81, 1364, 1782] }),
		(_value, pictures, side) => (side === "mine" ? (pictures.mine = "new sheet s1") : (pictures.theirs = "p2")),
	];
	const CONTENT: Array<(value: Doc) => void> = [
		(value) => ((value.crator.zones as Array<{ rect: number[] }>)[0].rect = [10 + Math.floor(random() * 50), 12, 100, 40]),
		(value) => ((value.crator.zones as Array<{ rect: number[] }>)[1].rect = [10, 10, 101 + Math.floor(random() * 50), 40]),
		(value) => (value.crator.zones as object[]).push(barcode("z3", "Email")),
		(value) => (value.crator.zones as object[]).splice(Math.floor(random() * 2), 1),
		(value) => ((value.crator.zones as Array<{ name: string }>)[1].name = "WhatsApp_No"),
		(value) => (value.crator.groups = [{ column: "Contact", labels: ["Roll", "Whatsapp"] }]),
	];
	const INDEPENDENT: Array<(value: Doc) => void> = [CHANGE.reading, CHANGE.details, CHANGE.columns]; // three groups
	let asked = 0;
	let merged = 0;
	for (let round = 0; round < 8000; round++) {
		const sheetSide: "mine" | "theirs" = random() < 0.5 ? "mine" : "theirs";
		const pictures: Pictures = { base: "p1", theirs: "p1" };
		const sheet = clone(FULL);
		pick(random, SHEET)(sheet, pictures, sheetSide);
		if (random() < 0.3) pick(random, SHEET)(sheet, pictures, sheetSide);
		const other = clone(FULL);
		const control = random() < 0.25; // the other side changes only independent things
		const boxes = clone(FULL);
		pick(random, CONTENT)(boxes);
		const takeBoxes = (value: Doc) => {
			for (const slot of keysOf("content")) value.crator[slot.key] = clone(boxes.crator[slot.key]);
		};
		if (!control) takeBoxes(other);
		// Independent changes mixed in, never the same group on both sides.
		const extras = [...INDEPENDENT].sort(() => random() - 0.5);
		if (random() < 0.5) extras[0](sheet);
		if (control || random() < 0.5) extras[1](other);
		const sawIt = !control && random() < 0.15; // the sheet side made the other side's box change too
		if (sawIt) takeBoxes(sheet);
		const [mine, theirs] = sheetSide === "mine" ? [sheet, other] : [other, sheet];
		const outcome = mergeTemplates(doc(FULL), doc(mine), doc(theirs), pictures);
		if (control || sawIt) {
			merged++;
			assert.equal(outcome.ok, true, `round ${round}: ${outcome.ok ? "" : outcome.conflicts.join("; ")}`);
			if (!outcome.ok) continue;
			const result = outcome.document as unknown as Doc;
			for (const slot of [...keysOf("sheet"), ...keysOf("content")]) assert.equal(canonical(read(result, slot)), canonical(read(sheet, slot)), `round ${round}: ${slot.key}`);
			for (const id of ["reading", "details"]) {
				const from = keysOf(id).some((slot) => canonical(read(other, slot)) !== canonical(read(FULL, slot))) ? other : sheet;
				for (const slot of keysOf(id)) assert.equal(canonical(read(result, slot)), canonical(read(from, slot)), `round ${round}: ${slot.key}`);
			}
		} else {
			asked++;
			assert.equal(outcome.ok, false, `round ${round}: merged a sheet changed on one side with the boxes on the other`);
			if (!outcome.ok) for (const id of ["sheet", "content"]) assert.ok(outcome.conflicts.includes(labelOf(id)), `round ${round}: ${id} not named`);
		}
	}
	assert.ok(asked > 4000 && merged > 1500, `asked ${asked}, merged ${merged}`);
});
