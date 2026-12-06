import { test } from "node:test";
import assert from "node:assert/strict";
import { handwritingOffer, handwritingRows, runPlan, type AgentFeatures } from "../src/lib/handwriting";
import { legacyHandwriting, modeFromLegacy, type LegacyHandwriting } from "../src/lib/handwritingMode";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import { addSample, clockWords, onlyGoogleLeft, partRate, runClock, runParts, runTitle, timeLeftWords, tookWords } from "../src/lib/runParts";
import type { TemplateSummary } from "../src/api/platform";
import type { Status } from "../src/api/agent";

// ADR-067: the Process tab made plain (owner's approval, 23 November 2026).

const FEATURES: AgentFeatures = { known: true, handwritingEngine: true, handwritingTemplate: true, aiBatch: true };

function template(boxes: { ai: number; local: number; aiOnly?: string[] }, extra: Partial<TemplateSummary> = {}): TemplateSummary {
	const zones = boxes.ai + boxes.local;
	const aiOnly = (boxes.aiOnly ?? []).map((name) => ({ name, values: ["A", "B"] }));
	return {
		id: "t", name: "T", description: "", builtin: false, source: "drawer", updated: "", pageDimensions: [1000, 1400], questions: 50, fields: 1,
		zones: { barcode: 0, qr: 0, icr: 0, handwriting: zones, image: 0, correction: 0 },
		handwritingEngines: { gemini: boxes.ai, local: boxes.local },
		handwritingReaders: { zones, offline: zones - aiOnly.length, aiOnly },
		columns: 10, hasThumbnail: false, hasReference: false, usesMarkers: true, hasDesign: false, problem: null, lightMarks: "standard", secondMark: "decide",
		...extra,
	} as TemplateSummary;
}

// The owner's Final_Template: one box set to AI with a box for each value (readable here too), a correction window with AI.
const OWNER = template({ ai: 1, local: 0 }, { correctionAi: true });
const TEMPLATES: Record<string, TemplateSummary | null> = {
	owner: OWNER,
	aiOnly: template({ ai: 1, local: 0, aiOnly: ["Contact details"] }),
	offlineOnly: template({ ai: 0, local: 2 }),
	mixed: template({ ai: 2, local: 1, aiOnly: ["Contact details"] }),
	none: template({ ai: 0, local: 0 }),
	noTemplate: null,
};

/** The request the screen of 2.5.0 built (pages/ProcessPage.tsx at b16ea39, handwritingRequest and runOptions). */
function oldRequest(tpl: TemplateSummary | null, old: LegacyHandwriting, aiConfigured: boolean) {
	const offer = handwritingOffer(tpl, old.handwriting, aiConfigured);
	const hasHandwriting = offer.zones > 0;
	const handwriting = offer.effective;
	const unsureOnly = hasHandwriting && handwriting !== "off" && offer.offline > 0 && old.aiUnsureOnly;
	const afterChoice = !old.aiUnsureAuto ? "later" : old.aiAfter === "batch" ? "batch" : "now";
	const sendsAfter = unsureOnly && aiConfigured && afterChoice !== "later";
	const sendsUnsureAfter = sendsAfter && afterChoice === "now";
	const fields = unsureOnly ? { handwritingEngine: "local", extractContactInfo: true } : { handwritingEngine: handwriting, extractContactInfo: handwriting !== "off" };
	return { ...fields, aiUnsureAfter: sendsUnsureAfter, aiAfter: sendsAfter ? afterChoice : "off" };
}

const OLD_CHOICES: LegacyHandwriting[] = [];
for (const handwriting of ["template", "local", "off"] as const)
	for (const aiUnsureOnly of [true, false])
		for (const [aiUnsureAuto, aiAfter] of [[true, "batch"], [true, "now"], [false, "batch"]] as const) OLD_CHOICES.push({ handwriting, aiUnsureOnly, aiUnsureAuto, aiAfter });

/** The engine as the agent reads with it: without a key "template" reads on this computer ("local"), and with no box
 * set to AI "template" and "local" read the same; nothing readable here reads nothing ("off"). */
function reads(tpl: TemplateSummary | null, request: { handwritingEngine?: string }, key: boolean): string {
	const offer = handwritingOffer(tpl, "template", key);
	let engine = request.handwritingEngine ?? "off";
	if (engine === "template" && (!key || offer.aiBoxes === 0)) engine = "local";
	if (engine === "local" && offer.offline === 0) engine = "off";
	return engine;
}

test("every earlier choice keeps its run, but the changes ADR-067 lists", () => {
	let compared = 0;
	let identical = 0;
	const changed: string[] = [];
	for (const [name, tpl] of Object.entries(TEMPLATES))
		for (const key of [true, false])
			for (const old of OLD_CHOICES) {
				const made = modeFromLegacy(old);
				const plan = runPlan(tpl, made.mode, made.aiWhen, key, FEATURES);
				const before = oldRequest(tpl, old, key);
				compared++;
				if (JSON.stringify(plan.request) === JSON.stringify(before)) {
					identical++;
					continue;
				}
				const same = reads(tpl, before, key) === reads(tpl, plan.request, key) && before.aiAfter === plan.request.aiAfter && before.aiUnsureAfter === plan.request.aiUnsureAfter;
				if (same) continue; // the same reading, another word for it (no key, or no box set to AI)
				changed.push(`${name} key=${key} ${old.handwriting}/${old.aiUnsureOnly ? "on" : "off"}/${old.aiUnsureAuto ? old.aiAfter : "later"}: ${JSON.stringify(before)} -> ${JSON.stringify(plan.request)}`);
			}
	assert.equal(compared, 6 * 2 * 18);
	assert.ok(identical >= 170, `${identical} identical requests`);
	for (const line of changed) {
		// 1. Unsure sheets now (no longer offered): the half-price batch after the reading (owner, 23 November 2026).
		const unsureNow = / key=true (template|local)\/on\/now: .*"aiUnsureAfter":true,"aiAfter":"now"\} -> .*"aiUnsureAfter":false,"aiAfter":"batch"\}$/.test(line);
		// 2. A template whose every box needs AI, with a key: Offline only + the switch (greyed there, read as Off) is now
		//    With AI check, read with AI during the reading; As set + the switch + Later (the switch hidden there: AI
		//    during the reading) is now Without AI, greyed there: nothing is read.
		const aiOnly = /^aiOnly key=true (local\/on\/(batch|now)|template\/on\/later):/.test(line);
		assert.ok(unsureNow || aiOnly, `an unlisted change: ${line}`);
	}
	assert.ok(changed.some((line) => line.startsWith("owner key=true template/on/now")), "Unsure sheets now becomes the batch");
	assert.equal(changed.filter((line) => line.startsWith("owner")).length, 2, changed.join("; "));
});

test("the owner's default stays the Google batch after a reading on this computer, request for request", () => {
	const old = { handwriting: "template", aiUnsureOnly: true, aiUnsureAuto: true, aiAfter: "batch" } as const;
	const made = modeFromLegacy(old);
	assert.deepEqual(made, { mode: "ai", aiWhen: "batch", notice: false });
	const plan = runPlan(OWNER, made.mode, made.aiWhen, true, FEATURES);
	assert.deepEqual(plan.request, { handwritingEngine: "local", extractContactInfo: true, aiUnsureAfter: false, aiAfter: "batch" });
	assert.deepEqual(plan.request, oldRequest(OWNER, old, true));
});

test("the worker split is asked for the reading the request makes (owner's mode on 6, 8, 12 and 16 processors)", () => {
	// The old screen asked /system/paths for a reading with AI (geminiEnabled) while the request read on this computer:
	// with JPG copies on, 6 processors got 1 bubble worker instead of 3, 8 got 2 instead of 4, 12 got 5 instead of 7.
	const plan = runPlan(OWNER, "ai", "batch", true, FEATURES);
	assert.deepEqual(plan.budget, { gemini: false, offline: true });
	const old = handwritingOffer(OWNER, "template", true);
	assert.deepEqual({ gemini: old.readsAi, offline: old.readsOffline }, { gemini: true, offline: false }, "what 2.5.0 asked");
	// One function for both: the budget is always the reading of the engine sent, for every choice and template.
	for (const [name, tpl] of Object.entries(TEMPLATES))
		for (const key of [true, false])
			for (const mode of ["ai", "computer", "off"] as const)
				for (const aiWhen of ["batch", "now"] as const) {
					const run = runPlan(tpl, mode, aiWhen, key, FEATURES);
					const reading = handwritingOffer(tpl, run.request.handwritingEngine ?? "off", key);
					assert.deepEqual(run.budget, { gemini: reading.readsAi, offline: reading.readsOffline }, `${name} ${mode} ${aiWhen} key=${key}`);
					if (run.request.aiAfter === "batch") assert.equal(run.budget.gemini, false, "a batch run never reads with AI during the reading");
				}
});

test("With AI check needs a key and a reading here first; the lines say what each choice does", () => {
	const keyless = runPlan(OWNER, "ai", "batch", false, FEATURES);
	assert.equal(keyless.effective, "computer");
	assert.equal(keyless.aiUnavailable, true);
	const owner = handwritingRows(runPlan(OWNER, "ai", "batch", true, FEATURES), true, "batch", OWNER);
	assert.deepEqual(owner.rows.map((row) => [row.label, row.line, row.disabled]), [
		["With AI check", "Google AI checks every sheet. Paid; files a few minutes later.", false],
		["Without AI", "Free. Nothing is sent from this computer.", false],
		["Don\u2019t read", "Handwriting columns stay empty.", false],
	]);
	assert.deepEqual(owner.notes, []);
	assert.equal(owner.rows[0].tag, "Recommended");
	const without = handwritingRows(runPlan(OWNER, "computer", "batch", true, FEATURES), true, "batch", OWNER);
	assert.deepEqual(without.notes, ["Corrections are checked without AI."]);
	// ADR-068: AI during the reading checks the correction windows too (at once, after the reading).
	const during = handwritingRows(runPlan(OWNER, "ai", "now", true, FEATURES), true, "now", OWNER);
	assert.equal(runPlan(OWNER, "ai", "now", true, FEATURES).aiWhileReading, true);
	assert.deepEqual(during.notes, []);
	const noKey = handwritingRows(keyless, false, "batch", OWNER);
	assert.equal(noKey.rows[0].line, "Needs an AI key on this computer.");
	assert.equal(noKey.rows[0].disabled, true);
	// A box only AI can read: a batch needs a reading here first, so With AI check reads with AI during the reading.
	const aiOnly = TEMPLATES.aiOnly;
	const plan = runPlan(aiOnly, "ai", "batch", true, FEATURES);
	assert.equal(plan.aiWhileReading, true);
	assert.equal(plan.request.handwritingEngine, "template");
	const rows = handwritingRows(runPlan(aiOnly, "off", "batch", true, FEATURES), true, "batch", aiOnly);
	assert.equal(rows.rows[1].disabled, true);
	const mixed = handwritingRows(runPlan(TEMPLATES.mixed, "computer", "batch", true, FEATURES), true, "batch", TEMPLATES.mixed);
	assert.deepEqual(mixed.notes, ["\u201cContact details\u201d stays empty: only AI can read it."]);
	assert.equal(handwritingRows(runPlan(TEMPLATES.offlineOnly, "ai", "batch", true, FEATURES), true, "batch", TEMPLATES.offlineOnly).rows[0].line,
		"Google AI checks the unclear values. Paid; files a few minutes later.");
	assert.equal(handwritingRows(runPlan(OWNER, "ai", "now", true, FEATURES), true, "now", OWNER).rows[0].line, "Google AI reads every sheet during the reading. Paid.");
	for (const { rows: list } of [owner, without, noKey, rows, mixed]) for (const row of list) assert.ok(row.line.length <= 75, `one short line: ${row.line}`);
});

test("saved choices become the one choice once, and the earlier fields follow it", () => {
	assert.equal(DEFAULT_PREFS.handwritingMode, "ai");
	assert.equal(DEFAULT_PREFS.aiWhen, "batch");
	const cases: Array<[Record<string, unknown>, string, string, boolean]> = [
		[{ handwritingRules: 5, handwriting: "template", aiUnsureOnly: true, aiUnsureAuto: true, aiAfter: "batch" }, "ai", "batch", false],
		[{ handwritingRules: 5, handwriting: "local", aiUnsureOnly: true, aiUnsureAuto: true, aiAfter: "batch" }, "ai", "batch", false],
		[{ handwritingRules: 5, handwriting: "template", aiUnsureOnly: true, aiUnsureAuto: true, aiAfter: "now" }, "ai", "batch", true],
		[{ handwritingRules: 5, handwriting: "template", aiUnsureOnly: true, aiUnsureAuto: false, aiAfter: "batch" }, "computer", "batch", false],
		[{ handwritingRules: 5, handwriting: "local", aiUnsureOnly: false }, "computer", "batch", false],
		[{ handwritingRules: 5, handwriting: "template", aiUnsureOnly: false }, "ai", "now", false],
		[{ handwritingRules: 5, handwriting: "off" }, "off", "batch", false],
		// Round 4's "local" default was never chosen: As set in the template (then the old default switch and batch).
		[{ handwriting: "local" }, "ai", "batch", false],
		[{}, "ai", "batch", false],
		[{ handwritingRules: 6, handwritingMode: "computer", aiWhen: "now" }, "computer", "now", false],
		[{ handwritingRules: 6, handwritingMode: "nonsense", aiWhen: 3 }, "ai", "batch", false],
	];
	for (const [raw, mode, aiWhen, notice] of cases) {
		const { prefs } = migratePreferences(raw);
		assert.equal(prefs.handwritingMode, mode, JSON.stringify(raw));
		assert.equal(prefs.aiWhen, aiWhen, JSON.stringify(raw));
		assert.equal(prefs.handwritingNotice, notice, JSON.stringify(raw));
		assert.equal(prefs.handwritingRules, 6);
		const legacy = legacyHandwriting(prefs.handwritingMode, prefs.aiWhen);
		assert.deepEqual({ handwriting: prefs.handwriting, aiUnsureOnly: prefs.aiUnsureOnly, aiUnsureAuto: prefs.aiUnsureAuto, aiAfter: prefs.aiAfter }, legacy);
		// An older build reading the fields makes the same run as this one.
		const again = modeFromLegacy(legacy);
		assert.equal(again.mode, prefs.handwritingMode);
		if (prefs.handwritingMode === "ai") assert.equal(again.aiWhen, prefs.aiWhen);
	}
	assert.equal(migratePreferences({ copiesDir: "D:\\JPG" }).prefs.copiesDir, "D:\\JPG");
	assert.equal(migratePreferences({ copiesDir: "" }).prefs.copiesDir, null);
});

// ------------------------------------------------------------------ the run panel

const NOW = 1_800_000_000;

function status(extra: Partial<Status>): Status {
	return { state: "running", mode: "combined", omrState: "running", contactState: "running", runDir: "C:\\out\\Batches\\M1", templateName: "T", ...extra } as Status;
}

test("the parts of a run, in order, with what each does or waits for", () => {
	const running = status({
		progress: { processed: 1840, total: 2727, remaining: 887, percent: 67 },
		contactProgress: { processed: 1610, total: 2727, remaining: 0, percent: 0, enabled: true, failed: 0, device: "Reading handwriting on the graphics card" },
		times: { start: NOW - 112, reading: NOW - 110 },
	});
	const compress = { state: "running", progress: { processed: 2105, total: 2727, remaining: 0, percent: 0 }, messages: [], errors: [], stage: "copying", started: NOW - 109 } as const;
	const parts = runParts({ status: running, compress: { ...compress }, moves: null, ai: null, expect: { copies: true, moves: true, ai: true, reading: true }, clickedAt: NOW - 112 });
	assert.deepEqual(parts.map((part) => [part.key, part.state]), [["reading", "run"], ["handwriting", "run"], ["copies", "run"], ["ai", "wait"], ["files", "wait"], ["moves", "wait"]]);
	assert.equal(runTitle(parts, running), "Processing");
	assert.equal(parts.find((part) => part.key === "files")?.words, "Written when AI's answers are in");
	assert.deepEqual(runClock(parts, running, NOW - 112, NOW), { seconds: 112, running: true });

	// Every copy made while the reading goes on: said, never a silent 100 % (the owner's "feels stuck").
	const waiting = runParts({ status: running, compress: { ...compress, progress: { processed: 2727, total: 2727, remaining: 0, percent: 100 }, stage: "waiting" }, moves: null, ai: null, expect: { copies: true, moves: false, ai: false, reading: true }, clickedAt: null });
	assert.match(waiting.find((part) => part.key === "copies")?.words ?? "", /^All made\. Waiting for the reading to end/);
	// The reading at its last sheet, still saving its record.
	const saving = runParts({ status: { ...running, progress: { processed: 2727, total: 2727, remaining: 0, percent: 100, stage: "saving_readings", message: "Saving the readings" } }, compress: null, moves: null, ai: null, expect: { copies: false, moves: false, ai: false, reading: true }, clickedAt: null });
	assert.equal(saving[0].words, "Saving the readings");
	assert.equal(saving[0].timed, false);
});

test("the clock runs until Google's answers are in, and stops at the last part's end", () => {
	const done = status({ state: "done", omrState: "done", contactState: "done", aiBatch: { started: true }, counts: { total: 2727, ok: 1, review: 2, error: 0 },
		times: { start: NOW - 400, reading: NOW - 398, readEnd: NOW - 230, handwritingEnd: NOW - 220, finishStart: NOW - 219, finishEnd: NOW - 215, aiStart: NOW - 215, end: NOW - 214 } });
	const atGoogle = { id: "b", state: "waiting", message: "", created: "", sheets: 2727, notSent: 0, parts: 2, partsDone: 0, stages: { total: 2727, sent: 2727, read: 2100, in: 0, partsSent: 2, partsAtGoogle: 2, partsIn: 0, partsToSend: 0 }, google: [], googleCounts: {}, full: false, lastChecked: NOW - 12, nextCheck: null, checkEvery: 120, checking: false, result: null, filesWritten: false, warnings: [], cancelRequested: false } as never;
	const moves = { state: "done", total: 2727, moved: { processed: 2727, errors: 0 }, running: false, started: new Date((NOW - 214) * 1000).toISOString(), finished: new Date((NOW - 200) * 1000).toISOString() } as never;
	const parts = runParts({ status: done, compress: null, moves, ai: atGoogle, expect: { copies: false, moves: true, ai: true, reading: true }, clickedAt: null });
	assert.equal(runTitle(parts, done), "Waiting for Google");
	const packing = runParts({ status: done, compress: null, moves, ai: { ...(atGoogle as object), state: "packing", packed: { done: 0, total: 0 } } as never, expect: { copies: false, moves: true, ai: true, reading: true }, clickedAt: null });
	assert.equal(runTitle(packing, done), "Sending to Google");
	assert.equal(packing.find((part) => part.key === "ai")?.done, null, "no count before the packing has one");
	assert.equal(onlyGoogleLeft(parts, done), true);
	assert.deepEqual(runClock(parts, done, null, NOW), { seconds: 400, running: true });
	const answered = { ...(atGoogle as object), state: "done", finished: new Date((NOW - 30) * 1000).toISOString(), filesWritten: true, result: { sheets: 2727, values: 10000, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0, tokens: { batchIn: 0, batchOut: 0, nowIn: 0, nowOut: 0 }, notes: [], checks: 300, checksMarked: 64 } } as never;
	const after = runParts({ status: done, compress: null, moves, ai: answered, expect: { copies: false, moves: true, ai: true, reading: true }, clickedAt: null });
	assert.equal(runTitle(after, done), "Done");
	assert.equal(after.find((part) => part.key === "ai")?.note, "64 corrections found");
	assert.deepEqual(runClock(after, done, null, NOW), { seconds: 370, running: false }, "from Start to the files written");
	// A run that wrote its files itself: Done when the moves are done.
	const plain = runParts({ status: { ...done, aiBatch: undefined }, compress: null, moves, ai: null, expect: { copies: false, moves: true, ai: true, reading: true }, clickedAt: null });
	assert.deepEqual(plain.map((part) => part.key), ["reading", "handwriting", "files", "moves"], "no AI row when nothing went to Google");
	assert.equal(runTitle(plain, { ...done, aiBatch: undefined }), "Done");
});

test("the corrected values' round keeps the AI row and the clock going, and says so (ADR-068)", () => {
	const done = status({ state: "done", omrState: "done", contactState: "done", aiBatch: { started: true }, times: { start: NOW - 400, aiStart: NOW - 215 } });
	const base = { id: "b", message: "", created: "", sheets: 2727, notSent: 0, parts: 4, partsDone: 3, google: [], googleCounts: {}, full: false, lastChecked: NOW - 12, nextCheck: null, checkEvery: 120, checking: false, result: null, filesWritten: false, warnings: [], cancelRequested: false };
	const second = { ...base, state: "waiting", values: 64, stages: { total: 2727, sent: 2727, read: 2727, in: 2727, partsSent: 4, partsAtGoogle: 1, partsIn: 3, partsToSend: 0,
		checks: { total: 300, sent: 300, read: 300, in: 300 }, values: { total: 64, sent: 64, read: 20, in: 0, waiting: false } } } as never;
	const parts = runParts({ status: done, compress: null, moves: null, ai: second, expect: { copies: false, moves: false, ai: true, reading: true }, clickedAt: null });
	const row = parts.find((part) => part.key === "ai");
	assert.equal(row?.state, "run");
	assert.match(row?.words ?? "", /^Google is reading the corrected values \(a second round for the sheets AI marked\)/);
	assert.deepEqual([row?.done, row?.total], [20, 64]);
	assert.equal(runTitle(parts, done), "Waiting for Google");
	assert.equal(runClock(parts, done, null, NOW).running, true);
	// A run read with AI while reading: its windows at once, no Google batch.
	const now = { ...base, state: "reading", mode: "now", sheets: 0, message: "Reading the corrected values of 64 sheets with AI now",
		stages: { total: 0, sent: 0, read: 0, in: 0, partsSent: 0, partsAtGoogle: 0, partsIn: 1, partsToSend: 0, checks: { total: 300, sent: 300, read: 300, in: 300 }, values: { total: 64, sent: 0, read: 0, in: 10, waiting: false } } } as never;
	const nowParts = runParts({ status: done, compress: null, moves: null, ai: now, expect: { copies: false, moves: false, ai: true, reading: true }, clickedAt: null });
	const nowRow = nowParts.find((part) => part.key === "ai");
	assert.equal(nowRow?.name, "AI check");
	assert.equal(nowRow?.words, "Reading the corrected values of 64 sheets with AI now");
	assert.deepEqual([nowRow?.done, nowRow?.total, nowRow?.unit], [310, 364, "windows"]);
	assert.equal(runTitle(nowParts, done), "Checking with AI");
});

test("a corrections-only template: With AI check sends its windows, the others leave them to this computer (ADR-070)", () => {
	// No handwriting box, a correction window checked with AI (the owner's Corrections_Only, 6 December 2026).
	const only = template({ ai: 0, local: 0 }, { correctionAi: true, zones: { barcode: 3, qr: 0, icr: 0, handwriting: 0, image: 0, correction: 1 } });
	const batch = runPlan(only, "ai", "batch", true, FEATURES);
	assert.equal(batch.checksOnly, true);
	assert.deepEqual(batch.request, { handwritingEngine: "template", extractContactInfo: true, aiUnsureAfter: false, aiAfter: "batch" });
	assert.deepEqual([batch.effective, batch.aiWhileReading, batch.budget], ["ai", false, { gemini: false, offline: false }]);  // the plain split
	const now = runPlan(only, "ai", "now", true, FEATURES);
	assert.deepEqual(now.request, { handwritingEngine: "template", extractContactInfo: true, aiUnsureAfter: false, aiAfter: "off" });
	assert.equal(now.aiWhileReading, true);
	for (const mode of ["computer", "off"] as const) {
		const plan = runPlan(only, mode, "batch", true, FEATURES);
		assert.deepEqual([plan.effective, plan.request], [mode, { handwritingEngine: "off", extractContactInfo: false, aiUnsureAfter: false, aiAfter: "off" }]);
	}
	const noKey = runPlan(only, "ai", "batch", false, FEATURES);
	assert.deepEqual([noKey.effective, noKey.aiUnavailable, noKey.request.aiAfter], ["computer", true, "off"]);
	const { rows, notes } = handwritingRows(batch, true, "batch", only);
	assert.deepEqual(rows.map((row) => [row.label, row.line, row.disabled]), [
		["With AI check", "Google AI checks the corrections. Paid; files a few minutes later.", false],
		["Without AI", "Free. The corrections are checked on this computer.", false],
		["Don’t read", "As Without AI: this template has no handwriting box.", false],
	]);
	assert.deepEqual(notes, []);
	assert.equal(handwritingRows(now, true, "now", only).rows[0].line, "Google AI checks the corrections right after the reading. Paid.");
	assert.equal(handwritingRows(noKey, false, "batch", only).rows[0].line, "Needs an AI key on this computer.");
	// A template with no box and no window (plain bubbles), or a window without AI, or with a box: as before.
	for (const other of [TEMPLATES.none, template({ ai: 0, local: 0 }, { correctionAi: false }), OWNER, template({ ai: 0, local: 0 }, { correctionAi: true, zones: { barcode: 0, qr: 0, icr: 1, handwriting: 0, image: 0, correction: 1 } })]) {
		const plan = runPlan(other, "ai", "batch", true, FEATURES);
		assert.equal(plan.checksOnly, false);
	}
	assert.deepEqual(runPlan(TEMPLATES.none, "ai", "batch", true, FEATURES).request, { handwritingEngine: "off", extractContactInfo: false, aiUnsureAfter: false, aiAfter: "off" });
	// The run panel: a Google batch of windows only counts windows.
	const done = status({ state: "done", omrState: "done", aiBatch: { started: true }, times: { start: NOW - 400, aiStart: NOW - 215 } });
	const base = { id: "b", message: "", created: "", sheets: 0, checks: 353, notSent: 0, parts: 1, partsDone: 0, google: [], googleCounts: {}, full: false, lastChecked: NOW - 12, nextCheck: null, checkEvery: 120, checking: false, result: null, filesWritten: false, warnings: [], cancelRequested: false };
	const waiting = { ...base, state: "waiting", stages: { total: 0, sent: 0, read: 0, in: 0, partsSent: 1, partsAtGoogle: 1, partsIn: 0, partsToSend: 0, checks: { total: 353, sent: 353, read: 120, in: 0 } } } as never;
	const parts = runParts({ status: done, compress: null, moves: null, ai: waiting, expect: { copies: false, moves: false, ai: true, reading: true }, clickedAt: null });
	const row = parts.find((part) => part.key === "ai");
	assert.deepEqual([row?.name, row?.words, row?.done, row?.total, row?.unit], ["AI check (Google)", "Google is checking the correction windows. Usually a few minutes", 120, 353, "windows"]);
	const finished = { ...base, state: "done", partsDone: 1, result: { sheets: 0, checks: 353, checksMarked: 41 } } as never;
	const doneRow = runParts({ status: done, compress: null, moves: null, ai: finished, expect: { copies: false, moves: false, ai: true, reading: true }, clickedAt: null }).find((part) => part.key === "ai");
	assert.deepEqual([doneRow?.state, doneRow?.done, doneRow?.unit, doneRow?.note], ["done", 353, "windows", "41 corrections found"]);
});

test("a corrections-only run says its windows while packing, and says plainly when AI could check none (ADR-070, review F2, F3)", () => {
	const done = status({ state: "done", omrState: "done", aiBatch: { started: true }, times: { start: NOW - 400, aiStart: NOW - 215 } });
	const expect = { copies: false, moves: false, ai: true, reading: true };
	const row = (ai: unknown, at: Status = done) => runParts({ status: at, compress: null, moves: null, ai: ai as never, expect, clickedAt: null }).find((part) => part.key === "ai");
	const base = { id: "b", message: "", created: "", sheets: 0, notSent: 0, parts: 1, partsDone: 1, google: [], googleCounts: {}, full: false, lastChecked: NOW - 12, nextCheck: null, checkEvery: 120, checking: false, result: null, filesWritten: true, warnings: [], cancelRequested: false };
	// Packing: the windows, for Google or for AI at once; a batch of boxes says what 2.6.1 said.
	const packing = { ...base, state: "packing", partsDone: 0, filesWritten: false, packed: { done: 0, total: 0 } };
	assert.equal(row({ ...packing, windowsOnly: true })?.words, "Packing the correction windows for Google");
	assert.equal(row({ ...packing, windowsOnly: true, mode: "now" })?.words, "Packing the correction windows for AI");
	assert.equal(row({ ...packing, sheets: 2727 })?.words, "Packing the sheets for Google");
	assert.equal(row({ ...packing, mode: "now" })?.words, "Packing the correction windows for AI");
	// Before the batch's own state arrives: what the run's status says was started.
	const started = (batch?: { mode?: "now"; windowsOnly?: boolean }) => status({ state: "done", omrState: "done", aiBatch: { started: true, batch }, times: { start: NOW - 400 } });
	assert.equal(row(null, started({ windowsOnly: true }))?.words, "Packing the correction windows for Google");
	assert.equal(row(null, started({ windowsOnly: true, mode: "now" }))?.words, "Packing the correction windows for AI");
	assert.equal(row(null, started())?.words, "Packing the sheets for Google");
	assert.equal(row(null, started({ mode: "now" }))?.words, "Packing the sheets for Google");  // 2.6.1's words
	// Every window refused (it happened: 41 of 41): said, never a quiet "AI check 0 · Done".
	const result = { sheets: 0, values: 0, skipped: 0, now: 0, failed: 0, notSent: 0, costUsd: 0, tokens: { batchIn: 0, batchOut: 0, nowIn: 0, nowOut: 0 }, notes: [], checks: 0, checksMarked: 0, checksNow: 0, checksFailed: 41 };
	const refused = { ...base, state: "done", mode: "now", checks: 41, checksNotSent: 0, values: 0, windowsOnly: true, result,
		stages: { total: 0, sent: 0, read: 0, in: 0, partsSent: 0, partsAtGoogle: 0, partsIn: 1, partsToSend: 0, checks: { total: 41, sent: 41, read: 41, in: 41 } } };
	const said = "AI could not check the correction windows: Correction is this computer's own check, and the corrected values are blank.";
	const failed = row(refused);
	assert.deepEqual([failed?.name, failed?.state, failed?.done, failed?.unit, failed?.note, failed?.problem], ["AI check", "done", 0, "windows", null, said]);
	assert.equal(row({ ...refused, mode: undefined })?.problem, said, "at Google too");
	assert.equal(row({ ...refused, values: undefined })?.problem, "AI could not check the correction windows: Correction is this computer's own check.", "no value columns");
	assert.equal(row({ ...base, state: "nothing", windowsOnly: true, checks: 0, checksNotSent: 3, values: 0 })?.problem, said, "none could be packed");
	assert.equal(row({ ...base, state: "nothing", windowsOnly: true, values: 0 })?.problem, null, "no window flagged: nothing to say");
	const some = row({ ...refused, result: { ...result, checks: 30, checksMarked: 5, checksFailed: 11 } });
	assert.deepEqual([some?.done, some?.note, some?.problem], [30, "5 corrections found", null]);
	// A template with a box whose windows were all refused: as in 2.6.1 (no note, no problem).
	const box = row({ ...refused, windowsOnly: undefined });
	assert.deepEqual([box?.name, box?.done, box?.note, box?.problem], ["AI check", 0, null, null]);
	assert.equal(row({ ...base, state: "nothing", mode: "now", checks: 0, checksNotSent: 3, values: 0 })?.problem, null);
});

test("Google not reachable or nothing sent: said on its row, the run is not stuck", () => {
	const done = status({ state: "done", omrState: "done", contactState: "done", aiBatch: { started: false, reason: "No AI key is set up on this computer." } });
	const parts = runParts({ status: done, compress: null, moves: null, ai: null, expect: { copies: false, moves: false, ai: true, reading: true }, clickedAt: null });
	const row = parts.find((part) => part.key === "ai");
	assert.equal(row?.state, "error");
	assert.match(row?.problem ?? "", /^Nothing was sent to Google: No AI key/);
	assert.equal(parts.find((part) => part.key === "files")?.state, "done");
	assert.equal(runTitle(parts, done), "Done");
});

test("speed over the last half minute, time left rounded, durations and the clock in words", () => {
	let samples = addSample([], 0, 0);
	for (let t = 1; t <= 40; t++) samples = addSample(samples, t, t * 10);
	assert.ok(samples[0].t >= 9, "only the last half minute and one before it");
	assert.equal(Math.round(partRate(samples, { done: 400, started: null }, 40) ?? 0), 600);
	assert.equal(partRate([{ t: 0, n: 0 }, { t: 2, n: 5 }], { done: 5, started: null }, 2), null, "under 3 s: working it out");
	assert.equal(Math.round(partRate([], { done: 300, started: 100 }, 130) ?? 0), 600, "a screen opened during the run: its average");
	assert.equal(timeLeftWords(43), "about 45 s left");
	assert.equal(timeLeftWords(2), "about 5 s left");
	assert.equal(timeLeftWords(131), "about 2 min 10 s left");
	assert.equal(timeLeftWords(120), "about 2 min left");
	assert.equal(timeLeftWords(840), "about 14 min left");
	assert.equal(tookWords(161), "2 min 41 s");
	assert.equal(tookWords(0.4), "1 s");
	assert.equal(clockWords(112), "1:52");
	assert.equal(clockWords(3849), "1:04:09");
});
