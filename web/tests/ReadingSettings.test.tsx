import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { act, create, type ReactTestRenderer } from "react-test-renderer";
import { renderToStaticMarkup } from "react-dom/server";
import { ReadingSettings } from "../src/components/ReadingSettings";
import { LightMarksPicker } from "../src/components/LightMarks";
import { SecondMarkPicker } from "../src/components/SecondMark";

const key = "crator-reading-expanded";
const stored = new Map<string, string>();
let readFails = false;
let writeFails = false;
const fakeWindow = Object.assign(new EventTarget(), {
	localStorage: {
		getItem(name: string) { if (readFails) throw new Error("Storage blocked"); return stored.get(name) ?? null; },
		setItem(name: string, value: string) { if (writeFails) throw new Error("Storage full"); stored.set(name, value); },
	},
});
Object.assign(globalThis, { window: fakeWindow });
let mounted: ReactTestRenderer[] = [];
const props = { light: "standard" as const, second: "strong" as const, onLightChange() {}, onSecondChange() {} };
function mount(element = <ReadingSettings {...props} />) {
	let renderer: ReactTestRenderer;
	act(() => { renderer = create(element); });
	mounted.push(renderer!);
	return renderer!;
}
function storageEvent(changedKey: string | null = key) {
	fakeWindow.dispatchEvent(Object.assign(new Event("storage"), { key: changedKey }));
}
function toggle(renderer: ReactTestRenderer) {
	return renderer.root.findAllByType("button").find((button) => button.props["aria-expanded"] !== undefined)!;
}
function textOf(node: any): string {
	if (typeof node === "string" || typeof node === "number") return String(node);
	if (Array.isArray(node)) return node.map(textOf).join("");
	return node?.children ? textOf(node.children) : "";
}
beforeEach(() => {
	readFails = writeFails = false;
	stored.clear();
	const reset = mount();
	act(() => storageEvent(null));
	act(() => reset.unmount());
	mounted = [];
});
afterEach(() => { act(() => mounted.forEach((renderer) => renderer.unmount())); });

test("starts collapsed with the selected choices and a real disclosure button", () => {
	const renderer = mount();
	const button = toggle(renderer);
	assert.equal(button.props.type, "button");
	assert.equal(button.props["aria-expanded"], false);
	const body = renderer.root.findByProps({ id: button.props["aria-controls"] });
	assert.equal(body.props.hidden, true);
	assert.equal(textOf(renderer.root.findByProps({ className: "xsmall secondary-text reading-summary" })), "Light marks: Standard · Second mark: Flag if strong");
});

test("opens and closes without changing either setting, and remembers both states", () => {
	let settingsChanged = false;
	const renderer = mount(<ReadingSettings {...props} onLightChange={() => settingsChanged = true} onSecondChange={() => settingsChanged = true} />);
	act(() => toggle(renderer).props.onClick());
	assert.equal(toggle(renderer).props["aria-expanded"], true);
	assert.equal(stored.get(key), "true");
	act(() => toggle(renderer).props.onClick());
	assert.equal(toggle(renderer).props["aria-expanded"], false);
	assert.equal(stored.get(key), "false");
	assert.equal(settingsChanged, false);
});

test("all mounted panels and a newly mounted panel share one preference", () => {
	const first = mount();
	const second = mount();
	assert.notEqual(toggle(first).props["aria-controls"], toggle(second).props["aria-controls"]);
	act(() => toggle(first).props.onClick());
	assert.equal(toggle(second).props["aria-expanded"], true);
	const third = mount();
	assert.equal(toggle(third).props["aria-expanded"], true);
	act(() => toggle(third).props.onClick());
	assert.equal(toggle(first).props["aria-expanded"], false);
	assert.equal(toggle(second).props["aria-expanded"], false);
});

test("another tab's preference and cleared storage update the panels", () => {
	const renderer = mount();
	stored.set(key, "true");
	act(() => storageEvent("unrelated"));
	assert.equal(toggle(renderer).props["aria-expanded"], false);
	act(() => storageEvent());
	assert.equal(toggle(renderer).props["aria-expanded"], true);
	stored.clear();
	act(() => storageEvent(null));
	assert.equal(toggle(renderer).props["aria-expanded"], false);
});

test("blocked reads and writes keep toggles working and shared in memory", () => {
	readFails = writeFails = true;
	const first = mount();
	assert.doesNotThrow(() => act(() => storageEvent()));
	assert.doesNotThrow(() => act(() => toggle(first).props.onClick()));
	const second = mount();
	assert.equal(toggle(second).props["aria-expanded"], true);
	assert.doesNotThrow(() => act(() => toggle(second).props.onClick()));
	assert.equal(toggle(first).props["aria-expanded"], false);
});

test("a failed write still updates the screen and a later write succeeds", () => {
	const renderer = mount();
	writeFails = true;
	act(() => toggle(renderer).props.onClick());
	assert.equal(toggle(renderer).props["aria-expanded"], true);
	writeFails = false;
	act(() => toggle(renderer).props.onClick());
	assert.equal(stored.get(key), "false");
});

test("the collapsed summary follows changed settings", () => {
	const renderer = mount();
	act(() => renderer.update(<ReadingSettings {...props} light="very-sensitive" second="ignore" />));
	assert.match(textOf(renderer.toJSON()), /Light marks: Very sensitive · Second mark: Ignore it/);
});

test("with Decide, Light marks can be changed and says what it is used for (4 November 2026)", () => {
	let chosen = "";
	const renderer = mount(<ReadingSettings {...props} second="decide" onLightChange={(level) => { chosen = level; }} />);
	assert.match(textOf(renderer.toJSON()), /Light marks: Standard · Second mark: Decide \(every answer by the marking rules\)/);
	act(() => toggle(renderer).props.onClick());
	const light = renderer.root.findAllByType("button").filter((button) => button !== toggle(renderer)).slice(0, 3);
	assert.deepEqual(light.map(textOf), ["Standard", "Sensitive", "Very sensitive"]);
	assert.ok(light.every((button) => !button.props.disabled && button.props["aria-disabled"] !== true));
	act(() => light[1].props.onClick());
	assert.equal(chosen, "sensitive");
	assert.match(textOf(renderer.toJSON()), /With Decide: used for roll numbers and other codes only; the marking rules read the questions\./);
	const other = mount(<ReadingSettings {...props} second="strong" />);
	assert.doesNotMatch(textOf(other.toJSON()), /With Decide/);
});

test("disabled settings keep the disclosure available", () => {
	const renderer = mount(<ReadingSettings {...props} disabled />);
	assert.equal(toggle(renderer).props.disabled, undefined);
	act(() => toggle(renderer).props.onClick());
	assert.equal(toggle(renderer).props["aria-expanded"], true);
	const buttons = renderer.root.findAllByType("button").filter((button) => button !== toggle(renderer));
	assert.equal(buttons.length, 7); // three light-mark levels and four second-mark choices (Decide, 27 October 2026)
	assert.ok(buttons.every((button) => button.props.disabled));
});

test("all light levels have accurate counts and word captions", () => {
	for (const [level, count] of [["standard", 7], ["sensitive", 9], ["very-sensitive", 11]] as const) {
		const renderer = mount(<LightMarksPicker value={level} onChange={() => {}} />);
		assert.match(textOf(renderer.toJSON()), new RegExp(`Counts ${count} of these 13 example marks\\.`));
		const captions = renderer.root.findAllByProps({ className: "mark-outcome" }).map(textOf);
		assert.equal(captions.filter((caption) => caption === "Counted").length, count);
		assert.equal(captions.filter((caption) => caption === "Left out").length, 13 - count);
	}
});

test("second-mark outcomes and counts are accurate at every light level", () => {
	for (const level of ["standard", "sensitive", "very-sensitive"] as const) {
		for (const [value, count] of [["ignore", 4], ["strong", 5], ["always", 8]] as const) {
			const renderer = mount(<SecondMarkPicker value={value} level={level} onChange={() => {}} />);
			assert.match(textOf(renderer.toJSON()), new RegExp(`Shows you ${count} of these 8 examples\\.`));
			const captions = renderer.root.findAllByProps({ className: "mark-outcome" }).map(textOf);
			assert.equal(captions.filter((caption) => caption === "Shown to you").length, count);
			assert.equal(captions.filter((caption) => caption === "Counted").length, 8 - count);
		}
	}
});

test("Decide says for every picture what counts and why, as the engine read it", () => {
	const renderer = mount(<SecondMarkPicker value="decide" level="standard" onChange={() => {}} />);
	assert.match(textOf(renderer.toJSON()), /Counts both marks in 2 of these 8 examples and never shows you the question\./);
	const items = renderer.root.findAll((node) => node.type === "li");
	assert.equal(items.length, 8);
	const outcomes: Record<string, string> = {};
	for (const item of items) {
		const caption = textOf(item.findByProps({ className: "mark-outcome" }));
		const reason = item.props["data-tip-desc"] as string;
		assert.ok(["One counts", "Both count"].includes(caption), caption);
		assert.ok(reason.startsWith(`${caption}: `), reason); // the reason can never say another outcome than the picture
		assert.equal(item.findByType("img").props.alt, `${item.props["data-tip"]}: ${reason}`);
		outcomes[item.props["data-tip"]] = caption;
	}
	assert.deepEqual(outcomes, {
		"Two filled bubbles": "Both count",
		"Filled bubble and one a little lighter": "Both count",
		"Filled bubble and crossed-out filled bubble": "One counts",
		"Tick with its tail in the next bubble": "One counts",
		"Filled bubble and half-filled bubble": "One counts",
		"Filled bubble and one much lighter": "One counts",
		"Filled bubble and small, thin tick": "One counts",
		"Filled bubble and small dot": "One counts",
	});
});

test("text, image descriptions and tooltips use everyday words without option letters", () => {
	for (const value of ["decide", "ignore", "strong", "always"] as const) {
		const renderer = mount(<ReadingSettings {...props} second={value} light="sensitive" />);
		const descriptions = renderer.root.findAll((node) => typeof node.type === "string")
			.flatMap((node) => [node.props.alt, node.props["data-tip"], node.props["data-tip-desc"], node.props["aria-label"]]).filter(Boolean);
		const allText = textOf(renderer.toJSON()) + descriptions.join(" ");
		assert.doesNotMatch(allText, /\b[A-D]\b/);
		assert.doesNotMatch(allText, /\b(?:ring|column|print|threshold|spills)\b/i);
	}
});

test("server rendering is collapsed without needing storage", () => {
	const markup = renderToStaticMarkup(<ReadingSettings {...props} />);
	assert.match(markup, /aria-expanded="false"/);
	assert.match(markup, /Light marks: Standard/);
});
