/**
 * Zoom steps shared by the template drawer and the sheet designer, so both behave the same.
 *
 * - Ctrl/⌘ + mouse wheel zooms in proportion to the wheel: one notch (100 px in Chrome and
 *   Edge, three lines in Firefox) is 10 %, a high-resolution wheel's smaller steps add up to
 *   the same 10 % per notch.
 * - A touchpad pinch arrives as wheel events with ctrlKey set although no Ctrl key is held
 *   (Chromium reports each one as deltaY = −100·ln(scale)): the sheet follows the fingers.
 * - No single event zooms more than 25 % (a fast spin, or events the browser merged).
 * - − / + buttons and Ctrl+= / Ctrl+- step through ZOOM_LEVELS.
 */

/** Preset zoom levels (percent) for − / + and the keyboard: never more than about a third apart where it matters. */
export const ZOOM_LEVELS = [5, 7, 10, 12, 15, 20, 25, 33, 40, 50, 60, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 350, 400, 500, 600, 800, 1000];

const NEAR = 1.06; // less than the smallest gap between two levels (75 to 80 %)

/** The preset level after `percent` going in (1) or out (-1), kept within [min, max]. */
export function nextZoomLevel(percent: number, direction: 1 | -1, min: number, max: number): number {
	// A level less than 6 % away counts as the current one, so every step visibly zooms
	// (from a fit at 32 %, + goes to 40 %, not 33 %).
	if (direction > 0) return Math.max(min, Math.min(max, ZOOM_LEVELS.find((level) => level > percent * NEAR) ?? max));
	let below: number | undefined;
	for (const level of ZOOM_LEVELS) if (level < percent / NEAR) below = level;
	return Math.min(max, Math.max(min, below ?? min));
}

const NOTCH_PX = 100; // one mouse-wheel notch in Chrome and Edge
const LINE_PX = NOTCH_PX / 3; // Firefox counts a notch as three lines
const NOTCH_ZOOM = Math.log(1.1); // one notch zooms 10 %
const PINCH_PER_PX = 0.01; // exp(−deltaY / 100) is the pinch's own scale change
const EVENT_LIMIT = Math.log(1.25);
// A pinch event is small; a mouse notch is 100 (some systems 120 or more).
const PINCH_MAX_DELTA = 50;

// Whether Ctrl is really held: a pinch sets ctrlKey on its wheel events only.
let ctrlHeld = false;
let watching = false;

function watchCtrl() {
	if (watching || typeof window === "undefined") return;
	watching = true;
	const update = (event: KeyboardEvent | PointerEvent) => {
		ctrlHeld = event.ctrlKey;
	};
	window.addEventListener("keydown", update, true);
	window.addEventListener("keyup", update, true);
	window.addEventListener("pointermove", update, true);
	window.addEventListener("pointerdown", update, true);
	window.addEventListener("blur", () => {
		ctrlHeld = false;
	});
}

watchCtrl();

/** True when the wheel event is a touchpad pinch (not Ctrl/⌘ held with a wheel or a two-finger scroll). */
export function isPinch(event: WheelEvent): boolean {
	return event.ctrlKey && !event.metaKey && !ctrlHeld && event.deltaMode === 0 && Math.abs(event.deltaY) < PINCH_MAX_DELTA;
}

/** The zoom factor of one Ctrl/⌘ + wheel or pinch event (see the module comment). */
export function wheelZoomFactor(event: WheelEvent): number {
	const pixels = event.deltaY * (event.deltaMode === 1 ? LINE_PX : event.deltaMode === 2 ? NOTCH_PX * 3 : 1);
	const step = isPinch(event) ? -pixels * PINCH_PER_PX : (-pixels / NOTCH_PX) * NOTCH_ZOOM;
	return Math.exp(Math.max(-EVENT_LIMIT, Math.min(EVENT_LIMIT, step)));
}
