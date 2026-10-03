import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

/**
 * One floating tooltip for the whole app, driven by attributes:
 *
 *   data-tip="Zoom in"            title (required)
 *   data-tip-key="Ctrl+="         keyboard shortcut, shown as a key cap
 *   data-tip-desc="…"             one or two sentences, wraps
 *   data-tip-side="right"         preferred side: top (default), bottom, right, left
 *
 * It is rendered in a portal with fixed coordinates, so scrolling panels and
 * overflow:hidden containers (tool rails, cards, tables) never clip it. It
 * appears after a short delay; once one is showing, moving to the next control
 * shows its tip almost at once, like native desktop apps.
 */

type Tip = { title: string; keys: string | null; desc: string | null; side: Side; anchor: DOMRect };
type Side = "top" | "bottom" | "right" | "left";

const SHOW_DELAY = 450;
const WARM_DELAY = 60;
const WARM_WINDOW = 500;
const GAP = 8;
const MARGIN = 8;

function tipTarget(node: EventTarget | null): HTMLElement | null {
	return node instanceof Element ? (node.closest("[data-tip]") as HTMLElement | null) : null;
}

function readTip(element: HTMLElement): Tip | null {
	const title = element.getAttribute("data-tip");
	if (!title) return null;
	const side = (element.getAttribute("data-tip-side") as Side | null) ?? "top";
	return { title, keys: element.getAttribute("data-tip-key"), desc: element.getAttribute("data-tip-desc"), side, anchor: element.getBoundingClientRect() };
}

export function TooltipLayer() {
	const [tip, setTip] = useState<Tip | null>(null);
	const [position, setPosition] = useState<{ left: number; top: number; side: Side } | null>(null);
	const boxRef = useRef<HTMLDivElement>(null);
	const current = useRef<HTMLElement | null>(null);
	const timer = useRef<number | undefined>(undefined);
	const lastHidden = useRef(0);
	// The control just pressed: its tip stays away until the pointer leaves it
	// (a menu button must not show its tip over the menu it opened).
	const pressed = useRef<HTMLElement | null>(null);

	useEffect(() => {
		const clear = () => window.clearTimeout(timer.current);
		const hide = () => {
			clear();
			if (current.current) lastHidden.current = performance.now();
			current.current = null;
			setTip(null);
		};
		const onPress = (event: PointerEvent) => {
			pressed.current = tipTarget(event.target);
			hide();
		};
		const schedule = (element: HTMLElement) => {
			clear();
			current.current = element;
			const warm = performance.now() - lastHidden.current < WARM_WINDOW;
			timer.current = window.setTimeout(() => {
				// The element may have left the page or lost its tip meanwhile.
				if (current.current !== element || !element.isConnected) return;
				const next = readTip(element);
				if (next) setTip(next);
			}, warm ? WARM_DELAY : SHOW_DELAY);
		};
		const onOver = (event: PointerEvent) => {
			if (event.pointerType === "touch") return;
			const element = tipTarget(event.target);
			if (element !== pressed.current) pressed.current = null;
			if (element === current.current) return;
			if (!element || element === pressed.current || element.getAttribute("aria-expanded") === "true") {
				hide();
				return;
			}
			if (current.current) lastHidden.current = performance.now();
			setTip(null);
			schedule(element);
		};
		const onFocus = (event: FocusEvent) => {
			const element = tipTarget(event.target);
			if (!element || !(event.target as HTMLElement).matches?.(":focus-visible")) return;
			schedule(element);
		};
		const onBlur = (event: FocusEvent) => {
			if (tipTarget(event.target) === current.current) hide();
		};
		const onLeaveWindow = (event: PointerEvent) => {
			if (!event.relatedTarget) hide();
		};
		document.addEventListener("pointerover", onOver, true);
		document.addEventListener("pointerout", onLeaveWindow, true);
		document.addEventListener("pointerdown", onPress, true);
		document.addEventListener("keydown", hide, true);
		document.addEventListener("focusin", onFocus, true);
		document.addEventListener("focusout", onBlur, true);
		window.addEventListener("scroll", hide, true);
		window.addEventListener("resize", hide);
		window.addEventListener("blur", hide);
		return () => {
			clear();
			document.removeEventListener("pointerover", onOver, true);
			document.removeEventListener("pointerout", onLeaveWindow, true);
			document.removeEventListener("pointerdown", onPress, true);
			document.removeEventListener("keydown", hide, true);
			document.removeEventListener("focusin", onFocus, true);
			document.removeEventListener("focusout", onBlur, true);
			window.removeEventListener("scroll", hide, true);
			window.removeEventListener("resize", hide);
			window.removeEventListener("blur", hide);
		};
	}, []);

	// Place the tip on its preferred side, flip when it does not fit, then keep it on screen.
	useLayoutEffect(() => {
		const box = boxRef.current;
		if (!tip || !box) {
			setPosition(null);
			return;
		}
		const { width, height } = box.getBoundingClientRect();
		const a = tip.anchor;
		const vw = window.innerWidth;
		const vh = window.innerHeight;
		const fits: Record<Side, boolean> = {
			top: a.top - GAP - height >= MARGIN,
			bottom: a.bottom + GAP + height <= vh - MARGIN,
			right: a.right + GAP + width <= vw - MARGIN,
			left: a.left - GAP - width >= MARGIN,
		};
		const opposite: Record<Side, Side> = { top: "bottom", bottom: "top", right: "left", left: "right" };
		const side = fits[tip.side] ? tip.side : fits[opposite[tip.side]] ? opposite[tip.side] : tip.side;
		let left = 0;
		let top = 0;
		if (side === "top" || side === "bottom") {
			left = a.left + a.width / 2 - width / 2;
			top = side === "top" ? a.top - GAP - height : a.bottom + GAP;
		} else {
			top = a.top + a.height / 2 - height / 2;
			left = side === "right" ? a.right + GAP : a.left - GAP - width;
		}
		left = Math.min(Math.max(MARGIN, left), vw - width - MARGIN);
		top = Math.min(Math.max(MARGIN, top), vh - height - MARGIN);
		setPosition({ left, top, side });
	}, [tip]);

	if (!tip) return null;
	return createPortal(
		<div
			ref={boxRef}
			className={`tooltip ${tip.desc ? "rich" : ""} side-${position?.side ?? tip.side}`}
			role="tooltip"
			style={{ left: position?.left ?? -9999, top: position?.top ?? -9999, visibility: position ? "visible" : "hidden" }}
		>
			<div className="tooltip-head">
				<span className="tooltip-title">{tip.title}</span>
				{tip.keys && (
					<span className="tooltip-keys">
						{tip.keys.split(" ").map((key) => (
							<kbd key={key}>{key}</kbd>
						))}
					</span>
				)}
			</div>
			{tip.desc && <div className="tooltip-desc">{tip.desc}</div>}
		</div>,
		document.body,
	);
}
