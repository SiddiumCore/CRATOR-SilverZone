import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowArcLeft, ArrowArcRight, CaretLeft, CheckCircle, Eye, FilePdf, FloppyDisk, Play, Printer, Warning, WarningCircle, X } from "@phosphor-icons/react";
import { errorMessage } from "../api/http";
import { designPdf, getDesignSchema, layoutDesign, previewDesignPng, saveDesign, startDesign, type Design, type DesignElement, type DesignSchema, type DesignStart, type ElementType, type Rect4 } from "../api/design";
import type { TemplateSummary } from "../api/platform";
import { href, navigate } from "../lib/router";
import { useApp } from "../lib/store";
import { Button, IconButton, Notice, useConfirm } from "../ui";
import { SHORTCUTS, typeLabel } from "./catalog";
import { Tabs } from "./controls";
import { ElementInspector, IssuesList, LayersList, MultiInspector, PageSettings, tabsFor, type ElementTab } from "./Inspector";
import {
	completeDesign,
	createElement,
	findFreeSpot,
	issuesByElement,
	markerKeepOut,
	moveElement,
	NAMED_TYPES,
	nextQuestionNumber,
	pageSize,
	placeElement,
	QUESTION_TYPES,
	shiftedBounds,
	snapValue,
	str,
	translationBetween,
	unionRect,
	uniqueId,
	uniqueName,
	usedNames,
} from "./model";
import { Palette } from "./Palette";
import { setAssetProbing } from "./SheetArt";
import { SheetCanvas, type CanvasApi } from "./SheetCanvas";
import { StartScreen } from "./StartScreen";
import { useSheetLayout } from "./useSheetLayout";

export function DesignerEditor({ templateId, preset }: { templateId: string | null; preset?: string | null }) {
	if (!templateId && !preset) return <StartScreen />;
	return <DesignerLoader key={`${templateId ?? ""}|${preset ?? ""}`} templateId={templateId} preset={preset ?? null} />;
}

// ------------------------------------------------------------------ loader

function DesignerLoader({ templateId, preset }: { templateId: string | null; preset: string | null }) {
	const [state, setState] = useState<{ schema: DesignSchema; start: DesignStart } | null>(null);
	const [error, setError] = useState<string | null>(null);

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
		return (
			<div className="page full">
				<div className="topbar dz-topbar">
					<div className="skeleton" style={{ width: 260, height: 22 }} />
				</div>
				<div className="dz-layout">
					<div className="dz-rail-wrap">
						<div className="dz-rail" />
					</div>
					<div className="dz-loading-canvas">
						<div className="skeleton dz-loading-page" />
					</div>
					<aside className="dz-inspector" />
				</div>
			</div>
		);
	}
	return <Designer schema={state.schema} start={state.start} />;
}

// ------------------------------------------------------------------ editor

type RightTab = "inspect" | "layers" | "issues";
type History = { past: Design[]; future: Design[] };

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
	const [hoverId, setHoverId] = useState<string | null>(null);
	const [rightTab, setRightTab] = useState<RightTab>("inspect");
	const [elementTab, setElementTab] = useState<ElementTab>("content");
	const [focus, setFocus] = useState<{ id: string; nonce: number } | null>(null);
	const [showGuides, setShowGuides] = useState(true);
	const [exact, setExact] = useState(false);
	const [exactUrl, setExactUrl] = useState<string | null>(null);
	const [exactLoading, setExactLoading] = useState(false);
	const [saving, setSaving] = useState(false);
	const [pdfBusy, setPdfBusy] = useState(false);
	const [saved, setSaved] = useState<TemplateSummary | null>(null);
	const canvas = useRef<CanvasApi>(null);
	const lastCommit = useRef<{ key: string | null; time: number }>({ key: null, time: 0 });
	const liveStart = useRef<Design | null>(null);
	const clipboard = useRef<DesignElement[]>([]);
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
	const issues = useMemo(() => issuesByElement(lint), [lint]);
	const errorCount = lint.filter((item) => item.level === "error").length;
	const warningCount = lint.length - errorCount;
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
			const merge = Boolean(options.coalesce) && lastCommit.current.key === options.coalesce && now - lastCommit.current.time < 1200;
			const current = historyRef.current;
			setHistory(merge ? { past: current.past, future: [] } : { past: [...current.past.slice(-119), previous], future: [] });
			lastCommit.current = { key: options.coalesce ?? null, time: now };
			if (options.urgent) urgent.current = true;
			setDesign(next);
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

	const select = useCallback((ids: string[], from: "canvas" | "list" = "canvas") => {
		setSelection(ids);
		if (ids.length && from !== "list") setRightTab("inspect");
	}, []);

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
			setRightTab("inspect");
			const textual = ["text", "instructions", "signature", "photo"].includes(el.type);
			const tab: ElementTab = textual ? "content" : NAMED_TYPES.includes(el.type) || QUESTION_TYPES.includes(el.type) ? (tabsFor(el.type).includes("data") ? "data" : "content") : "content";
			setElementTab(tab);
			setFocus({ id, nonce: Date.now() });
		},
		[byId],
	);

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
			setRightTab("inspect");
			setElementTab("content");
			window.setTimeout(() => canvas.current?.reveal([el.x, el.y, box.w, box.h]), 0);
		},
		[layout, schema, page, occupiedRects, commit],
	);

	// ------------------------------------------------------------- edit actions

	const remove = useCallback(
		(ids: string[]) => {
			if (!ids.length) return;
			const set = new Set(ids);
			const current = designRef.current;
			commit({ ...current, elements: current.elements.filter((el) => !set.has(el.id)) }, { urgent: true });
			setSelection([]);
		},
		[commit],
	);

	/** Copies of elements with fresh ids, unique names and continued question numbers, placed beside the originals. */
	const cloneInto = useCallback(
		(source: DesignElement[], current: Design, offset?: [number, number]): DesignElement[] => {
			const taken = new Set<string>();
			const used = usedNames(current, layout, schema);
			let working = current;
			const copies: DesignElement[] = [];
			for (const original of source) {
				const copy = JSON.parse(JSON.stringify(original)) as DesignElement;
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
		(ids: string[], dx: number, dy: number) => updateElements(ids, (el) => moveElement(el, dx, dy, schema), { coalesce: `nudge:${ids.join(",")}` }),
		[updateElements, schema],
	);

	const reorder = useCallback(
		(id: string, where: "front" | "back") => {
			const current = designRef.current;
			const el = current.elements.find((item) => item.id === id);
			if (!el) return;
			const rest = current.elements.filter((item) => item.id !== id);
			commit({ ...current, elements: where === "front" ? [...rest, el] : [el, ...rest] }, { urgent: true });
		},
		[commit],
	);

	const align = useCallback(
		(edge: "left" | "center" | "right" | "top" | "middle" | "bottom") => {
			const rects = new Map(selected.map((id) => [id, boundsOf(id)] as const).filter((entry): entry is [string, Rect4] => Boolean(entry[1])));
			const group = unionRect(Array.from(rects.values()));
			if (!group) return;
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
		[selected, boundsOf, updateElements, schema],
	);

	const distribute = useCallback(
		(axis: "x" | "y") => {
			const entries = selected.map((id) => [id, boundsOf(id)] as const).filter((entry): entry is [string, Rect4] => Boolean(entry[1]));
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
		[selected, boundsOf, updateElements, schema],
	);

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
			setSelection([]);
			setRightTab("issues");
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
			if (/fix these/i.test(errorMessage(error))) {
				setSelection([]);
				setRightTab("issues");
			}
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
			const target = event.target as HTMLElement;
			const typing = Boolean(target.closest?.("input, textarea, select, [contenteditable]"));
			const mod = event.ctrlKey || event.metaKey;
			const key = event.key.toLowerCase();
			if (document.querySelector(".dialog-backdrop")) return;
			if (mod && key === "s") {
				event.preventDefault();
				void save();
				return;
			}
			if (typing) return;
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
				setSelection(designRef.current.elements.map((el) => el.id));
				return;
			}
			if (mod && (key === "0" || key === ")")) {
				event.preventDefault();
				canvas.current?.fit();
				return;
			}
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
			if (event.key === "Escape") {
				if (exact) setExact(false);
				else if (selected.length) setSelection([]);
				return;
			}
			if (exact) return;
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
	}, [save, undo, redo, duplicate, paste, remove, nudge, addElement, selected, exact]);

	// ------------------------------------------------------------- render

	const single = selected.length === 1 ? byId.get(selected[0]) : undefined;
	const statusPill = layoutState.error ? (
		<button type="button" className="dz-status error" onClick={() => (setSelection([]), setRightTab("issues"))}>
			<WarningCircle size={14} weight="fill" /> Needs a fix
		</button>
	) : errorCount ? (
		<button type="button" className="dz-status error" onClick={() => (setSelection([]), setRightTab("issues"))} title="Show issues">
			<WarningCircle size={14} weight="fill" /> {errorCount} {errorCount === 1 ? "error" : "errors"}
		</button>
	) : warningCount ? (
		<button type="button" className="dz-status warning" onClick={() => (setSelection([]), setRightTab("issues"))} title="Show issues">
			<Warning size={14} weight="fill" /> {warningCount} {warningCount === 1 ? "warning" : "warnings"}
		</button>
	) : (
		<button type="button" className="dz-status ok" onClick={() => (setSelection([]), setRightTab("issues"))} title="Show issues">
			<CheckCircle size={14} weight="fill" /> No issues
		</button>
	);

	const emptyHint =
		!layoutState.loading && design.elements.length === 0 ? (
			<div className="dz-empty-card">
				<strong>An empty page</strong>
				<span>Pick blocks from the rail on the left, or drag them onto the page. A roll number and a block of questions make a complete sheet.</span>
				<div className="row" style={{ justifyContent: "center" }}>
					<Button size="sm" onClick={() => void addElement("id")}>
						Add roll number
					</Button>
					<Button size="sm" variant="primary" onClick={() => void addElement("mcq")}>
						Add questions
					</Button>
				</div>
			</div>
		) : null;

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
					/>
					{dirty ? <span className="badge review">Unsaved</span> : templateId ? <span className="badge ok">Saved</span> : <span className="badge outline">New</span>}
					{starter && <span className="dz-starter-note">Starter · saving makes your own copy</span>}
				</div>
				<div className="topbar-actions">
					{statusPill}
					<span className="dz-sep" aria-hidden />
					<IconButton label="Undo (Ctrl+Z)" tipSide="bottom" onClick={undo} disabled={!history.past.length}>
						<ArrowArcLeft size={16} />
					</IconButton>
					<IconButton label="Redo (Ctrl+Shift+Z)" tipSide="bottom" onClick={redo} disabled={!history.future.length}>
						<ArrowArcRight size={16} />
					</IconButton>
					<span className="dz-sep" aria-hidden />
					<IconButton label={exact ? "Back to editing (Esc)" : "Exact preview: render with the print engine"} tipSide="bottom" active={exact} onClick={() => setExact((value) => !value)} aria-pressed={exact}>
						<Eye size={16} />
					</IconButton>
					<Button size="sm" icon={<FilePdf size={15} />} onClick={() => void previewPdf()} loading={pdfBusy}>
						Preview PDF
					</Button>
					{templateId && (
						<Button size="sm" icon={<Printer size={15} />} onClick={() => void goPrint()}>
							Print
						</Button>
					)}
					<Button size="sm" variant="primary" icon={<FloppyDisk size={15} />} onClick={() => void save()} loading={saving} data-tip="Ctrl+S" data-tip-side="bottom">
						Save
					</Button>
				</div>
			</header>
			<div className="dz-layout">
				<Palette onAdd={(type) => void addElement(type)} disabled={exact} />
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
						onToggleGuides={() => setShowGuides((value) => !value)}
						exact={exact}
						exactUrl={exactUrl}
						exactLoading={exactLoading}
						onExitExact={() => setExact(false)}
						onSelect={(ids) => select(ids)}
						onMoveCommit={onMoveCommit}
						onGeometryLive={onGeometryLive}
						onGeometryCommit={onGeometryCommit}
						onDropNew={(type, point) => void addElement(type, point)}
						onOpenElement={openElement}
						emptyHint={emptyHint}
					/>
				</div>
				<aside className="dz-inspector" aria-label="Properties">
					<div className="dz-inspector-tabs">
						<Tabs
							ariaLabel="Panel"
							value={rightTab}
							onChange={setRightTab}
							tabs={[
								{ value: "inspect", label: single ? typeLabel(single.type) : selected.length > 1 ? "Selection" : "Page" },
								{ value: "layers", label: "Layers", badge: <span className="dz-tab-count">{design.elements.length}</span> },
								{ value: "issues", label: "Issues", badge: lint.length ? <span className={`dz-tab-count ${errorCount ? "error" : "warning"}`}>{lint.length}</span> : undefined },
							]}
						/>
					</div>
					<div className="dz-inspector-scroll">
						{rightTab === "inspect" &&
							(single ? (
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
									onFront={() => reorder(single.id, "front")}
									onBack={() => reorder(single.id, "back")}
									knownColumns={knownColumns}
									focus={focus}
								/>
							) : selected.length > 1 ? (
								<MultiInspector count={selected.length} onAlign={align} onDistribute={distribute} onDuplicate={() => duplicate(selected)} onDelete={() => remove(selected)} />
							) : (
								<PageSettings design={design} schema={schema} description={description} onDescription={setDescription} onChange={changeDesign} />
							))}
						{rightTab === "layers" && (
							<LayersList
								design={design}
								schema={schema}
								selection={selected}
								issues={issues}
								onHover={setHoverId}
								onSelect={(id, additive) => {
									if (additive) setSelection((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
									else {
										select([id]);
										reveal([id]);
									}
								}}
							/>
						)}
						{rightTab === "issues" && (
							<IssuesList
								lint={layoutState.error && !lint.length ? [{ level: "error", element: null, message: layoutState.error }] : lint}
								design={design}
								schema={schema}
								onSelect={(id) => {
									select([id]);
									reveal([id]);
								}}
							/>
						)}
					</div>
				</aside>
			</div>
		</div>
	);
}
