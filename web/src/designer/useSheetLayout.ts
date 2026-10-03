import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "../api/http";
import { layoutDesign, type Design, type LayoutElement, type LintItem, type SheetLayout } from "../api/design";

export type LayoutState = {
	/** Last good layout (kept while a broken design is being edited). */
	layout: SheetLayout | null;
	/** The design the layout was computed from (for optimistic translations). */
	source: Design | null;
	lint: LintItem[];
	/** Structural error from the server for the latest design, if any. */
	error: string | null;
	/** True until the first response arrives. */
	loading: boolean;
};

const keys = new WeakMap<object, string>();
function keyOf(value: object): string {
	let key = keys.get(value);
	if (key === undefined) {
		key = JSON.stringify(value);
		keys.set(value, key);
	}
	return key;
}

/** Reuse unchanged element objects so memoised SVG groups skip re-rendering. */
function share(previous: SheetLayout | null, next: SheetLayout): SheetLayout {
	if (!previous) return next;
	const old = new Map<string, LayoutElement>(previous.elements.map((el) => [el.id, el]));
	const elements = next.elements.map((el) => {
		const before = old.get(el.id);
		if (before && keyOf(before) === keyOf(el)) return before;
		return el;
	});
	const palette = keyOf(previous.palette) === keyOf(next.palette) ? previous.palette : next.palette;
	const markers = keyOf(previous.markers) === keyOf(next.markers) ? previous.markers : next.markers;
	return { ...next, elements, palette, markers };
}

/**
 * Live geometry for the canvas. At most one request is in flight; edits made
 * meanwhile are sent as soon as it returns, so responses always arrive in order.
 * `urgent.current = true` before an update skips the debounce (drops, undo...).
 */
export function useSheetLayout(design: Design | null, debounceMs = 120) {
	const [state, setState] = useState<LayoutState>({ layout: null, source: null, lint: [], error: null, loading: true });
	const latest = useRef<Design | null>(design);
	const requested = useRef<Design | null>(null);
	const inFlight = useRef(false);
	const mounted = useRef(true);
	const urgent = useRef(true);
	latest.current = design;

	useEffect(() => {
		mounted.current = true;
		return () => {
			mounted.current = false;
		};
	}, []);

	const run = useCallback(async () => {
		const target = latest.current;
		if (!target || target === requested.current) return;
		if (inFlight.current) return;
		inFlight.current = true;
		requested.current = target;
		try {
			const response = await layoutDesign(target);
			if (!mounted.current) return;
			setState((current) => {
				if (response.ok) return { layout: share(current.layout, response.layout), source: target, lint: response.lint, error: null, loading: false };
				return { ...current, lint: response.lint, error: response.error, loading: false };
			});
		} catch (error) {
			if (!mounted.current) return;
			requested.current = null;
			setState((current) => ({ ...current, error: errorMessage(error, "The live preview could not be updated."), loading: false }));
		} finally {
			inFlight.current = false;
			if (mounted.current && latest.current && latest.current !== requested.current && latest.current !== target) void run();
		}
	}, []);

	useEffect(() => {
		if (!design) return;
		const delay = urgent.current ? 0 : debounceMs;
		urgent.current = false;
		const timer = window.setTimeout(() => void run(), delay);
		return () => window.clearTimeout(timer);
	}, [design, debounceMs, run]);

	return { ...state, urgent };
}
