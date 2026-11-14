import type { ResultColumn, SheetRow } from "../api/platform";
import { INFORMATION } from "./saveQueue";

/** CRATOR's own result columns that change from sheet to sheet, by key (src/generic/result_layout.py). */
export type FileColumnKey = "error" | "correction" | "check" | "notes";
/** One of them for one sheet, as the result files write it: ``title`` the files' title (renamed ones too); ``hidden``:
 * left out of the files (Column order, owner 14 November 2026), still shown here, marked. */
export type FileColumn = { key: FileColumnKey; title: string; value: string; hidden?: boolean };

const SHOWN: ReadonlySet<string> = new Set<FileColumnKey>(["error", "correction", "check", "notes"]);

/**
 * What the result files write for one sheet in CRATOR's own columns Error, Correction, Handwriting To Check and
 * Review Notes, in the files' order and under their titles (``resultColumns``; a batch without handwriting has no
 * Handwriting To Check, one without printed details no Correction). The same rules as src/generic/export.py
 * (``table_rows``, ``correction``, ``to_check``, ``notes_for``), so the Results screen shows the files' cells as they
 * will be, also right after a value is typed or the sheet verified (owner, 12 November 2026).
 */
export function fileColumns(
	run: { columns: string[]; handwritingColumns?: string[] },
	resultColumns: ResultColumn[] | undefined,
	sheet: SheetRow,
): FileColumn[] {
	if (!resultColumns) return [];
	// Template columns left out of the files: Handwriting To Check does not name them (export.table_rows, F10).
	const leftOut = new Set(resultColumns.filter((column) => !column.fixed && column.hidden).map((column) => column.name));
	return resultColumns
		.filter((column) => column.fixed !== null && SHOWN.has(column.fixed))
		.map((column) => {
			const key = column.fixed as FileColumnKey;
			return { key, title: column.title || column.name, value: fileValue(key, run, sheet, leftOut), ...(column.hidden ? { hidden: true } : {}) };
		});
}

/** Whether a template column is left out of the result files (Column order; Results still shows it, marked). */
export function leftOutOfFiles(resultColumns: ResultColumn[] | undefined, column: string): boolean {
	return Boolean(resultColumns?.some((item) => !item.fixed && item.hidden && item.name === column));
}

function fileValue(key: FileColumnKey, run: { columns: string[]; handwritingColumns?: string[] }, sheet: SheetRow, leftOut: ReadonlySet<string>): string {
	switch (key) {
		case "error":
			return sheet.status === "error" ? "1" : "0";
		case "correction":
			// Blank for a sheet the printed-details check did not look at (Handwriting Off, not aligned).
			if (sheet.printedUnchecked) return "";
			return sheet.issues.some((item) => item.code === "pr_marked") ? "1" : "0";
		case "check": {
			const zones = new Set(run.handwritingColumns ?? []);
			const flagged = new Set(sheet.issues.map((item) => item.col));
			return run.columns.filter((column) => zones.has(column) && flagged.has(column) && !leftOut.has(column)).join(", ");
		}
		case "notes": {
			const notes = sheet.issues
				.filter((item) => !INFORMATION.has(item.code))
				.map((item) => (item.col ? `${item.col}: ${item.msg}` : String(item.msg)));
			if (sheet.edited.length) notes.push(`Edited: ${sheet.edited.join(", ")}`);
			if (sheet.verified) notes.push("Verified by reviewer");
			return notes.join("; ");
		}
	}
}
