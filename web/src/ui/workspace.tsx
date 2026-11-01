import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { CaretDoubleLeft, CaretDoubleRight, DotsSixVertical, Eye, EyeSlash, LinkSimple, LinkSimpleBreak, Lock, LockSimpleOpen } from "@phosphor-icons/react";
import { Dialog, IconButton } from "./index";

/**
 * Shared pieces of the two sheet editors (template drawer, sheet designer),
 * laid out like a desktop graphics tool: tool rail on the left, options bar on
 * top, properties + layers panels on the right, status bar under the canvas.
 */

// ---------------------------------------------------------------- storage

/** A small preference kept in localStorage (rail expanded, snapping on, panel height). */
export function useStoredState<T>(key: string, fallback: T): [T, (value: T | ((current: T) => T)) => void] {
	const [value, setValue] = useState<T>(() => {
		try {
			const raw = window.localStorage.getItem(key);
			return raw === null ? fallback : (JSON.parse(raw) as T);
		} catch {
			return fallback;
		}
	});
	const update = useCallback(
		(next: T | ((current: T) => T)) => {
			setValue((current) => {
				const resolved = typeof next === "function" ? (next as (current: T) => T)(current) : next;
				try {
					window.localStorage.setItem(key, JSON.stringify(resolved));
				} catch {
					/* storage blocked: the preference lasts for this visit */
				}
				return resolved;
			});
		},
		[key],
	);
	return [value, update];
}

/** The link between a width and a height: while on (the default), changing one keeps their proportion. */
export function LinkToggle({ linked, onToggle, disabled, tipSide }: { linked: boolean; onToggle: () => void; disabled?: boolean; tipSide?: "top" | "bottom" }) {
	return (
		<IconButton
			size="sm"
			className="link-toggle"
			label={linked ? "Width and height linked" : "Width and height separate"}
			data-tip-desc={linked ? "Changing one keeps the proportion. Click to change them separately." : "Click to keep their proportion."}
			tipSide={tipSide}
			aria-pressed={linked}
			active={linked}
			onClick={onToggle}
			disabled={disabled}
		>
			{linked ? <LinkSimple size={14} weight="bold" /> : <LinkSimpleBreak size={14} />}
		</IconButton>
	);
}

// ---------------------------------------------------------------- tool rail

export type RailItem = {
	id: string;
	label: string;
	icon: ReactNode;
	/** Shortcut shown in the tooltip and, when expanded, beside the name. */
	keys?: string;
	/** One sentence shown in the tooltip. */
	desc?: string;
	active?: boolean;
	disabled?: boolean;
	onSelect: () => void;
	/** Extra props for drag sources (designer palette). */
	itemProps?: Record<string, unknown>;
};

export type RailSection = { id: string; label: string; items: RailItem[] };

/** Wording of the expand/collapse toggle (the drawer's defaults talk about tools). */
export type RailToggleText = { show: string; hide: string; showDesc: string; hideDesc: string };

const TOOL_TOGGLE_TEXT: RailToggleText = {
	show: "Show tool names",
	hide: "Hide tool names",
	showDesc: "Widen the tool panel to show every tool's name and shortcut.",
	hideDesc: "Narrow the tool panel to icons only.",
};

/**
 * Left tool rail. Collapsed: icons with a tooltip (name, shortcut, what it
 * does). Expanded: icon, name and shortcut on every row; hovering still shows
 * the description. The toggle at the bottom remembers the choice.
 *
 * `collapsedSections` (optional) replaces the rows while collapsed, e.g. one
 * icon per group that opens a flyout (the designer's element palette).
 */
export function ToolRail({
	sections,
	expanded,
	onToggle,
	ariaLabel,
	extra,
	collapsedSections,
	toggleText = TOOL_TOGGLE_TEXT,
}: {
	sections: RailSection[];
	expanded: boolean;
	onToggle: () => void;
	ariaLabel: string;
	extra?: ReactNode;
	collapsedSections?: RailSection[];
	toggleText?: RailToggleText;
}) {
	const shown = !expanded && collapsedSections ? collapsedSections : sections;
	return (
		<nav className={`ws-rail ${expanded ? "expanded" : ""}`} aria-label={ariaLabel}>
			<div className="ws-rail-scroll">
				{shown.map((section) => (
					<div key={section.id} className="ws-rail-section" role="group" aria-label={section.label || undefined}>
						{section.label && <div className="ws-rail-heading">{section.label}</div>}
						{section.items.map((item) => (
							<button
								key={item.id}
								type="button"
								className="ws-rail-item"
								aria-pressed={item.active}
								aria-label={item.label}
								disabled={item.disabled}
								onClick={item.onSelect}
								data-tip={item.label}
								data-tip-key={item.keys}
								data-tip-desc={item.desc}
								data-tip-side="right"
								{...item.itemProps}
							>
								<span className="ws-rail-icon">{item.icon}</span>
								<span className="ws-rail-label">{item.label}</span>
								{item.keys && <kbd className="ws-rail-key">{item.keys}</kbd>}
							</button>
						))}
					</div>
				))}
				{extra}
			</div>
			<button type="button" className="ws-rail-toggle" onClick={onToggle} aria-label={expanded ? toggleText.hide : toggleText.show} aria-expanded={expanded} data-tip={expanded ? toggleText.hide : toggleText.show} data-tip-desc={expanded ? toggleText.hideDesc : toggleText.showDesc} data-tip-side="right">
				{expanded ? <CaretDoubleLeft size={14} /> : <CaretDoubleRight size={14} />}
				<span className="ws-rail-label">Hide names</span>
			</button>
		</nav>
	);
}

// ---------------------------------------------------------------- layers

/** Bring the layers row of an item selected on the page into view (no jump when it is already visible). */
export function scrollLayerIntoView(layerKey: string | null | undefined) {
	if (!layerKey) return;
	const row = Array.from(window.document.querySelectorAll<HTMLElement>(".ws-layer[data-layer]")).find((item) => item.dataset.layer === layerKey);
	row?.scrollIntoView({ block: "nearest" });
}

/** One row of a layers panel: icon, name/detail, lock and visibility toggles. */
export function LayerRow({
	icon,
	name,
	detail,
	selected,
	locked,
	hidden,
	warn,
	onSelect,
	onToggleLock,
	onToggleHidden,
	onHover,
	onReveal,
	layerKey,
	lockDisabled,
	reorder,
}: {
	icon: ReactNode;
	name: string;
	detail?: string;
	selected: boolean;
	locked: boolean;
	hidden: boolean;
	warn?: "error" | "warning" | null;
	onSelect: (event: React.MouseEvent) => void;
	onToggleLock: () => void;
	onToggleHidden: () => void;
	onHover?: (inside: boolean) => void;
	onReveal?: () => void;
	/** Identifies the row (see scrollLayerIntoView). */
	layerKey?: string;
	/** Why the lock cannot be changed (read-only templates); the button stays hoverable so the reason shows. */
	lockDisabled?: string;
	/** The list can be put in order by dragging the row's handle (the drawer: the result columns follow it). */
	reorder?: {
		onDragStart: (event: React.DragEvent) => void;
		onDragOver: (event: React.DragEvent) => void;
		onDrop: (event: React.DragEvent) => void;
		onDragEnd: () => void;
		/** Where a dragged row would land: above or below this one. */
		drop: "before" | "after" | null;
		dragging: boolean;
	};
}) {
	return (
		<div
			className={`ws-layer ${selected ? "selected" : ""} ${hidden ? "is-hidden" : ""} ${locked ? "is-locked" : ""} ${reorder ? "reorderable" : ""} ${reorder?.dragging ? "dragging" : ""} ${reorder?.drop ? `drop-${reorder.drop}` : ""}`}
			data-layer={layerKey}
			onMouseEnter={() => onHover?.(true)}
			onMouseLeave={() => onHover?.(false)}
			onDragOver={reorder?.onDragOver}
			onDrop={reorder?.onDrop}
		>
			{reorder && (
				<span
					className="ws-layer-grip"
					draggable
					onDragStart={(event) => {
						const row = (event.currentTarget as HTMLElement).closest(".ws-layer");
						if (row) event.dataTransfer.setDragImage(row, 10, 17);
						event.dataTransfer.effectAllowed = "move";
						event.dataTransfer.setData("text/plain", name);
						reorder.onDragStart(event);
					}}
					onDragEnd={reorder.onDragEnd}
					data-tip="Drag to reorder"
					data-tip-desc="The result columns follow this list."
					data-tip-key="Alt+↑ ↓"
					data-tip-side="left"
				>
					<DotsSixVertical size={12} weight="bold" aria-hidden />
				</span>
			)}
			<button type="button" className="ws-layer-main" aria-pressed={selected} onClick={onSelect} onDoubleClick={onReveal} data-tip={name} data-tip-desc="Click to select · Shift or Ctrl+click to add · double-click to zoom to it" data-tip-side="left">
				<span className="ws-layer-icon">{icon}</span>
				<span className="ws-layer-text">
					<span className="ws-layer-name">{name}</span>
					{detail && <span className="ws-layer-detail">{detail}</span>}
				</span>
				{warn && <span className={`ws-layer-warn ${warn}`} aria-label={warn === "error" ? "Has an error" : "Has a warning"} />}
			</button>
			<button
				type="button"
				className={`ws-layer-toggle ${locked ? "on" : ""} ${lockDisabled ? "disabled" : ""}`}
				onClick={lockDisabled ? undefined : onToggleLock}
				aria-disabled={lockDisabled ? true : undefined}
				aria-label={locked ? `Unlock ${name}` : `Lock ${name}`}
				aria-pressed={locked}
				data-tip={locked ? "Unlock" : "Lock in place"}
				data-tip-key={lockDisabled ? undefined : "Ctrl+/"}
				data-tip-desc={lockDisabled ?? (locked ? "Allow moving and resizing again." : "Keeps it from moving or resizing; clicks on the page pass through it to the items beneath.")}
				data-tip-side="left"
			>
				{locked ? <Lock size={13} weight="fill" /> : <LockSimpleOpen size={13} />}
			</button>
			<button type="button" className={`ws-layer-toggle ${hidden ? "on" : ""}`} onClick={onToggleHidden} aria-label={hidden ? `Show ${name}` : `Hide ${name}`} aria-pressed={hidden} data-tip={hidden ? "Show on the page" : "Hide on the page"} data-tip-desc="Only while editing: hidden items are still read and saved." data-tip-side="left">
				{hidden ? <EyeSlash size={13} /> : <Eye size={13} />}
			</button>
		</div>
	);
}

// ---------------------------------------------------------------- splitter

/**
 * Vertical split of the right column: properties on top, layers below. Drag
 * the handle to resize; the layers height is remembered.
 */
export function PanelSplit({ top, bottom, storageKey, initial = 260, min = 120 }: { top: ReactNode; bottom: ReactNode; storageKey: string; initial?: number; min?: number }) {
	const [height, setHeight] = useStoredState(storageKey, initial);
	const ref = useRef<HTMLDivElement>(null);
	const drag = useRef<{ startY: number; startH: number } | null>(null);
	const clamp = useCallback(
		(value: number) => {
			const total = ref.current?.getBoundingClientRect().height ?? 800;
			return Math.round(Math.min(Math.max(min, value), Math.max(min, total - 160)));
		},
		[min],
	);
	useEffect(() => {
		// Keep a remembered height usable after the window shrinks.
		const onResize = () => setHeight((current) => clamp(current));
		window.addEventListener("resize", onResize);
		return () => window.removeEventListener("resize", onResize);
	}, [clamp, setHeight]);
	return (
		<div className="ws-split" ref={ref} style={{ gridTemplateRows: `minmax(0, 1fr) 6px ${clamp(height)}px` }}>
			<div className="ws-split-pane">{top}</div>
			<div
				className="ws-split-handle"
				role="separator"
				aria-orientation="horizontal"
				aria-label="Resize panels"
				tabIndex={0}
				onPointerDown={(event) => {
					(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
					drag.current = { startY: event.clientY, startH: clamp(height) };
				}}
				onPointerMove={(event) => {
					if (!drag.current) return;
					setHeight(clamp(drag.current.startH - (event.clientY - drag.current.startY)));
				}}
				onPointerUp={() => (drag.current = null)}
				onKeyDown={(event) => {
					if (event.key === "ArrowUp") setHeight(clamp(height + 24));
					if (event.key === "ArrowDown") setHeight(clamp(height - 24));
				}}
			/>
			<div className="ws-split-pane">{bottom}</div>
		</div>
	);
}

// ---------------------------------------------------------------- shortcuts

export type ShortcutGroup = { title: string; items: Array<{ keys: string[]; label: string }> };

/** Keyboard shortcuts sheet (opened with ? or the keyboard button). */
export function ShortcutsDialog({ open, onClose, groups }: { open: boolean; onClose: () => void; groups: ShortcutGroup[] }) {
	return (
		<Dialog open={open} onClose={onClose} title="Keyboard shortcuts" description="Press ? any time to open this list." size="wide">
			<div className="ws-shortcuts">
				{groups.map((group) => (
					<section key={group.title}>
						<h3>{group.title}</h3>
						<dl>
							{group.items.map((item) => (
								<div key={item.label} className="ws-shortcut">
									<dt>{item.label}</dt>
									<dd>
										{item.keys.map((key, index) => (
											<span key={key + index}>
												{index > 0 && <span className="ws-shortcut-or">or</span>}
												{key.split("+").map((part, partIndex) => (
													<kbd key={part + partIndex}>{part}</kbd>
												))}
											</span>
										))}
									</dd>
								</div>
							))}
						</dl>
					</section>
				))}
			</div>
		</Dialog>
	);
}

// ---------------------------------------------------------------- geometry

export type Box = [number, number, number, number];

export type SnapResult = { dx: number; dy: number; guides: Array<{ axis: "x" | "y"; at: number; from: number; to: number }> };

/**
 * Smart guides: snap a moving rectangle's edges and centre to the edges and
 * centres of other items (and the page) when within `threshold`.
 */
export function snapRect(moving: Box, others: Box[], page: [number, number], threshold: number, edges: { x: Array<0 | 0.5 | 1>; y: Array<0 | 0.5 | 1> } = { x: [0, 0.5, 1], y: [0, 0.5, 1] }): SnapResult {
	const targets = [...others, [0, 0, page[0], page[1]] as Box];
	const pick = (axis: 0 | 1) => {
		const fractions = axis === 0 ? edges.x : edges.y;
		let best: { delta: number; at: number; target: Box } | null = null;
		for (const fraction of fractions) {
			const point = moving[axis] + moving[axis + 2] * fraction;
			for (const target of targets) {
				for (const tf of [0, 0.5, 1]) {
					const at = target[axis] + target[axis + 2] * tf;
					const delta = at - point;
					if (Math.abs(delta) <= threshold && (!best || Math.abs(delta) < Math.abs(best.delta))) best = { delta, at, target };
				}
			}
		}
		return best;
	};
	const bx = pick(0);
	const by = pick(1);
	const guides: SnapResult["guides"] = [];
	const moved: Box = [moving[0] + (bx?.delta ?? 0), moving[1] + (by?.delta ?? 0), moving[2], moving[3]];
	if (bx) guides.push({ axis: "x", at: bx.at, from: Math.min(moved[1], bx.target[1]), to: Math.max(moved[1] + moved[3], bx.target[1] + bx.target[3]) });
	if (by) guides.push({ axis: "y", at: by.at, from: Math.min(moved[0], by.target[0]), to: Math.max(moved[0] + moved[2], by.target[0] + by.target[2]) });
	return { dx: bx?.delta ?? 0, dy: by?.delta ?? 0, guides };
}

export function unionBox(boxes: Box[]): Box | null {
	if (!boxes.length) return null;
	const x0 = Math.min(...boxes.map((b) => b[0]));
	const y0 = Math.min(...boxes.map((b) => b[1]));
	const x1 = Math.max(...boxes.map((b) => b[0] + b[2]));
	const y1 = Math.max(...boxes.map((b) => b[1] + b[3]));
	return [x0, y0, x1 - x0, y1 - y0];
}

export function boxesIntersect(a: Box, b: Box): boolean {
	return a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
}
