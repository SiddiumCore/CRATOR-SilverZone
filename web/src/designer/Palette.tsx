import { useEffect, useRef, useState } from "react";
import type { ElementType } from "../api/design";
import { CATALOG, DRAG_MIME, type CatalogGroup } from "./catalog";

/**
 * Left rail: five labelled groups. Each opens a flyout listing its elements;
 * click one to add it at a free spot, or drag it onto the page.
 */
export function Palette({ onAdd, disabled }: { onAdd: (type: ElementType) => void; disabled?: boolean }) {
	const [open, setOpen] = useState<string | null>(null);
	const rootRef = useRef<HTMLDivElement>(null);
	const group = CATALOG.find((item) => item.id === open) ?? null;

	useEffect(() => {
		if (!open) return;
		const onDown = (event: PointerEvent) => {
			if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(null);
		};
		const onKey = (event: KeyboardEvent) => {
			if (event.key === "Escape") {
				event.stopPropagation();
				setOpen(null);
			}
		};
		document.addEventListener("pointerdown", onDown, true);
		document.addEventListener("keydown", onKey, true);
		return () => {
			document.removeEventListener("pointerdown", onDown, true);
			document.removeEventListener("keydown", onKey, true);
		};
	}, [open]);

	return (
		<div className="dz-rail-wrap" ref={rootRef}>
			<nav className="dz-rail" aria-label="Add elements">
				{CATALOG.map((item) => {
					const Icon = item.icon;
					const active = open === item.id;
					return (
						<button
							key={item.id}
							type="button"
							className="dz-rail-btn"
							aria-expanded={active}
							aria-haspopup="true"
							aria-controls={active ? `dz-flyout-${item.id}` : undefined}
							disabled={disabled}
							onClick={() => setOpen(active ? null : item.id)}
							onMouseEnter={() => open && open !== item.id && setOpen(item.id)}
						>
							<Icon size={20} weight={active ? "fill" : "regular"} />
							<span>{item.label}</span>
						</button>
					);
				})}
			</nav>
			{group && <Flyout key={group.id} group={group} onAdd={(type) => (setOpen(null), onAdd(type))} onDragStart={() => window.setTimeout(() => setOpen(null), 0)} />}
		</div>
	);
}

function Flyout({ group, onAdd, onDragStart }: { group: CatalogGroup; onAdd: (type: ElementType) => void; onDragStart: () => void }) {
	const firstRef = useRef<HTMLButtonElement>(null);
	useEffect(() => {
		firstRef.current?.focus({ preventScroll: true });
	}, []);
	const index = CATALOG.findIndex((item) => item.id === group.id);
	return (
		<div className="dz-flyout" id={`dz-flyout-${group.id}`} role="menu" aria-label={group.label} style={{ top: 8 + index * 64 }}>
			<div className="dz-flyout-head">
				<strong>{group.label}</strong>
				<span>{group.blurb}</span>
			</div>
			<div className="dz-flyout-list">
				{group.items.map((item, position) => {
					const Icon = item.icon;
					return (
						<button
							key={item.type}
							ref={position === 0 ? firstRef : undefined}
							type="button"
							role="menuitem"
							className="dz-flyout-item"
							draggable
							onDragStart={(event) => {
								event.dataTransfer.setData(DRAG_MIME, item.type);
								event.dataTransfer.effectAllowed = "copy";
								onDragStart();
							}}
							onClick={() => onAdd(item.type)}
							onKeyDown={(event) => {
								if (event.key === "ArrowDown" || event.key === "ArrowUp") {
									event.preventDefault();
									const buttons = Array.from((event.currentTarget.parentElement as HTMLElement).querySelectorAll<HTMLButtonElement>("button"));
									const at = buttons.indexOf(event.currentTarget);
									buttons[(at + (event.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length]?.focus();
								}
							}}
						>
							<span className="dz-flyout-icon">
								<Icon size={20} />
							</span>
							<span className="col grow" style={{ gap: 1 }}>
								<span className="dz-flyout-label">{item.label}</span>
								<span className="dz-flyout-hint">{item.hint}</span>
							</span>
							{item.key && <kbd>{item.key.toUpperCase()}</kbd>}
						</button>
					);
				})}
			</div>
			<div className="dz-flyout-foot">Click to add · drag onto the page to place</div>
		</div>
	);
}
