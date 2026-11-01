import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, DotsSixVertical } from "@phosphor-icons/react";
import { BubbleCheck, Button, Dialog, IconButton } from "../ui";

/**
 * The order of a batch's result columns (Results, "Column order"; owner, 1 November 2026): drag a
 * column, or move it with its arrows. Saving rewrites the batch's result files in that order; with
 * the box ticked (the default) the template keeps the order for the next batches too.
 */
export function ColumnOrderDialog({
	open,
	onClose,
	columns,
	templateName,
	saving,
	onSave,
}: {
	open: boolean;
	onClose: () => void;
	columns: string[];
	templateName: string;
	saving: boolean;
	onSave: (columns: string[], template: boolean) => void;
}) {
	const [order, setOrder] = useState(columns);
	const [template, setTemplate] = useState(true);
	const [dragging, setDragging] = useState<number | null>(null);
	const [over, setOver] = useState<number | null>(null);
	const listRef = useRef<HTMLOListElement>(null);
	useEffect(() => {
		if (open) {
			setOrder(columns);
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
	const changed = order.some((column, index) => column !== columns[index]);

	return (
		<Dialog
			open={open}
			onClose={() => !saving && onClose()}
			title="Column order"
			description="The order of the columns in this batch's result files (CSV, Excel, Access). Drag a column, or use its arrows."
			dismissable={!saving}
			footer={
				<>
					<Button onClick={onClose} disabled={saving}>
						Cancel
					</Button>
					<Button variant="primary" onClick={() => onSave(order, template)} disabled={!changed && !template} loading={saving}>
						Save order
					</Button>
				</>
			}
		>
			<div className="col gap-3">
				<ol className="column-order" ref={listRef} aria-label="Result columns, in order">
					{order.map((column, index) => (
						<li
							key={column}
							className={`column-order-item ${dragging === index ? "dragging" : ""} ${over === index && dragging !== null && dragging !== index ? (dragging < index ? "drop-after" : "drop-before") : ""}`}
							draggable={!saving}
							onDragStart={(event) => {
								setDragging(index);
								event.dataTransfer.effectAllowed = "move";
								event.dataTransfer.setData("text/plain", column);
							}}
							onDragOver={(event) => {
								event.preventDefault();
								if (over !== index) setOver(index);
							}}
							onDrop={(event) => {
								event.preventDefault();
								if (dragging !== null) move(dragging, index);
								setDragging(null);
								setOver(null);
							}}
							onDragEnd={() => {
								setDragging(null);
								setOver(null);
							}}
						>
							<DotsSixVertical size={16} className="column-order-grip" aria-hidden />
							<span className="column-order-number">{index + 1}</span>
							<span className="column-order-name mono">{column}</span>
							<IconButton size="sm" label={`Move ${column} up`} data-move="up" onClick={() => moveAndFocus(index, index - 1, "up")} disabled={saving || index === 0}>
								<ArrowUp size={13} />
							</IconButton>
							<IconButton size="sm" label={`Move ${column} down`} data-move="down" onClick={() => moveAndFocus(index, index + 1, "down")} disabled={saving || index === order.length - 1}>
								<ArrowDown size={13} />
							</IconButton>
						</li>
					))}
				</ol>
				<BubbleCheck square checked={template} onChange={setTemplate} disabled={saving} label={`Also use this order for the template “${templateName}” (the next batches)`} />
				<p className="xsmall muted">File, Error, Status and the other columns CRATOR adds stay where they are. Without the box ticked, only this batch's files change.</p>
			</div>
		</Dialog>
	);
}
