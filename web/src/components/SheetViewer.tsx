import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowsIn, CornersOut, MagnifyingGlassMinus, MagnifyingGlassPlus } from "@phosphor-icons/react";
import type { Issue, Overlay, OverlayField } from "../api/platform";
import { IconButton, Spinner, useElementSize } from "../ui";
import { PICTURE_TRIES, PICTURE_TRIES_WHILE_UPDATING, pictureDelay, transientPicture } from "../lib/pictureRetry";

/** What the viewer shows next: one column's field, or (``fit``) the whole page (an OK sheet; owner, 1 November 2026). */
export type ViewerFocus = { column: string; nonce: number } | { fit: true; nonce: number } | null;

/** Split an engine response ("AB", "PCB") into the option values that were marked. */
export function parseMarked(response: string | undefined, options: string[]): Set<string> {
	const marked = new Set<string>();
	let rest = response ?? "";
	if (!rest) return marked;
	for (const option of options) {
		if (option && rest.startsWith(option)) {
			marked.add(option);
			rest = rest.slice(option.length);
		}
	}
	return marked;
}

type Props = {
	imageUrl: string | null;
	pageDimensions: [number, number];
	overlay: Overlay;
	marked?: Record<string, string>;
	issues?: Issue[];
	edited?: string[];
	focus?: ViewerFocus;
	selectedColumn?: string | null;
	onSelectColumn?: (column: string) => void;
	showAllBubbles?: boolean;
	zoneValues?: Record<string, string>;
	aligned?: boolean;
	loading?: boolean;
	minimal?: boolean;
	/** Page-px rectangle the image covers when it reaches past the marker frame (zones outside it). */
	extent?: [number, number, number, number] | null;
};

type Transform = { scale: number; x: number; y: number };

export function SheetViewer({
	imageUrl,
	pageDimensions,
	overlay,
	marked = {},
	issues = [],
	edited = [],
	focus,
	selectedColumn,
	onSelectColumn,
	showAllBubbles = true,
	zoneValues = {},
	aligned = true,
	loading,
	minimal,
	extent,
}: Props) {
	const [containerRef, size] = useElementSize<HTMLDivElement>();
	const [transform, setTransform] = useState<Transform>({ scale: 0.4, x: 0, y: 0 });
	const [animate, setAnimate] = useState(false);
	// The src that finished loading. Compared with the current src (rather than
	// reset in an effect) so a cached/data-URL image that loads before effects
	// run is never hidden.
	const [loadedSrc, setLoadedSrc] = useState<string | null>(null);
	const [failedSrc, setFailedSrc] = useState<string | null>(null);
	// Why the agent did not give the picture (its answer's words, e.g. "The scan of this sheet is not available ...":
	// a sheet whose own scan cannot be found is never shown with another file, ADR-057).
	const [failedWhy, setFailedWhy] = useState<{ src: string; text: string } | null>(null);
	// A picture the agent could not give for a moment (the batch's list being updated as a reading or a finish step
	// ends: 409; the agent busy: 5xx; the connection dropped) is asked again by itself, the spinner shown meanwhile;
	// only a definite answer (the scan not available: 404) or a picture still refused after the last try shows the
	// error (WINDOW2 item 3: a refused picture stayed broken on screen).
	const [retry, setRetry] = useState<{ src: string; n: number } | null>(null);
	const attempt = imageUrl && retry?.src === imageUrl ? retry.n : 0;
	const shownSrc = imageUrl && attempt ? `${imageUrl}${imageUrl.includes("?") ? "&" : "?"}again=${attempt}` : imageUrl;
	const imageReady = Boolean(imageUrl) && loadedSrc === imageUrl;
	const imageFailed = Boolean(imageUrl) && failedSrc === imageUrl;
	const imageFailedWhy = imageFailed && failedWhy?.src === imageUrl ? failedWhy.text : null;
	const currentSrc = useRef(imageUrl);
	currentSrc.current = imageUrl;
	const imageError = (src: string, tried: string, n: number) => {
		// `listUpdating`: the agent said the batch's list is being updated (a reading or corrections added: 26 s at
		// 1,09,080 sheets measured): asked again every second for as long as that goes on, not a fixed number of times.
		const again = (listUpdating = false) => {
			if (currentSrc.current !== src) return; // another sheet is shown now
			if (n >= (listUpdating ? PICTURE_TRIES_WHILE_UPDATING : PICTURE_TRIES)) {
				setFailedSrc(src);
				setFailedWhy({ src, text: "CRATOR could not give the picture just now. Open the sheet again in a moment" });
				return;
			}
			window.setTimeout(() => currentSrc.current === src && setRetry({ src, n: n + 1 }), listUpdating ? 1000 : pictureDelay(n));
		};
		void fetch(tried)
			.then(async (answer) => {
				if (answer.ok) return again(); // given now: shown on the next try
				const body = (await answer.json().catch(() => null)) as { detail?: unknown; code?: unknown } | null;
				if (!transientPicture(answer.status)) {
					setFailedSrc(src);
					if (body && typeof body.detail === "string" && body.detail) setFailedWhy({ src, text: body.detail });
					return;
				}
				again(body?.code === "list_preparing");
			})
			.catch(() => again());
	};
	const drag = useRef<{ startX: number; startY: number; originX: number; originY: number; moved: boolean } | null>(null);
	// The stage is the shown area: the frame, or the frame plus zones outside it.
	// Overlay coordinates stay in page px; the SVG viewBox offsets them.
	const [ex, ey, pageW, pageH] = aligned && extent ? extent : [0, 0, pageDimensions[0], pageDimensions[1]];

	const issueColumns = useMemo(() => {
		const map = new Map<string, string>();
		for (const item of issues) if (item.col) map.set(item.col, item.code);
		return map;
	}, [issues]);
	// Printed details written on: the sheet's note (no column), shown on its printed-details zones.
	const writtenOn = useMemo(() => issues.some((item) => !item.col && item.code === "pr_marked"), [issues]);
	const editedSet = useMemo(() => new Set(edited), [edited]);

	const fit = useCallback(
		(smooth = true) => {
			if (!size.width || !size.height) return;
			const scale = Math.min(size.width / pageW, size.height / pageH) * 0.97;
			setAnimate(smooth);
			setTransform({ scale, x: (size.width - pageW * scale) / 2, y: (size.height - pageH * scale) / 2 });
		},
		[size.width, size.height, pageW, pageH],
	);

	const zoomToRect = useCallback(
		(rect: [number, number, number, number]) => {
			if (!size.width || !size.height) return;
			const [x, y, w, h] = rect;
			const padW = Math.max(w * 1.5, 220);
			const padH = Math.max(h * 1.8, 160);
			const scale = Math.min(size.width / padW, size.height / padH, 3.2);
			const centerX = x + w / 2 - ex;
			const centerY = y + h / 2 - ey;
			setAnimate(true);
			setTransform({ scale, x: size.width / 2 - centerX * scale, y: size.height / 2 - centerY * scale });
		},
		[size.width, size.height, ex, ey],
	);

	useEffect(() => {
		fit(false);
	}, [size.width, size.height, pageW, pageH]); // eslint-disable-line react-hooks/exhaustive-deps

	const columnRect = useCallback(
		(column: string): [number, number, number, number] | null => {
			for (const field of overlay.fields) {
				if (field.joined && field.column === column) return field.rect;
				for (const item of field.items) {
					if (item.column === column && !field.joined) {
						const xs = item.bubbles.map((b) => b.x);
						const ys = item.bubbles.map((b) => b.y);
						const x0 = Math.min(...xs);
						const y0 = Math.min(...ys);
						return [x0, y0, Math.max(...xs) - x0 + field.bubble[0], Math.max(...ys) - y0 + field.bubble[1]];
					}
				}
			}
			for (const zone of overlay.zones) if (zone.columns.includes(column)) return zone.rect;
			return null;
		},
		[overlay],
	);

	useEffect(() => {
		if (!focus) return;
		if ("fit" in focus) {
			fit(true);
			return;
		}
		const rect = columnRect(focus.column);
		if (rect) zoomToRect(rect);
	}, [focus, columnRect, zoomToRect]); // eslint-disable-line react-hooks/exhaustive-deps

	const zoomBy = (factor: number, cx = size.width / 2, cy = size.height / 2) => {
		setAnimate(true);
		setTransform((current) => {
			const scale = Math.min(6, Math.max(0.08, current.scale * factor));
			const ratio = scale / current.scale;
			return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
		});
	};

	const onWheel = (event: React.WheelEvent) => {
		const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
		const factor = Math.exp(-event.deltaY * 0.0016);
		setAnimate(false);
		setTransform((current) => {
			const scale = Math.min(6, Math.max(0.08, current.scale * factor));
			const ratio = scale / current.scale;
			const cx = event.clientX - rect.left;
			const cy = event.clientY - rect.top;
			return { scale, x: cx - (cx - current.x) * ratio, y: cy - (cy - current.y) * ratio };
		});
	};

	const onPointerDown = (event: React.PointerEvent) => {
		if (event.button !== 0) return;
		drag.current = { startX: event.clientX, startY: event.clientY, originX: transform.x, originY: transform.y, moved: false };
	};
	const onPointerMove = (event: React.PointerEvent) => {
		const state = drag.current;
		if (!state) return;
		const dx = event.clientX - state.startX;
		const dy = event.clientY - state.startY;
		if (!state.moved && Math.hypot(dx, dy) < 4) return;
		if (!state.moved) {
			state.moved = true;
			(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		}
		setAnimate(false);
		setTransform((current) => ({ ...current, x: state.originX + dx, y: state.originY + dy }));
	};
	const onPointerUp = () => {
		window.setTimeout(() => (drag.current = null), 0);
	};

	const strokeWidth = Math.max(1.2, 1.6 / transform.scale);
	const fieldTone = (field: OverlayField, column: string) => {
		if (editedSet.has(column)) return "edited";
		const code = issueColumns.get(column);
		if (code) return code === "low_conf" || code === "light_mark" || code === "centre_mark" || code === "icr_low" || code === "cr_unclear" ? "unclear" : "issue";
		return field.role === "question" ? "question" : "info";
	};

	return (
		<div className="viewer" ref={containerRef} onWheel={onWheel} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}>
			<div
				className="viewer-stage"
				style={{
					width: pageW,
					height: pageH,
					transform: `translate(${transform.x}px, ${transform.y}px) scale(${transform.scale})`,
					transition: animate ? "transform 320ms var(--ease-out)" : "none",
				}}
			>
				{imageUrl && shownSrc && (
					<img
						src={shownSrc}
						alt="Scanned sheet"
						draggable={false}
						width={pageW}
						height={pageH}
						onLoad={() => setLoadedSrc(imageUrl)}
						onError={() => imageError(imageUrl, shownSrc, attempt)}
						style={{ opacity: imageReady ? 1 : 0 }}
					/>
				)}
				{aligned && (
					<svg className="viewer-overlay" viewBox={`${ex} ${ey} ${pageW} ${pageH}`} width={pageW} height={pageH}>
						{overlay.fields.map((field) => {
							const [bw, bh] = field.bubble;
							const fieldSelected = field.joined && selectedColumn === field.column;
							return (
								<g key={field.id}>
									{field.joined && (
										<rect
											className={`ov-field ${fieldTone(field, field.column!)} ${fieldSelected ? "selected" : ""}`}
											x={field.rect[0] - 4}
											y={field.rect[1] - 4}
											width={field.rect[2] + 8}
											height={field.rect[3] + 8}
											rx={6}
											strokeWidth={strokeWidth}
											onClick={() => !drag.current?.moved && onSelectColumn?.(field.column!)}
										/>
									)}
									{field.items.map((item) => {
										const options = item.bubbles.map((bubble) => bubble.value);
										const chosen = parseMarked(marked[item.label], options);
										const tone = fieldTone(field, item.column);
										const selected = !field.joined && selectedColumn === item.column;
										const xs = item.bubbles.map((b) => b.x);
										const ys = item.bubbles.map((b) => b.y);
										const x0 = Math.min(...xs) - 3;
										const y0 = Math.min(...ys) - 3;
										const w = Math.max(...xs) - Math.min(...xs) + bw + 6;
										const h = Math.max(...ys) - Math.min(...ys) + bh + 6;
										return (
											<g key={item.label} className="ov-item" onClick={() => !drag.current?.moved && onSelectColumn?.(item.column)}>
												{!field.joined && (
													<rect className={`ov-row ${tone} ${selected ? "selected" : ""}`} x={x0} y={y0} width={w} height={h} rx={5} strokeWidth={strokeWidth} />
												)}
												{item.bubbles.map((bubble) => {
													const isMarked = chosen.has(bubble.value);
													if (!isMarked && !showAllBubbles) return null;
													return (
														<ellipse
															key={bubble.value}
															className={isMarked ? "ov-bubble marked" : "ov-bubble"}
															cx={bubble.x + bw / 2}
															cy={bubble.y + bh / 2}
															rx={bw / 2}
															ry={bh / 2}
															strokeWidth={strokeWidth}
														/>
													);
												})}
											</g>
										);
									})}
								</g>
							);
						})}
						{overlay.zones.map((zone) => {
							const tone = zone.columns.some((column) => editedSet.has(column)) ? "edited"
								: zone.columns.some((column) => issueColumns.has(column)) || (zone.printed && writtenOn) ? "issue" : "zone";
							const selected = zone.columns.includes(selectedColumn ?? "");
							const value = zone.columns.map((column) => zoneValues[column]).filter(Boolean).join(" · ");
							return (
								<g key={zone.id} onClick={() => !drag.current?.moved && onSelectColumn?.(zone.columns[0])}>
									<rect className={`ov-zone ${zone.kind} ${tone} ${selected ? "selected" : ""}`} x={zone.rect[0]} y={zone.rect[1]} width={zone.rect[2]} height={zone.rect[3]} rx={6} strokeWidth={strokeWidth} />
									{!minimal && (
										<text className="ov-zone-label" x={zone.rect[0] + 6} y={zone.rect[1] - 6} fontSize={Math.max(14, 13 / transform.scale)}>
											{zone.name}
											{value ? `: ${value}` : ""}
										</text>
									)}
								</g>
							);
						})}
					</svg>
				)}
			</div>
			{(loading || (imageUrl && !imageReady && !imageFailed)) && (
				<div className="viewer-loading">
					<Spinner size={20} />
				</div>
			)}
			{imageFailed && (
				<div className="viewer-error" role="status">
					<div>
						<strong>The scan could not be shown</strong>
						<p className="small muted" style={{ margin: "6px 0 0" }}>
							{imageFailedWhy
								? `${imageFailedWhy}${/[.!?]$/.test(imageFailedWhy.trim()) ? "" : "."} The values read from it are still listed on the right.`
								: "The image file may have been moved, renamed or deleted since processing. The values read from it are still listed on the right."}
						</p>
					</div>
				</div>
			)}
			{!aligned && imageUrl && !imageFailed && <div className="viewer-banner">Alignment markers were not found on this sheet, so it is shown unaligned. You can still check and type its values.</div>}
			{!minimal && (
				<div className="viewer-controls">
					<IconButton label="Zoom out" size="sm" onClick={() => zoomBy(1 / 1.3)}>
						<MagnifyingGlassMinus size={15} />
					</IconButton>
					<span className="viewer-zoom num">{Math.round(transform.scale * 100)}%</span>
					<IconButton label="Zoom in" size="sm" onClick={() => zoomBy(1.3)}>
						<MagnifyingGlassPlus size={15} />
					</IconButton>
					<IconButton label="Fit page" size="sm" onClick={() => fit(true)}>
						<CornersOut size={15} />
					</IconButton>
					{selectedColumn && (
						<IconButton
							label="Zoom to selected field"
							size="sm"
							onClick={() => {
								const rect = columnRect(selectedColumn);
								if (rect) zoomToRect(rect);
							}}
						>
							<ArrowsIn size={15} />
						</IconButton>
					)}
				</div>
			)}
		</div>
	);
}
