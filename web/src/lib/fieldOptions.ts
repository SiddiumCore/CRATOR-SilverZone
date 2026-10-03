import type { Overlay } from "../api/platform";

/** The answer options of a bubble column (A/B/C/D …), or null for free-text columns. */
export type ColumnOptions = { values: string[]; multi: boolean };

/** Options of one output column, from the run's overlay (joined grids such as IDs are free text). */
export function columnOptions(overlay: Overlay, column: string): ColumnOptions | null {
	for (const field of overlay.fields) {
		if (field.joined) continue;
		const item = field.items.find((entry) => entry.column === column);
		if (item) return { values: item.bubbles.map((bubble) => bubble.value), multi: field.multi };
	}
	return null;
}

/** Upper-case and check a typed answer against a question's options; null when invalid. */
export function normalizeOptionInput(raw: string, options: string[]): string | null {
	const text = raw.replace(/[\s,+]/g, "");
	if (!text) return "";
	const byUpper = new Map(options.map((option) => [option.toUpperCase(), option]));
	const sorted = [...byUpper.keys()].sort((a, b) => b.length - a.length);
	const picked = new Set<string>();
	let rest = text.toUpperCase();
	while (rest) {
		const hit = sorted.find((option) => rest.startsWith(option));
		if (!hit) return null;
		picked.add(byUpper.get(hit)!);
		rest = rest.slice(hit.length);
	}
	return options.filter((option) => picked.has(option)).join("");
}

/**
 * A joined column whose bubbles are all capital letters (paper type "BB", a name
 * grid): typed text is stored in capitals, as the sheet would read it.
 */
export function lettersOnly(overlay: Overlay, column: string): boolean {
	for (const field of overlay.fields) {
		if (!field.joined || field.column !== column) continue;
		return field.items.length > 0 && field.items.every((item) => item.bubbles.length > 0 && item.bubbles.every((bubble) => /^[A-Z]$/.test(bubble.value)));
	}
	return false;
}

/**
 * The value a typed entry is saved as: options are normalised, free text is
 * trimmed (and upper-cased for letter-only joined columns). `null` means the
 * entry is not valid for this column.
 */
export function normalizeEntry(raw: string, options: ColumnOptions | null, upper = false): string | null {
	if (options) return normalizeOptionInput(raw, options.values);
	const text = raw.trim();
	return upper ? text.toUpperCase() : text;
}

/** What a column accepts, for validation messages and help text. */
export function optionHint(options: ColumnOptions): string {
	return `Use ${options.values.join(", ")}${options.multi ? " (one or more)" : ""}, or leave it blank.`;
}

/** Toggle one option on a bubble column (multi: add or remove; single: pick, or clear the only mark). */
export function toggleOption(option: string, options: ColumnOptions, chosen: Set<string>): string {
	if (options.multi) {
		const set = new Set(chosen);
		if (set.has(option)) set.delete(option);
		else set.add(option);
		return options.values.filter((item) => set.has(item)).join("");
	}
	// On a double-marked question, clicking one marked option keeps just that
	// option; clicking the only marked option clears it.
	return chosen.has(option) && chosen.size === 1 ? "" : option;
}
