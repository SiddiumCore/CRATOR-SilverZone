import { test } from "node:test";
import assert from "node:assert/strict";
import type { BubbleField, TemplateDocument, Zone } from "../src/api/platform";
import { layerSequence, movedKeys, resultColumns, type Rect } from "../src/editor/model";

// The drawer's Layers list, arranged by dragging (owner, 1 November 2026): the same rule as
// src/generic/fields.py layer_order / output_columns (tests/test_column_order.py checks that side).

const choice = (id: string, name: string, origin: [number, number], rows = 1): BubbleField =>
	({ id, kind: "choice", name, role: "info", axis: "rows", rows, cols: 2, origin, bubble: [20, 20], gap: [30, 30], values: ["A", "B"], labels: rows === 1 ? [name] : { prefix: name, start: 1 } }) as unknown as BubbleField;
const fields = [choice("q", "Q", [100, 900], 3), choice("top", "Top", [100, 100])];
const zones = [{ id: "z", kind: "barcode", name: "Code", rect: [100, 500, 300, 60] } as Zone];
const rects: Record<string, Rect> = { q: [100, 900, 50, 80], top: [100, 100, 50, 20], z: [100, 500, 300, 60], mid: [100, 700, 50, 20] };
const items = ["q", "top", "z"];
const sequence = (ids: string[], order?: string[]) => layerSequence(ids, (id) => id, (id) => rects[id], order);
const layer = (id: string) => (id === "z" ? { zone: zones[0] } : { field: fields.find((field) => field.id === id) as BubbleField });
const meta = (extra: Partial<TemplateDocument["crator"]> = {}) => ({ name: "T", fields, zones, ...extra }) as TemplateDocument["crator"];

test("without an arranged order the list is in page order", () => {
	assert.deepEqual(sequence(items), ["top", "z", "q"]);
});

test("an arranged order wins; items not in it follow in page order; unknown and repeated ids are ignored", () => {
	assert.deepEqual(sequence(items, ["q", "top", "z"]), ["q", "top", "z"]);
	assert.deepEqual(sequence([...items, "mid"], ["q", "gone", "q", "top"]), ["q", "top", "z", "mid"]);
});

test("moving a layer, or several together, to a place in the list", () => {
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["d"]), 0), ["d", "a", "b", "c"]);
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["a"]), 4), ["b", "c", "d", "a"]);
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["b", "d"]), 0), ["b", "d", "a", "c"]);
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["b", "d"]), 1), ["a", "b", "d", "c"]); // dropped on one of its own rows: gathered there
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["b"]), 3), ["a", "c", "b", "d"]); // Alt+Down: after the next one
	assert.deepEqual(movedKeys(["a", "b", "c", "d"], new Set(["c"]), 1), ["a", "c", "b", "d"]); // Alt+Up: before the previous one
});

test("the result columns follow the layers, and a saved Results order still wins", () => {
	const columns = (ids: string[], extra = {}) => resultColumns(meta(extra), ids.map(layer)).map((entry) => entry.column);
	assert.deepEqual(columns(["top", "z", "q"]), ["Top", "Code", "Q1", "Q2", "Q3"]);
	assert.deepEqual(columns(["q", "top", "z"]), ["Q1", "Q2", "Q3", "Top", "Code"]);
	assert.deepEqual(columns(["q", "top", "z"], { columns: ["Code"] }), ["Code", "Q1", "Q2", "Q3", "Top"]);
	assert.deepEqual(columns(["top", "q"], { groups: [{ column: "Both", labels: ["Q1", "Q2"] }] }), ["Top", "Both", "Q3"]);
});
