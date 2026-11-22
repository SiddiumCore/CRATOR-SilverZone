import { forwardRef, memo, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import type { BubbleField, Zone } from "../api/platform";
import { useElementSize } from "../ui";
import { boxesIntersect, snapRect, unionBox, type SnapResult } from "../ui/workspace";
import { nextZoomLevel, wheelZoomFactor } from "../lib/zoom";
import { bubbleCentres, fieldBounds, innerBoxes, normalizeRect, refKey, type ItemRef, type Rect, type ToolKind } from "./model";

type Handle = "nw" | "n" | "ne" | "e" | "se" | "s" | "sw" | "w";
type Interaction =
	| { mode: "pan"; startX: number; startY: number; originX: number; originY: number }
	| { mode: "draw"; start: [number, number]; current: [number, number] }
	// ``toggle``: Shift/Ctrl was held at the click; released without moving, it adds or removes the item.
	| { mode: "move"; refs: ItemRef[]; start: [number, number]; union: Rect; others: Rect[]; moved: boolean; clicked: ItemRef; wasSelected: boolean; toggle: boolean }
	| { mode: "resize"; ref: ItemRef; handle: Handle; rect: Rect; others: Rect[] }
	| { mode: "marquee"; start: [number, number]; current: [number, number]; additive: boolean; base: ItemRef[] }
	| null;

export type CanvasApi = {
	/** One preset zoom level in (1) or out (-1), around the centre of the view (lib/zoom.ts). */
	zoomStep: (direction: 1 | -1) => void;
	fit: () => void;
	actual: () => void;
	reveal: (rect: Rect) => void;
};

type Props = {
	imageUrl: string | null;
	/** Page-px rectangle the image covers (the marker frame when absent). */
	imageRect?: Rect | null;
	page: [number, number];
	fields: BubbleField[];
	zones: Zone[];
	selection: ItemRef[];
	hidden: Set<string>;
	hoverKey?: string | null;
	tool: ToolKind;
	/** Smart guides: snap edges and centres to other items while moving, resizing and drawing. */
	snap: boolean;
	readOnly?: boolean;
	busyRect?: Rect | null;
	/** Drawing a value's own box inside a handwriting box: a press over an item draws instead of moving it. */
	drawOver?: boolean;
	onSelect: (refs: ItemRef[]) => void;
	onDraw: (rect: Rect) => void;
	/** Live while dragging (commit=false), once at the end (commit=true); dx/dy are from the drag start. */
	onMove: (refs: ItemRef[], dx: number, dy: number, commit: boolean) => void;
	onResize: (ref: ItemRef, rect: Rect, commit: boolean) => void;
	onZoom?: (scale: number) => void;
	onCursor?: (point: [number, number] | null) => void;
};

const HANDLES: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
export const MIN_SCALE = 0.05;
export const MAX_SCALE = 8;
const SNAP_PX = 6; // screen pixels

function applyHandle(rect: Rect, handle: Handle, dx: number, dy: number): Rect {
	let [x, y, w, h] = rect;
	if (handle.includes("w")) {
		x += dx;
		w -= dx;
	}
	if (handle.includes("e")) w += dx;
	if (handle.includes("n")) {
		y += dy;
		h -= dy;
	}
	if (handle.includes("s")) h += dy;
	if (w < 6) {
		if (handle.includes("w")) x -= 6 - w;
		w = 6;
	}
	if (h < 6) {
		if (handle.includes("n")) y -= 6 - h;
		h = 6;
	}
	return [x, y, w, h];
}

const FieldShape = memo(function FieldShape({ field, selected, hovered }: { field: BubbleField; selected: boolean; hovered: boolean }) {
	const [x, y, w, h] = fieldBounds(field);
	return (
		<g className={`ed-field role-${field.role ?? "info"} ${selected ? "selected" : ""} ${hovered ? "hovered" : ""} ${field.locked ? "locked" : ""}`} data-kind="field" data-id={field.id}>
			<rect className="ed-field-box" x={x - 4} y={y - 4} width={w + 8} height={h + 8} rx={5} vectorEffect="non-scaling-stroke" />
			{bubbleCentres(field).map((point, index) => (
				<ellipse key={index} className="ed-bubble" cx={point.x} cy={point.y} rx={point.r[0]} ry={point.r[1]} vectorEffect="non-scaling-stroke" />
			))}
		</g>
	);
});

const ZoneShape = memo(function ZoneShape({ zone, selected, hovered, fontSize }: { zone: Zone; selected: boolean; hovered: boolean; fontSize: number }) {
	// Several values in one handwriting box, each with its own box (the offline reader reads those; owner, 8 November 2026).
	// A correction window's print boxes are drawn the same way (ADR-064).
	const valueBoxes = zone.kind === "correction" ? innerBoxes(zone) : zone.kind === "handwriting" && (zone.outputs?.length ?? 0) > 1 ? innerBoxes(zone) : [];
	return (
		<g className={`ed-zone ${zone.kind} ${selected ? "selected" : ""} ${hovered ? "hovered" : ""} ${zone.locked ? "locked" : ""}`} data-kind="zone" data-id={zone.id}>
			<rect x={zone.rect[0]} y={zone.rect[1]} width={zone.rect[2]} height={zone.rect[3]} rx={5} vectorEffect="non-scaling-stroke" />
			<text x={zone.rect[0] + 4} y={zone.rect[1] - fontSize * 0.45} fontSize={fontSize}>
				{zone.name}
				{zone.value ? `: ${zone.value}` : ""}
			</text>
			{valueBoxes.map((output) => (
				<g key={output.name} className="ed-value-box" data-value={output.name}>
					<rect x={output.rect[0]} y={output.rect[1]} width={output.rect[2]} height={output.rect[3]} rx={3} vectorEffect="non-scaling-stroke" />
					<text x={output.rect[0] + 3} y={output.rect[1] + fontSize * 0.95} fontSize={fontSize * 0.8}>
						{output.name}
					</text>
				</g>
			))}
		</g>
	);
});

function rectOf(ref: ItemRef, fields: BubbleField[], zones: Zone[]): Rect | null {
	if (ref.type === "field") {
		const field = fields.find((item) => item.id === ref.id);
		return field ? fieldBounds(field) : null;
	}
	const zone = zones.find((item) => item.id === ref.id);
	return zone ? zone.rect : null;
}

export const EditorCanvas = forwardRef<CanvasApi, Props>(function EditorCanvas(
	{ imageUrl, imageRect, page, fields, zones, selection, hidden, hoverKey, tool, snap, readOnly, busyRect, drawOver, onSelect, onDraw, onMove, onResize, onZoom, onCursor },
	ref,
) {
	const [containerRef, size] = useElementSize<HTMLDivElement>();
	const [transform, setTransform] = useState({ scale: 0.5, x: 0, y: 0 });
	const transformRef = useRef(transform);
	transformRef.current = transform;
	const [interaction, setInteraction] = useState<Interaction>(null);
	const interactionRef = useRef<Interaction>(null);
	interactionRef.current = interaction;
	const [guides, setGuides] = useState<SnapResult["guides"]>([]);
	const [spaceDown, setSpaceDown] = useState(false);
	// Alt held over the page with a drawing tool: a drag draws even over an item (crosshair shown there too).
	const [altDown, setAltDown] = useState(false);
	// The URL whose image has loaded. Comparing URLs (instead of resetting a flag
	// in an effect) cannot hide an image that loaded from cache before the effect ran.
	const [loadedUrl, setLoadedUrl] = useState<string | null>(null);
	const fitted = useRef<string | null>(null);
	const cursorFrame = useRef<number | null>(null);
	const [pageW, pageH] = page;
	const image: Rect = imageRect ?? [0, 0, pageW, pageH];
	const selectedKeys = new Set(selection.map(refKey));

	// ------------------------------------------------------------- view

	const clampScale = (scale: number) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));

	// Fit frames everything shown: the marker frame and the scan around it (zones may lie there).
	const [fitX, fitY, fitW, fitH] = imageRect
		? [Math.min(0, imageRect[0]), Math.min(0, imageRect[1]), Math.max(pageW, imageRect[0] + imageRect[2]) - Math.min(0, imageRect[0]), Math.max(pageH, imageRect[1] + imageRect[3]) - Math.min(0, imageRect[1])]
		: [0, 0, pageW, pageH];
	const fit = useCallback(() => {
		if (!size.width || !size.height) return;
		const scale = clampScale(Math.min(size.width / fitW, size.height / fitH) * 0.94);
		setTransform({ scale, x: (size.width - fitW * scale) / 2 - fitX * scale, y: (size.height - fitH * scale) / 2 - fitY * scale });
	}, [size.width, size.height, fitX, fitY, fitW, fitH]);

	const zoomAt = useCallback((factor: number, cx: number, cy: number) => {
		setTransform((current) => {
			const scale = clampScale(current.scale * factor);
			const ratio = scale / current.scale;
			return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
		});
	}, []);

	// 100 % shows one page pixel per screen pixel.
	// Worked out from the state itself, so steps pressed faster than a frame each go one level.
	const zoomStep = useCallback(
		(direction: 1 | -1) => {
			const cx = size.width / 2;
			const cy = size.height / 2;
			setTransform((current) => {
				const scale = clampScale(nextZoomLevel(current.scale * 100, direction, MIN_SCALE * 100, MAX_SCALE * 100) / 100);
				const ratio = scale / current.scale;
				return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
			});
		},
		[size.width, size.height],
	);

	const actual = useCallback(() => {
		const current = transformRef.current;
		zoomAt(1 / current.scale, size.width / 2, size.height / 2);
	}, [zoomAt, size.width, size.height]);

	const reveal = useCallback(
		(rect: Rect) => {
			if (!size.width || !size.height) return;
			const pad = 48;
			const scale = clampScale(Math.min(2.5, Math.min((size.width - pad * 2) / Math.max(rect[2], 1), (size.height - pad * 2) / Math.max(rect[3], 1))));
			setTransform({ scale, x: size.width / 2 - (rect[0] + rect[2] / 2) * scale, y: size.height / 2 - (rect[1] + rect[3] / 2) * scale });
		},
		[size.width, size.height],
	);

	useImperativeHandle(ref, () => ({ zoomStep, fit, actual, reveal }), [zoomStep, fit, actual, reveal]);

	// Fit once the container has a size, and again when the sheet or the shown area changes
	// (never on a plain resize, so the user's zoom is kept).
	const fitKey = `${pageW}x${pageH}@${fitX},${fitY},${fitW},${fitH}`;
	useLayoutEffect(() => {
		if (!size.width || !size.height || fitted.current === fitKey) return;
		fitted.current = fitKey;
		fit();
	}, [size.width, size.height, fit, fitKey]);

	useEffect(() => onZoom?.(transform.scale), [transform.scale, onZoom]);
	const imageRef = useCallback(
		(node: HTMLImageElement | null) => {
			// Already decoded (cache): no load event may follow.
			if (node && imageUrl && node.complete && node.naturalWidth > 0) setLoadedUrl(imageUrl);
		},
		[imageUrl],
	);

	// As in the sheet designer and desktop graphics tools: the wheel scrolls the
	// sheet (Shift+wheel sideways), Ctrl+wheel or a trackpad pinch zooms at the
	// pointer, in proportion to the wheel (a notch is 10 %; lib/zoom.ts).
	// Registered non-passive so Ctrl+wheel never zooms the browser page.
	useEffect(() => {
		const node = containerRef.current;
		if (!node) return;
		const onWheel = (event: WheelEvent) => {
			event.preventDefault();
			const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? node.clientHeight : 1;
			if (event.ctrlKey || event.metaKey) {
				const rect = node.getBoundingClientRect();
				zoomAt(wheelZoomFactor(event), event.clientX - rect.left, event.clientY - rect.top);
				return;
			}
			const dx = (event.shiftKey && !event.deltaX ? event.deltaY : event.deltaX) * unit;
			const dy = (event.shiftKey && !event.deltaX ? 0 : event.deltaY) * unit;
			setTransform((current) => ({ ...current, x: current.x - dx, y: current.y - dy }));
		};
		node.addEventListener("wheel", onWheel, { passive: false });
		return () => node.removeEventListener("wheel", onWheel);
	}, [containerRef, zoomAt]);

	useEffect(() => {
		// Space held = pan, as in desktop graphics tools, even while a tool
		// button has focus (its own Space activation is suppressed).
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

	// ------------------------------------------------------------- pointer

	const toPage = (clientX: number, clientY: number): [number, number] => {
		const rect = containerRef.current!.getBoundingClientRect();
		const t = transformRef.current;
		return [(clientX - rect.left - t.x) / t.scale, (clientY - rect.top - t.y) / t.scale];
	};

	/** Rectangles of visible items other than ``exclude`` (snap targets). */
	const snapTargets = (exclude: Set<string>): Rect[] => {
		const rects: Rect[] = [];
		for (const field of fields) {
			const key = `field:${field.id}`;
			if (!exclude.has(key) && !hidden.has(key)) rects.push(fieldBounds(field));
		}
		for (const zone of zones) {
			const key = `zone:${zone.id}`;
			if (!exclude.has(key) && !hidden.has(key)) rects.push(zone.rect);
		}
		return rects;
	};

	const snapping = (event: { ctrlKey: boolean; metaKey: boolean }) => snap && !event.ctrlKey && !event.metaKey;
	const threshold = () => SNAP_PX / transformRef.current.scale;

	const onPointerDown = (event: React.PointerEvent) => {
		const target = event.target as Element;
		const panning = event.button === 1 || spaceDown || tool === "hand";
		if (event.button !== 0 && event.button !== 1) return;
		(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		const t = transformRef.current;
		if (panning) {
			event.preventDefault();
			setInteraction({ mode: "pan", startX: event.clientX, startY: event.clientY, originX: t.x, originY: t.y });
			return;
		}
		const point = toPage(event.clientX, event.clientY);
		const handle = target.getAttribute("data-handle") as Handle | null;
		// With a drawing tool, a press on an item moves it and one on its handles resizes it, as with
		// Select (owner, 1 November 2026); Alt+drag draws anyway (an image crop around other items, F30).
		const forceDraw = tool !== "select" && (event.altKey || Boolean(drawOver));
		if (handle && selection.length === 1 && !readOnly && !forceDraw) {
			const rect = rectOf(selection[0], fields, zones);
			if (rect) setInteraction({ mode: "resize", ref: selection[0], handle, rect, others: snapTargets(new Set([refKey(selection[0])])) });
			return;
		}
		const group = target.closest("[data-kind]");
		if (tool !== "select" && (forceDraw || !group)) {
			if (readOnly) return;
			setInteraction({ mode: "draw", start: point, current: point });
			return;
		}
		const additive = event.shiftKey || event.ctrlKey || event.metaKey;
		if (group) {
			const hit: ItemRef = { type: group.getAttribute("data-kind") as "field" | "zone", id: group.getAttribute("data-id")! };
			const key = refKey(hit);
			const wasSelected = selectedKeys.has(key);
			const toggled = wasSelected ? selection.filter((item) => refKey(item) !== key) : [...selection, hit];
			// Shift/Ctrl+click adds or removes the item when the button comes up without
			// a move; Shift/Ctrl+drag moves the selection with the item (added first):
			// Shift straight across or down, Ctrl without snapping to guides.
			if (additive && readOnly) {
				onSelect(toggled);
				return;
			}
			const refs = wasSelected ? selection : additive ? toggled : [hit];
			if (!wasSelected && !additive) onSelect([hit]);
			if (readOnly) return;
			// Locked items in the selection stay where they are.
			const movable = refs.filter((item) => !(item.type === "field" ? fields.find((f) => f.id === item.id)?.locked : zones.find((z) => z.id === item.id)?.locked));
			const rects = movable.map((item) => rectOf(item, fields, zones)).filter((item): item is Rect => Boolean(item));
			const union = unionBox(rects);
			if (union) setInteraction({ mode: "move", refs: movable, start: point, union, others: snapTargets(new Set(movable.map(refKey))), moved: false, clicked: hit, wasSelected, toggle: additive });
			else if (additive) onSelect(toggled);
			return;
		}
		setInteraction({ mode: "marquee", start: point, current: point, additive, base: additive ? selection : [] });
	};

	const onPointerMove = (event: React.PointerEvent) => {
		const state = interactionRef.current;
		if (event.altKey !== altDown) setAltDown(event.altKey);
		if (!state) {
			if (onCursor) {
				const point = toPage(event.clientX, event.clientY);
				if (cursorFrame.current === null) {
					cursorFrame.current = window.requestAnimationFrame(() => {
						cursorFrame.current = null;
						onCursor(point);
					});
				}
			}
			return;
		}
		if (state.mode === "pan") {
			setTransform((current) => ({ ...current, x: state.originX + event.clientX - state.startX, y: state.originY + event.clientY - state.startY }));
			return;
		}
		const point = toPage(event.clientX, event.clientY);
		if (state.mode === "draw") {
			let current = point;
			if (snapping(event)) {
				const result = snapRect([point[0], point[1], 0, 0], snapTargets(new Set()), page, threshold(), { x: [0], y: [0] });
				current = [point[0] + result.dx, point[1] + result.dy];
				setGuides(result.guides);
			} else setGuides([]);
			setInteraction({ ...state, current });
		} else if (state.mode === "marquee") {
			setInteraction({ ...state, current: point });
		} else if (state.mode === "move") {
			let dx = point[0] - state.start[0];
			let dy = point[1] - state.start[1];
			const t = transformRef.current;
			if (!state.moved && Math.hypot(dx * t.scale, dy * t.scale) < 3) return;
			if (!state.moved) {
				// Set at once: the next pointer event may come before the re-render.
				interactionRef.current = { ...state, moved: true };
				setInteraction(interactionRef.current);
				// Shift/Ctrl+drag on an item outside the selection: it joins the selection that moves.
				if (state.toggle && !state.wasSelected) onSelect([...selection, state.clicked]);
			}
			if (event.shiftKey) {
				// Shift keeps the move horizontal or vertical.
				if (Math.abs(dx) > Math.abs(dy)) dy = 0;
				else dx = 0;
			}
			if (snapping(event)) {
				const moved: Rect = [state.union[0] + dx, state.union[1] + dy, state.union[2], state.union[3]];
				const result = snapRect(moved, state.others, page, threshold());
				dx += result.dx;
				dy += result.dy;
				setGuides(result.guides);
			} else setGuides([]);
			onMove(state.refs, dx, dy, false);
		} else if (state.mode === "resize") {
			const [ox, oy, ow, oh] = state.rect;
			const anchorX = state.handle.includes("w") ? ox : ox + ow;
			const anchorY = state.handle.includes("n") ? oy : oy + oh;
			const dx = state.handle.includes("w") || state.handle.includes("e") ? point[0] - anchorX : 0;
			const dy = state.handle.includes("n") || state.handle.includes("s") ? point[1] - anchorY : 0;
			let rect = applyHandle(state.rect, state.handle, dx, dy);
			if (snapping(event)) {
				const edges = {
					x: (state.handle.includes("w") ? [0] : state.handle.includes("e") ? [1] : []) as Array<0 | 1>,
					y: (state.handle.includes("n") ? [0] : state.handle.includes("s") ? [1] : []) as Array<0 | 1>,
				};
				const result = snapRect(rect, state.others, page, threshold(), edges);
				rect = applyHandle(rect, state.handle, result.dx, result.dy);
				setGuides(result.guides);
			} else setGuides([]);
			onResize(state.ref, rect, false);
		}
	};

	const finish = (event: React.PointerEvent | null) => {
		const state = interactionRef.current;
		setInteraction(null);
		setGuides([]);
		if (!state) return;
		const t = transformRef.current;
		if (state.mode === "draw") {
			const rect = normalizeRect(state.start, state.current);
			if (rect[2] * t.scale > 6 && rect[3] * t.scale > 6) onDraw(rect);
		} else if (state.mode === "move") {
			if (state.moved) onMove(state.refs, 0, 0, true);
			else if (state.toggle && event) onSelect(state.wasSelected ? selection.filter((item) => refKey(item) !== refKey(state.clicked)) : [...selection, state.clicked]); // Shift/Ctrl+click
			else if (state.wasSelected && selection.length > 1 && event) onSelect([state.clicked]); // a plain click inside a group selects just that item
		} else if (state.mode === "resize") {
			onResize(state.ref, rectOf(state.ref, fields, zones) ?? state.rect, true);
		} else if (state.mode === "marquee") {
			const box = normalizeRect(state.start, state.current);
			if (box[2] * t.scale < 3 && box[3] * t.scale < 3) {
				if (!state.additive) onSelect([]);
				return;
			}
			const hits: ItemRef[] = [];
			for (const field of fields) {
				if (!field.locked && !hidden.has(`field:${field.id}`) && boxesIntersect(box, fieldBounds(field))) hits.push({ type: "field", id: field.id });
			}
			for (const zone of zones) {
				if (!zone.locked && !hidden.has(`zone:${zone.id}`) && boxesIntersect(box, zone.rect)) hits.push({ type: "zone", id: zone.id });
			}
			const keys = new Set(state.base.map(refKey));
			onSelect([...state.base, ...hits.filter((item) => !keys.has(refKey(item)))]);
		}
	};

	// ------------------------------------------------------------- render

	const scale = transform.scale;
	const handleSize = 9 / scale;
	const single = selection.length === 1 ? selection[0] : null;
	const singleItem = single ? (single.type === "field" ? fields.find((f) => f.id === single.id) : zones.find((z) => z.id === single.id)) : null;
	const singleRect = single && !hidden.has(refKey(single)) ? rectOf(single, fields, zones) : null;
	const showHandles = Boolean(singleRect && !singleItem?.locked && !readOnly);
	const drawRect = interaction?.mode === "draw" ? normalizeRect(interaction.start, interaction.current) : null;
	const marquee = interaction?.mode === "marquee" ? normalizeRect(interaction.start, interaction.current) : null;
	const cursor = interaction?.mode === "pan" ? "grabbing" : spaceDown || tool === "hand" ? "grab" : tool !== "select" ? "crosshair" : "default";
	const outsideFrame = image[0] < 0 || image[1] < 0 || image[0] + image[2] > pageW || image[1] + image[3] > pageH;
	const zoneFont = 12 / Math.max(scale, 0.3);

	return (
		<div
			className={`ed-canvas ${interaction?.mode === "move" ? "moving" : ""} ${tool !== "select" && tool !== "hand" ? "creating" : ""} ${altDown || drawOver ? "forcing" : ""}`}
			ref={containerRef}
			onPointerDown={onPointerDown}
			onPointerMove={onPointerMove}
			onPointerUp={finish}
			onPointerCancel={() => finish(null)}
			onPointerLeave={() => !interactionRef.current && onCursor?.(null)}
			style={{ cursor }}
		>
			<div className="ed-stage" style={{ width: pageW, height: pageH, transform: `translate(${transform.x}px, ${transform.y}px) scale(${scale})` }}>
				{imageUrl ? (
					<img ref={imageRef} src={imageUrl} alt="" draggable={false} onLoad={() => setLoadedUrl(imageUrl)} style={{ left: image[0], top: image[1], width: image[2], height: image[3], opacity: loadedUrl === imageUrl ? 1 : 0 }} />
				) : (
					<div className="ed-blank-page" />
				)}
				<svg className="ed-overlay" viewBox={`0 0 ${pageW} ${pageH}`} width={pageW} height={pageH}>
					{outsideFrame && <rect className="ed-frame" x={0} y={0} width={pageW} height={pageH} vectorEffect="non-scaling-stroke" />}
					{fields.map((field) => {
						const key = `field:${field.id}`;
						return hidden.has(key) ? null : <FieldShape key={field.id} field={field} selected={selectedKeys.has(key)} hovered={hoverKey === key} />;
					})}
					{zones.map((zone) => {
						const key = `zone:${zone.id}`;
						return hidden.has(key) ? null : <ZoneShape key={zone.id} zone={zone} selected={selectedKeys.has(key)} hovered={hoverKey === key} fontSize={zoneFont} />;
					})}
					{selection.map((item) => {
						if (hidden.has(refKey(item))) return null;
						const rect = rectOf(item, fields, zones);
						if (!rect) return null;
						const locked = item.type === "field" ? fields.find((f) => f.id === item.id)?.locked : zones.find((z) => z.id === item.id)?.locked;
						return <rect key={refKey(item)} className={`ed-selection ${locked ? "locked" : ""}`} x={rect[0] - 6} y={rect[1] - 6} width={rect[2] + 12} height={rect[3] + 12} vectorEffect="non-scaling-stroke" />;
					})}
					{showHandles && singleRect && (
						<g className="ed-handles">
							{HANDLES.map((handle) => {
								const [x, y, w, h] = [singleRect[0] - 6, singleRect[1] - 6, singleRect[2] + 12, singleRect[3] + 12];
								const hx = handle.includes("w") ? x : handle.includes("e") ? x + w : x + w / 2;
								const hy = handle.includes("n") ? y : handle.includes("s") ? y + h : y + h / 2;
								return <rect key={handle} data-handle={handle} className={`ed-handle h-${handle}`} x={hx - handleSize / 2} y={hy - handleSize / 2} width={handleSize} height={handleSize} rx={2 / scale} vectorEffect="non-scaling-stroke" />;
							})}
						</g>
					)}
					{guides.map((guide, index) =>
						guide.axis === "x" ? (
							<line key={index} className="ed-guide" x1={guide.at} x2={guide.at} y1={guide.from - 12 / scale} y2={guide.to + 12 / scale} vectorEffect="non-scaling-stroke" />
						) : (
							<line key={index} className="ed-guide" y1={guide.at} y2={guide.at} x1={guide.from - 12 / scale} x2={guide.to + 12 / scale} vectorEffect="non-scaling-stroke" />
						),
					)}
					{drawRect && <rect className="ed-draw" x={drawRect[0]} y={drawRect[1]} width={drawRect[2]} height={drawRect[3]} vectorEffect="non-scaling-stroke" />}
					{marquee && <rect className="ed-marquee" x={marquee[0]} y={marquee[1]} width={marquee[2]} height={marquee[3]} vectorEffect="non-scaling-stroke" />}
					{busyRect && <rect className="ed-busy" x={busyRect[0]} y={busyRect[1]} width={busyRect[2]} height={busyRect[3]} vectorEffect="non-scaling-stroke" />}
				</svg>
			</div>
		</div>
	);
});
