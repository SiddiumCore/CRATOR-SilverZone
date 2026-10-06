import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { ArrowDown, ArrowUp, DotsSixVertical, Plus, X } from "@phosphor-icons/react";
import { fetchCheckedHeaderPreview, type EvalConfig } from "../api/evaluate";
import { errorMessage } from "../api/http";
import { IconButton, Spinner } from "../ui";

type Update = (fn: (config: EvalConfig) => EvalConfig) => void;
type Control = "grip" | "up" | "down";
type Drag = { column: string; order: string[]; pointer: number };

/**
 * Grades & ranking > Student details: the columns that name each student, in order.
 * The first is the title of each checked sheet and report card, the next two are
 * shown under it; the Excel file and the results table show every one. Rows are
 * dragged by their grip, moved with the arrow buttons, or with Alt+Up / Alt+Down
 * (plain Up / Down on the grip); the template's other columns are added with a
 * click. Under the list, the real header strip of a checked sheet (drawn by the
 * agent's painter) follows the order as it changes.
 */
export function StudentDetails({ dir, columns, available, update }: { dir: string; columns: string[]; available: string[]; update: Update }) {
	const setColumns = (next: string[]) => update((current) => ({ ...current, studentColumns: next }));
	const unused = available.filter((column) => !columns.includes(column));
	const [drag, setDragState] = useState<Drag | null>(null);
	// The drag as the window's pointer listeners see it (they outlive a render).
	const dragRef = useRef<Drag | null>(null);
	const setDrag = (next: Drag | null) => {
		dragRef.current = next;
		setDragState(next);
	};
	const [announcement, setAnnouncement] = useState("");
	const listRef = useRef<HTMLOListElement>(null);
	// The control to focus again after a move (moving a row re-inserts it in the page).
	const refocus = useRef<{ column: string; control: Control } | null>(null);
	const order = drag ? drag.order : columns;
	const latest = useRef({ columns, setColumns });
	latest.current = { columns, setColumns };

	const spoken = useRef(false);
	const announce = (column: string, next: string[]) => {
		const position = next.indexOf(column);
		// A trailing zero-width space alternates, so the same words are spoken again (back and forth moves).
		spoken.current = !spoken.current;
		setAnnouncement(`${column} moved to position ${position + 1} of ${next.length}${position === 0 ? ": it is now the title" : ""}.${spoken.current ? "​" : ""}`);
	};
	const moveBy = (column: string, delta: number, control: Control) => {
		const from = columns.indexOf(column);
		const to = from + delta;
		if (from < 0 || to < 0 || to >= columns.length) return;
		const next = [...columns];
		[next[from], next[to]] = [next[to], next[from]];
		// An arrow that is now at the end of the list is disabled: the grip keeps the focus.
		refocus.current = { column, control: (control === "up" && to === 0) || (control === "down" && to === next.length - 1) ? "grip" : control };
		setColumns(next);
		announce(column, next);
	};
	useLayoutEffect(() => {
		const target = refocus.current;
		if (!target || !listRef.current) return;
		refocus.current = null;
		listRef.current.querySelector<HTMLElement>(`[data-column="${CSS.escape(target.column)}"] [data-control="${target.control}"]`)?.focus();
	}, [columns]);

	const startDrag = (event: PointerEvent<HTMLButtonElement>, column: string) => {
		if (event.button !== 0 || columns.length < 2) return;
		event.preventDefault(); // no text selection while dragging
		event.currentTarget.focus();
		setDrag({ column, order: [...columns], pointer: event.pointerId });
	};
	// While dragging, the window follows the pointer: the row being dragged is moved
	// in the page as the order changes, which would end a capture on its own grip.
	const dragging = drag !== null;
	useEffect(() => {
		if (!dragging) return;
		const move = (event: globalThis.PointerEvent) => {
			const current = dragRef.current;
			if (!current || event.pointerId !== current.pointer || !listRef.current) return;
			// The dragged row goes before the first other row whose middle is below the pointer.
			const others = current.order.filter((column) => column !== current.column);
			let index = others.length;
			for (let i = 0; i < others.length; i++) {
				const box = listRef.current.querySelector<HTMLElement>(`[data-column="${CSS.escape(others[i])}"]`)?.getBoundingClientRect();
				if (box && event.clientY < box.top + box.height / 2) {
					index = i;
					break;
				}
			}
			const next = [...others.slice(0, index), current.column, ...others.slice(index)];
			if (next.some((column, i) => column !== current.order[i])) setDrag({ ...current, order: next });
		};
		const finish = (event: globalThis.PointerEvent, keep: boolean) => {
			const current = dragRef.current;
			if (!current || event.pointerId !== current.pointer) return;
			setDrag(null);
			const { columns: committed, setColumns: commit } = latest.current;
			refocus.current = { column: current.column, control: "grip" };
			if (keep && current.order.some((column, i) => column !== committed[i])) {
				commit(current.order);
				announce(current.column, current.order);
			}
		};
		const up = (event: globalThis.PointerEvent) => finish(event, true);
		const cancel = (event: globalThis.PointerEvent) => finish(event, false);
		const escape = (event: globalThis.KeyboardEvent) => {
			if (event.key !== "Escape") return;
			event.preventDefault();
			event.stopPropagation(); // the key cancels the drag, not the page
			refocus.current = dragRef.current ? { column: dragRef.current.column, control: "grip" } : null;
			setDrag(null);
		};
		window.addEventListener("pointermove", move);
		window.addEventListener("pointerup", up);
		window.addEventListener("pointercancel", cancel);
		window.addEventListener("keydown", escape, true);
		document.body.classList.add("dragging-row");
		return () => {
			window.removeEventListener("pointermove", move);
			window.removeEventListener("pointerup", up);
			window.removeEventListener("pointercancel", cancel);
			window.removeEventListener("keydown", escape, true);
			document.body.classList.remove("dragging-row");
		};
	}, [dragging]); // eslint-disable-line react-hooks/exhaustive-deps
	useLayoutEffect(() => {
		// After a drag (kept or cancelled) the grip of the dragged row has the focus again.
		if (drag || !refocus.current || !listRef.current) return;
		const target = refocus.current;
		refocus.current = null;
		listRef.current.querySelector<HTMLElement>(`[data-column="${CSS.escape(target.column)}"] [data-control="${target.control}"]`)?.focus();
	}, [drag]);
	const rowKeys = (event: KeyboardEvent<HTMLLIElement>, column: string) => {
		const onGrip = (event.target as HTMLElement).dataset.control === "grip";
		if ((event.key === "ArrowUp" || event.key === "ArrowDown") && (event.altKey || onGrip) && !drag) {
			event.preventDefault();
			const control = ((event.target as HTMLElement).dataset.control as Control | undefined) ?? "grip";
			moveBy(column, event.key === "ArrowUp" ? -1 : 1, control);
		}
	};

	return (
		<div className="col gap-4">
			<div className="student-details-layout">
				<div className="col gap-2">
					{order.length ? (
						<ol ref={listRef} className="col gap-2 student-details" role="list" aria-label="Student details, in order">
							{order.map((column, index) => (
								<li key={column} data-column={column} className={`tie-row ${drag?.column === column ? "dragging" : ""}`} onKeyDown={(event) => rowKeys(event, column)}>
									<button
										type="button"
										className="student-details-grip"
										data-control="grip"
										aria-label={`Reorder ${column}: drag, or press Up or Down`}
										data-tip={`Drag to move ${column} (or Alt+Up / Alt+Down)`}
										onPointerDown={(event) => startDrag(event, column)}
									>
										<DotsSixVertical size={16} weight="bold" />
									</button>
									<span className="num muted small">{index + 1}</span>
									<span className="grow small truncate" title={column}>
										{column}
									</span>
									{index === 0 && <span className="badge accent">Title</span>}
									<IconButton label={`Move ${column} up`} size="sm" data-control="up" disabled={index === 0 || Boolean(drag)} onClick={() => moveBy(column, -1, "up")}>
										<ArrowUp size={13} />
									</IconButton>
									<IconButton label={`Move ${column} down`} size="sm" data-control="down" disabled={index === order.length - 1 || Boolean(drag)} onClick={() => moveBy(column, 1, "down")}>
										<ArrowDown size={13} />
									</IconButton>
									<IconButton label={`Remove ${column}`} size="sm" disabled={Boolean(drag)} onClick={() => setColumns(columns.filter((item) => item !== column))}>
										<X size={13} />
									</IconButton>
								</li>
							))}
						</ol>
					) : (
						<p className="small text-warning">None chosen: the reports show only the scan's file name. Add the roll number or the name.</p>
					)}
					<p className="sr-only" aria-live="polite">
						{announcement}
					</p>
				</div>
				<div className="col gap-2">
					{unused.length > 0 && (
						<>
							<span className="xsmall muted">Add a detail</span>
							<div className="preset-row" role="group" aria-label="Add a student detail">
								{unused.map((column) => (
									<button key={column} type="button" className="chip" onClick={() => setColumns([...columns, column])}>
										<Plus size={12} /> {column}
									</button>
								))}
							</div>
						</>
					)}
					<p className="xsmall muted">Drag a row by its grip, or use the arrows, to change the order. Checked sheets and report cards show the first three; the Excel file and the results table show them all.</p>
				</div>
			</div>
			<HeaderPreview dir={dir} columns={order} />
		</div>
	);
}

/**
 * The header strip of a checked sheet with these details: a PNG the agent draws with
 * the checked-sheet painter (so it cannot differ from the sheets). A change waits
 * 250 ms (a drag pauses over a place), and the previous strip stays until the new
 * one has loaded and decoded.
 */
function HeaderPreview({ dir, columns }: { dir: string; columns: string[] }) {
	const [image, setImage] = useState<{ url: string; dir: string; file: string; example: boolean; titleColumn: string; columns: string[] } | null>(null);
	const [loading, setLoading] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const loaded = useRef(false);
	const key = JSON.stringify(columns);
	useEffect(() => {
		const wanted = JSON.parse(key) as string[];
		const controller = new AbortController();
		const timer = window.setTimeout(
			() => {
				setLoading(true);
				fetchCheckedHeaderPreview(dir, wanted, controller.signal)
					.then(async (preview) => {
						const url = URL.createObjectURL(preview.blob);
						try {
							const probe = new Image();
							probe.src = url;
							await probe.decode();
						} catch {
							/* shown as it is */
						}
						if (controller.signal.aborted) {
							URL.revokeObjectURL(url);
							return;
						}
						loaded.current = true;
						setImage({ url, dir, file: preview.file, example: preview.example, titleColumn: preview.titleColumn, columns: wanted });
						setError(null);
					})
					.catch((reason) => {
						if (!controller.signal.aborted) setError(errorMessage(reason, "The preview could not be drawn."));
					})
					.finally(() => {
						if (!controller.signal.aborted) setLoading(false);
					});
			},
			loaded.current ? 250 : 0,
		);
		return () => {
			window.clearTimeout(timer);
			controller.abort();
		};
	}, [dir, key]);
	// A strip's URL is released once the next one is on screen (or the panel closes).
	useEffect(() => {
		const url = image?.url;
		return () => {
			if (url) URL.revokeObjectURL(url);
		};
	}, [image?.url]);
	// Never another batch's strip, nor an older order's next to an error about the current one.
	const shown = image && image.dir === dir && !error ? image : null;
	const described = shown ? (shown.columns.length ? shown.columns.map((column, index) => (index === 0 ? `${column} in large type` : column)).slice(0, 3).join(", ") : "the template's name and roll number") : "";
	// The first detail is empty on this sheet: say why another one is in large type.
	const stands = shown && shown.columns.length > 0 && shown.titleColumn !== shown.columns[0] ? `${shown.columns[0]} is empty on this sheet, so ${shown.titleColumn || "the scan's file name"} is in large type. ` : "";
	const sheet = shown?.file ? ` (${shown.file})` : "";
	return (
		<figure className="header-preview">
			<figcaption className="row between">
				<span className="small strong">Preview: the top of a checked sheet</span>
				{loading && <Spinner size={14} />}
			</figcaption>
			<div className="header-preview-frame">
				{shown ? (
					<img src={shown.url} alt={`The top of a checked sheet: ${described}.`} draggable={false} />
				) : error ? (
					<p className="small text-danger header-preview-error">{error}</p>
				) : (
					<div className="skeleton header-preview-skeleton" />
				)}
			</div>
			{shown && (
				<p className="xsmall muted">
					{shown.example ? (
						<>
							<strong className="text-warning">Example score: grade once to see real totals.</strong> The details are those of the first sheet{sheet}.{" "}
						</>
					) : (
						<>Drawn for the first graded sheet{sheet} with the last grading's marks. </>
					)}
					{stands}A new order applies to the files and checked sheets the next time you grade.
				</p>
			)}
		</figure>
	);
}
