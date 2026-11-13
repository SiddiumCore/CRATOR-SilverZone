import { test } from "node:test";
import assert from "node:assert/strict";
import { renamedColumns, withRenamedColumns } from "../src/editor/model";
import type { TemplateDocument } from "../src/api/platform";

// Owner, 11 November 2026: renaming his columns to "..._Printed" and "..._Handwritten" in the drawer moved them after
// Q50 in the result files, because the order saved for the template still named them the old way. A renamed column
// now keeps its place, and its title, in the saved order.

type Meta = TemplateDocument["crator"];
const zone = (id: string, name: string, outputs?: string[]) => ({
	id, kind: "handwriting" as const, name, rect: [0, 0, 10, 10] as [number, number, number, number], engine: "local" as const,
	...(outputs ? { outputs: outputs.map((output) => ({ name: output })) } : {}),
});
const meta = (zones: ReturnType<typeof zone>[], extra: Partial<Meta> = {}) => ({ schema: 2, name: "T", fields: [], zones, ...extra }) as unknown as Meta;

test("a renamed box keeps its place and title in the saved order", () => {
	const before = meta([zone("z1", "Participant_Name"), zone("z2", "Contact", ["Mobile", "Email"])], {
		columns: ["Participant_Name", "Q1", "Mobile", "Email"],
		resultLayout: ["Participant_Name", { fixed: "file" }, "Q1", "Mobile", "Email"],
		resultTitles: { columns: { Participant_Name: "Student" } },
	});
	const after = meta([zone("z1", "Participant_Name_Printed"), zone("z2", "Contact", ["Mobile_Handwritten", "Email"])], {
		columns: before.columns, resultLayout: before.resultLayout, resultTitles: before.resultTitles,
	});
	const renamed = renamedColumns(before, after);
	assert.deepEqual([...renamed], [["Participant_Name", "Participant_Name_Printed"], ["Mobile", "Mobile_Handwritten"]]);
	const fixed = withRenamedColumns(after, renamed);
	assert.deepEqual(fixed.columns, ["Participant_Name_Printed", "Q1", "Mobile_Handwritten", "Email"]);
	assert.deepEqual(fixed.resultLayout, ["Participant_Name_Printed", { fixed: "file" }, "Q1", "Mobile_Handwritten", "Email"]);
	assert.deepEqual(fixed.resultTitles, { columns: { Participant_Name_Printed: "Student" } });
});

test("adding or removing a value is not a rename; nothing to carry leaves the template as it is", () => {
	const before = meta([zone("z2", "Contact", ["Mobile", "Email"])], { columns: ["Mobile", "Email"] });
	const after = meta([zone("z2", "Contact", ["Mobile", "Email", "WhatsApp"])], { columns: ["Mobile", "Email"] });
	assert.equal(renamedColumns(before, after).size, 0);
	assert.equal(withRenamedColumns(after, new Map()), after);
	const swapped = meta([zone("z2", "Contact", ["Email", "Mobile"])], { columns: ["Mobile", "Email"] });
	assert.deepEqual(withRenamedColumns(swapped, renamedColumns(before, swapped)).columns, ["Email", "Mobile"]);
});

test("a renamed column left out of the result files stays out under its new name", () => {
	const before = meta([zone("z1", "Mobile_Number"), zone("z2", "Email")], { resultHidden: { columns: ["Mobile_Number", "Email"], fixed: ["notes"] } });
	const after = { ...before, zones: [zone("z1", "Mobile_Number_Handwritten"), zone("z2", "Email")] } as unknown as Meta;
	const next = withRenamedColumns(after, renamedColumns(before, after));
	assert.deepEqual(next.resultHidden, { columns: ["Mobile_Number_Handwritten", "Email"], fixed: ["notes"] });
});
