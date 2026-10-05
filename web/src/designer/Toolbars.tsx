import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
	ArrowLineDown,
	ArrowLineUp,
	ArrowsHorizontal,
	ArrowsOutLineHorizontal,
	ArrowsOutLineVertical,
	ArrowsVertical,
	Copy,
	CornersOut,
	Cursor,
	Eye,
	EyeSlash,
	Keyboard,
	Lock,
	LockSimpleOpen,
	Magnet,
	MagnifyingGlassMinus,
	MagnifyingGlassPlus,
	Ruler,
	Scan,
	Trash,
} from "@phosphor-icons/react";
import type { DesignElement, DesignSchema, Rect4 } from "../api/design";
import { ALIGN_COMMANDS, type AlignEdge } from "../editor/Inspector";
import { IconButton } from "../ui";
import type { ShortcutGroup } from "../ui/workspace";
import { CATALOG, elementName, TypeIcon } from "./catalog";
import { NumField } from "./controls";
import { isLocked, num, PX_PER_MM, SIZED_TYPES } from "./model";
import { MAX_SCALE, MIN_SCALE, type CanvasApi } from "./SheetCanvas";

// ------------------------------------------------------------ view store

/**
 * Pointer position and zoom, published by the canvas on every frame. Only the
 * status bar subscribes, so moving the mouse never re-renders the editor.
 */
export function createViewStore() {
	let cursor: [number, number] | null = null;
	let scale = 2;
	const listeners = new Set<() => void>();
	const emit = () => listeners.forEach((listener) => listener());
	return {
		subscribe(listener: () => void) {
			listeners.add(listener);
			return () => {
				listeners.delete(listener);
			};
		},
		cursor: () => cursor,
		scale: () => scale,
		setCursor(point: [number, number] | null) {
			cursor = point;
			emit();
		},
		setScale(value: number) {
			if (value === scale) return;
			scale = value;
			emit();
		},
	};
}

export type ViewStore = ReturnType<typeof createViewStore>;

// ------------------------------------------------------------ shortcuts

export const DESIGNER_SHORTCUTS: ShortcutGroup[] = [
	{
		title: "Add elements",
		items: CATALOG.flatMap((group) => group.items.filter((item) => item.key).map((item) => ({ keys: [item.key!.toUpperCase()], label: item.label }))),
	},
	{
		title: "Selection",
		items: [
			{ keys: ["Shift+Click", "Ctrl+Click"], label: "Add or remove an element" },
			{ keys: ["Drag"], label: "On empty paper: select everything the box touches" },
			{ keys: ["Ctrl+A"], label: "Select all (except locked and hidden)" },
			{ keys: ["Esc"], label: "Clear the selection" },
			{ keys: ["Arrows"], label: "Nudge 0.5 mm" },
			{ keys: ["Shift+Arrows"], label: "Nudge 5 mm" },
			{ keys: ["Shift+Drag"], label: "Move straight across or down" },
			{ keys: ["Ctrl+Drag", "Alt+Drag"], label: "Move or resize freely (no guides, no grid)" },
		],
	},
	{
		title: "Edit",
		items: [
			{ keys: ["Ctrl+Z"], label: "Undo" },
			{ keys: ["Ctrl+Shift+Z", "Ctrl+Y"], label: "Redo" },
			{ keys: ["Ctrl+C"], label: "Copy" },
			{ keys: ["Ctrl+V"], label: "Paste" },
			{ keys: ["Ctrl+D"], label: "Duplicate" },
			{ keys: ["Del"], label: "Delete" },
			{ keys: ["Ctrl+/"], label: "Lock or unlock in place" },
			{ keys: ["Ctrl+S"], label: "Save" },
		],
	},
	{
		title: "Arrange",
		items: [
			...ALIGN_COMMANDS.map((command) => ({ keys: [command.keys], label: command.label })),
			{ keys: ["Alt+Shift+H"], label: "Distribute horizontally" },
			{ keys: ["Alt+Shift+V"], label: "Distribute vertically" },
			{ keys: ["Ctrl+]"], label: "Bring to front" },
			{ keys: ["Ctrl+["], label: "Send to back" },
		],
	},
	{
		title: "View",
		items: [
			{ keys: ["Ctrl+="], label: "Zoom in" },
			{ keys: ["Ctrl+-"], label: "Zoom out" },
			{ keys: ["Ctrl+0"], label: "Fit the page" },
			{ keys: ["Shift+0", "Ctrl+1"], label: "Actual size (100%)" },
			{ keys: ["Ctrl+Wheel"], label: "Zoom at the pointer" },
			{ keys: ["Space+Drag", "Wheel"], label: "Move around the page" },
			{ keys: ["?"], label: "This list" },
		],
	},
];

// ------------------------------------------------------------ options bar

const POSITION_TIPS: Record<string, [string, string]> = {
	X: ["Left edge", "Millimetres from the left of the page."],
	Y: ["Top edge", "Millimetres from the top of the page."],
	W: ["Width", "In millimetres."],
	H: ["Height", "In millimetres, without the heading band."],
	X1: ["Start, across", "Millimetres from the left of the page."],
	Y1: ["Start, down", "Millimetres from the top of the page."],
	X2: ["End, across", "Millimetres from the left of the page."],
	Y2: ["End, down", "Millimetres from the top of the page."],
	Size: ["Code size", "Width and height of the code in millimetres, without the quiet zone."],
};
const HOW = " Type a value, use the arrows or ↑ ↓ (Shift ×10), or drag the letter. Stays inside the corner markers.";

type Field = { label: string; key: string; value: number; min: number; max: number; readOnly?: boolean };

function geometryFields(el: DesignElement, schema: DesignSchema, bounds: Rect4 | null): Field[] {
	if (el.type === "line") {
		return [
			{ label: "X1", key: "x", value: el.x, min: -1000, max: 2000 },
			{ label: "Y1", key: "y", value: el.y, min: -1000, max: 2000 },
			{ label: "X2", key: "x2", value: num(el, schema, "x2", el.x + 60), min: -1000, max: 2000 },
			{ label: "Y2", key: "y2", value: num(el, schema, "y2", el.y), min: -1000, max: 2000 },
		];
	}
	const fields: Field[] = [
		{ label: "X", key: "x", value: el.x, min: -1000, max: 2000 },
		{ label: "Y", key: "y", value: el.y, min: -1000, max: 2000 },
	];
	if (el.type === "qr") fields.push({ label: "Size", key: "size", value: num(el, schema, "size", 20), min: 5, max: 200 });
	else if (SIZED_TYPES.includes(el.type)) {
		fields.push({ label: "W", key: "w", value: num(el, schema, "w", 40), min: 0.5, max: 2000 });
		fields.push({ label: "H", key: "h", value: num(el, schema, "h", 10), min: 0.5, max: 2000 });
	} else if (bounds) {
		// Bubble blocks take their size from questions, options and spacing.
		fields.push({ label: "W", key: "", value: bounds[2], min: 0, max: 2000, readOnly: true });
		fields.push({ label: "H", key: "", value: bounds[3], min: 0, max: 2000, readOnly: true });
	}
	return fields;
}

export function OptionsBar({
	exact,
	selected,
	schema,
	boundsOf,
	hidden,
	movable,
	resizable,
	onGeometry,
	keptInside = false,
	onAlign,
	onDistribute,
	onMatch,
	onToggleLock,
	onToggleHidden,
	onDuplicate,
	onDelete,
	onFront,
	onBack,
	snapOn,
	onSnap,
	guidesOn,
	onGuides,
	onShortcuts,
}: {
	exact: boolean;
	/** Selected elements in the order they were picked (the first is the reference for Match size). */
	selected: DesignElement[];
	schema: DesignSchema;
	boundsOf: (id: string) => Rect4 | null;
	hidden: Set<string>;
	movable: number;
	resizable: number;
	onGeometry: (id: string, patch: Partial<DesignElement>, coalesce: string) => void;
	/** A typed position or size was just kept inside the corner markers: say so beside the fields. */
	keptInside?: boolean;
	onAlign: (edge: AlignEdge) => void;
	onDistribute: (axis: "x" | "y") => void;
	onMatch: (dimension: "width" | "height") => void;
	onToggleLock: () => void;
	onToggleHidden: () => void;
	onDuplicate: () => void;
	onDelete: () => void;
	onFront: () => void;
	onBack: () => void;
	snapOn: boolean;
	onSnap: () => void;
	guidesOn: boolean;
	onGuides: () => void;
	onShortcuts: () => void;
}) {
	const single = selected.length === 1 ? selected[0] : null;
	const allLocked = selected.length > 0 && selected.every((el) => isLocked(el));
	const allHidden = selected.length > 0 && selected.every((el) => hidden.has(el.id));
	const lockedCount = selected.filter((el) => isLocked(el)).length;
	return (
		<div className="ws-options dz-options" role="toolbar" aria-label="Selection options">
			{exact ? (
				<>
					<span className="ws-options-tool">
						<Scan size={16} /> Exact preview
					</span>
					<span className="ws-options-hint">Drawn by the print engine, exactly as it prints. Esc returns to editing.</span>
				</>
			) : selected.length ? (
				<>
					<span className="ws-options-tool dz-options-name">
						{single ? (
							<>
								<TypeIcon type={single.type} size={16} />
								<span className="truncate">{elementName(single, schema)}</span>
							</>
						) : (
							<span>
								{selected.length} selected{lockedCount ? <span className="dz-options-sub"> · {lockedCount} locked</span> : null}
							</span>
						)}
					</span>
					{single && !isLocked(single) && (
						<span className="ws-options-group dz-options-fields" aria-label="Position and size">
							{geometryFields(single, schema, boundsOf(single.id)).map((field) => (
								<NumField
									key={field.label}
									className="dz-num-bar"
									label={field.label}
									value={field.value}
									unit=""
									min={field.min}
									max={field.max}
									disabled={field.readOnly}
									arrows={!field.readOnly}
									ariaLabel={POSITION_TIPS[field.label][0]}
									tip={field.readOnly ? `${POSITION_TIPS[field.label][0]} (set by the content)` : POSITION_TIPS[field.label][0]}
									tipDesc={field.readOnly ? "Bubble blocks take their size from the questions, options and bubble spacing." : POSITION_TIPS[field.label][1] + HOW}
									tipSide="bottom"
									onCommit={(value, session) => onGeometry(single.id, { [field.key]: value }, session ?? `${single.id}:bar-${field.key}`)}
								/>
							))}
							<span className="dz-options-unit">mm</span>
							{keptInside && (
								<span className="dz-options-note" role="status">
									Kept inside the corner markers
								</span>
							)}
						</span>
					)}
					{single && isLocked(single) && (
						<span className="ws-options-hint dz-options-locked">
							<Lock size={13} weight="fill" /> Locked in place · unlock to move or resize
						</span>
					)}
					{selected.length > 1 && (
						<span className="ws-options-group" aria-label="Arrange">
							{ALIGN_COMMANDS.map((command) => (
								<IconButton key={command.edge} size="sm" label={command.label} data-tip-key={command.keys} tipSide="bottom" onClick={() => onAlign(command.edge)} disabled={movable < 2}>
									{command.icon}
								</IconButton>
							))}
							<span className="dz-options-sep" aria-hidden />
							<IconButton size="sm" label="Distribute horizontally" data-tip-key="Alt+Shift+H" data-tip-desc="Equal gaps between the elements, left to right (three or more)." tipSide="bottom" onClick={() => onDistribute("x")} disabled={movable < 3}>
								<ArrowsHorizontal size={16} />
							</IconButton>
							<IconButton size="sm" label="Distribute vertically" data-tip-key="Alt+Shift+V" data-tip-desc="Equal gaps between the elements, top to bottom (three or more)." tipSide="bottom" onClick={() => onDistribute("y")} disabled={movable < 3}>
								<ArrowsVertical size={16} />
							</IconButton>
							<IconButton size="sm" label="Match widths" data-tip-desc="Gives every resizable element the width of the first one selected." tipSide="bottom" onClick={() => onMatch("width")} disabled={resizable < 1}>
								<ArrowsOutLineHorizontal size={16} />
							</IconButton>
							<IconButton size="sm" label="Match heights" data-tip-desc="Gives every resizable element the height of the first one selected." tipSide="bottom" onClick={() => onMatch("height")} disabled={resizable < 1}>
								<ArrowsOutLineVertical size={16} />
							</IconButton>
						</span>
					)}
					<span className="ws-options-group" aria-label="Element actions">
						<IconButton size="sm" label={allLocked ? "Unlock" : "Lock in place"} data-tip-key="Ctrl+/" data-tip-desc={allLocked ? "Allow moving and resizing again." : "Keeps it from moving or resizing; clicks on the page pass through it to the elements beneath."} tipSide="bottom" active={allLocked} aria-pressed={allLocked} onClick={onToggleLock}>
							{allLocked ? <Lock size={15} weight="fill" /> : <LockSimpleOpen size={15} />}
						</IconButton>
						<IconButton size="sm" label={allHidden ? "Show on the page" : "Hide on the page"} data-tip-desc="Only while editing: hidden elements are still saved and printed." tipSide="bottom" active={allHidden} aria-pressed={allHidden} onClick={onToggleHidden}>
							{allHidden ? <EyeSlash size={15} /> : <Eye size={15} />}
						</IconButton>
						<span className="dz-options-sep" aria-hidden />
						<IconButton size="sm" label="Bring to front" data-tip-key="Ctrl+]" tipSide="bottom" onClick={onFront}>
							<ArrowLineUp size={15} />
						</IconButton>
						<IconButton size="sm" label="Send to back" data-tip-key="Ctrl+[" tipSide="bottom" onClick={onBack}>
							<ArrowLineDown size={15} />
						</IconButton>
						<span className="dz-options-sep" aria-hidden />
						<IconButton size="sm" label="Duplicate" data-tip-key="Ctrl+D" tipSide="bottom" onClick={onDuplicate}>
							<Copy size={15} />
						</IconButton>
						<IconButton size="sm" label={movable ? "Delete" : "Unlock to delete"} data-tip-key="Del" tipSide="bottom" className="dz-danger-icon" onClick={onDelete} disabled={!movable}>
							<Trash size={15} />
						</IconButton>
					</span>
				</>
			) : (
				<>
					<span className="ws-options-tool">
						<Cursor size={16} /> Select
					</span>
					<span className="ws-options-hint">Click an element to select it · Shift or Ctrl+click to add · drag on empty paper to select an area · Space+drag to move around</span>
				</>
			)}
			<span className="ws-options-spacer" />
			<span className="ws-options-group" aria-label="View options">
				<IconButton size="sm" label={snapOn ? "Smart guides on" : "Smart guides off"} data-tip-desc="Snap edges and centres to other elements, the margin and the marker frame while moving and resizing. Hold Ctrl or Alt to move freely. Elements always stay inside the corner markers." tipSide="bottom" active={snapOn} aria-pressed={snapOn} onClick={onSnap} disabled={exact}>
					<Magnet size={15} />
				</IconButton>
				<IconButton size="sm" label={guidesOn ? "Margin and marker guides shown" : "Margin and marker guides hidden"} data-tip-desc="The printable margin, the frame between the corner markers (bubbles, codes and read boxes stay inside it), the clear squares around the markers and the shaded edge outside the markers, where nothing may go." tipSide="bottom" active={guidesOn} aria-pressed={guidesOn} onClick={onGuides} disabled={exact}>
					<Ruler size={15} />
				</IconButton>
				<IconButton size="sm" label="Keyboard shortcuts" data-tip-key="?" tipSide="bottom" onClick={onShortcuts}>
					<Keyboard size={15} />
				</IconButton>
			</span>
		</div>
	);
}

// ------------------------------------------------------------ status bar

function CursorReadout({ store, idle }: { store: ViewStore; idle: string }) {
	const cursor = useSyncExternalStore(store.subscribe, store.cursor);
	return <span className="ws-status-pos">{cursor ? `X ${cursor[0].toFixed(1)}  Y ${cursor[1].toFixed(1)} mm` : idle}</span>;
}

const MIN_PERCENT = 16;
const MAX_PERCENT = 1000;

/** − / typed percentage / + / fit / 100 %, like the zoom box in a graphics tool's status bar. */
function ZoomControls({ store, canvas }: { store: ViewStore; canvas: React.RefObject<CanvasApi> }) {
	const scale = useSyncExternalStore(store.subscribe, store.scale);
	const percent = Math.round((scale / PX_PER_MM) * 100);
	const [text, setText] = useState(`${percent}%`);
	const focused = useRef(false);
	useEffect(() => {
		if (!focused.current) setText(`${percent}%`);
	}, [percent]);
	const apply = () => {
		const value = parseFloat(text.replace("%", "").replace(",", "."));
		if (Number.isFinite(value) && value > 0) canvas.current?.zoomTo(Math.min(MAX_PERCENT, Math.max(MIN_PERCENT, value)));
	};
	return (
		// The canvas must never see these clicks (a press here is not a press on the page).
		<span className="ws-zoom" onPointerDown={(event) => event.stopPropagation()}>
			<IconButton size="sm" label="Zoom out" data-tip-key="Ctrl+-" disabled={scale <= MIN_SCALE * 1.001} onClick={() => canvas.current?.zoomStep(-1)}>
				<MagnifyingGlassMinus size={15} />
			</IconButton>
			<input
				className="ws-zoom-value dz-zoom-input"
				value={text}
				aria-label="Zoom level"
				data-tip="Zoom level"
				data-tip-desc="Type a percentage and press Enter. ↑ ↓ zoom in and out."
				inputMode="decimal"
				onFocus={(event) => {
					focused.current = true;
					setText(String(percent));
					const input = event.currentTarget;
					// Only while still focused: select() would pull the focus back after a quick Enter.
					window.requestAnimationFrame(() => document.activeElement === input && input.select());
				}}
				onBlur={() => {
					focused.current = false;
					setText(`${Math.round((store.scale() / PX_PER_MM) * 100)}%`);
				}}
				onChange={(event) => setText(event.target.value)}
				onKeyDown={(event) => {
					if (event.key === "Enter") {
						apply();
						event.currentTarget.blur();
					} else if (event.key === "Escape") {
						event.stopPropagation();
						event.currentTarget.blur();
					} else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
						event.preventDefault();
						canvas.current?.zoomStep(event.key === "ArrowUp" ? 1 : -1);
						window.requestAnimationFrame(() => setText(String(Math.round((store.scale() / PX_PER_MM) * 100))));
					}
				}}
			/>
			<IconButton size="sm" label="Zoom in" data-tip-key="Ctrl+=" disabled={scale >= MAX_SCALE * 0.999} onClick={() => canvas.current?.zoomStep(1)}>
				<MagnifyingGlassPlus size={15} />
			</IconButton>
			<span className="dz-options-sep" aria-hidden />
			<IconButton size="sm" label="Fit the page" data-tip-key="Ctrl+0" onClick={() => canvas.current?.fit()}>
				<CornersOut size={15} />
			</IconButton>
			<button type="button" className="dz-zoom-actual" onClick={() => canvas.current?.actual()} aria-label="Actual size" data-tip="Actual size (100%)" data-tip-key="Shift+0" data-tip-desc="One millimetre on paper is one millimetre on screen (96 dpi).">
				100%
			</button>
		</span>
	);
}

export function StatusBar({ store, canvas, idle, hint }: { store: ViewStore; canvas: React.RefObject<CanvasApi>; idle: string; hint: string }) {
	return (
		<div className="ws-status dz-status-bar">
			<CursorReadout store={store} idle={idle} />
			<span className="ws-status-hint">{hint}</span>
			<ZoomControls store={store} canvas={canvas} />
		</div>
	);
}
