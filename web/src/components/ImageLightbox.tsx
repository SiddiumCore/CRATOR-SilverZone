import { ReactNode, useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";
import { CaretLeft, CaretRight, X } from "@phosphor-icons/react";
import { IconButton } from "../ui";
import { ZoomableImage, type ZoomHandle } from "./ZoomableImage";

export type LightboxItem = { id: string; src: string; fallbackSrc?: string; title: string };

/**
 * A large, zoomable preview of one image in a list. ←/→ step through the list,
 * Ctrl+= / Ctrl+- / Ctrl+0 zoom, Esc closes. It sits above dialogs, and its
 * Escape never reaches the dialog underneath.
 */
export function ImageLightbox<T extends LightboxItem>({
	items,
	index,
	onIndexChange,
	onClose,
	details,
	actions,
}: {
	items: T[];
	index: number;
	onIndexChange: (index: number) => void;
	onClose: () => void;
	/** Shown under the title (facts, badges). */
	details?: (item: T) => ReactNode;
	/** Shown at the right of the header, before the close button. */
	actions?: (item: T) => ReactNode;
}) {
	const titleId = useId();
	const boxRef = useRef<HTMLDivElement>(null);
	const zoomRef = useRef<ZoomHandle>(null);
	const item = items[Math.min(Math.max(0, index), items.length - 1)];
	const count = items.length;
	const latest = useRef({ index, count, onIndexChange, onClose });
	latest.current = { index, count, onIndexChange, onClose };

	// Focus moves in on open and back to the opener on close.
	useEffect(() => {
		const previous = document.activeElement as HTMLElement | null;
		boxRef.current?.focus();
		return () => previous?.focus?.();
	}, []);

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			const { index: at, count: total, onIndexChange: go, onClose: close } = latest.current;
			const mod = event.ctrlKey || event.metaKey;
			const zoom = zoomRef.current;
			if (event.key === "Escape") {
				// Capture on window runs before a dialog's document listener: only the lightbox closes.
				event.preventDefault();
				event.stopPropagation();
				close();
				return;
			}
			if (event.key === "Tab") {
				const box = boxRef.current;
				if (!box) return;
				const focusable = Array.from(box.querySelectorAll<HTMLElement>("button:not(:disabled), [href], input, [tabindex]:not([tabindex='-1'])"));
				if (!focusable.length) return;
				const first = focusable[0];
				const last = focusable[focusable.length - 1];
				const active = document.activeElement;
				if (event.shiftKey && (active === first || active === box)) {
					event.preventDefault();
					last.focus();
				} else if (!event.shiftKey && (active === last || !box.contains(active))) {
					event.preventDefault();
					first.focus();
				}
				return;
			}
			if (event.altKey) return;
			if (event.key === "=" || event.key === "+") {
				event.preventDefault();
				zoom?.zoomIn();
			} else if (event.key === "-" || event.key === "_") {
				event.preventDefault();
				zoom?.zoomOut();
			} else if (event.key === "0") {
				event.preventDefault();
				zoom?.fit();
			} else if (!mod && event.key === "ArrowLeft" && at > 0) {
				event.preventDefault();
				go(at - 1);
			} else if (!mod && event.key === "ArrowRight" && at < total - 1) {
				event.preventDefault();
				go(at + 1);
			}
		};
		window.addEventListener("keydown", onKey, true);
		return () => window.removeEventListener("keydown", onKey, true);
	}, []);

	if (!item) return null;
	return createPortal(
		<div className="lightbox-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
			<div ref={boxRef} className="lightbox" role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}>
				<header className="lightbox-head">
					<div className="lightbox-title">
						<h2 id={titleId} className="truncate" title={item.title}>
							{item.title}
						</h2>
						{details?.(item)}
					</div>
					<div className="lightbox-tools">
						{count > 1 && (
							<div className="lightbox-nav" role="group" aria-label="Browse">
								<IconButton label="Previous" data-tip-key="←" size="sm" onClick={() => onIndexChange(index - 1)} disabled={index <= 0}>
									<CaretLeft size={15} />
								</IconButton>
								<span className="xsmall muted num lightbox-count" aria-live="polite">
									{index + 1} of {count}
								</span>
								<IconButton label="Next" data-tip-key="→" size="sm" onClick={() => onIndexChange(index + 1)} disabled={index >= count - 1}>
									<CaretRight size={15} />
								</IconButton>
							</div>
						)}
						{actions?.(item)}
						<IconButton label="Close" data-tip-key="Esc" onClick={onClose}>
							<X size={16} />
						</IconButton>
					</div>
				</header>
				<ZoomableImage key={item.id} ref={zoomRef} src={item.src} fallbackSrc={item.fallbackSrc} alt={item.title} className="lightbox-image" />
			</div>
		</div>,
		document.body,
	);
}
