import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowArcLeft, ArrowArcRight, CaretLeft, CheckCircle, Eye, FilePdf, FloppyDisk, Play, Printer, Scan, Warning, WarningCircle, X } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { designPdf, getDesignSchema, layoutDesign, previewDesignPng, saveDesign, startDesign, type Design, type DesignElement, type DesignSchema, type DesignStart, type ElementType, type Rect4 } from "../api/design";
import type { TemplateSummary } from "../api/platform";
import type { AlignEdge } from "../editor/Inspector";
import { href, navigate } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, IconButton, Notice, useConfirm } from "../ui";
import { PanelSplit, scrollLayerIntoView, ShortcutsDialog, useStoredState } from "../ui/workspace";
import { SHORTCUTS, typeLabel } from "./catalog";
import { Tabs } from "./controls";
import { ElementInspector, IssuesList, LayersList, MultiInspector, PageSettings, tabsFor, type ElementTab } from "./Inspector";
import {
	completeDesign,
	createElement,
	elementIsDefault,
	elementWithDefaults,
	findFreeSpot,
	isLocked,
	issuesByElement,
	keptOnDefaults,
	markerKeepOut,
	moveElement,
	NAMED_TYPES,
	nextQuestionNumber,
	num,
	pageSize,
	placeElement,
	QUESTION_TYPES,
	restoreResettable,
	shiftedBounds,
	SIZED_TYPES,
	snapValue,
	str,
	translationBetween,
	unionRect,
	uniqueId,
	uniqueName,
	usedNames,
	withLock,
} from "./model";
import { Palette } from "./Palette";
import { setAssetProbing } from "./SheetArt";
import { SheetCanvas, type CanvasApi } from "./SheetCanvas";
import { StartScreen } from "./StartScreen";
import { createViewStore, DESIGNER_SHORTCUTS, OptionsBar, StatusBar } from "./Toolbars";
import { useSheetLayout } from "./useSheetLayout";

const RAIL_KEY = "crator-designer-rail-expanded";

export function DesignerEditor({ templateId, preset }: { templateId: string | null; preset?: string | null }) {
	if (!templateId && !preset) return <StartScreen />;
	return <DesignerLoader key={`${templateId ?? ""}|${preset ?? ""}`} templateId={templateId} preset={preset ?? null} />;
}

// ------------------------------------------------------------------ loader

function DesignerLoader({ templateId, preset }: { templateId: string | null; preset: string | null }) {
	const [state, setState] = useState<{ schema: DesignSchema; start: DesignStart } | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [railExpanded] = useStoredState(RAIL_KEY, true);

	useEffect(() => {
		let cancelled = false;
		Promise.all([getDesignSchema(), startDesign(templateId ? { templateId } : preset && preset !== "blank" ? { preset } : {})])
			.then(([schema, start]) => {
				if (cancelled) return;
				setState({ schema, start: { ...start, design: completeDesign(start.design, schema) } });
			})
			.catch((loadError) => !cancelled && setError(errorMessage(loadError, "The sheet could not be opened.")));
		return () => {
			cancelled = true;
		};
	}, [templateId, preset]);

	if (error) {
		return (
			<div className="page">
				<div className="page-inner narrow">
					<Notice tone="error" title="This sheet could not be opened" action={<Button size="sm" onClick={() => navigate("templates")}>Back to templates</Button>}>
						{error}
					</Notice>
				</div>
			</div>
		);
	}
	if (!state) {
		// The same frame as the editor (rail width included), so nothing jumps when it opens.
		return (
			<div className="page full dz-root">
				<div className="topbar dz-topbar">
					<div className="skeleton" style={{ width: 260, height: 22 }} />
				</div>
				<div className="ws-options" />
				<div className="dz-layout">
					<div className="dz-rail-wrap">
						<nav className={`ws-rail ${railExpanded ? "expanded" : ""}`} aria-hidden />
					</div>
					<div className="dz-center">
						<div className="dz-loading-canvas">
							<div className="skeleton dz-loading-page" />
						</div>
						<div className="ws-status" />
					</div>
					<aside className="dz-inspector" />
				</div>
			</div>
		);
	}
	return <Designer schema={state.schema} start={state.start} />;
}

// ------------------------------------------------------------------ editor

type LowerTab = "layers" | "issues";
type History = { past: Design[]; future: Design[] };

/** Same content: used to drop an undo step when typing returns to where it started. */
const sameDesign = (a: Design, b: Design) => a === b || JSON.stringify(a) === JSON.stringify(b);

function Designer({ schema, start }: { schema: DesignSchema; start: DesignStart }) {
	const { toast, setPrefs } = useApp();
	const confirm = useConfirm();
	const [design, setDesignState] = useState<Design>(start.design);
	const designRef = useRef(design);
	const setDesign = useCallback((next: Design) => {
		designRef.current = next;
		setDesignState(next);
	}, []);
	const [history, setHistoryState] = useState<History>({ past: [], future: [] });
	const historyRef = useRef(history);
	const setHistory = useCallback((next: History) => {
		historyRef.current = next;
		setHistoryState(next);
	}, []);
	const [name, setName] = useState(start.name || "Untitled sheet");
	const [description, setDescription] = useState(start.description || "");
	const [templateId, setTemplateId] = useState<string | null>(start.templateId);
	const [starter, setStarter] = useState(!start.templateId && Boolean(start.sourceId));
	const [baseline, setBaseline] = useState({ design: start.design, name: start.name || "Untitled sheet", description: start.description || "" });
	const [selection, setSelection] = useState<string[]>([]);
	const [hidden, setHidden] = useState<Set<string>>(() => new Set());
	const [hoverId, setHoverId] = useState<string | null>(null);
	const [lowerTab, setLowerTab] = useState<LowerTab>("layers");
	const [elementTab, setElementTab] = useState<ElementTab>("content");
	const [focus, setFocus] = useState<{ id: string; nonce: number } | null>(null);
	const [showGuides, setShowGuides] = useStoredState("crator-designer-guides", true);
	const [snapOn, setSnapOn] = useStoredState("crator-designer-snap", true);
	const [railExpanded, setRailExpanded] = useStoredState(RAIL_KEY, true);
	const [shortcutsOpen, setShortcutsOpen] = useState(false);
	const [exact, setExact] = useState(false);
	const [exactUrl, setExactUrl] = useState<string | null>(null);
	const [exactLoading, setExactLoading] = useState(false);
	const [saving, setSaving] = useState(false);
	const [pdfBusy, setPdfBusy] = useState(false);
	const [saved, setSaved] = useState<TemplateSummary | null>(null);
	const [viewStore] = useState(createViewStore);
	const canvas = useRef<CanvasApi>(null);
	const lastCommit = useRef<{ key: string | null; time: number }>({ key: null, time: 0 });
	const liveStart = useRef<Design | null>(null);
	const clipboard = useRef<DesignElement[]>([]);
	const anchor = useRef<string | null>(null);
	const allowLeave = useRef(false);
	const hereRef = useRef(window.location.hash);

	useEffect(() => {
		// A user's saved template may carry its own logo file; starters and built-ins only reference placeholders.
		setAssetProbing(Boolean(start.templateId) && !start.builtin);
		return () => setAssetProbing(false);
	}, [start.templateId, start.builtin]);

	const layoutState = useSheetLayout(design);
	const { layout, lint, urgent } = layoutState;
	const page = useMemo(() => pageSize(design, schema), [design.page, schema]); // eslint-disable-line react-hooks/exhaustive-deps
	const byId = useMemo(() => new Map(design.elements.map((el) => [el.id, el])), [design.elements]);
	const selected = useMemo(() => selection.filter((id) => byId.has(id)), [selection, byId]);
	// The layers list follows a selection made on the page.
	const lastSelectedId = selected.length ? selected[selected.length - 1] : null;
	useEffect(() => scrollLayerIntoView(lastSelectedId), [lastSelectedId]);
	const selectedEls = useMemo(() => selected.map((id) => byId.get(id)!), [selected, byId]);
	const movable = useMemo(() => selected.filter((id) => !isLocked(byId.get(id))), [selected, byId]);
	const issues = useMemo(() => issuesByElement(lint), [lint]);
	const errorCount = lint.filter((item) => item.level === "error").length;
	const warningCount = lint.length - errorCount;
	const hiddenCount = useMemo(() => design.elements.filter((el) => hidden.has(el.id)).length, [design.elements, hidden]);
	const dirty = design !== baseline.design || name !== baseline.name || description !== baseline.description;
	const dirtyRef = useRef(dirty);
	dirtyRef.current = dirty;

	const layoutById = useMemo(() => new Map((layout?.elements ?? []).map((el) => [el.id, el])), [layout]);

	/** Element bounds in mm including optimistic moves made since the last layout. */
	const boundsOf = useCallback(
		(id: string): Rect4 | null => {
			const el = layoutById.get(id);
			const current = byId.get(id);
			if (!el || !current) return null;
			const rendered = layoutState.source?.elements.find((item) => item.id === id);
			const shift = rendered ? translationBetween(current, rendered, schema) : null;
			return shiftedBounds(el, shift ?? undefined);
		},
		[layoutById, byId, layoutState.source, schema],
	);

	const knownColumns = useMemo(() => {
		const names: string[] = [];
		for (const el of design.elements) {
			if (["id", "alpha", "date", "choice"].includes(el.type)) {
				const value = str(el, schema, "name");
				if (value && !names.includes(value)) names.push(value);
			}
		}
		for (const fallback of ["Roll", "Name"]) if (!names.includes(fallback)) names.push(fallback);
		return names;
	}, [design.elements, schema]);

	// ------------------------------------------------------------- history

	const commit = useCallback(
		(next: Design, options: { coalesce?: string; urgent?: boolean } = {}) => {
			const previous = designRef.current;
			if (next === previous) return;
			const now = Date.now();
			const key = options.coalesce ?? null;
			// A typing visit (edit:…) is one step however long it lasts; other runs (nudges, stepper clicks) merge while quick.
			const merge = key !== null && lastCommit.current.key === key && (key.startsWith("edit:") || now - lastCommit.current.time < 1200);
			const current = historyRef.current;
			let value = next;
			if (merge) {
				const base = current.past[current.past.length - 1];
				if (base && sameDesign(base, next)) {
					// Typed back to where the run started (Esc): no empty undo step is left behind.
					setHistory({ past: current.past.slice(0, -1), future: [] });
					lastCommit.current = { key: null, time: 0 };
					value = base;
				} else {
					setHistory({ past: current.past, future: [] });
					lastCommit.current = { key, time: now };
				}
			} else {
				setHistory({ past: [...current.past.slice(-119), previous], future: [] });
				lastCommit.current = { key, time: now };
			}
			if (options.urgent) urgent.current = true;
			setDesign(value);
		},
		[setDesign, setHistory, urgent],
	);

	const undo = useCallback(() => {
		const { past, future } = historyRef.current;
		if (!past.length) return;
		const previous = past[past.length - 1];
		setHistory({ past: past.slice(0, -1), future: [designRef.current, ...future] });
		lastCommit.current = { key: null, time: 0 };
		urgent.current = true;
		setDesign(previous);
	}, [setDesign, setHistory, urgent]);

	const redo = useCallback(() => {
		const { past, future } = historyRef.current;
		if (!future.length) return;
		const next = future[0];
		setHistory({ past: [...past, designRef.current], future: future.slice(1) });
		lastCommit.current = { key: null, time: 0 };
		urgent.current = true;
		setDesign(next);
	}, [setDesign, setHistory, urgent]);

	const updateElements = useCallback(
		(ids: string[], mutate: (el: DesignElement) => DesignElement, options: { coalesce?: string; urgent?: boolean } = {}) => {
			const current = designRef.current;
			const set = new Set(ids);
			let changed = false;
			const elements = current.elements.map((el) => {
				if (!set.has(el.id)) return el;
				const next = mutate(el);
				if (next !== el) changed = true;
				return next;
			});
			if (changed) commit({ ...current, elements }, options);
		},
		[commit],
	);

	const changeElement = useCallback(
		(id: string, patch: Partial<DesignElement>, coalesce?: string) => {
			updateElements([id], (el) => ({ ...el, ...patch }) as DesignElement, { coalesce });
		},
		[updateElements],
	);

	const changeDesign = useCallback((patch: Partial<Design>, coalesce?: string) => commit({ ...designRef.current, ...patch }, { coalesce, urgent: !coalesce }), [commit]);

	// ------------------------------------------------------------- selection

	const reveal = useCallback(
		(ids: string[]) => {
			const rect = unionRect(ids.map((id) => boundsOf(id)).filter((item): item is Rect4 => Boolean(item)));
			if (rect) canvas.current?.reveal(rect);
		},
		[boundsOf],
	);

	const openElement = useCallback(
		(id: string) => {
			const el = byId.get(id);
			if (!el) return;
			setSelection([id]);
			anchor.current = id;
			const textual = ["text", "instructions", "signature", "photo"].includes(el.type);
			const tab: ElementTab = textual ? "content" : NAMED_TYPES.includes(el.type) || QUESTION_TYPES.includes(el.type) ? (tabsFor(el.type).includes("data") ? "data" : "content") : "content";
			setElementTab(tab);
			setFocus({ id, nonce: Date.now() });
		},
		[byId],
	);

	/** Layers list order: top of the stack first. Shift selects a range, Ctrl adds or removes. */
	const selectFromLayers = (id: string, event: React.MouseEvent) => {
		const order = [...designRef.current.elements].reverse().map((el) => el.id);
		if (event.shiftKey && anchor.current) {
			const a = order.indexOf(anchor.current);
			const b = order.indexOf(id);
			if (a >= 0 && b >= 0) {
				const [from, to] = a < b ? [a, b] : [b, a];
				setSelection(order.slice(from, to + 1));
				return;
			}
		}
		if (event.ctrlKey || event.metaKey) setSelection((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
		else {
			setSelection([id]);
			reveal([id]);
		}
		anchor.current = id;
	};

	const selectAll = () => setSelection(designRef.current.elements.filter((el) => !isLocked(el) && !hidden.has(el.id)).map((el) => el.id));

	// ------------------------------------------------------------- add

	const occupiedRects = useCallback((): Rect4[] => {
		const rects: Rect4[] = [];
		for (const el of designRef.current.elements) {
			const bounds = boundsOf(el.id);
			if (bounds) rects.push(bounds);
		}
		return [...rects, ...markerKeepOut(designRef.current, page, schema.markerClearance ?? 3)];
	}, [boundsOf, page, schema.markerClearance]);

	const addElement = useCallback(
		async (type: ElementType, at?: [number, number]) => {
			const base = designRef.current;
			const draft = createElement(type, base, layout, schema);
			let box = { w: 40, h: 20, ox: 0, oy: 0 };
			try {
				const measured = await layoutDesign({ ...base, elements: [draft] });
				const bounds = measured.ok ? measured.layout.elements[0]?.bounds : null;
				if (bounds) box = { w: bounds[2], h: bounds[3], ox: bounds[0] - draft.x, oy: bounds[1] - draft.y };
			} catch {
				/* fall back to a nominal size */
			}
			const current = designRef.current;
			const frame = layout?.frame ?? [10.5, 10.5, page.width - 10.5, page.height - 10.5];
			const region: Rect4 = [frame[0] + 1, frame[1] + 1, frame[2] - frame[0] - 2, frame[3] - frame[1] - 2];
			let x: number;
			let y: number;
			if (at) {
				x = Math.min(Math.max(at[0] - box.w / 2, 0), Math.max(0, page.width - box.w));
				y = Math.min(Math.max(at[1] - Math.min(box.h / 2, 8), 0), Math.max(0, page.height - box.h));
			} else {
				const occupied = occupiedRects();
				const view = canvas.current?.visibleRect();
				let spot: [number, number] | null = null;
				if (view) {
					const x0 = Math.max(region[0], view[0]);
					const y0 = Math.max(region[1], view[1]);
					const x1 = Math.min(region[0] + region[2], view[0] + view[2]);
					const y1 = Math.min(region[1] + region[3], view[1] + view[3]);
					if (x1 - x0 > box.w && y1 - y0 > box.h) spot = findFreeSpot([x0, y0, x1 - x0, y1 - y0], box, occupied);
				}
				spot = spot ?? findFreeSpot(region, box, occupied);
				if (spot) [x, y] = spot;
				else {
					const visible = view ?? [0, 0, page.width, page.height];
					x = Math.max(region[0], visible[0] + visible[2] / 2 - box.w / 2);
					y = Math.max(region[1], visible[1] + visible[3] / 2 - box.h / 2);
				}
			}
			// The design may have changed while measuring: keep ids/names/numbers unique against the latest one.
			let el = draft;
			if (current !== base) el = { ...createElement(type, current, layout, schema), x: 0, y: 0 };
			el = placeElement(el, snapValue(x - box.ox), snapValue(y - box.oy), schema);
			commit({ ...current, elements: [...current.elements, el] }, { urgent: true });
			setSelection([el.id]);
			anchor.current = el.id;
			setElementTab("content");
			window.setTimeout(() => canvas.current?.reveal([el.x, el.y, box.w, box.h]), 0);
		},
		[layout, schema, page, occupiedRects, commit],
	);

	// ------------------------------------------------------------- edit actions

	/** Delete; locked elements are kept (with a short note). */
	const remove = useCallback(
		(ids: string[]) => {
			if (!ids.length) return;
			const current = designRef.current;
			const kept = current.elements.filter((el) => ids.includes(el.id) && isLocked(el)).length;
			const doomed = new Set(ids.filter((id) => !isLocked(current.elements.find((el) => el.id === id))));
			if (!doomed.size) {
				toast("info", ids.length === 1 ? "This element is locked" : "These elements are locked", "Unlock first to delete (Ctrl+/).");
				return;
			}
			commit({ ...current, elements: current.elements.filter((el) => !doomed.has(el.id)) }, { urgent: true });
			setSelection((list) => list.filter((id) => !doomed.has(id)));
			if (kept) toast("info", `${kept} locked element${kept === 1 ? " was" : "s were"} kept`, "Unlock to delete.");
		},
		[commit, toast],
	);

	/** Copies of elements with fresh ids, unique names and continued question numbers, placed beside the originals (unlocked). */
	const cloneInto = useCallback(
		(source: DesignElement[], current: Design, offset?: [number, number]): DesignElement[] => {
			const taken = new Set<string>();
			const used = usedNames(current, layout, schema);
			let working = current;
			const copies: DesignElement[] = [];
			for (const original of source) {
				const copy = withLock(JSON.parse(JSON.stringify(original)) as DesignElement, false);
				copy.id = uniqueId(working, original.type, taken);
				taken.add(copy.id);
				if (NAMED_TYPES.includes(copy.type) && typeof copy.name === "string" && copy.name) {
					const fresh = uniqueName(copy.name.replace(/_\d+$/, ""), used);
					copy.name = fresh;
					used.add(fresh.toLowerCase());
				}
				if (copy.prefill && typeof copy.prefill === "object") copy.prefill = { ...(copy.prefill as object) };
				if (QUESTION_TYPES.includes(copy.type)) {
					copy.start = nextQuestionNumber({ ...working, elements: [...working.elements, ...copies] }, schema, str(copy, schema, "prefix", "Q"));
				}
				copies.push(copy);
				working = { ...working, elements: [...working.elements, copy] };
			}
			// placement: beside the group (right, then below), else a small offset
			const group = unionRect(source.map((el) => boundsOf(el.id)).filter((item): item is Rect4 => Boolean(item)));
			let shift: [number, number] = offset ?? [5, 5];
			if (!offset && group) {
				const occupied = occupiedRects();
				const fits = (dx: number, dy: number) => {
					const moved: Rect4 = [group[0] + dx, group[1] + dy, group[2], group[3]];
					const inside = moved[0] >= 6 && moved[1] >= 6 && moved[0] + moved[2] <= page.width - 6 && moved[1] + moved[3] <= page.height - 6;
					return inside && !occupied.some((rect) => moved[0] < rect[0] + rect[2] + 1 && rect[0] < moved[0] + moved[2] + 1 && moved[1] < rect[1] + rect[3] + 1 && rect[1] < moved[1] + moved[3] + 1);
				};
				const candidates: Array<[number, number]> = [
					[group[2] + 4, 0],
					[0, group[3] + 4],
					[-(group[2] + 4), 0],
					[0, -(group[3] + 4)],
				];
				const beside = candidates.find(([dx, dy]) => fits(dx, dy));
				if (beside) shift = beside;
				else {
					const frame = layout?.frame ?? [10.5, 10.5, page.width - 10.5, page.height - 10.5];
					const spot = findFreeSpot([frame[0] + 1, frame[1] + 1, frame[2] - frame[0] - 2, frame[3] - frame[1] - 2], { w: group[2], h: group[3] }, occupied);
					shift = spot ? [spot[0] - group[0], spot[1] - group[1]] : [5, 5];
				}
			}
			return copies.map((copy) => moveElement(copy, snapValue(shift[0]), snapValue(shift[1]), schema));
		},
		[layout, schema, boundsOf, occupiedRects, page],
	);

	const duplicate = useCallback(
		(ids: string[]) => {
			const current = designRef.current;
			const source = current.elements.filter((el) => ids.includes(el.id));
			if (!source.length) return;
			const copies = cloneInto(source, current);
			commit({ ...current, elements: [...current.elements, ...copies] }, { urgent: true });
			setSelection(copies.map((el) => el.id));
		},
		[cloneInto, commit],
	);

	const paste = useCallback(() => {
		if (!clipboard.current.length) return;
		const current = designRef.current;
		const copies = cloneInto(clipboard.current, current);
		commit({ ...current, elements: [...current.elements, ...copies] }, { urgent: true });
		setSelection(copies.map((el) => el.id));
	}, [cloneInto, commit]);

	const nudge = useCallback(
		(ids: string[], dx: number, dy: number) => {
			const free = ids.filter((id) => !isLocked(designRef.current.elements.find((el) => el.id === id)));
			if (free.length) updateElements(free, (el) => moveElement(el, dx, dy, schema), { coalesce: `nudge:${free.join(",")}` });
		},
		[updateElements, schema],
	);

	/** Bring to front / send to back, keeping the order among the moved elements. */
	const reorder = useCallback(
		(ids: string[], where: "front" | "back") => {
			const set = new Set(ids);
			const current = designRef.current;
			const moving = current.elements.filter((el) => set.has(el.id));
			if (!moving.length) return;
			const rest = current.elements.filter((el) => !set.has(el.id));
			const elements = where === "front" ? [...rest, ...moving] : [...moving, ...rest];
			if (elements.every((el, index) => el === current.elements[index])) return;
			commit({ ...current, elements }, { urgent: true });
		},
		[commit],
	);

	const align = useCallback(
		(edge: AlignEdge) => {
			const rects = new Map(movable.map((id) => [id, boundsOf(id)] as const).filter((entry): entry is [string, Rect4] => Boolean(entry[1])));
			if (rects.size < 2) return;
			const group = unionRect(Array.from(rects.values()))!;
			updateElements(
				Array.from(rects.keys()),
				(el) => {
					const rect = rects.get(el.id)!;
					let dx = 0;
					let dy = 0;
					if (edge === "left") dx = group[0] - rect[0];
					if (edge === "right") dx = group[0] + group[2] - (rect[0] + rect[2]);
					if (edge === "center") dx = group[0] + group[2] / 2 - (rect[0] + rect[2] / 2);
					if (edge === "top") dy = group[1] - rect[1];
					if (edge === "bottom") dy = group[1] + group[3] - (rect[1] + rect[3]);
					if (edge === "middle") dy = group[1] + group[3] / 2 - (rect[1] + rect[3] / 2);
					return dx || dy ? moveElement(el, Number(dx.toFixed(2)), Number(dy.toFixed(2)), schema) : el;
				},
				{ urgent: true },
			);
		},
		[movable, boundsOf, updateElements, schema],
	);

	const distribute = useCallback(
		(axis: "x" | "y") => {
			const entries = movable.map((id) => [id, boundsOf(id)] as const).filter((entry): entry is [string, Rect4] => Boolean(entry[1]));
			if (entries.length < 3) return;
			const i = axis === "x" ? 0 : 1;
			entries.sort((a, b) => a[1][i] - b[1][i]);
			const first = entries[0][1];
			const last = entries[entries.length - 1][1];
			const total = entries.reduce((sum, [, rect]) => sum + rect[i + 2], 0);
			const gap = (last[i] + last[i + 2] - first[i] - total) / (entries.length - 1);
			const targets = new Map<string, number>();
			let cursor = first[i];
			for (const [id, rect] of entries) {
				targets.set(id, cursor - rect[i]);
				cursor += rect[i + 2] + gap;
			}
			updateElements(
				entries.map(([id]) => id),
				(el) => {
					const delta = Number((targets.get(el.id) ?? 0).toFixed(2));
					return delta ? moveElement(el, axis === "x" ? delta : 0, axis === "y" ? delta : 0, schema) : el;
				},
				{ urgent: true },
			);
		},
		[movable, boundsOf, updateElements, schema],
	);

	/** Unlocked, resizable elements after the first selected one (the reference for Match size). */
	const matchTargets = useMemo(() => selected.slice(1).filter((id) => {
		const el = byId.get(id);
		return el && !isLocked(el) && (SIZED_TYPES.includes(el.type) || el.type === "qr");
	}), [selected, byId]);

	const matchSize = useCallback(
		(dimension: "width" | "height") => {
			const reference = selected[0] ? boundsOf(selected[0]) : null;
			if (!reference) return;
			const deltas = new Map<string, number>();
			for (const id of matchTargets) {
				const rect = boundsOf(id);
				if (!rect) continue;
				const delta = dimension === "width" ? reference[2] - rect[2] : reference[3] - rect[3];
				if (Math.abs(delta) > 0.001) deltas.set(id, delta);
			}
			updateElements(
				Array.from(deltas.keys()),
				(el) => {
					const delta = deltas.get(el.id)!;
					// Drawn sizes match (heading bands and quiet zones included); a QR code stays square.
					if (el.type === "qr") return { ...el, size: Number(Math.max(5, num(el, schema, "size", 20) + delta).toFixed(2)) };
					const key = dimension === "width" ? "w" : "h";
					return { ...el, [key]: Number(Math.max(0.5, num(el, schema, key, key === "w" ? 40 : 10) + delta).toFixed(2)) };
				},
				{ urgent: true },
			);
		},
		[selected, matchTargets, boundsOf, updateElements, schema],
	);

	/** Lock or unlock; `quiet` from the Layers padlock, which shows the result where it was clicked. */
	const toggleLock = useCallback(
		(ids: string[], quiet = false) => {
			if (!ids.length) return;
			const lock = ids.some((id) => !isLocked(byId.get(id)));
			updateElements(ids, (el) => withLock(el, lock));
			if (quiet) return;
			toast(
				"info",
				lock ? (ids.length === 1 ? "Locked in place" : `Locked ${ids.length} elements`) : ids.length === 1 ? "Unlocked" : `Unlocked ${ids.length} elements`,
				lock ? "Clicks on the page now pass through to the elements beneath. Unlock from Layers or press Ctrl+/." : undefined,
			);
		},
		[byId, updateElements, toast],
	);

	const toggleHidden = useCallback((ids: string[]) => {
		if (!ids.length) return;
		setHidden((current) => {
			const next = new Set(current);
			const hide = ids.some((id) => !current.has(id));
			for (const id of ids) {
				if (hide) next.add(id);
				else next.delete(id);
			}
			return next;
		});
	}, []);

	// ------------------------------------------------------------- defaults

	const restoreElementDefaults = (id: string) => {
		const before = byId.get(id);
		if (!before) return;
		const next = elementWithDefaults(before, schema);
		if (next === before) return;
		updateElements([id], () => next, { urgent: true });
		// Undo puts back exactly what was reset, even after other edits.
		toast("success", "Defaults restored", keptOnDefaults(before.type), { label: "Undo", onClick: () => updateElements([id], (current) => restoreResettable(current, before, schema), { urgent: true }) });
	};

	const restorePageDefaults = (part: "page" | "markers" | "theme") => {
		const before = designRef.current[part];
		changeDesign({ [part]: { ...schema[part] } } as Partial<Design>);
		toast("success", "Defaults restored", undefined, { label: "Undo", onClick: () => changeDesign({ [part]: before } as Partial<Design>) });
	};

	// ------------------------------------------------------------- canvas callbacks

	const onMoveCommit = useCallback(
		(ids: string[], dx: number, dy: number) => updateElements(ids, (el) => moveElement(el, dx, dy, schema), { urgent: true }),
		[updateElements, schema],
	);

	const onGeometryLive = useCallback(
		(id: string, patch: Partial<DesignElement>) => {
			if (!liveStart.current) liveStart.current = designRef.current;
			const current = designRef.current;
			urgent.current = true;
			setDesign({ ...current, elements: current.elements.map((el) => (el.id === id ? ({ ...el, ...patch } as DesignElement) : el)) });
		},
		[setDesign, urgent],
	);

	const onGeometryCommit = useCallback(() => {
		const before = liveStart.current;
		liveStart.current = null;
		if (!before || before === designRef.current) return;
		const current = historyRef.current;
		setHistory({ past: [...current.past.slice(-119), before], future: [] });
		lastCommit.current = { key: null, time: 0 };
	}, [setHistory]);

	const onCanvasSelect = useCallback((ids: string[]) => {
		setSelection(ids);
		if (ids.length === 1) anchor.current = ids[0];
	}, []);

	// ------------------------------------------------------------- save / pdf / preview

	const flushInputs = () => {
		const active = document.activeElement as HTMLElement | null;
		if (active && active.closest("input, textarea, select")) active.blur();
	};

	const savingRef = useRef(false);
	const save = useCallback(async (): Promise<string | null> => {
		// One save at a time: repeated Ctrl+S must not create duplicate templates.
		if (savingRef.current) return null;
		flushInputs();
		const current = designRef.current;
		const upToDate = layoutState.source === current;
		const errors = upToDate ? lint.filter((item) => item.level === "error") : [];
		if (errors.length) {
			toast("error", `Fix ${errors.length} problem${errors.length === 1 ? "" : "s"} before saving`, errors.slice(0, 2).map((item) => item.message).join(" · "));
			setLowerTab("issues");
			return null;
		}
		const finalName = name.trim() || "Untitled sheet";
		savingRef.current = true;
		setSaving(true);
		try {
			const response = await saveDesign({ design: { ...current, name: finalName, description }, name: finalName, description, templateId });
			const id = response.template.id;
			setTemplateId(id);
			setStarter(false);
			setName(finalName);
			setBaseline({ design: current, name: finalName, description });
			const target = href(`templates/design/${id}`);
			if (window.location.hash !== target) {
				window.history.replaceState(null, "", target);
				hereRef.current = target;
			}
			toast("success", "Saved to your templates", response.template.name);
			setSaved(response.template);
			return id;
		} catch (error) {
			toast("error", "Not saved", errorMessage(error));
			if (/fix these/i.test(errorMessage(error))) setLowerTab("issues");
			return null;
		} finally {
			savingRef.current = false;
			setSaving(false);
		}
	}, [layoutState.source, lint, name, description, templateId, toast]);

	const previewPdf = useCallback(async () => {
		flushInputs();
		const win = window.open("", "_blank");
		if (win) {
			win.document.title = "Preparing PDF…";
			win.document.body.innerHTML = "<p style=\"font:14px system-ui,sans-serif;color:#555;padding:32px\">Preparing the PDF preview…</p>";
		}
		setPdfBusy(true);
		try {
			const blob = await designPdf(designRef.current, name.trim() || "sheet");
			const url = URL.createObjectURL(blob);
			if (win && !win.closed) win.location.href = url;
			else {
				const link = document.createElement("a");
				link.href = url;
				link.target = "_blank";
				link.rel = "noopener";
				link.click();
			}
			window.setTimeout(() => URL.revokeObjectURL(url), 120000);
		} catch (error) {
			win?.close();
			toast("error", "PDF preview failed", errorMessage(error));
		} finally {
			setPdfBusy(false);
		}
	}, [name, toast]);

	useEffect(() => {
		if (!exact) return;
		const controller = new AbortController();
		const timer = window.setTimeout(() => {
			setExactLoading(true);
			previewDesignPng(design, Math.round(Math.min(2400, Math.max(1000, page.width * 7.5))), controller.signal)
				.then((blob) => {
					const url = URL.createObjectURL(blob);
					setExactUrl((previous) => {
						if (previous) URL.revokeObjectURL(previous);
						return url;
					});
				})
				.catch((error) => {
					if (controller.signal.aborted) return;
					toast("error", "Exact preview failed", errorMessage(error));
					setExact(false);
				})
				.finally(() => !controller.signal.aborted && setExactLoading(false));
		}, 250);
		return () => {
			window.clearTimeout(timer);
			controller.abort();
		};
	}, [exact, design, page.width, toast]);

	useEffect(() => () => setExactUrl((previous) => (previous && URL.revokeObjectURL(previous), null)), []);

	// ------------------------------------------------------------- leaving

	useEffect(() => {
		if (!dirty) return;
		const handler = (event: BeforeUnloadEvent) => {
			event.preventDefault();
			event.returnValue = "";
		};
		window.addEventListener("beforeunload", handler);
		return () => window.removeEventListener("beforeunload", handler);
	}, [dirty]);

	useEffect(() => {
		// Fragment navigation fires `popstate` synchronously, before the queued
		// `hashchange` the router listens to. Restoring the URL there means the
		// route never changes and the editor stays mounted while we ask.
		const onNavigate = () => {
			const target = window.location.hash;
			if (allowLeave.current || !dirtyRef.current || target === hereRef.current) return;
			window.history.replaceState(null, "", hereRef.current);
			void confirm({ title: "Leave without saving?", body: "Your changes to this sheet will be lost.", confirmLabel: "Leave", cancelLabel: "Keep editing", danger: true }).then((ok) => {
				if (!ok) return;
				allowLeave.current = true;
				window.location.hash = target;
			});
		};
		window.addEventListener("popstate", onNavigate);
		window.addEventListener("hashchange", onNavigate);
		return () => {
			window.removeEventListener("popstate", onNavigate);
			window.removeEventListener("hashchange", onNavigate);
		};
	}, [confirm]);

	const leave = useCallback(
		async (path: string, query?: Record<string, string>) => {
			if (dirtyRef.current) {
				const ok = await confirm({ title: "Leave without saving?", body: "Your changes to this sheet will be lost.", confirmLabel: "Leave", cancelLabel: "Keep editing", danger: true });
				if (!ok) return;
			}
			allowLeave.current = true;
			navigate(path, query);
		},
		[confirm],
	);

	const goPrint = useCallback(async () => {
		let id = templateId;
		if (dirtyRef.current || !id) {
			const ok = await confirm({ title: "Save before printing?", body: "Printing uses the saved template. Your latest changes will be saved first.", confirmLabel: "Save and print" });
			if (!ok) return;
			id = await save();
			if (!id) return;
		}
		allowLeave.current = true;
		navigate(`templates/print/${id}`);
	}, [templateId, confirm, save]);

	useEffect(() => {
		if (!saved) return;
		const timer = window.setTimeout(() => setSaved(null), 9000);
		return () => window.clearTimeout(timer);
	}, [saved]);

	// ------------------------------------------------------------- keyboard

	useEffect(() => {
		const onKey = (event: KeyboardEvent) => {
			// Keys pressed inside a dialog (shortcuts, confirm) belong to the dialog.
			if (document.querySelector(".dialog-backdrop")) return;
			const target = event.target as HTMLElement;
			const typing = Boolean(target.closest?.("input, textarea, select, [contenteditable]"));
			const mod = event.ctrlKey || event.metaKey;
			const key = event.key.toLowerCase();
			if (mod && key === "s") {
				event.preventDefault();
				void save();
				return;
			}
			if (typing) return;
			// View
			if (mod && (key === "=" || key === "+")) {
				event.preventDefault();
				canvas.current?.zoomBy(1.25);
				return;
			}
			if (mod && (key === "-" || key === "_")) {
				event.preventDefault();
				canvas.current?.zoomBy(1 / 1.25);
				return;
			}
			if (mod && (event.code === "Digit0" || event.code === "Numpad0" || key === "0")) {
				event.preventDefault();
				canvas.current?.fit();
				return;
			}
			// 100%: Ctrl+1 as in desktop tools, Shift+0 where the browser keeps Ctrl+1 for tabs.
			if ((mod && (event.code === "Digit1" || event.code === "Numpad1" || key === "1")) || (event.shiftKey && !mod && !event.altKey && event.code === "Digit0" && !typing)) {
				event.preventDefault();
				canvas.current?.actual();
				return;
			}
			if (event.key === "?" && !mod) {
				event.preventDefault();
				setShortcutsOpen(true);
				return;
			}
			// Edit
			if (mod && key === "z") {
				event.preventDefault();
				if (event.shiftKey) redo();
				else undo();
				return;
			}
			if (mod && key === "y") {
				event.preventDefault();
				redo();
				return;
			}
			if (mod && key === "d") {
				event.preventDefault();
				duplicate(selected);
				return;
			}
			if (mod && key === "c" && selected.length) {
				clipboard.current = designRef.current.elements.filter((el) => selected.includes(el.id));
				return;
			}
			if (mod && key === "v") {
				event.preventDefault();
				paste();
				return;
			}
			if (mod && key === "a") {
				event.preventDefault();
				selectAll();
				return;
			}
			if (event.key === "Escape") {
				if (exact) setExact(false);
				else if (selected.length) setSelection([]);
				return;
			}
			if (exact) return;
			if (mod && (key === "/" || event.code === "Slash")) {
				event.preventDefault();
				toggleLock(selected);
				return;
			}
			if (mod && (event.code === "BracketRight" || event.code === "BracketLeft")) {
				event.preventDefault();
				reorder(selected, event.code === "BracketRight" ? "front" : "back");
				return;
			}
			// Arrange (Alt + letter, by physical key so it works on every keyboard layout)
			if (event.altKey && !mod) {
				if (event.shiftKey && (event.code === "KeyH" || event.code === "KeyV")) {
					event.preventDefault();
					distribute(event.code === "KeyH" ? "x" : "y");
					return;
				}
				const edges: Record<string, AlignEdge> = { KeyA: "left", KeyD: "right", KeyH: "center", KeyW: "top", KeyS: "bottom", KeyV: "middle" };
				if (edges[event.code]) {
					event.preventDefault();
					align(edges[event.code]);
				}
				return;
			}
			if ((event.key === "Delete" || event.key === "Backspace") && selected.length) {
				event.preventDefault();
				remove(selected);
				return;
			}
			// Arrow keys and letters belong to tabs, menus and the inspector while they have focus.
			if (target.closest?.(".dz-flyout, [role='tablist'], [role='menu'], .segmented")) return;
			if (event.key.startsWith("Arrow") && selected.length) {
				event.preventDefault();
				const step = event.shiftKey ? 5 : 0.5;
				const dx = event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0;
				const dy = event.key === "ArrowUp" ? -step : event.key === "ArrowDown" ? step : 0;
				nudge(selected, dx, dy);
				return;
			}
			if (!mod && !event.altKey && !event.shiftKey && SHORTCUTS[key]) {
				event.preventDefault();
				void addElement(SHORTCUTS[key]);
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	});

	// ------------------------------------------------------------- render

	const single = selected.length === 1 ? byId.get(selected[0]) : undefined;
	const showIssues = () => setLowerTab("issues");
	const statusPill = layoutState.error ? (
		<button type="button" className="dz-status error" onClick={showIssues} data-tip="Show issues" data-tip-side="bottom">
			<WarningCircle size={14} weight="fill" /> Needs a fix
		</button>
	) : errorCount ? (
		<button type="button" className="dz-status error" onClick={showIssues} data-tip="Show issues" data-tip-desc="Errors must be fixed before saving." data-tip-side="bottom">
			<WarningCircle size={14} weight="fill" /> {errorCount} {errorCount === 1 ? "error" : "errors"}
		</button>
	) : warningCount ? (
		<button type="button" className="dz-status warning" onClick={showIssues} data-tip="Show issues" data-tip-desc="Warnings do not stop saving; check them before printing." data-tip-side="bottom">
			<Warning size={14} weight="fill" /> {warningCount} {warningCount === 1 ? "warning" : "warnings"}
		</button>
	) : (
		<button type="button" className="dz-status ok" onClick={showIssues} data-tip="Show issues" data-tip-side="bottom">
			<CheckCircle size={14} weight="fill" /> No issues
		</button>
	);

	const emptyHint =
		!layoutState.loading && design.elements.length === 0 ? (
			<div className="dz-empty-card">
				<strong>An empty page</strong>
				<span>Pick blocks from the rail on the left, or drag them onto the page. A roll number and a block of questions make a complete sheet.</span>
				<div className="row" style={{ justifyContent: "center" }}>
					<Button size="sm" onClick={() => void addElement("id")} data-tip="Add a roll number" data-tip-key="R">
						Add roll number
					</Button>
					<Button size="sm" variant="primary" onClick={() => void addElement("mcq")} data-tip="Add questions" data-tip-key="M">
						Add questions
					</Button>
				</div>
			</div>
		) : null;

	const lockedSelected = selected.length - movable.length;
	const statusHint = exact
		? "Exact print preview · Esc to edit"
		: selected.length
			? `${selected.length} selected${lockedSelected ? ` · ${lockedSelected} locked` : ""} · arrows nudge 0.5 mm (Shift 5 mm)`
			: `${design.elements.length} element${design.elements.length === 1 ? "" : "s"}${hiddenCount ? ` · ${hiddenCount} hidden` : ""} · ? for shortcuts`;
	const sizeName = design.page.size === "custom" ? "Custom" : design.page.size;
	const idle = `${sizeName} · ${Number(page.width.toFixed(1))} × ${Number(page.height.toFixed(1))} mm`;

	const typeSummary = (() => {
		const counts = new Map<string, number>();
		for (const el of selectedEls) counts.set(typeLabel(el.type), (counts.get(typeLabel(el.type)) ?? 0) + 1);
		return Array.from(counts.entries())
			.map(([label, count]) => `${count} × ${label}`)
			.join(" · ");
	})();

	const properties = single ? (
		<ElementInspector
			key={single.id}
			el={single}
			schema={schema}
			layoutEl={layoutById.get(single.id)}
			issues={[...(issues.get(single.id)?.errors ?? []), ...(issues.get(single.id)?.warnings ?? [])]}
			tab={elementTab}
			onTab={setElementTab}
			onChange={(patch, coalesce) => changeElement(single.id, patch, coalesce)}
			onDuplicate={() => duplicate([single.id])}
			onDelete={() => remove([single.id])}
			onFront={() => reorder([single.id], "front")}
			onBack={() => reorder([single.id], "back")}
			onToggleLock={() => toggleLock([single.id])}
			isDefault={elementIsDefault(single, schema)}
			onDefaults={() => restoreElementDefaults(single.id)}
			keptText={keptOnDefaults(single.type)}
			knownColumns={knownColumns}
			focus={focus}
		/>
	) : selected.length > 1 ? (
		<MultiInspector
			count={selected.length}
			summary={typeSummary}
			movable={movable.length}
			resizable={matchTargets.length}
			allLocked={movable.length === 0}
			onAlign={align}
			onDistribute={distribute}
			onMatch={matchSize}
			onToggleLock={() => toggleLock(selected)}
			onDuplicate={() => duplicate(selected)}
			onDelete={() => remove(selected)}
		/>
	) : (
		<PageSettings design={design} schema={schema} description={description} onDescription={setDescription} onChange={changeDesign} onDefaults={restorePageDefaults} />
	);

	const lowerPanel = (
		<>
			<div className="ws-panel-head dz-lower-head">
				<div className="dz-lower-tabs">
					<Tabs
						ariaLabel="Layers and issues"
						value={lowerTab}
						onChange={setLowerTab}
						tabs={[
							{ value: "layers", label: "Layers", badge: <span className="dz-tab-count">{design.elements.length}</span> },
							{ value: "issues", label: "Issues", badge: <span className={`dz-tab-count ${errorCount ? "error" : warningCount ? "warning" : "ok"}`}>{lint.length}</span> },
						]}
					/>
				</div>
				<span className="ws-options-spacer" />
				{lowerTab === "layers" && hiddenCount > 0 && (
					<Button size="sm" variant="ghost" icon={<Eye size={13} />} onClick={() => setHidden(new Set())} data-tip="Show all" data-tip-desc={`${hiddenCount} element${hiddenCount === 1 ? " is" : "s are"} hidden while editing.`}>
						Show all
					</Button>
				)}
			</div>
			<div className="ws-panel-body">
				{lowerTab === "layers" ? (
					<LayersList
						design={design}
						schema={schema}
						selection={selected}
						issues={issues}
						hidden={hidden}
						onSelect={selectFromLayers}
						onHover={setHoverId}
						onToggleLock={(id) => toggleLock([id], true)}
						onToggleHidden={(id) => toggleHidden([id])}
						onReveal={(id) => {
							const rect = boundsOf(id);
							if (rect) canvas.current?.focusRect(rect);
						}}
					/>
				) : (
					<IssuesList
						lint={layoutState.error && !lint.length ? [{ level: "error", element: null, message: layoutState.error }] : lint}
						design={design}
						schema={schema}
						onSelect={(id) => {
							setSelection([id]);
							anchor.current = id;
							reveal([id]);
						}}
					/>
				)}
			</div>
		</>
	);

	return (
		<div className="page full dz-root">
			<header className="topbar dz-topbar">
				<IconButton label="Back to templates" tipSide="bottom" onClick={() => void leave("templates")}>
					<CaretLeft size={16} />
				</IconButton>
				<div className="dz-title">
					<input
						className="dz-name-input"
						value={name}
						onChange={(event) => setName(event.target.value)}
						onBlur={() => !name.trim() && setName(baseline.name || "Untitled sheet")}
						onKeyDown={(event) => event.key === "Enter" && (event.target as HTMLInputElement).blur()}
						aria-label="Sheet name"
						spellCheck={false}
						maxLength={120}
						style={{ width: `${Math.min(36, Math.max(8, name.length + 1))}ch` }}
						data-tip="Sheet name"
						data-tip-desc="Shown in the template library. Click to rename."
						data-tip-side="bottom"
					/>
					{dirty ? <span className="badge review">Unsaved</span> : templateId ? <span className="badge ok">Saved</span> : <span className="badge outline">New</span>}
					{starter && <span className="dz-starter-note">Starter · saving makes your own copy</span>}
				</div>
				<div className="topbar-actions">
					{statusPill}
					<span className="dz-sep" aria-hidden />
					<IconButton label="Undo" data-tip-key="Ctrl+Z" tipSide="bottom" onClick={undo} disabled={!history.past.length}>
						<ArrowArcLeft size={16} />
					</IconButton>
					<IconButton label="Redo" data-tip-key="Ctrl+Shift+Z" tipSide="bottom" onClick={redo} disabled={!history.future.length}>
						<ArrowArcRight size={16} />
					</IconButton>
					<span className="dz-sep" aria-hidden />
					<IconButton
						label={exact ? "Back to editing" : "Exact preview"}
						data-tip-key={exact ? "Esc" : undefined}
						data-tip-desc={exact ? undefined : "Shows the page drawn by the print engine, exactly as it prints."}
						tipSide="bottom"
						active={exact}
						onClick={() => setExact((value) => !value)}
						aria-pressed={exact}
					>
						<Scan size={16} />
					</IconButton>
					<Button size="sm" icon={<FilePdf size={15} />} onClick={() => void previewPdf()} loading={pdfBusy} data-tip="Preview PDF" data-tip-desc="Opens the print PDF of this sheet in a new tab." data-tip-side="bottom">
						Preview PDF
					</Button>
					{templateId && (
						<Button size="sm" icon={<Printer size={15} />} onClick={() => void goPrint()} data-tip="Print sheets" data-tip-desc="Blank sheets with serials, or one per candidate from a CSV/XLSX list." data-tip-side="bottom">
							Print
						</Button>
					)}
					<Button size="sm" variant="primary" icon={<FloppyDisk size={15} />} onClick={() => void save()} loading={saving} data-tip="Save" data-tip-key="Ctrl+S" data-tip-side="bottom">
						Save
					</Button>
				</div>
			</header>
			<OptionsBar
				exact={exact}
				selected={selectedEls}
				schema={schema}
				boundsOf={boundsOf}
				hidden={hidden}
				movable={movable.length}
				resizable={matchTargets.length}
				onGeometry={(id, patch, coalesce) => changeElement(id, patch, coalesce)}
				onAlign={align}
				onDistribute={distribute}
				onMatch={matchSize}
				onToggleLock={() => toggleLock(selected)}
				onToggleHidden={() => toggleHidden(selected)}
				onDuplicate={() => duplicate(selected)}
				onDelete={() => remove(selected)}
				onFront={() => reorder(selected, "front")}
				onBack={() => reorder(selected, "back")}
				snapOn={snapOn}
				onSnap={() => setSnapOn((value) => !value)}
				guidesOn={showGuides}
				onGuides={() => setShowGuides((value) => !value)}
				onShortcuts={() => setShortcutsOpen(true)}
			/>
			<div className="dz-layout">
				<Palette onAdd={(type) => void addElement(type)} disabled={exact} expanded={railExpanded} onToggle={() => setRailExpanded((value) => !value)} />
				<div className="dz-center">
					{saved && (
						<div className="dz-saved-bar" role="status">
							<CheckCircle size={16} weight="fill" />
							<span>
								Saved to your templates as <strong>{saved.name}</strong>
							</span>
							<Button size="sm" variant="ghost" icon={<Printer size={14} />} onClick={() => void goPrint()}>
								Print sheets
							</Button>
							<Button
								size="sm"
								variant="ghost"
								icon={<Play size={14} />}
								onClick={() => {
									setPrefs({ templateId: saved.id });
									void leave("process");
								}}
							>
								Use for processing
							</Button>
							<IconButton label="Dismiss" size="sm" onClick={() => setSaved(null)}>
								<X size={13} />
							</IconButton>
						</div>
					)}
					<SheetCanvas
						ref={canvas}
						design={design}
						schema={schema}
						layoutState={layoutState}
						page={page}
						selection={selected}
						hoverId={hoverId}
						issues={issues}
						showGuides={showGuides}
						hidden={hidden}
						snap={snapOn}
						exact={exact}
						exactUrl={exactUrl}
						exactLoading={exactLoading}
						onExitExact={() => setExact(false)}
						onSelect={onCanvasSelect}
						onMoveCommit={onMoveCommit}
						onGeometryLive={onGeometryLive}
						onGeometryCommit={onGeometryCommit}
						onDropNew={(type, point) => void addElement(type, point)}
						onOpenElement={openElement}
						onScale={viewStore.setScale}
						onCursor={viewStore.setCursor}
						emptyHint={emptyHint}
					/>
					<StatusBar store={viewStore} canvas={canvas} idle={idle} hint={statusHint} />
				</div>
				<aside className="dz-inspector" aria-label="Properties and layers">
					<PanelSplit storageKey="crator-designer-layers-height" initial={260} top={<div className="dz-inspector-scroll">{properties}</div>} bottom={lowerPanel} />
				</aside>
			</div>
			<ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} groups={DESIGNER_SHORTCUTS} />
		</div>
	);
}
