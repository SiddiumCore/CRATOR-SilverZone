import { Fragment } from "react";
import { Columns } from "@phosphor-icons/react";
import type { BubbleField, ResultColumn, TemplateDocument, Zone } from "../api/platform";
import { Button, Dialog } from "../ui";
import { resultColumns } from "./model";

type Layer = { name: string } & ({ field: BubbleField } | { zone: Zone });

/** "Q1, Q2" or "Q1 … Q50 (50)": a layer's columns in one line. */
function columnRun(columns: string[]): string {
	return columns.length > 3 ? `${columns[0]} … ${columns[columns.length - 1]} (${columns.length})` : columns.join(", ");
}

/**
 * How the result columns are arranged (drawer, Layers panel; owner, 1 November 2026): this template's columns as
 * the result files will list them, CRATOR's own (File, Error, File Path, ...) where Column order put them and every
 * column under its title (10 November 2026), and how to change them.
 */
export function LayerColumnsDialog({
	open,
	onClose,
	meta,
	layers,
	manual,
	rows,
	onOrder,
}: {
	open: boolean;
	onClose: () => void;
	meta: TemplateDocument["crator"];
	layers: Layer[];
	manual: boolean;
	/** Every column of the result files in order (lib/resultColumns.ts layoutRows). */
	rows: ResultColumn[];
	/** Opens Column order (absent for a built-in template). */
	onOrder?: () => void;
}) {
	const itemOf = new Map(resultColumns(meta, layers).map((entry) => [entry.column, entry.item]));
	const saved = Boolean(meta.columns?.length);
	// Runs of columns from one layer, in output order: one row each; each of CRATOR's columns a row of its own.
	const runs: Array<{ item: number | "own"; rows: ResultColumn[] }> = [];
	for (const row of rows) {
		const item = row.fixed ? "own" : (itemOf.get(row.name) ?? -1);
		const last = runs[runs.length - 1];
		if (last && item !== "own" && last.item === item) last.rows.push(row);
		else runs.push({ item, rows: [row] });
	}
	const titleOf = (row: ResultColumn) => row.title || row.name;
	let position = 1;
	return (
		<Dialog
			open={open}
			onClose={onClose}
			title="How the result columns are arranged"
			description="The result files (CSV, Excel and Access) list this template's columns in the order of the Layers list, top to bottom, with CRATOR's own columns where Column order puts them."
			footer={
				<>
					{onOrder && (
						<Button icon={<Columns size={14} />} onClick={onOrder}>
							Column order…
						</Button>
					)}
					<Button variant="primary" onClick={onClose}>
						Close
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<div>
					<p className="small strong">{saved ? "This template's result columns (in the order saved for it)" : "This template's result columns"}</p>
					<ol className="layer-columns" aria-label="Result columns, in order">
						{runs.map((run, index) => {
							const at = position;
							position += run.rows.length;
							const names = run.rows.map(titleOf);
							const renamed = run.rows.filter((row) => titleOf(row) !== row.name);
							const out = run.rows.filter((row) => row.hidden).length;
							const leftOut = out ? (run.rows.length === 1 ? "left out of the files" : `${out} left out of the files`) : "";
							const from =
								run.item === "own"
									? "added by CRATOR"
									: run.item < 0
										? "combined column"
										: run.rows.length === 1 && run.rows[0].name === layers[run.item]?.name
											? ""
											: layers[run.item]?.name;
							return (
								<li key={index} className={run.item === "own" ? "added" : undefined}>
									<span className="layer-columns-at">{run.rows.length > 1 ? `${at}–${at + run.rows.length - 1}` : at}</span>
									<span className="mono">{columnRun(names)}</span>
									<span className="layer-columns-from">{[from, renamed.length === 1 && run.rows.length === 1 ? `was ${renamed[0].name}` : renamed.length ? `${renamed.length} renamed` : "", leftOut].filter(Boolean).join(" · ")}</span>
								</li>
							);
						})}
					</ol>
				</div>
				<div className="col gap-1">
					<p className="small strong">Changing the order</p>
					<ul className="layer-columns-rules small">
						<li>
							Drag a layer by its handle <span aria-hidden>⠿</span> (it shows when you point at the row), or select it and press <kbd>Alt</kbd>+<kbd>↑</kbd> or <kbd>Alt</kbd>+<kbd>↓</kbd>. Its columns move with it; a block of questions keeps its questions in order. CRATOR's own columns stay after the column they follow.
						</li>
						<li>
							{manual ? (
								<Fragment>This list is in the order you set: new items join the bottom. <strong>Sort top to bottom</strong> puts it back in the order of the page.</Fragment>
							) : (
								<Fragment>Until you move a layer, the list follows the page: top to bottom, then left to right. Moving an item on the sheet moves its columns too.</Fragment>
							)}
						</li>
						<li>
							<strong>Columns</strong> at the top of the Layers panel (or <strong>Column order</strong> on the Results screen, saved for the template) places single columns, CRATOR's own too, and gives any column another title in the files. The Layers list follows that order; <strong>Follow this list</strong> goes back to the list's own order.
						</li>
					</ul>
				</div>
			</div>
		</Dialog>
	);
}
