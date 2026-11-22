import { test } from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import type { Zone } from "../src/api/platform";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import { NotReadChoice } from "../src/editor/NotReadChoice";
import { CorrectionWindowPanel } from "../src/editor/CorrectionWindowPanel";
import { innerBoxes, itemColumns, movedInnerBoxes, OVERLAP_FREE, usedColumns, ZONE_TOOLS } from "../src/editor/model";

// ADR-064: the printed details are not read any more; a correction window marks where they are printed.

const window: Zone = {
	id: "z_printed",
	kind: "correction",
	name: "Printed details",
	rect: [0, 86, 1290, 378],
	printBoxes: [
		{ name: "Student's name", rect: [11, 218, 849, 51] },
		{ name: "Class", rect: [13, 294, 106, 59] },
	],
	ignore: [[860, 356, 370, 16]],
};

test("a correction window writes no column and may overlap other boxes", () => {
	assert.deepEqual(itemColumns({ zone: window }), []);
	assert.equal(usedColumns([], [window]).size, 0);
	assert.ok(OVERLAP_FREE.has("correction"));
	const tool = ZONE_TOOLS.find((item) => item.kind === "correction");
	assert.ok(tool && tool.label === "Correction window" && tool.key === "p");
	// a handwriting box still writes its values
	const box: Zone = { id: "z1", kind: "handwriting", name: "Contact", rect: [0, 0, 10, 10], outputs: [{ name: "Mobile" }, { name: "Email" }] };
	assert.deepEqual(itemColumns({ zone: box }), ["Mobile", "Email"]);
});

test("its print boxes are drawn and moved with it, like a handwriting box's value boxes", () => {
	assert.deepEqual(innerBoxes(window).map((item) => item.name), ["Student's name", "Class"]);
	const moved = movedInnerBoxes(window, 5, -3);
	assert.deepEqual(moved.printBoxes?.map((item) => item.rect), [[16, 215, 849, 51], [18, 291, 106, 59]]);
	assert.deepEqual(movedInnerBoxes({ ...window, printBoxes: [] }, 5, 5), {});
	const values: Zone = { id: "z2", kind: "handwriting", name: "Contact", rect: [0, 0, 100, 50], outputs: [{ name: "A", rect: [1, 1, 10, 10] }, { name: "B" }] };
	assert.deepEqual(innerBoxes(values), [{ name: "A", rect: [1, 1, 10, 10] }]);
	assert.deepEqual(movedInnerBoxes(values, 1, 1).outputs, [{ name: "A", rect: [2, 2, 10, 10] }, { name: "B" }]);
});

test("the side panel says what the window does and lists its print boxes", () => {
	const html = renderToStaticMarkup(
		<CorrectionWindowPanel zone={window} onChange={() => {}} drawing={null} onDraw={() => {}} nameInput={(value, _commit, label) => <input value={value} aria-label={label} readOnly />} />,
	);
	assert.match(html, /never read and have no column/);
	assert.match(html, /gets 1 in the Correction column/);
	assert.match(html, /data-print-box="Student&#x27;s name"/);
	assert.match(html, /data-print-box="Class"/);
	assert.match(html, /Areas left out of the check: 1/);
	assert.match(html, /Add print box/);
	const drawing = renderToStaticMarkup(
		<CorrectionWindowPanel zone={window} onChange={() => {}} drawing={1} onDraw={() => {}} nameInput={(value) => <span>{value}</span>} />,
	);
	assert.match(drawing, /Drag on the sheet inside the window/);
});

test("Settings no longer has Printed values read once; Do not read this value stays", () => {
	assert.equal("printedReadOnce" in DEFAULT_PREFS, false);
	assert.equal("printedReadOnce" in migratePreferences({ printedReadOnce: "off" }).prefs, false);
	const notRead = renderToStaticMarkup(<NotReadChoice output={{ name: "Mobile", doNotRead: true }} onChange={() => {}} />);
	assert.match(notRead, /Do not read this value/);
	assert.match(notRead, /blank and marked not read/);
	assert.doesNotMatch(renderToStaticMarkup(<NotReadChoice output={{ name: "Mobile" }} onChange={() => {}} />), /marked not read/);
});

test("Check with AI (ADR-066): shown with what it sends, on for the owner's window, off when not stored", () => {
	const on = renderToStaticMarkup(
		<CorrectionWindowPanel zone={{ ...window, ai: true }} onChange={() => {}} drawing={null} onDraw={() => {}} nameInput={(value) => <span>{value}</span>} />,
	);
	assert.match(on, /Check with AI/);
	assert.match(on, /role="switch" checked=""/);
	assert.match(on, /the picture of this window \(with the printed details\) goes to Google/);
	assert.match(on, /the check on this computer decides/);
	const off = renderToStaticMarkup(
		<CorrectionWindowPanel zone={window} onChange={() => {}} drawing={null} onDraw={() => {}} nameInput={(value) => <span>{value}</span>} />,
	);
	assert.doesNotMatch(off, /role="switch" checked=""/);
	const changes: Array<Partial<Zone>> = [];
	const element = CorrectionWindowPanel({ zone: window, onChange: (patch) => changes.push(patch), drawing: null, nameInput: (value) => value });
	const findSwitch = (node: unknown): { props: { onChange: (value: boolean) => void; label?: string } } | null => {
		if (!node || typeof node !== "object") return null;
		const item = node as { props?: { label?: string; children?: unknown } };
		if (item.props?.label === "Check with AI") return item as never;
		const children = item.props?.children;
		for (const child of Array.isArray(children) ? children : [children]) {
			const found = findSwitch(child);
			if (found) return found;
		}
		return null;
	};
	findSwitch(element)?.props.onChange(true);
	assert.deepEqual(changes, [{ ai: true }]);
});
