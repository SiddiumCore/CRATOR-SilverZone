import { test } from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import { act, create, type ReactTestRenderer } from "react-test-renderer";
import { FormLookNotice, useFormLook } from "../src/components/FormLook";
import { formLookWords, watchFormLook } from "../src/lib/formLook";
import type { FormLook } from "../src/api/platform";

// Before a run: the first scans are compared with the chosen template (owner, 22 December 2026). Only a warning.

const other: FormLook = { state: "done", verdict: "other", looked: 5, errors: 5, noMarks: 0, folders: [] };
const START_ANYWAY = "If you start anyway, nearly all sheets become errors, with no answers in the result files, and a few may get wrong answers.";

test("nothing is said while looking, when the sheets fit, or when nothing can be told", () => {
	const quiet: Array<FormLook | null> = [
		null, { state: "looking" }, { ...other, verdict: "fits", errors: 1 }, { ...other, verdict: "unknown", looked: 2, errors: 2 }, { state: "done" },
		{ ...other, looked: 0, errors: 0 },
	];
	for (const look of quiet) assert.equal(formLookWords(look, "Form A"), null);
});

test("the warning says what was seen, what happens, and what to do", () => {
	assert.deepEqual(formLookWords({ ...other, errors: 4 }, "Form A"), {
		title: "These scans do not look like this template",
		text: `4 of the 5 sheets looked at do not match “Form A”. ${START_ANYWAY}`,
		advice: "Choose another template, or check that this is the right folder.",
		ready: "Form A: these scans do not look like it",
		use: null,
	});
	assert.equal(formLookWords(other, "Form A")?.text, `None of the 5 sheets looked at matches “Form A”. ${START_ANYWAY}`);
	assert.equal(formLookWords({ ...other, looked: 1, errors: 1 }, "Form A")?.text, `The sheet looked at does not match “Form A”. ${START_ANYWAY}`);
	assert.equal(
		formLookWords({ ...other, errors: 3, unsure: 2 }, "Form A")?.text,
		"3 of the 5 sheets looked at do not match “Form A”, and 2 more hardly do. If you start anyway, many sheets become errors, with no answers in the result files, and others may get wrong answers.",
	);
	assert.ok(formLookWords({ ...other, errors: 4, unsure: 1 }, "Form A")?.text.startsWith("4 of the 5 sheets looked at do not match “Form A”, and 1 more hardly does. If you start anyway, nearly all sheets"));
	assert.equal(formLookWords({ ...other, noMarks: 5 }, "Form A")?.text, `The corner marks of “Form A” were not found on any of the 5 sheets looked at. ${START_ANYWAY}`);
	assert.ok(formLookWords({ ...other, errors: 4, noMarks: 4 }, "Form A")?.text.startsWith("The corner marks of “Form A” were not found on 4 of the 5 sheets looked at. "));
	// Only some of them for want of the corner marks: the other sentence, which is true of all.
	assert.ok(formLookWords({ ...other, errors: 4, noMarks: 3 }, "Form A")?.text.startsWith("4 of the 5 sheets looked at do not match “Form A”. "));
	assert.ok(formLookWords({ ...other, noMarks: 4 }, "Form A")?.text.startsWith("None of the 5 sheets looked at matches “Form A”. "));
});

test("the template they do look like is named; one can be chosen at once", () => {
	const named = (...names: string[]) => formLookWords({ ...other, named: names.map((name) => ({ id: name.toLowerCase(), name })) }, "Form A");
	assert.equal(named("B")?.advice, "They look like sheets of “B”. Choose another template, or check that this is the right folder.");
	assert.deepEqual(named("B")?.use, { id: "b", name: "B" });
	assert.ok(named("B", "C", "D")?.advice.startsWith("They look like sheets of “B”, “C” or “D”. "));
	assert.equal(named("B", "C")?.use, null);
	assert.equal(named()?.use, null);
	const page = (words: NonNullable<ReturnType<typeof named>>) => renderToStaticMarkup(<FormLookNotice words={words} onUse={() => void 0} />);
	assert.match(page(named("B")!), /role="status".*Use that template/);
	assert.doesNotMatch(page(named("B", "C")!), /<button/);
});

test("folders of another form in a batch are named", () => {
	const some = (folders: string[]) => formLookWords({ ...other, verdict: "some", looked: 10, errors: 9, folders, named: [{ id: "b", name: "B" }] }, "Form A");
	assert.deepEqual(some(["MBDL003", "MBDL007"]), {
		title: "Some of these scans do not look like this template",
		text: "In MBDL003 and MBDL007, 9 of the 10 sheets looked at do not match “Form A”. If you start anyway, nearly all sheets in these folders become errors, with no answers in the result files, and a few may get wrong answers.",
		advice: "Check these folders, or process them on their own with their own template.",
		ready: "Form A: some of these scans do not look like it",
		use: null,
	});
	const one = some(["MBDL003"])!;
	assert.ok(one.text.startsWith("In MBDL003, 9 of") && one.text.includes("nearly all sheets in this folder become errors"));
	assert.equal(one.advice, "Check this folder, or process it on its own with its own template.");
	assert.ok(some(["A", "B", "C"])?.text.startsWith("In A, B and C, "));
	assert.ok(some(["A", "B", "C", "D"])?.text.startsWith("In A, B and 2 more, "));
	assert.ok(some([""])?.text.startsWith("In the scanned sheets folder itself, "));
});

const TIMES = { first: 1, again: 1, giveUp: 1000 };
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Asks through `answers` in turn (the last again and again), and collects what is told. */
function watch(answers: Array<FormLook | Error>, times = TIMES) {
	const seen = { asked: 0, told: [] as FormLook[], stop: () => void 0 as void };
	seen.stop = watchFormLook(async () => {
		const answer = answers[Math.min(seen.asked++, answers.length - 1)];
		if (answer instanceof Error) throw answer;
		return answer;
	}, (look) => seen.told.push(look), times);
	return seen;
}

test("the agent is asked until the look is done, and the named template may follow", async () => {
	const naming = { ...other, naming: true };
	const seen = watch([{ state: "looking" }, { state: "looking" }, naming, { ...other, named: [] }]);
	await pause(150);
	assert.deepEqual(seen.told, [naming, { ...other, named: [] }]);
	assert.equal(seen.asked, 4);
});

test("an agent that fails or never answers gives no warning and is left alone", async () => {
	const failed = watch([new Error("gone")]);
	const slow = watch([{ state: "looking" }], { ...TIMES, giveUp: 30 });
	await pause(120);
	const asked = slow.asked;
	await pause(60);
	assert.deepEqual([failed.asked, failed.told, slow.told], [1, [], []]);
	assert.equal(slow.asked, asked);
});

test("an answer for a folder or template chosen before is not told", async () => {
	let answer: (look: FormLook) => void = () => void 0;
	const told: FormLook[] = [];
	const stop = watchFormLook(() => new Promise((resolve) => { answer = resolve; }), (look) => told.push(look), TIMES);
	await pause(40);
	stop();
	answer(other);
	await pause(20);
	assert.deepEqual(told, []);
	const never = watch([other], { ...TIMES, first: 30 });
	never.stop(); // changed again at once: not even asked
	await pause(60);
	assert.equal(never.asked, 0);
});

test("the agent is asked again when the window comes back to the front and when the same choice is made again", async () => {
	const window = Object.assign(new EventTarget(), { location: { href: "http://127.0.0.1/", origin: "http://127.0.0.1", search: "", hash: "" } });
	const answers: FormLook[] = [other, other, { ...other, verdict: "fits", errors: 0 }];
	const asked: string[] = [];
	const before = { window: Object.getOwnPropertyDescriptor(globalThis, "window"), fetch: globalThis.fetch };
	Object.defineProperty(globalThis, "window", { value: window, configurable: true, writable: true });
	globalThis.fetch = (async (url: string) => {
		asked.push(new URL(url, "http://127.0.0.1").searchParams.get("template") ?? "");
		return new Response(JSON.stringify(answers[Math.min(asked.length, answers.length) - 1]), { headers: { "Content-Type": "application/json" } });
	}) as typeof fetch;
	const shown: Array<string | undefined> = [];
	let askAgain = () => void 0 as void;
	function Page({ template }: { template: string }) {
		const [look, again] = useFormLook("C:\\scans", template, "1");
		askAgain = again;
		shown.push(look?.verdict);
		return null;
	}
	let page: ReactTestRenderer;
	const settled = (action: () => void) => act(async () => {
		action();
		await pause(400);
	});
	try {
		await settled(() => { page = create(<Page template="a" />); });
		assert.deepEqual([asked, shown.at(-1)], [["a"], "other"]);
		shown.length = 0;
		await settled(() => window.dispatchEvent(new Event("focus")));
		assert.equal(asked.length, 2);
		assert.ok(shown.every((verdict) => verdict === "other")); // the warning stays until the next answer: no flicker
		await settled(() => askAgain());
		assert.deepEqual([asked, shown.at(-1)], [["a", "a", "a"], "fits"]);
		shown.length = 0;
		await settled(() => page.update(<Page template="b" />));
		assert.deepEqual([asked.at(-1), shown[0]], ["b", undefined]); // an answer for another template is never shown
		await settled(() => page.unmount());
		await settled(() => window.dispatchEvent(new Event("focus")));
		assert.equal(asked.length, 4);
	} finally {
		globalThis.fetch = before.fetch;
		if (before.window) Object.defineProperty(globalThis, "window", before.window);
		else delete (globalThis as { window?: unknown }).window;
	}
});
