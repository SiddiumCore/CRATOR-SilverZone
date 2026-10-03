import { memo, useEffect, useState } from "react";
import { designAssetUrl, type ImageShape, type LayoutElement, type Palette, type Rect4, type Shape } from "../api/design";
import { CAP, PT } from "./model";

/** Map PDF base-14 font names to close screen fonts (Arial shares Helvetica's metrics). */
function fontStyle(font: string): { fontFamily: string; fontWeight?: number; fontStyle?: "italic" } {
	const bold = /Bold/.test(font);
	const italic = /Oblique|Italic/.test(font);
	const family = font.startsWith("Times") ? "'Times New Roman', Times, serif" : font.startsWith("Courier") ? "'Courier New', Courier, monospace" : "Helvetica, Arial, 'Liberation Sans', sans-serif";
	return { fontFamily: family, fontWeight: bold ? 700 : 400, fontStyle: italic ? "italic" : undefined };
}

const ANCHOR = { left: "start", center: "middle", right: "end" } as const;
const RING = 0.7 * PT;

function dashArray(dash: number[] | null | undefined): string | undefined {
	return dash && dash.length ? dash.join(" ") : undefined;
}

function topRoundedPath(x: number, y: number, w: number, h: number, r: number): string {
	return `M${x} ${y + h}V${y + r}A${r} ${r} 0 0 1 ${x + r} ${y}H${x + w - r}A${r} ${r} 0 0 1 ${x + w} ${y + r}V${y + h}Z`;
}

function wedgePath(cx: number, cy: number, r: number, start: number, extent: number): string {
	// PDF angles: counter-clockwise from 3 o'clock with y up; SVG y grows downwards.
	const point = (deg: number) => [cx + r * Math.cos((deg * Math.PI) / 180), cy - r * Math.sin((deg * Math.PI) / 180)];
	const [x1, y1] = point(start);
	const [x2, y2] = point(start + extent);
	const large = Math.abs(extent) > 180 ? 1 : 0;
	const sweep = extent > 0 ? 0 : 1;
	return `M${cx} ${cy}L${x1} ${y1}A${r} ${r} 0 ${large} ${sweep} ${x2} ${y2}Z`;
}

// ------------------------------------------------------------ asset status

const assetStatus = new Map<string, "ok" | "missing">();
const assetWaiters = new Map<string, Array<() => void>>();
/** Uploaded assets are named <stem>-<8 hex digest>.<ext>; other names only exist when copied from a saved template. */
const UPLOADED = /-[0-9a-f]{8}\.(png|jpe?g|webp)$/i;
let probeAnyName = false;

/** Allow probing non-uploaded asset names (a saved template may carry its own logo file). */
export function setAssetProbing(any: boolean) {
	probeAnyName = any;
}

/** Whether a design asset exists (cached; placeholder names are never requested). */
export function useAsset(asset: string): "ok" | "missing" | "loading" {
	const [, force] = useState(0);
	const probe = Boolean(asset) && (probeAnyName || UPLOADED.test(asset));
	const status = probe ? assetStatus.get(asset) : "missing";
	useEffect(() => {
		if (!probe || assetStatus.has(asset)) return;
		const wake = () => force((value) => value + 1);
		const waiting = assetWaiters.get(asset);
		if (waiting) {
			waiting.push(wake);
			return;
		}
		assetWaiters.set(asset, [wake]);
		const image = new Image();
		const done = (ok: boolean) => {
			assetStatus.set(asset, ok ? "ok" : "missing");
			(assetWaiters.get(asset) ?? []).forEach((fn) => fn());
			assetWaiters.delete(asset);
		};
		image.onload = () => done(true);
		image.onerror = () => done(false);
		image.src = designAssetUrl(asset);
	}, [asset, probe]);
	return status ?? "loading";
}

/** Forget the cached status of an asset (after an upload replaced it). */
export function refreshAsset(asset: string) {
	assetStatus.delete(asset);
}

function ImageArt({ shape }: { shape: ImageShape }) {
	const status = useAsset(shape.asset);
	const { x, y, w, h } = shape;
	if (status === "ok") return <image href={designAssetUrl(shape.asset)} x={x} y={y} width={w} height={h} preserveAspectRatio="xMidYMid meet" />;
	const size = Math.max(5, Math.min(10, (h * 0.35) / (CAP * PT)));
	const color = shape.placeholder || "#9CA3AF";
	return (
		<g>
			<rect x={x} y={y} width={w} height={h} rx={1.2} fill="none" stroke={color} strokeWidth={0.3} strokeDasharray="1.2 1" />
			{status === "missing" && (
				<text x={x + w / 2} y={y + h / 2 + (size * CAP * PT) / 2} fontSize={size * PT} fill={color} textAnchor="middle" {...fontStyle(shape.font || "Helvetica-Bold")}>
					LOGO
				</text>
			)}
		</g>
	);
}

// ------------------------------------------------------------ primitives

function ShapeArt({ shape, palette }: { shape: Shape; palette: Palette }) {
	switch (shape.t) {
		case "rect": {
			const r = Math.max(0, Math.min(shape.r || 0, shape.w / 2, shape.h / 2));
			const stroke = shape.stroke && shape.lw > 0 ? shape.stroke : undefined;
			const fill = shape.fill ?? "none";
			if (!stroke && fill === "none") return null;
			if (shape.corners === "top" && r > 0) return <path d={topRoundedPath(shape.x, shape.y, shape.w, shape.h, r)} fill={fill} />;
			return <rect x={shape.x} y={shape.y} width={shape.w} height={shape.h} rx={r || undefined} fill={fill} stroke={stroke} strokeWidth={stroke ? shape.lw : undefined} strokeDasharray={dashArray(shape.dash)} />;
		}
		case "line":
			return <line x1={shape.x1} y1={shape.y1} x2={shape.x2} y2={shape.y2} stroke={shape.color} strokeWidth={shape.lw} strokeDasharray={dashArray(shape.dash)} />;
		case "circle": {
			const stroke = shape.stroke && shape.lw > 0 ? shape.stroke : undefined;
			return <circle cx={shape.cx} cy={shape.cy} r={shape.r} fill={shape.fill ?? "none"} stroke={stroke} strokeWidth={stroke ? shape.lw : undefined} />;
		}
		case "wedge":
			return <path d={wedgePath(shape.cx, shape.cy, shape.r, shape.start, shape.extent)} fill={shape.fill} />;
		case "text":
			return (
				<text x={shape.x} y={shape.y} fontSize={shape.size * PT} fill={shape.color} textAnchor={ANCHOR[shape.align] ?? "start"} {...fontStyle(shape.font)}>
					{shape.s}
				</text>
			);
		case "bubble": {
			const ls = shape.ls ?? 0;
			return (
				<g>
					<circle cx={shape.cx} cy={shape.cy} r={shape.d / 2} fill="#fff" stroke={palette.ink} strokeWidth={shape.d >= 3.2 ? RING : RING * 0.85} />
					{shape.label && ls > 0 && (
						<text x={shape.cx} y={shape.cy + (ls * CAP * PT) / 2} fontSize={ls * PT} fill={palette.label} textAnchor="middle" className="dz-bubble-label">
							{shape.label}
						</text>
					)}
				</g>
			);
		}
		case "image":
			return <ImageArt shape={shape} />;
		default:
			return null;
	}
}

// ------------------------------------------------------------ codes

function hashString(text: string): number {
	let hash = 2166136261;
	for (let index = 0; index < text.length; index += 1) {
		hash ^= text.charCodeAt(index);
		hash = Math.imul(hash, 16777619);
	}
	return hash >>> 0;
}

function seeded(seed: number) {
	let state = seed || 1;
	return () => {
		state ^= state << 13;
		state ^= state >>> 17;
		state ^= state << 5;
		return ((state >>> 0) % 1000) / 1000;
	};
}

export type CodeInfo = { kind: "barcode" | "qr"; label: string; humanReadable: boolean; quiet: number };

function BarcodeArt({ rect, info, ink }: { rect: Rect4; info: CodeInfo; ink: string }) {
	const [x, y, w, h] = rect;
	const quiet = Math.min(info.quiet, w / 4);
	const barH = Math.max(1, h - (info.humanReadable ? 3.4 : 0));
	const random = seeded(hashString(info.label));
	const widths: number[] = [1, 1, 2, 1, 1];
	while (widths.reduce((sum, value) => sum + value, 0) < 70) widths.push(1 + Math.floor(random() * 3));
	widths.push(2, 1, 1, 1, 2);
	const total = widths.reduce((sum, value) => sum + value, 0);
	const module = (w - quiet * 2) / total;
	let cursor = x + quiet;
	let d = "";
	widths.forEach((width, index) => {
		const bw = width * module;
		if (index % 2 === 0) d += `M${cursor.toFixed(3)} ${y}h${bw.toFixed(3)}v${barH}h${(-bw).toFixed(3)}Z`;
		cursor += bw;
	});
	const fontSize = Math.min(2.6, h * 0.24);
	return (
		<g className="dz-code">
			<path d={d} fill={ink} opacity={0.88} />
			{info.humanReadable ? (
				<text x={x + w / 2} y={y + barH + 2.6} fontSize={fontSize} textAnchor="middle" className="dz-code-label">
					{info.label}
				</text>
			) : (
				<CodePill cx={x + w / 2} cy={y + barH / 2} label={info.label} size={fontSize} maxWidth={w - 2} />
			)}
		</g>
	);
}

function CodePill({ cx, cy, label, size: preferred, maxWidth }: { cx: number; cy: number; label: string; size: number; maxWidth: number }) {
	const size = Math.min(preferred, maxWidth / (label.length * 0.62 + 1.4));
	const width = Math.min(maxWidth, label.length * size * 0.6 + size * 1.4);
	const height = size * 1.7;
	return (
		<g>
			<rect x={cx - width / 2} y={cy - height / 2} width={width} height={height} rx={height / 2} fill="#fff" opacity={0.94} />
			<text x={cx} y={cy + size * 0.36} fontSize={size} textAnchor="middle" className="dz-code-label">
				{label}
			</text>
		</g>
	);
}

function QrArt({ rect, info, ink }: { rect: Rect4; info: CodeInfo; ink: string }) {
	const [x, y, outer] = rect;
	const quiet = Math.min(info.quiet, outer / 3);
	const size = outer - quiet * 2;
	const n = 25;
	const m = size / n;
	const ox = x + quiet;
	const oy = y + quiet;
	const random = seeded(hashString(info.label) ^ 0x9e3779b9);
	let d = "";
	const inFinder = (cx: number, cy: number) => (cx < 8 && cy < 8) || (cx >= n - 8 && cy < 8) || (cx < 8 && cy >= n - 8);
	for (let row = 0; row < n; row += 1) {
		for (let col = 0; col < n; col += 1) {
			if (inFinder(col, row)) continue;
			if (random() < 0.47) d += `M${(ox + col * m).toFixed(3)} ${(oy + row * m).toFixed(3)}h${m.toFixed(3)}v${m.toFixed(3)}h${(-m).toFixed(3)}Z`;
		}
	}
	const finder = (fx: number, fy: number) => {
		const px = ox + fx * m;
		const py = oy + fy * m;
		return (
			<g key={`${fx}-${fy}`}>
				<rect x={px} y={py} width={7 * m} height={7 * m} fill={ink} />
				<rect x={px + m} y={py + m} width={5 * m} height={5 * m} fill="#fff" />
				<rect x={px + 2 * m} y={py + 2 * m} width={3 * m} height={3 * m} fill={ink} />
			</g>
		);
	};
	const fontSize = Math.max(1.4, Math.min(2.4, size / 7));
	return (
		<g className="dz-code">
			<g opacity={0.88}>
				<path d={d} fill={ink} />
				{finder(0, 0)}
				{finder(n - 7, 0)}
				{finder(0, n - 7)}
			</g>
			<CodePill cx={ox + size / 2} cy={oy + size / 2} label={info.label} size={fontSize} maxWidth={size - m * 2} />
		</g>
	);
}

// ------------------------------------------------------------ element

/** Everything one element prints. Memoised: re-renders only when its layout object changes. */
export const ElementArt = memo(function ElementArt({ el, palette, code }: { el: LayoutElement; palette: Palette; code?: CodeInfo }) {
	const zone = el.zones[0];
	return (
		<g className="dz-art">
			{el.shapes.map((shape, index) => (
				<ShapeArt key={index} shape={shape} palette={palette} />
			))}
			{code && zone && code.kind === "barcode" && <BarcodeArt rect={zone.rect} info={code} ink={palette.ink} />}
			{code && zone && code.kind === "qr" && <QrArt rect={zone.rect} info={code} ink={palette.ink} />}
		</g>
	);
}, (a, b) => a.el === b.el && a.palette === b.palette && a.code?.label === b.code?.label && a.code?.humanReadable === b.code?.humanReadable && a.code?.quiet === b.code?.quiet && a.code?.kind === b.code?.kind);

export const MarkerArt = memo(function MarkerArt({ cx, cy, size }: { cx: number; cy: number; size: number }) {
	const radii = [1.0, 0.79, 0.575, 0.375, 0.19];
	return (
		<g className="dz-marker">
			{radii.map((factor, index) => (
				<circle key={factor} cx={cx} cy={cy} r={(size / 2) * factor} fill={index % 2 === 0 ? "#000" : "#fff"} />
			))}
		</g>
	);
});
