import { memo, useCallback, useEffect, useRef, useState } from "react";
import { CornersOut, MagnifyingGlassMinus, MagnifyingGlassPlus } from "@phosphor-icons/react";
import type { BubbleField, Zone } from "../api/platform";
import { IconButton, useElementSize } from "../ui";
import { bubbleCentres, fieldBounds, normalizeRect, type Rect, type ToolKind } from "./model";

export type Selection = { type: "field" | "zone"; id: string } | null;
type Handle = "nw" | "n" | "ne" | "e" | "se" | "s" | "sw" | "w";
type Interaction =
	| { mode: "pan"; startX: number; startY: number; originX: number; originY: number }
	| { mode: "draw"; start: [number, number]; current: [number, number] }
	| { mode: "move"; target: NonNullable<Selection>; start: [number, number]; rect: Rect; moved: boolean }
	| { mode: "resize"; target: NonNullable<Selection>; handle: Handle; rect: Rect }
	| null;

type Props = {
	imageUrl: string | null;
	page: [number, number];
	fields: BubbleField[];
	zones: Zone[];
	selection: Selection;
	tool: ToolKind;
	busyRect?: Rect | null;
	onSelect: (selection: Selection) => void;
	onDraw: (rect: Rect) => void;
	onTransformItem: (target: NonNullable<Selection>, rect: Rect, commit: boolean) => void;
};

const HANDLES: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

function rectOfSelection(selection: NonNullable<Selection>, fields: BubbleField[], zones: Zone[]): Rect | null {
	if (selection.type === "field") {
		const field = fields.find((item) => item.id === selection.id);
		return field ? fieldBounds(field) : null;
	}
	const zone = zones.find((item) => item.id === selection.id);
	return zone ? zone.rect : null;
}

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

const FieldShape = memo(function FieldShape({ field, selected, stroke }: { field: BubbleField; selected: boolean; stroke: number }) {
	const [x, y, w, h] = fieldBounds(field);
	return (
		<g className={`ed-field ${selected ? "selected" : ""} role-${field.role ?? "info"}`} data-kind="field" data-id={field.id}>
			<rect className="ed-field-box" x={x - 4} y={y - 4} width={w + 8} height={h + 8} rx={5} strokeWidth={stroke} />
			{bubbleCentres(field).map((point, index) => (
				<ellipse key={index} className="ed-bubble" cx={point.x} cy={point.y} rx={point.r[0]} ry={point.r[1]} strokeWidth={stroke * 0.8} />
			))}
		</g>
	);
});

export function EditorCanvas({ imageUrl, page, fields, zones, selection, tool, busyRect, onSelect, onDraw, onTransformItem }: Props) {
	const [containerRef, size] = useElementSize<HTMLDivElement>();
	const [transform, setTransform] = useState({ scale: 0.5, x: 0, y: 0 });
	const [interaction, setInteraction] = useState<Interaction>(null);
	const [spaceDown, setSpaceDown] = useState(false);
	const [imageReady, setImageReady] = useState(false);
	const interactionRef = useRef<Interaction>(null);
	interactionRef.current = interaction;
	const [pageW, pageH] = page;

	const fit = useCallback(() => {
		if (!size.width || !size.height) return;
		const scale = Math.min(size.width / pageW, size.height / pageH) * 0.95;
		setTransform({ scale, x: (size.width - pageW * scale) / 2, y: (size.height - pageH * scale) / 2 });
	}, [size.width, size.height, pageW, pageH]);

	useEffect(() => {
		fit();
	}, [size.width, size.height, pageW, pageH]); // eslint-disable-line react-hooks/exhaustive-deps

	useEffect(() => setImageReady(false), [imageUrl]);

	useEffect(() => {
		const down = (event: KeyboardEvent) => {
			if (event.code === "Space" && !(event.target as HTMLElement).closest("input, textarea, select")) {
				setSpaceDown(true);
				event.preventDefault();
			}
		};
		const up = (event: KeyboardEvent) => event.code === "Space" && setSpaceDown(false);
		window.addEventListener("keydown", down);
		window.addEventListener("keyup", up);
		return () => {
			window.removeEventListener("keydown", down);
			window.removeEventListener("keyup", up);
		};
	}, []);

	const toPage = (clientX: number, clientY: number): [number, number] => {
		const rect = containerRef.current!.getBoundingClientRect();
		return [(clientX - rect.left - transform.x) / transform.scale, (clientY - rect.top - transform.y) / transform.scale];
	};

	const onWheel = (event: React.WheelEvent) => {
		const rect = containerRef.current!.getBoundingClientRect();
		const factor = Math.exp(-event.deltaY * 0.0016);
		setTransform((current) => {
			const scale = Math.min(8, Math.max(0.08, current.scale * factor));
			const ratio = scale / current.scale;
			const cx = event.clientX - rect.left;
			const cy = event.clientY - rect.top;
			return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
		});
	};

	const zoomBy = (factor: number) =>
		setTransform((current) => {
			const scale = Math.min(8, Math.max(0.08, current.scale * factor));
			const ratio = scale / current.scale;
			const cx = size.width / 2;
			const cy = size.height / 2;
			return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
		});

	const onPointerDown = (event: React.PointerEvent) => {
		(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		const target = event.target as Element;
		const handle = target.getAttribute("data-handle") as Handle | null;
		if (event.button === 1 || spaceDown) {
			setInteraction({ mode: "pan", startX: event.clientX, startY: event.clientY, originX: transform.x, originY: transform.y });
			return;
		}
		if (event.button !== 0) return;
		const point = toPage(event.clientX, event.clientY);
		if (handle && selection) {
			const rect = rectOfSelection(selection, fields, zones);
			if (rect) setInteraction({ mode: "resize", target: selection, handle, rect });
			return;
		}
		if (tool !== "select") {
			setInteraction({ mode: "draw", start: point, current: point });
			return;
		}
		const group = target.closest("[data-kind]");
		if (group) {
			const hit: NonNullable<Selection> = { type: group.getAttribute("data-kind") as "field" | "zone", id: group.getAttribute("data-id")! };
			onSelect(hit);
			const rect = rectOfSelection(hit, fields, zones);
			if (rect) setInteraction({ mode: "move", target: hit, start: point, rect, moved: false });
			return;
		}
		onSelect(null);
		setInteraction({ mode: "pan", startX: event.clientX, startY: event.clientY, originX: transform.x, originY: transform.y });
	};

	const onPointerMove = (event: React.PointerEvent) => {
		const state = interactionRef.current;
		if (!state) return;
		if (state.mode === "pan") {
			setTransform((current) => ({ ...current, x: state.originX + event.clientX - state.startX, y: state.originY + event.clientY - state.startY }));
			return;
		}
		const point = toPage(event.clientX, event.clientY);
		if (state.mode === "draw") {
			setInteraction({ ...state, current: point });
		} else if (state.mode === "move") {
			const dx = point[0] - state.start[0];
			const dy = point[1] - state.start[1];
			if (!state.moved && Math.hypot(dx * transform.scale, dy * transform.scale) < 3) return;
			if (!state.moved) setInteraction({ ...state, moved: true });
			const [x, y, w, h] = state.rect;
			onTransformItem(state.target, [x + dx, y + dy, w, h], false);
		} else if (state.mode === "resize") {
			const [ox, oy, ow, oh] = state.rect;
			const anchorX = state.handle.includes("w") ? ox : ox + ow;
			const anchorY = state.handle.includes("n") ? oy : oy + oh;
			const dx = state.handle.includes("w") || state.handle.includes("e") ? point[0] - anchorX : 0;
			const dy = state.handle.includes("n") || state.handle.includes("s") ? point[1] - anchorY : 0;
			onTransformItem(state.target, applyHandle(state.rect, state.handle, dx, dy), false);
		}
	};

	const onPointerUp = (event: React.PointerEvent) => {
		const state = interactionRef.current;
		setInteraction(null);
		if (!state) return;
		if (state.mode === "draw") {
			const rect = normalizeRect(state.start, state.current);
			if (rect[2] * transform.scale > 6 && rect[3] * transform.scale > 6) onDraw(rect);
		} else if (state.mode === "move" && state.moved) {
			const point = toPage(event.clientX, event.clientY);
			const [x, y, w, h] = state.rect;
			onTransformItem(state.target, [x + point[0] - state.start[0], y + point[1] - state.start[1], w, h], true);
		} else if (state.mode === "resize") {
			const rect = rectOfSelection(state.target, fields, zones);
			if (rect) onTransformItem(state.target, rect, true);
		}
	};

	const stroke = Math.max(1, 1.5 / transform.scale);
	const handleSize = 9 / transform.scale;
	const selectedRect = selection ? rectOfSelection(selection, fields, zones) : null;
	const drawRect = interaction?.mode === "draw" ? normalizeRect(interaction.start, interaction.current) : null;
	const cursor = interaction?.mode === "pan" || spaceDown ? "grabbing" : tool !== "select" ? "crosshair" : "default";

	return (
		<div className="ed-canvas" ref={containerRef} onWheel={onWheel} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} style={{ cursor }}>
			<div className="ed-stage" style={{ width: pageW, height: pageH, transform: `translate(${transform.x}px, ${transform.y}px) scale(${transform.scale})` }}>
				{imageUrl ? <img src={imageUrl} alt="" draggable={false} onLoad={() => setImageReady(true)} style={{ opacity: imageReady ? 1 : 0 }} /> : <div className="ed-blank-page" />}
				<svg className="ed-overlay" viewBox={`0 0 ${pageW} ${pageH}`} width={pageW} height={pageH}>
					{fields.map((field) => (
						<FieldShape key={field.id} field={field} selected={selection?.type === "field" && selection.id === field.id} stroke={stroke} />
					))}
					{zones.map((zone) => {
						const selected = selection?.type === "zone" && selection.id === zone.id;
						return (
							<g key={zone.id} className={`ed-zone ${zone.kind} ${selected ? "selected" : ""}`} data-kind="zone" data-id={zone.id}>
								<rect x={zone.rect[0]} y={zone.rect[1]} width={zone.rect[2]} height={zone.rect[3]} rx={5} strokeWidth={stroke} />
								<text x={zone.rect[0] + 4} y={zone.rect[1] - 6} fontSize={13 / Math.max(transform.scale, 0.35)}>
									{zone.name}
									{zone.value ? `: ${zone.value}` : ""}
								</text>
							</g>
						);
					})}
					{selectedRect && (
						<g className="ed-handles">
							<rect className="ed-selection" x={selectedRect[0] - 6} y={selectedRect[1] - 6} width={selectedRect[2] + 12} height={selectedRect[3] + 12} strokeWidth={stroke} />
							{HANDLES.map((handle) => {
								const [x, y, w, h] = [selectedRect[0] - 6, selectedRect[1] - 6, selectedRect[2] + 12, selectedRect[3] + 12];
								const hx = handle.includes("w") ? x : handle.includes("e") ? x + w : x + w / 2;
								const hy = handle.includes("n") ? y : handle.includes("s") ? y + h : y + h / 2;
								return <rect key={handle} data-handle={handle} className={`ed-handle h-${handle}`} x={hx - handleSize / 2} y={hy - handleSize / 2} width={handleSize} height={handleSize} rx={2 / transform.scale} strokeWidth={stroke} />;
							})}
						</g>
					)}
					{drawRect && <rect className="ed-draw" x={drawRect[0]} y={drawRect[1]} width={drawRect[2]} height={drawRect[3]} strokeWidth={stroke} />}
					{busyRect && <rect className="ed-busy" x={busyRect[0]} y={busyRect[1]} width={busyRect[2]} height={busyRect[3]} strokeWidth={stroke} />}
				</svg>
			</div>
			<div className="viewer-controls">
				<IconButton label="Zoom out" size="sm" onClick={() => zoomBy(1 / 1.3)}>
					<MagnifyingGlassMinus size={15} />
				</IconButton>
				<span className="viewer-zoom num">{Math.round(transform.scale * 100)}%</span>
				<IconButton label="Zoom in" size="sm" onClick={() => zoomBy(1.3)}>
					<MagnifyingGlassPlus size={15} />
				</IconButton>
				<IconButton label="Fit page" size="sm" onClick={fit}>
					<CornersOut size={15} />
				</IconButton>
			</div>
		</div>
	);
}
