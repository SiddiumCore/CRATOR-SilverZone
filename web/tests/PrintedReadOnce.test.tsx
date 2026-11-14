import { test } from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import { DEFAULT_PREFS, migratePreferences } from "../src/lib/store";
import { READ_ONCE_OPTIONS, storedReadOnceChoice } from "../src/lib/printedReadOnce";
import { NotReadChoice, ReadOnceChoice } from "../src/editor/ReadOnceChoices";

// ADR-061: Settings > Processing defaults > Printed values read once; the drawer's two choices under a value.

test("printed values are read once as set in the template unless Settings say Off", () => {
	assert.equal(DEFAULT_PREFS.printedReadOnce, "on");
	assert.equal(migratePreferences({}).prefs.printedReadOnce, "on");
	assert.equal(migratePreferences({ printedReadOnce: "off" }).prefs.printedReadOnce, "off");
	assert.equal(migratePreferences({ printedReadOnce: "always" }).prefs.printedReadOnce, "on");
	assert.deepEqual(READ_ONCE_OPTIONS.map((option) => option.label), ["As set in the template", "Off"]);
});

test("a reading started from Results follows the stored setting", () => {
	const stored = new Map<string, string>();
	(globalThis as unknown as { window: unknown }).window = { localStorage: { getItem: (key: string) => stored.get(key) ?? null } };
	assert.equal(storedReadOnceChoice(), "on");
	stored.set("crator-prefs-v2", JSON.stringify({ printedReadOnce: "off" }));
	assert.equal(storedReadOnceChoice(), "off");
	stored.set("crator-prefs-v2", "{not json");
	assert.equal(storedReadOnceChoice(), "on");
});

test("the drawer says why a ticked print is always read, and what reading once does", () => {
	const output = { name: "Code_Printed", rect: [1, 2, 3, 4] as [number, number, number, number], readOnce: true };
	const refused = renderToStaticMarkup(<ReadOnceChoice output={output} verdict={{ name: "Code_Printed", ok: false, reason: "Its print is too small (20 px letters) for CRATOR to tell one character from another reliably: it is always read." }} onChange={() => {}} />);
	assert.match(refused, /The same print on many sheets: read it once/);
	assert.match(refused, /data-read-once="refused"/);
	assert.match(refused, /Always read: Its print is too small/);
	const admitted = renderToStaticMarkup(<ReadOnceChoice output={output} verdict={{ name: "Code_Printed", ok: true, reason: "" }} onChange={() => {}} />);
	assert.match(admitted, /data-read-once="on"/);
	assert.match(admitted, /every 20th are read anyway/);
	const off = renderToStaticMarkup(<ReadOnceChoice output={{ name: "Subject_Printed" }} onChange={() => {}} />);
	assert.match(off, /data-read-once="off"/);
	const notRead = renderToStaticMarkup(<NotReadChoice output={{ name: "School_Name_Printed", doNotRead: true }} onChange={() => {}} />);
	assert.match(notRead, /Do not read this value/);
	assert.match(notRead, /blank and marked not read/);
	assert.doesNotMatch(renderToStaticMarkup(<NotReadChoice output={{ name: "School" }} onChange={() => {}} />), /marked not read/);
});
