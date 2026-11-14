import { test } from "node:test";
import assert from "node:assert/strict";
import { dropAt, moveTicked, moveToPlace, range, shiftRange } from "../src/lib/columnMoves";

// Column order: ticked columns move together (owner, 14 November 2026: "tick the required columns and batch move it up
// and down for convenience"); the others keep their order, and the ticked ones keep theirs.

const LIST = ["A", "B", "C", "D", "E", "F"];
const ticks = (...keys: string[]) => (item: string) => keys.includes(item);

test("up and down: each ticked column passes the unticked one beside it; gaps close against the edge", () => {
	assert.deepEqual(moveTicked(LIST, ticks("B", "D"), "up"), ["B", "A", "D", "C", "E", "F"]);
	assert.deepEqual(moveTicked(LIST, ticks("A", "D"), "up"), ["A", "B", "D", "C", "E", "F"]); // A is at the top already; D one place
	const twice = moveTicked(moveTicked(LIST, ticks("A", "D"), "up"), ticks("A", "D"), "up");
	assert.deepEqual(twice, ["A", "D", "B", "C", "E", "F"]);
	assert.equal(moveTicked(twice, ticks("A", "D"), "up"), twice); // gathered against the top: nothing moves
	assert.deepEqual(moveTicked(LIST, ticks("B", "D"), "down"), ["A", "C", "B", "E", "D", "F"]);
	assert.deepEqual(moveTicked(LIST, ticks("C", "F"), "down"), ["A", "B", "D", "C", "E", "F"]);
});

test("pressed again and again, the ticked columns gather at the edge in their order", () => {
	let list = LIST;
	for (let press = 0; press < 10; press++) list = moveTicked(list, ticks("F", "C", "E"), "up");
	assert.deepEqual(list, ["C", "E", "F", "A", "B", "D"]);
	for (let press = 0; press < 10; press++) list = moveTicked(list, ticks("C", "A"), "down");
	assert.deepEqual(list, ["E", "F", "B", "D", "C", "A"]);
});

test("to the top, to the bottom and to a place: one block, in its order", () => {
	assert.deepEqual(moveTicked(LIST, ticks("E", "B"), "top"), ["B", "E", "A", "C", "D", "F"]);
	assert.deepEqual(moveTicked(LIST, ticks("E", "B"), "bottom"), ["A", "C", "D", "F", "B", "E"]);
	assert.deepEqual(moveToPlace(LIST, ticks("E", "B"), 2), ["A", "C", "B", "E", "D", "F"]);
	assert.deepEqual(moveToPlace(LIST, ticks("A"), 99), ["B", "C", "D", "E", "F", "A"]);
	assert.deepEqual(moveToPlace(LIST, ticks("F"), -3), ["F", "A", "B", "C", "D", "E"]);
});

test("nothing ticked, or nothing to move: the same list", () => {
	assert.equal(moveTicked(LIST, ticks(), "up"), LIST);
	assert.equal(moveTicked(LIST, ticks("A", "B"), "up"), LIST);
	assert.equal(moveTicked(LIST, ticks("E", "F"), "bottom"), LIST);
	assert.equal(dropAt(LIST, ticks("C"), 2), LIST);
});

test("dropping dragged columns: after the row dragged down onto, before the row dragged up onto", () => {
	assert.deepEqual(dropAt(LIST, ticks("B"), 3), ["A", "C", "D", "B", "E", "F"]);
	assert.deepEqual(dropAt(LIST, ticks("D"), 1), ["A", "D", "B", "C", "E", "F"]);
	assert.deepEqual(dropAt(LIST, ticks("B", "D"), 0), ["B", "D", "A", "C", "E", "F"]);
	assert.deepEqual(dropAt(LIST, ticks("B", "D"), 4), ["A", "C", "E", "B", "D", "F"]);
});

test("a Shift-click range, either way", () => {
	assert.deepEqual(range(LIST, 1, 3), ["B", "C", "D"]);
	assert.deepEqual(range(LIST, 4, 2), ["C", "D", "E"]);
});

test("every move keeps every column once, and the unticked ones in their order (generated lists)", () => {
	let seed = 7;
	const random = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
	for (let round = 0; round < 2000; round++) {
		const list = Array.from({ length: 1 + Math.floor(random() * 90) }, (_, index) => `C${index}`);
		const ticked = new Set(list.filter(() => random() < 0.3));
		const isTicked = (item: string) => ticked.has(item);
		const move = (["up", "down", "top", "bottom"] as const)[Math.floor(random() * 4)];
		for (const next of [moveTicked(list, isTicked, move), moveToPlace(list, isTicked, Math.floor(random() * list.length)), dropAt(list, isTicked, Math.floor(random() * list.length))]) {
			assert.deepEqual([...next].sort(), [...list].sort());
			assert.deepEqual(next.filter((item) => !isTicked(item)), list.filter((item) => !isTicked(item)));
			assert.deepEqual(next.filter(isTicked), list.filter(isTicked));
		}
	}
});

test("Shift-click after a move: the range starts where the last ticked column is now (review finding F13)", () => {
	// Tick D (row 4), move it to the top, then Shift-click C: the range is D (now row 1) to C (now row 4).
	const ticked = ["D"];
	const moved = moveTicked(LIST, (item) => ticked.includes(item), "top");
	assert.deepEqual(moved, ["D", "A", "B", "C", "E", "F"]);
	assert.deepEqual(shiftRange(moved, (item) => item, "D", moved.indexOf("C")), ["D", "A", "B", "C"]);
	// The old place (row 4) would have given C only.
	assert.deepEqual(range(moved, 3, moved.indexOf("C")), ["C"]);
	// No anchor, or one no longer in the list: the clicked row alone.
	assert.deepEqual(shiftRange(moved, (item) => item, null, 2), ["B"]);
	assert.deepEqual(shiftRange(moved, (item) => item, "Gone", 2), ["B"]);
});
