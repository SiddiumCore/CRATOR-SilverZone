import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowCounterClockwise, ArrowDown, ArrowUp, DotsSixVertical } from "@phosphor-icons/react";
import type { ResultColumn } from "../api/platform";
import { cleanTitle, columnKey, sameOrder, TITLE_LIMIT, titleClashes, titleProblem, usualPlaces } from "../lib/resultColumns";
import { BubbleCheck, Button, Dialog, IconButton } from "../ui";

/**
 * The columns of the result files: their order and titles (Results, "Column order"; owner, 1 November 2026). Since
 * 10 November 2026 CRATOR's own columns (File, Error, File Path, ...) move too, every column can be given another
 * title, and the drawer opens the same dialog for the template it edits ("so essentially they will synchronise").
 * Drag a column by its handle or use its arrows; type a title. On Results, saving rewrites the batch's result files
 * (and, with the box ticked, the template's order for the next batches); in the drawer it changes the template,
 * saved with the template.
 */
export function ColumnOrderDialog({
	open,
	onClose,
	columns,
	templateName,
	saving = false,
	onSave,
	place = "batch",
}: {
	open: boolean;
	onClose: () => void;
	columns: ResultColumn[];
	templateName: string;
	saving?: boolean;
	onSave: (columns: ResultColumn[], template: boolean) => void;
	/** "batch": a batch on the Results screen; "template": the template open in the drawer. */
	place?: "batch" | "template";
}) {
	const withTitles = (list: ResultColumn[]) => list.map((column) => ({ ...column, title: column.title ?? column.name }));
	const [order, setOrder] = useState<ResultColumn[]>(() => withTitles(columns));
	const [template, setTemplate] = useState(true);
	const [dragging, setDragging] = useState<number | null>(null);
	const [over, setOver] = useState<number | null>(null);
	// A row is dragged by its handle only, so a title can be selected with the mouse.
	const [armed, setArmed] = useState<number | null>(null);
	const listRef = useRef<HTMLOListElement>(null);
	useEffect(() => {
		if (open) {
			setOrder(withTitles(columns));
			setTemplate(true);
		}
	}, [open, columns]);

	const move = (from: number, to: number) => {
		if (from === to || to < 0 || to >= order.length) return;
		setOrder((current) => {
			const next = [...current];
			const [item] = next.splice(from, 1);
			next.splice(to, 0, item);
			return next;
		});
	};
	const moveAndFocus = (from: number, to: number, which: "up" | "down") => {
		move(from, to);
		// Keep the keyboard on the column that moved.
		window.requestAnimationFrame(() => listRef.current?.querySelectorAll<HTMLButtonElement>(`[data-move="${which}"]`)[Math.max(0, Math.min(order.length - 1, to))]?.focus());
	};
	const rename = (index: number, title: string) => setOrder((current) => current.map((column, at) => (at === index ? { ...column, title } : column)));

	const clashes = useMemo(() => new Set(titleClashes(order)), [order]);
	const problems = order.map((column) => titleProblem(column.title ?? "") ?? (clashes.has((cleanTitle(column.title ?? "") || column.name).toLocaleLowerCase()) ? "Another column has this title." : null));
	const titled = (list: ResultColumn[]) => list.map((column) => cleanTitle(column.title ?? "") || column.name).join("\n");
	const changed = !sameOrder(order, columns) || titled(order) !== titled(withTitles(columns));
	const blocked = problems.some(Boolean);
	const usual = usualPlaces(order);
	const atUsualPlaces = sameOrder(order, usual);
	const renamed = order.some((column) => (cleanTitle(column.title ?? "") || column.name) !== column.name);

	return (
		<Dialog
			open={open}
			onClose={() => !saving && onClose()}
			title="Column order"
			description={
				place === "template"
					? "The columns of the result files of this template's batches (CSV, Excel, Access), CRATOR's own too. Drag a column by its handle or use its arrows; type to give it another title. The Layers list follows this order."
					: "The columns of this batch's result files (CSV, Excel, Access), CRATOR's own too. Drag a column by its handle or use its arrows; type to give it another title."
			}
			dismissable={!saving}
			size="wide"
			footer={
				<>
					<Button onClick={onClose} disabled={saving}>
						Cancel
					</Button>
					<Button
						variant="primary"
						onClick={() => onSave(order.map((column) => ({ ...column, title: cleanTitle(column.title ?? "") || column.name })), place === "batch" && template)}
						disabled={blocked || (!changed && !(place === "batch" && template))}
						loading={saving}
					>
						{place === "template" ? "Apply" : "Save order"}
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<div className="row gap-2 wrap">
					<Button size="sm" variant="ghost" onClick={() => setOrder(usual)} disabled={saving || atUsualPlaces} data-tip="CRATOR's columns to their usual places" data-tip-desc="File first; Error, Status, Review Notes, Folder, File Path and the rest after the template's columns. The template's columns keep this order.">
						Usual places
					</Button>
					<Button size="sm" variant="ghost" icon={<ArrowCounterClockwise size={13} />} onClick={() => setOrder((current) => current.map((column) => ({ ...column, title: column.name })))} disabled={saving || !renamed}>
						Original titles
					</Button>
				</div>
				<ol className="column-order" ref={listRef} aria-label="Result columns, in order">
					{order.map((column, index) => {
						const title = column.title ?? column.name;
						const isRenamed = (cleanTitle(title) || column.name) !== column.name;
						return (
							<li
								key={columnKey(column)}
								className={`column-order-item ${column.fixed ? "own" : ""} ${dragging === index ? "dragging" : ""} ${over === index && dragging !== null && dragging !== index ? (dragging < index ? "drop-after" : "drop-before") : ""}`}
								draggable={!saving && armed === index}
								onDragStart={(event) => {
									setDragging(index);
									event.dataTransfer.effectAllowed = "move";
									event.dataTransfer.setData("text/plain", column.name);
								}}
								onDragOver={(event) => {
									if (dragging === null) return;
									event.preventDefault();
									if (over !== index) setOver(index);
								}}
								onDrop={(event) => {
									event.preventDefault();
									if (dragging !== null) move(dragging, index);
									setDragging(null);
									setOver(null);
									setArmed(null);
								}}
								onDragEnd={() => {
									setDragging(null);
									setOver(null);
									setArmed(null);
								}}
							>
								<span className="column-order-grip" onPointerDown={() => setArmed(index)} onPointerUp={() => setArmed(null)} aria-hidden>
									<DotsSixVertical size={16} />
								</span>
								<span className="column-order-number">{index + 1}</span>
								<span className="column-order-name">
									<input
										className="input sm mono column-order-title"
										value={title}
										onChange={(event) => rename(index, event.target.value)}
										placeholder={column.name}
										maxLength={TITLE_LIMIT + 8}
										disabled={saving}
										spellCheck={false}
										aria-label={`Title of ${column.name} in the result files`}
										aria-invalid={Boolean(problems[index])}
									/>
									{(problems[index] || column.fixed || isRenamed) && (
										<span className={`column-order-note xsmall ${problems[index] ? "text-danger" : "muted"}`}>
											{problems[index] ?? [column.fixed ? "added by CRATOR" : "", isRenamed ? `was ${column.name}` : ""].filter(Boolean).join(" · ")}
										</span>
									)}
								</span>
								<IconButton size="sm" label={`Move ${column.name} up`} data-move="up" onClick={() => moveAndFocus(index, index - 1, "up")} disabled={saving || index === 0}>
									<ArrowUp size={13} />
								</IconButton>
								<IconButton size="sm" label={`Move ${column.name} down`} data-move="down" onClick={() => moveAndFocus(index, index + 1, "down")} disabled={saving || index === order.length - 1}>
									<ArrowDown size={13} />
								</IconButton>
							</li>
						);
					})}
				</ol>
				{place === "batch" && (
					<BubbleCheck square checked={template} onChange={setTemplate} disabled={saving} label={`Also use this order and these titles for the template “${templateName}” (the next batches; its Layers follow)`} />
				)}
				<p className="xsmall muted">
					A new title changes only the header of the result files: inside CRATOR (the review, corrections, AI) the column keeps its own name.
					{place === "batch" ? " Without the box ticked, only this batch's files change." : " Saved with the template: click Save in the drawer."}
				</p>
			</div>
		</Dialog>
	);
}
