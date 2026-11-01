import { Fragment } from "react";
import type { BubbleField, TemplateDocument, Zone } from "../api/platform";
import { Button, Dialog } from "../ui";
import { resultColumns } from "./model";

/** Columns CRATOR adds around the template's own (src/generic/export.py LEAD_COLUMNS, ERROR_COLUMN, TRAIL_COLUMNS): File first, these after. */
const ADDED_AFTER = ["Error", "Status", "Review Notes", "Folder", "File Path"];

type Layer = { name: string } & ({ field: BubbleField } | { zone: Zone });

/** "Q1, Q2" or "Q1 … Q50 (50)": a layer's columns in one line. */
function columnRun(columns: string[]): string {
	return columns.length > 3 ? `${columns[0]} … ${columns[columns.length - 1]} (${columns.length})` : columns.join(", ");
}

/**
 * How the result columns are arranged (drawer, Layers panel; owner, 1 November 2026): this template's
 * columns as the result files will list them, and how to change their order.
 */
export function LayerColumnsDialog({ open, onClose, meta, layers, manual }: { open: boolean; onClose: () => void; meta: TemplateDocument["crator"]; layers: Layer[]; manual: boolean }) {
	const columns = resultColumns(meta, layers);
	const saved = Boolean(meta.columns?.length);
	// Runs of columns from one layer, in output order: one row each.
	const runs: Array<{ item: number; columns: string[] }> = [];
	for (const entry of columns) {
		const last = runs[runs.length - 1];
		if (last && last.item === entry.item) last.columns.push(entry.column);
		else runs.push({ item: entry.item, columns: [entry.column] });
	}
	let position = 1;
	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="How the result columns are arranged"
			description="The result files (CSV, Excel and Access) list this template's columns in the order of the Layers list, top to bottom."
			footer={
				<Button variant="primary" onClick={onClose}>
					Close
				</Button>
			}
		>
			<div className="col gap-3">
				<div>
					<p className="small strong">{saved ? "This template's result columns (in the order saved on the Results screen)" : "This template's result columns"}</p>
					<ol className="layer-columns" aria-label="Result columns, in order">
						<li className="added">
							<span className="layer-columns-at">{position++}</span>
							<span className="mono">File</span>
							<span className="layer-columns-from">added by CRATOR</span>
						</li>
						{runs.map((run, index) => {
							const at = position;
							position += run.columns.length;
							return (
								<li key={index}>
									<span className="layer-columns-at">{run.columns.length > 1 ? `${at}–${at + run.columns.length - 1}` : at}</span>
									<span className="mono">{columnRun(run.columns)}</span>
									{/* The layer's name, unless it is the column's own name. */}
									<span className="layer-columns-from">{run.item < 0 ? "combined column" : run.columns.length === 1 && run.columns[0] === layers[run.item]?.name ? "" : layers[run.item]?.name}</span>
								</li>
							);
						})}
						<li className="added">
							<span className="layer-columns-at">{position}+</span>
							<span className="mono">{ADDED_AFTER.join(", ")}</span>
							<span className="layer-columns-from">added by CRATOR</span>
						</li>
					</ol>
				</div>
				<div className="col gap-1">
					<p className="small strong">Changing the order</p>
					<ul className="layer-columns-rules small">
						<li>
							Drag a layer by its handle <span aria-hidden>⠿</span> (it shows when you point at the row), or select it and press <kbd>Alt</kbd>+<kbd>↑</kbd> or <kbd>Alt</kbd>+<kbd>↓</kbd>. Its columns move with it; a block of questions keeps its questions in order.
						</li>
						<li>
							{manual ? (
								<Fragment>This list is in the order you set: new items join the bottom. <strong>Sort top to bottom</strong> puts it back in the order of the page.</Fragment>
							) : (
								<Fragment>Until you move a layer, the list follows the page: top to bottom, then left to right. Moving an item on the sheet moves its columns too.</Fragment>
							)}
						</li>
						<li>
							On the Results screen, <strong>Column order</strong> can also place single columns. Saved for the template, that order is used instead of this list, and the Layers panel says so (<strong>Follow this list</strong> goes back to it). Moving a layer here does the same.
						</li>
					</ul>
				</div>
			</div>
		</Dialog>
	);
}
