import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { CornersOut, ImageBroken, MagnifyingGlassMinus, MagnifyingGlassPlus } from "@phosphor-icons/react";
import { IconButton, Spinner } from "../ui";

/** Imperative controls, for keyboard shortcuts owned by the parent (a lightbox). */
export type ZoomHandle = { zoomIn: () => void; zoomOut: () => void; fit: () => void; actualSize: () => void };

type View = { scale: number; x: number; y: number };

const STEP = 1.25;
const MAX_SCALE = 8;
const FIT_PADDING = 20;
/** Strip kept clear at the bottom for the floating controls: a fitted image sits above it, and panning can bring any edge above it. */
const CONTROLS_RESERVE = 56;
const ANIMATION = "transform 240ms var(--ease-out)";
const reducedMotion = () => Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

/**
 * An image that zooms and pans: the wheel zooms at the cursor, dragging pans,
 * double-click toggles fit and 100%, and the floating controls zoom in, out and
 * to fit. The image moves with a CSS transform written straight to the element
 * (one write per animation frame), so nothing re-lays out while it moves.
 *
 * Pointer capture never swallows the controls' clicks: a press that starts on
 * the controls is ignored by the surface, and the surface captures the pointer
 * only once a drag that started on the image has really moved.
 *
 * Give it a `key` per image: a new image starts fitted.
 */
export const ZoomableImage = forwardRef<ZoomHandle, { src: string; fallbackSrc?: string; alt: string; className?: string }>(function ZoomableImage({ src, fallbackSrc, alt, className = "" }, ref) {
	const surfaceRef = useRef<HTMLDivElement>(null);
	const stageRef = useRef<HTMLDivElement>(null);
	const view = useRef<View>({ scale: 1, x: 0, y: 0 });
	const natural = useRef<{ w: number; h: number } | null>(null);
	const fitted = useRef(true);
	const frame = useRef<number | null>(null);
	const pendingAnimate = useRef(false);
	const drag = useRef<{ id: number; startX: number; startY: number; originX: number; originY: number; moved: boolean } | null>(null);
	const [shown, setShown] = useState(src);
	const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
	const [readout, setReadout] = useState({ percent: 100, atMin: false, atMax: false, atFit: true });

	// ------------------------------------------------------------ geometry

	/** The area the image is fitted and kept in: the surface minus the controls strip. */
	const viewport = () => {
		const surface = surfaceRef.current;
		return { width: surface?.clientWidth ?? 0, height: Math.max(0, (surface?.clientHeight ?? 0) - CONTROLS_RESERVE) };
	};

	const fitScale = useCallback(() => {
		const image = natural.current;
		const { width, height } = viewport();
		if (!image || !width || !height) return 1;
		return Math.max(0.01, Math.min((width - FIT_PADDING * 2) / image.w, (height - FIT_PADDING) / image.h));
	}, []);

	const limits = useCallback(() => {
		const fit = fitScale();
		return { min: Math.min(fit, 1) * 0.5, max: Math.max(MAX_SCALE, fit * 4) };
	}, [fitScale]);

	/** Keep the image on screen: centred on an axis where it is smaller than the view, edge to edge where it is larger. */
	const clamp = useCallback((next: View): View => {
		const image = natural.current;
		if (!image) return next;
		const { width, height } = viewport();
		const w = image.w * next.scale;
		const h = image.h * next.scale;
		const x = w <= width ? (width - w) / 2 : Math.min(0, Math.max(width - w, next.x));
		const y = h <= height ? (height - h) / 2 : Math.min(0, Math.max(height - h, next.y));
		return { scale: next.scale, x, y };
	}, []);

	// ------------------------------------------------------------ rendering

	/** Write the transform once per frame; React only re-renders for the readout. */
	const schedule = useCallback(
		(animate: boolean) => {
			pendingAnimate.current = pendingAnimate.current || animate;
			if (frame.current !== null) return;
			frame.current = window.requestAnimationFrame(() => {
				frame.current = null;
				const stage = stageRef.current;
				if (!stage) return;
				const { scale, x, y } = view.current;
				stage.style.transition = pendingAnimate.current && !reducedMotion() ? ANIMATION : "none";
				stage.style.transform = `translate3d(${x}px, ${y}px, 0) scale(${scale})`;
				pendingAnimate.current = false;
				const { min, max } = limits();
				const next = { percent: Math.round(scale * 100), atMin: scale <= min * 1.001, atMax: scale >= max * 0.999, atFit: fitted.current };
				setReadout((current) => (current.percent === next.percent && current.atMin === next.atMin && current.atMax === next.atMax && current.atFit === next.atFit ? current : next));
			});
		},
		[limits],
	);

	useEffect(
		() => () => {
			if (frame.current !== null) window.cancelAnimationFrame(frame.current);
		},
		[],
	);

	const fit = useCallback(
		(animate = true) => {
			const image = natural.current;
			if (!image) return;
			const scale = fitScale();
			view.current = clamp({ scale, x: 0, y: 0 });
			fitted.current = true;
			schedule(animate);
		},
		[clamp, fitScale, schedule],
	);

	/** Zoom to `scale`, keeping the point (cx, cy) of the view still. */
	const zoomTo = useCallback(
		(scale: number, cx?: number, cy?: number, animate = true) => {
			if (!natural.current) return;
			const { min, max } = limits();
			const { width, height } = viewport();
			const px = cx ?? width / 2;
			const py = cy ?? height / 2;
			const current = view.current;
			const next = Math.min(max, Math.max(min, scale));
			const ratio = next / current.scale;
			view.current = clamp({ scale: next, x: px - (px - current.x) * ratio, y: py - (py - current.y) * ratio });
			fitted.current = Math.abs(next - fitScale()) < 0.0005;
			schedule(animate);
		},
		[clamp, fitScale, limits, schedule],
	);

	useImperativeHandle(
		ref,
		() => ({
			zoomIn: () => zoomTo(view.current.scale * STEP),
			zoomOut: () => zoomTo(view.current.scale / STEP),
			fit: () => fit(true),
			actualSize: () => zoomTo(1),
		}),
		[fit, zoomTo],
	);

	// Refit (or re-clamp) when the window or panel changes size.
	useLayoutEffect(() => {
		const surface = surfaceRef.current;
		if (!surface) return;
		const observer = new ResizeObserver(() => {
			if (!natural.current) return;
			if (fitted.current) fit(false);
			else {
				view.current = clamp(view.current);
				schedule(false);
			}
		});
		observer.observe(surface);
		return () => observer.disconnect();
	}, [clamp, fit, schedule]);

	// The wheel listener must be non-passive to keep the page (and browser zoom) still.
	useEffect(() => {
		const surface = surfaceRef.current;
		if (!surface) return;
		const onWheel = (event: WheelEvent) => {
			event.preventDefault();
			if (!natural.current) return;
			const rect = surface.getBoundingClientRect();
			const delta = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaMode === 2 ? event.deltaY * 400 : event.deltaY;
			// Trackpad pinch arrives as ctrl+wheel with small deltas.
			const factor = Math.exp(-delta * (event.ctrlKey ? 0.01 : 0.0015));
			zoomTo(view.current.scale * factor, event.clientX - rect.left, event.clientY - rect.top, false);
		};
		surface.addEventListener("wheel", onWheel, { passive: false });
		return () => surface.removeEventListener("wheel", onWheel);
	}, [zoomTo]);

	// ------------------------------------------------------------ pointer

	const fromControls = (target: EventTarget | null) => target instanceof Element && Boolean(target.closest(".viewer-controls"));

	const onPointerDown = (event: React.PointerEvent<HTMLDivElement>) => {
		if (event.button !== 0 || !natural.current || fromControls(event.target)) return;
		drag.current = { id: event.pointerId, startX: event.clientX, startY: event.clientY, originX: view.current.x, originY: view.current.y, moved: false };
	};
	const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
		const state = drag.current;
		if (!state || state.id !== event.pointerId) return;
		const dx = event.clientX - state.startX;
		const dy = event.clientY - state.startY;
		if (!state.moved) {
			if (Math.hypot(dx, dy) < 3) return;
			state.moved = true;
			// Capture only now, on the surface itself, once a drag has really begun.
			event.currentTarget.setPointerCapture(event.pointerId);
			event.currentTarget.classList.add("panning");
		}
		view.current = clamp({ scale: view.current.scale, x: state.originX + dx, y: state.originY + dy });
		fitted.current = false;
		schedule(false);
	};
	const endDrag = (event: React.PointerEvent<HTMLDivElement>) => {
		const state = drag.current;
		if (!state || state.id !== event.pointerId) return;
		if (state.moved && event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
		event.currentTarget.classList.remove("panning");
		drag.current = null;
	};
	const onDoubleClick = (event: React.MouseEvent<HTMLDivElement>) => {
		if (!natural.current || fromControls(event.target)) return;
		const rect = event.currentTarget.getBoundingClientRect();
		const fitValue = fitScale();
		if (fitted.current || Math.abs(view.current.scale - fitValue) < 0.005) {
			// Fit -> 100% at the cursor (or twice the fit when the image is smaller than the window).
			zoomTo(fitValue < 0.95 ? 1 : fitValue * 2, event.clientX - rect.left, event.clientY - rect.top, true);
		} else fit(true);
	};

	// ------------------------------------------------------------ image

	const onLoad = (event: React.SyntheticEvent<HTMLImageElement>) => {
		const image = event.currentTarget;
		natural.current = { w: image.naturalWidth || 1, h: image.naturalHeight || 1 };
		const stage = stageRef.current;
		if (stage) {
			stage.style.width = `${natural.current.w}px`;
			stage.style.height = `${natural.current.h}px`;
		}
		fit(false);
		setStatus("ready");
	};
	const onError = () => {
		if (fallbackSrc && shown !== fallbackSrc) {
			setShown(fallbackSrc);
			return;
		}
		setStatus("error");
	};

	return (
		<div
			ref={surfaceRef}
			className={`viewer zoom-surface ${status} ${className}`}
			onPointerDown={onPointerDown}
			onPointerMove={onPointerMove}
			onPointerUp={endDrag}
			onPointerCancel={endDrag}
			onLostPointerCapture={endDrag}
			onDoubleClick={onDoubleClick}
		>
			<div ref={stageRef} className="viewer-stage zoom-stage">
				<img src={shown} alt={alt} draggable={false} onLoad={onLoad} onError={onError} decoding="async" />
			</div>
			{status === "loading" && (
				<div className="zoom-loading" aria-live="polite">
					<Spinner size={20} />
					<span className="small muted">Loading image</span>
				</div>
			)}
			{status === "error" && (
				<div className="viewer-error">
					<div className="col" style={{ alignItems: "center", gap: 8 }}>
						<ImageBroken size={22} />
						<span>The preview image could not be loaded.</span>
					</div>
				</div>
			)}
			{status === "ready" && (
				<div className="viewer-controls zoom-controls">
					<IconButton label="Zoom out" data-tip-key="Ctrl+-" size="sm" onClick={() => zoomTo(view.current.scale / STEP)} disabled={readout.atMin}>
						<MagnifyingGlassMinus size={15} />
					</IconButton>
					<button type="button" className="viewer-zoom zoom-readout num" onClick={() => zoomTo(1)} data-tip="Actual size" data-tip-desc="Shows the image at 100%. Double-click the image to switch between fit and 100%." aria-label={`Zoom ${readout.percent}%. Show at 100%`}>
						{readout.percent}%
					</button>
					<IconButton label="Zoom in" data-tip-key="Ctrl+=" size="sm" onClick={() => zoomTo(view.current.scale * STEP)} disabled={readout.atMax}>
						<MagnifyingGlassPlus size={15} />
					</IconButton>
					<IconButton label="Fit to window" data-tip-key="Ctrl+0" size="sm" onClick={() => fit(true)} disabled={readout.atFit}>
						<CornersOut size={15} />
					</IconButton>
				</div>
			)}
		</div>
	);
});
