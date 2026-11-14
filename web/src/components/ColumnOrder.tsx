import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowCounterClockwise, ArrowDown, ArrowLineDown, ArrowLineUp, ArrowUp, DotsSixVertical, Eye, EyeSlash } from "@phosphor-icons/react";
import type { ResultColumn } from "../api/platform";
import { dropAt, moveTicked, moveToPlace, shiftRange, type Move } from "../lib/columnMoves";
import { cleanTitle, columnKey, sameOrder, TITLE_LIMIT, titleClashes, titleProblem, usualPlaces } from "../lib/resultColumns";
import { BubbleCheck, Button, Dialog, IconButton } from "../ui";

/** The template's order for this batch (Results: "Use the template's order"; GET /api/runs/template-columns). */
export type TemplateOrder = { template: { id: string; name: string } | null; reason?: string; rows: ResultColumn[]; differs: boolean };

/** CRATOR's columns the team works from (SilverZone, owner 7-12 November 2026): leaving one out is allowed, with a warning. */
const TEAM_COLUMNS: Record<string, string> = {
	error: "The team finds the sheets to fix by this column (Error 1). The result files will not have it.",
	check: "The team finds the handwriting to fix by this column. The result files will not have it.",
	correction: "The team finds the sheets with a corrected printed value by this column. The result files will not have it.",
};

/** A handwriting or boxed-character column left out (review finding F10): Handwriting To Check names only columns in the files. */
const TO_CHECK_LEFT_OUT = "Its unsure values will then not be listed in Handwriting To Check, which names only columns the files have.";

/**
 * The columns of the result files: their order and titles (Results, "Column order"; owner, 1 November 2026). Since
 * 10 November 2026 CRATOR's own columns (File, Error, File Path, ...) move too, every column can be given another
 * title, and the drawer opens the same dialog for the template it edits ("so essentially they will synchronise").
 * Since 14 November 2026 ("tick the required columns and batch move it up and down ... columns can be disabled in the
 * column order"): tick columns and move them together (up, down, to the top or bottom, to a place; Shift-click ticks a
 * range; dragging a ticked column drags them all; Alt+Up/Down), and leave any column out of the result files (its eye
 * button, or Leave out for the ticked ones): CSV, Excel and Access alike; it keeps its place and Results still shows it.
 * On Results, saving rewrites the batch's result files (and, with the box ticked, the template's order for the next
 * batches); in the drawer it changes the template, saved with the template.
 */
export function ColumnOrderDialog({
	open,
	onClose,
	columns,
	templateName,
	saving = false,
	onSave,
	place = "batch",
	loadTemplateOrder,
}: {
	open: boolean;
	onClose: () => void;
	columns: ResultColumn[];
	templateName: string;
	saving?: boolean;
	onSave: (columns: ResultColumn[], template: boolean) => void;
	/** "batch": a batch on the Results screen; "template": the template open in the drawer. */
	place?: "batch" | "template";
	/** Results: the batch's columns as its template arranges them now (offered when they differ). */
	loadTemplateOrder?: () => Promise<TemplateOrder>;
}) {
	const withTitles = (list: ResultColumn[]) => list.map((column) => ({ ...column, title: column.title ?? column.name }));
	const [order, setOrder] = useState<ResultColumn[]>(() => withTitles(columns));
	const [template, setTemplate] = useState(true);
	const [ticked, setTicked] = useState<Set<string>>(() => new Set());
	// The last ticked or unticked row, by key: after a move its place has changed (review finding F13).
	const [anchor, setAnchor] = useState<string | null>(null);
	const [placeText, setPlaceText] = useState("");
	const [said, setSaid] = useState("");
	const [offer, setOffer] = useState<TemplateOrder | null>(null);
	const [offerTaken, setOfferTaken] = useState(false);
	const [dragging, setDragging] = useState<Set<string> | null>(null);
	const [over, setOver] = useState<number | null>(null);
	// A row is dragged by its handle only, so a title can be selected with the mouse.
	const [armed, setArmed] = useState<number | null>(null);
	const shiftClick = useRef(false);
	const listRef = useRef<HTMLOListElement>(null);
	useEffect(() => {
		if (!open) return;
		setOrder(withTitles(columns));
		setTemplate(true);
		setTicked(new Set());
		setAnchor(null);
		setSaid("");
		setOffer(null);
		setOfferTaken(false);
		let cancelled = false;
		if (loadTemplateOrder) {
			loadTemplateOrder()
				.then((answer) => !cancelled && setOffer(answer))
				.catch(() => void 0);
		}
		return () => {
			cancelled = true;
		};
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [open, columns]);

	const isTicked = (column: ResultColumn) => ticked.has(columnKey(column));
	const scrollTo = (keys: Set<string>) =>
		window.requestAnimationFrame(() => {
			const first = [...(listRef.current?.querySelectorAll<HTMLElement>("[data-key]") ?? [])].find((row) => keys.has(row.dataset.key ?? ""));
			first?.scrollIntoView?.({ block: "nearest" });
		});
	/** The ticked columns moved together; ``keys`` when given (Alt+arrows on an unticked row: that row). */
	const moveSet = (move: Move | { place: number }, keys: Set<string> = ticked) => {
		if (!keys.size) return;
		const chosen = (column: ResultColumn) => keys.has(columnKey(column));
		const next = typeof move === "string" ? moveTicked(order, chosen, move) : moveToPlace(order, chosen, move.place);
		if (next === order) return;
		setOrder(next);
		const places = next.flatMap((column, index) => (chosen(column) ? [index + 1] : []));
		const last = places[places.length - 1];
		const where = places.length === 1 ? `row ${places[0]}` : last - places[0] + 1 === places.length ? `rows ${places[0]}–${last}` : `rows ${places.join(", ")}`;
		setSaid(`${places.length === 1 ? "1 column" : `${places.length} columns`} moved to ${where}.`);
		scrollTo(keys);
	};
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
	const setHidden = (keys: Set<string>, hidden: boolean) =>
		setOrder((current) => current.map((column) => (keys.has(columnKey(column)) ? { ...column, hidden: hidden || undefined } : column)));
	const tick = (index: number) => {
		const key = columnKey(order[index]);
		const on = !ticked.has(key);
		const keys = shiftClick.current ? shiftRange(order, columnKey, anchor, index).map(columnKey) : [key];
		setTicked((current) => {
			const next = new Set(current);
			for (const item of keys) {
				if (on) next.add(item);
				else next.delete(item);
			}
			return next;
		});
		setAnchor(key);
		shiftClick.current = false;
	};

	const clashes = useMemo(() => new Set(titleClashes(order)), [order]);
	const problems = order.map((column) => titleProblem(column.title ?? "") ?? (clashes.has((cleanTitle(column.title ?? "") || column.name).toLocaleLowerCase()) ? "Another column has this title." : null));
	const titled = (list: ResultColumn[]) => list.map((column) => `${cleanTitle(column.title ?? "") || column.name}${column.hidden ? "\u0000out" : ""}`).join("\n");
	const changed = !sameOrder(order, columns) || titled(order) !== titled(withTitles(columns));
	const written = order.filter((column) => !column.hidden).length;
	const left = order.length - written;
	const nothingWritten = order.length > 0 && written === 0;
	const blocked = problems.some(Boolean) || nothingWritten;
	const usual = usualPlaces(order);
	const atUsualPlaces = sameOrder(order, usual);
	const renamed = order.some((column) => (cleanTitle(column.title ?? "") || column.name) !== column.name);
	const fixedOut = (key: string) => order.some((column) => column.fixed === key && column.hidden);
	const noSheetColumn = ["file", "path", "folder"].every((key) => !order.some((column) => column.fixed === key) || fixedOut(key));
	const tickedCount = order.filter(isTicked).length;
	const allTicked = order.length > 0 && tickedCount === order.length;
	const tickedOut = order.filter((column) => isTicked(column) && column.hidden).length;
	const placeNumber = Number.parseInt(placeText, 10);
	const placeOk = Number.isFinite(placeNumber) && placeNumber >= 1 && placeNumber <= order.length;

	return (
		<Dialog
			open={open}
			onClose={() => !saving && onClose()}
			title="Column order"
			description={
				place === "template"
					? "The columns of the result files of this template's batches (CSV, Excel, Access), CRATOR's own too. Tick columns to move them together, drag a column by its handle or use its arrows; type to give it another title; the eye leaves a column out of the files. The Layers list follows this order."
					: "The columns of this batch's result files (CSV, Excel, Access), CRATOR's own too. Tick columns to move them together, drag a column by its handle or use its arrows; type to give it another title; the eye leaves a column out of the files."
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
				{offer?.differs && !offerTaken && (
					<div className="column-order-offer row gap-2 wrap" role="note">
						<span className="small">The template “{offer.template?.name ?? templateName}” has another column order now (or other titles, or other columns left out). This batch keeps its own until you save.</span>
						<Button
							size="sm"
							onClick={() => {
								setOrder(withTitles(offer.rows));
								setOfferTaken(true);
								setSaid("The template's order is shown. Save order writes it into this batch's files.");
							}}
							disabled={saving}
						>
							Use the template's order
						</Button>
					</div>
				)}
				<div className="row gap-2 wrap">
					<Button size="sm" variant="ghost" onClick={() => setOrder(usual)} disabled={saving || atUsualPlaces} data-tip="CRATOR's columns to their usual places" data-tip-desc="File first; Error, Status, Review Notes, Folder, File Path and the rest after the template's columns. The template's columns keep this order.">
						Usual places
					</Button>
					<Button size="sm" variant="ghost" icon={<ArrowCounterClockwise size={13} />} onClick={() => setOrder((current) => current.map((column) => ({ ...column, title: column.name })))} disabled={saving || !renamed}>
						Original titles
					</Button>
					<Button size="sm" variant="ghost" icon={<Eye size={13} />} onClick={() => setOrder((current) => current.map((column) => ({ ...column, hidden: undefined })))} disabled={saving || !left}>
						Put all back
					</Button>
				</div>
				<div className="column-order-tools" role="toolbar" aria-label="Ticked columns">
					<BubbleCheck square checked={allTicked} onChange={(on) => setTicked(on ? new Set(order.map(columnKey)) : new Set())} disabled={saving || !order.length} label={tickedCount ? `${tickedCount} ticked` : "Tick all"} />
					<Button size="sm" icon={<ArrowUp size={13} />} onClick={() => moveSet("up")} disabled={saving || !tickedCount} data-tip="Move the ticked columns up one place" data-tip-key="Alt+↑">
						Up
					</Button>
					<Button size="sm" icon={<ArrowDown size={13} />} onClick={() => moveSet("down")} disabled={saving || !tickedCount} data-tip="Move the ticked columns down one place" data-tip-key="Alt+↓">
						Down
					</Button>
					<Button size="sm" icon={<ArrowLineUp size={13} />} onClick={() => moveSet("top")} disabled={saving || !tickedCount}>
						To top
					</Button>
					<Button size="sm" icon={<ArrowLineDown size={13} />} onClick={() => moveSet("bottom")} disabled={saving || !tickedCount}>
						To bottom
					</Button>
					<span className="column-order-place row gap-1">
						<label className="xsmall muted" htmlFor="column-order-place">
							To row
						</label>
						<input
							id="column-order-place"
							className="input sm"
							type="number"
							min={1}
							max={order.length}
							value={placeText}
							onChange={(event) => setPlaceText(event.target.value)}
							onKeyDown={(event) => {
								if (event.key === "Enter" && placeOk && tickedCount) moveSet({ place: placeNumber - 1 });
							}}
							disabled={saving || !tickedCount}
							aria-label="Row to move the ticked columns to"
						/>
						<Button size="sm" onClick={() => moveSet({ place: placeNumber - 1 })} disabled={saving || !tickedCount || !placeOk}>
							Move
						</Button>
					</span>
					<Button size="sm" icon={<EyeSlash size={13} />} onClick={() => setHidden(ticked, true)} disabled={saving || !tickedCount || tickedOut === tickedCount}>
						Leave out
					</Button>
					<Button size="sm" icon={<Eye size={13} />} onClick={() => setHidden(ticked, false)} disabled={saving || !tickedOut}>
						Put back
					</Button>
				</div>
				<ol className="column-order" ref={listRef} aria-label="Result columns, in order">
					{order.map((column, index) => {
						const key = columnKey(column);
						const title = column.title ?? column.name;
						const isRenamed = (cleanTitle(title) || column.name) !== column.name;
						const team = column.hidden ? (column.fixed ? TEAM_COLUMNS[column.fixed] : column.toCheck ? TO_CHECK_LEFT_OUT : undefined) : undefined;
						const note = problems[index] ?? [column.fixed ? "added by CRATOR" : "", isRenamed ? `was ${column.name}` : "", column.hidden ? "left out of the result files" : ""].filter(Boolean).join(" · ");
						return (
							<li
								key={key}
								data-key={key}
								className={`column-order-item ${column.fixed ? "own" : ""} ${column.hidden ? "left-out" : ""} ${ticked.has(key) ? "ticked" : ""} ${dragging?.has(key) ? "dragging" : ""} ${over === index && dragging !== null && !dragging.has(key) ? (order.findIndex((item) => dragging.has(columnKey(item))) < index ? "drop-after" : "drop-before") : ""}`}
								draggable={!saving && armed === index}
								onKeyDown={(event) => {
									if (!event.altKey || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
									event.preventDefault();
									moveSet(event.key === "ArrowUp" ? "up" : "down", ticked.size ? ticked : new Set([key]));
								}}
								onDragStart={(event) => {
									setDragging(ticked.has(key) ? new Set(ticked) : new Set([key]));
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
									if (dragging !== null) {
										const moving = dragging;
										setOrder((current) => dropAt(current, (item) => moving.has(columnKey(item)), index));
									}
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
								<input
									type="checkbox"
									className="column-order-tick"
									checked={ticked.has(key)}
									onClick={(event) => {
										shiftClick.current = event.shiftKey;
									}}
									onChange={() => tick(index)}
									disabled={saving}
									aria-label={`Tick ${column.name}`}
								/>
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
									{note && <span className={`column-order-note xsmall ${problems[index] ? "text-danger" : "muted"}`}>{note}</span>}
									{team && <span className="column-order-note xsmall text-warning">{team}</span>}
								</span>
								<IconButton
									size="sm"
									label={column.hidden ? `Put ${column.name} back in the result files` : `Leave ${column.name} out of the result files`}
									aria-pressed={Boolean(column.hidden)}
									className={column.hidden ? "column-order-eye out" : "column-order-eye"}
									onClick={() => setHidden(new Set([key]), !column.hidden)}
									disabled={saving}
								>
									{column.hidden ? <EyeSlash size={13} /> : <Eye size={13} />}
								</IconButton>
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
				<p className="xsmall muted column-order-count" aria-live="polite">
					{left ? `${written} of ${order.length} columns in the result files; ${left} left out.` : `All ${order.length} columns in the result files.`} {said}
				</p>
				{nothingWritten && <p className="small text-danger">Keep at least one column in the result files.</p>}
				{!nothingWritten && noSheetColumn && <p className="small text-warning">File, File Path and Folder are all left out: no column in the files says which scan a row comes from.</p>}
				{place === "batch" && (
					<BubbleCheck square checked={template} onChange={setTemplate} disabled={saving} label={`Also save this order, these titles and the columns left out in the template “${templateName}” (Edit template, its exported file and the next batches; its Layers follow)`} />
				)}
				<p className="xsmall muted">
					A new title changes only the header of the result files, and a column left out is left out of the files only: inside CRATOR (Results, the review, corrections, AI) the column is still there under its own name.
					{place === "batch" ? " Without the box ticked, only this batch's files change." : " Saved with the template: click Save in the drawer."}
				</p>
			</div>
		</Dialog>
	);
}
