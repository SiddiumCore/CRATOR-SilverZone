import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from "react";
import { CornersOut, MagnifyingGlassMinus, MagnifyingGlassPlus, Ruler } from "@phosphor-icons/react";
import type { Design, DesignElement, DesignSchema, ElementType, LayoutElement, Rect4 } from "../api/design";
import { IconButton, Spinner } from "../ui";
import { DRAG_MIME } from "./catalog";
import {
	bool,
	contains,
	fmt,
	handlesFor,
	intersects,
	markerKeepOut,
	num,
	PX_PER_MM,
	resizeGeometry,
	resizeQr,
	shiftedBounds,
	smartSnap,
	snapValue,
	sourceLabel,
	sourceOf,
	TITLE_OFFSET,
	translationBetween,
	unionRect,
	type GuideLine,
	type Handle,
} from "./model";
import { ElementArt, MarkerArt, type CodeInfo } from "./SheetArt";
import type { LayoutState } from "./useSheetLayout";

export type CanvasApi = {
	visibleRect: () => Rect4;
	fit: () => void;
	zoomBy: (factor: number) => void;
	reveal: (rect: Rect4) => void;
};

type Props = {
	design: Design;
	schema: DesignSchema;
	layoutState: LayoutState;
	page: { width: number; height: number };
	selection: string[];
	hoverId: string | null;
	issues: Map<string, { errors: unknown[]; warnings: unknown[] }>;
	showGuides: boolean;
	onToggleGuides: () => void;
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
	emptyHint?: React.ReactNode;
};

type View = { scale: number; x: number; y: number };

type Interaction =
	| { mode: "pan"; sx: number; sy: number; ox: number; oy: number; moved: boolean; clearOnClick: boolean }
	| { mode: "move"; ids: string[]; start: [number, number]; startBounds: Rect4; others: Rect4[]; moved: boolean; narrowTo: string | null }
	| { mode: "resize"; id: string; type: ElementType; handle: Handle; start: [number, number]; geom: Record<string, number>; title: boolean }
	| { mode: "marquee"; start: [number, number]; base: string[] };

const MIN_SCALE = 0.6;
const MAX_SCALE = 40;
const HIT_PX = 5;

function distanceToSegment(px: number, py: number, x1: number, y1: number, x2: number, y2: number): number {
	const dx = x2 - x1;
	const dy = y2 - y1;
	const length = dx * dx + dy * dy;
	const t = length ? Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / length)) : 0;
	return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}

export const SheetCanvas = forwardRef<CanvasApi, Props>(function SheetCanvas(props, ref) {
	const { design, schema, layoutState, page, selection, hoverId, issues, showGuides, exact, exactUrl, exactLoading } = props;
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
	const [drag, setDragState] = useState<{ ids: string[]; dx: number; dy: number; guides: GuideLine[] } | null>(null);
	const dragRef = useRef<typeof drag>(null);
	const setDrag = (value: typeof drag) => {
		dragRef.current = value;
		setDragState(value);
	};
	const [marquee, setMarqueeState] = useState<Rect4 | null>(null);
	const marqueeRef = useRef<Rect4 | null>(null);
	const setMarquee = (value: Rect4 | null) => {
		marqueeRef.current = value;
		setMarqueeState(value);
	};
	const [live, setLive] = useState<{ rect: Rect4 | null; line: [number, number, number, number] | null; label: string } | null>(null);
	const [hover, setHover] = useState<string | null>(null);
	const [dropActive, setDropActive] = useState(false);
	const interaction = useRef<Interaction | null>(null);
	const fittedFor = useRef<string>("");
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

	const fit = useCallback(() => {
		if (!size.width || !size.height) return;
		const pad = 40;
		const scale = Math.max(MIN_SCALE, Math.min((size.width - pad * 2) / page.width, (size.height - pad * 2) / page.height));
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
				const scale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, current.scale * factor));
				const ratio = scale / current.scale;
				return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
			});
		},
		[setView],
	);

	const zoomBy = useCallback((factor: number) => zoomAt(factor, size.width / 2, size.height / 2), [zoomAt, size.width, size.height]);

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

	useImperativeHandle(ref, () => ({ visibleRect, fit, zoomBy, reveal }), [visibleRect, fit, zoomBy, reveal]);

	// Wheel: Ctrl/pinch zooms at the cursor, otherwise scroll pans (non-passive so the page never zooms).
	useEffect(() => {
		const node = containerRef.current;
		if (!node) return;
		const onWheel = (event: WheelEvent) => {
			event.preventDefault();
			const rect = node.getBoundingClientRect();
			if (event.ctrlKey || event.metaKey) {
				zoomAt(Math.exp(-event.deltaY * 0.0022), event.clientX - rect.left, event.clientY - rect.top);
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
		const typing = (target: EventTarget | null) => Boolean((target as HTMLElement | null)?.closest?.("input, textarea, select, button, [contenteditable]"));
		const down = (event: KeyboardEvent) => {
			if (event.code === "Space" && !typing(event.target) && !event.repeat) {
				event.preventDefault();
				setSpaceDown(true);
			}
		};
		const up = (event: KeyboardEvent) => {
			if (event.code === "Space") setSpaceDown(false);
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

	const visible = useMemo(() => (layout ? layout.elements.filter((el) => elementsById.has(el.id)) : []), [layout, elementsById]);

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

	const toMm = useCallback((clientX: number, clientY: number): [number, number] => {
		const rect = containerRef.current!.getBoundingClientRect();
		const v = viewRef.current;
		return [(clientX - rect.left - v.x) / v.scale, (clientY - rect.top - v.y) / v.scale];
	}, []);

	const hitTest = useCallback(
		(point: [number, number]): string | null => {
			const tolerance = HIT_PX / viewRef.current.scale;
			let best: { id: string; area: number } | null = null;
			for (let index = visible.length - 1; index >= 0; index -= 1) {
				const el = visible[index];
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
		[visible, shifts],
	);

	// ---------------------------------------------------------------- pointer

	const geometryOf = (el: DesignElement): Record<string, number> => {
		if (el.type === "line") return { x: el.x, y: el.y, x2: num(el, schema, "x2", el.x + 60), y2: num(el, schema, "y2", el.y) };
		if (el.type === "qr") return { x: el.x, y: el.y, size: num(el, schema, "size", 20), quiet: num(el, schema, "quiet", 2.5) };
		return { x: el.x, y: el.y, w: num(el, schema, "w", 40), h: num(el, schema, "h", 10) };
	};

	const onPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
		if ((event.target as HTMLElement).closest(".dz-overlay-ui")) return;
		const container = containerRef.current;
		if (!container) return;
		container.setPointerCapture(event.pointerId);
		container.focus({ preventScroll: true });
		const v = viewRef.current;
		if (event.button === 1 || spaceDown || exact) {
			event.preventDefault();
			interaction.current = { mode: "pan", sx: event.clientX, sy: event.clientY, ox: v.x, oy: v.y, moved: false, clearOnClick: false };
			return;
		}
		if (event.button !== 0) return;
		const point = toMm(event.clientX, event.clientY);
		const handle = (event.target as Element).closest("[data-handle]")?.getAttribute("data-handle") as Handle | null;
		if (handle && selection.length === 1) {
			const el = elementsById.get(selection[0]);
			if (el) {
				interaction.current = { mode: "resize", id: el.id, type: el.type, handle, start: point, geom: geometryOf(el), title: Boolean((el.title ?? "").trim()) };
				return;
			}
		}
		const hit = hitTest(point);
		if (hit) {
			let ids = selection;
			let narrowTo: string | null = null;
			if (event.shiftKey) {
				ids = selection.includes(hit) ? selection.filter((id) => id !== hit) : [...selection, hit];
				props.onSelect(ids);
				if (!ids.includes(hit)) return;
			} else if (!selection.includes(hit)) {
				ids = [hit];
				props.onSelect(ids);
			} else if (selection.length > 1) {
				narrowTo = hit;
			}
			const el = visible.find((item) => item.id === hit);
			if (!el) return;
			const others = visible.filter((item) => !ids.includes(item.id)).map((item) => shiftedBounds(item, shifts.get(item.id)));
			const group = unionRect(visible.filter((item) => ids.includes(item.id)).map((item) => shiftedBounds(item, shifts.get(item.id)))) ?? el.bounds;
			interaction.current = { mode: "move", ids, start: point, startBounds: group, others, moved: false, narrowTo };
			return;
		}
		interaction.current = { mode: "marquee", start: point, base: event.shiftKey ? selection : [] };
		if (!event.shiftKey && selection.length) props.onSelect([]);
	};

	const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
		const state = interaction.current;
		const v = viewRef.current;
		if (!state) {
			if (exact || spaceDown) return;
			const id = hitTest(toMm(event.clientX, event.clientY));
			if (id !== hover) setHover(id);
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
		if (state.mode === "move") {
			let dx = point[0] - state.start[0];
			let dy = point[1] - state.start[1];
			if (!state.moved && Math.hypot(dx * v.scale, dy * v.scale) < 3) return;
			state.moved = true;
			let guides: GuideLine[] = [];
			if (event.altKey) {
				dx = Number(dx.toFixed(2));
				dy = Number(dy.toFixed(2));
			} else {
				const snapped = smartSnap(state.startBounds, dx, dy, state.others, page, 6 / v.scale);
				dx = snapped.dx;
				dy = snapped.dy;
				guides = snapped.guides;
			}
			if (event.shiftKey) {
				if (Math.abs(dx) > Math.abs(dy)) dy = 0;
				else dx = 0;
				guides = [];
			}
			setDrag({ ids: state.ids, dx, dy, guides });
			const [bx, by] = state.startBounds;
			setLive({ rect: null, line: null, label: `X ${fmt(bx + dx)}  Y ${fmt(by + dy)} mm` });
			return;
		}
		if (state.mode === "resize") {
			const dx = point[0] - state.start[0];
			const dy = point[1] - state.start[1];
			const snap = !event.altKey;
			const off = state.title ? TITLE_OFFSET : 0;
			if (state.type === "line") {
				let { x, y, x2, y2 } = state.geom;
				const s = (value: number) => (snap ? snapValue(value) : Number(value.toFixed(2)));
				if (state.handle === "p1") {
					x = s(state.geom.x + dx);
					y = s(state.geom.y + dy);
					if (event.shiftKey) Math.abs(x - x2) > Math.abs(y - y2) ? (y = y2) : (x = x2);
				} else {
					x2 = s(state.geom.x2 + dx);
					y2 = s(state.geom.y2 + dy);
					if (event.shiftKey) Math.abs(x2 - x) > Math.abs(y2 - y) ? (y2 = y) : (x2 = x);
				}
				props.onGeometryLive(state.id, { x, y, x2, y2 });
				setLive({ rect: null, line: [x, y, x2, y2], label: `${fmt(Math.hypot(x2 - x, y2 - y))} mm` });
			} else if (state.type === "qr") {
				const next = resizeQr({ x: state.geom.x, y: state.geom.y, size: state.geom.size }, state.handle, dx, dy, snap);
				const outer = next.size + state.geom.quiet * 2;
				props.onGeometryLive(state.id, next);
				setLive({ rect: [next.x, next.y, outer, outer + off], line: null, label: `${fmt(next.size)} mm` });
			} else {
				const next = resizeGeometry({ x: state.geom.x, y: state.geom.y, w: state.geom.w, h: state.geom.h }, state.handle, dx, dy, snap);
				props.onGeometryLive(state.id, next);
				setLive({ rect: [next.x, next.y, next.w, next.h + off], line: null, label: `${fmt(next.w)} × ${fmt(next.h)} mm` });
			}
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
				const ids = visible.filter((el) => intersects(shiftedBounds(el, shifts.get(el.id)), area, 0)).map((el) => el.id);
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
	const singleLayout = single ? visible.find((el) => el.id === single.id) : undefined;
	const handles = single && !exact ? handlesFor(single.type) : [];
	const selectionBox = live?.rect ?? (selectedEls.length ? unionRect(selectedEls.map(boundsOf)) : null);
	const hoverTarget = (hoverId ?? hover) && !selection.includes((hoverId ?? hover) as string) ? visible.find((el) => el.id === (hoverId ?? hover)) : undefined;
	const marqueeHits = marquee ? visible.filter((el) => intersects(shiftedBounds(el, shifts.get(el.id)), marquee, 0)) : [];
	const keepOut = useMemo(() => markerKeepOut(design, page, schema.markerClearance ?? 3), [design, page, schema.markerClearance]);
	const margin = Number(design.page.margin) || 0;
	const cursor = interaction.current?.mode === "pan" || spaceDown ? (interaction.current ? "grabbing" : "grab") : exact ? "grab" : hover ? "move" : "default";
	const zoomPercent = Math.round((s / PX_PER_MM) * 100);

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
				onPointerLeave={() => !interaction.current && hover && setHover(null)}
				onDoubleClick={onDoubleClick}
				onDragOver={onDragOver}
				onDragLeave={(event) => event.currentTarget === event.target && setDropActive(false)}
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
											<g key={el.id} transform={dx || dy ? `translate(${dx} ${dy})` : undefined} className={extra ? "dz-dragging" : undefined}>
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
										return <rect key={el.id} className="dz-selection-item" x={x - px(1.5)} y={y - px(1.5)} width={w + px(3)} height={h + px(3)} strokeWidth={px(1)} />;
									})}
								{selectionBox && single?.type !== "line" && (
									<rect className="dz-selection" x={selectionBox[0] - px(3)} y={selectionBox[1] - px(3)} width={selectionBox[2] + px(6)} height={selectionBox[3] + px(6)} strokeWidth={px(1.5)} />
								)}
								{lineHandles && (
									<>
										<line className="dz-selection-line" x1={lineHandles[0]} y1={lineHandles[1]} x2={lineHandles[2]} y2={lineHandles[3]} strokeWidth={px(1.5)} />
										<circle data-handle="p1" className="dz-handle round" cx={lineHandles[0]} cy={lineHandles[1]} r={px(5)} strokeWidth={px(1.5)} />
										<circle data-handle="p2" className="dz-handle round" cx={lineHandles[2]} cy={lineHandles[3]} r={px(5)} strokeWidth={px(1.5)} />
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
								{drag?.guides.map((guide, index) =>
									guide.axis === "x" ? (
										<line key={index} className="dz-snap" x1={guide.at} x2={guide.at} y1={guide.from - px(8)} y2={guide.to + px(8)} strokeWidth={px(1)} />
									) : (
										<line key={index} className="dz-snap" y1={guide.at} y2={guide.at} x1={guide.from - px(8)} x2={guide.to + px(8)} strokeWidth={px(1)} />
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

			<div className="viewer-controls dz-overlay-ui" onPointerDown={(event) => event.stopPropagation()}>
				<IconButton label="Zoom out (Ctrl -)" size="sm" onClick={() => zoomBy(1 / 1.25)}>
					<MagnifyingGlassMinus size={15} />
				</IconButton>
				<button type="button" className="viewer-zoom num dz-zoom-btn" onClick={fit} title="Fit page (Ctrl 0)">
					{zoomPercent}%
				</button>
				<IconButton label="Zoom in (Ctrl +)" size="sm" onClick={() => zoomBy(1.25)}>
					<MagnifyingGlassPlus size={15} />
				</IconButton>
				<IconButton label="Fit page (Ctrl 0)" size="sm" onClick={fit}>
					<CornersOut size={15} />
				</IconButton>
				<span className="dz-controls-sep" aria-hidden />
				<IconButton label={showGuides ? "Hide guides" : "Show margin and marker guides"} size="sm" active={showGuides} onClick={props.onToggleGuides}>
					<Ruler size={15} />
				</IconButton>
			</div>
		</div>
	);
});
