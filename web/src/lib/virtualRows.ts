/**
 * A long list that draws only the rows on screen (owner, 8 November 2026: "how does Windows do it
 * without hanging?"). As Explorer's details view does, the list knows every row, so the scroll bar
 * is the right size, but only the rows in view (and a few either side) are built; spacers above and
 * below stand in for the others. Rows have one height (single-line cells), measured from the rows drawn.
 *
 * Coordinates are the scrolling box's content: a sticky header of `head` px, then row k at
 * `head + k * height`. The header covers the top `head` px of the view.
 */

/** Lists up to this long are drawn whole, as before. */
export const VIRTUAL_FROM = 300;
/** The height of every row of a long list (styles: .grid-table.virtual), taller than any row's content. */
export const ROW_HEIGHT = 36;
/** Rows drawn beyond each edge of the view, so a quick scroll or J/K never shows a gap. */
export const OVERSCAN = 15;

export type RowWindow = {
	/** First row drawn. */
	first: number;
	/** One past the last row drawn. */
	last: number;
	/** Height of the spacer above the drawn rows. */
	before: number;
	/** Height of the spacer below them. */
	after: number;
};

/** The rows to draw for a list of `count` rows scrolled to `scrollTop` in a view `view` px high. */
export function rowWindow(count: number, scrollTop: number, view: number, height: number, overscan = OVERSCAN): RowWindow {
	if (count <= 0) return { first: 0, last: 0, before: 0, after: 0 };
	const size = Math.max(1, height);
	const top = Math.max(0, scrollTop);
	const first = Math.min(count - 1, Math.max(0, Math.floor(top / size) - overscan));
	const last = Math.max(first + 1, Math.min(count, Math.ceil((top + Math.max(0, view)) / size) + overscan));
	return { first, last, before: first * size, after: (count - last) * size };
}

/**
 * The scroll position that shows row `index` whole below the sticky header, moving as little as
 * possible ("nearest"), or null when it is already in view.
 */
export function revealTop(index: number, scrollTop: number, view: number, head: number, height: number): number | null {
	const top = head + index * height;
	const bottom = top + height;
	if (top < scrollTop + head) return Math.max(0, top - head);
	if (bottom > scrollTop + view) return Math.max(0, bottom - view);
	return null;
}

/** The longest value of each column over all rows: drawn in an invisible row, it keeps column widths steady while only some rows are drawn. */
export function longestValues(rows: Array<{ values: Record<string, string> }>, columns: string[]): Record<string, string> {
	const longest: Record<string, string> = {};
	for (const column of columns) longest[column] = "";
	for (const row of rows) {
		for (const column of columns) {
			const value = row.values[column] ?? "";
			if (value.length > longest[column].length) longest[column] = value;
		}
	}
	return longest;
}
