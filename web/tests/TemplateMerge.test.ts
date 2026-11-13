import { test } from "node:test";
import assert from "node:assert/strict";
import type { TemplateDocument } from "../src/api/platform";
import { canonical, changedGroups, MERGE_GROUPS, mergeTemplates } from "../src/lib/templateMerge";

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
		const outcome = mergeTemplates(doc(base), doc(mine), doc(theirs));
		const keys: Slot[] = [];
		for (const value of [base, mine, theirs]) {
			for (const key of Object.keys(value)) if (key !== "crator") keys.push({ place: "top", key });
			for (const key of Object.keys(value.crator ?? {})) keys.push({ place: "crator", key });
		}
		const changed = (side: Doc, slot: Slot) => canonical(read(side, slot)) !== canonical(read(base, slot));
		const agentOwned = (slot: Slot) => (slot.place === "crator" && AGENT.includes(slot.key)) || (slot.place === "top" && DERIVED.includes(slot.key) && !legacy);
		const groupOf = (slot: Slot) =>
			MERGE_GROUPS.find((group) => (slot.place === "top" ? group.top ?? [] : group.crator ?? []).includes(slot.key))?.id ?? `other:${slot.place}:${slot.key}`;
		if (outcome.ok) {
			merged++;
			const result = outcome.document as unknown as Doc;
			for (const slot of keys) {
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
			const groups = new Map<string, Slot[]>();
			for (const slot of keys) if (!agentOwned(slot)) groups.set(groupOf(slot), [...(groups.get(groupOf(slot)) ?? []), slot]);
			const reason = [...groups.entries()].some(([id, slots]) => {
				const here = slots.some((slot) => changed(mine, slot));
				const there = slots.some((slot) => changed(theirs, slot));
				if (id.startsWith("other:")) return here || there;
				return here && there && slots.some((slot) => canonical(read(mine, slot)) !== canonical(read(theirs, slot)));
			});
			assert.ok(reason, "refused without an overlap or an unclassified change");
			assert.ok(outcome.conflicts.length > 0);
		}
	}
	// Both outcomes were exercised in quantity.
	assert.ok(merged > 3000 && refused > 3000, `merged ${merged}, refused ${refused}`);
});
