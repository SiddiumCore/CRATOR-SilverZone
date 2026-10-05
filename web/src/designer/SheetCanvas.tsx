import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Design, DesignElement, DesignSchema, ElementType, LayoutElement, Rect4 } from "../api/design";
import { Spinner } from "../ui";
import { snapRect } from "../ui/workspace";
import { nextZoomLevel, wheelZoomFactor } from "../lib/zoom";
import { DRAG_MIME } from "./catalog";
import {
	areaFor,
	bool,
	contactsOf,
	contains,
	endpointLimits,
	fmt,
	handlesFor,
	intersects,
	isLocked,
	limitQr,
	limitResize,
	markerAreas,
	moveLimits,
	num,
	PX_PER_MM,
	readsMarks,
	resizeGeometry,
	resizeQr,
	shiftedBounds,
	slideInto,
	snapValue,
	sourceLabel,
	sourceOf,
	TITLE_OFFSET,
	touchingContacts,
	translationBetween,
	unionRect,
	type Area,
	type Contact,
	type GuideLine,
	type Handle,
	type Limits,
} from "./model";
import { ElementArt, MarkerArt, type CodeInfo } from "./SheetArt";
import type { LayoutState } from "./useSheetLayout";

export type CanvasApi = {
	visibleRect: () => Rect4;
	fit: () => void;
	/** One preset zoom level in (1) or out (-1), around the centre of the view (lib/zoom.ts). */
	zoomStep: (direction: 1 | -1) => void;
	/** 100 %: one millimetre on paper is one millimetre on a 96 dpi screen. */
	actual: () => void;
	/** Zoom to a percentage, keeping the centre of the view in place. */
	zoomTo: (percent: number) => void;
	/** Scroll a rectangle into view (no zoom change when it already shows). */
	reveal: (rect: Rect4) => void;
	/** Zoom so a rectangle fills the view (double-click in Layers). */
	focusRect: (rect: Rect4) => void;
	/** Briefly highlight the marker-area edges or squares something was stopped at (arrow keys, typed values). */
	flashContacts: (contacts: Contact[]) => void;
};

type Props = {
	design: Design;
	schema: DesignSchema;
	layoutState: LayoutState;
	page: { width: number; height: number };
	selection: string[];
	hoverId: string | null;
	issues: Map<string, { errors: unknown[]; warnings: unknown[] }>;
	/** Margin, marker frame and keep-out squares. */
	showGuides: boolean;
	/** Elements hidden while editing (still saved and printed). */
	hidden: Set<string>;
	/** Smart guides: snap to other elements, the margin and the marker frame while moving and resizing. */
	snap: boolean;
	exact: boolean;
	exactUrl: string | null;
	exactLoading: boolean;
	onExitExact: () => void;
	onSelect: (ids: string[]) => void;
	onMoveCommit: (ids: string[], dx: number, dy: number) => void;
	onGeometryLive: (id: string, patch: Partial<DesignElement>) => void;
	onGeometryCommit: () => void;
	onDropNew: (type: ElementType, point: [number, number]) => void;
	onOpenElement: (id: string) => void;
	/** The view scale in screen px per mm, whenever it changes. */
	onScale?: (scale: number) => void;
	/** Pointer position on the paper in mm (null when the pointer leaves). */
	onCursor?: (point: [number, number] | null) => void;
	emptyHint?: React.ReactNode;
};

type View = { scale: number; x: number; y: number };

type MoveItem = { rect: Rect4; reads: boolean };

type Interaction =
	| { mode: "pan"; sx: number; sy: number; ox: number; oy: number; moved: boolean }
	| {
			mode: "move";
			ids: string[];
			start: [number, number];
			startBounds: Rect4;
			others: Rect4[];
			moved: boolean;
			narrowTo: string | null;
			/** What may move where, worked out once at the press (no layout round-trips while dragging). */
			items: MoveItem[];
			limits: Limits;
			/** The last allowed offset: a blocked drag slides from here along the edge. */
			last: [number, number];
			reads: boolean;
	  }
	| {
			mode: "resize";
			id: string;
			type: ElementType;
			handle: Handle;
			start: [number, number];
			geom: Record<string, number>;
			title: boolean;
			bounds: Rect4 | null;
			others: Rect4[];
			/** Where the element may be: the frame for what the scanner reads, else the markers' outer edges. */
			area: Area;
			/** A line end: where it may go while the other end stays, and where it was last allowed. */
			end: { limits: Limits; last: [number, number] } | null;
	  }
	| { mode: "marquee"; start: [number, number]; base: string[] };

/** The allowed area shaded during a move or resize, and the edges or squares it is pressed against. */
type Fence = { area: Area | null; contacts: Contact[] };

export const MIN_SCALE = 0.6;
export const MAX_SCALE = 40;
const HIT_PX = 5;
const SNAP_PX = 6;

function distanceToSegment(px: number, py: number, x1: number, y1: number, x2: number, y2: number): number {
	const dx = x2 - x1;
	const dy = y2 - y1;
	const length = dx * dx + dy * dy;
	const t = length ? Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / length)) : 0;
	return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

const round3 = (value: number) => Number(value.toFixed(3));

/** Small padlock drawn at a locked element's corner (constant screen size). */
function LockBadge({ x, y, unit }: { x: number; y: number; unit: number }) {
	return (
		<g className="dz-lock-badge" transform={`translate(${x} ${y}) scale(${unit})`}>
			<rect x={-7} y={-7} width={14} height={14} rx={4} />
			<path d="M-2.6 -0.4V-1.9A2.6 2.6 0 0 1 2.6 -1.9V-0.4" />
			<rect className="body" x={-3.8} y={-0.6} width={7.6} height={5.2} rx={1.1} />
		</g>
	);
}

export const SheetCanvas = forwardRef<CanvasApi, Props>(function SheetCanvas(props, ref) {
	const { design, schema, layoutState, page, selection, hoverId, issues, showGuides, hidden, exact, exactUrl, exactLoading, onScale, onCursor } = props;
	const containerRef = useRef<HTMLDivElement>(null);
	const [size, setSize] = useState({ width: 0, height: 0 });
	const [view, setViewState] = useState<View>({ scale: 2, x: 0, y: 0 });
	const viewRef = useRef(view);
	const setView = useCallback((next: View | ((current: View) => View)) => {
		setViewState((current) => {
			const value = typeof next === "function" ? next(current) : next;
			viewRef.current = value;
			return value;
		});
	}, []);
	const [spaceDown, setSpaceDown] = useState(false);
	const [drag, setDragState] = useState<{ ids: string[]; dx: number; dy: number } | null>(null);
	const dragRef = useRef<typeof drag>(null);
	const setDrag = (value: typeof drag) => {
		dragRef.current = value;
		setDragState(value);
	};
	const [guides, setGuides] = useState<GuideLine[]>([]);
	const [marquee, setMarqueeState] = useState<Rect4 | null>(null);
	const marqueeRef = useRef<Rect4 | null>(null);
	const setMarquee = (value: Rect4 | null) => {
		marqueeRef.current = value;
		setMarqueeState(value);
	};
	const [live, setLive] = useState<{ rect: Rect4 | null; line: [number, number, number, number] | null; label: string } | null>(null);
	const [hover, setHover] = useState<string | null>(null);
	/** A locked element under the pointer with nothing pickable on top: shown so a pass-through click makes sense. */
	const [lockHover, setLockHover] = useState<string | null>(null);
	const [dropActive, setDropActive] = useState(false);
	const [fence, setFence] = useState<Fence | null>(null);
	const fenceTimer = useRef<number | undefined>(undefined);
	const interaction = useRef<Interaction | null>(null);
	const fittedFor = useRef<string>("");
	const cursorFrame = useRef<number | null>(null);
	const cursorPoint = useRef<[number, number] | null>(null);
	const layout = layoutState.layout;
	const elementsById = useMemo(() => new Map(design.elements.map((el) => [el.id, el])), [design.elements]);

	// ---------------------------------------------------------------- sizing

	useLayoutEffect(() => {
		const node = containerRef.current;
		if (!node) return;
		const observer = new ResizeObserver((entries) => {
			const rect = entries[0].contentRect;
			setSize({ width: Math.round(rect.width), height: Math.round(rect.height) });
		});
		observer.observe(node);
		return () => observer.disconnect();
	}, []);

	const clampScale = (scale: number) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));

	const fit = useCallback(() => {
		if (!size.width || !size.height) return;
		const pad = 40;
		const scale = clampScale(Math.min((size.width - pad * 2) / page.width, (size.height - pad * 2) / page.height));
		setView({ scale, x: (size.width - page.width * scale) / 2, y: Math.max(pad / 2, (size.height - page.height * scale) / 2) });
	}, [size.width, size.height, page.width, page.height, setView]);

	useEffect(() => {
		const key = `${page.width}x${page.height}`;
		if (!size.width || !size.height) return;
		if (fittedFor.current === key) return;
		fittedFor.current = key;
		fit();
	}, [fit, page.width, page.height, size.width, size.height]);

	const zoomAt = useCallback(
		(factor: number, cx: number, cy: number) => {
			setView((current) => {
				const scale = clampScale(current.scale * factor);
				const ratio = scale / current.scale;
				return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
			});
		},
		[setView],
	);

	const zoomStep = useCallback(
		(direction: 1 | -1) => {
			const current = viewRef.current.scale;
			const percent = nextZoomLevel((current / PX_PER_MM) * 100, direction, (MIN_SCALE / PX_PER_MM) * 100, (MAX_SCALE / PX_PER_MM) * 100);
			zoomAt(((percent / 100) * PX_PER_MM) / current, size.width / 2, size.height / 2);
		},
		[zoomAt, size.width, size.height],
	);

	const zoomTo = useCallback((percent: number) => zoomAt(((percent / 100) * PX_PER_MM) / viewRef.current.scale, size.width / 2, size.height / 2), [zoomAt, size.width, size.height]);

	const actual = useCallback(() => zoomTo(100), [zoomTo]);

	const visibleRect = useCallback((): Rect4 => {
		const v = viewRef.current;
		return [-v.x / v.scale, -v.y / v.scale, size.width / v.scale, size.height / v.scale];
	}, [size.width, size.height]);

	const reveal = useCallback(
		(rect: Rect4) => {
			const v = viewRef.current;
			const visible: Rect4 = [-v.x / v.scale, -v.y / v.scale, size.width / v.scale, size.height / v.scale];
			const inside = rect[0] >= visible[0] && rect[1] >= visible[1] && rect[0] + rect[2] <= visible[0] + visible[2] && rect[1] + rect[3] <= visible[1] + visible[3];
			if (inside) return;
			const cx = rect[0] + rect[2] / 2;
			const cy = rect[1] + rect[3] / 2;
			setView({ scale: v.scale, x: size.width / 2 - cx * v.scale, y: size.height / 2 - cy * v.scale });
		},
		[size.width, size.height, setView],
	);

	const focusRect = useCallback(
		(rect: Rect4) => {
			if (!size.width || !size.height) return;
			const pad = 64;
			const scale = clampScale(Math.min(PX_PER_MM * 4, (size.width - pad * 2) / Math.max(rect[2], 1), (size.height - pad * 2) / Math.max(rect[3], 1)));
			setView({ scale, x: size.width / 2 - (rect[0] + rect[2] / 2) * scale, y: size.height / 2 - (rect[1] + rect[3] / 2) * scale });
		},
		[size.width, size.height, setView],
	);

	const flashContacts = useCallback((contacts: Contact[]) => {
		window.clearTimeout(fenceTimer.current);
		if (!contacts.length || interaction.current) return;
		setFence({ area: null, contacts });
		fenceTimer.current = window.setTimeout(() => setFence(null), 900);
	}, []);

	useEffect(() => () => window.clearTimeout(fenceTimer.current), []);

	useImperativeHandle(ref, () => ({ visibleRect, fit, zoomStep, actual, zoomTo, reveal, focusRect, flashContacts }), [visibleRect, fit, zoomStep, actual, zoomTo, reveal, focusRect, flashContacts]);

	useEffect(() => onScale?.(view.scale), [view.scale, onScale]);

	// Wheel: Ctrl/pinch zooms at the cursor in proportion to the wheel (a notch is 10 %; lib/zoom.ts),
	// otherwise scroll pans (non-passive so the page never zooms).
	useEffect(() => {
		const node = containerRef.current;
		if (!node) return;
		const onWheel = (event: WheelEvent) => {
			event.preventDefault();
			const rect = node.getBoundingClientRect();
			if (event.ctrlKey || event.metaKey) {
				zoomAt(wheelZoomFactor(event), event.clientX - rect.left, event.clientY - rect.top);
				return;
			}
			const dx = event.shiftKey && !event.deltaX ? event.deltaY : event.deltaX;
			const dy = event.shiftKey && !event.deltaX ? 0 : event.deltaY;
			setView((current) => ({ ...current, x: current.x - dx, y: current.y - dy }));
		};
		node.addEventListener("wheel", onWheel, { passive: false });
		return () => node.removeEventListener("wheel", onWheel);
	}, [zoomAt, setView]);

	useEffect(() => {
		// Space held = pan, as in desktop graphics tools, even while a rail or
		// toolbar button has focus (its own Space activation is suppressed).
		const typing = (target: EventTarget | null) => Boolean((target as HTMLElement | null)?.closest?.("input, textarea, select, [contenteditable]"));
		const down = (event: KeyboardEvent) => {
			if (event.code !== "Space" || typing(event.target) || document.querySelector(".dialog-backdrop")) return;
			event.preventDefault();
			if (!event.repeat) setSpaceDown(true);
		};
		const up = (event: KeyboardEvent) => {
			if (event.code !== "Space") return;
			setSpaceDown(false);
			if (!typing(event.target) && (event.target as HTMLElement | null)?.closest?.("button")) event.preventDefault();
		};
		const blur = () => setSpaceDown(false);
		window.addEventListener("keydown", down);
		window.addEventListener("keyup", up);
		window.addEventListener("blur", blur);
		return () => {
			window.removeEventListener("keydown", down);
			window.removeEventListener("keyup", up);
			window.removeEventListener("blur", blur);
		};
	}, []);

	useEffect(() => () => void (cursorFrame.current !== null && window.cancelAnimationFrame(cursorFrame.current)), []);

	// ---------------------------------------------------------------- derived

	/** Optimistic translation of cached layout groups (design moved, layout not back yet). */
	const shifts = useMemo(() => {
		const map = new Map<string, [number, number]>();
		const source = layoutState.source;
		if (!source) return map;
		const before = new Map(source.elements.map((el) => [el.id, el]));
		for (const el of design.elements) {
			const rendered = before.get(el.id);
			if (!rendered) continue;
			const shift = translationBetween(el, rendered, schema);
			if (shift && (shift[0] || shift[1])) map.set(el.id, shift);
		}
		return map;
	}, [design.elements, layoutState.source, schema]);

	/** Drawn elements: everything in the layout except what is hidden while editing. */
	const visible = useMemo(() => (layout ? layout.elements.filter((el) => elementsById.has(el.id) && !hidden.has(el.id)) : []), [layout, elementsById, hidden]);
	/** Elements the pointer can pick: locked ones let clicks pass through to what is beneath. */
	const pickable = useMemo(() => visible.filter((el) => !isLocked(elementsById.get(el.id))), [visible, elementsById]);

	const codes = useMemo(() => {
		const map = new Map<string, CodeInfo>();
		for (const el of design.elements) {
			if (el.type !== "barcode" && el.type !== "qr") continue;
			map.set(el.id, {
				kind: el.type,
				label: sourceLabel(sourceOf(el, schema)),
				humanReadable: el.type === "barcode" ? bool(el, schema, "humanReadable") : false,
				quiet: num(el, schema, "quiet", 3),
			});
		}
		return map;
	}, [design.elements, schema]);

	const boundsOf = useCallback(
		(el: LayoutElement): Rect4 => {
			let rect = shiftedBounds(el, shifts.get(el.id));
			if (drag && drag.ids.includes(el.id)) rect = [rect[0] + drag.dx, rect[1] + drag.dy, rect[2], rect[3]];
			return rect;
		},
		[shifts, drag],
	);

	const margin = Number(design.page.margin) || 0;
	/** The marker frame, the markers' outer edges and the clear squares (elements are kept inside, off the squares). */
	const areas = useMemo(() => markerAreas(design, page, schema.markerClearance ?? 3), [design.markers, page, schema.markerClearance]); // eslint-disable-line react-hooks/exhaustive-deps

	/**
	 * Smart-guide targets: visible elements other than `exclude` (locked ones
	 * included), the margin and the edges an element may go up to (the frame
	 * 0.5 mm in for what the scanner reads; otherwise the markers' outer edges and the frame).
	 */
	const snapTargets = (exclude: Set<string>, reads: boolean): Rect4[] => {
		const rects = visible.filter((el) => !exclude.has(el.id)).map((el) => shiftedBounds(el, shifts.get(el.id)));
		if (margin > 0) rects.push([margin, margin, page.width - margin * 2, page.height - margin * 2]);
		const area = areaFor(areas, reads);
		rects.push([area.x0, area.y0, area.x1 - area.x0, area.y1 - area.y0]);
		if (!reads && layout) rects.push([layout.frame[0], layout.frame[1], layout.frame[2] - layout.frame[0], layout.frame[3] - layout.frame[1]]);
		return rects;
	};

	const toMm = useCallback((clientX: number, clientY: number): [number, number] => {
		const rect = containerRef.current!.getBoundingClientRect();
		const v = viewRef.current;
		return [(clientX - rect.left - v.x) / v.scale, (clientY - rect.top - v.y) / v.scale];
	}, []);

	const hitTest = useCallback(
		(point: [number, number]): string | null => {
			const tolerance = HIT_PX / viewRef.current.scale;
			let best: { id: string; area: number } | null = null;
			for (let index = pickable.length - 1; index >= 0; index -= 1) {
				const el = pickable[index];
				const bounds = shiftedBounds(el, shifts.get(el.id));
				if (!contains(bounds, point[0], point[1], tolerance)) continue;
				if (el.type === "line") {
					const shape = el.shapes.find((item) => item.t === "line");
					if (shape && shape.t === "line") {
						const [sx, sy] = shifts.get(el.id) ?? [0, 0];
						if (distanceToSegment(point[0], point[1], shape.x1 + sx, shape.y1 + sy, shape.x2 + sx, shape.y2 + sy) > tolerance + shape.lw) continue;
					}
				}
				const area = Math.max(bounds[2], 0.5) * Math.max(bounds[3], 0.5);
				if (!best || area < best.area - 1e-6) best = { id: el.id, area };
			}
			return best?.id ?? null;
		},
		[pickable, shifts],
	);

	/** Topmost (smallest) locked element at a point. */
	const lockedAt = (point: [number, number]): string | null => {
		let best: { id: string; area: number } | null = null;
		for (const el of visible) {
			if (!isLocked(elementsById.get(el.id))) continue;
			const bounds = shiftedBounds(el, shifts.get(el.id));
			if (!contains(bounds, point[0], point[1])) continue;
			const area = bounds[2] * bounds[3];
			if (!best || area < best.area) best = { id: el.id, area };
		}
		return best?.id ?? null;
	};

	const reportCursor = (point: [number, number] | null) => {
		if (!onCursor) return;
		cursorPoint.current = point;
		if (cursorFrame.current !== null) return;
		cursorFrame.current = window.requestAnimationFrame(() => {
			cursorFrame.current = null;
			onCursor(cursorPoint.current);
		});
	};

	// ---------------------------------------------------------------- pointer

	const geometryOf = (el: DesignElement): Record<string, number> => {
		if (el.type === "line") return { x: el.x, y: el.y, x2: num(el, schema, "x2", el.x + 60), y2: num(el, schema, "y2", el.y), lw: num(el, schema, "width", 0.3) };
		if (el.type === "qr") return { x: el.x, y: el.y, size: num(el, schema, "size", 20), quiet: num(el, schema, "quiet", 2.5) };
		return { x: el.x, y: el.y, w: num(el, schema, "w", 40), h: num(el, schema, "h", 10) };
	};

	const onPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
		if ((event.target as HTMLElement).closest(".dz-overlay-ui")) return;
		const container = containerRef.current;
		if (!container) return;
		container.setPointerCapture(event.pointerId);
		container.focus({ preventScroll: true });
		window.clearTimeout(fenceTimer.current);
		if (fence) setFence(null);
		const v = viewRef.current;
		if (event.button === 1 || spaceDown || exact) {
			event.preventDefault();
			interaction.current = { mode: "pan", sx: event.clientX, sy: event.clientY, ox: v.x, oy: v.y, moved: false };
			return;
		}
		if (event.button !== 0) return;
		const point = toMm(event.clientX, event.clientY);
		const handle = (event.target as Element).closest("[data-handle]")?.getAttribute("data-handle") as Handle | null;
		if (handle && selection.length === 1) {
			const el = elementsById.get(selection[0]);
			if (el && !isLocked(el) && !hidden.has(el.id)) {
				const layoutEl = visible.find((item) => item.id === el.id);
				const reads = readsMarks(layoutEl);
				const area = areaFor(areas, reads);
				const geom = geometryOf(el);
				let end: { limits: Limits; last: [number, number] } | null = null;
				if (el.type === "line") {
					const first = handle === "p1";
					end = { limits: endpointLimits(first ? [geom.x2, geom.y2] : [geom.x, geom.y], geom.lw / 2, area, areas.keepOut), last: first ? [geom.x, geom.y] : [geom.x2, geom.y2] };
				}
				interaction.current = {
					mode: "resize",
					id: el.id,
					type: el.type,
					handle,
					start: point,
					geom,
					title: Boolean((el.title ?? "").trim()),
					bounds: layoutEl ? shiftedBounds(layoutEl, shifts.get(el.id)) : null,
					others: snapTargets(new Set([el.id]), reads),
					area,
					end,
				};
				return;
			}
		}
		// Shift or Ctrl at the click adds or removes; Ctrl held during a drag moves freely.
		const additive = event.shiftKey || event.ctrlKey || event.metaKey;
		const hit = hitTest(point);
		if (hit) {
			let ids = selection;
			let narrowTo: string | null = null;
			if (additive) {
				ids = selection.includes(hit) ? selection.filter((id) => id !== hit) : [...selection, hit];
				props.onSelect(ids);
				if (!ids.includes(hit)) return;
			} else if (!selection.includes(hit)) {
				ids = [hit];
				props.onSelect(ids);
			} else if (selection.length > 1) {
				narrowTo = hit;
			}
			// Locked elements in the selection stay where they are.
			const movers = ids.filter((id) => !isLocked(elementsById.get(id)));
			const moving = new Set(movers);
			const hitEl = visible.find((item) => item.id === hit);
			if (!hitEl) return;
			const group = unionRect(visible.filter((item) => moving.has(item.id)).map((item) => shiftedBounds(item, shifts.get(item.id)))) ?? hitEl.bounds;
			// Every mover, hidden ones included (they move with the selection).
			const items: MoveItem[] = (layout?.elements ?? []).filter((item) => moving.has(item.id)).map((item) => ({ rect: shiftedBounds(item, shifts.get(item.id)), reads: readsMarks(item) }));
			const reads = items.some((item) => item.reads);
			interaction.current = { mode: "move", ids: movers, start: point, startBounds: group, others: snapTargets(moving, reads), moved: false, narrowTo, items, limits: moveLimits(items, areas), last: [0, 0], reads };
			return;
		}
		interaction.current = { mode: "marquee", start: point, base: additive ? selection : [] };
		if (!additive && selection.length) props.onSelect([]);
	};

	const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
		const state = interaction.current;
		const v = viewRef.current;
		if (state?.mode !== "pan") reportCursor(toMm(event.clientX, event.clientY));
		if (!state) {
			if (exact || spaceDown) return;
			const point = toMm(event.clientX, event.clientY);
			const id = hitTest(point);
			if (id !== hover) setHover(id);
			const locked = id ? null : lockedAt(point);
			if (locked !== lockHover) setLockHover(locked);
			return;
		}
		if (state.mode === "pan") {
			const dx = event.clientX - state.sx;
			const dy = event.clientY - state.sy;
			if (Math.abs(dx) + Math.abs(dy) > 2) state.moved = true;
			setView((current) => ({ ...current, x: state.ox + dx, y: state.oy + dy }));
			return;
		}
		const point = toMm(event.clientX, event.clientY);
		const free = event.ctrlKey || event.metaKey || event.altKey;
		const smart = props.snap && !free;
		const threshold = SNAP_PX / v.scale;
		const pageSize: [number, number] = [page.width, page.height];
		if (state.mode === "move") {
			let dx = point[0] - state.start[0];
			let dy = point[1] - state.start[1];
			if (!state.moved && Math.hypot(dx * v.scale, dy * v.scale) < 3) return;
			state.moved = true;
			// Shift keeps the move horizontal or vertical.
			const lockY = event.shiftKey && Math.abs(dx) > Math.abs(dy);
			const lockX = event.shiftKey && !lockY;
			if (lockY) dy = 0;
			if (lockX) dx = 0;
			let found: GuideLine[] = [];
			if (free) {
				dx = Number(dx.toFixed(2));
				dy = Number(dy.toFixed(2));
			} else {
				const [bx, by, bw, bh] = state.startBounds;
				let snappedX = false;
				let snappedY = false;
				if (smart) {
					const result = snapRect([bx + dx, by + dy, bw, bh], state.others, pageSize, threshold, { x: lockX ? [] : [0, 0.5, 1], y: lockY ? [] : [0, 0.5, 1] });
					snappedX = result.guides.some((guide) => guide.axis === "x");
					snappedY = result.guides.some((guide) => guide.axis === "y");
					dx += result.dx;
					dy += result.dy;
					found = result.guides;
				}
				// No guide close by: keep to the 0.5 mm grid.
				if (!snappedX && !lockX) dx = snapValue(bx + dx) - bx;
				if (!snappedY && !lockY) dy = snapValue(by + dy) - by;
			}
			// Hard limit: inside the corner markers' area and off their clear squares; a blocked move slides along the edge.
			const wanted: [number, number] = [dx, dy];
			const [cx, cy] = slideInto(state.limits, wanted, state.last, lockY ? "x" : lockX ? "y" : undefined);
			state.last = [cx, cy];
			if (Math.abs(cx - dx) > 1e-6) found = found.filter((guide) => guide.axis !== "x");
			if (Math.abs(cy - dy) > 1e-6) found = found.filter((guide) => guide.axis !== "y");
			dx = cx;
			dy = cy;
			setDrag({ ids: state.ids, dx, dy });
			setGuides(found);
			setFence({ area: areaFor(areas, state.reads), contacts: contactsOf(state.limits, state.items, areas, [cx, cy], wanted) });
			const [bx, by] = state.startBounds;
			setLive({ rect: null, line: null, label: `X ${fmt(bx + dx)}  Y ${fmt(by + dy)} mm` });
			return;
		}
		if (state.mode === "resize") {
			const dx = point[0] - state.start[0];
			const dy = point[1] - state.start[1];
			const off = state.title ? TITLE_OFFSET : 0;
			let found: GuideLine[] = [];
			if (state.type === "line") {
				let { x, y, x2, y2 } = state.geom;
				const first = state.handle === "p1";
				const raw: [number, number] = first ? [state.geom.x + dx, state.geom.y + dy] : [state.geom.x2 + dx, state.geom.y2 + dy];
				const other: [number, number] = first ? [x2, y2] : [x, y];
				const s = (value: number) => (free ? Number(value.toFixed(2)) : snapValue(value));
				let px = s(raw[0]);
				let py = s(raw[1]);
				let straight: "x" | "y" | null = null;
				if (event.shiftKey) {
					if (Math.abs(px - other[0]) > Math.abs(py - other[1])) {
						py = other[1];
						straight = "y";
					} else {
						px = other[0];
						straight = "x";
					}
				}
				if (smart) {
					const result = snapRect([raw[0], raw[1], 0, 0], state.others, pageSize, threshold, { x: straight === "x" ? [] : [0], y: straight === "y" ? [] : [0] });
					for (const guide of result.guides) {
						if (guide.axis === "x") px = round3(raw[0] + result.dx);
						else py = round3(raw[1] + result.dy);
					}
					found = result.guides;
				}
				// The line's bounds stay inside the markers' outer edges and off their clear squares.
				let contacts: Contact[] = [];
				if (state.end) {
					const [lx, ly] = slideInto(state.end.limits, [px, py], state.end.last, straight === "y" ? "x" : straight === "x" ? "y" : undefined);
					if (Math.abs(lx - px) > 1e-6) found = found.filter((guide) => guide.axis !== "x");
					if (Math.abs(ly - py) > 1e-6) found = found.filter((guide) => guide.axis !== "y");
					if (Math.abs(lx - px) > 1e-6 || Math.abs(ly - py) > 1e-6) {
						const half = state.geom.lw / 2;
						contacts = touchingContacts([Math.min(lx, other[0]) - half, Math.min(ly, other[1]) - half, Math.abs(lx - other[0]) + half * 2, Math.abs(ly - other[1]) + half * 2], state.area, areas.keepOut);
					}
					state.end.last = [lx, ly];
					[px, py] = [round3(lx), round3(ly)];
				}
				if (first) [x, y] = [px, py];
				else [x2, y2] = [px, py];
				props.onGeometryLive(state.id, { x, y, x2, y2 });
				setLive({ rect: null, line: [x, y, x2, y2], label: `${fmt(Math.hypot(x2 - x, y2 - y))} mm` });
				setFence({ area: state.area, contacts });
			} else if (state.type === "qr") {
				const start = { x: state.geom.x, y: state.geom.y, size: state.geom.size };
				const asked = resizeQr(start, state.handle, dx, dy, !free);
				const next = state.bounds ? limitQr(start, state.geom.quiet, state.bounds, state.handle, asked, state.area, areas.keepOut) : asked;
				const outer = next.size + state.geom.quiet * 2;
				props.onGeometryLive(state.id, next);
				setLive({ rect: [next.x, next.y, outer, outer + off], line: null, label: `${fmt(next.size)} mm` });
				let contacts: Contact[] = [];
				if (state.bounds && Math.abs(next.size - asked.size) > 1e-6) {
					const titled = state.bounds[2] - (start.size + state.geom.quiet * 2) > 0.01;
					contacts = touchingContacts([next.x + state.bounds[0] - start.x, next.y + state.bounds[1] - start.y, titled ? Math.max(outer, state.bounds[2]) : outer, outer + off], state.area, areas.keepOut);
				}
				setFence({ area: state.area, contacts });
			} else {
				const start = { x: state.geom.x, y: state.geom.y, w: state.geom.w, h: state.geom.h };
				const next = resizeGeometry(start, state.handle, dx, dy, !free);
				if (smart && state.bounds) {
					// The bounds can be larger than x/y/w/h (heading band): snap the edges as drawn.
					const [bx, by, bw, bh] = state.bounds;
					const ox = bx - start.x;
					const oy = by - start.y;
					const ew = bw - start.w;
					const eh = bh - start.h;
					const h = state.handle;
					const north = h.includes("n");
					const result = snapRect([next.x + ox, next.y + oy, next.w + ew, next.h + eh], state.others, pageSize, threshold, {
						x: h.includes("w") ? [0] : h.includes("e") ? [1] : [],
						y: north ? [0] : h.includes("s") ? [1] : [],
					});
					const candidate = { ...next };
					if (result.dx) {
						if (h.includes("e")) candidate.w += result.dx;
						else {
							candidate.x += result.dx;
							candidate.w -= result.dx;
						}
					}
					if (result.dy) {
						if (north) {
							candidate.y += result.dy;
							candidate.h -= result.dy;
						} else candidate.h += result.dy;
					}
					if (candidate.w >= 2 && candidate.h >= 2) {
						Object.assign(next, { x: round3(candidate.x), y: round3(candidate.y), w: round3(candidate.w), h: round3(candidate.h) });
						found = result.guides;
					}
				}
				// The dragged edges stop at the edge of the allowed area and at the markers' clear squares.
				let contacts: Contact[] = [];
				if (state.bounds) {
					const limited = limitResize(start, state.bounds, state.handle, next, state.area, areas.keepOut);
					const stoppedX = Math.abs(limited.x - next.x) > 1e-6 || Math.abs(limited.w - next.w) > 1e-6;
					const stoppedY = Math.abs(limited.y - next.y) > 1e-6 || Math.abs(limited.h - next.h) > 1e-6;
					if (stoppedX) found = found.filter((guide) => guide.axis !== "x");
					if (stoppedY) found = found.filter((guide) => guide.axis !== "y");
					if (stoppedX || stoppedY) {
						const [bx, by, bw, bh] = state.bounds;
						const titled = bw - start.w > 0.01;
						contacts = touchingContacts([limited.x + bx - start.x, limited.y + by - start.y, titled ? Math.max(limited.w, bw) : limited.w + bw - start.w, limited.h + bh - start.h], state.area, areas.keepOut);
					}
					Object.assign(next, limited);
				}
				props.onGeometryLive(state.id, next);
				setLive({ rect: [next.x, next.y, next.w, next.h + off], line: null, label: `${fmt(next.w)} × ${fmt(next.h)} mm` });
				setFence({ area: state.area, contacts });
			}
			setGuides(found);
			return;
		}
		if (state.mode === "marquee") {
			const x0 = Math.min(state.start[0], point[0]);
			const y0 = Math.min(state.start[1], point[1]);
			const rect: Rect4 = [x0, y0, Math.abs(point[0] - state.start[0]), Math.abs(point[1] - state.start[1])];
			if (rect[2] * v.scale < 3 && rect[3] * v.scale < 3) return;
			setMarquee(rect);
		}
	};

	const onPointerUp = (event: React.PointerEvent<HTMLDivElement>) => {
		const state = interaction.current;
		interaction.current = null;
		containerRef.current?.releasePointerCapture?.(event.pointerId);
		setGuides([]);
		if (state?.mode === "move" || state?.mode === "resize") setFence(null);
		if (!state) return;
		if (state.mode === "move") {
			const moved = dragRef.current;
			if (state.moved && moved && (moved.dx || moved.dy)) props.onMoveCommit(state.ids, moved.dx, moved.dy);
			else if (!state.moved && state.narrowTo) props.onSelect([state.narrowTo]);
			setDrag(null);
			setLive(null);
		} else if (state.mode === "resize") {
			props.onGeometryCommit();
			setLive(null);
		} else if (state.mode === "marquee") {
			const area = marqueeRef.current;
			if (area) {
				const ids = pickable.filter((el) => intersects(shiftedBounds(el, shifts.get(el.id)), area, 0)).map((el) => el.id);
				props.onSelect(Array.from(new Set([...state.base, ...ids])));
			}
			setMarquee(null);
		}
	};

	const onDoubleClick = (event: React.MouseEvent) => {
		if (exact) return;
		const hit = hitTest(toMm(event.clientX, event.clientY));
		if (hit) props.onOpenElement(hit);
	};

	// ---------------------------------------------------------------- drop

	const onDragOver = (event: React.DragEvent) => {
		if (!event.dataTransfer.types.includes(DRAG_MIME) || exact) return;
		event.preventDefault();
		event.dataTransfer.dropEffect = "copy";
		if (!dropActive) setDropActive(true);
		reportCursor(toMm(event.clientX, event.clientY));
	};
	const onDrop = (event: React.DragEvent) => {
		setDropActive(false);
		const type = event.dataTransfer.getData(DRAG_MIME) as ElementType;
		if (!type || exact) return;
		event.preventDefault();
		props.onDropNew(type, toMm(event.clientX, event.clientY));
	};

	// ---------------------------------------------------------------- render

	const s = view.scale;
	const px = (value: number) => value / s;
	const selectedEls = visible.filter((el) => selection.includes(el.id));
	const single = selection.length === 1 ? elementsById.get(selection[0]) : undefined;
	const singleLocked = isLocked(single);
	const singleLayout = single ? visible.find((el) => el.id === single.id) : undefined;
	const handles = single && singleLayout && !singleLocked && !exact ? handlesFor(single.type) : [];
	const selectionBox = live?.rect ?? (selectedEls.length ? unionRect(selectedEls.map(boundsOf)) : null);
	const hoverKey = hoverId ?? hover;
	const hoverTarget = hoverKey && !selection.includes(hoverKey) && !isLocked(elementsById.get(hoverKey)) ? visible.find((el) => el.id === hoverKey) : undefined;
	const marqueeHits = marquee ? pickable.filter((el) => intersects(shiftedBounds(el, shifts.get(el.id)), marquee, 0)) : [];
	// Padlocks only where they help: locked elements that are selected, hovered in Layers, or under the pointer.
	const lockedShown = visible.filter((el) => isLocked(elementsById.get(el.id)) && (selection.includes(el.id) || el.id === hoverId || (el.id === lockHover && !interaction.current)));
	const keepOut = areas.keepOut;
	/** Paper outside an area, as one even-odd path (the page with the area cut out). */
	const outside = (area: Area) => `M0 0H${page.width}V${page.height}H0Z M${area.x0} ${area.y0}V${area.y1}H${area.x1}V${area.y0}Z`;
	const activeArea = fence?.area ?? null;
	const cursor = interaction.current?.mode === "pan" || spaceDown ? (interaction.current ? "grabbing" : "grab") : exact ? "grab" : hover ? "move" : "default";

	const labelPos = (() => {
		if (!live) return null;
		const rect = live.rect ?? (live.line ? ([Math.min(live.line[0], live.line[2]), Math.min(live.line[1], live.line[3]), 0, 0] as Rect4) : selectionBox);
		if (!rect) return null;
		return { left: view.x + rect[0] * s, top: view.y + rect[1] * s - 30 };
	})();

	const lineHandles = (() => {
		if (!single || single.type !== "line" || !singleLayout) return null;
		const shift = shifts.get(single.id) ?? [0, 0];
		const shape = singleLayout.shapes.find((item) => item.t === "line");
		const geom = live?.line ?? (shape && shape.t === "line" ? [shape.x1 + shift[0], shape.y1 + shift[1], shape.x2 + shift[0], shape.y2 + shift[1]] : null);
		if (!geom) return null;
		const [dx, dy] = drag && drag.ids.includes(single.id) ? [drag.dx, drag.dy] : [0, 0];
		return [geom[0] + dx, geom[1] + dy, geom[2] + dx, geom[3] + dy] as [number, number, number, number];
	})();

	return (
		<div className="dz-stage">
			<div
				ref={containerRef}
				className={`dz-canvas ${dropActive ? "drop-active" : ""}`}
				tabIndex={-1}
				style={{ cursor }}
				onPointerDown={onPointerDown}
				onPointerMove={onPointerMove}
				onPointerUp={onPointerUp}
				onPointerCancel={onPointerUp}
				onPointerLeave={() => {
					if (interaction.current) return;
					if (hover) setHover(null);
					if (lockHover) setLockHover(null);
					reportCursor(null);
				}}
				onDoubleClick={onDoubleClick}
				onDragOver={onDragOver}
				onDragLeave={(event) => {
					if (event.currentTarget !== event.target) return;
					setDropActive(false);
					reportCursor(null);
				}}
				onDrop={onDrop}
				aria-label="Sheet canvas"
				role="application"
			>
				<div className="dz-paper-shadow" style={{ transform: `translate(${view.x}px, ${view.y}px)`, width: page.width * s, height: page.height * s }} />
				<svg className="dz-svg" width={size.width} height={size.height} aria-hidden>
					<g transform={`translate(${view.x} ${view.y}) scale(${s})`}>
						<rect x={0} y={0} width={page.width} height={page.height} fill="#fff" />
						{exact ? (
							exactUrl && <image href={exactUrl} x={0} y={0} width={page.width} height={page.height} preserveAspectRatio="none" />
						) : (
							<>
								{/* Nothing may sit outside the markers' outer edges; while moving, the area for what moves is shown. */}
								{activeArea ? <path className="dz-fence active" d={outside(activeArea)} fillRule="evenodd" /> : showGuides && layout && <path className="dz-fence" d={outside(areas.outer)} fillRule="evenodd" />}
								{showGuides && layout && (
									<g className="dz-guides">
										{margin > 0 && <rect className="dz-guide-margin" x={margin} y={margin} width={page.width - margin * 2} height={page.height - margin * 2} strokeWidth={px(1)} strokeDasharray={`${px(2)} ${px(3)}`} />}
										<rect className="dz-guide-frame" x={layout.frame[0]} y={layout.frame[1]} width={layout.frame[2] - layout.frame[0]} height={layout.frame[3] - layout.frame[1]} strokeWidth={px(1)} strokeDasharray={`${px(5)} ${px(4)}`} />
										{keepOut.map((rect, index) => (
											<rect key={index} className="dz-guide-keepout" x={rect[0]} y={rect[1]} width={rect[2]} height={rect[3]} rx={px(3)} strokeWidth={px(1)} />
										))}
									</g>
								)}
								{layout?.markers.map((marker, index) => <MarkerArt key={index} cx={marker.cx} cy={marker.cy} size={marker.size} />)}
								{layout &&
									visible.map((el) => {
										const shift = shifts.get(el.id);
										const extra = drag && drag.ids.includes(el.id) ? [drag.dx, drag.dy] : null;
										const dx = (shift?.[0] ?? 0) + (extra?.[0] ?? 0);
										const dy = (shift?.[1] ?? 0) + (extra?.[1] ?? 0);
										return (
											<g key={el.id} data-el={el.id} transform={dx || dy ? `translate(${dx} ${dy})` : undefined} className={extra ? "dz-dragging" : undefined}>
												<ElementArt el={el} palette={layout.palette} code={codes.get(el.id)} />
											</g>
										);
									})}
							</>
						)}

						{!exact && (
							<g className="dz-ui">
								{visible.map((el) => {
									const entry = issues.get(el.id);
									if (!entry || (!entry.errors.length && !entry.warnings.length)) return null;
									const [x, y, w, h] = boundsOf(el);
									const error = entry.errors.length > 0;
									return (
										<g key={el.id} className={error ? "dz-issue error" : "dz-issue warning"}>
											{error && <rect x={x - px(3)} y={y - px(3)} width={w + px(6)} height={h + px(6)} rx={px(3)} strokeWidth={px(1.5)} strokeDasharray={`${px(4)} ${px(3)}`} />}
											<circle cx={x + w + px(3)} cy={y - px(3)} r={px(error ? 8 : 4.5)} />
											{error && (
												<text x={x + w + px(3)} y={y - px(3) + px(4)} fontSize={px(11)} textAnchor="middle">
													{entry.errors.length > 9 ? "9+" : entry.errors.length}
												</text>
											)}
										</g>
									);
								})}
								{hoverTarget && !interaction.current && (
									<rect className="dz-hover" x={boundsOf(hoverTarget)[0] - px(2)} y={boundsOf(hoverTarget)[1] - px(2)} width={boundsOf(hoverTarget)[2] + px(4)} height={boundsOf(hoverTarget)[3] + px(4)} rx={px(2)} strokeWidth={px(1)} />
								)}
								{marqueeHits.map((el) => {
									const [x, y, w, h] = shiftedBounds(el, shifts.get(el.id));
									return <rect key={el.id} className="dz-hover" x={x - px(2)} y={y - px(2)} width={w + px(4)} height={h + px(4)} rx={px(2)} strokeWidth={px(1)} />;
								})}
								{selection.length > 1 &&
									selectedEls.map((el) => {
										const [x, y, w, h] = boundsOf(el);
										return <rect key={el.id} className={`dz-selection-item ${isLocked(elementsById.get(el.id)) ? "locked" : ""}`} x={x - px(1.5)} y={y - px(1.5)} width={w + px(3)} height={h + px(3)} strokeWidth={px(1)} strokeDasharray={isLocked(elementsById.get(el.id)) ? `${px(2)} ${px(3)}` : undefined} />;
									})}
								{selectionBox && single?.type !== "line" && (
									<rect className={`dz-selection ${singleLocked ? "locked" : ""}`} x={selectionBox[0] - px(3)} y={selectionBox[1] - px(3)} width={selectionBox[2] + px(6)} height={selectionBox[3] + px(6)} strokeWidth={px(1.5)} strokeDasharray={singleLocked ? `${px(3)} ${px(3)}` : undefined} />
								)}
								{lineHandles && (
									<>
										<line className={`dz-selection-line ${singleLocked ? "locked" : ""}`} x1={lineHandles[0]} y1={lineHandles[1]} x2={lineHandles[2]} y2={lineHandles[3]} strokeWidth={px(1.5)} />
										{!singleLocked && (
											<>
												<circle data-handle="p1" className="dz-handle round" cx={lineHandles[0]} cy={lineHandles[1]} r={px(5)} strokeWidth={px(1.5)} />
												<circle data-handle="p2" className="dz-handle round" cx={lineHandles[2]} cy={lineHandles[3]} r={px(5)} strokeWidth={px(1.5)} />
											</>
										)}
									</>
								)}
								{selectionBox &&
									single?.type !== "line" &&
									!drag &&
									handles.map((handle) => {
										const [x, y, w, h] = [selectionBox[0] - px(3), selectionBox[1] - px(3), selectionBox[2] + px(6), selectionBox[3] + px(6)];
										const hx = handle.includes("w") ? x : handle.includes("e") ? x + w : x + w / 2;
										const hy = handle.includes("n") ? y : handle.includes("s") ? y + h : y + h / 2;
										const size = px(8);
										return <rect key={handle} data-handle={handle} className={`dz-handle h-${handle}`} x={hx - size / 2} y={hy - size / 2} width={size} height={size} rx={px(2)} strokeWidth={px(1.5)} />;
									})}
								{lockedShown.map((el) => {
									const [x, y, w, h] = boundsOf(el);
									return (
										<g key={`lock-${el.id}`}>
											{!selection.includes(el.id) && <rect className="dz-locked-hover" x={x - px(2)} y={y - px(2)} width={w + px(4)} height={h + px(4)} rx={px(2)} strokeWidth={px(1)} strokeDasharray={`${px(3)} ${px(3)}`} />}
											<LockBadge x={x + px(10)} y={y + px(10)} unit={px(1)} />
										</g>
									);
								})}
								{guides.map((guide, index) =>
									guide.axis === "x" ? (
										<line key={index} className="dz-snap" x1={guide.at} x2={guide.at} y1={guide.from - px(8)} y2={guide.to + px(8)} strokeWidth={px(1)} />
									) : (
										<line key={index} className="dz-snap" y1={guide.at} y2={guide.at} x1={guide.from - px(8)} x2={guide.to + px(8)} strokeWidth={px(1)} />
									),
								)}
								{fence?.contacts.map((contact, index) =>
									contact.kind === "zone" ? (
										<rect key={`z${index}`} className="dz-fence-zone" x={contact.rect[0]} y={contact.rect[1]} width={contact.rect[2]} height={contact.rect[3]} rx={px(3)} strokeWidth={px(1.5)} />
									) : contact.axis === "x" ? (
										<line key={`e${index}`} className="dz-fence-edge" x1={contact.at} x2={contact.at} y1={contact.from} y2={contact.to} strokeWidth={px(2.5)} />
									) : (
										<line key={`e${index}`} className="dz-fence-edge" y1={contact.at} y2={contact.at} x1={contact.from} x2={contact.to} strokeWidth={px(2.5)} />
									),
								)}
								{marquee && <rect className="dz-marquee" x={marquee[0]} y={marquee[1]} width={marquee[2]} height={marquee[3]} strokeWidth={px(1)} />}
							</g>
						)}
					</g>
				</svg>
			</div>

			{labelPos && live && (
				<div className="dz-live-label num" style={{ transform: `translate(${Math.max(8, labelPos.left)}px, ${Math.max(8, labelPos.top)}px)` }}>
					{live.label}
				</div>
			)}

			{!layout && layoutState.loading && (
				<div className="dz-canvas-loading">
					<Spinner size={20} />
				</div>
			)}

			{props.emptyHint && !exact && <div className="dz-empty-hint dz-overlay-ui">{props.emptyHint}</div>}

			{exact && (
				<div className="dz-banner dz-overlay-ui">
					{exactLoading ? <Spinner size={14} /> : <span className="dz-banner-dot" aria-hidden />}
					<span>Exact print preview{exactLoading ? " · rendering" : ""}</span>
					<button type="button" className="btn sm ghost" onClick={props.onExitExact}>
						Back to editing
					</button>
				</div>
			)}

			{!exact && layoutState.error && (
				<div className="dz-banner error dz-overlay-ui" role="alert">
					<span className="truncate">{layoutState.error}</span>
				</div>
			)}
		</div>
	);
});
