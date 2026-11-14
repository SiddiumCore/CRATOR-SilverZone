import { test } from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../src/api/http";
import type { TemplateDocument, TemplateSummary } from "../src/api/platform";
import { changedSince, saveWithoutOverwriting, type TemplateApi } from "../src/editor/templateSaves";

// The drawer's save against a template that may have been saved elsewhere since the tab read it (owner, 14 November
// 2026). A fake agent: a file with a revision, a save that checks it as the real one does (409 template_changed).

type Doc = { crator: Record<string, unknown> } & Record<string, unknown>;
const summary = (revision: string) => ({ id: "t", name: "T", revision }) as unknown as TemplateSummary;

function fakeAgent(initial: Doc) {
	let stored = JSON.parse(JSON.stringify(initial)) as Doc;
	let revision = 1;
	const saves: Array<{ document: Doc; base: string | null }> = [];
	const api: TemplateApi = {
		save: async (document, _id, _sheet, base) => {
			if (base !== null && base !== `r${revision}`) throw new ApiError("changed", 409, "template_changed", { revision: `r${revision}` });
			saves.push({ document: document as unknown as Doc, base });
			stored = JSON.parse(JSON.stringify(document));
			revision++;
			return { template: summary(`r${revision}`) };
		},
		load: async () => ({ document: JSON.parse(JSON.stringify(stored)) as TemplateDocument, summary: summary(`r${revision}`) }),
	};
	return {
		api,
		saves,
		elsewhere: (change: (doc: Doc) => void) => {
			change(stored);
			revision++;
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
