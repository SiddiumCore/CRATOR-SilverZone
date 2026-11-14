/**
 * Moving several result columns at once in Column order (owner, 14 November 2026: "user can tick the required columns
 * and batch move it up and down for convenience"). Pure functions over a list of keys: the ticked keys move, the others
 * keep their order, and the ticked ones keep their order among themselves.
 */

export type Move = "up" | "down" | "top" | "bottom";

/**
 * One step up (or down) for every ticked item: each swaps with the unticked item just above (below) it. A ticked item
 * already against the edge, or against a ticked item that cannot move, stays; pressed again, the ticked items gather
 * against the edge in their order.
 */
function step<T>(items: T[], ticked: (item: T) => boolean, direction: "up" | "down"): T[] {
	const next = [...items];
	if (direction === "up") {
		for (let index = 1; index < next.length; index++) {
			if (ticked(next[index]) && !ticked(next[index - 1])) [next[index - 1], next[index]] = [next[index], next[index - 1]];
		}
	} else {
		for (let index = next.length - 2; index >= 0; index--) {
			if (ticked(next[index]) && !ticked(next[index + 1])) [next[index], next[index + 1]] = [next[index + 1], next[index]];
		}
	}
	return next;
}

/** The ticked items as one block starting at ``place`` (0-based, among the list without them; clamped). */
export function moveToPlace<T>(items: T[], ticked: (item: T) => boolean, place: number): T[] {
	const moving = items.filter(ticked);
	if (!moving.length) return items;
	const rest = items.filter((item) => !ticked(item));
	const at = Math.max(0, Math.min(rest.length, Math.floor(place)));
	return [...rest.slice(0, at), ...moving, ...rest.slice(at)];
}

/** The list after ``move`` of the ticked items (the same array when nothing changes). */
export function moveTicked<T>(items: T[], ticked: (item: T) => boolean, move: Move): T[] {
	if (!items.some(ticked)) return items;
	let next: T[];
	if (move === "top") next = moveToPlace(items, ticked, 0);
	else if (move === "bottom") next = moveToPlace(items, ticked, items.length);
	else next = step(items, ticked, move);
	return next.every((item, index) => item === items[index]) ? items : next;
}

/**
 * Drop dragged items at ``target`` (an index of the list as it is, before the drop): they land where that row is,
 * before it when dragged upwards and after it when dragged downwards, as one block in their order.
 */
export function dropAt<T>(items: T[], ticked: (item: T) => boolean, target: number): T[] {
	const first = items.findIndex(ticked);
	if (first < 0 || target < 0 || target >= items.length) return items;
	const before = items.slice(0, target + 1).filter((item) => !ticked(item)).length;
	// Dragged down: after the target row; dragged up (or onto itself): before it.
	const place = target > first ? before : before - (ticked(items[target]) ? 0 : 1);
	const next = moveToPlace(items, ticked, place);
	return next.every((item, index) => item === items[index]) ? items : next;
}

/** The keys from ``a`` to ``b`` (inclusive, either order): a Shift-click range. */
export function range<T>(items: T[], a: number, b: number): T[] {
	const [from, to] = a <= b ? [a, b] : [b, a];
	return items.slice(Math.max(0, from), Math.min(items.length, to + 1));
}

/**
 * A Shift-click range from the last ticked or unticked row, found by its key where it is now (it may have moved since:
 * review finding F13), to the row clicked (``index``). No anchor, or one no longer in the list: the clicked row alone.
 */
export function shiftRange<T>(items: T[], keyOf: (item: T) => string, anchorKey: string | null, index: number): T[] {
	const at = anchorKey === null ? -1 : items.findIndex((item) => keyOf(item) === anchorKey);
	return at < 0 ? items.slice(index, index + 1) : range(items, at, index);
}
