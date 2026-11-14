import { test } from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/api/http";
import type { TemplateDocument, TemplateSummary } from "../src/api/platform";
import { changedSince, saveWithoutOverwriting, type TemplateApi } from "../src/editor/templateSaves";

// The drawer's save against a template that may have been saved elsewhere since the tab read it (owner, 14 November
// 2026). A fake agent: a file with a revision, a save that checks it as the real one does (409 template_changed).

type Doc = { crator: Record<string, unknown> } & Record<string, unknown>;
const summary = (revision: string, pictureRevision?: string) => ({ id: "t", name: "T", revision, pictureRevision }) as unknown as TemplateSummary;

/** ``pictures``: the agent says the revision of the sheet's pictures (``p1`` at first), as the agent of this edition does. */
function fakeAgent(initial: Doc, pictures = false) {
	let stored = JSON.parse(JSON.stringify(initial)) as Doc;
	let revision = 1;
	let picture = 1;
	const said = () => (pictures ? `p${picture}` : undefined);
	const saves: Array<{ document: Doc; base: string | null; sheet: string | null }> = [];
	const api: TemplateApi = {
		save: async (document, _id, sheet, base) => {
			if (base !== null && base !== `r${revision}`) throw new ApiError("changed", 409, "template_changed", { revision: `r${revision}` });
			saves.push({ document: document as unknown as Doc, base, sheet });
			stored = JSON.parse(JSON.stringify(document));
			revision++;
			if (sheet) picture++;
			return { template: summary(`r${revision}`, said()) };
		},
		load: async () => ({ document: JSON.parse(JSON.stringify(stored)) as TemplateDocument, summary: summary(`r${revision}`, said()) }),
	};
	return {
		api,
		saves,
		elsewhere: (change: (doc: Doc) => void, newPicture = false) => {
			change(stored);
			revision++;
			if (newPicture) picture++;
		},
		stored: () => stored,
	};
}

const BASE: Doc = { pageDimensions: [100, 100], crator: { name: "T", zones: [{ id: "z", rect: [1, 1, 1, 1] }], resultLayout: [{ fixed: "file" }] } };
const doc = (value: Doc) => value as unknown as TemplateDocument;
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

test("nothing saved elsewhere: written against the revision read", async () => {
	const agent = fakeAgent(BASE);
	const mine = clone(BASE);
	mine.crator.name = "Mine";
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "r1");
	assert.equal(outcome.kind, "saved");
	assert.deepEqual(agent.saves.map((save) => save.base), ["r1"]);
	assert.equal(agent.stored().crator.name, "Mine");
});

test("saved elsewhere, other parts: combined and written against the new revision; says what was kept", async () => {
	const agent = fakeAgent(BASE);
	agent.elsewhere((stored) => (stored.crator.resultLayout = [{ fixed: "path" }]));
	const mine = clone(BASE);
	(mine.crator.zones as Array<{ rect: number[] }>)[0].rect = [2, 2, 2, 2];
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "r1");
	assert.equal(outcome.kind, "saved");
	if (outcome.kind !== "saved") return;
	assert.deepEqual(outcome.kept, ["the column order, titles and columns left out"]);
	assert.deepEqual(agent.stored().crator.resultLayout, [{ fixed: "path" }]);
	assert.deepEqual((agent.stored().crator.zones as Array<{ rect: number[] }>)[0].rect, [2, 2, 2, 2]);
	assert.deepEqual(agent.saves.map((save) => save.base), ["r2"]);
});

test("saved elsewhere, the same part: nothing written, the conflict and the template as saved now", async () => {
	const agent = fakeAgent(BASE);
	agent.elsewhere((stored) => (stored.crator.resultLayout = [{ fixed: "path" }]));
	const mine = clone(BASE);
	mine.crator.resultLayout = [{ fixed: "error" }];
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "r1");
	assert.equal(outcome.kind, "conflict");
	if (outcome.kind !== "conflict") return;
	assert.deepEqual(outcome.conflicts, ["the column order, titles and columns left out"]);
	assert.equal(outcome.fresh.summary.revision, "r2");
	assert.deepEqual(agent.saves, []);
	assert.deepEqual(agent.stored().crator.resultLayout, [{ fixed: "path" }]);
});

test("a revision the file cannot have (edits made during a combined save): the next save combines again", async () => {
	const agent = fakeAgent(BASE);
	agent.elsewhere((stored) => (stored.crator.resultLayout = [{ fixed: "path" }]));
	const mine = clone(BASE);
	mine.crator.name = "Mine";
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "combined-while-editing");
	assert.equal(outcome.kind, "saved");
	assert.deepEqual(agent.stored().crator.resultLayout, [{ fixed: "path" }]);
	assert.equal(agent.stored().crator.name, "Mine");
});

test("any other error is not taken for a change elsewhere", async () => {
	const api: TemplateApi = {
		save: async () => {
			throw new ApiError("Field 'Q' extends outside the page", 400);
		},
		load: async () => {
			throw new Error("not called");
		},
	};
	await assert.rejects(saveWithoutOverwriting(api, "t", doc(BASE), doc(BASE), "r1"), /outside the page/);
});

test("a tab with no unsaved changes: the template as saved now only when it changed", async () => {
	const agent = fakeAgent(BASE);
	assert.equal(await changedSince(agent.api, "t", "r1"), null);
	agent.elsewhere((stored) => (stored.crator.name = "Renamed"));
	const fresh = await changedSince(agent.api, "t", "r1");
	assert.equal(fresh?.summary.revision, "r2");
	assert.equal(await changedSince(agent.api, "t", null), null); // an older agent: no revision, nothing to compare
});

// A new sheet picture may leave the template's file as it was (the same page and rectangle): the agent says the
// pictures' revision, and the boxes moved on one side are never combined with a new sheet on the other.

test("a new sheet saved with this tab, the boxes moved elsewhere: asked, nothing written", async () => {
	const agent = fakeAgent(BASE, true);
	agent.elsewhere((stored) => ((stored.crator.zones as Array<{ rect: number[] }>)[0].rect = [3, 3, 3, 3]));
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(clone(BASE)), "r1", "sheet-1", "p1");
	assert.equal(outcome.kind, "conflict");
	if (outcome.kind === "conflict") assert.deepEqual([...outcome.conflicts].sort(), ["the bubble blocks and boxes", "the sheet and its picture"]);
	assert.deepEqual(agent.saves, []);
});

test("a new sheet saved elsewhere (the file otherwise as it was), boxes moved in this tab: asked", async () => {
	const agent = fakeAgent(BASE, true);
	agent.elsewhere(() => void 0, true);
	const mine = clone(BASE);
	(mine.crator.zones as Array<{ rect: number[] }>)[0].rect = [2, 2, 2, 2];
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "r1", null, "p1");
	assert.equal(outcome.kind, "conflict");
	assert.deepEqual(agent.saves, []);
});

test("a new sheet saved elsewhere, the column order in this tab: combined, the picture left as saved", async () => {
	const agent = fakeAgent(BASE, true);
	agent.elsewhere(() => void 0, true);
	const mine = clone(BASE);
	mine.crator.resultLayout = [{ fixed: "path" }];
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(mine), "r1", null, "p1");
	assert.equal(outcome.kind, "saved");
	assert.deepEqual(agent.saves.map((save) => [save.base, save.sheet]), [["r2", null]]);
	assert.equal(outcome.kind === "saved" && outcome.summary.pictureRevision, "p2");
});

test("a new sheet in this tab, the column order elsewhere: combined and saved with the new sheet", async () => {
	const agent = fakeAgent(BASE, true);
	agent.elsewhere((stored) => (stored.crator.resultLayout = [{ fixed: "path" }]));
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(clone(BASE)), "r1", "sheet-1", "p1");
	assert.equal(outcome.kind, "saved");
	assert.deepEqual(agent.saves.map((save) => [save.base, save.sheet]), [["r2", "sheet-1"]]);
	assert.deepEqual(agent.stored().crator.resultLayout, [{ fixed: "path" }]);
});

test("pictures not known (an agent that does not say them): a new sheet in this tab still counts", async () => {
	const agent = fakeAgent(BASE);
	agent.elsewhere((stored) => ((stored.crator.zones as Array<{ rect: number[] }>)[0].rect = [3, 3, 3, 3]));
	const outcome = await saveWithoutOverwriting(agent.api, "t", doc(BASE), doc(clone(BASE)), "r1", "sheet-1");
	assert.equal(outcome.kind, "conflict");
});
