import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ElementType } from "../api/design";
import { ToolRail, type RailSection } from "../ui/workspace";
import { CATALOG, DRAG_MIME, type CatalogGroup, type CatalogItem } from "./catalog";

const TOGGLE_TEXT = {
	show: "Show element names",
	hide: "Hide element names",
	showDesc: "Widen the panel to list every element with its name and shortcut.",
	hideDesc: "Narrow the panel to one icon per group; each opens its list of elements.",
};

/** Drag data for dropping an element onto the page. */
function dragProps(item: CatalogItem, onStart?: () => void) {
	return {
		draggable: true,
		onDragStart: (event: React.DragEvent) => {
			event.dataTransfer.setData(DRAG_MIME, item.type);
			event.dataTransfer.effectAllowed = "copy";
			onStart?.();
		},
	};
}

/**
 * Left rail of the sheet designer, laid out like the template drawer's tool
 * rail. Expanded: every element under its group, with icon, name and shortcut;
 * click to add it at a free spot or drag it onto the page. Collapsed: one icon
 * per group, each opening a flyout list. Every row has a rich tooltip.
 */
export function Palette({ onAdd, disabled, expanded, onToggle }: { onAdd: (type: ElementType) => void; disabled?: boolean; expanded: boolean; onToggle: () => void }) {
	const [open, setOpen] = useState<string | null>(null);
	const rootRef = useRef<HTMLDivElement>(null);
	const group = !expanded ? (CATALOG.find((item) => item.id === open) ?? null) : null;

	// Expanding the rail (or entering the exact preview) closes a flyout.
	useEffect(() => {
		if (expanded || disabled) setOpen(null);
	}, [expanded, disabled]);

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

	const sections: RailSection[] = CATALOG.map((entry) => ({
		id: entry.id,
		label: entry.label,
		items: entry.items.map((item) => {
			const Icon = item.icon;
			return {
				id: item.type,
				label: item.label,
				icon: <Icon size={18} />,
				keys: item.key?.toUpperCase(),
				desc: `${item.hint}. Click to add, or drag onto the page.`,
				disabled,
				onSelect: () => onAdd(item.type),
				itemProps: dragProps(item),
			};
		}),
	}));

	const groups: RailSection[] = [
		{
			id: "groups",
			label: "",
			items: CATALOG.map((entry) => {
				const Icon = entry.icon;
				const active = open === entry.id;
				const keyed = entry.items.filter((item) => item.key);
				return {
					id: entry.id,
					label: entry.label,
					icon: <Icon size={18} weight={active ? "fill" : "regular"} />,
					desc: `${entry.blurb}: ${entry.items.map((item) => item.label).join(", ")}.${keyed.length ? ` Shortcuts: ${keyed.map((item) => `${item.key!.toUpperCase()} ${item.label.toLowerCase()}`).join(", ")}.` : ""}`,
					disabled,
					onSelect: () => setOpen(active ? null : entry.id),
					itemProps: {
						"aria-haspopup": "menu",
						"aria-expanded": active,
						"aria-controls": active ? `dz-flyout-${entry.id}` : undefined,
						"data-rail-group": entry.id,
						// The open flyout already says what is inside: no tooltip on top of it.
						...(active ? { "data-tip": undefined } : {}),
						onMouseEnter: () => open && open !== entry.id && setOpen(entry.id),
					},
				};
			}),
		},
	];

	return (
		<div className="dz-rail-wrap" ref={rootRef}>
			<ToolRail ariaLabel="Add elements" sections={sections} collapsedSections={groups} expanded={expanded} onToggle={onToggle} toggleText={TOGGLE_TEXT} />
			{group && <Flyout key={group.id} group={group} root={rootRef} onAdd={(type) => (setOpen(null), onAdd(type))} onDragStart={() => window.setTimeout(() => setOpen(null), 0)} />}
		</div>
	);
}

function Flyout({ group, root, onAdd, onDragStart }: { group: CatalogGroup; root: React.RefObject<HTMLDivElement>; onAdd: (type: ElementType) => void; onDragStart: () => void }) {
	const ref = useRef<HTMLDivElement>(null);
	const firstRef = useRef<HTMLButtonElement>(null);
	// Beside its group button, kept inside the rail's height.
	useLayoutEffect(() => {
		const node = ref.current;
		const wrap = root.current;
		const anchor = wrap?.querySelector<HTMLElement>(`[data-rail-group="${group.id}"]`);
		if (!node || !wrap || !anchor) return;
		const wrapRect = wrap.getBoundingClientRect();
		const top = anchor.getBoundingClientRect().top - wrapRect.top - 8;
		node.style.top = `${Math.max(8, Math.min(top, wrapRect.height - node.offsetHeight - 8))}px`;
		node.style.visibility = "visible";
	}, [group.id, root]);
	useEffect(() => {
		firstRef.current?.focus({ preventScroll: true });
	}, []);
	return (
		<div ref={ref} className="dz-flyout" id={`dz-flyout-${group.id}`} role="menu" aria-label={group.label} style={{ visibility: "hidden" }}>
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
							{...dragProps(item, onDragStart)}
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
