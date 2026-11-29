import { test } from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import type { Zone } from "../src/api/platform";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import { NotReadChoice } from "../src/editor/NotReadChoice";
import { CorrectionWindowPanel, DETAIL_COLUMN, valueColumnProblem } from "../src/editor/CorrectionWindowPanel";
import { columnWriters, innerBoxes, itemColumns, movedInnerBoxes, OVERLAP_FREE, usedColumns, windowValueColumns, ZONE_TOOLS } from "../src/editor/model";
import { withColumnsAfterCorrection } from "../src/lib/resultColumns";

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
	assert.match(html, /The printed details themselves are not read; a print box can name a column/);
	assert.doesNotMatch(html, /Corrected values: on a sheet/); // no box names one: nothing said about them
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

// ADR-068: a print box may name the column of its detail's corrected value (read by AI on the sheets it marks).
const withValues: Zone = {
	...window,
	ai: true,
	printBoxes: [
		{ name: "Student's name", rect: [11, 218, 849, 51], detail: "name", column: "Name_Corrected" },
		{ name: "Class", rect: [13, 294, 106, 59] },
		{ name: "Parent's name", rect: [860, 187, 430, 69], detail: "parent", column: "Parent_Name_Corrected" },
		{ name: "Parent's name, second line", rect: [860, 256, 290, 22], detail: "parent", column: "Parent_Name_Corrected" },
	],
};

test("a print box's corrected value has a column of its own, once per detail (ADR-068)", () => {
	assert.deepEqual(windowValueColumns(withValues), ["Name_Corrected", "Parent_Name_Corrected"]);
	assert.deepEqual(itemColumns({ zone: withValues }), ["Name_Corrected", "Parent_Name_Corrected"]);
	assert.deepEqual([...usedColumns([], [withValues])].sort(), ["name_corrected", "parent_name_corrected"]); // taken (any case)
	assert.deepEqual(DETAIL_COLUMN, { name: "Name_Corrected", class: "Class_Corrected", section: "Section_Corrected", subject: "Subject_Corrected", parent: "Parent_Name_Corrected" });
	// the panel: the choice on every box, the column of those set, what the columns hold
	const html = renderToStaticMarkup(
		<CorrectionWindowPanel zone={withValues} onChange={() => {}} drawing={null} onDraw={() => {}} nameInput={(value, _commit, label) => <input value={value} aria-label={label} readOnly />} />,
	);
	assert.equal((html.match(/aria-label="Corrected value"/g) ?? []).length, 4);
	assert.match(html, /<option value="name" selected="">Student&#x27;s name<\/option>/);
	assert.equal((html.match(/aria-label="Column of the corrected value"/g) ?? []).length, 3);
	assert.match(html, /value="Parent_Name_Corrected"/);
	assert.match(html, /Corrected values: on a sheet whose Correction AI makes 1/);
	assert.match(html, /listed in Handwriting To Check/);
	assert.match(html, /one more for the corrected values of each sheet AI marks/);
});

test("a value column that cannot be is said under its box (as the agent refuses it)", () => {
	const boxes = withValues.printBoxes ?? [];
	assert.equal(valueColumnProblem(boxes, 0), null);
	assert.equal(valueColumnProblem(boxes, 3), null); // the second line of the parent's name shares its column
	assert.equal(valueColumnProblem([{ ...boxes[0], column: "" }], 0), "Name the column.");
	assert.equal(valueColumnProblem([{ ...boxes[0], column: "Name.Corrected" }], 0), "A column name cannot contain a full stop.");
	assert.match(valueColumnProblem([{ ...boxes[0], column: 'Name"X' }], 0) ?? "", /Cannot contain/);
	assert.match(valueColumnProblem([boxes[0], { ...boxes[2], column: "Name_Corrected" }], 1) ?? "", /holds another detail/);
	assert.match(valueColumnProblem([boxes[0], { ...boxes[0], name: "Again", column: "Other" }], 1) ?? "", /goes into "Name_Corrected" already/);
});

test("a value column that another box or field writes is a problem, as the agent refuses it (WP-REL, 2.6.0)", () => {
	// The contact box's own column given to the parent's corrected value: AI's value would replace that reading.
	const contact: Zone = {
		id: "z_contact",
		kind: "handwriting",
		name: "Contact details",
		rect: [300, 1480, 900, 120],
		outputs: [{ name: "Parent's_Name_Handwritten", hint: "" }, { name: "Mobile_Number_Handwritten", hint: "" }],
	};
	const parentHere = { ...withValues, printBoxes: (withValues.printBoxes ?? []).map((box) => (box.detail === "parent" ? { ...box, column: "Parent's_Name_Handwritten" } : box)) };
	const writers = columnWriters({ fields: [], zones: [contact, parentHere] });
	assert.deepEqual(
		writers.map((writer) => writer.column),
		["Parent's_Name_Handwritten", "Mobile_Number_Handwritten", "Name_Corrected", "Parent's_Name_Handwritten"], // before any merging
	);
	const taken = writers.filter((writer) => writer.zoneId !== parentHere.id);
	const boxes = parentHere.printBoxes ?? [];
	const parent = boxes.findIndex((box) => box.detail === "parent");
	assert.equal(valueColumnProblem(boxes, parent, taken), `"Parent's_Name_Handwritten" is a column of Contact details already: give the corrected value a column of its own.`);
	assert.equal(valueColumnProblem(boxes, 0, taken), null); // Name_Corrected is its own
	assert.equal(valueColumnProblem(withValues.printBoxes ?? [], parent, taken), null); // the default column is free
	// The drawer shows it under the box.
	const html = renderToStaticMarkup(
		<CorrectionWindowPanel zone={parentHere} onChange={() => {}} drawing={null} onDraw={() => {}} taken={taken} nameInput={(value, _commit, label) => <input value={value} aria-label={label} readOnly />} />,
	);
	assert.match(html, /is a column of Contact details already: give the corrected value a column of its own/);
	// A bubble block's label counts too.
	const roll = columnWriters({ fields: [{ id: "f1", name: "Roll", kind: "custom", role: "identity", origin: [10, 10], rows: 1, cols: 1, labels: ["Name_Corrected"] } as never], zones: [withValues] });
	assert.match(valueColumnProblem(withValues.printBoxes ?? [], 0, roll.filter((writer) => writer.zoneId !== withValues.id)) ?? "", /is a column of Roll already/);
});

test("choosing a detail gives its column, or the column another box already sends that detail to", () => {
	const changes: Array<Partial<Zone>> = [];
	const plain: Zone = { ...window, printBoxes: [{ name: "Parent's name", rect: [1, 1, 5, 5], detail: "parent", column: "Parent_X" }, { name: "Second line", rect: [1, 7, 5, 5] }, { name: "Class", rect: [1, 13, 5, 5] }] };
	const element = CorrectionWindowPanel({ zone: plain, onChange: (patch) => changes.push(patch), drawing: null, nameInput: (value) => value });
	const selects: Array<{ props: { onChange: (event: { target: { value: string } }) => void } }> = [];
	const walk = (node: unknown): void => {
		if (!node || typeof node !== "object") return;
		if (Array.isArray(node)) {
			node.forEach(walk);
			return;
		}
		const item = node as { type?: unknown; props?: { children?: unknown; "aria-label"?: string } };
		if (item.type === "select" && item.props?.["aria-label"] === "Corrected value") selects.push(item as never);
		const children = item.props?.children;
		for (const child of Array.isArray(children) ? children : [children]) walk(child);
	};
	walk(element);
	selects[1].props.onChange({ target: { value: "parent" } });
	selects[2].props.onChange({ target: { value: "class" } });
	selects[0].props.onChange({ target: { value: "" } });
	assert.deepEqual(changes[0].printBoxes?.[1], { name: "Second line", rect: [1, 7, 5, 5], detail: "parent", column: "Parent_X" });
	assert.deepEqual(changes[1].printBoxes?.[2], { name: "Class", rect: [1, 13, 5, 5], detail: "class", column: "Class_Corrected" });
	assert.deepEqual(changes[2].printBoxes?.[0], { name: "Parent's name", rect: [1, 1, 5, 5] });
});

test("new value columns go right after Correction in the template's column order", () => {
	const columns = ["Q1", "Q2", "Mobile"];
	const layout = [{ fixed: "file" }, "Q1", "Q2", "Mobile", { fixed: "error" }, { fixed: "check" }, { fixed: "correction" }, { fixed: "status" }];
	assert.deepEqual(withColumnsAfterCorrection(layout, [...columns, "Name_Corrected"], ["Name_Corrected"], ["check", "correction"]), [
		{ fixed: "file" }, "Q1", "Q2", "Mobile", { fixed: "error" }, { fixed: "check" }, { fixed: "correction" }, "Name_Corrected", { fixed: "status" },
		{ fixed: "notes" }, { fixed: "folder" }, { fixed: "path" },
	]);
	// no layout saved: made from the default, the new columns after Correction
	assert.deepEqual(withColumnsAfterCorrection(undefined, columns, ["Name_Corrected"], ["check", "correction"]).slice(-2), [{ fixed: "correction" }, "Name_Corrected"]);
	// no Correction column: where a new column goes
	assert.equal(withColumnsAfterCorrection(undefined, columns, ["Name_Corrected"], []).includes("Name_Corrected"), false);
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
